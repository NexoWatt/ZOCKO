#!/usr/bin/env python3
"""Compare V3DV descriptor walks with ZGE_OPT off/on in a C simulation.

python3 -B test_v3dv.py /path/to/mesa
Accepts a trusted Mesa tree with or without the accompanying v3dv.patch.
Only temporary copies are patched. No Vulkan loader, driver installs or GPU.
"""
from pathlib import Path
import argparse
import re
import shutil
import subprocess
import tempfile


C = r'''
#include <assert.h>
#include <stdint.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define HAVE___BUILTIN_POPCOUNTLL
#define VK_DESCRIPTOR_TYPE_SAMPLED_IMAGE 2
#define VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER 1
#define VK_PIPELINE_BIND_POINT_COMPUTE 1
#define VK_PIPELINE_BIND_POINT_GRAPHICS 0
#define VK_SHADER_STAGE_COMPUTE_BIT 32u
#define VK_SHADER_STAGE_ALL_GRAPHICS 31u
#define V3DV_CMD_DIRTY_DESCRIPTOR_SETS 1u
#define V3DV_CMD_DIRTY_COMPUTE_DESCRIPTOR_SETS 2u
#define MAX_SETS 4
#define MAX_BINDINGS 128
#define VKAPI_ATTR
#define VKAPI_CALL
#define V3DV_FROM_HANDLE(type,var,handle) struct type *var = (handle)

@SCAN@
@COUNT@

struct v3dv_descriptor_set_binding_layout { unsigned type, descriptor_index; };
struct layout {
    uint64_t zge_sampled_mask;
    uint32_t binding_count, dynamic_offset_count, shader_stages;
    struct v3dv_descriptor_set_binding_layout binding[MAX_BINDINGS];
};
struct v3dv_descriptor { unsigned image_view; };
struct v3dv_descriptor_set {
    struct layout *layout;
    struct v3dv_descriptor descriptors[MAX_BINDINGS];
};
struct v3dv_descriptor_state {
    unsigned valid, dynamic_offsets[8];
    struct v3dv_descriptor_set *descriptor_sets[MAX_SETS];
};
struct pipeline { struct v3dv_descriptor_state descriptor_state; };
struct v3dv_cmd_buffer {
    struct {
        struct pipeline gfx, compute;
        unsigned dirty, dirty_descriptor_stages;
    } state;
};
struct v3dv_pipeline_layout {
    struct { unsigned dynamic_offset_start; } set[MAX_SETS];
};
typedef struct v3dv_descriptor_set *VkDescriptorSet;
typedef struct v3dv_pipeline_layout *VkPipelineLayout;
typedef struct v3dv_cmd_buffer *VkCommandBuffer;
typedef uint32_t VkShaderStageFlags;
typedef unsigned VkPipelineBindPoint;
struct options { bool zge_opt; };

static void setup(struct options *device) {
@ENV@
}

static void build(struct layout *set_layout, struct options *device) {
    unsigned num_bindings = set_layout->binding_count;
@INIT@
    for (unsigned binding_number=0; binding_number<num_bindings; binding_number++) {
        struct { unsigned descriptorType; } input = {set_layout->binding[binding_number].type};
        if (!input.descriptorType) continue; /* Sparse hole initialized to zero. */
        const typeof(input) *binding = &input;
@BIT@
    }
@MASK@
}

static unsigned visits, calls, hits, idx[MAX_BINDINGS], view[MAX_BINDINGS], expected_point;
@HEADER@
   assert(is_compute == expected_point);
   calls++;
@LOOP@
      /* Replace only the tiling/TFU body with an observation of live images. */
      assert(hits < MAX_BINDINGS);
      idx[hits] = i;
      view[hits++] = desc->image_view;
   }
}

@BIND@

static unsigned tested, eliminated;
static void run(unsigned count, const unsigned *kinds, struct options *off, struct options *on) {
    struct layout layout = {.binding_count=count, .dynamic_offset_count=2, .shader_stages=33};
    struct v3dv_descriptor_set a={.layout=&layout}, b={.layout=&layout};
    unsigned relevant=0;
    for (unsigned i=0; i<count; i++) {
        layout.binding[i].type = kinds[i];
        layout.binding[i].descriptor_index = MAX_BINDINGS-1-i;
        if (kinds[i] == 1 || kinds[i] == 2) relevant++;
    }
    const bool sparse = count <= 64 && 2*relevant <= count;
    for (unsigned mode=0; mode<2; mode++) {
        build(&layout,mode ? on : off);
        assert((layout.zge_sampled_mask != UINT64_MAX) == (mode && sparse));
        for (unsigned kind=0; kind<2; kind++) {
            struct v3dv_cmd_buffer cmd = {0};
            struct v3dv_pipeline_layout pipe = {0};
            pipe.set[2].dynamic_offset_start = 3;
            struct v3dv_descriptor_state *state = kind ?
                &cmd.state.compute.descriptor_state : &cmd.state.gfx.descriptor_state;
            expected_point = kind;
            /* First bind, identical set, replacement, then a changed live view. */
            for (unsigned step=0; step<4; step++) {
                VkDescriptorSet set = step==2 ? &b : &a;
                uint32_t offsets[] = {7+step, 100+step};
                if (step != 1) {
                    for (unsigned i=0; i<count; i++)
                        set->descriptors[MAX_BINDINGS-1-i].image_view =
                            (i+step)%5 == 4 ? 0 : 1 + i + 1000*step;
                }
                calls=visits=hits=0;
                cmd.state.dirty=cmd.state.dirty_descriptor_stages=0;
                v3dv_CmdBindDescriptorSets(&cmd,kind,&pipe,2,1,&set,2,offsets);
                assert(state->descriptor_sets[2] == set && state->valid == 4);
                assert(state->dynamic_offsets[3] == offsets[0] && state->dynamic_offsets[4] == offsets[1]);
                assert(cmd.state.dirty == (kind ? 2 : 1));
                assert(cmd.state.dirty_descriptor_stages == (kind ? 32 : 1));
                if (step==1) {
                    assert(calls==0 && visits==0 && hits==0);
                    continue;
                }
                assert(calls == (mode && sparse && !relevant ? 0u : 1u));
                assert(visits == (mode && sparse ? relevant : count));
                if (mode) eliminated += count - visits;
                unsigned n=0;
                for (unsigned i=0; i<count; i++) {
                    if (kinds[i]!=1 && kinds[i]!=2) continue;
                    unsigned live = set->descriptors[MAX_BINDINGS-1-i].image_view;
                    if (!live) continue;
                    assert(n<hits && idx[n]==i && view[n]==live);
                    n++;
                }
                assert(hits==n);
            }
        }
    }
    tested++;
}

int main(void) {
    struct options off, on;
    unsetenv("ZGE_OPT"); setup(&off); assert(!off.zge_opt);
    setenv("ZGE_OPT","01",1); setup(&off); assert(!off.zge_opt);
    setenv("ZGE_OPT","1",1); setup(&on); assert(on.zge_opt);
    unsetenv("ZGE_OPT");
    unsigned kinds[MAX_BINDINGS]={0};
    for (unsigned n=0; n<=7; n++) {
        for (unsigned code=0; code<(1u<<(2*n)); code++) {
            for (unsigned i=0; i<n; i++) kinds[i]=(code>>(2*i))&3u;
            run(n,kinds,&off,&on);
        }
    }
    /* Explicitly cover bit 63, bindings beyond 63, holes and dense arrays. */
    const unsigned widths[]={8,31,32,33,63,64,65,127,128};
    for (unsigned j=0; j<sizeof(widths)/sizeof(widths[0]); j++) {
        const unsigned n=widths[j];
        memset(kinds,0,sizeof(kinds));
        run(n,kinds,&off,&on);
        for (unsigned i=n; i>0; i--) {
            kinds[i-1]=1+(i%2);
            run(n,kinds,&off,&on);
        }
    }
    assert(eliminated>0);
    printf("V3DV: %u layouts verified with both modes, graphics + compute. "
           "%u fewer slot visits across synthetic rebinds. No GPU timings.\n",
           tested, eliminated);
}
'''


