/*
 * ZGE 0.4.3, Pi 5 EGL presenter. The launcher selects this DSO only for
 * compatible games. No replacement of system libraries, no GLES redirection.
 *
 * The two Linux targets share LP64. The ELF dependency supplies all original
 * EGL entry points except the few explicitly wrapped below. Lookup through
 * the real handle also works when an engine uses eglGetProcAddress.
 */
#define API __attribute__((visibility("default")))
typedef void *Handle;
typedef void (*Proc)(void);
typedef unsigned int Bool;
typedef unsigned long long Time;
struct TSpec { long sec, nsec; };
extern int clock_gettime(int, struct TSpec *);
extern long write(int, const void *, unsigned long);
extern int snprintf(char *, unsigned long, const char *, ...);
extern const char *getenv(const char *);
extern int strcmp(const char *, const char *);
extern char *strstr(const char *, const char *);
extern void *dlopen(const char *, int);
extern void *dlsym(void *, const char *);
extern Handle eglGetCurrentContext(void);

#define GL_SYNC_GPU_COMMANDS_COMPLETE 0x9117
#define GL_ALREADY_SIGNALED 0x911a
#define GL_TIMEOUT_EXPIRED 0x911b
#define GL_CONDITION_SATISFIED 0x911c
#define GL_RENDERER 0x1f01
#define GL_VERSION 0x1f02
#define LOG(s) ((void)write(2, s "\n", sizeof(s)))
#define READY_STREAK 16u
#define PROBE_INTERVAL 4u
#define MAX_SAMPLES 256u

static Bool (*swap)(Handle, Handle);
static Bool (*make_current)(Handle, Handle, Handle, Handle);
static Bool (*release_thread)(void);
static Proc (*lookup)(const char *);
static int optimize;

__attribute__((constructor))
static void init(void)
{
    Handle real = dlopen(ZGE_BACKEND, 2 /* RTLD_NOW */);
    if (!real) return;
    swap = dlsym(real, "eglSwapBuffers");
    make_current = dlsym(real, "eglMakeCurrent");
    release_thread = dlsym(real, "eglReleaseThread");
    lookup = dlsym(real, "eglGetProcAddress");
    const char *option = getenv("ZGE_OPT");
    optimize = option && !strcmp(option, "1");
}

struct Session {
    Handle context, surface;
    Handle fence[2];
    Handle (*create)(unsigned, unsigned);
    unsigned (*wait)(Handle, unsigned, Time);
    void (*discard)(Handle);
    Time start, last;
    unsigned frames, next;
    unsigned peak;
    unsigned char ready, skip, expired;
    int checked, enabled, warned;
};
static __thread struct Session state;
/* Only intervals inside the first second are stored (at most 10000
 * tenths of a millisecond). The final, potentially longer gap stays wide. */
static __thread unsigned short intervals[MAX_SAMPLES];

/* Discard syncs while the matching GL context is still current. */
static void reset(void)
{
    struct Session *s = &state;
    if (s->context && s->context == eglGetCurrentContext()) {
        for (int i = 0; i < 2; ++i)
            if (s->fence[i]) s->discard(s->fence[i]);
    }
    *s = (struct Session){0};
}

API Bool eglMakeCurrent(Handle display, Handle draw, Handle read, Handle context)
{
    if (context != state.context) reset();
    return make_current && make_current(display, draw, read, context);
}

API Bool eglReleaseThread(void)
{
    reset();
    return release_thread && release_thread();
}

static Time now(void)
{
    struct TSpec ts;
    if (clock_gettime(1 /* CLOCK_MONOTONIC */, &ts)) return 0;
    return (Time)ts.sec * 1000000000ULL + ts.nsec;
}

static void fault(void)
{
    if (!state.warned) LOG("ZGE-EGL fault");
    state.warned = 1;
}

static void identify(Handle context)
{
    struct Session *s = &state;
    s->context = context;
    s->checked = 1;
    const char *(*string)(unsigned) = (void *)lookup("glGetString");
    const char *gpu = string ? string(GL_RENDERER) : 0;
    const char *version = gpu ? string(GL_VERSION) : 0;
    /* A software fallback must never be shown as an active Pi GPU. */
    if (!gpu || !strstr(gpu, "V3D") || !version) {
        fault();
        return;
    }
    int es = strstr(version, "OpenGL ES") != 0;
    if (es) LOG("ZGE-EGL api=GLES");
    else LOG("ZGE-EGL api=OpenGL");
    /* Core sync objects require GLES 3 or desktop OpenGL 3.2 and newer. */
    int sync = es ? (strstr(version, "OpenGL ES 3.") != 0) :
        (version[0] == '4' || (version[0] == '3' && version[1] == '.' && version[2] >= '2'));
    if (optimize && sync) {
        s->create = (void *)lookup("glFenceSync");
        s->wait = (void *)lookup("glClientWaitSync");
        s->discard = (void *)lookup("glDeleteSync");
        s->enabled = s->create && s->wait && s->discard;
    }
    if (s->enabled) LOG("ZGE-EGL active opt=1");
    else LOG("ZGE-EGL active opt=0");
    s->last = s->start = now();
}

