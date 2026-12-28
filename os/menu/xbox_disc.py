"""XDVDFS check shared by the LAN receiver and the local launch path."""
import struct

MIB = 1024**2


def check(valid, error):
    if not valid:
        raise ValueError(error)


def validate(system, file, size):
    bad = ("Xbox braucht eine XISO-Datei mit default.xbe." if system == "xbox"
           else "Xbox 360 braucht ein ISO-Abbild mit default.xex.")
    # Xenia's DiscImageDevice::Verify also allows video-partition offsets.
    offsets = (0,) if system == "xbox" else (0, 0xFB20, 0x20600, 0x2080000, 0xFD90000)
    wanted = b"default.xbe" if system == "xbox" else b"default.xex"
    file.seek(0)
    check(file.read(4) != b"QFI\xfb", bad)
    for start in offsets:
        file.seek(start + 32 * 2048)
        header = file.read(2048)
        if len(header) != 2048 or not header.startswith(b"MICROSOFT*XBOX*MEDIA"):
            continue
        sector, count = struct.unpack_from("<II", header, 20)
        pos = start + sector * 2048
        check(14 <= count <= 32 * MIB and pos + count <= size, bad)
        # Child offsets are 16-bit integers in units of four bytes.
        file.seek(pos)
        tree = file.read(min(count, 65536 * 4 + 269))
        seen, todo = set(), [0]
        while todo:
            offset = todo.pop()
            check(offset not in seen and offset + 14 <= len(tree), bad)
            seen.add(offset)
            left, right, block, length, flags, n = struct.unpack_from("<HHIIBB", tree, offset)
            check(offset + 14 + n <= len(tree), bad)
            if tree[offset+14:offset+14+n].lower() == wanted and not flags & 0x10:
                check(length and start + block * 2048 + length <= size, bad)
                return
            todo.extend(i * 4 for i in (left, right) if i)
    raise ValueError(bad)
