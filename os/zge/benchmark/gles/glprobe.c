// Offscreen GLES 3.0 workload. No swap/presentation, no window, no vsync.
// Compare checksums only at identical settings, device, build and frame count.
#define _POSIX_C_SOURCE 200809L
#define EGL_NO_PLATFORM_SPECIFIC_TYPES
#include <EGL/egl.h>
#include <EGL/eglext.h>
#include <GLES3/gl3.h>
#include <inttypes.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

enum { WARMUP = 24, COLS = 30, ROWS = 16, RINGS = 24, SIDES = 8,
       INDICES = RINGS * SIDES * 6, TEX = 64 };
static const char *vert =
    "#version 300 es\n"
    "layout(location=0) in vec3 position; layout(location=1) in vec3 normal;\n"
    "layout(location=2) in vec2 uv; uniform vec4 pose;\n"
    "out vec3 n; out vec2 tex; out vec3 tint;\n"
    "void main(){\n"
    "  float a=pose.w, b=0.8*sin(a*0.7);\n"
    "  float c=cos(a), s=sin(a), h=cos(b), k=sin(b);\n"
    "  mat3 spin=mat3(c,0.,s, 0.,1.,0., -s,0.,c)*mat3(1.,0.,0., 0.,h,k, 0.,-k,h);\n"
    "  vec3 p=spin*position + pose.xyz; n=spin*normal; tex=uv;\n"
    "  tint=0.65+0.35*cos(vec3(0.,2.,4.)+a);\n"
    "  gl_Position=vec4(p.x*0.9,p.y*1.6,p.z*(33./31.)-64./31.,p.z);\n"
    "}\n";
static const char *frag =
    "#version 300 es\n"
    "precision highp float; in vec3 n; in vec2 tex; in vec3 tint;\n"
    "uniform sampler2D pattern; out vec4 color;\n"
    "void main(){\n"
    "  vec3 N=normalize(n), L=normalize(vec3(-0.45,0.68,-0.75));\n"
    "  float diffuse=max(0.,dot(N,L));\n"
    "  float spec=pow(max(0.,dot(N,normalize(L+vec3(0.,0.,-1.)))),20.);\n"
    "  color=vec4(texture(pattern,tex).rgb*tint*(0.2+0.8*diffuse)+0.4*spec,1.);\n"
    "}\n";

static void fatal(const char *msg) {
    fprintf(stderr, "glprobe: %s\n", msg);
    exit(EXIT_FAILURE);
}
static void check_egl(EGLBoolean ok, const char *what) {
    if (!ok) {
        fprintf(stderr, "glprobe: %s (EGL 0x%x)\n", what, eglGetError());
        exit(EXIT_FAILURE);
    }
}
static void check_gl(const char *what) {
    GLenum error = glGetError();
    if (error != GL_NO_ERROR) {
        fprintf(stderr, "glprobe: %s (GL 0x%x)\n", what, error);
        exit(EXIT_FAILURE);
    }
}

static int has_extension(const char *list, const char *name) {
    size_t n = strlen(name);
    if (!list) return 0;
    for (const char *p = list; (p = strstr(p, name)); p += n)
        if ((p == list || p[-1] == ' ') && (p[n] == ' ' || !p[n])) return 1;
    return 0;
}

