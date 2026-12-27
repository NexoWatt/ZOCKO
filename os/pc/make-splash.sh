#!/bin/sh
# Compose the boot screen from the same two paths as the launcher.
set -eu
design=${1:?Usage: make-splash.sh PATH-TO-design OUTPUT.png}
out=${2:?PNG destination required}
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
(
cat <<'SVG'
<svg xmlns="http://www.w3.org/2000/svg" width="1280" height="720" viewBox="0 0 1280 720">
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
  <g transform="translate(746 431) skewX(-15)">
    <rect x="-2" y="-20" width="65" height="40" rx="7" fill="#dfff54"/>
    <g fill="#070b13" fill-rule="evenodd">
      <path d="M15-11 H23 Q29-11 29-5 V5 Q29 11 23 11 H15 Q9 11 9 5 V-5 Q9-11 15-11Z M17-5 Q16-5 16-4 V4 Q16 5 17 5 H21 Q22 5 22 4 V-4 Q22-5 21-5Z"/>
      <path d="M50-11 H38 Q32-11 32-5 V-2 Q32 2 37 2.5 L43 3 Q44 3 44 4 Q44 5 43 5 H32 V11 H45 Q51 11 51 5 V2 Q51-2 46-2.5 L40-3 Q39-3 39-4 Q39-5 40-5 H50Z"/>
    </g>
  </g>
</svg>
SVG
) > "$tmp/splash.svg"
inkscape "$tmp/splash.svg" --export-type=png --export-filename="$tmp/splash.png"
convert "$tmp/splash.png" -strip -depth 8 -interlace none "PNG24:$out"
