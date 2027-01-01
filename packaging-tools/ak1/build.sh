#!/bin/bash
set -euo pipefail
export LC_ALL=C TZ=UTC
umask 022
src=$(cd "$(dirname "$0")" && pwd)
key="$src/../../linux/update-public.pem"
pc="$PWD/ZOCKO-OS-0.12.43-PC-x86_64.img.zst"
iso=/out/ZOCKO-OS-0.12.43-AK1-Installer-r2.iso
check_sha() { printf '%s  %s\n' "$1" "$2" | sha256sum --check; }
check_sha 96de2e687062d7aacedac1304ebc124e7eeb49e5dc0597fa38814e317789f96d "$key"
check_sha d362c63b799d92a58df84bd0348108e4d2f8a0985528777b0ea2fc9a78e48a71 "$pc"
check_sha 7d8614fd7a84d3209efd7db923aad691beea7e250cca5366d96d47e7bbf14dfc "$pc.sig"
openssl dgst -sha256 -verify "$key" -signature "$pc.sig" "$pc"
python3 -B "$src/tests/check.py"
python3 -B "$src/tests/growth.py"
bash "$src/slim.sh" "$PWD/systemrescue.iso" "$PWD/compact"
check_sha 306ae77f4b3e9736e7221a6397aac34705956ea76968abccecde2f9a426979bc compact/airootfs.sfs
python3 -IB "$src/tests/dependencies.py" compact/airootfs.sfs
bash "$src/master.sh" "$PWD/systemrescue.iso" "$PWD/compact" "$pc" "$iso"
python3 -IB "$src/verify_iso.py" "$iso" "$pc" compact
