// SPDX-License-Identifier: MIT
// Each cartridge has its own WASM instance. No paths, devices or firmware.
#include <mgba/core/core.h>
#include <mgba/gb/core.h>
#include <mgba/gba/core.h>
#include <mgba/core/blip_buf.h>
#include <mgba-util/vfs.h>

const char *const projectVersion = "0.10.5";
const char *const projectName = "mGBA";
const char *const binaryName = "mgba";
#define EX(name) __attribute__((export_name(#name)))

static struct mCore *core;
static color_t pixels[256 * 224];
static unsigned char *rom, *state;
static unsigned char battery[131072];
static int16_t sound[4096];

EX(zbuffer) void *zbuffer(unsigned size) {
    if (rom || size > 33554432) return NULL;
    return rom = calloc(1, size);
}

EX(zstart) int zstart(int gba, unsigned size) {
    core = gba ? GBACoreCreate() : GBCoreCreate();
    if (!core || !rom) return 0;
    struct VFile *file = VFileFromMemory(rom, size);
    if (!file) return 0;
    mCoreInitConfig(core, NULL);
    if (!core->init(core)) return 0;
    struct mCoreOptions opts = {.useBios = false, .skipBios = true, .volume = 0x100};
    mCoreConfigSetDefaultIntValue(&core->config, "sgb.borders", 0);
    mCoreConfigLoadDefaults(&core->config, &opts);
    mCoreLoadConfig(core);
    core->setVideoBuffer(core, pixels, gba ? 240 : 160);
    core->setAudioBufferSize(core, 2048);
    for (int i = 0; i < 2; i++)
        blip_set_rates(core->getAudioChannel(core, i), core->frequency(core), 48000);
    if (!core->loadROM(core, file)) return 0;
    memset(battery, 0xff, sizeof(battery));
    core->loadSave(core, VFileFromMemory(battery, sizeof(battery)));
    core->reset(core);
    state = calloc(1, core->stateSize(core) + sizeof(battery));
    return state != NULL;
}

EX(zvideo) void *zvideo(void) { return pixels; }
EX(zaudio) void *zaudio(void) { return sound; }
EX(zframe) int zframe(int keys) {
    core->setKeys(core, keys);
    core->runFrame(core);
    blip_t *l = core->getAudioChannel(core, 0), *r = core->getAudioChannel(core, 1);
    int n = blip_read_samples(l, sound, 2048, true);
    blip_read_samples(r, sound + 1, n, true);
    return n;
}

// mGBA's snapshot alone excludes the memory-backed cartridge save file.
EX(zsize) unsigned zsize(void) { return core->stateSize(core) + sizeof(battery); }
EX(zstate) void *zstate(void) { return state; }
EX(zsave) int zsave(void) {
    memcpy(state + core->stateSize(core), battery, sizeof(battery));
    return core->saveState(core, state);
}
EX(zload) int zload(void) {
    if (!core->loadState(core, state)) return 0;
    memcpy(battery, state + core->stateSize(core), sizeof(battery));
    return 1;
}
