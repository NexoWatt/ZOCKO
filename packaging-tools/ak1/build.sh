#!/bin/bash
set -euo pipefail
export LC_ALL=C TZ=UTC
umask 022
src=$(cd "$(dirname "$0")" && pwd)
key="$src/../../linux/update-public.pem"
pc="$PWD/ZOCKO-OS-0.12.53-PC-x86_64.img.zst"
iso=/out/ZOCKO-OS-0.12.53-PC-AK1-Installer-r4.iso
check_sha() { printf '%s  %s\n' "$1" "$2" | sha256sum --check; }
check_sha 96de2e687062d7aacedac1304ebc124e7eeb49e5dc0597fa38814e317789f96d "$key"
check_sha 17acefb246e7dd4d07b2c96e8696835a82a9fa271bcf77fabf0da6d4f522fdf2 "$pc"
check_sha 59ad3aea570771db20c76858f784c42f5de87a587daf83fcffbb5724355a99b3 "$pc.sig"
openssl dgst -sha256 -verify "$key" -signature "$pc.sig" "$pc"
python3 -B "$src/tests/check.py"
python3 -B "$src/tests/growth.py"
bash "$src/slim.sh" "$PWD/systemrescue.iso" "$PWD/compact"
check_sha 306ae77f4b3e9736e7221a6397aac34705956ea76968abccecde2f9a426979bc compact/airootfs.sfs
python3 -IB "$src/tests/dependencies.py" compact/airootfs.sfs
bash "$src/master.sh" "$PWD/systemrescue.iso" "$PWD/compact" "$pc" "$iso"
python3 -IB "$src/verify_iso.py" "$iso" "$pc" compact
