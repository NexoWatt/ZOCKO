// SPDX-License-Identifier: MIT
#define _GNU_SOURCE
#include "player.h"
#include <dlfcn.h>
#include <fcntl.h>
#include <math.h>
#include <pthread.h>
#include <stdarg.h>
#include <stdatomic.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>
#ifdef __ANDROID__
#include <android/log.h>
#include <jni.h>
extern JavaVM *zocko_vm;
#endif

#define ENTRYPOINTS(X) \
    X(api_version) X(set_environment) X(set_video_refresh) X(set_input_poll) X(set_input_state) \
    X(set_audio_sample) X(set_audio_sample_batch) X(init) X(deinit) X(get_system_info) \
    X(get_system_av_info) X(set_controller_port_device) X(load_game) X(unload_game) X(run) \
    X(serialize_size) X(serialize) X(unserialize) X(get_memory_size) X(get_memory_data) X(reset)
#define DECLARE(name) __typeof__(retro_##name) *name;
static struct { ENTRYPOINTS(DECLARE) } api;

enum { MAX_OPTIONS = 512, MAX_STATE = 96 << 20, MAX_RAM = 16 << 20, MAX_ROM = 128 << 20 };
static struct {
    enum Platform platform;
    void *library;
    char *system, *save, *lib, *game;
    bool initialized, loaded;
    unsigned controller;
    struct retro_game_info info;
    struct retro_frame_time_callback frametime;
    struct retro_system_av_info av;
    struct { char key[128], value[128]; } options[MAX_OPTIONS];
    unsigned option_count;
} session;

static atomic_bool stopped;
static atomic_uint keys;
static atomic_int sticks[4];
static int16_t pcm[2 * AUDIO_FRAMES];
static size_t queued;
static pthread_mutex_t audio_lock = PTHREAD_MUTEX_INITIALIZER;

static void logger(enum retro_log_level level, const char *fmt, ...) {
    if (level < RETRO_LOG_WARN || !fmt) return;
    va_list args;
    va_start(args, fmt);
#ifdef __ANDROID__
    __android_log_vprint(ANDROID_LOG_WARN, "ZockoRetro", fmt, args);
#else
    vfprintf(stderr, fmt, args);
#endif
    va_end(args);
}

static void option(const char *key, const char *value) {
    if (!key || !value || session.option_count >= MAX_OPTIONS) return;
    unsigned i = session.option_count++;
    snprintf(session.options[i].key, sizeof(session.options[i].key), "%s", key);
    snprintf(session.options[i].value, sizeof(session.options[i].value), "%s", value);
    session.options[i].value[strcspn(session.options[i].value, "|")] = 0;
}

static const char *setting(const char *key) {
    if (!key) return NULL;
    if (!strcmp(key, "parallel-n64-gfxplugin")) return "angrylion";
    if (!strcmp(key, "parallel-n64-rspplugin")) return "auto";
    if (!strcmp(key, "pcsx_rearmed_bios")) return "auto";
    if (!strcmp(key, "play_res_multi")) return "1x";
    for (unsigned i = 0; i < session.option_count; i++)
        if (!strcmp(key, session.options[i].key)) return session.options[i].value;
    return NULL;
}

