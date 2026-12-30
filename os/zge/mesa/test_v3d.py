#!/usr/bin/env python3
"""Check the patched Mesa 25.0.7 v3d_job_add_bo in a small host C harness.

Usage: python3 test_v3d.py PATH_TO_MESA [v3d.patch]
Accepts either already patched sources or a tree before this patch.
Only test data is simulated. Lookup counts are synthetic, not FPS.
"""
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

PRELUDE = r"""
#define _POSIX_C_SOURCE 200809L
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define ARRAY_SIZE(x) (sizeof(x) / sizeof((x)[0]))
#define MAX2(x,y) ((x) > (y) ? (x) : (y))
#define reralloc(p, old, type, n) realloc(old, sizeof(type) * (n))
struct v3d_bo { uint32_t handle, size, refs; };
struct set { struct v3d_bo *item[128]; unsigned count, searches; };
struct v3d_job {
    struct set *bos;
    bool zge_opt;
    struct v3d_bo *zge_hot[SLOTS][2];
    uint32_t referenced_size, bo_handles_size;
    struct { uintptr_t bo_handles; unsigned bo_handle_count; } submit;
};
static void v3d_bo_reference(struct v3d_bo *bo) { bo->refs++; }
static struct v3d_bo *_mesa_set_search(struct set *s, struct v3d_bo *bo) {
    s->searches++;
    for (unsigned i = 0; i < s->count; i++)
        if (s->item[i] == bo) return bo;
    return NULL;
}
static bool fail_insert;
static struct v3d_bo *_mesa_set_add(struct set *s, struct v3d_bo *bo) {
    if (fail_insert) return NULL;
    assert(s->count < ARRAY_SIZE(s->item));
    s->item[s->count++] = bo;
    return bo;
}
struct screen_mock { struct { unsigned ver; } devinfo; bool zge_opt; };
static bool enabled(unsigned ver, const char *value) {
    struct screen_mock obj = { .devinfo.ver = ver }, *screen = &obj;
    if (value) setenv("ZGE_OPT", value, 1);
    else unsetenv("ZGE_OPT");
    SWITCH_CODE
    return screen->zge_opt;
}
"""
TEST = r"""
int main(void) {
    assert(!enabled(71, NULL) && !enabled(71, "") && !enabled(71, "0"));
    assert(!enabled(71, "true") && !enabled(71, "11") && !enabled(42, "1"));
    assert(enabled(71, "1"));
    struct v3d_bo bo[128] = {0};
    for (unsigned i = 0; i < ARRAY_SIZE(bo); i++) {
        bo[i].handle = 1 + (i % 127); /* includes two distinct BOs with handle 1 */
        bo[i].size = (i + 1) * 4096;
    }
    unsigned lookups[2] = {0};
    for (unsigned mode = 0; mode < 2; mode++) {
        struct set sets[2] = {0};
        struct v3d_job j[2] = {0};
        bool seen[2][128] = {0};
        unsigned expected[2] = {0}, sizes[2] = {0};
        for (unsigned k = 0; k < 2; k++) {
            j[k].bos = &sets[k];
            j[k].zge_opt = mode;
        }
        uint32_t seed = 0xafe1234;
        for (unsigned n = 0; n < 100000; n++) {
            seed = 1664525u * seed + 1013904223u;
            unsigned k = n % 2, i = (seed >> 16) % (n % 11 ? 12 : 128);
            if (n < 256) i = n / 2; /* allocate, resize, exercise collisions */
            struct v3d_job *job = &j[k];
            bool empty = n >= 256 && n % 97 == 0;
            v3d_job_add_bo(job, empty ? NULL : &bo[i]);
            if (!empty && !seen[k][i]) {
                seen[k][i] = true;
                unsigned p = expected[k]++;
                sizes[k] += bo[i].size;
                assert(sets[k].item[p] == &bo[i]);
                assert(((uint32_t *)job->submit.bo_handles)[p] == bo[i].handle);
            }
            assert(bo[i].refs == (unsigned)(seen[0][i] + seen[1][i]));
            assert(job->referenced_size == sizes[k]);
            assert(job->submit.bo_handle_count == expected[k]);
            assert(sets[k].count == expected[k]);
        }
        for (unsigned k = 0; k < 2; k++) {
            assert(sets[k].count == ARRAY_SIZE(bo));
            lookups[mode] += sets[k].searches;
            for (unsigned p = 0; p < sets[k].count; p++) sets[k].item[p]->refs--;
            free((void *)j[k].submit.bo_handles);
        }
        for (unsigned i = 0; i < ARRAY_SIZE(bo); i++) assert(!bo[i].refs);
    }
    struct set alternates = {0};
    struct v3d_job paired = {.bos = &alternates, .zge_opt = true};
    for (unsigned i = 0; i < 2048; ++i)
        v3d_job_add_bo(&paired, &bo[(i % 2) * 32]);
    assert(alternates.searches == 2 && alternates.count == 2);
    assert(bo[0].refs == 1 && bo[32].refs == 1);
    bo[0].refs--;
    bo[32].refs--;
    free((void *)paired.submit.bo_handles);
    struct set s = {0};
    struct v3d_job j = {.bos = &s, .zge_opt = true};
    fail_insert = true;
    v3d_job_add_bo(&j, bo);
    fail_insert = false;
    v3d_job_add_bo(&j, bo);
    assert(s.searches == 2 && s.count == 1); /* never cache failed insert */
    free((void *)j.submit.bo_handles);
    assert(lookups[1] < lookups[0] / 2);
    printf("PASS: synthetic trace (100000 calls/mode, 2 jobs, 128 BOs): "
           "%u -> %u set lookups, %.2f%% avoided\n",
           lookups[0], lookups[1], 100.0 * (lookups[0] - lookups[1]) / lookups[0]);
    return 0;
}
"""

