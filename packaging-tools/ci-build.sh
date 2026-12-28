#!/usr/bin/env bash
# Build on disposable Linux runners. No signing material, upload or publication.
set -euo pipefail
export LC_ALL=C.UTF-8 PYTHONDONTWRITEBYTECODE=1
cd "$(dirname "$0")/.."
mode=${1:-}
if [[ $mode == refresh-android ]]; then
    # After the independent signing step. Only reads the local APK + source kit.
    exec python3 -B packaging-tools/ci-build-inputs.py refresh-android
fi
if [[ $mode != apps && $mode != os ]]; then
    echo "Usage: bash packaging-tools/ci-build.sh apps|os|refresh-android" >&2
    exit 2
fi
if [[ -n ${ZOCKO_UPDATE_KEY:-}${ZOCKO_KEYSTORE:-}${ZOCKO_KEY_ALIAS:-}${ZOCKO_KEYSTORE_PASS_FILE:-} ||
      -n ${ZOCKO_SIGNING_ZIP_B64:-}${ZOCKO_SIGNING_PASSWORD:-} ]]; then
    echo 'Builds must run separately from release signing.' >&2
    exit 1
fi
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
version=$(python3 -B -c "import sys; sys.path.insert(0,'packaging-tools'); import publish; print(publish.version()[0])")
mkdir -p dist
if [[ -n $(ls -A dist) ]]; then
    echo 'Use an empty dist directory for each build job.' >&2
    exit 1
fi

if [[ $mode == apps ]]; then
    : "${ANDROID_HOME:?Android SDK missing}"
    export BUILD_TOOLS_VERSION=35.0.0
    export ANDROID_NDK_HOME="$ANDROID_HOME/ndk/27.3.13750724"
    if [[ -n ${JAVA_HOME_17_X64:-} ]]; then
        export JAVA_HOME="$JAVA_HOME_17_X64"
        export PATH="$JAVA_HOME/bin:$PATH"
    fi
    if [[ ! -x "$ANDROID_HOME/build-tools/$BUILD_TOOLS_VERSION/apksigner" ||
          ! -s "$ANDROID_HOME/platforms/android-35/android.jar" ||
          ! -x "$ANDROID_NDK_HOME/toolchains/llvm/prebuilt/linux-x86_64/bin/aarch64-linux-android26-clang" ]]; then
        sdkmanager --sdk_root="$ANDROID_HOME" 'platforms;android-35' 'build-tools;35.0.0' 'ndk;27.3.13750724'
    fi
    for cmd in javac zip zstd keytool dpkg-deb; do command -v "$cmd" >/dev/null; done
    export ZOCKO_CI_RUNTIME_DIR="$tmp"
    export ZOCKO_CORE_CACHE="$tmp/cores" ZOCKO_WIN64_CACHE="$tmp/win64" ZOCKO_WINDOWS_CACHE="$tmp/win32"
    python3 -B packaging-tools/ci-build-inputs.py apps "$tmp"
    bash android/ci-build.sh --test
    make deb sd
    python3 -B packaging-tools/linux_zip.py dist
    cmp "dist/ZOCKO-SD-$version.zip" web/starter.zip
else
    # Debian bootloader binaries and their corresponding source packages travel together.
    # Run as the host user, without host credentials, mounted devices or privileged mode.
    docker build --no-cache --iidfile "$tmp/image" - < packaging-tools/ci-build-os.Dockerfile
    mkdir -p "$tmp/work/src"
    cp -a -- Makefile LICENSE SPIELE.md build.py game.js main.js updates.js android design fonts linux \
        nativecores os packaging-tools retro third-party windows windows64 "$tmp/work/src/"
    docker run --rm --user "$(id -u):$(id -g)" --cap-drop=ALL --security-opt=no-new-privileges \
        --volume "$tmp/work:/work" --workdir /work/src "$(cat "$tmp/image")" bash -euo pipefail -c '
            export HOME=/work PATH="/sbin:/usr/sbin:$PATH" LC_ALL=C.UTF-8 PYTHONDONTWRITEBYTECODE=1
            python3 -B packaging-tools/ci-build-inputs.py os /work
            ZOCKO_CI_TRIM=1 bash os/build.sh /work/cache
            python3 -B os/sources.py --pc /work/cache/x86_64 --pi /work/cache/aarch64 \
                --repo /work/cache/repo --cache /work/sources --debian-apt
        '
    for file in PC-x86_64.img.zst RPi5-arm64.img.xz RPi5-arm64-ROMs-40GiB.img.xz PC-x86_64.ota.zip RPi5-arm64.ota.zip; do
        mv "$tmp/work/cache/ZOCKO-OS-$version-$file" dist/
    done
    mv "$tmp/work/src/dist/ZOCKO-OS-Quellen.zip" dist/
fi
sha256sum dist/*
