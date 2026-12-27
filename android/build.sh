#!/usr/bin/env bash
# Lokaler Test-Build mit Bash, zip, JDK 17+ und dem Android SDK.
# Android SDK Platform 35 und Build Tools 35.0.0 installieren.
# ANDROID_HOME auf das SDK-Verzeichnis setzen und bash build.sh [ziel.apk] aufrufen.
# Für stabile Veröffentlichungen die Parameter in packaging-tools/PUBLISH.md setzen.
set -euo pipefail
umask 077
here=$(cd "$(dirname "$0")" && pwd -P)
sdk="${ANDROID_HOME:-${ANDROID_SDK_ROOT:-}}"
if [[ -z "$sdk" ]]; then
    echo "ANDROID_HOME muss auf das Android SDK verweisen." >&2
    exit 2
fi
sdk=$(cd "$sdk" && pwd -P)
tools="$sdk/build-tools/${BUILD_TOOLS_VERSION:-35.0.0}"
platform="$sdk/platforms/android-35/android.jar"
out="${1:-$here/build/ZOCKO-debug.apk}"
if [[ $out != /* ]]; then out="$PWD/$out"; fi
if [[ $out != *.apk ]]; then echo "Zieldatei muss mit .apk enden." >&2; exit 2; fi
if [[ -n ${ZOCKO_KEYSTORE-}${ZOCKO_KEY_ALIAS-}${ZOCKO_KEYSTORE_PASS_FILE-}${ZOCKO_RELEASE_CERT_SHA256-} ]]; then
    [[ ${ZOCKO_KEYSTORE-} == /* && -f ${ZOCKO_KEYSTORE-} &&
       ${ZOCKO_KEYSTORE_PASS_FILE-} == /* && -f ${ZOCKO_KEYSTORE_PASS_FILE-} &&
       -n ${ZOCKO_KEY_ALIAS-} && ${ZOCKO_RELEASE_CERT_SHA256-} =~ ^[0-9a-f]{64}$ ]] ||
        { echo "Unvollständige Release-Signatur. Siehe packaging-tools/PUBLISH.md." >&2; exit 2; }
fi
if [[ -n "${JAVA_HOME:-}" ]]; then export PATH="$JAVA_HOME/bin:$PATH"; fi
for bin in java javac keytool zip; do
    command -v "$bin" >/dev/null || { echo "$bin fehlt im PATH." >&2; exit 2; }
done
for file in "$tools"/{aapt2,d8,zipalign,apksigner,core-lambda-stubs.jar} "$platform" "$here/assets/index.html"; do
    [[ -s "$file" ]] || { echo "Datei fehlt $file" >&2; exit 2; }
done
tmp=$(mktemp -d "${TMPDIR:-/tmp}/zocko.XXXXXXXX")
trap 'rm -rf -- "$tmp"' EXIT
cd "$tmp"
mkdir generated classes dex
arm64="$tmp/runtime/lib/arm64-v8a"
python3 -B "$here/../nativecores/prepare.py" "$arm64" --cache "${ZOCKO_CORE_CACHE:-$HOME/.cache/zocko/libretro}"
bash "$here/native/build.sh" "$arm64"
python3 -B "$here/../windows64/prepare.py" "$tmp/runtime" --cache "${ZOCKO_WIN64_CACHE:-$HOME/.cache/zocko/win64}"
"$tools/aapt2" compile --dir "$here/res" -o resources.zip
"$tools/aapt2" link -I "$platform" --manifest "$here/AndroidManifest.xml" \
    --java generated -A "$here/assets" -o base.apk resources.zip
python3 -B "$here/../windows/prepare.py" "$tmp/runtime/assets/windows" \
    --cache "${ZOCKO_WINDOWS_CACHE:-$HOME/.cache/zocko/boxedwine-26r2}"
mkdir -p runtime/assets/licenses
cp "$here"/../third-party/*.txt "$here/../LICENSE" runtime/assets/licenses/
cp "$here/../windows64/libmap.json" "$here/../windows64/sources.json" runtime/assets/win64/
(cd runtime && zip -q -0 -r ../base.apk assets/windows && zip -q -r ../base.apk lib assets/win64 assets/licenses)
sources=()
while IFS= read -r -d '' file; do sources+=("$file"); done < <(find "$here/src" generated runtime/java -name '*.java' -type f -print0)
javac -source 8 -target 8 -Xlint:-options -proc:none -encoding UTF-8 \
    -bootclasspath "$platform:$tools/core-lambda-stubs.jar" -d classes "${sources[@]}"
(cd classes && zip -qr ../bytecode.jar .)
"$tools/d8" --min-api 26 --lib "$platform" --output dex bytecode.jar
(cd dex && zip -q -0 ../base.apk classes*.dex)
"$tools/zipalign" -P 16 4 base.apk aligned.apk
if [[ -n ${ZOCKO_KEYSTORE-} ]]; then
    sign=(--ks "$ZOCKO_KEYSTORE" --ks-key-alias "$ZOCKO_KEY_ALIAS" --ks-pass "file:$ZOCKO_KEYSTORE_PASS_FILE")
else
    keys="$HOME/.android/zocko-local"
    mkdir -p "$keys"
    if [[ ! -e "$keys/test.p12" ]]; then
        od -An -N 24 -tx1 /dev/urandom | tr -d '[:space:]' > "$keys/test.pass"
        keytool -genkeypair -storetype PKCS12 -keystore "$keys/test.p12" -alias localtest \
            -keyalg RSA -keysize 3072 -dname 'CN=ZOCKO Local Test' -validity 3650 \
            -storepass:file "$keys/test.pass"
    fi
    sign=(--ks "$keys/test.p12" --ks-key-alias localtest --ks-pass "file:$keys/test.pass")
fi
"$tools/apksigner" sign "${sign[@]}" --v4-signing-enabled false --out signed.apk aligned.apk
"$tools/zipalign" -c -P 16 4 signed.apk
"$tools/apksigner" verify --verbose signed.apk
if [[ -n ${ZOCKO_RELEASE_CERT_SHA256-} ]]; then
    actual=$("$tools/apksigner" verify --print-certs signed.apk | sed -n 's/^Signer #[0-9]* certificate SHA-256 digest: //p')
    [[ $actual == "$ZOCKO_RELEASE_CERT_SHA256" ]] || { echo "Unerwartetes Zertifikat." >&2; exit 1; }
fi
mkdir -p "$(dirname "$out")"
install -m 0644 signed.apk "$out"
printf 'APK erstellt %s\n' "$out"