static EGLDisplay open_display(int zink, const char **platform, int *core_surfaceless) {
    const char *requested = getenv("EGL_PLATFORM");
    PFNEGLGETPLATFORMDISPLAYEXTPROC get_platform =
        (PFNEGLGETPLATFORMDISPLAYEXTPROC)eglGetProcAddress("eglGetPlatformDisplayEXT");
    EGLDisplay d = EGL_NO_DISPLAY;
    EGLint major = 0, minor = 0;
    if (zink && requested && !strcmp(requested, "x11")) {
        // A successful surfaceless eglInitialize can still yield zero configs.
        // An X11 retry must therefore request the actual X11 platform directly.
        if (!get_platform) fatal("EGL X11 platform unavailable");
        d = get_platform(EGL_PLATFORM_X11_EXT, EGL_DEFAULT_DISPLAY, NULL);
        check_egl(d != EGL_NO_DISPLAY && eglInitialize(d, &major, &minor), "initialize EGL");
        *platform = "x11";
    } else {
        if (get_platform)
            d = get_platform(EGL_PLATFORM_SURFACELESS_MESA, EGL_DEFAULT_DISPLAY, NULL);
        if (d != EGL_NO_DISPLAY && eglInitialize(d, &major, &minor)) {
            *platform = "surfaceless";
        } else {
            (void)eglGetError();
            d = eglGetDisplay(EGL_DEFAULT_DISPLAY);
            check_egl(d != EGL_NO_DISPLAY && eglInitialize(d, &major, &minor), "initialize EGL");
            *platform = "default";
        }
    }
    *core_surfaceless = major > 1 || (major == 1 && minor >= 5);
    return d;
}

static EGLContext open_context(EGLDisplay d, EGLSurface *surface, int zink, int core_surfaceless) {
    const EGLint attr[] = { EGL_SURFACE_TYPE, EGL_PBUFFER_BIT,
        EGL_RENDERABLE_TYPE, EGL_OPENGL_ES3_BIT_KHR, EGL_RED_SIZE, 8,
        EGL_GREEN_SIZE, 8, EGL_BLUE_SIZE, 8, EGL_NONE };
    const EGLint pbuf[] = { EGL_WIDTH, 1, EGL_HEIGHT, 1, EGL_NONE };
    const EGLint version[] = { EGL_CONTEXT_CLIENT_VERSION, 3, EGL_NONE };
    EGLConfig cfg;
    EGLint count = 0;
    check_egl(eglBindAPI(EGL_OPENGL_ES_API), "bind GLES");
    /* Zink can expose a usable surfaceless context without an EGL pbuffer
     * format. Our colour/depth targets are independent FBOs in either case. */
    const char *ext = eglQueryString(d, EGL_EXTENSIONS);
    int offscreen = zink && (core_surfaceless || has_extension(ext, "EGL_KHR_surfaceless_context"));
    if (offscreen && has_extension(ext, "EGL_KHR_no_config_context")) {
        EGLContext ctx = eglCreateContext(d, EGL_NO_CONFIG_KHR, EGL_NO_CONTEXT, version);
        if (ctx != EGL_NO_CONTEXT) {
            if (eglMakeCurrent(d, EGL_NO_SURFACE, EGL_NO_SURFACE, ctx)) {
                *surface = EGL_NO_SURFACE;
                return ctx;
            }
            eglDestroyContext(d, ctx);
        }
        (void)eglGetError();
    }
    check_egl(eglChooseConfig(d, attr, &cfg, 1, &count), "choose config");
    if (count == 0 && offscreen) {
        // No pbuffer or configless context is necessary to draw into our FBO.
        // Explicitly clear EGL's default EGL_WINDOW_BIT requirement.
        const EGLint any[] = { EGL_SURFACE_TYPE, 0,
            EGL_RENDERABLE_TYPE, EGL_OPENGL_ES3_BIT_KHR, EGL_NONE };
        check_egl(eglChooseConfig(d, any, &cfg, 1, &count), "choose config");
        if (count != 1) fatal("no EGL GLES3 surfaceless configuration");
        EGLContext ctx = eglCreateContext(d, cfg, EGL_NO_CONTEXT, version);
        check_egl(ctx != EGL_NO_CONTEXT, "create GLES3 context");
        check_egl(eglMakeCurrent(d, EGL_NO_SURFACE, EGL_NO_SURFACE, ctx), "make current");
        *surface = EGL_NO_SURFACE;
        return ctx;
    }
    if (count != 1) fatal("no EGL GLES3 pbuffer configuration");
    *surface = eglCreatePbufferSurface(d, cfg, pbuf);
    check_egl(*surface != EGL_NO_SURFACE, "create pbuffer");
    EGLContext ctx = eglCreateContext(d, cfg, EGL_NO_CONTEXT, version);
    check_egl(ctx != EGL_NO_CONTEXT, "create GLES3 context");
    check_egl(eglMakeCurrent(d, *surface, *surface, ctx), "make current");
    return ctx;
}