static bool environment(unsigned cmd, void *data) {
    if (cmd == RETRO_ENVIRONMENT_SHUTDOWN) { stopped = true; return true; }
    if (cmd == RETRO_ENVIRONMENT_GET_INPUT_BITMASKS || cmd == RETRO_ENVIRONMENT_SET_HW_SHARED_CONTEXT)
        return true;
    if (!data) return false;
    switch (cmd) {
    case RETRO_ENVIRONMENT_GET_CAN_DUPE:
    case RETRO_ENVIRONMENT_GET_JIT_CAPABLE:
        *(bool *)data = true; return true;
    case RETRO_ENVIRONMENT_GET_OVERSCAN:
    case RETRO_ENVIRONMENT_GET_FASTFORWARDING:
    case RETRO_ENVIRONMENT_GET_VARIABLE_UPDATE:
        *(bool *)data = false; return true;
    case RETRO_ENVIRONMENT_GET_SYSTEM_DIRECTORY:
    case RETRO_ENVIRONMENT_GET_CORE_ASSETS_DIRECTORY:
        *(const char **)data = session.system; return true;
    case RETRO_ENVIRONMENT_GET_SAVE_DIRECTORY:
        *(const char **)data = session.save; return true;
    case RETRO_ENVIRONMENT_GET_LIBRETRO_PATH:
        *(const char **)data = session.lib; return true;
    case RETRO_ENVIRONMENT_GET_LANGUAGE:
        *(unsigned *)data = RETRO_LANGUAGE_GERMAN; return true;
    case RETRO_ENVIRONMENT_GET_LOG_INTERFACE:
        ((struct retro_log_callback *)data)->log = logger; return true;
    case RETRO_ENVIRONMENT_SET_PIXEL_FORMAT: {
        enum retro_pixel_format format = *(enum retro_pixel_format *)data;
        if (format != RETRO_PIXEL_FORMAT_RGB565 && format != RETRO_PIXEL_FORMAT_XRGB8888 &&
            format != RETRO_PIXEL_FORMAT_0RGB1555) return false;
        video_format(format); return true;
    }
    case RETRO_ENVIRONMENT_GET_PREFERRED_HW_RENDER:
        *(unsigned *)data = RETRO_HW_CONTEXT_OPENGLES3; return true;
    case RETRO_ENVIRONMENT_SET_HW_RENDER:
        return video_request(data);
    case RETRO_ENVIRONMENT_SET_GEOMETRY:
        session.av.geometry = *(struct retro_game_geometry *)data;
        video_aspect(session.av.geometry.aspect_ratio); return true;
    case RETRO_ENVIRONMENT_SET_SYSTEM_AV_INFO:
        session.av = *(struct retro_system_av_info *)data;
        video_aspect(session.av.geometry.aspect_ratio); return true;
    case RETRO_ENVIRONMENT_SET_FRAME_TIME_CALLBACK:
        session.frametime = *(struct retro_frame_time_callback *)data; return true;
    case RETRO_ENVIRONMENT_GET_TARGET_REFRESH_RATE:
        *(float *)data = 60.0f; return true;
    case RETRO_ENVIRONMENT_GET_AUDIO_VIDEO_ENABLE:
        *(int *)data = 3; return true;
    case RETRO_ENVIRONMENT_GET_INPUT_MAX_USERS:
        *(unsigned *)data = 1; return true;
    case RETRO_ENVIRONMENT_GET_INPUT_DEVICE_CAPABILITIES:
        *(uint64_t *)data = (1ULL << RETRO_DEVICE_JOYPAD) | (1ULL << RETRO_DEVICE_ANALOG);
        return true;
    case RETRO_ENVIRONMENT_SET_CONTROLLER_INFO: {
        const struct retro_controller_info *port = data;
        // Use the analog variant for PS1, falling back to the standard joypad.
        if (session.platform == PSX)
            for (unsigned i = 0; i < port->num_types; i++)
                if (port->types[i].desc && strcasestr(port->types[i].desc, "dualshock"))
                    session.controller = port->types[i].id;
        return true;
    }
    case RETRO_ENVIRONMENT_GET_CORE_OPTIONS_VERSION:
        *(unsigned *)data = 2; return true;
    case RETRO_ENVIRONMENT_SET_VARIABLES: {
        session.option_count = 0;
        for (const struct retro_variable *v = data; v->key; v++) {
            const char *separator = v->value ? strstr(v->value, "; ") : NULL;
            if (separator) option(v->key, separator + 2);
        }
        return true;
    }
    case RETRO_ENVIRONMENT_SET_CORE_OPTIONS:
    case RETRO_ENVIRONMENT_SET_CORE_OPTIONS_INTL: {
        const struct retro_core_option_definition *v = cmd == RETRO_ENVIRONMENT_SET_CORE_OPTIONS ?
            data : ((struct retro_core_options_intl *)data)->us;
        session.option_count = 0;
        for (; v && v->key; v++) option(v->key, v->default_value ? v->default_value : v->values[0].value);
        return true;
    }
    case RETRO_ENVIRONMENT_SET_CORE_OPTIONS_V2:
    case RETRO_ENVIRONMENT_SET_CORE_OPTIONS_V2_INTL: {
        const struct retro_core_options_v2 *options = cmd == RETRO_ENVIRONMENT_SET_CORE_OPTIONS_V2 ?
            data : ((struct retro_core_options_v2_intl *)data)->us;
        if (!options) return false;
        session.option_count = 0;
        for (const struct retro_core_option_v2_definition *v = options->definitions; v && v->key; v++)
            option(v->key, v->default_value ? v->default_value : v->values[0].value);
        return true;
    }
    case RETRO_ENVIRONMENT_GET_VARIABLE: {
        struct retro_variable *var = data;
        var->value = setting(var->key); return var->value != NULL;
    }
    case RETRO_ENVIRONMENT_SET_INPUT_DESCRIPTORS:
    case RETRO_ENVIRONMENT_SET_SUPPORT_NO_GAME:
    case RETRO_ENVIRONMENT_SET_PERFORMANCE_LEVEL:
    case RETRO_ENVIRONMENT_SET_CORE_OPTIONS_DISPLAY:
        return true;
    default:
        return false;
    }
}

