#!/bin/sh
# Stage a removable x86_64 EFI loader, plus the legacy raw-disk boot pieces.
set -eu
dest=${1:?Usage: make-pcboot.sh BOOT-DIRECTORY [KERNEL-ARGS] [BIOS-WORK-DIRECTORY]}
flags=${2:-quiet loglevel=0 logo.nologo vt.global_cursor_default=0 console=tty3 panic=10}
work=${3:-"$dest.bios"}
here=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
if [ -x "$here/pkg/usr/bin/grub-mkimage" ]; then
    export PATH="$here/pkg/usr/bin:$PATH"
    export LD_LIBRARY_PATH="$here/pkg/usr/lib/x86_64-linux-gnu:${LD_LIBRARY_PATH:-}"
    : "${GRUB_DIR:=$here/pkg/usr/lib/grub}"
fi
: "${GRUB_DIR:=/usr/lib/grub}"
mkdir -p "$dest/EFI/BOOT" "$work"
cat > "$work/early.cfg" <<'CFG'
search --no-floppy --file --set=root /zocko.pc
normal /boot.cfg
CFG
printf '%s\n' 'ZOCKO OS / amd64' > "$dest/zocko.pc"
case "$flags" in
    *[!A-Za-z0-9.,=:_' '/+-]*) echo >&2 "Invalid kernel command line"; exit 1;;
esac
cat > "$dest/boot.cfg" <<CFG
# GALAXIO OS
if [ -f /splash.png ]; then
  if loadfont /ascii.pf2; then
    set gfxmode=1280x720,auto
    if terminal_output gfxterm; then
      background_image /splash.png
      clear
    fi
  fi
fi
set gfxpayload=keep
set active=A
set trial=
load_env -f /grubenv active trial
set testing=0
set selected=\$active
if [ "\$trial" = "A" -o "\$trial" = "B" ]; then
  set candidate=\$trial
  set trial=
  if save_env -f /grubenv trial; then
    set selected=\$candidate
    set testing=1
  fi
fi
if linux /\$selected/vmlinuz $flags zocko.slot=\$selected zocko.test=\$testing; then
  if initrd /\$selected/initramfs; then
    boot
  fi
fi
linux /\$active/vmlinuz $flags zocko.slot=\$active
initrd /\$active/initramfs
boot
CFG
if [ -f "$here/splash.png" ]; then
    cp "$here/splash.png" "$dest/splash.png"
fi
if [ -f "$dest/splash.png" ]; then
    cp "${GRUB_FONT:-$GRUB_DIR/../../share/grub/ascii.pf2}" "$dest/ascii.pf2"
fi
grub-script-check "$work/early.cfg"
grub-script-check "$dest/boot.cfg"
build() {
    fmt=$1 out=$2 moddir=$3; shift 3
    grub-mkimage -O "$fmt" -o "$out" -d "$moddir" -p / -c "$work/early.cfg" \
      "$@" part_msdos fat loadenv normal configfile linux search search_fs_file test echo terminal gfxterm gfxterm_background font png
}
build x86_64-efi "$dest/EFI/BOOT/BOOTX64.EFI" "$GRUB_DIR/x86_64-efi" efi_gop efi_uga
python3 "$here/brand-bios.py" "$GRUB_DIR/i386-pc" "$work/i386-pc"
build i386-pc "$work/core.img" "$work/i386-pc" biosdisk vbe vga
cp "$work/i386-pc/boot.img" "$work/boot.img"
