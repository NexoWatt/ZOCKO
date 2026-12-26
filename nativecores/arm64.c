// SPDX-License-Identifier: MIT
// Optional headless test. Links the APK's player.c unchanged. This test double
// replaces the Java VM and EGL presentation, and is never compiled into ZOCKO.
#include "player.h"
#include <jni.h>
#include <stdatomic.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static atomic_bool attached, detached;
static bool requested_gl;
static unsigned frames, nonblank, colour_bars;
static enum retro_pixel_format pixels;

static jint attach(JavaVM *vm, JNIEnv **env, void *args) {
    // The pinned Play! worker registers its thread without calling any Java methods.
    *env = NULL;
    attached = true;
    return JNI_OK;
}
static jint detach(JavaVM *vm) { detached = true; return JNI_OK; }
static jint get_env(JavaVM *vm, void **env, jint version) { return JNI_EDETACHED; }
static const struct JNIInvokeInterface callbacks = {
    .AttachCurrentThread = attach, .DetachCurrentThread = detach, .GetEnv = get_env
};
static JavaVM mock_vm = &callbacks;
JavaVM *zocko_vm = &mock_vm;

bool video_start(bool require_es32) { return true; }
bool video_request(struct retro_hw_render_callback *request) {
    requested_gl = request->context_type == RETRO_HW_CONTEXT_OPENGLES3 &&
        request->version_major == 3 && request->version_minor == 2 &&
        request->context_reset && request->depth && request->bottom_left_origin;
    return requested_gl;
}
bool video_ready(const struct retro_game_geometry *geometry) { return true; }
void video_aspect(float ratio) {}
void video_format(enum retro_pixel_format format) { pixels = format; }
void video_release(void) {}
void video_stop(void) {}

void video_feed(const void *image, unsigned width, unsigned height, size_t pitch) {
    if (!image || image == RETRO_HW_FRAME_BUFFER_VALID || width < 4 || height < 6) return;
    unsigned bpp = pixels == RETRO_PIXEL_FORMAT_XRGB8888 ? 4 : 2;
    if (pitch < width * bpp) return;
    const unsigned char *data = image;
    frames++;
    unsigned changed = 0;
    for (unsigned y = 0; y < height; y += 4)
        for (unsigned x = 0; x < width; x += 4)
            if (memcmp(data, data + y * pitch + x * bpp, bpp)) changed++;
    if (changed > 100) nonblank++;
    if (bpp == 4) {
        const unsigned char *mid = data + (width / 2) * bpp;
        const unsigned char *top = mid + (height / 6) * pitch;
        const unsigned char *centre = mid + (height / 2) * pitch;
        const unsigned char *bottom = mid + (height * 5 / 6) * pitch;
        if (top[1] > top[2] && centre[0] > centre[2] && bottom[2] > bottom[0])
            colour_bars++;
    }
}

int main(int argc, char **argv) {
    if (argc != 5) return 2;
    enum Platform platform = atoi(argv[1]);
    const char *error = player_open(platform, argv[2], argv[3], argv[4], argv[4]);
    if (error) { fprintf(stderr, "%s\n", error); return 1; }
    if (platform == PS2) {
        // No real GLES context is available in qemu-user. Stop at negotiation.
        player_close();
        printf("PS2 · ELF load, VM attach %d, detach %d, GLES 3.2 request %d (no GPU rendering)\n",
               attached, detached, requested_gl);
        return (attached && detached && requested_gl) ? 0 : 1;
    }
    unsigned runs = platform == N64 ? 9 : 50;
    int16_t samples[2 * AUDIO_FRAMES];
    size_t audio = 0;
    for (unsigned i = 0; i < runs; ++i) {
        if (!player_run(0, (int16_t[4]){0})) return 1;
        audio += player_audio(samples, AUDIO_FRAMES);
    }
    player_close();
    printf("%u frames · %u with contrast · %u colour bars · %zu audio frames\n",
           frames, nonblank, colour_bars, audio);
    if (nonblank < runs / 2) return 1;
    return (platform == N64 ? colour_bars > 0 : audio > 0) ? 0 : 1;
}
