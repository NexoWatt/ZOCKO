// SPDX-License-Identifier: MIT
#include "player.h"
#include <jni.h>
#include <android/native_window_jni.h>
#include <stdlib.h>

JavaVM *zocko_vm;
#define METHOD(type, name) JNIEXPORT type JNICALL Java_org_zocko_launcher_NativePlayerActivity_##name

METHOD(jstring, nativeOpen)(JNIEnv *env, jclass clazz, jint platform, jstring library,
                            jstring game, jstring system, jstring save) {
    if ((*env)->GetJavaVM(env, &zocko_vm) != JNI_OK)
        return (*env)->NewStringUTF(env, "Android-Laufzeit nicht verfügbar.");
    jstring params[] = { library, game, system, save };
    const char *names[4] = {0};
    for (int i = 0; i < 4; i++) {
        names[i] = (*env)->GetStringUTFChars(env, params[i], NULL);
        if (!names[i]) break;
    }
    const char *error = names[3] ?
        player_open(platform, names[0], names[1], names[2], names[3]) : "Speicherfehler.";
    for (int i = 0; i < 4; i++)
        if (names[i]) (*env)->ReleaseStringUTFChars(env, params[i], names[i]);
    if ((*env)->ExceptionCheck(env) || !error) return NULL;
    return (*env)->NewStringUTF(env, error);
}
METHOD(jboolean, nativeTarget)(JNIEnv *env, jclass clazz, jobject surface) {
    ANativeWindow *window = surface ? ANativeWindow_fromSurface(env, surface) : NULL;
    if (surface && !window) return false;
    bool ok = video_target(window);
    if (window) ANativeWindow_release(window);
    return ok;
}
METHOD(jboolean, nativePresent)(JNIEnv *env, jclass clazz) {
    return video_present();
}
METHOD(jboolean, nativeFrame)(JNIEnv *env, jclass clazz, jint buttons, jint lx,
                              jint ly, jint rx, jint ry) {
    int16_t axes[4] = { (int16_t)lx, (int16_t)ly, (int16_t)rx, (int16_t)ry };
    return player_run(buttons, axes);
}
METHOD(jint, nativeAudio)(JNIEnv *env, jclass clazz, jshortArray output) {
    static int16_t pcm[2 * AUDIO_FRAMES];
    size_t frames = player_audio(pcm, (size_t)(*env)->GetArrayLength(env, output) / 2);
    if (frames) (*env)->SetShortArrayRegion(env, output, 0, (jsize)(frames * 2), pcm);
    return (jint)frames * 2;
}
METHOD(jint, nativeRate)(JNIEnv *env, jclass clazz) {
    return player_rate();
}
METHOD(jdouble, nativeFps)(JNIEnv *env, jclass clazz) {
    return player_fps();
}
METHOD(jboolean, nativeOperation)(JNIEnv *env, jclass clazz, jint operation) {
    return player_operation(operation);
}
METHOD(jboolean, nativeCover)(JNIEnv *env, jclass clazz, jintArray output) {
    if ((*env)->GetArrayLength(env, output) != COVER_W * COVER_H) return false;
    uint32_t *pixels = calloc(COVER_W * COVER_H, sizeof(*pixels));
    if (!pixels) return false;
    bool ok = video_cover(pixels);
    if (ok) (*env)->SetIntArrayRegion(env, output, 0, COVER_W * COVER_H, (jint *)pixels);
    free(pixels);
    return ok;
}
METHOD(void, nativeClose)(JNIEnv *env, jclass clazz) {
    player_close();
}
