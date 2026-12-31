"""Test actual EGL routing, V3D-only activation, frame pacing, telemetry and image builds."""
import os
from pathlib import Path
import random
import shutil
import subprocess
import sys
import tempfile
import unittest

import build

# An EGL/GL backend with a deterministic busy GPU. No real GPU or display needed.
BACKEND = r'''
#include <stdlib.h>
#include <string.h>
#include <assert.h>

typedef void *Handle;
typedef void (*Proc)(void);
static int submitted, discarded, swapped, polled, waited, current = 1;
static int short_waits, last_timeout, marks[8192];
static long long ns = 1000000000;
void advance(long long delta) { ns += delta; }
int test_clock(int clock, long *ts)
{
    assert(clock == 1);
    ts[0] = ns / 1000000000;
    ts[1] = ns % 1000000000;
    return 0;
}
Handle eglGetCurrentContext(void) { return current ? (Handle)1 : NULL; }
unsigned eglMakeCurrent(Handle d, Handle w, Handle r, Handle c) { current = !!c; return 1; }
unsigned eglReleaseThread(void) { current = 0; return 1; }
unsigned eglSwapBuffers(Handle d, Handle w) { ++swapped; return getenv("BAD_SWAP") == NULL; }
int eglGetError(void) { return 0x300e; }
static const char *info(unsigned what)
{
    if (what == 0x1f01) return getenv("RENDERER");
    if (what == 0x1f02) return getenv("VERSION");
    abort();
}
static Handle fence(unsigned condition, unsigned flags)
{
    assert(condition == 0x9117 && flags == 0 && current);
    if (getenv("FAIL_CREATE")) return NULL;
    assert(submitted < 8192);
    marks[submitted] = swapped;
    return marks + submitted++;
}
static void release(Handle f) {
    assert(f && current && *(int *)f > 0);
    *(int *)f = -1;
    ++discarded;
}
static unsigned wait_fence(Handle f, unsigned flags, unsigned long long timeout)
{
    assert(current && f && !flags);
    assert(*(int *)f == swapped - 2);
    /* A signaled fence completes immediately even with a nonzero budget.
     * Count every driver call, including calls that need no wait. */
    assert(timeout == 1000000 || timeout == 250000 || timeout == 0);
    last_timeout = (int)timeout;
    assert(polled < submitted);
    ++polled;
    if (getenv("FAIL_WAIT")) return 0x911d;
    if (getenv("INVALID_WAIT")) return 0xffff;
    if (getenv("FAST")) return 0x911a;
    if (!timeout) return 0x911b;
    if (timeout == 250000) ++short_waits;
    ++waited;
    if (getenv("FAIL_TIMED")) return 0x911d;
    if (getenv("EXPIRE")) return 0x911b;
    return 0x911c;
}
Proc eglGetProcAddress(const char *name)
{
    if (!strcmp(name, "glGetString")) return (Proc)info;
    if (!strcmp(name, "glFenceSync")) return getenv("MISSING") ? NULL : (Proc)fence;
    if (!strcmp(name, "glDeleteSync")) return (Proc)release;
    if (!strcmp(name, "glClientWaitSync")) return (Proc)wait_fence;
    return NULL;
}
int count(int i)
{
    int stats[] = {swapped, submitted, discarded, polled, waited, short_waits, last_timeout};
    return stats[i];
}
'''

RUN = r'''
import ctypes as c, os, sys
egl = c.CDLL(sys.argv[1])
egl.advance.argtypes = [c.c_longlong]
egl.eglGetProcAddress.restype = c.c_void_p
via = c.CFUNCTYPE(c.c_uint, c.c_void_p, c.c_void_p)(egl.eglGetProcAddress(b'eglSwapBuffers'))
assert egl.eglGetProcAddress(b'glGetString') and not egl.eglGetProcAddress(b'nonexistent')
def frame(ns=16666667, surface=1):
    egl.advance(ns)
    swap = egl.eglSwapBuffers if egl.count(0) % 2 else via
    assert bool(swap(1, surface)) == ('BAD_SWAP' not in os.environ)
# FRAME_SEQUENCE
assert egl.eglGetError() == 0x300e
assert egl.eglMakeCurrent(1, None, None, None)
assert egl.eglReleaseThread()
print(*(egl.count(i) for i in range(6)))
'''