static void poll(void) {}
static int16_t input(unsigned port, unsigned device, unsigned index, unsigned id) {
    if (port) return 0;
    device &= RETRO_DEVICE_MASK;
    if (device == RETRO_DEVICE_JOYPAD) {
        if (id == RETRO_DEVICE_ID_JOYPAD_MASK) return (int16_t)keys;
        return id < 16 ? ((keys >> id) & 1u) : 0;
    }
    if (device == RETRO_DEVICE_ANALOG) {
        if (index < 2 && id < 2) return (int16_t)sticks[index * 2 + id];
        if (index == RETRO_DEVICE_INDEX_ANALOG_BUTTON && id < 16)
            return keys & (1u << id) ? 32767 : 0;
    }
    return 0;
}

// A core may feed audio from a second thread. Never queue beyond one
// bounded native buffer, nor retain stale audio across activity pauses.
static size_t audio(const int16_t *samples, size_t frames) {
    if (!samples || !frames) return 0;
    pthread_mutex_lock(&audio_lock);
    size_t accepted = frames > AUDIO_FRAMES - queued ? AUDIO_FRAMES - queued : frames;
    memcpy(pcm + 2 * queued, samples, accepted * 4);
    queued += accepted;
    pthread_mutex_unlock(&audio_lock);
    return frames;
}
static void sample(int16_t left, int16_t right) {
    const int16_t pair[2] = {left, right};
    audio(pair, 1);
}
size_t player_audio(int16_t *out, size_t frames) {
    pthread_mutex_lock(&audio_lock);
    size_t count = queued < frames ? queued : frames;
    if (out && count) memcpy(out, pcm, count * 4);
    queued = 0;
    pthread_mutex_unlock(&audio_lock);
    return count;
}
double player_fps(void) {
    double fps = session.av.timing.fps;
    return fps >= 10 && fps <= 120 ? fps : 60;
}
int player_rate(void) {
    double rate = session.av.timing.sample_rate;
    return rate >= 8000 && rate <= 192000 ? (int)(rate + .5) : 48000;
}

static bool read_exact(const char *path, void *data, size_t size) {
    int fd = open(path, O_RDONLY | O_NOFOLLOW | O_CLOEXEC);
    if (fd < 0) return false;
    struct stat s;
    bool ok = !fstat(fd, &s) && S_ISREG(s.st_mode) && (size_t)s.st_size == size;
    size_t done = 0;
    while (ok && done < size) {
        ssize_t got = read(fd, (char *)data + done, size - done);
        if (got <= 0) ok = false;
        else done += got;
    }
    close(fd);
    return ok;
}

static bool store(const char *name, const void *data, size_t size) {
    char target[PATH_MAX], tmp[PATH_MAX];
    if (snprintf(target, sizeof(target), "%s/%s", session.save, name) >= (int)sizeof(target) ||
        snprintf(tmp, sizeof(tmp), "%s.part", target) >= (int)sizeof(tmp)) return false;
    int fd = open(tmp, O_WRONLY | O_CREAT | O_TRUNC | O_NOFOLLOW | O_CLOEXEC, 0600);
    if (fd < 0) return false;
    size_t done = 0;
    while (done < size) {
        ssize_t written = write(fd, (const char *)data + done, size - done);
        if (written <= 0) break;
        done += written;
    }
    bool ok = done == size && !fsync(fd);
    if (close(fd) || !ok || rename(tmp, target)) { unlink(tmp); return false; }
    return true;
}

static bool battery(bool write) {
    bool ok = true;
    for (unsigned id = 0; id <= 1; id++) {
        unsigned type = id ? RETRO_MEMORY_RTC : RETRO_MEMORY_SAVE_RAM;
        const char *name = id ? "clock.rtc" : "cartridge.srm";
        size_t size = api.get_memory_size(type);
        void *ram = api.get_memory_data(type);
        if (!ram || !size || size > MAX_RAM) continue;
        if (write) {
            if (!store(name, ram, size)) ok = false;
        } else {
            char path[PATH_MAX];
            snprintf(path, sizeof(path), "%s/%s", session.save, name);
            void *temp = malloc(size);
            if (temp && read_exact(path, temp, size)) memcpy(ram, temp, size);
            free(temp);
        }
    }
    return ok;
}

bool player_operation(int command) {
    if (!session.loaded) return false;
    if (command == FLUSH_RAM) return battery(true);
    if (command == RESET_GAME) { api.reset(); return true; }
    size_t size = api.serialize_size();
    if (!size || size > MAX_STATE) return false;
    void *data = calloc(1, size);
    if (!data) return false;
    bool ok = false;
    if (command == SAVE_STATE)
        ok = api.serialize(data, size) && store("checkpoint.bin", data, size);
    if (command == LOAD_STATE) {
        char path[PATH_MAX];
        snprintf(path, sizeof(path), "%s/checkpoint.bin", session.save);
        ok = read_exact(path, data, size) && api.unserialize(data, size);
    }
    free(data);
    return ok;
}

