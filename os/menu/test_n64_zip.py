"""Synthetic N64 ZIP archives only, including ZOCKO's own colour bars."""
from io import BytesIO, UnsupportedOperation
from pathlib import Path
import stat
import struct
import sys
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "os/menu"), str(ROOT / "nativecores")]
import n64_zip
from probe_n64 import cartridge


class StreamingZIP(BytesIO):
    """Make ZipFile emit data descriptors, just like a non-seekable writer."""
    def seek(self, *args):
        raise UnsupportedOperation


def build(*entries, compression=zipfile.ZIP_DEFLATED, streaming=False):
    stream = StreamingZIP() if streaming else BytesIO()
    with zipfile.ZipFile(stream, "w", compression=compression) as archive:
        for name, data in entries:
            archive.writestr(name, data)
        archive.comment = b"ZOCKO"
    return bytearray(stream.getvalue())


def typed(name, mode):
    info = zipfile.ZipInfo(name)
    info.external_attr = mode << 16
    return info


class N64ZIP(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bars = bytes(cartridge())
        cls.small = cls.bars[:4096]
        cls.game = ("Spiel.z64", cls.small)

    def refused(self, data):
        out = BytesIO(b"obsolete")
        with self.assertRaises(ValueError):
            n64_zip.unpack(BytesIO(data), out)
        self.assertEqual(out.getvalue(), b"")

    def test_subfolders_and_metadata_with_no_extracted_paths(self):
        for kind in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
            for streaming in (False, True):
                with self.subTest(kind=kind, streaming=streaming), tempfile.TemporaryDirectory() as folder:
                    data = build(("Übung/", b""), ("Übung/Farbtest 1.Z64", self.bars),
                                 ("README", b"Color bars"), ("Info/Anleitung.txt", b"Start"),
                                 ("Info/Checksum.sfv", b"12345678"), compression=kind, streaming=streaming)
                    source = Path(folder) / "game.zip"
                    source.write_bytes(data)
                    target = Path(folder) / "out"
                    with source.open("rb") as src, target.open("wb") as out:
                        src.seek(4)
                        self.assertEqual(n64_zip.unpack(src, out), len(self.bars))
                        self.assertEqual(out.tell(), 0)
                    self.assertEqual(target.read_bytes(), self.bars)
                    self.assertEqual(source.read_bytes(), data)
                    self.assertEqual(set(Path(folder).iterdir()), {source, target})

    def test_byte_orders_preserved(self):
        for ext, width in (("z64", 1), ("N64", 4), ("v64", 2)):
            data = bytearray(len(self.small))
            for pos in range(width):
                data[pos::width] = self.small[width-1-pos::width]
            out = BytesIO(b"obsolete" * 2048)
            n64_zip.unpack(BytesIO(build(("file." + ext, data))), out)
            self.assertEqual(out.read(), data)

    def test_exactly_one_game_and_small_text_only(self):
        self.refused(build(("readme.txt", b"no ROM")))
        for other in ("other/game.N64", "second.v64", "a.zip", "start.exe", "go.desktop",
                      "launch.sh", "save.sra", "g.nes", "start.exe.txt", "boot.cmd.md"):
            with self.subTest(other=other):
                self.refused(build(self.game, (other, self.small)))
        for payload in (b"MZexe", b"#!/bin/sh", self.small, b"x" * ((256 << 10) + 1)):
            self.refused(build(self.game, ("info.txt", payload)))
        self.refused(build(self.game, ("README", b"1"), ("readme", b"2")))
        self.refused(build(self.game, *((str(i) + ".txt", b"") for i in range(32))))

    def test_paths_and_members(self):
        for name in ("../a.z64", "a/../b.z64", "a//b.z64", "./file.z64", "/x.z64", r"C:\x.z64",
                     "a:\u202e.z64", "g\n.z64", "hello./x.z64", "--option.z64", "aux.z64",
                     "secret.bat.n64", "a/" * 8 + "b.z64", "a" * 256 + ".z64"):
            with self.subTest(name=name):
                self.refused(build((name, self.small)))
        for mode in (stat.S_IFLNK, stat.S_IFIFO, stat.S_IFCHR, stat.S_IFREG | 0o755):
            self.refused(build((typed("file.z64", mode), self.small)))
            self.refused(build(self.game, (typed("info.txt", mode), b"a")))
        self.refused(build(self.game, (typed("folder/", stat.S_IFLNK), b"")))
        self.refused(build(self.game).replace(b"Spiel.z64", b"S\0iel.z64"))

    def test_malformed_headers_encryption_and_unlisted_data(self):
        original = build(self.game, ("notes.txt", b"hello"))
        for data in (b"not a zip", original[:-1], original + b"bad", b"MZ" + original,
                     original[:60] + original[-30:]):
            self.refused(data)
        for signature, flag in ((b"PK\x03\x04", 6), (b"PK\x01\x02", 8)):
            for first in (True, False):
                changed = original.copy()
                pos = (changed.find if first else changed.rfind)(signature)
                changed[pos + flag] |= 1
                self.refused(changed)
        # Delete only the second central record, leaving an unlisted local file.
        extra, end = original.rfind(b"PK\x01\x02"), original.rfind(b"PK\x05\x06")
        changed = original[:extra] + original[end:]
        struct.pack_into("<HHI", changed, extra + 8, 1, 1, extra - original.index(b"PK\x01\x02"))
        self.refused(changed)

    def test_crc_and_stream_descriptor_checked(self):
        data = build(("game.z64", self.bars), ("readme.txt", b"notes"), compression=zipfile.ZIP_STORED)
        for pos in (data.index(self.bars) + len(self.bars) - 1, data.index(b"notes")):
            changed = data.copy()
            changed[pos] ^= 1
            self.refused(changed)
        data = build(self.game, streaming=True)
        data[data.index(b"PK\x07\x08") + 4] ^= 1
        self.refused(data)

    def test_invalid_images_size_and_compression_limits(self):
        for data in (bytes(4096), self.small[:-4], self.small + b"x", self.bars + bytes(1 << 20)):
            self.refused(build(("game.n64", data)))
        # Inflate the advertised size only. Reject before allocating large buffers.
        data = build(self.game)
        struct.pack_into("<I", data, 22, (64 << 20) + 4)
        struct.pack_into("<I", data, data.index(b"PK\x01\x02") + 24, (64 << 20) + 4)
        self.refused(data)


if __name__ == "__main__":
    unittest.main()