@unittest.skipUnless(shutil.which("cc"), "host compiler required")
class Presenter(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.folder = folder = Path(tmp.name)
        backend = folder / 'libEGL.so.1'
        subprocess.run(["cc", "-fPIC", "-shared", "-x", "c", "-", "-o", backend],
                       input=BACKEND, check=True, text=True)
        cls.lib = folder / 'libzge-egl.so'
        cls.lib.write_bytes(build.compile_one(folder, str(backend), cc=['cc', '-Dclock_gettime=test_clock']))

    def exercise(self, stats, script="for i in range(6): frame()", **settings):
        env = dict(RENDERER="V3D 7.1.10.2", VERSION="OpenGL ES 3.1 Mesa", ZGE_OPT="1")
        env.update(settings)
        program = RUN.replace("# FRAME_SEQUENCE", script)
        run = subprocess.run([sys.executable, "-B", "-c", program, self.lib], env=env,
                             capture_output=True, text=True, timeout=15)
        self.assertEqual(run.returncode, 0, run.stderr)
        if stats is not None:
            self.assertEqual(run.stdout.strip(), stats)
        return run.stderr.splitlines()

    def test_busy_and_fast(self):
        lines = self.exercise("6 5 5 3 3 0", "for i in range(6): frame(200000000)")
        self.assertEqual(lines[:2], ["ZGE-EGL api=GLES", "ZGE-EGL active opt=1"])
        self.assertEqual(lines[2:], ["ZGE-EGL fps=5.0", "ZGE-EGL p95=200.0", "ZGE-EGL peak=200.0"])
        lines = self.exercise("6 5 5 3 0 0", FAST="1")
        self.assertNotIn("ZGE-EGL fault", lines)

    def test_idle_sampling_and_return_to_load(self):
        # Expected counters in the order of count() above. The same 600
        # swaps under ordinary load must still probe every eligible frame.
        self.exercise("600 599 599 597 597 0", "for i in range(600): frame()")
        self.exercise("600 163 163 162 0 0", "for i in range(600): frame()", FAST="1")
        # Switch load at every phase of the sparse cycle. Markers must always
        # be exactly two swaps old, even if a slot was intentionally skipped.
        self.exercise(None, """
for phase in range(4):
    os.environ['FAST'] = '1'
    for i in range(96 + phase): frame()
    before = egl.count(1)
    for i in range(40): frame()
    assert egl.count(1) - before == 10
    del os.environ['FAST']
    waited = egl.count(4)
    for i in range(4): frame()
    assert egl.count(4) > waited
    before = egl.count(1)
    for i in range(20): frame()
    assert egl.count(1) - before == 20
""")

    def test_unproductive_wait_budget_and_recovery(self):
        # 597 checks, 2 long waits, 298 nonblocking polls and 297 short waits.
        self.exercise("600 599 599 597 299 297", """
for i in range(3): frame()
for i in range(597):
    frame()
    assert egl.count(6) == (1000000 if i < 2 else 250000 if i % 2 else 0)
""", EXPIRE="1")
        self.exercise("10 9 9 7 5 2", """
for i in range(7): frame()
del os.environ['EXPIRE']
for expected in (0, 250000, 1000000):
    frame()
    assert egl.count(6) == expected
""", EXPIRE="1")
        self.exercise("10 9 9 7 3 1", """
for i in range(7): frame()
del os.environ['EXPIRE']
os.environ['FAST'] = '1'
for expected in (0, 1000000, 1000000):
    frame()
    assert egl.count(6) == expected
""", EXPIRE="1")

    def test_isolated_timeouts_and_repeated_stalls(self):
        self.exercise(None, """
for i in range(3): frame()
for _ in range(8):
    for mode, budget in [('EXPIRE', 1000000), ('BUSY', 1000000),
                         ('EXPIRE', 1000000), ('EXPIRE', 1000000),
                         ('EXPIRE', 0), ('EXPIRE', 250000), ('FAST', 0),
                         ('BUSY', 1000000)]:
        os.environ[mode] = '1'
        frame()
        del os.environ[mode]
        assert egl.count(6) == budget
assert egl.count(3) == 64
""")
        lines = self.exercise("10 4 4 3 2 0", """
for i in range(5): frame()
os.environ['FAIL_WAIT'] = '1'
for i in range(5): frame()
assert egl.count(6) == 0
""", EXPIRE="1")
        self.assertEqual(lines.count("ZGE-EGL fault"), 1)

    def test_p95_matches_sorted_reference(self):
        rng = random.Random(123)
        windows = [[60000000000], [999999999, 1], [50000] * 255 + [1000000000]]
        for count in (2, 18, 19, 20, 21, 39, 40, 59, 60, 120, 240, 255, 256, 257, 300, 511, 512, 513):
            gaps = [rng.randrange(1000000) for _ in range(count - 1)]
            windows.append(gaps + [60000000000])
        lines = self.exercise(None, f"""
frame()
for gaps in {windows!r}:
    for gap in gaps: frame(gap)
""", ZGE_OPT="0")
        expected = []
        for gaps in windows:
            samples = sorted((ns + 50000) // 100000 for ns in gaps[-256:])
            rank = samples[-1 - len(samples) // 20]
            expected.append(f"ZGE-EGL p95={rank // 10}.{rank % 10}")
        self.assertEqual([line for line in lines if line.startswith("ZGE-EGL p95=")], expected)
        peaks = [(max(gaps) + 50000) // 100000 for gaps in windows]
        self.assertEqual([line for line in lines if line.startswith("ZGE-EGL peak=")],
                         [f"ZGE-EGL peak={p // 10}.{p % 10}" for p in peaks])

    def test_peak_survives_ring_wrap_and_resets_after_each_window(self):
        lines = self.exercise(None, """
frame()
frame(100150000)
for i in range(300): frame(3000000)
for i in range(100): frame(10000000)
frame(850000000)
frame(-1)
for i in range(50): frame(20000000)
""")
        self.assertEqual(lines[2:], [
            "ZGE-EGL fps=301.0", "ZGE-EGL p95=3.0", "ZGE-EGL peak=100.2",
            "ZGE-EGL fps=100.0", "ZGE-EGL p95=10.0", "ZGE-EGL peak=10.0",
            "ZGE-EGL fps=50.0", "ZGE-EGL p95=20.0", "ZGE-EGL peak=20.0"])

    def test_nearest_rank_wrap_and_surface_changes(self):
        lines = self.exercise(None, """
frame()
for i in range(18): frame(45000000)
frame(70000000)
frame(120000000)
for i in range(300): frame(3000000)
frame(100000000)
frame(900000000)
frame(150000000, 2)
for i in range(60): frame(16666667, 2)
""", FAST="1")
        self.assertEqual(lines, [
            "ZGE-EGL api=GLES", "ZGE-EGL active opt=1",
            "ZGE-EGL fps=20.0", "ZGE-EGL p95=70.0", "ZGE-EGL peak=120.0",
            "ZGE-EGL fps=301.0", "ZGE-EGL p95=3.0", "ZGE-EGL peak=100.0",
            "ZGE-EGL api=GLES", "ZGE-EGL active opt=1",
            "ZGE-EGL fps=60.0", "ZGE-EGL p95=16.7", "ZGE-EGL peak=16.7"])

    def test_bad_clock_and_long_pause(self):
        lines = self.exercise("13 0 0 0 0 0", """
frame()
frame(61000000000)
frame(-200000000)
for i in range(10): frame(100000000)
""", ZGE_OPT="0")
        self.assertEqual(lines[2:], ["ZGE-EGL fps=10.0", "ZGE-EGL p95=100.0", "ZGE-EGL peak=100.0"])

    def test_desktop_and_old_contexts(self):
        self.assertEqual(self.exercise("6 5 5 3 3 0", VERSION="3.3 Mesa"),
                         ["ZGE-EGL api=OpenGL", "ZGE-EGL active opt=1"])
        for setting in (dict(VERSION="3.1 Mesa"), dict(VERSION="OpenGL ES 2.0 Mesa"),
                        dict(MISSING="1"), dict(ZGE_OPT="0")):
            self.assertIn("ZGE-EGL active opt=0", self.exercise("6 0 0 0 0 0", **setting))

    def test_faults(self):
        for setting in (dict(RENDERER="llvmpipe"), dict(BAD_SWAP="1")):
            self.assertEqual(self.exercise("6 0 0 0 0 0", **setting), ["ZGE-EGL fault"])
        self.assertEqual(self.exercise("6 2 2 1 0 0", FAIL_WAIT="1").count("ZGE-EGL fault"), 1)
        self.assertEqual(self.exercise("6 2 2 1 0 0", INVALID_WAIT="1").count("ZGE-EGL fault"), 1)
        self.assertEqual(self.exercise("6 2 2 1 1 0", FAIL_TIMED="1").count("ZGE-EGL fault"), 1)
        self.assertEqual(self.exercise("6 0 0 0 0 0", FAIL_CREATE="1").count("ZGE-EGL fault"), 1)


@unittest.skipUnless(shutil.which('clang-19') and shutil.which('ld.lld-19'), 'Pi cross compiler required')
class Image(unittest.TestCase):
    def test_build(self):
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work)
            build.stage(folder)
            build.verify(folder)
            (folder/'zge-egl/sdl/libzge-egl.so').write_bytes(b"damaged")
            with self.assertRaises(ValueError):
                build.verify(folder)


if __name__ == '__main__':
    unittest.main()
