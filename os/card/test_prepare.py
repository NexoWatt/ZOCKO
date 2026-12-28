"""Portable offline image tests. Set ZOCKO_CARD_FULL=1 for the 7 → 12 GiB round trip."""
import contextlib
import hashlib
import io
import lzma
import os
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import unittest

import prepare as p

SECTOR = 512
MIB = 1024 ** 2
LENGTH = 6136
RESERVED = 32
OLD = 3072 * 2048
BPB_TOTAL = OLD - OLD % 63  # dosfstools 4.2 rounds to a full track
CLUSTER = 8 * SECTOR
FAT_OFFSET = RESERVED * SECTOR
DATA_OFFSET = FAT_OFFSET + 2 * LENGTH * SECTOR
LABEL = b"ZOCKO      "


def original_header():
    raw = bytearray(MIB)
    raw[440:444] = hashlib.sha256(p.MARKER).digest()[:4]
    for i, (start, size, kind) in enumerate(((1, 3072, 12), (3073, 1024, 131),
                                             (4097, 1024, 131), (5121, 2047, 131))):
        struct.pack_into("<B3sB3sII", raw, 446 + 16 * i, 0 if i else 128, b"\xfe\xff\xff",
                         kind, b"\xfe\xff\xff", start * 2048, size * 2048)
    raw[510:512] = b"\x55\xaa"
    raw[-512:-480] = p.MARKER
    return bytes(raw)


def entry(name, attr, cluster, length=0):
    return struct.pack("<11sB14xHI", name, attr, cluster, length)


