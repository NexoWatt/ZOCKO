// SPDX-License-Identifier: MIT
// Run the same frontend against the desktop variants of the three cores.
#include "player.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>

enum { PIXELS = COVER_W * COVER_H };
static uint32_t title[PIXELS], action[PIXELS];
static int16_t samples[2 * AUDIO_FRAMES];

static void save_image(const char *file, const uint32_t *buffer) {
    FILE *f = fopen(file, "wb");
    assert(f);
    fprintf(f, "P6\n%d %d\n255\n", COVER_W, COVER_H);
    for (unsigned i = 0; i < PIXELS; i++) {
        unsigned p = buffer[i];
        fputc((p >> 16) & 255, f);
        fputc((p >> 8) & 255, f);
        fputc(p & 255, f);
    }
    assert(!fclose(f));
}

int main(int argc, char **argv) {
    assert(argc == 6);
    int type = atoi(argv[1]);
    const char *error = player_open(type, argv[2], argv[3], argv[4], argv[5]);
    if (error) { fprintf(stderr, "%s\n", error); return 1; }
    assert(video_target((void *)1)); // desktop EGL pbuffer
    const int16_t axes[4] = {0};
    size_t audio = 0;
    for (int i = 1; i <= 180; i++) {
        unsigned press = i > 95 && i < 109 ? 1u << RETRO_DEVICE_ID_JOYPAD_B : 0;
        assert(player_run(press, axes));
        assert(video_present());
        audio += player_audio(samples, AUDIO_FRAMES);
        if (i == 90) {
            assert(video_cover(title));
            // Exercise the same context-preserving surface replacement used on resume.
            assert(video_target(NULL));
            assert(video_target((void *)1));
        }
        if (i == 120) {
            assert(video_cover(action));
            assert(player_operation(SAVE_STATE));
        }
        if (i == 135) assert(player_operation(LOAD_STATE));
    }
    unsigned contrast = 0, changed = 0;
    for (unsigned i = 0; i < PIXELS; i++) {
        if (title[i] != title[0]) contrast++;
        if (title[i] != action[i]) changed++;
    }
    assert(contrast > 10000);
    if (type == N64) {
        // Original silent MIPS fixture. Verify orientation and channel order.
        unsigned green = title[47 * COVER_W + 192], blue = title[142 * COVER_W + 192];
        unsigned coral = title[250 * COVER_W + 192];
        assert(((green >> 8) & 255) > 200 && (green & 255) < 70);
        assert((blue & 255) > ((blue >> 16) & 255));
        assert(((coral >> 16) & 255) > 200 && (coral & 255) < 150);
    } else {
        assert(audio > 0);
        assert(changed > 10000);
    }
    assert(player_operation(FLUSH_RAM));
    player_close();
    save_image("title.ppm", title);
    save_image("game.ppm", action);
    fprintf(stderr, "PASS %s, 180 frames, %zu sample pairs, %u changed pixels\n", argv[3], audio, changed);
    return 0;
}
