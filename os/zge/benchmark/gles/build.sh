#!/bin/sh
# Native build on Raspberry Pi OS with build-essential, libegl-dev, libgles-dev.
# Optional output path as first argument. Standard toolchain flags supported.
set -eu
cd "$(dirname "$0")"
# shellcheck disable=SC2086
"${CC:-cc}" -std=c11 -O2 -Wall -Wextra ${CPPFLAGS:-} ${CFLAGS:-} \
    glprobe.c ${LDFLAGS:-} ${LIBS:--lEGL -lGLESv2 -lm} -o "${1:-glprobe}"