/*
 * Always retire a marker two frames after submission. When the GPU keeps
 * up, insert fewer markers, not older ones. A single busy marker restores
 * full sampling. After two successive 1 ms timeouts alternate nonblocking
 * checks with short waits. Keep some backpressure even under prolonged load.
 * No glFinish, forced swap interval, dropped frame or resolution change.
 * The application retains its own GL/EGL error state.
 */
static void pace(struct Session *s)
{
    Handle *slot = &s->fence[s->next];
    s->next ^= 1;
    if (*slot) {
        /* A bounded client wait already returns immediately if signaled.
         * Its result distinguishes an idle GPU from a completed wait. */
        Time budget = s->expired < 2 ? 1000000ULL : s->expired == 2 ? 0 : 250000ULL;
        unsigned result = s->wait(*slot, 0, budget);
        s->discard(*slot);
        *slot = 0;
        if (result == GL_ALREADY_SIGNALED) {
            s->expired = 0;
            if (s->ready < READY_STREAK) ++s->ready;
        } else if (result == GL_CONDITION_SATISFIED || result == GL_TIMEOUT_EXPIRED) {
            s->ready = s->skip = 0;
            if (result == GL_CONDITION_SATISFIED) s->expired = 0;
            else if (s->expired == 3) s->expired = 2;
            else ++s->expired;
        } else {
            s->enabled = 0;
            fault();
            return;
        }
    }
    if (s->skip) {
        --s->skip;
        return;
    }
    *slot = s->create(GL_SYNC_GPU_COMMANDS_COMPLETE, 0);
    if (!*slot) {
        s->enabled = 0;
        fault();
    }
    if (s->ready == READY_STREAK) s->skip = PROBE_INTERVAL - 1;
}

/* Keep the top floor(n / 20) + 1 values sorted in one pass. A value
 * at or below the current cutoff can be skipped, including ties. */
static unsigned p95(unsigned frames, unsigned last)
{
    unsigned count = frames < MAX_SAMPLES ? frames : MAX_SAMPLES;
    unsigned slot = (frames - 1) % MAX_SAMPLES;
    unsigned below = count / 20;
    unsigned top[MAX_SAMPLES / 20 + 1] = {0};
    for (unsigned i = 0; i < count; ++i) {
        unsigned value = i == slot ? last : intervals[i];
        if (value <= top[0]) continue;
        unsigned j = 0;
        while (j < below && top[j + 1] < value) {
            top[j] = top[j + 1];
            ++j;
        }
        top[j] = value;
    }
    return top[0];
}

static void sample(struct Session *s)
{
    Time t = now();
    if (!s->start || t < s->last || t - s->last > 60000000000ULL) {
        s->last = s->start = t;
        s->frames = s->peak = 0;
        return;
    }
    unsigned gap = (unsigned)((t - s->last + 50000ULL) / 100000ULL);
    /* Include every interval, even if the P95 ring wraps before this report. */
    if (gap > s->peak) s->peak = gap;
    s->last = t;
    Time elapsed = t - s->start;
    ++s->frames;
    if (elapsed < 1000000000ULL) {
        intervals[(s->frames - 1) % MAX_SAMPLES] = (unsigned short)gap;
        return;
    }
    /* Report actual successful swaps, not the display refresh rate. */
    Time fps10 = (s->frames * 10000000000ULL + elapsed / 2) / elapsed;
    char line[96];
    unsigned ms10 = p95(s->frames, gap);
    int n = snprintf(line, sizeof(line),
                     "ZGE-EGL fps=%llu.%llu\nZGE-EGL p95=%u.%u\nZGE-EGL peak=%u.%u\n",
                     fps10 / 10, fps10 % 10, ms10 / 10, ms10 % 10, s->peak / 10, s->peak % 10);
    if (n > 0 && (unsigned)n < sizeof(line)) (void)write(2, line, (unsigned)n);
    s->frames = s->peak = 0;
    s->start = t;
}

API Bool eglSwapBuffers(Handle display, Handle surface)
{
    Handle context = eglGetCurrentContext();
    if (context != state.context || surface != state.surface) {
        reset();
        state.context = context;
        state.surface = surface;
    }
    if (state.enabled && !state.warned) pace(&state);
    Bool ok = swap ? swap(display, surface) : 0;
    if (!ok) {
        fault();
        return ok;
    }
    if (lookup && context && !state.warned) {
        if (!state.checked) identify(context);
        else sample(&state);
    }
    return ok;
}

API Proc eglGetProcAddress(const char *name)
{
    if (!lookup || !name) return 0;
    if (!strcmp(name, "eglSwapBuffers")) return (Proc)eglSwapBuffers;
    if (!strcmp(name, "eglMakeCurrent")) return (Proc)eglMakeCurrent;
    if (!strcmp(name, "eglReleaseThread")) return (Proc)eglReleaseThread;
    if (!strcmp(name, "eglGetProcAddress")) return (Proc)eglGetProcAddress;
    return lookup(name);
}
