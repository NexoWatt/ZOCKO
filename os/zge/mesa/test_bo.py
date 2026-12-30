#!/usr/bin/env python3
"""Exercise the actual V3D and V3DV cache selectors in a trusted, patched Mesa tree.

Usage: python3 -B test_bo.py /path/to/mesa
The driver does not run. GCC compiles a temporary C harness with the original
list operations, removal functions, probe initialization and selectors. Locks,
buffer metadata and zero-time waits are simulated. No hardware or install.
"""
import argparse
from pathlib import Path
import re
import subprocess
import tempfile


HARNESS = r'''
#include <assert.h>
#include <stdint.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "util/list.h"

struct @BO@ {
    struct list_head size_list, time_list;
    uint32_t size;
    const char *name;
    int refcnt, reference;
    bool idle;
};
struct @BO@_cache {
    unsigned zge_probes, size_list_size, cache_count, cache_size;
    uint64_t zge_busy, zge_reuse;
    struct list_head size_list[3], time_list;
    int lock;
};
struct @DEV@ { struct @BO@_cache bo_cache; };
typedef struct @DEV@ Host;
typedef struct @BO@ Buffer;
static Host *active;
static unsigned waited, locks, unlocks;
static Buffer *sequence[5];

static void mtx_lock(int *p) {
    assert(p == &active->bo_cache.lock && *p == 0);
    *p = 1; locks++;
}
static void mtx_unlock(int *p) {
    assert(p == &active->bo_cache.lock && *p == 1);
    *p = 0; unlocks++;
}
static void take_ref(int *p, int value) {
    assert(active->bo_cache.lock && *p == 0 && value == 1);
    *p = value;
}
#define p_atomic_set take_ref
#define pipe_reference_init take_ref

#if VK
static bool v3dv_bo_wait(Host *device, Buffer *bo, uint64_t timeout) {
    assert(device == active);
#else
static bool v3d_bo_wait(Buffer *bo, uint64_t timeout, const char *reason) {
    assert(reason == NULL);
#endif
    assert(timeout == 0 && active->bo_cache.lock == 1);
    assert(waited < active->bo_cache.zge_probes && waited < 3);
    assert(bo == sequence[waited++] && bo->size == 8192);
    assert(bo->refcnt == 0 && bo->reference == 0);
    return bo->idle;
}

/* Source fragments from the supplied, patched Mesa tree. */
@FUNCTIONS@

static void configure(Host *@INSTANCE@) {
@INIT@
}
static void add(Host *h, Buffer *b, unsigned bytes, bool idle) {
    b->idle = idle;
    b->name = "old";
    b->size = bytes;
    list_addtail(&b->size_list, &h->bo_cache.size_list[bytes/4096 - 1]);
    list_addtail(&b->time_list, &h->bo_cache.time_list);
    h->bo_cache.cache_count++;
    h->bo_cache.cache_size += bytes;
}

static void check(unsigned count, unsigned mask, unsigned limit) {
    Host host = {0};
    active = &host;
    Buffer objects[5] = {0}, smaller = {0}, larger = {0};
    struct @BO@_cache *c = &host.bo_cache;
    c->zge_busy = c->zge_reuse = 99;
    configure(&host);
    assert(c->zge_probes == limit && !c->zge_busy && !c->zge_reuse);
    c->size_list_size = 3;
    list_inithead(&c->time_list);
    for (unsigned i=0; i<3; i++) list_inithead(&c->size_list[i]);
    /* Neighbouring size classes always contain free buffers. */
    add(&host, &smaller, 4096, true);
    add(&host, &larger, 12288, true);
    for (unsigned i=0; i<count; i++) {
        sequence[i] = &objects[i];
        add(&host, sequence[i], 8192, (mask & (1u << i)) != 0);
    }
    waited = locks = unlocks = 0;
    assert(@SELECT@(&host, 16384, "outside") == NULL);
    assert(locks == 1 && unlocks == 1 && !waited);
    assert(!c->zge_busy && !c->zge_reuse);
    int expected = -1;
    unsigned probes = 0;
    for (unsigned i=0; i<count && i<limit; i++) {
        probes++;
        if (objects[i].idle) { expected = (int)i; break; }
    }
    /* Ensure existing totals are incremented, never replaced. */
    c->zge_busy = 11;
    c->zge_reuse = 7;
    Buffer *result = @SELECT@(&host, 8192, "new");
    assert(locks == 2 && unlocks == 2 && c->lock == 0);
    assert(waited == probes && waited <= limit && waited <= 3);
    assert(result == (expected < 0 ? NULL : &objects[expected]));
    assert(c->zge_busy == 11u + (count > 0 && !(mask & 1u)));
    assert(c->zge_reuse == 7u + (expected > 0));
    struct list_head *cursor = c->size_list[1].next;
    struct list_head *by_time = c->time_list.next;
    assert(by_time == &smaller.time_list && by_time->next == &larger.time_list);
    by_time = by_time->next->next;
    assert(smaller.size_list.next == &c->size_list[0]);
    assert(larger.size_list.next == &c->size_list[2]);
    for (unsigned i=0; i<count; i++) {
        Buffer *b = &objects[i];
        bool selected = (int)i == expected;
        assert(b->reference == (!VK && selected));
        assert(b->refcnt == (VK && selected));
        assert(!strcmp(b->name, selected ? "new" : "old"));
        if (selected) {
            assert(b->idle && b->size_list.next == NULL && b->time_list.next == NULL);
        } else {
            assert(cursor == &b->size_list && by_time == &b->time_list);
            assert(cursor->next->prev == cursor && by_time->next->prev == by_time);
            cursor = cursor->next;
            by_time = by_time->next;
        }
    }
    assert(cursor == &c->size_list[1] && by_time == &c->time_list);
#if VK
    unsigned remaining = count - (expected >= 0);
    assert(c->cache_count == remaining + 2 && c->cache_size == 16384 + remaining*8192);
#endif
}

int main(void) {
    Host defaults = {0};
    unsetenv("ZGE_BO_PROBES");
    configure(&defaults);
    assert(defaults.bo_cache.zge_probes == 1);
    const char *bad[] = {"", "0", "03", "2", "4", "-1", "3extra"};
    for (unsigned i=0; i<sizeof(bad)/sizeof(*bad); i++) {
        assert(setenv("ZGE_BO_PROBES", bad[i], 1) == 0);
        configure(&defaults);
        assert(defaults.bo_cache.zge_probes == 1);
    }
    /* Busy-head streak: retain one probe, periodically retry, and
     * only return a positively verified idle buffer. */
    setenv("ZGE_BO_PROBES", "3", 1);
    active = &defaults;
    configure(active);
    struct @BO@_cache *c = &active->bo_cache;
    c->size_list_size = 3;
    list_inithead(&c->time_list);
    for (unsigned i=0; i<3; i++) list_inithead(&c->size_list[i]);
    Buffer misses[3] = {0};
    for (unsigned i=0; i<3; i++) {
        sequence[i] = &misses[i];
        add(active, sequence[i], 8192, false);
    }
    for (unsigned i=1; i<=23; ++i) {
        waited = 0;
        assert(!@SELECT@(active, 8192, "busy"));
        assert(waited == (VK || i <= 16 ? 3u : 1u));
    }
    waited = 0;
    misses[1].idle = true;
    assert(@SELECT@(active, 8192, "idle") == &misses[1]);
    assert(waited == 2 && c->zge_reuse == 1 && c->zge_busy == 24);
    unsigned scenarios = 0;
    for (unsigned limit=1; limit<=3; limit+=2) {
        assert(setenv("ZGE_BO_PROBES", limit == 3 ? "3" : "1", 1) == 0);
        for (unsigned n=0; n<=5; n++) {
            for (unsigned mask=0; mask<(1u<<n); mask++) {
                check(n, mask, limit);
                scenarios++;
            }
        }
    }
    printf("%s: %u cache scenarios passed (simulated waits, no GPU)\n", VK ? "V3DV" : "V3D", scenarios);
    return 0;
}
'''


