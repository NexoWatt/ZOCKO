// SPDX-License-Identifier: MIT
// A persistent offscreen context survives Android surface replacement. Only
// the final blit uses the Android window, never a core's emulation thread.
#include "player.h"
#include <EGL/egl.h>
#include <EGL/eglext.h>
#include <GLES3/gl3.h>
#include <dlfcn.h>
#include <stdlib.h>
#include <string.h>
#ifdef __ANDROID__
#include <android/native_window.h>
#endif

enum { MAX_WIDTH = 2048, MAX_HEIGHT = 1536 };
static struct {
    EGLDisplay display;
    EGLConfig config;
    EGLContext context;
    EGLSurface offscreen, target;
    struct retro_hw_render_callback hw;
    GLuint frame, texture, depth, capture, thumb;
    unsigned width, height, tex_width, tex_height;
    enum retro_pixel_format format;
    uint32_t *converted;
    size_t capacity;
    float aspect;
    bool hardware, reset, failed;
} v;

static uintptr_t framebuffer(void) { return v.frame; }
static retro_proc_address_t proc(const char *name) {
    if (!name || strncmp(name, "gl", 2)) return NULL;
    retro_proc_address_t address = (retro_proc_address_t)eglGetProcAddress(name);
    return address ? address : (retro_proc_address_t)dlsym(RTLD_DEFAULT, name);
}

bool video_start(bool require_es32) {
    v.display = eglGetDisplay(EGL_DEFAULT_DISPLAY);
    if (!v.display || !eglInitialize(v.display, NULL, NULL)) return false;
#ifdef __ANDROID__
    const int surfaces = EGL_PBUFFER_BIT | EGL_WINDOW_BIT;
    const int render = EGL_OPENGL_ES3_BIT_KHR;
    const EGLint version[] = { EGL_CONTEXT_CLIENT_VERSION, 3, EGL_NONE };
    if (!eglBindAPI(EGL_OPENGL_ES_API)) return false;
#else
    // Desktop builds of Play! use OpenGL core rather than GLES.
    const int surfaces = EGL_PBUFFER_BIT;
    const int render = require_es32 ? EGL_OPENGL_BIT : EGL_OPENGL_ES3_BIT_KHR;
    const EGLint version[] = { EGL_CONTEXT_CLIENT_VERSION, 3, EGL_CONTEXT_MINOR_VERSION_KHR,
        require_es32 ? 3 : 0, EGL_NONE };
    if (!eglBindAPI(require_es32 ? EGL_OPENGL_API : EGL_OPENGL_ES_API)) return false;
#endif
    const EGLint attributes[] = {
        EGL_SURFACE_TYPE, surfaces, EGL_RENDERABLE_TYPE, render,
        EGL_RED_SIZE, 8, EGL_GREEN_SIZE, 8, EGL_BLUE_SIZE, 8, EGL_ALPHA_SIZE, 8,
        EGL_SAMPLE_BUFFERS, 0, EGL_NONE
    };
    EGLint count;
    if (!eglChooseConfig(v.display, attributes, &v.config, 1, &count) || !count) return false;
    v.context = eglCreateContext(v.display, v.config, EGL_NO_CONTEXT, version);
    if (!v.context) return false;
    const EGLint size[] = { EGL_WIDTH, 1, EGL_HEIGHT, 1, EGL_NONE };
    v.offscreen = eglCreatePbufferSurface(v.display, v.config, size);
    if (!v.offscreen || !eglMakeCurrent(v.display, v.offscreen, v.offscreen, v.context)) return false;
    GLint major = 0, minor = 0;
    glGetIntegerv(GL_MAJOR_VERSION, &major);
    glGetIntegerv(GL_MINOR_VERSION, &minor);
    return major > 3 || (major == 3 && (!require_es32 || minor >= 2));
}

bool video_target(void *window) {
    if (v.target) eglDestroySurface(v.display, v.target);
    v.target = EGL_NO_SURFACE;
    if (!window) return true;
#ifdef __ANDROID__
    EGLint format;
    if (!eglGetConfigAttrib(v.display, v.config, EGL_NATIVE_VISUAL_ID, &format)) return false;
    if (ANativeWindow_setBuffersGeometry(window, 0, 0, format) != 0) return false;
    v.target = eglCreateWindowSurface(v.display, v.config, window, NULL);
#else
    const EGLint size[] = { EGL_WIDTH, 960, EGL_HEIGHT, 540, EGL_NONE };
    v.target = eglCreatePbufferSurface(v.display, v.config, size);
#endif
    return v.target != EGL_NO_SURFACE;
}

bool video_request(struct retro_hw_render_callback *request) {
#ifdef __ANDROID__
    if (request->context_type != RETRO_HW_CONTEXT_OPENGLES3 &&
        request->context_type != RETRO_HW_CONTEXT_OPENGLES_VERSION)
#else
    if (request->context_type != RETRO_HW_CONTEXT_OPENGL_CORE)
#endif
    {
        v.failed = true;
        return false;
    }
    request->get_current_framebuffer = framebuffer;
    request->get_proc_address = proc;
    v.hw = *request;
    v.hardware = true;
    return true;
}

