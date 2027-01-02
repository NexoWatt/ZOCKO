#!/bin/bash
# Only public, pinned inputs. Do not mount the checkout writable.
set -euo pipefail
cd "$(dirname "$0")/../.."
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
base=https://github.com/NexoWatt/ZOCKO/releases/download/v0.12.53
file=ZOCKO-OS-0.12.53-PC-x86_64.img.zst
fetch() {
    curl -fsSL --proto '=https' --proto-redir '=https' --retry 4 \
        --connect-timeout 30 --max-time 900 --output "$work/$1" "$2"
}
fetch systemrescue.iso https://fastly-cdn.system-rescue.org/releases/13.04/systemrescue-13.04-amd64.iso
fetch "$file" "$base/$file"
fetch "$file.sig" "$base/$file.sig"
mkdir -p dist
docker build --tag zocko-ak1:0.12.53 - < packaging-tools/ak1/Dockerfile
docker run --rm --network none --cap-drop ALL --security-opt no-new-privileges \
    --user "$(id -u):$(id -g)" --tmpfs /run:rw,nosuid,noexec,size=32m,mode=1777 \
    -v "$PWD:/src:ro" -v "$work:/work" -v "$PWD/dist:/out" zocko-ak1:0.12.53
