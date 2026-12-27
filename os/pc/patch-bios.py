#!/usr/bin/env python3
"""Install GRUB in an empty MBR boot gap of a freshly built image only."""
import os
from pathlib import Path
import stat
import struct
import sys


def patch(image, stage):
    boot = (stage / 'boot.img').read_bytes()
    core = (stage / 'core.img').read_bytes()
    sectors = (len(core) + 511) // 512
    if len(boot) != 512 or boot[510:] != b'\x55\xaa' or struct.unpack_from('<Q', boot, 92)[0] != 1:
        raise ValueError('Expected i386-pc boot.img with first LBA set to 1')
    start, _, dest = struct.unpack_from('<QHH', core, 500)
    if start != 2 or dest != 0x820 or not 1 < sectors < 2048:
        raise ValueError('Unexpected i386-pc block list or core image size')
    core = bytearray(core.ljust(sectors * 512, b'\0'))
    struct.pack_into('<H', core, 508, sectors - 1)
    if not stat.S_ISREG(image.lstat().st_mode):
        raise ValueError('Target must be a regular image file')
    with os.fdopen(os.open(image, os.O_RDWR | os.O_NOFOLLOW), 'r+b') as f:
        mbr = f.read(512)
        if mbr[510:] != b'\x55\xaa' or any(mbr[:440]) or mbr[450] not in (0x0b, 0x0c, 0xef):
            raise ValueError('Expected a clean MBR with first FAT32 partition')
        starts = [struct.unpack_from('<I', mbr, pos + 8)[0] for pos in range(446, 510, 16) if mbr[pos+4]]
        if min(starts) < 2048 or any(f.read(len(core))):
            raise ValueError('The embedding area must be unused')
        f.seek(512)
        f.write(core)
        f.seek(0)
        f.write(boot[:440])
        f.seek(440)
        if f.read(72) != mbr[440:]:
            raise RuntimeError('MBR partition table changed')


if __name__ == '__main__':
    if len(sys.argv) != 3:
        sys.exit('Usage: patch-bios.py IMAGE-FILE BIOS-WORK-DIRECTORY')
    patch(Path(sys.argv[1]), Path(sys.argv[2]))
