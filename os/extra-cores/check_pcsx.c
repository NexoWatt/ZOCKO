// SPDX-License-Identifier: MIT
// Offline libretro smoke test for ZOCKO's own PS-X EXE demos. Run each in
// a new process from an empty directory, with no external firmware.
// Optional second argument: disabled, width or enabled. These also measure
// 300 more frames after warm-up, without a display or audio device.
#include "libretro.h"
#include <stdio.h>
#include <string.h>
#include <time.h>

static const char *mode = "disabled";
static unsigned width = 320, height = 240, bpp = 2;
static unsigned frame, rendered, visible, presses, title, gameplay;
static unsigned char reference[30][40][4];
static size_t sound;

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
        if (!strcmp(var->key, "pcsx_rearmed_bios")) var->value = "auto";
        else if (!strcmp(var->key, "pcsx_rearmed_neon_enhancement_enable")) var->value = mode;
        else if (!strcmp(var->key, "pcsx_rearmed_neon_enhancement_no_main")) var->value = "disabled";
        else return false;
        return true;
    }
    default:
        return false;
    }
}

static void video(const void *image, unsigned w, unsigned h, size_t pitch) {
    if (!image || image == RETRO_HW_FRAME_BUFFER_VALID || pitch < bpp * w) return;
    rendered++;
    if (w != width || h != height) return;
    const unsigned char *pixels = image;
    unsigned contrast = 0, changed = 0;
    // Sample the same grid in all modes. A stale page still has contrast
    // but flashes the title on alternate frames after Cross was pressed.
    for (unsigned y = 0; y < 30; y++) {
        for (unsigned x = 0; x < 40; x++) {
            const unsigned char *pixel = pixels + (y * h / 30) * pitch + (x * w / 40) * bpp;
            contrast += memcmp(pixels, pixel, bpp) != 0;
            if (frame == 90) memcpy(reference[y][x], pixel, bpp);
            if (frame >= 120) changed += memcmp(reference[y][x], pixel, bpp) != 0;
        }
    }
    if (contrast > 50) visible++;
    if (frame == 90) title = contrast;
    // Sternwache's game-over panel reuses most of the title background.
    if (frame >= 120 && contrast > 50 && changed >= 24) gameplay++;
}

static size_t audio(const int16_t *samples, size_t count) { (void)samples; sound += count; return count; }
static void sample(int16_t l, int16_t r) { (void)l; (void)r; sound++; }
static void poll(void) {}
static int16_t input(unsigned port, unsigned device, unsigned index, unsigned id) {
    (void)index;
    if (!port && device == RETRO_DEVICE_JOYPAD && id == RETRO_DEVICE_ID_JOYPAD_B &&
        frame >= 96 && frame < 109) {
        presses++;
        return 1; // Cross on the digital PS1 pad
    }
    return 0;
}

int main(int argc, char **argv) {
    if (argc != 2 && argc != 3) return 2;
    if (argc == 3) mode = argv[2];
    if (!strcmp(mode, "enabled")) { width = 640; height = 480; }
    else if (!strcmp(mode, "width")) width = 640;
    else if (strcmp(mode, "disabled")) return 2;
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
    if (argc == 3) {
        clock_t start = clock();
        for (; frame <= 425; frame++) retro_run();
        printf("CPU ms/frame %.4f\n", (clock() - start) * 1000.0 / CLOCKS_PER_SEC / 300);
    }
    unsigned expected = frame - 120;
    retro_unload_game();
    retro_deinit();
    printf("%s: %u frames, %u with contrast, %u button polls, %zu audio frames\n",
           argv[1], rendered, visible, presses, sound);
    printf("%s %ux%u: %u/%u gameplay frames\n", mode, width, height, gameplay, expected);
    return !(rendered > 60 && visible > 20 && title > 50 && gameplay == expected && presses && sound);
}
