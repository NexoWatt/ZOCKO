/* Host fixture for the actual EGL selection code in benchmark/gles/glprobe.c. */
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef int EGLint, EGLBoolean, EGLContext, EGLConfig, EGLSurface, EGLDisplay;
typedef EGLDisplay (*PFNEGLGETPLATFORMDISPLAYEXTPROC)(int, int, const EGLint *);
enum {
    EGL_NONE = 1, EGL_PLATFORM_SURFACELESS_MESA, EGL_PLATFORM_X11_EXT,
    EGL_SURFACE_TYPE, EGL_PBUFFER_BIT, EGL_RENDERABLE_TYPE, EGL_OPENGL_ES3_BIT_KHR,
    EGL_RED_SIZE, EGL_GREEN_SIZE, EGL_BLUE_SIZE, EGL_WIDTH, EGL_HEIGHT,
    EGL_CONTEXT_CLIENT_VERSION, EGL_OPENGL_ES_API, EGL_EXTENSIONS
};
enum { EGL_NO_DISPLAY=0, EGL_DEFAULT_DISPLAY=0, EGL_NO_CONTEXT=0,
       EGL_NO_CONFIG_KHR=0, EGL_NO_SURFACE=0 };
static const char *test;
static int is(const char *s) { return !strcmp(test, s); }
static int eglGetError(void) { return 0x3000; }
static EGLDisplay platform(int kind, int display, const EGLint *attrs) {
    assert(kind == (is("x11") ? EGL_PLATFORM_X11_EXT : EGL_PLATFORM_SURFACELESS_MESA));
    assert(!display && !attrs);
    return 1;
}
static PFNEGLGETPLATFORMDISPLAYEXTPROC eglGetProcAddress(const char *s) {
    assert(!strcmp(s, "eglGetPlatformDisplayEXT"));
    return platform;
}
static EGLDisplay eglGetDisplay(int display) { (void)display; abort(); }
static int eglInitialize(int d, int *major, int *minor) {
    assert(d == 1);
    *major = 1;
    *minor = is("extension") || is("bad-extension") ? 4 : 5;
    return 1;
}
static int eglBindAPI(int api) { return api == EGL_OPENGL_ES_API; }
static const char *eglQueryString(int d, int what) {
    assert(d == 1 && what == EGL_EXTENSIONS);
    if (is("configless")) return "EGL_KHR_no_config_context";
    if (is("extension")) return "OTHER EGL_KHR_surfaceless_context MORE";
    if (is("bad-extension")) return "EGL_KHR_surfaceless_context_bad";
    return "";
}
static int eglChooseConfig(int d, const int *attrs, int *cfg, int size, int *count) {
    assert(d == 1 && size == 1 && !is("configless"));
    assert(attrs[0] == EGL_SURFACE_TYPE && attrs[2] == EGL_RENDERABLE_TYPE);
    assert(attrs[3] == EGL_OPENGL_ES3_BIT_KHR);
    if (attrs[1] == EGL_PBUFFER_BIT) {
        *count = is("pbuffer");
    } else {
        assert(attrs[1] == 0 && attrs[4] == EGL_NONE);
        assert(!is("native") && !is("bad-extension"));
        *count = !is("no-config");
    }
    if (*count) *cfg = 2;
    return 1;
}
static int eglCreatePbufferSurface(int d, int cfg, const int *attrs) {
    assert(d == 1 && cfg == 2 && attrs[1] == 1 && attrs[3] == 1 && is("pbuffer"));
    return 3;
}
static int eglCreateContext(int d, int cfg, int share, const int *attrs) {
    assert(d == 1 && cfg == (is("configless") ? EGL_NO_CONFIG_KHR : 2) && !share);
    assert(attrs[0] == EGL_CONTEXT_CLIENT_VERSION && attrs[1] == 3);
    return 4;
}
static int eglMakeCurrent(int d, int draw, int read, int ctx) {
    assert(d == 1 && draw == read && draw == (is("pbuffer") ? 3 : EGL_NO_SURFACE) && ctx == 4);
    return 1;
}
static int eglDestroyContext(int d, int ctx) { (void)d; (void)ctx; abort(); }

/* EGL_SETUP */

int main(int argc, char **argv) {
    assert(argc == 2);
    test = argv[1];
    int core, zink = !is("native");
    const char *where;
    EGLSurface surface = -1;
    EGLDisplay d = open_display(zink, &where, &core);
    assert(!strcmp(where, is("x11") ? "x11" : "surfaceless"));
    assert(open_context(d, &surface, zink, core) == 4);
    assert(surface == (is("pbuffer") ? 3 : EGL_NO_SURFACE));
    return 0;
}