def main():
    if len(sys.argv) not in (2, 3):
        raise SystemExit(__doc__)
    source = Path(sys.argv[1]).resolve()
    patch = Path(sys.argv[2]).resolve() if len(sys.argv) == 3 else Path(__file__).with_name("v3d.patch").resolve()
    folder = Path("src/gallium/drivers/v3d")
    with tempfile.TemporaryDirectory() as work:
        root = Path(work)
        dest = root / folder
        dest.mkdir(parents=True)
        for name in ("v3d_screen.h", "v3d_screen.c", "v3d_context.h", "v3d_job.c"):
            shutil.copyfile(source / folder / name, dest / name)
        if "job->zge_hot" not in (dest / "v3d_job.c").read_text():
            subprocess.run(["patch", "--batch", "--fuzz=0", "-p1", "-i", str(patch)], cwd=root, check=True)
        job = (dest / "v3d_job.c").read_text()
        screen = (dest / "v3d_screen.c").read_text()
        context = (dest / "v3d_context.h").read_text()
        assert 'rzalloc(v3d, struct v3d_job)' in job
        assert 'job->zge_opt = v3d->screen->zge_opt;' in job
        assert 'bool zge_opt;' in context and 'bool zge_opt;' in (dest / "v3d_screen.h").read_text()
        assert not re.search(r'_mesa_set_(?:remove\w*|clear)\(job->bos', job)
        slots = re.search(r'zge_hot\[(\d+)\]', context)[1]
        switch = re.search(r'const char \*zge_opt = [^;]*;\s*screen->zge_opt = [^;]*;', screen)[0]
        function = re.search(r'void\nv3d_job_add_bo\(.*?\n\}', job, re.S)[0]
        harness = PRELUDE.replace("SLOTS", slots).replace("SWITCH_CODE", switch)
        (root / "test.c").write_text(harness + function + TEST)
        subprocess.run(["cc", "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror",
                        "test.c", "-o", "test"], cwd=root, check=True, env=dict(os.environ, TMPDIR=work))
        subprocess.run(["./test"], cwd=root, check=True)

if __name__ == "__main__":
    main()