// The 1x1 pbuffer is only a context anchor. The FBO has the actual test size.
static void target(int w, int h, GLuint *fbo, GLuint rb[2]) {
    glGenFramebuffers(1, fbo);
    glBindFramebuffer(GL_FRAMEBUFFER, *fbo);
    glGenRenderbuffers(2, rb);
    for (int i = 0; i < 2; i++) {
        glBindRenderbuffer(GL_RENDERBUFFER, rb[i]);
        glRenderbufferStorage(GL_RENDERBUFFER, i ? GL_DEPTH_COMPONENT24 : GL_RGBA8, w, h);
        glFramebufferRenderbuffer(GL_FRAMEBUFFER, i ? GL_DEPTH_ATTACHMENT : GL_COLOR_ATTACHMENT0,
                                  GL_RENDERBUFFER, rb[i]);
    }
    check_gl("allocate render targets");
    if (glCheckFramebufferStatus(GL_FRAMEBUFFER) != GL_FRAMEBUFFER_COMPLETE)
        fatal("incomplete framebuffer");
    glViewport(0, 0, w, h);
    glEnable(GL_DEPTH_TEST);
    glDisable(GL_DITHER);
    glClearColor(0.012f, 0.024f, 0.055f, 1.f);
}

static GLuint compile(GLenum type, const char *src) {
    GLint ok;
    GLuint shader = glCreateShader(type);
    glShaderSource(shader, 1, &src, NULL);
    glCompileShader(shader);
    glGetShaderiv(shader, GL_COMPILE_STATUS, &ok);
    if (!ok) {
        char log[2048] = {0};
        glGetShaderInfoLog(shader, sizeof(log), NULL, log);
        fprintf(stderr, "glprobe: shader failed: %s\n", log);
        exit(EXIT_FAILURE);
    }
    return shader;
}

static GLuint setup_program(void) {
    GLuint program = glCreateProgram();
    GLuint vs = compile(GL_VERTEX_SHADER, vert), fs = compile(GL_FRAGMENT_SHADER, frag);
    glAttachShader(program, vs);
    glAttachShader(program, fs);
    glLinkProgram(program);
    GLint ok;
    glGetProgramiv(program, GL_LINK_STATUS, &ok);
    if (!ok) {
        char log[2048] = {0};
        glGetProgramInfoLog(program, sizeof(log), NULL, log);
        fprintf(stderr, "glprobe: program failed: %s\n", log);
        exit(EXIT_FAILURE);
    }
    glDeleteShader(vs);
    glDeleteShader(fs);
    glUseProgram(program);
    glUniform1i(glGetUniformLocation(program, "pattern"), 0);
    return program;
}

