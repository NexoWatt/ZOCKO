#!/usr/bin/env bash
# Build the arm64-v8a libretro frontend. No downloaded or user-selected code
# is compiled here. Only the three cores packaged by the APK may be loaded.
set -euo pipefail
out="${1:?Zielordner für arm64-v8a fehlt}"
here=$(cd "$(dirname "$0")" && pwd -P)
ndk="${ANDROID_NDK_HOME:-${ANDROID_NDK_ROOT:-}}"
case "$(uname -s)" in
  Linux) host=linux-x86_64 ;;
  Darwin) host=darwin-x86_64 ;;
  *) echo "Android NDK unter Linux oder macOS erforderlich." >&2; exit 2 ;;
esac
cc="$ndk/toolchains/llvm/prebuilt/$host/bin/aarch64-linux-android26-clang"
[[ -x "$cc" ]] || { echo "ANDROID_NDK_HOME muss auf Android NDK r27 oder neuer verweisen." >&2; exit 2; }
mkdir -p "$out"
"$cc" -std=gnu11 -O2 -Wall -Wextra -Werror -Wno-unused-parameter \
  -fvisibility=hidden -fstack-protector-strong -D_FORTIFY_SOURCE=2 -fPIC -shared \
  "$here/player.c" "$here/video.c" "$here/jni.c" \
  -Wl,-soname,libzockoretro.so -Wl,-z,max-page-size=16384 -Wl,-z,relro,-z,now,-z,noexecstack \
  -Wl,--no-undefined -Wl,--strip-all -lEGL -lGLESv3 -landroid -llog -ldl -lm \
  -o "$out/libzockoretro.so"
