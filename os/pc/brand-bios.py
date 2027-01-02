#!/usr/bin/env python3
"""Stage Debian GRUB 2.12 i386-pc modules, adapting only the three status strings."""
from pathlib import Path
import sys
import shutil

source, dest = map(Path, sys.argv[1:])
# The legacy loader prints two consecutive, fixed-width strings (5 + 7 bytes).
changes = {
    'boot.img': (b'GRUB \0', b'GALAX\0'),
    'diskboot.img': (b'loading\0', b'IO OS  \0'),
    'kernel.img': (b'Welcome to GRUB!\n\n\0', b'                \n\n\0'),
}
shutil.copytree(source, dest, dirs_exist_ok=True)
for name, (old, new) in changes.items():
    f = dest / name
    data = f.read_bytes()
    if data.count(old) == 1 and len(old) == len(new):
        f.write_bytes(data.replace(old, new))
    else:
        print(f'{name}: keeping original GRUB message', file=sys.stderr)
