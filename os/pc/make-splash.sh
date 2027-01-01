#!/bin/sh
# Compose the boot screen from the same two paths as the launcher.
set -eu
design=${1:?Usage: make-splash.sh PATH-TO-design OUTPUT.png}
out=${2:?PNG destination required}
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
(
cat <<'SVG'
<svg xmlns="http://www.w3.org/2000/svg" width="1920" height="1080" viewBox="0 0 1280 720">
  <rect width="1280" height="720" fill="#070b13"/>
  <g transform="translate(640 314) scale(.257) translate(-634.5 -531.5)">
SVG
sed -e 's/^.*<path/<path/' -e 's@</svg>@@' "$design/mark.svg"
cat <<'SVG'
  </g>
  <g transform="translate(610 431) scale(.227) translate(-626.5 -934.5)">
SVG
sed -e 's/^.*<path/<path/' -e 's@</svg>@@' "$design/type.svg"
cat <<'SVG'
  </g>
SVG
sed '1d;$d' "$(dirname "$0")/../intro/badge.svg"
cat <<'SVG'
</svg>
SVG
) > "$tmp/splash.svg"
inkscape "$tmp/splash.svg" --export-type=png --export-filename="$tmp/splash.png"
convert "$tmp/splash.png" -strip -depth 8 -interlace none "PNG24:$out"
