#!/bin/sh
# Native ARM64 build. All sources, outputs and the DESTDIR stay under WORK.
set -eu
unset CDPATH
cd -P "$(dirname "$0")"
case "$(uname -m)" in aarch64) ;; *) echo "Für einen nativen ARM64-Build vorgesehen." >&2; exit 1 ;; esac
archive=mesa_25.0.7.orig.tar.xz
printf '%s  %s\n' 592272df3cf01e85e7db300c449df5061092574d099da275d19e97ef0510f8a6 "$archive" | sha256sum --check
work=$(mktemp -d "$PWD/bau.XXXXXXXX")
echo "Arbeitsordner $work"
mkdir "$work/mesa"
tar -xJf "$archive" --strip-components=1 -C "$work/mesa"
patch -d "$work/mesa" -p1 < zge-v3d.patch
for patch_file in v3d.patch v3dv.patch probe-id.patch; do
    patch -d "$work/mesa" -p1 --fuzz=0 < "$patch_file"
done
for test in test_bo.py test_v3d.py test_v3dv.py; do
    python3 -B "$test" "$work/mesa"
done
meson setup "$work/build" "$work/mesa" --prefix=/usr --libdir=lib --buildtype=release \
    -Doptimization=2 -Dc_args=-mcpu=cortex-a76 -Dcpp_args=-mcpu=cortex-a76 \
    -Dgallium-drivers=v3d,vc4,zink -Dvulkan-drivers=broadcom -Dplatforms=x11,wayland \
    -Degl=enabled -Dglx=dri -Dgbm=enabled -Dllvm=disabled '-Dvideo-codecs=[]' \
    -Dvalgrind=disabled -Dlibunwind=disabled -Dlmsensors=disabled \
    -Dgallium-va=disabled -Dgallium-vdpau=disabled -Dbuild-tests=false \
    -Dglvnd=true -Dshared-glapi=enabled -Dxmlconfig=enabled
meson compile -C "$work/build" -j "${JOBS:-2}"
DESTDIR="$work/stage" meson install --no-rebuild -C "$work/build"
python3 -B pack.py "$work/stage" "$work/zge-mesa" strip /usr/lib/aarch64-linux-gnu/libxcb-keysyms.so.1
echo "Neues Paket unter $work/zge-mesa"