const char *player_open(enum Platform platform, const char *library, const char *game,
                        const char *system, const char *save) {
    session.platform = platform;
    session.controller = RETRO_DEVICE_JOYPAD;
    session.lib = strdup(library);
    session.game = strdup(game);
    session.save = strdup(save);
    session.system = strdup(system);
    if (!session.lib || !session.game || !session.save || !session.system)
        return "Nicht genügend Arbeitsspeicher.";
    stopped = false;
    // Play! uses this variable for its own Android memory-card/config files.
    // This process belongs only to one title. Never use public device storage.
    if (platform == PS2 && setenv("EXTERNAL_STORAGE", save, 1)) return "Speicherort nicht verfügbar.";
    session.library = dlopen(library, RTLD_NOW | RTLD_LOCAL);
    if (!session.library) {
        logger(RETRO_LOG_ERROR, "%s", dlerror());
        return "Die Software für diese Konsole lässt sich auf diesem Gerät nicht laden.";
    }
#ifdef __ANDROID__
    // Play! spawns a Java-attached worker in retro_init. Its Android
    // libretro build has no JNI_OnLoad, so initialize the pinned SDK explicitly.
    if (platform == PS2) {
        void (*set_vm)(JavaVM *) = dlsym(session.library, "_ZN9Framework7CJavaVM9SetJavaVMEP7_JavaVM");
        if (!set_vm || !zocko_vm) return "Die Android-Anbindung für PlayStation 2 fehlt.";
        set_vm(zocko_vm);
    }
#endif
#define RESOLVE(name) if (!(api.name = dlsym(session.library, "retro_" #name))) \
        return "Der Software für diese Konsole fehlen benötigte Funktionen.";
    ENTRYPOINTS(RESOLVE)
    if (api.api_version() != RETRO_API_VERSION) return "Die Software für diese Konsole passt nicht zu dieser ZOCKO-Version.";
    if (!video_start(platform == PS2)) return platform == PS2 ?
        "Für PlayStation 2 wird OpenGL ES 3.2 benötigt." : "OpenGL ES 3.0 ist nicht verfügbar.";
    api.set_environment(environment);
    api.set_video_refresh(video_feed);
    api.set_input_poll(poll);
    api.set_input_state(input);
    api.set_audio_sample(sample);
    api.set_audio_sample_batch(audio);
    api.init();
    session.initialized = true;
    struct retro_system_info info = {0};
    api.get_system_info(&info);
    session.info.path = session.game;
    if (!info.need_fullpath) {
        struct stat s;
        if (stat(game, &s) || !S_ISREG(s.st_mode) || s.st_size <= 0 || s.st_size > MAX_ROM)
            return "Die Moduldatei ist leer oder zu groß.";
        session.info.size = (size_t)s.st_size;
        session.info.data = malloc(session.info.size);
        if (!session.info.data || !read_exact(game, (void *)session.info.data, session.info.size))
            return "Die Moduldatei konnte nicht gelesen werden.";
    }
    if (stopped || !api.load_game(&session.info))
        return "ZOCKO konnte dieses Spiel nicht öffnen. Prüfe Format und Kompatibilität.";
    session.loaded = true;
    api.get_system_av_info(&session.av);
    if (!video_ready(&session.av.geometry))
        return "Der Grafikmodus des Spiels wird auf diesem Gerät nicht unterstützt.";
    api.set_controller_port_device(0, session.controller);
    battery(false);
    return NULL;
}

bool player_run(unsigned buttons, const int16_t axes[4]) {
    if (!session.loaded || stopped) return false;
    keys = buttons;
    for (int i = 0; i < 4; i++) sticks[i] = axes[i];
    if (session.frametime.callback)
        session.frametime.callback((int64_t)(1000000.0 / player_fps()));
    api.run();
    return !stopped;
}

void player_close(void) {
    if (session.loaded) {
        battery(true);
        api.unload_game();
    }
    video_release();
    if (session.initialized) api.deinit(); // Play! still needs a current GL context during deinit.
    video_stop();
    player_audio(NULL, 0);
    // Keep the module mapped until the private process exits. Some Android
    // cores own TLS destructors that run only after retro_deinit returns.
    free(session.lib);
    free(session.game);
    free(session.system);
    free(session.save);
    free((void *)session.info.data);
    memset(&session, 0, sizeof(session));
    memset(&api, 0, sizeof(api));
}
