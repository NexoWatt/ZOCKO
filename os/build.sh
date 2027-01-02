#!/bin/bash
# Host: x86-64 Debian 13. Build in an empty directory on a sparse-file capable filesystem.
set -euo pipefail
export LC_ALL=C.UTF-8
dir=$(cd "$(dirname "$0")" && pwd)
cache=$(realpath -m "${1:?build directory required}")
mkdir -p "$cache"
cd "$dir/.."
python3 -B "$dir/menu/test_hardware_manager.py"
python3 -B "$dir/retro-runtime/test_runtime.py"
python3 -B "$dir/zge/game/test_build.py"
python3 -B "$dir/intro/test_boot.py"
make ui
for arch in x86_64 aarch64; do
    case "$arch" in
      x86_64) model=PC-x86_64;;
      aarch64) model=RPi5-arm64;;
    esac
    work=$cache/work-$arch
    image=$cache/ZOCKO-OS-0.12.51-$model.img
    python3 -B "$dir/packages.py" "$cache" "$arch"
    python3 -B "$dir/ps-pair/build.py" "$cache" "$arch"
    python3 -B "$dir/retro-runtime/build.py" "$cache/$arch" "$cache/retro-runtime"
    if [[ $arch == aarch64 ]]; then
        python3 -B "$dir/steam/arm_index.py" "$cache/retro-runtime/Packages-arm64.xz" "$cache/$arch"
    fi
    if [[ $arch == aarch64 ]]; then python3 -B "$dir/n64.py" "$cache/$arch" "$cache/n64"; fi
    python3 -B "$dir/extra-cores/stage.py" "$cache/$arch" "$cache/retro-archive"
    "$dir/image.sh" "$cache/$arch" "$work" "$image"
    e2fsck -fn "$work/data.ext4"
    python3 -B "$dir/verify.py" "$cache/$arch" "$work" "$image"
    if [[ $arch == aarch64 ]];then sh "$dir/pi/verify-piboot.sh" "$work/boot/A";fi
    python3 -B "$dir/slots.py" "$work" "$arch" "$cache"
    if [[ $arch == x86_64 ]]; then
        zstd -1 --no-progress -T3 -o "$image.zst" "$image"
        zstd -qdc "$image.zst" | cmp - "$image"
    else
        xz -T4 -0 -k "$image"
        xz -dc "$image.xz" | cmp - "$image"
        wide="${image%.img}-ROMs-40GiB.img.xz"
        sha=$(sha256sum < "$image.xz" | cut -d' ' -f1)
        python3 -B "$dir/card/prepare.py" "$image.xz" --sha256 "$sha" --rom-gib 40 --output "$wide"
        python3 -B "$dir/card/verify.py" "$wide" "$image" "$work/boot"
    fi
    # Retain both APK roots for depmod and source matching. The CI runner
    # needs only the validated compressed disk and OTA bundle after this.
    if [[ ${ZOCKO_CI_TRIM:-0} == 1 ]]; then
        rm -rf -- "$cache/retro-runtime/sysroot-$arch"
        rm -- "$image" "$work/rootfs" "$work/boot.fat" "$work/data.ext4"
    fi
done
cd "$cache"
sha256sum ZOCKO-OS-0.12.51-{PC-x86_64.img.zst,RPi5-arm64.img.xz,RPi5-arm64-ROMs-40GiB.img.xz} > ZOCKO-OS-0.12.51-SHA256.txt
