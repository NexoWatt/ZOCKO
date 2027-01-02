#!/bin/bash
# Keep the boot records of the verified SystemRescue hybrid image.
set -euo pipefail
export LC_ALL=C TZ=UTC SOURCE_DATE_EPOCH=1798905600
export HOME=/nonexistent
umask 022
src=$(cd "$(dirname "$0")" && pwd)
base=$1
fs=$2
image=$3
out=$4
test ! -e "$out"
stage=$(mktemp -d)
trap 'rm -rf -- "$stage"' EXIT
cd "$src"
cp -R live/. "$stage/"
cp ../../linux/update-public.pem "$stage/ZOCKO/"
mkdir -p "$stage/sysresccd/x86_64"
# Copy the large inputs without modifying the originals.
for name in airootfs.sfs airootfs.sha512; do
    cp --reflink=auto "$fs/$name" "$stage/sysresccd/x86_64/"
done
file=ZOCKO-OS-0.12.53-PC-x86_64.img.zst
cp --reflink=auto "$image" "$stage/ZOCKO/$file"
cp "$image.sig" "$stage/ZOCKO/$file.sig"
find "$stage" -type f -exec chmod 0644 {} +
find "$stage" -type d -exec chmod 0755 {} +
xorriso -no_rc -abort_on FAILURE -indev "$base" -outdev "$out" -overwrite on -joliet on \
    -map "$stage" / -volid RESCUE1304 -publisher 'GALAXIO OS' \
    -application_id 'GALAXIO OS PC AK1 Installer R4 - SystemRescue 13.04' \
    -boot_image any replay -boot_image any gpt_disk_guid=3b48dc6a5a767540998ae6824b8aa9f2 \
    -uid 0 -gid 0 -volume_date uuid 2027010216000000 \
    -alter_date_r b =1798905600 / -- -commit -end
test "$(stat -c %s "$out")" -lt 2147483648
sha256sum "$out"