static bool allocate(GLuint *frame, GLuint *texture, int width, int height, bool depth) {
    glGenTextures(1, texture);
    glBindTexture(GL_TEXTURE_2D, *texture);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_NEAREST);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_NEAREST);
    glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA8, width, height, 0, GL_RGBA, GL_UNSIGNED_BYTE, NULL);
    glGenFramebuffers(1, frame);
    glBindFramebuffer(GL_FRAMEBUFFER, *frame);
    glFramebufferTexture2D(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, *texture, 0);
    if (depth) {
        glGenRenderbuffers(1, &v.depth);
        glBindRenderbuffer(GL_RENDERBUFFER, v.depth);
        glRenderbufferStorage(GL_RENDERBUFFER, GL_DEPTH24_STENCIL8, width, height);
        glFramebufferRenderbuffer(GL_FRAMEBUFFER, GL_DEPTH_STENCIL_ATTACHMENT, GL_RENDERBUFFER, v.depth);
        glBindRenderbuffer(GL_RENDERBUFFER, 0);
    }
    glBindTexture(GL_TEXTURE_2D, 0);
    return glCheckFramebufferStatus(GL_FRAMEBUFFER) == GL_FRAMEBUFFER_COMPLETE;
}

bool video_ready(const struct retro_game_geometry *geometry) {
    if (v.failed) return false;
    v.aspect = geometry->aspect_ratio;
    // The pinned PS2 option is 1x. Cover all SD video modes including PAL
    // without reserving the core's advertised maximum (8x) on a handheld.
    v.tex_width = v.hardware ? 1280 : MAX_WIDTH;
    v.tex_height = v.hardware ? 1024 : MAX_HEIGHT;
    if (!allocate(&v.capture, &v.thumb, COVER_W, COVER_H, false) ||
        !allocate(&v.frame, &v.texture, v.tex_width, v.tex_height, v.hw.depth)) return false;
    if (v.hardware && v.hw.context_reset) {
        v.hw.context_reset();
        v.reset = true;
    }
    return true;
}

void video_aspect(float aspect) { v.aspect = aspect; }
void video_format(enum retro_pixel_format format) { v.format = format; }

void video_feed(const void *data, unsigned width, unsigned height, size_t pitch) {
    if (!data || !width || !height) return; // libretro duplicate frame
    if (width > v.tex_width || height > v.tex_height) { v.failed = true; return; }
    v.width = width;
    v.height = height;
    if (data == RETRO_HW_FRAME_BUFFER_VALID) {
        if (!v.hardware) v.failed = true;
        return;
    }
    const size_t count = (size_t)width * height;
    if (count > v.capacity) {
        uint32_t *new_buffer = realloc(v.converted, count * sizeof(*new_buffer));
        if (!new_buffer) { v.failed = true; return; }
        v.capacity = count;
        v.converted = new_buffer;
    }
    const bool rgb32 = v.format == RETRO_PIXEL_FORMAT_XRGB8888;
    const bool rgb565 = v.format == RETRO_PIXEL_FORMAT_RGB565;
    if (pitch < width * (rgb32 ? 4u : 2u)) { v.failed = true; return; }
    for (unsigned y = 0; y < height; y++) {
        const uint8_t *row = (const uint8_t *)data + y * pitch;
        uint32_t *dst = v.converted + y * width;
        for (unsigned x = 0; x < width; x++) {
            uint32_t r, g, b;
            if (rgb32) {
                uint32_t pixel;
                memcpy(&pixel, row + x * 4, 4);
                r = (pixel >> 16) & 255;
                g = (pixel >> 8) & 255;
                b = pixel & 255;
            } else {
                uint16_t pixel;
                memcpy(&pixel, row + x * 2, 2);
                r = ((pixel >> (rgb565 ? 11 : 10)) & 31) * 255 / 31;
                g = rgb565 ? ((pixel >> 5) & 63) * 255 / 63 : ((pixel >> 5) & 31) * 255 / 31;
                b = (pixel & 31) * 255 / 31;
            }
            dst[x] = 0xff000000u | r | (g << 8) | (b << 16);
        }
    }
    glBindTexture(GL_TEXTURE_2D, v.texture);
    glTexSubImage2D(GL_TEXTURE_2D, 0, 0, 0, width, height, GL_RGBA, GL_UNSIGNED_BYTE, v.converted);
    glBindTexture(GL_TEXTURE_2D, 0);
}

