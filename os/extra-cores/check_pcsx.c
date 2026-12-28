// SPDX-License-Identifier: MIT
// Offline libretro smoke test for ZOCKO's own PS-X EXE demos. Run each in
// a new process from an empty directory, with no external firmware.
#include "libretro.h"
#include <stdio.h>
#include <string.h>

static unsigned frame, rendered, visible, presses, title, action;
static size_t sound;
static unsigned bpp = 2;

static bool environment(unsigned request, void *data) {
    switch (request) {
    case RETRO_ENVIRONMENT_GET_SYSTEM_DIRECTORY:
    case RETRO_ENVIRONMENT_GET_SAVE_DIRECTORY:
        *(const char **)data = ".";
        return true;
    case RETRO_ENVIRONMENT_SET_PIXEL_FORMAT:
        bpp = *(enum retro_pixel_format *)data == RETRO_PIXEL_FORMAT_XRGB8888 ? 4 : 2;
        return true;
    case RETRO_ENVIRONMENT_GET_VARIABLE: {
        struct retro_variable *var = data;
        if (strcmp(var->key, "pcsx_rearmed_bios")) return false;
        var->value = "auto";
        return true;
    }
    default:
        return false;
    }
}

static void video(const void *image, unsigned w, unsigned h, size_t pitch) {
    if (!image || image == RETRO_HW_FRAME_BUFFER_VALID || pitch < bpp * w) return;
    rendered++;
    const unsigned char *pixels = image;
    unsigned contrast = 0;
    for (unsigned y = 0; y < h; y += 8)
        for (unsigned x = 0; x < w; x += 8)
            contrast += memcmp(pixels, pixels + y * pitch + x * bpp, bpp) != 0;
    if (contrast > 50) visible++;
    if (frame == 90) title = contrast;
    if (frame == 120) action = contrast;
}

static size_t audio(const int16_t *samples, size_t count) { sound += count; return count; }
static void sample(int16_t l, int16_t r) { sound++; }
static void poll(void) {}
static int16_t input(unsigned port, unsigned device, unsigned index, unsigned id) {
    if (!port && device == RETRO_DEVICE_JOYPAD && id == RETRO_DEVICE_ID_JOYPAD_B &&
        frame >= 96 && frame < 109) {
        presses++;
        return 1; // Cross on the digital PS1 pad
    }
    return 0;
}

int main(int argc, char **argv) {
    if (argc != 2) return 2;
    retro_set_environment(environment);
    retro_set_video_refresh(video);
    retro_set_input_poll(poll);
    retro_set_input_state(input);
    retro_set_audio_sample(sample);
    retro_set_audio_sample_batch(audio);
    retro_init();
    retro_set_controller_port_device(0, RETRO_DEVICE_JOYPAD);
    struct retro_game_info game = {.path = argv[1]};
    if (!retro_load_game(&game)) return 1;
    for (frame = 1; frame <= 125; frame++) retro_run();
    retro_unload_game();
    retro_deinit();
    printf("%s: %u frames, %u with contrast, %u button polls, %zu audio frames\n",
           argv[1], rendered, visible, presses, sound);
    return !(rendered > 60 && visible > 20 && title && action && title != action && presses && sound);
}
