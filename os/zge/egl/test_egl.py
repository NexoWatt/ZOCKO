"""Test actual EGL routing, V3D-only activation, frame pacing, telemetry and image builds."""
import os
from pathlib import Path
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
    ++submitted;
    return (Handle)1;
}
static void release(Handle f) { assert(f && current); ++discarded; }
static unsigned wait_fence(Handle f, unsigned flags, unsigned long long timeout)
{
    assert(current && f && !flags);
    if (!timeout) {
        ++polled;
        if (getenv("FAIL_WAIT")) return 0x911d;
        return getenv("FAST") ? 0x911a : 0x911b;
    }
    assert(timeout == 1000000 && waited < polled);
    ++waited;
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
    int stats[] = {swapped, submitted, discarded, polled, waited};
    return stats[i];
}
'''

RUN = r'''
import ctypes as c, os, sys, time
egl = c.CDLL(sys.argv[1])
egl.eglGetProcAddress.restype = c.c_void_p
via = c.CFUNCTYPE(c.c_uint, c.c_void_p, c.c_void_p)(egl.eglGetProcAddress(b'eglSwapBuffers'))
assert egl.eglGetProcAddress(b'glGetString') and not egl.eglGetProcAddress(b'nonexistent')
for i in range(6):
    if i == 3 and os.getenv('MEASURE'): time.sleep(1.02)
    assert bool((egl.eglSwapBuffers if i % 2 else via)(1, 1)) == ('BAD_SWAP' not in os.environ)
assert egl.eglGetError() == 0x300e
assert egl.eglMakeCurrent(1, None, None, None)
assert egl.eglReleaseThread()
print(*(egl.count(i) for i in range(5)))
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
        cls.lib.write_bytes(build.compile_one(folder, str(backend), cc=['cc']))

    def exercise(self, stats, **settings):
        env = dict(RENDERER="V3D 7.1.10.2", VERSION="OpenGL ES 3.1 Mesa", ZGE_OPT="1")
        env.update(settings)
        run = subprocess.run([sys.executable, "-B", "-c", RUN, self.lib], env=env,
                             capture_output=True, text=True, timeout=15)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(run.stdout.strip(), stats)
        return run.stderr.splitlines()

    def test_busy_and_fast(self):
        lines = self.exercise("6 5 5 3 3", MEASURE="1")
        self.assertEqual(lines[:2], ["ZGE-EGL api=GLES", "ZGE-EGL active opt=1"])
        self.assertRegex(lines[2], r"^ZGE-EGL fps=[0-9]+\.[0-9]$")
        lines = self.exercise("6 5 5 3 0", FAST="1")
        self.assertNotIn("ZGE-EGL fault", lines)

    def test_desktop_and_old_contexts(self):
        self.assertEqual(self.exercise("6 5 5 3 3", VERSION="3.3 Mesa"),
                         ["ZGE-EGL api=OpenGL", "ZGE-EGL active opt=1"])
        for setting in (dict(VERSION="3.1 Mesa"), dict(VERSION="OpenGL ES 2.0 Mesa"),
                        dict(MISSING="1"), dict(ZGE_OPT="0")):
            self.assertIn("ZGE-EGL active opt=0", self.exercise("6 0 0 0 0", **setting))

    def test_faults(self):
        for setting in (dict(RENDERER="llvmpipe"), dict(BAD_SWAP="1")):
            self.assertEqual(self.exercise("6 0 0 0 0", **setting), ["ZGE-EGL fault"])
        self.assertEqual(self.exercise("6 2 2 1 0", FAIL_WAIT="1").count("ZGE-EGL fault"), 1)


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