// A core that shares its GL context must see its original framebuffer and
// render state back on return. Software rows start at the top of the image.
static void blit(GLuint destination, int w, int h, bool readback) {
    GLint read, draw;
    GLfloat colour[4];
    GLboolean mask[4];
    GLboolean scissor = glIsEnabled(GL_SCISSOR_TEST);
    glGetIntegerv(GL_READ_FRAMEBUFFER_BINDING, &read);
    glGetIntegerv(GL_DRAW_FRAMEBUFFER_BINDING, &draw);
    glGetFloatv(GL_COLOR_CLEAR_VALUE, colour);
    glGetBooleanv(GL_COLOR_WRITEMASK, mask);
    glDisable(GL_SCISSOR_TEST);
    glColorMask(GL_TRUE, GL_TRUE, GL_TRUE, GL_TRUE);
    glBindFramebuffer(GL_READ_FRAMEBUFFER, v.frame);
    glBindFramebuffer(GL_DRAW_FRAMEBUFFER, destination);
    glClearColor(0, 0, 0, 1);
    glClear(GL_COLOR_BUFFER_BIT);
    float aspect = v.aspect > .2f && v.aspect < 5.f ? v.aspect : (float)v.width / v.height;
    int dw = w, dh = h;
    if (w > h * aspect) dw = (int)(h * aspect + .5f);
    else dh = (int)(w / aspect + .5f);
    int x = (w - dw) / 2, y = (h - dh) / 2;
    bool upright = v.hw.bottom_left_origin != readback;
    glBlitFramebuffer(0, 0, v.width, v.height, x, upright ? y : y + dh, x + dw,
                      upright ? y + dh : y, GL_COLOR_BUFFER_BIT, GL_LINEAR);
    glBindFramebuffer(GL_READ_FRAMEBUFFER, read);
    glBindFramebuffer(GL_DRAW_FRAMEBUFFER, draw);
    glClearColor(colour[0], colour[1], colour[2], colour[3]);
    glColorMask(mask[0], mask[1], mask[2], mask[3]);
    if (scissor) glEnable(GL_SCISSOR_TEST);
}

bool video_present(void) {
    if (v.failed || !v.target) return false;
    if (!v.width || !v.height) return true;
    if (!eglMakeCurrent(v.display, v.target, v.target, v.context)) return false;
    EGLint w, h;
    bool ok = eglQuerySurface(v.display, v.target, EGL_WIDTH, &w) &&
              eglQuerySurface(v.display, v.target, EGL_HEIGHT, &h);
    if (ok) {
        blit(0, w, h, false);
        ok = eglSwapBuffers(v.display, v.target);
    }
    return eglMakeCurrent(v.display, v.offscreen, v.offscreen, v.context) && ok;
}

bool video_cover(uint32_t *argb) {
    if (v.failed || !v.width || !v.height) return false;
    blit(v.capture, COVER_W, COVER_H, true);
    GLint read, buffer, length, skip_rows, skip_pixels;
    glGetIntegerv(GL_READ_FRAMEBUFFER_BINDING, &read);
    glGetIntegerv(GL_PIXEL_PACK_BUFFER_BINDING, &buffer);
    glGetIntegerv(GL_PACK_ROW_LENGTH, &length);
    glGetIntegerv(GL_PACK_SKIP_ROWS, &skip_rows);
    glGetIntegerv(GL_PACK_SKIP_PIXELS, &skip_pixels);
    glBindBuffer(GL_PIXEL_PACK_BUFFER, 0);
    glPixelStorei(GL_PACK_SKIP_ROWS, 0);
    glPixelStorei(GL_PACK_SKIP_PIXELS, 0);
    glPixelStorei(GL_PACK_ROW_LENGTH, 0);
    glBindFramebuffer(GL_READ_FRAMEBUFFER, v.capture);
    glReadPixels(0, 0, COVER_W, COVER_H, GL_RGBA, GL_UNSIGNED_BYTE, argb);
    glBindFramebuffer(GL_READ_FRAMEBUFFER, read);
    glPixelStorei(GL_PACK_ROW_LENGTH, length);
    glPixelStorei(GL_PACK_SKIP_ROWS, skip_rows);
    glPixelStorei(GL_PACK_SKIP_PIXELS, skip_pixels);
    glBindBuffer(GL_PIXEL_PACK_BUFFER, buffer);
    for (unsigned i = 0; i < COVER_W * COVER_H; i++) {
        unsigned p = argb[i];
        argb[i] = 0xff000000u | (p & 0xff00u) | ((p & 255u) << 16) | ((p >> 16) & 255u);
    }
    return true;
}

void video_release(void) {
    if (v.reset && v.hw.context_destroy) v.hw.context_destroy();
}

void video_stop(void) {
    if (v.display) {
        eglMakeCurrent(v.display, EGL_NO_SURFACE, EGL_NO_SURFACE, EGL_NO_CONTEXT);
        if (v.target) eglDestroySurface(v.display, v.target);
        if (v.offscreen) eglDestroySurface(v.display, v.offscreen);
        if (v.context) eglDestroyContext(v.display, v.context);
        eglTerminate(v.display);
    }
    free(v.converted);
    memset(&v, 0, sizeof(v));
}
