// SPDX-License-Identifier: MIT
// TotalSMS adapter for Master System, Game Gear and SG-1000.
#include "sms.h"
#include <string.h>

#define EX(name) __attribute__((export_name(#name)))
static struct SMS_Core system;
static uint32_t pixels[256 * 240], cropped[160 * 144];
static uint8_t rom[1048576];
static struct SMS_State state;
static struct SMS_ApuSample buf[64];
static int16_t sound[4096];
static int pending;
static bool held;

static uint32_t colour(void *user, uint8_t r, uint8_t g, uint8_t b) {
    unsigned scale = SMS_is_system_type_gg(&system) ? 17 : SMS_is_system_type_sms(&system) ? 85 : 1;
    return scale * (r + (g << 8) + (b << 16));
}

static void audio(void *user, struct SMS_ApuSample *s, uint32_t count) {
    if (pending + count <= 2048) {
        SMS_apu_mixer_s16(s, sound + pending * 2, count);
        pending += count;
    }
}

EX(zbuffer) void *zbuffer(unsigned size) { return size > sizeof(rom) ? NULL : rom; }
EX(zstart) int zstart(int hint, unsigned size) {
    if (size > sizeof(rom) || !SMS_init(&system)) return 0;
    SMS_set_pixels(&system, pixels, 256, 4);
    SMS_set_colour_callback(&system, colour);
    SMS_set_apu_callback(&system, audio, buf, 64, 48000);
    return SMS_loadrom(&system, rom, size, hint) && SMS_get_system_type(&system) == hint;
}

EX(zvideo) void *zvideo(void) {
    if (SMS_is_system_type_gg(&system)) {
        // The Game Gear LCD displays only the central part of the VDP raster.
        for (int i = 0; i < 144; i++)
            memcpy(cropped + i * 160, pixels + (i + 24) * 256 + 48, 160 * 4);
        return cropped;
    }
    return pixels;
}
EX(zaudio) void *zaudio(void) { return sound; }
EX(zframe) int zframe(int keys) {
    static const unsigned map[] = {JOY1_A_BUTTON, JOY1_B_BUTTON, 0, 0,
        JOY1_RIGHT_BUTTON, JOY1_LEFT_BUTTON, JOY1_UP_BUTTON, JOY1_DOWN_BUTTON};
    for (int i = 0; i < 8; i++)
        if (map[i]) SMS_set_port_a(&system, map[i], !!(keys & (1 << i)));
    if (held != !!(keys & 8)) SMS_set_port_b(&system, PAUSE_BUTTON, held = !!(keys & 8));
    pending = 0;
    SMS_run(&system, SMS_CYCLES_PER_FRAME);
    return pending;
}
EX(zsize) unsigned zsize(void) { return sizeof(state); }
EX(zstate) void *zstate(void) { return &state; }
EX(zsave) int zsave(void) { return SMS_savestate(&system, &state); }
EX(zload) int zload(void) { return SMS_loadstate(&system, &state); }
