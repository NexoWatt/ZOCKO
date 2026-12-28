#!/usr/bin/env bash
# Erzeugt und prüft Android-Releasepakete. Führt keinen Upload aus.
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
: "${ANDROID_HOME:?Android SDK mit Plattform 35 fehlt}"
: "${ANDROID_NDK_HOME:?Android NDK r27d fehlt}"
temp=$(mktemp -d)
trap 'rm -rf -- "$temp"' EXIT
if [[ $# == 1 && $1 == --test ]]; then
    # Never use the publisher identity or persist the disposable CI key.
    unset ZOCKO_KEYSTORE ZOCKO_KEY_ALIAS ZOCKO_KEYSTORE_PASS_FILE ZOCKO_RELEASE_CERT_SHA256
    export HOME="$temp/home"
    mkdir "$HOME"
elif [[ $# == 0 ]]; then
    : "${ZOCKO_KEYSTORE:?Kein Freigabeschlüssel hinterlegt}"
    : "${ZOCKO_KEY_ALIAS:?Kein Schlüsselalias hinterlegt}"
    : "${ZOCKO_KEYSTORE_PASS_FILE:?Keine Passwortdatei hinterlegt}"
    : "${ZOCKO_RELEASE_CERT_SHA256:?Kein Freigabefingerabdruck hinterlegt}"
else
    echo 'Usage: bash android/ci-build.sh [--test]' >&2
    exit 2
fi
tools="$ANDROID_HOME/build-tools/${BUILD_TOOLS_VERSION:-35.0.0}"
version=$(python3 - <<'PY'
import re, xml.etree.ElementTree as ET
version = ET.parse('android/AndroidManifest.xml').getroot().get('{http://schemas.android.com/apk/res/android}versionName')
if not re.fullmatch(r'\d+\.\d+\.\d+',version): raise ValueError(version)
print(version)
PY
)
if [[ -z "${JSON_JAR:-}" ]]; then
    JSON_JAR=$temp/json.jar
    artifact=org/json/json/20250517/json-20250517.jar
    # A rate-limited mirror may leave a partial response. Only promote a
    # successful transfer, then enforce the same pin as for offline builds.
    for mirror in https://repo.maven.apache.org/maven2 \
                  https://maven-central.storage-download.googleapis.com/maven2 \
                  https://repo1.maven.org/maven2; do
        if curl -fsS --proto '=https' --connect-timeout 10 --max-time 45 \
                -o "$JSON_JAR.part" "$mirror/$artifact"; then
            mv "$JSON_JAR.part" "$JSON_JAR"
            break
        fi
    done
    if [[ ! -f "$JSON_JAR" ]]; then
        echo 'org.json konnte von keinem Maven-Server geladen werden.' >&2
        exit 1
    fi
fi
json_digest=$(sha256sum < "$JSON_JAR")
if [[ ${json_digest%% *} != 3ea61b2a06e31edf1c91134fe9106b0ebb16628be169f3db75bc7a2b06b45796 ]]; then
    echo 'Die SHA-256-Prüfsumme von org.json stimmt nicht.' >&2
    exit 1
fi
make ui test-java
python3 -B android/tests/check_webscreen.py
javac -encoding UTF-8 -cp "$JSON_JAR" -d "$temp" \
    android/src/org/zocko/launcher/GitHubRelease.java android/tests/org/zocko/launcher/GitHubReleaseTest.java
java -ea -cp "$temp:$JSON_JAR" org.zocko.launcher.GitHubReleaseTest

apk="ZOCKO-$version.apk"
python3 -B nativecores/prepare.py "$temp/cores" --bundle "$temp/ZOCKO-Android-Kerne.zip"
python3 -B nativecores/check.py
bash android/build.sh "$temp/$apk"
python3 -B windows64/tests/check_assets.py "$temp/$apk"
python3 -B android/runtime_sources.py "$temp/$apk" "$temp/ZOCKO-Android-Quellen.zip"
"$tools/aapt2" dump badging "$temp/$apk" > "$temp/manifest.txt"
grep -Fq "package: name='org.zocko.launcher'" "$temp/manifest.txt"
grep -Fq "versionName='$version'" "$temp/manifest.txt"
"$tools/apksigner" verify --print-certs "$temp/$apk" > "$temp/certs.txt"
if [[ ${1:-} == --test ]]; then
    grep -Fq 'CN=ZOCKO Local Test' "$temp/certs.txt"
elif grep -Fq 'CN=ZOCKO Local Test' "$temp/certs.txt"; then
    echo 'Eine lokale Testsignatur wird nicht veröffentlicht.' >&2
    exit 1
fi
mkdir -p dist
install -m 0644 "$temp/$apk" "$temp/ZOCKO-Android-Kerne.zip" "$temp/ZOCKO-Android-Quellen.zip" dist/
sha256sum "dist/$apk" dist/ZOCKO-Android-{Kerne,Quellen}.zip
