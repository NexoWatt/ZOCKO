#!/bin/bash
# Called with a fresh package root and working directory by build.sh.
set -euo pipefail
dir=$(cd "$(dirname "$0")" && pwd)
root=$(realpath "$1")
work=$(realpath -m "$2")
img=$3
test ! -e "$img"
mkdir -p "$work"
python3 -B "$dir/stage.py" "$root"
if [[ ${root##*/} == x86_64 && ! -d "$work/early" ]]; then
    python3 -B "$dir/pc/compact.py" "$root" "$work"
fi
python3 -B "$dir/ramdisk.py" "$root" "$work"
python3 -B "$dir/inventory.py" "$root" "$work"
if [[ ${root##*/} == x86_64 ]]; then
    cp "${GRUB_COPYRIGHT:-/usr/share/doc/grub-common/copyright}" "$work/GRUB.txt"
    cp /usr/share/common-licenses/GPL-3 "$work/GPL-3.txt"
fi
"$dir/squash" "$root" "$work/rootfs"
python3 -B "$dir/disk.py" "$root" "$work" "$img"
