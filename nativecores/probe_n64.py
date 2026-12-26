"""Generate ZOCKO's own emulator test cartridge without third-party games or firmware."""
import argparse
from pathlib import Path
import struct


def cartridge():
    """Run a small original MIPS program in boot memory and display three colour bands."""
    rom = bytearray(1024 * 1024)
    code = []

    def load(register, value):
        # lui and ori
        code.append(0x3c000000 | register << 16 | (value >> 16))
        code.append(0x34000000 | register << 21 | register << 16 | (value & 65535))

    def store(register, base, offset):
        code.append(0xac000000 | register << 16 | base << 21 | offset)

    struct.pack_into('>IIII', rom, 0, 0x80371240, 15, 0x80000400, 0)
    rom[32:52] = b'ZOCKO COLOR BARS    '
    rom[59:63] = b'NZKE'
    # A test frontend may also verify the marker at offset 0x9000 of RDRAM.
    load(8, 0xa0009000)
    load(9, 0x5a4f434b)
    store(9, 8, 0)
    # Write pairs of RGBA5551 pixels into the 320 x 240 framebuffer.
    load(8, 0xa0100000)
    for i, colour in enumerate((0x17c117c1, 0x221f221f, 0xe90be90b)):
        load(9, colour)
        load(10, 0xa0100000 + (i + 1) * 320 * 80 * 2)
        store(9, 8, 0)
        code.extend([0x25080004, 0x150afffd, 0])  # advance, branch, delay slot
    # NTSC output, framebuffer at offset 1 MiB. Enable display last.
    load(8, 0xa4400000)
    for offset, value in [(4, 0x100000), (8, 320), (12, 2), (20, 0x03e52239),
                          (24, 525), (28, 0xc15), (32, 0xc150c15), (36, 0x006c02ec),
                          (40, 0x002501ff), (44, 0x000e0204), (48, 0x200),
                          (52, 0x400), (0, 0x320e)]:
        load(9, value)
        store(9, 8, offset)
    code.extend([0x1000ffff, 0])  # idle without changing the displayed frame
    struct.pack_into('>' + len(code) * 'I', rom, 64, *code)
    return rom


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    args.output.write_bytes(cartridge())
