#!/bin/sh
# Native Linux build. Requires C11, Vulkan headers/loader, and glslangValidator.
# For cross builds, pass CC plus optional CPPFLAGS, CFLAGS and LDFLAGS.
set -eu
cd "$(dirname "$0")"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
glslangValidator -V --target-env vulkan1.0 --vn cube_vs -o "$tmp/vert.h" cubes.vert >&2
glslangValidator -V --target-env vulkan1.0 --vn cube_fs -o "$tmp/frag.h" cubes.frag >&2
"${CC:-cc}" -std=c11 -O2 -Wall -Wextra -Werror -I"$tmp" ${CPPFLAGS:-} ${CFLAGS:-} \
    vkprobe.c ${LDFLAGS:-} -lvulkan -o "$tmp/probe"
mv "$tmp/probe" "${OUT:-vkprobe}"
