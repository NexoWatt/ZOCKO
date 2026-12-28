#!/bin/sh
# Compile only the additional glibc front end. No chroot or binfmt_misc needed.
set -eu
host=$1
root=$2
export PKG_CONFIG_LIBDIR=$root/usr/lib/$host/pkgconfig:$root/usr/share/pkgconfig
export PKG_CONFIG_SYSROOT_DIR=$root
unset PKG_CONFIG_PATH
flags="--target=$host --sysroot=$root --gcc-install-dir=$root/usr/lib/gcc/$host/14 -fuse-ld=lld-19 -Wno-unused-command-line-argument -Wno-unknown-warning-option"
export CC="clang-19 $flags"
export CXX="clang++-19 $flags -I$root/usr/include/spirv_cross"
export CFLAGS='-O2 -Wno-error=incompatible-function-pointer-types -Wno-error=implicit-function-declaration'
export LDFLAGS="-Wl,-rpath-link,$root/usr/lib/$host -Wl,--as-needed"

while read -r patch; do
    patch --batch -sp1 <"debian/patches/$patch"
done <debian/patches/series

vulkan=--disable-vulkan
case "${3:-desktop}" in
    desktop)
        set -- --enable-glx --enable-spirv_cross
        graphics="OPENGL_CORE GLX"
        if [ "$host" = aarch64-linux-gnu ]; then
            vulkan=--enable-vulkan
            graphics="$graphics VULKAN"
        fi ;;
    gles3)
        # A second executable only for the Pi N64 core. GLX, desktop shaders
        # and GL 1.x are unused here. Keep the GL driver with GLES3 via X/EGL.
        set -- --disable-glx --enable-egl --enable-opengles --enable-opengles3 \
            --disable-opengl1 --disable-opengl_core --disable-slang --disable-glslang --disable-spirv_cross
        graphics="EGL OPENGLES OPENGLES3" ;;
    *) echo "Unknown RetroArch graphics backend" >&2; exit 1 ;;
esac

./configure --host="$host" --prefix=/opt/zocko-retro \
    --enable-x11 --enable-xrandr --enable-udev --enable-pulse --enable-opengl "$@" \
    --enable-rgui --disable-oss --disable-vg --disable-qt --disable-ffmpeg --disable-alsa \
    "$vulkan" --disable-flac --disable-builtinflac --disable-freetype \
    --disable-builtinglslang --disable-cg --disable-wayland --disable-builtinzlib \
    --disable-builtinmbedtls --disable-builtinbearssl --disable-ssl --disable-networking \
    --disable-online_updater --disable-update_assets --disable-discord --disable-ozone \
    --disable-xmb --disable-materialui --disable-pipewire --disable-sdl --disable-sdl2 \
    --disable-jack --disable-v4l2

for flag in X11 UDEV PULSE OPENGL $graphics RGUI DYLIB ZLIB; do
    grep -qx "HAVE_$flag = 1" config.mk || { echo "Missing frontend feature $flag" >&2; exit 1; }
done
# One process per game. Let the OS unload the shared object at exit so that
# pending DOSBox Pure callbacks never jump into a dlclose'd core.
make -s -j4 GIT_VERSION= HAVE_PRESERVE_DYLIB=1
