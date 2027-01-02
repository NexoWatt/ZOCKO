#!/bin/sh
# Export the actual last animation frame, without GTK or audio.
set -eu
design=${1:?Usage: make-splash.sh PATH-TO-design OUTPUT.png}
out=${2:?PNG destination required}
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
python3 -IB - "$(dirname "$0")/../intro" "$design" > "$tmp/splash.svg" <<'PY'
from pathlib import Path
import sys
sys.path.insert(0, str(Path(sys.argv[1]).resolve()))
import boot

art = boot.artwork(Path(sys.argv[2]))
sys.stdout.buffer.write(boot.frame(boot.DURATION, art, 1920, 1080))
PY
inkscape "$tmp/splash.svg" --export-type=png --export-filename="$tmp/splash.png"
convert "$tmp/splash.png" -strip -depth 8 -interlace none "PNG24:$out"