static void mesh(GLuint *vao, GLuint bo[2], GLuint *texture) {
    struct vertex { float pos[3], normal[3], uv[2]; };
    struct vertex v[(RINGS+1)*(SIDES+1)];
    GLushort idx[INDICES];
    int n = 0;
    for (int i = 0; i <= RINGS; i++) {
        for (int j = 0; j <= SIDES; j++) {
            float u = (float)i/RINGS, t = (float)j/SIDES;
            float a = u*6.283185307f, b = t*6.283185307f;
            float x = cosf(a), y = sinf(a), z = sinf(b), r = cosf(b);
            float d = 0.335f + 0.14f*r;
            int k = i*(SIDES+1) + j;
            v[k] = (struct vertex){{d*x,d*y,0.14f*z}, {x*r,y*r,z}, {u*3.f,t}};
            if (i < RINGS && j < SIDES) {
                int next = k + SIDES + 1;
                idx[n++] = k; idx[n++] = next; idx[n++] = next+1;
                idx[n++] = k; idx[n++] = next+1; idx[n++] = k+1;
            }
        }
    }
    glGenVertexArrays(1, vao);
    glBindVertexArray(*vao);
    glGenBuffers(2, bo);
    glBindBuffer(GL_ARRAY_BUFFER, bo[0]);
    glBufferData(GL_ARRAY_BUFFER, sizeof v, v, GL_STATIC_DRAW);
    glBindBuffer(GL_ELEMENT_ARRAY_BUFFER, bo[1]);
    glBufferData(GL_ELEMENT_ARRAY_BUFFER, sizeof idx, idx, GL_STATIC_DRAW);
    for (unsigned i = 0; i < 3; i++) {
        glEnableVertexAttribArray(i);
        glVertexAttribPointer(i, i == 2 ? 2 : 3, GL_FLOAT, GL_FALSE, sizeof(v[0]),
                              (const void *)(uintptr_t)(i * 3 * sizeof(float)));
    }
    GLubyte data[TEX*TEX*4];
    for (int i = 0; i < TEX*TEX; i++) {
        int light = ((i%TEX)/8 ^ (i/TEX)/8) & 1;
        data[i*4] = data[i*4+1] = data[i*4+2] = light ? 250 : 135;
        data[i*4+3] = 255;
    }
    glGenTextures(1, texture);
    glBindTexture(GL_TEXTURE_2D, *texture);
    glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA8, TEX, TEX, 0, GL_RGBA, GL_UNSIGNED_BYTE, data);
    glGenerateMipmap(GL_TEXTURE_2D);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR_MIPMAP_LINEAR);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR);
}

static uint64_t now_ns(void) {
    struct timespec ts;
    if (clock_gettime(CLOCK_MONOTONIC, &ts)) fatal("clock_gettime failed");
    return (uint64_t)ts.tv_sec * UINT64_C(1000000000) + ts.tv_nsec;
}

static uint64_t render(int frame, GLint pose, int layers) {
    uint64_t start = now_ns();
    glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT);
    /* The second layer moves in front of the first, offset by half
     * a cell. It exercises depth, fill, geometry and texture sampling. */
    for (int z = layers - 1; z >= 0; --z) {
        for (int y = 0; y < ROWS; y++) {
            for (int x = 0; x < COLS; x++) {
                float a = frame * 0.025f + x * 0.22f + y * 0.39f + 1.65f*z;
                glUniform4f(pose, x - (COLS-1)*0.5f + z*0.52f, y - (ROWS-1)*0.5f + z*0.46f,
                            14.5f + 0.9f*sinf(a) + z*2.7f, a);
                glDrawElements(GL_TRIANGLES, INDICES, GL_UNSIGNED_SHORT, NULL);
            }
        }
    }
    glFinish();
    uint64_t end = now_ns();
    check_gl("render");
    return (end-start+500) / 1000;
}

static uint64_t readback(int w, int h) {
    size_t bytes = (size_t)w*h*4, changed = 0;
    uint8_t *rgba = malloc(bytes);
    if (!rgba) fatal("readback allocation failed");
    glReadPixels(0, 0, w, h, GL_RGBA, GL_UNSIGNED_BYTE, rgba);
    check_gl("read pixels");
    uint64_t hash = UINT64_C(14695981039346656037);
    for (size_t i = 0; i < bytes; i++)
        hash = (hash ^ rgba[i]) * UINT64_C(1099511628211);
    for (size_t i = 4; i < bytes; i += 4)
        changed += memcmp(rgba+i, rgba, 3) != 0;
    free(rgba);
    if (changed < bytes / 400) fatal("unexpected blank or nearly uniform image");
    return hash;
}