def extract(source, name):
    """Mesa uses a separate return-type line and unindented closing braces."""
    sections = re.findall(r"^static [^\n]+\n" + re.escape(name) + r"\([^;{}]*?\)\n\{.*?^\}", source, re.S | re.M)
    if len(sections) != 1:
        raise ValueError(f"Expected one definition of {name} in the patched Mesa tree.")
    return sections[0]


def generate(root, vk):
    folder = root / ("src/broadcom/vulkan" if vk else "src/gallium/drivers/v3d")
    code = (folder / ("v3dv_bo.c" if vk else "v3d_bufmgr.c")).read_text()
    init_src = code if vk else (folder / "v3d_screen.c").read_text()
    prefix = "" if vk else "v3d_"
    select = prefix + "bo_from_cache"
    functions = [extract(code, prefix + "bo_remove_from_cache"), extract(code, select)]
    if not all(name in functions[1] for name in ("zge_probes", "zge_busy", "zge_reuse")):
        raise ValueError("Apply zge-v3d.patch before running this test.")
    setup = re.findall(r'^ *const char \*zge = getenv\("ZGE_BO_PROBES"\);\n[^\n]*zge_probes[^\n]*\n[^\n]*zge_reuse = 0;', init_src, re.M)
    if len(setup) != 1:
        raise ValueError("Missing or ambiguous ZGE initialization.")
    body = HARNESS
    for key, text in {
        "BO": "v3dv_bo" if vk else "v3d_bo", "DEV": "v3dv_device" if vk else "v3d_screen",
        "INSTANCE": "device" if vk else "screen", "INIT": setup[0], "SELECT": select,
        "FUNCTIONS": "\n".join(functions),
    }.items():
        body = body.replace("@" + key + "@", text)
    return body


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mesa", type=Path)
    root = parser.parse_args().mesa.resolve(strict=True)
    with tempfile.TemporaryDirectory() as work:
        for vk in (False, True):
            binary = Path(work) / ("vulkan" if vk else "screen")
            subprocess.run(["gcc", "-std=gnu11", "-O2", "-Wall", "-Wextra", "-Werror", "-Wno-unused-parameter",
                            "-I", str(root/"src"), "-DVK=" + str(int(vk)), "-x", "c",
                            "-", "-o", str(binary)], input=generate(root, vk), text=True, check=True, timeout=30)
            subprocess.run([str(binary)], cwd=work, check=True, timeout=10)
