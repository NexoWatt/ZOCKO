"""Only synthetic local cartridges, including ZOCKO's own colour bars."""
import errno
import os
from pathlib import Path
import stat
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "nativecores"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import n64_file as n64
from probe_n64 import cartridge


def swap(data, width):
    out = bytearray(len(data))
    for index in range(width):
        out[index::width] = data[width-index-1::width]
    return out


class N64FileTest(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.runtime = self.home / "run"
        self.runtime.mkdir(mode=0o700)
        self.enterContext(patch.object(n64, "RUNTIME", self.runtime))
        self.game = cartridge()

    def write(self, name, data):
        path = self.home / name
        path.write_bytes(data)
        return path

    def archive(self, name, data, compression=zipfile.ZIP_DEFLATED):
        path = self.home / "Übung 1.ZIP"
        with zipfile.ZipFile(path, "w", compression=compression) as container:
            container.writestr(name, data)
        return path

    def refused(self, path):
        with self.assertRaises(n64.Invalid) as error:
            n64.inspect(path)
        self.assertNotIn(str(self.home), str(error.exception))
        with self.assertRaises(n64.Invalid):
            with n64.prepare(path):
                self.fail("An invalid image reached the emulator")
        self.assertEqual(list(self.runtime.iterdir()), [])

    def test_native_colour_bars_reused_without_temp_space(self):
        path = self.write("Color Bars.z64", self.game)
        self.runtime.rmdir()
        self.assertEqual(n64.inspect(path), dict(format="z64", archive=False, size=len(self.game)))
        with n64.prepare(path) as normal:
            self.assertEqual(normal, path)
        self.assertEqual(path.read_bytes(), self.game)

    def test_party_regions_from_either_product_code_or_header_pair(self):
        editions = ((b"NMVP", "Europa", "C5674160 0F5F453C"),
                    (b"NMVE", "USA", "7C3829D9 6E8247CE"),
                    (b"NMVJ", "Japan", "0B0AB4CD 7B158937"))
        for width, order in ((1, "z64"), (2, "v64"), (4, "n64")):
            for code, region, pair in editions:
                for offset, field in ((0x3b, code), (0x10, bytes.fromhex(pair))):
                    with self.subTest(order=order, region=region, field=field):
                        data = bytearray(self.game[:4096])
                        data[offset:offset+len(field)] = field
                        path = self.write("Unknown.Z64", swap(data, width))
                        self.assertEqual(n64.inspect(path), dict(format=order, size=4096, archive=False,
                                         cartridge="Mario Party 3 · " + region, integrity="short"))
        for code in (b"NMVA", b"NMWP"):
            data = bytearray(self.game[:4096])
            data[0x3b:0x3f] = code
            data[0x10:0x18] = bytes.fromhex("C5674160 6E8247CE")  # Not a pair.
            path = self.write("Mario Party 3 (USA).z64", data)
            self.assertEqual(n64.inspect(path), dict(format="z64", size=4096, archive=False))

    def test_party_check_reads_whole_normalized_image_only_at_expected_size(self):
        size = 32 << 20
        head = bytearray(self.game[:4096])
        head[0x3b:0x3f] = b"NMVE"
        tail = b"TEST"
        # Compare with our synthetic big-endian fixture, never a commercial image.
        checksum = zlib.crc32(head)
        for _ in range(31):
            checksum = zlib.crc32(bytes(1 << 20), checksum)
        checksum = zlib.crc32(bytes((1 << 20) - len(head) - len(tail)) + tail, checksum)
        for width in (1, 2, 4):
            with self.subTest(width=width):
                path = self.write("Test.v64", swap(head, width))
                with path.open("r+b") as output:
                    output.seek(size - len(tail))
                    output.write(swap(tail, width))
                with patch.dict(n64.MARIO_PARTY_3, {b"NMVE": ("USA", bytes(8), checksum)}):
                    self.assertEqual(n64.inspect(path)["integrity"], "match")
                    with path.open("r+b") as output:
                        output.seek(size - 1)
                        output.write(b"!")
                    self.assertEqual(n64.inspect(path)["integrity"], "different")
        with path.open("ab") as output:
            output.write(bytes(4))
        with patch.object(zlib, "crc32", side_effect=AssertionError("unexpected checksum")):
            self.assertEqual(n64.inspect(path)["integrity"], "different")

    def test_party_archive_warning_does_not_change_launch_or_save_name(self):
        data = bytearray(self.game[:4096])
        data[0x3b:0x3f] = b"NMVP"
        path = self.archive("other.N64", swap(data, 4))
        self.assertEqual(n64.inspect(path), dict(format="n64", size=4096, archive=True,
                         cartridge="Mario Party 3 · Europa", integrity="short"))
        with patch.object(n64, "_cartridge_report", side_effect=AssertionError("check on launch")):
            with n64.prepare(path) as normal:
                self.assertEqual(normal.name, "Übung 1.z64")
                self.assertEqual(normal.read_bytes(), data)
        self.assertEqual(list(self.runtime.iterdir()), [])

    def test_magic_controls_conversion_including_misnamed_files(self):
        # Exercise the last partial chunk as well as a full chunk.
        self.game.extend(b"\x00\x12\x34\x56" * 17)
        for width, detected, extension in ((2, "v64", "n64"), (4, "n64", "z64"), (1, "z64", "v64")):
            with self.subTest(order=detected):
                data = swap(self.game, width)
                path = self.write("Game." + extension, data)
                self.assertEqual(n64.inspect(path), dict(format=detected, archive=False, size=len(data)))
                with n64.prepare(path) as normal:
                    self.assertEqual(normal.parent.parent, self.runtime)
                    self.assertEqual(normal.name, "Game.z64")
                    self.assertEqual(normal.stat().st_mode & 0o777, 0o600)
                    self.assertEqual(normal.read_bytes(), self.game)
                self.assertFalse(normal.parent.exists())
                self.assertEqual(path.read_bytes(), data)

    def test_zip_cartridge_preserves_outer_save_name_and_cleans_up_on_error(self):
        for width, order in ((1, "z64"), (2, "v64"), (4, "n64")):
            with self.subTest(order=order):
                path = self.archive("other.N64", swap(self.game, width))
                before = path.read_bytes()
                self.assertEqual(n64.inspect(path), dict(format=order, archive=True, size=len(self.game)))
                self.assertEqual(list(self.runtime.iterdir()), [])
                with self.assertRaisesRegex(RuntimeError, "emulator"):
                    with n64.prepare(path) as normal:
                        self.assertEqual(normal.name, "Übung 1.z64")
                        self.assertEqual(normal.read_bytes(), self.game)
                        raise RuntimeError("emulator")
                self.assertEqual(list(self.runtime.iterdir()), [])
                self.assertEqual(path.read_bytes(), before)

    def test_reject_unsafe_and_ambiguous_archives(self):
        link = zipfile.ZipInfo("link.n64")
        link.external_attr = (stat.S_IFLNK | 0o777) << 16
        for member in ("../escape.z64", "/absolute.n64", "sub/../file.z64", "test.exe", link):
            with self.subTest(member=member):
                self.refused(self.archive(member, self.game))
        path = self.archive("first.z64", self.game)
        with zipfile.ZipFile(path, "a") as container:
            container.writestr("second.n64", self.game)
        self.refused(path)
        self.assertFalse((self.home / "escape.z64").exists())

    def test_zip_crc_and_size_bounds(self):
        path = self.archive("test.z64", self.game, zipfile.ZIP_STORED)
        broken = bytearray(path.read_bytes())
        broken[broken.index(self.game[:32]) + len(self.game) - 1] ^= 1
        path.write_bytes(broken)
        self.refused(path)
        self.refused(self.write("test.zip", b"PK\x03\x04" + bytes(500)))
        self.refused(self.archive("test.z64", self.game + bytes(1 << 20)))
        # Enforce the uncompressed size before allocating an output file.
        with patch.object(n64, "MAX_SIZE", len(self.game) - 4):
            self.refused(self.archive("test.z64", self.game))

    def test_wrong_magic_wrong_type_and_truncation(self):
        for data in (b"", self.game[:4092], self.game[:-1], bytes(4096), b"<!doctype html> " * 512):
            with self.subTest(size=len(data)):
                self.refused(self.write("Bad.z64", data))
        self.refused(self.write("Bad.exe", self.game))
        self.refused(self.archive("Bad.n64", bytes(4096)))
        path = self.write("Large.n64", self.game[:4])
        with path.open("ab") as file:
            file.truncate(n64.MAX_SIZE + 4)
        self.refused(path)

    def test_no_links_special_files_or_parent_traversal(self):
        original = self.write("test.z64", self.game)
        (self.home / "link.z64").symlink_to(original)
        (self.home / "alias").symlink_to(self.home, target_is_directory=True)
        os.mkfifo(self.home / "fifo.v64")
        for path in (self.home / "link.z64", self.home / "alias/test.z64",
                     self.home / "fifo.v64", self.runtime / "../test.z64", Path("test.z64")):
            with self.subTest(path=path):
                self.refused(path)

    def test_private_runtime_and_out_of_space(self):
        path = self.write("Game.n64", swap(self.game, 4))
        self.runtime.chmod(0o755)
        with self.assertRaises(n64.Invalid), n64.prepare(path):
            self.fail("Used a non-private directory")
        self.runtime.chmod(0o700)
        with patch.object(n64, "_copy", side_effect=OSError(errno.ENOSPC, "full")):
            with self.assertRaisesRegex(n64.Invalid, "Arbeitsspeicher"), n64.prepare(path):
                self.fail("Started without a usable image")
        self.assertEqual(list(self.runtime.iterdir()), [])

    def test_replacement_during_conversion_aborts_and_removes_copy(self):
        path = self.write("Disc.n64", swap(self.game, 4))
        replacement = self.write("other.n64", self.game)
        convert = n64._copy

        def change(*args):
            convert(*args)
            replacement.replace(path)

        with patch.object(n64, "_copy", change):
            with self.assertRaisesRegex(n64.Invalid, "geändert"), n64.prepare(path):
                self.fail("Used an image replaced during launch")
        self.assertEqual(list(self.runtime.iterdir()), [])
        self.assertEqual(path.read_bytes(), self.game)


if __name__ == "__main__":
    unittest.main()
