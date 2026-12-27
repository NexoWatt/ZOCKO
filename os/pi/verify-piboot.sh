#!/bin/sh
# Usage: verify-piboot.sh STAGED_OR_EXTRACTED_FAT_DIRECTORY
# Needs fdtget + fdtoverlay (device-tree-compiler) on the build host.
set -eu
cd "$1"
test -s kernel_2712.img
test -s initramfs
test -s cmdline.txt
test -s overlays/README
test "$(wc -l < cmdline.txt)" -eq 1
grep -qx 'initramfs initramfs followkernel' config.txt
grep -qx 'kernel=kernel_2712\.img' config.txt
grep -qx 'dtparam=krnbt=on' config.txt
grep -qx 'dtoverlay=vc4-kms-v3d' config.txt
test ! -e pieeprom.upd
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
mapping=$(fdtget overlays/overlay_map.dtb /vc4-kms-v3d bcm2712)
test "$mapping" = vc4-kms-v3d-pi5
for model in bcm2712-rpi-5-b bcm2712-d-rpi-5-b bcm2712d0-rpi-5-b; do
    fdtoverlay -i "$model.dtb" -o "$tmp/merged.dtb" "overlays/$mapping.dtbo"
    for node in v3d vc4 hdmi0 hdmi1; do
        path=$(fdtget "$tmp/merged.dtb" /__symbols__ "$node")
        test "$(fdtget "$tmp/merged.dtb" "$path" status)" = okay
    done
    uart=$(fdtget "$tmp/merged.dtb" /__symbols__ uarta)
    test "$(fdtget "$tmp/merged.dtb" "$uart" status)" = okay
    test "$(fdtget "$tmp/merged.dtb" "$uart/bluetooth" compatible)" = brcm,bcm43438-bt
    fdtget "$tmp/merged.dtb" /__overrides__ krnbt >/dev/null
    echo "$model: KMS overlay applied, V3D/VC4, HDMI 0/1 and Bluetooth UART present"
done