def original_fat():
    # A real FAT32 root and ROMS subdirectory. File chain 4 -> 7 is fragmented.
    boot = bytearray(SECTOR)
    boot[:11] = b"\xeb\x58\x90mkfs.fat"
    struct.pack_into("<HBHBHHBHHHIIIHHIHH", boot, 11, 512, 8, RESERVED, 2, 0, 0, 248,
                     0, 63, 128, 2048, BPB_TOTAL, LENGTH, 0, 0, 2, 1, 6)
    boot[64] = 128
    boot[66] = 41
    boot[71:90] = LABEL + b"FAT32   "
    boot[-2:] = b"\x55\xaa"
    info = bytearray(SECTOR)
    info[:4], info[484:488], info[-2:] = b"RRaA", b"rrAa", b"\x55\xaa"
    struct.pack_into("<II", info, 488, (BPB_TOTAL - RESERVED - 2 * LENGTH) // 8 - 4, 5)
    area = bytearray(FAT_OFFSET)
    for sector in (0, 6):
        area[sector * SECTOR:(sector + 2) * SECTOR] = boot + info
    table = bytearray(LENGTH * SECTOR)
    end = 0x0FFFFFFF
    struct.pack_into("<8I", table, 0, end - 7, end, end, end, 7, 0, 0, end)
    data = bytearray(CLUSTER * 6)
    data[:64] = entry(LABEL, 8, 0) + entry(b"ROMS       ", 16, 3)
    data[CLUSTER:CLUSTER + 96] = (entry(b".          ", 16, 3) + entry(b"..         ", 16, 0)
                               + entry(b"EXAMPLE BIN", 32, 4, CLUSTER + 5))
    data[2 * CLUSTER:3 * CLUSTER] = b"x" * CLUSTER
    data[5 * CLUSTER:5 * CLUSTER + 5] = b"FINAL"
    return bytes(area + table + table + data)


class VirtualImage:
    """Sparse input with a bounded read interface and no large allocations."""
    def __init__(self):
        ext4 = bytearray(2048)
        ext4[1080:1082] = b"\x53\xef"
        ext4[1144:1153] = b"ZOCKODATA"
        self.data = [(0, original_header() + original_fat()),
                     (3073 * MIB, b"hsqs" + b"A" * 100), (5121 * MIB, ext4),
                     (7168 * MIB - 4, b"TAIL")]
        self.pos = 0

    def read(self, length):
        start, end = self.pos, min(7168 * MIB, self.pos + length)
        self.pos = end
        raw = p.ZERO[:end - start]
        for offset, chunk in self.data:
            first, last = max(start, offset), min(end, offset + len(chunk))
            if first < last:
                raw = raw[:first - start] + chunk[first - offset:last - offset] + raw[last - start:]
        return raw


class Mapping:
    def __init__(self):
        self.size = 0
        self.blocks = {}

    def write(self, data):
        if data != p.ZERO:
            self.blocks[self.size] = data
        self.size += len(data)

    def zeros(self, size):
        self.size += size

    def finish(self):
        pass


class Tests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.enterContext(contextlib.redirect_stdout(io.StringIO()))

    def test_sizes_and_contents(self):
        for size in p.SIZES:
            with self.subTest(gib=size):
                src, dst = VirtualImage(), Mapping()
                p.expand(src, dst, size)
                self.assertEqual(dst.size, (size + 4) * 1024 * MIB)
                mbr = dst.blocks[0]
                self.assertEqual(mbr[510:], original_header()[510:])
                base = 1 + size * 1024
                for i, (start, count) in enumerate(((1, size * 1024), (base, 1024),
                                                    (base + 1024, 1024), (base + 2048, 2047))):
                    self.assertEqual(struct.unpack_from("<II", mbr, 454 + 16 * i),
                                     (start * 2048, count * 2048))
                self.assertEqual(dst.blocks[base * MIB][:104], src.data[1][1])
                self.assertEqual(dst.blocks[(base + 2048) * MIB][:2048], src.data[2][1])
                self.assertEqual(dst.blocks[max(dst.blocks)][-4:], b"TAIL")
                area = dst.blocks[MIB]
                self.assertEqual(area[:1024], area[6 * SECTOR:8 * SECTOR])
                total, length = struct.unpack_from("<II", area, 32)
                partition = size * 1024 * 2048
                self.assertEqual(total, partition - partition % 63)
                self.assertEqual(total % 63, 0)
                self.assertLess(partition - total, 63)
                self.assertEqual(length % 8, 0)
                count = (total - RESERVED - 2 * length) // 8
                self.assertGreaterEqual(length * 128, count + 2)
                self.assertEqual(struct.unpack_from("<II", area, SECTOR + 488), (count - 4, 5))
                fat = dst.blocks[MIB + FAT_OFFSET]
                self.assertEqual(fat, dst.blocks[MIB + FAT_OFFSET + length * SECTOR])
                self.assertEqual(struct.unpack_from("<I", fat, 16)[0], 7)
                data = dst.blocks[MIB + FAT_OFFSET + 2 * length * SECTOR]
                self.assertEqual(data[:6 * CLUSTER], src.data[0][1][MIB + DATA_OFFSET:])
                self.assertEqual(data[5 * CLUSTER:5 * CLUSTER + 5], b"FINAL")

    def test_standard_xz_multiple_blocks_and_raw(self):
        for compressed in (True, False):
            with self.subTest(compressed=compressed):
                target = self.root / str(compressed)
                with target.open("xb") as file:
                    writer = p.Writer(file, compressed, True)
                    for i in range(129):
                        writer.write(bytes([i]) * (i + 1))
                    writer.zeros(2 * p.CHUNK + 4096)
                    writer.finish()
                with (lzma.open(target, "rb") if compressed else target.open("rb")) as file:
                    self.assertEqual(p.checksum(file), writer.digest.hexdigest())
                if compressed and shutil.which("xz"):
                    output = subprocess.check_output(["xz", "--robot", "--list", str(target)], text=True)
                    self.assertIn("file\t1\t", output)
                    subprocess.run(["xz", "-t", str(target)], check=True)

    def test_reject_corruption(self):
        for offset in (450, MIB - 512, MIB + 13, MIB + 32, MIB + 510,
                       MIB + 512 + 484, MIB + 6 * 512, MIB + FAT_OFFSET + 8):
            with self.subTest(offset=offset):
                src = VirtualImage()
                data = bytearray(src.data[0][1])
                data[offset] ^= 1
                src.data[0] = (0, bytes(data))
                with self.assertRaises(ValueError):
                    p.expand(src, Mapping(), 40)

    def test_track_geometry(self):
        for track in (0, 32, 64):
            with self.subTest(track=track):
                src, dst = VirtualImage(), Mapping()
                data = bytearray(src.data[0][1])
                for sector in (0, 6):
                    struct.pack_into("<H", data, MIB + sector * SECTOR + 24, track)
                    struct.pack_into("<I", data, MIB + sector * SECTOR + 32, OLD)
                src.data[0] = (0, bytes(data))
                if track == 32:
                    p.expand(src, dst, 40)
                    self.assertEqual(p.number(dst.blocks[MIB], 32), 40 * 1024 * 2048)
                    self.assertEqual(dst.size, 44 * 1024 * MIB)
                else:
                    with self.assertRaises(ValueError):
                        p.expand(src, dst, 40)

    def test_never_overwrite_and_reject_wrong_input(self):
        source = self.root / (p.STEM + ".img.xz")
        target = self.root / "new.img.xz"
        source.write_bytes(lzma.compress(original_header()))
        digest = hashlib.sha256(source.read_bytes()).hexdigest()
        target.write_bytes(b"untouched")
        with self.assertRaises(ValueError):
            p.prepare(source, target, digest)
        self.assertEqual(target.read_bytes(), b"untouched")
        target.unlink()
        for filename, sha, size in ((source, "0" * 64, 40), (source, digest, 24),
                                    (source, digest, 8), (self.root / "PC.img", digest, 40)):
            with self.assertRaises(ValueError):
                p.prepare(filename, target, sha, size)
            self.assertFalse(target.exists())
        self.assertEqual(hashlib.sha256(source.read_bytes()).hexdigest(), digest)
        if os.name == "posix":
            target.symlink_to(source)
            with self.assertRaises(ValueError):
                p.prepare(source, target, digest)
            self.assertTrue(target.is_symlink())
            source.unlink()
            os.mkfifo(source)
            with self.assertRaises(ValueError):
                p.prepare(source, self.root / "second.img", digest)

    @unittest.skipUnless(os.name == "posix", "uses a sparse raw FAT image")
    def test_fat_tools_if_available(self):
        src = VirtualImage()
        src.read(MIB)
        volume = self.root / "fat.bin"
        with volume.open("xb") as file:
            writer = p.Writer(file, False, False)
            p.resize_fat(src, writer, 8)
            writer.finish()
        self.assertEqual(volume.stat().st_size, 8 * 1024 * MIB)
        if shutil.which("blkid"):
            output = subprocess.check_output(["blkid", "-p", "-o", "export", str(volume)], text=True)
            self.assertIn("TYPE=vfat", output)
            self.assertIn("LABEL=ZOCKO", output)
        if shutil.which("fsck.fat"):
            subprocess.run(["fsck.fat", "-n", str(volume)], check=True)
        if shutil.which("mtype"):
            contents = subprocess.check_output(["mtype", "-i", str(volume), "::/ROMS/EXAMPLE.BIN"])
            self.assertEqual(contents, b"x" * CLUSTER + b"FINAL")

    @unittest.skipUnless(os.environ.get("ZOCKO_CARD_FULL") == "1", "full 7 GiB compressed input")
    def test_full_size(self):
        image = VirtualImage()
        source = self.root / (p.STEM + ".img.xz")
        target = self.root / "expanded.img.xz"
        with source.open("xb") as file:
            writer = p.Writer(file, True, False)
            for pos, chunk in image.data:
                writer.zeros(pos - writer.size)
                writer.write(chunk)
            writer.finish()
        p.prepare(source, target, hashlib.sha256(source.read_bytes()).hexdigest(), 8, True)
        with lzma.open(target, "rb") as result:
            self.assertEqual(p.number(result.read(MIB), 458), 8 * 1024 * 2048)
        if shutil.which("xz"):
            meta = subprocess.check_output(["xz", "--robot", "--list", str(target)], text=True)
            self.assertIn("file\t1\t", meta)
            self.assertIn(str(12 * 1024 * MIB), meta)


if __name__ == "__main__":
    unittest.main()
