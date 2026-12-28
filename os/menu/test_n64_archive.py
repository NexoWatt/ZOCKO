"""Generate disposable 7z inputs with libarchive and ZOCKO's own test cartridge."""
import ctypes as c
from pathlib import Path
import stat
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "nativecores"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import n64_archive as n64
from probe_n64 import cartridge


def writer():
    lib = c.CDLL("libarchive.so.13")
    ptr = c.c_void_p
    for name, result, *args in (
        ("write_new", ptr),
        ("write_set_format_7zip", c.c_int, ptr),
        ("write_open_fd", c.c_int, ptr, c.c_int),
        ("write_header", c.c_int, ptr, ptr),
        ("write_data", c.c_ssize_t, ptr, c.c_char_p, c.c_size_t),
        ("write_close", c.c_int, ptr),
        ("write_free", c.c_int, ptr),
        ("entry_new", ptr),
        ("entry_free", None, ptr),
        ("entry_set_pathname", None, ptr, c.c_char_p),
        ("entry_set_size", None, ptr, c.c_int64),
        ("entry_set_mode", None, ptr, c.c_uint),
        ("entry_set_symlink", None, ptr, c.c_char_p),
    ):
        func = getattr(lib, "archive_" + name)
        func.argtypes, func.restype = args, result
    return lib


class SevenZipTest(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.path = self.home / "sample.7z"
        self.raw = bytes(cartridge())
        self.rom = ("Game.z64", self.raw)
        self.out = self.enterContext(tempfile.TemporaryFile())

    def archive(self, *members):
        lib = writer()
        with self.path.open("wb") as file:
            archive = lib.archive_write_new()
            self.assertTrue(archive)
            try:
                self.assertEqual(lib.archive_write_set_format_7zip(archive), 0)
                self.assertEqual(lib.archive_write_open_fd(archive, file.fileno()), 0)
                for name, data in members:
                    entry = lib.archive_entry_new()
                    self.assertTrue(entry)
                    try:
                        lib.archive_entry_set_pathname(entry, name.encode())
                        mode = stat.S_IFREG | 0o644
                        if data is None:
                            mode = stat.S_IFLNK | 0o777
                            lib.archive_entry_set_symlink(entry, b"elsewhere")
                            data = b""
                        elif name.endswith("/"):
                            mode = stat.S_IFDIR | 0o755
                        lib.archive_entry_set_mode(entry, mode)
                        lib.archive_entry_set_size(entry, len(data))
                        self.assertEqual(lib.archive_write_header(archive, entry), 0)
                        if data:
                            self.assertEqual(lib.archive_write_data(archive, data, len(data)), len(data))
                    finally:
                        lib.archive_entry_free(entry)
                self.assertEqual(lib.archive_write_close(archive), 0)
            finally:
                lib.archive_write_free(archive)

    def verify(self):
        with self.path.open("rb") as source:
            source.read(10)
            self.assertEqual(n64.unpack(source, self.out), len(self.raw))
            self.assertFalse(source.closed)
        self.assertEqual(self.out.tell(), 0)
        self.assertEqual(self.out.read(), self.raw)
        self.assertEqual(list(self.home.iterdir()), [self.path])

    def refused(self):
        with self.path.open("rb") as source:
            with self.assertRaises(ValueError):
                n64.unpack(source, self.out)
        self.assertEqual(self.out.seek(0, 2), 0)
        self.assertEqual(list(self.home.iterdir()), [self.path])

    def test_one_rom_and_no_files_created(self):
        for suffix in ("Z64", "n64", "v64"):
            with self.subTest(suffix=suffix):
                self.archive(("Übung." + suffix, self.raw))
                self.verify()

    def test_nested_rom_with_short_notes(self):
        self.archive(("readme.txt", b"Generated"), ("Games/", b""),
                     ("Games/Title.n64", self.raw), ("Info.nfo", b"Notes"))
        self.verify()

    def test_multi_game_missing_rom_or_unknown_payload(self):
        for others in ((self.rom, ("Second.n64", self.raw)), (("Notes.txt", b"text"),),
                       (self.rom, ("setup.sh", b"ignored")), (self.rom, ("another.zip", b"zip")),
                       (("Short.z64", b"too short"),), (("Off.n64", self.raw[:-1]),)):
            with self.subTest(names=[name for name, _ in others]):
                self.archive(*others)
                self.refused()

    def test_links_traversal_and_unsafe_names(self):
        for name in ("../escape.z64", "folder/../game.n64", "/absolute.v64", "C:/bad.z64",
                     "Game.exe.z64", ".hidden.n64"):
            with self.subTest(name=name):
                self.archive((name, self.raw))
                self.refused()
        self.archive(self.rom, ("notes.txt", None))
        self.refused()

    def test_per_file_count_and_aggregate_limits(self):
        self.archive(self.rom)
        with patch.object(n64, "MAX_ROM", len(self.raw) - 1):
            self.refused()
        with patch.object(n64, "MAX_ARCHIVE", self.path.stat().st_size - 1):
            self.refused()
        self.archive(self.rom, ("notes.txt", bytes(n64.MAX_NOTE + 1)))
        self.refused()
        self.archive(self.rom, *((f"notes{i}.txt", b"a" * n64.MAX_NOTE) for i in range(5)))
        self.refused()
        self.archive(self.rom, *((f"notes{i}.txt", b"a") for i in range(n64.MAX_ENTRIES)))
        self.refused()

    def test_bad_cartridge_signature_or_hidden_program(self):
        self.archive(("Game.z64", bytes(4096)))
        self.refused()
        for data in (b"MZsample", b"#!shell", b"text\x00binary", b"PK\x03\x04"):
            with self.subTest(data=data):
                self.archive(self.rom, ("README.txt", data))
                self.refused()
        self.archive(self.rom, ("Notes.txt", b"ok"), ("NOTES.TXT", b"ok"))
        self.refused()

    def test_isolated_worker_round_trip(self):
        import n64_file
        self.archive(("info.txt", b"ok"), self.rom)
        with patch.object(n64_file, "RUNTIME", self.home):
            with n64_file.prepare(self.path) as file:
                self.assertEqual(file.read_bytes(), self.raw)
                self.assertEqual(file.name, "sample.z64")
            self.assertFalse(file.parent.exists())

    def test_encryption_and_link_flags_fail_closed(self):
        # The 7z writer does not implement encryption. Simulate the reader's flags.
        self.archive(self.rom)
        lib = n64._library()
        for name in ("archive_entry_is_encrypted", "archive_read_has_encrypted_entries", "archive_entry_hardlink"):
            with self.subTest(name=name), patch.object(n64, "_library", return_value=lib), \
                    patch.object(lib, name, return_value=1):
                self.refused()

    def test_invalid_or_truncated_archive(self):
        self.path.write_bytes(b"PK" + bytes(100))
        self.refused()
        self.archive(self.rom)
        data = self.path.read_bytes()
        self.path.write_bytes(data[:40])
        self.refused()
        self.path.write_bytes(data[:36] + bytes([data[36] ^ 255]) + data[37:])
        self.refused()


if __name__ == "__main__":
    unittest.main()