static void json_string(const GLubyte *s) {
    putchar('"');
    for (; *s; s++) {
        if (*s < 32 || *s > 126 || *s == '"' || *s == 92) printf("\\u%04x", (unsigned)*s);
        else putchar(*s);
    }
    putchar('"');
}

int main(int argc, char **argv) {
    int h = 720, frames = 60, layers = 1;
    for (int i = 1; i < argc; ++i) {
        if (!strcmp(argv[i], "--heavy")) { layers = 2; continue; }
        if (i+1 == argc || !argv[i+1][0] ||
            strspn(argv[i+1], "0123456789") != strlen(argv[i+1]))
            fatal("usage: glprobe [--height 720|1080] [--frames 1..10000]");
        long value = strtol(argv[i+1], NULL, 10);
        if (!strcmp(argv[i], "--height") && (value == 720 || value == 1080)) h = (int)value;
        else if (!strcmp(argv[i], "--frames") && value >= 1 && value <= 10000) frames = (int)value;
        else fatal("invalid argument: expected --height 720|1080 or --frames 1..10000");
        ++i;
    }
    int w = h * 16 / 9;
    uint64_t *samples = calloc((size_t)frames, sizeof *samples);
    if (!samples) fatal("sample allocation failed");
    const char *driver = getenv("MESA_LOADER_DRIVER_OVERRIDE"), *platform;
    int zink = driver && !strcmp(driver, "zink"), core_surfaceless;
    EGLDisplay display = open_display(zink, &platform, &core_surfaceless);
    EGLSurface surface;
    EGLContext context = open_context(display, &surface, zink, core_surfaceless);
    const GLubyte *renderer = glGetString(GL_RENDERER), *version = glGetString(GL_VERSION);
    if (!renderer || !version) fatal("GLES identity unavailable");
    GLuint fbo, rb[2], vao, bo[2], texture;
    target(w, h, &fbo, rb);
    GLuint program = setup_program();
    GLint pose = glGetUniformLocation(program, "pose");
    if (pose < 0) fatal("pose uniform unavailable");
    mesh(&vao, bo, &texture);
    check_gl("setup");
    for (int i = 0; i < WARMUP; i++) render(i, pose, layers);
    for (int i = 0; i < frames; i++) samples[i] = render(i, pose, layers);
    uint64_t hash = readback(w, h);
    printf("{\"heavy\":%s,\"renderer\":", layers == 2 ? "true" : "false"); json_string(renderer);
    printf(",\"api\":\"gles\",\"version\":"); json_string(version);
    printf(",\"egl_platform\":\"%s\",\"egl_surface\":\"%s\"", platform,
           surface == EGL_NO_SURFACE ? "none" : "pbuffer");
    printf(",\"width\":%d,\"height\":%d,\"warmup\":%d,\"draws_per_frame\":%d,"
           "\"triangles_per_frame\":%d,\"samples_us\":[", w, h, WARMUP, layers*COLS*ROWS, layers*COLS*ROWS*INDICES/3);
    for (int i = 0; i < frames; i++) printf("%s%" PRIu64, i ? "," : "", samples[i]);
    printf("],\"checksum\":\"%016" PRIx64 "\"}\n", hash);
    free(samples);
    glDeleteTextures(1, &texture);
    glDeleteVertexArrays(1, &vao);
    glDeleteBuffers(2, bo);
    glDeleteFramebuffers(1, &fbo);
    glDeleteRenderbuffers(2, rb);
    glUseProgram(0);
    glDeleteProgram(program);
    eglMakeCurrent(display, EGL_NO_SURFACE, EGL_NO_SURFACE, EGL_NO_CONTEXT);
    eglDestroyContext(display, context);
    if (surface != EGL_NO_SURFACE) eglDestroySurface(display, surface);
    eglTerminate(display);
    return 0;
}
