#!/bin/sh
# For use in the unpacked source ZIP. Never runs as part of OS startup.
set -eu
cd "$(dirname "$0")"
sha256sum --check SHA256SUMS
export platform=unix CC=gcc CXX=g++
target=${1:-native}
if [ "$target" != native ]; then
    case "$target" in
        x86_64|aarch64) host="$target-linux-gnu" ;;
        *) exit 1 ;;
    esac
    root=${2:?Debian Trixie sysroot required}
    flags="--target=$host --sysroot=$root --gcc-install-dir=$root/usr/lib/gcc/$host/14"
    flags="$flags -fuse-ld=lld-19 -Wl,-s -Wno-unused-command-line-argument -Wno-unknown-warning-option"
    export CC="clang-19 $flags"
    export CXX="clang++-19 $flags"
fi
mkdir -p built
while read -r hash file; do
    test -n "$hash"
    case "$file" in
        pcsx_rearmed-*.tar.gz)
            name=pcsx_rearmed; path=.
            cpu="$target"
            if [ "$cpu" = native ]; then cpu=$(uname -m); fi
            # Makefile.libretro normally guesses from the first word of CC.
            # With Clang that would select the build host for both targets.
            set -- -f Makefile.libretro ARCH_DETECTED="$cpu" ARCH="$cpu" \
                GIT_VERSION=e18c574 HAVE_PHYSICAL_CDROM=0
            case "$cpu" in
                aarch64) set -- "$@" DYNAREC=ari64 ;;
                x86_64) set -- "$@" DYNAREC=0 CFLAGS_GPU_NEON=-msse2 ;;
                *) echo "Unsupported PCSX architecture: $cpu" >&2; exit 1 ;;
            esac ;;
        a5200-*.tar.gz) name=a5200; path=.; set -- 'GIT_VERSION=" 5ebcb90"' ;;
        gearcoleco-*.tar.gz) name=gearcoleco; path=platforms/libretro; set -- GIT_VERSION=1.8.3-8-gd3b027e ;;
        dosbox_pure-*.tar.gz) name=dosbox_pure; path=.; set -- ;;
        *) exit 1 ;;
    esac
    src=$(mktemp -d "built/$name.XXXXXXXX")
    tar -xzf "$file" -C "$src" --strip-components=1
    # 16 KiB alignment also covers 4 KiB kernels on Raspberry Pi 5.
    if [ "$name" = dosbox_pure ] && [ "$target" = aarch64 ]; then
        set -- "$@" CPUFLAGS=-DPAGESIZE=16384
    fi
    make -s -C "$src/$path" -j"${JOBS:-4}" CC="$CC" CXX="$CXX" STRIPCMD=true "$@" </dev/null
    so=${name}_libretro.so
    if [ "$target" = native ]; then
        strip --strip-unneeded -o "built/$so" "$src/$path/$so"
    else
        cp "$src/$path/$so" "built/$so"
    fi
    echo "built/$so"
done < SHA256SUMS