def section(text, pattern):
    hits = re.findall(pattern, text, re.S | re.M)
    if len(hits) != 1:
        raise ValueError(f"Expected one occurrence, got {len(hits)} for {pattern!r}")
    return hits[0]


def generate(folder, bits):
    dev = (folder/"v3dv_device.c").read_text()
    layout = (folder/"v3dv_descriptor_set.c").read_text()
    cmd = (folder/"v3dv_cmd_buffer.c").read_text()
    start = cmd.index("static void\nhandle_sample_from_linear_image(")
    signature = cmd.index("\n{", start) + 2
    body = cmd[signature:cmd.index("      struct v3dv_image *image =", signature)]
    marker = "const struct v3dv_descriptor_set_binding_layout *blayout ="
    if body.count(marker) != 1:
        raise ValueError("Unexpected descriptor walk")
    pieces = {
        "SCAN": section(bits, r"^static inline int\nu_bit_scan64\(.*?^\}"),
        "COUNT": section(bits, r"^static inline unsigned\nutil_bitcount64\(.*?^\}"),
        "ENV": section(dev, r'^   const char \*zge_opt = getenv\("ZGE_OPT"\);\n   device->zge_opt = .*?;'),
        "INIT": section(layout, r"^   uint64_t sampled_mask = 0;"),
        "BIT": section(layout, r"^      if \(binding_number < 64 &&.*?sampled_mask \|=.*?;"),
        "MASK": section(layout, r"^   set_layout->zge_sampled_mask =.*?;"),
        "HEADER": cmd[start:signature],
        "LOOP": body.replace(marker, "visits++;\n      " + marker),
        "BIND": section(cmd, r"^VKAPI_ATTR void VKAPI_CALL\nv3dv_CmdBindDescriptorSets\(.*?^\}"),
    }
    result = C
    for name, value in pieces.items():
        result = result.replace("@"+name+"@",value)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mesa", type=Path)
    src = parser.parse_args().mesa.resolve(strict=True)/"src"
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        local = work/"src/broadcom/vulkan"
        local.mkdir(parents=True)
        for name in ("v3dv_private.h","v3dv_device.c","v3dv_cmd_buffer.c","v3dv_descriptor_set.c"):
            shutil.copyfile(src/"broadcom/vulkan"/name, local/name)
        if "zge_sampled_mask" not in (local/"v3dv_private.h").read_text():
            patch = Path(__file__).resolve().with_name("v3dv.patch")
            subprocess.run(["patch","-p1","--fuzz=0","--batch","--forward","-i",str(patch)],
                           cwd=work, check=True, timeout=15)
        code = generate(local, (src/"util/bitscan.h").read_text())
        subprocess.run(["gcc","-std=gnu11","-O2","-Wall","-Wextra","-Werror",
                        "-Wno-unused-parameter","-x","c","-","-o","check"],
                       input=code, text=True, cwd=work, check=True, timeout=30)
        subprocess.run(["./check"], cwd=work, check=True, timeout=30)
