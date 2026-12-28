// SPDX-License-Identifier: MIT
// Optional headless test, compiled only by check_play.py. No files are installed.
#include <dlfcn.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <EGL/egl.h>
#include <GL/gl.h>
#include <libretro.h>

#define CHECK(test) do { if (!(test)) { fprintf(stderr, "Failed: %s\n", #test); exit(1); } } while (0)
#define LOAD(f) __typeof__(&f) f = dlsym(core, #f); CHECK(f)

static struct retro_hw_render_callback *hw;
static unsigned frames, nonblank, polls;
static uint32_t pixels[1024 * 768];

static uintptr_t framebuffer(void) { return 0; }

static bool environment(unsigned cmd, void *arg) {
    if (cmd == RETRO_ENVIRONMENT_SET_HW_RENDER) {
        hw = arg;
        CHECK(hw->context_type == RETRO_HW_CONTEXT_OPENGL_CORE);
        CHECK(hw->version_major == 3 && hw->version_minor == 2);
        hw->get_current_framebuffer = framebuffer;
        hw->get_proc_address = eglGetProcAddress;
        return true;
    }
    if (cmd == RETRO_ENVIRONMENT_GET_VARIABLE) {
        struct retro_variable *var = arg;
        if (!strcmp(var->key, "play_res_multi")) var->value = "1x";
        else if (!strcmp(var->key, "play_presentation_mode")) var->value = "Fit Screen";
        else if (!strcmp(var->key, "play_bilinear_filtering")) var->value = "false";
        else return false;
        return true;
    }
    if (cmd == RETRO_ENVIRONMENT_GET_VARIABLE_UPDATE) {
        *(bool *)arg = false;
        return true;
    }
    return cmd == RETRO_ENVIRONMENT_SET_HW_SHARED_CONTEXT || cmd == RETRO_ENVIRONMENT_SET_PIXEL_FORMAT;
}

static void video(const void *image, unsigned width, unsigned height, size_t stride) {
    if (image != RETRO_HW_FRAME_BUFFER_VALID) return;
    CHECK(width >= 320 && width <= 1024 && height >= 224 && height <= 768);
    glReadPixels(0, 0, width, height, GL_RGBA, GL_UNSIGNED_BYTE, pixels);
    frames++;
    unsigned count = 0;
    uint32_t colours[4];
    for (unsigned y = 0; y < height; y += 4) {
        for (unsigned x = 0; x < width; x += 4) {
            uint32_t rgb = pixels[width*y+x] & 0x00ffffff;
            unsigned i = 0;
            while (i < count && colours[i] != rgb) i++;
            if (i == count) colours[count++] = rgb;
            if (count == 4) {
                nonblank++;
                return;
            }
        }
    }
}

static size_t audio(const int16_t *d, size_t size) { return size; }
static void poll(void) { polls++; }
static int16_t input(unsigned port, unsigned device, unsigned index, unsigned id) { return 0; }

int main(int argc, char **argv) {
    CHECK(argc == 3);
    void *core = dlopen(argv[1], RTLD_NOW | RTLD_LOCAL);
    if (!core) { fprintf(stderr, "%s\n", dlerror()); return 1; }
    LOAD(retro_set_video_refresh);
    LOAD(retro_set_environment);
    LOAD(retro_set_input_state);
    LOAD(retro_set_input_poll);
    LOAD(retro_set_audio_sample_batch);
    LOAD(retro_init);
    LOAD(retro_load_game);
    LOAD(retro_run);
    LOAD(retro_unload_game);
    LOAD(retro_deinit);
    retro_set_video_refresh(video);
    retro_set_environment(environment);
    retro_set_input_state(input);
    retro_set_input_poll(poll);
    retro_set_audio_sample_batch(audio);
    retro_init();
    struct retro_game_info game = {.path = argv[2]};
    CHECK(retro_load_game(&game) && hw && hw->context_reset);

    EGLDisplay display = eglGetDisplay(EGL_DEFAULT_DISPLAY);
    CHECK(eglInitialize(display, NULL, NULL));
    CHECK(eglBindAPI(EGL_OPENGL_API));
    int attr[] = {EGL_SURFACE_TYPE, EGL_PBUFFER_BIT, EGL_RENDERABLE_TYPE, EGL_OPENGL_BIT,
                  EGL_RED_SIZE, 8, EGL_GREEN_SIZE, 8, EGL_BLUE_SIZE, 8, EGL_DEPTH_SIZE, 24, EGL_NONE};
    EGLConfig config;
    int count;
    CHECK(eglChooseConfig(display, attr, &config, 1, &count) && count == 1);
    int ctx[] = {EGL_CONTEXT_MAJOR_VERSION, 3, EGL_CONTEXT_MINOR_VERSION, 2,
                 EGL_CONTEXT_OPENGL_PROFILE_MASK, EGL_CONTEXT_OPENGL_CORE_PROFILE_BIT, EGL_NONE};
    EGLContext context = eglCreateContext(display, config, EGL_NO_CONTEXT, ctx);
    CHECK(context != EGL_NO_CONTEXT);
    int size[] = {EGL_WIDTH, 1024, EGL_HEIGHT, 768, EGL_NONE};
    EGLSurface surface = eglCreatePbufferSurface(display, config, size);
    CHECK(surface != EGL_NO_SURFACE && eglMakeCurrent(display, surface, surface, context));
    const char *renderer = (const char *)glGetString(GL_RENDERER);
    CHECK(renderer && (!getenv("MESA_LOADER_DRIVER_OVERRIDE") || strstr(renderer, "zink")));
    hw->context_reset();
    for (int frame = 0; frame < 13; frame++) retro_run();
    printf("%s · %s · %u/%u multicolour frames, %u input polls\n", argv[2], renderer, nonblank, frames, polls);
    CHECK(nonblank >= 6 && polls >= 10);
    retro_unload_game();
    retro_deinit();
    eglMakeCurrent(display, EGL_NO_SURFACE, EGL_NO_SURFACE, EGL_NO_CONTEXT);
    eglDestroySurface(display, surface);
    eglDestroyContext(display, context);
    eglTerminate(display);
    return 0;
}
