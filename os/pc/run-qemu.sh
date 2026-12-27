#!/bin/sh
set -eu
mode=${1:?Usage: run-qemu.sh uefi|bios IMAGE-FILE [QEMU OPTIONS...]}
image=${2:?IMAGE-FILE required}
shift 2
here=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
base=/usr
if [ -x "$here/pkg/usr/bin/qemu-system-x86_64" ]; then
    base="$here/pkg/usr"
    export LD_LIBRARY_PATH="$base/lib/x86_64-linux-gnu:${LD_LIBRARY_PATH:-}"
fi
case "$mode" in
    uefi) set -- -drive "if=pflash,unit=0,format=raw,readonly=on,file=$base/share/OVMF/OVMF_CODE_4M.fd" \
        -drive "if=pflash,unit=1,format=raw,snapshot=on,file=$base/share/OVMF/OVMF_VARS_4M.fd" "$@" ;;
    bios) set -- -bios "$base/share/seabios/bios-256k.bin" "$@" ;;
    *) echo >&2 "Use uefi or bios"; exit 1;;
esac
case ${DISK_MODE:-sata} in
    sata) set -- -device ide-hd,drive=os,bootindex=1 "$@" ;;
    usb) set -- -device qemu-xhci -device usb-storage,drive=os,bootindex=1 "$@" ;;
    virtio) set -- -device virtio-blk-pci,drive=os,bootindex=1 "$@" ;;
    *) echo >&2 "Use sata, usb or virtio"; exit 1;;
esac
exec "$base/bin/qemu-system-x86_64" -L "$base/share/seabios" -L "$base/share/qemu" \
    -machine q35 -accel tcg -cpu max -smp "${VCPUS:-3}" -m "${VM_RAM:-2048}" -nic none \
    -display none -no-reboot -vga "${VM_VGA:-std}" \
    -drive "if=none,id=os,file=$image,format=raw,snapshot=on" "$@"
