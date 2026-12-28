"""Use the launcher's real scanner over disposable files, with no user library or mounts."""
import fcntl
import hashlib
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "linux"))
import downloads
import launcher
import rom_delete

NES = b"NES\x1a\x01" + bytes(11 + 16384)


def local_id(relative):
    return "rom:" + hashlib.sha256(os.fsencode(relative)).hexdigest()[:32]


class RemovalsTest(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.library = self.home / "ZOCKO/ROMs"
        self.marker = self.home / "zocko-id"
        self.marker.touch()
        self.enterContext(patch.object(rom_delete, "OS_ID", self.marker))
        self.enterContext(patch.object(launcher, "ROM_HOME", self.library))
        self.game = self.write("nes/Übung 1/Test.NES")
        self.key = local_id(self.game.relative_to(self.library))
        self.request = rom_delete.Removals(self.library, launcher.scan_games).request

    def write(self, name, contents=b"disposable"):
        path = self.library / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(contents)
        return path

    def preview(self, *sources):
        result = self.request({"action": "rom-delete-preview", "id": self.key})
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["path"], self.game.relative_to(self.library).as_posix())
        extra = sum(path.stat().st_size for path in sources if not path.samefile(self.game))
        self.assertEqual(result["size"], self.game.stat().st_size + extra)
        self.assertEqual(result.get("downloads"), sorted(path.name for path in sources))
        self.assertTrue(result["token"])
        return dict(action="rom-delete", id=self.key, confirm="yes", token=result["token"])

    def refused(self, data):
        result = self.request(data)
        self.assertIs(result["ok"], False, result)
        self.assertTrue(result.get("error"))
        self.assertNotIn(str(self.home), result["error"])
        self.assertNotIn("token", result)

    def test_preview_and_delete_only_the_selected_file(self):
        siblings = [self.write("nes/Übung 1/Test." + ext) for ext in ("sav", "state", "png")]
        siblings.append(self.write("nes/Übung 2/Test.NES"))
        self.assertIn(self.key, launcher.scan_games()[0])
        request = self.preview()
        self.assertTrue(self.game.is_file())
        size = self.game.stat().st_size
        result = self.request(request)
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["size"], size)
        self.assertFalse(self.game.exists())
        self.assertNotIn(self.key, launcher.scan_games()[0])
        for sibling in siblings:
            self.assertEqual(sibling.read_bytes(), b"disposable")
        self.game.write_bytes(b"new")
        self.refused(request)
        self.assertEqual(self.game.read_bytes(), b"new")

    def test_confirmation_token_and_id_must_match(self):
        other = self.write("nes/Other.nes")
        for change in ({"confirm": None}, {"confirm": True}, {"token": "wrong"},
                       {"id": local_id("nes/Other.nes")}, {"path": "nes/Other.nes"}):
            with self.subTest(change=change):
                request = self.preview()
                request.update(change)
                if request["confirm"] is None:
                    del request["confirm"]
                self.refused(request)
                self.assertTrue(self.game.exists() and other.exists())

    def test_expired_confirmation(self):
        with patch.object(rom_delete.time, "monotonic", return_value=100) as clock:
            request = self.preview()
            clock.return_value += 91
            self.refused(request)
        self.assertTrue(self.game.exists())

    def test_incomplete_index_cannot_exclude_disc_dependencies(self):
        games, _ = launcher.scan_games()
        self.request = rom_delete.Removals(self.library, lambda: (games, True)).request
        self.refused({"action": "rom-delete-preview", "id": self.key})
        self.assertTrue(self.game.is_file())

    def test_busy_game_or_import_consumes_confirmation(self):
        for path in (self.game, self.marker):
            with self.subTest(path=path):
                request = self.preview()
                with path.open("rb") as active:
                    fcntl.flock(active, fcntl.LOCK_SH | fcntl.LOCK_NB)
                    self.refused(request)
                self.refused(request)
                self.assertTrue(self.game.is_file())
        self.assertTrue(self.request(self.preview())["ok"])

    def test_no_external_sd_boot_partition_or_bundled_ids(self):
        boot = self.home / "boot/roms"
        external = boot / self.game.relative_to(self.library)
        external.parent.mkdir(parents=True)
        external.write_bytes(b"external")
        sd_id, = launcher.scan_games(boot)[0]
        for key in (sd_id, *launcher.STARTERS, "web:luna", "rom:../Test.nes",
                    str(external), local_id("../boot/roms/nes/Test.nes"), None, []):
            with self.subTest(key=key):
                self.refused({"action": "rom-delete-preview", "id": key})
        self.refused({"action": "rom-delete-preview", "id": self.key, "path": str(external)})
        self.assertEqual(external.read_bytes(), b"external")
        self.assertTrue(self.game.is_file())

    def test_unlisted_save_and_multifile_games_are_protected(self):
        protected = {"nes/Other.sav": b"save", "nes/saves/game.nes": b"save",
                     "nes/.hidden.nes": b"hidden", "psx/Track 1.bin": b"track",
                     "psx/Game.cue": b'FILE "Track 1.bin" BINARY\n',
                     "psx/Game.m3u": b"Disc.chd\n", "psx/Disc.chd": b"disk",
                     "dreamcast/Game.gdi": b"1\n", "scummvm/Test.scummvm": b"test"}
        for path, data in protected.items():
            self.write(path, data)
        for path, data in protected.items():
            with self.subTest(path=path):
                self.refused({"action": "rom-delete-preview", "id": local_id(path)})
                self.assertEqual((self.library / path).read_bytes(), data)

    def test_links_and_special_files_are_never_candidates(self):
        parent = self.library / "nes"
        (parent / "Symlink.nes").symlink_to(self.game)
        (parent / "Hardlink.nes").hardlink_to(self.game)
        os.mkfifo(parent / "Pipe.nes")
        (parent / "Folder.nes").mkdir()
        for name in ("Symlink", "Hardlink", "Pipe", "Folder"):
            self.refused({"action": "rom-delete-preview", "id": local_id("nes/" + name + ".nes")})
        self.refused({"action": "rom-delete-preview", "id": self.key})
        self.assertEqual(self.game.stat().st_nlink, 2)

    def test_same_size_replacement_after_preview(self):
        request = self.preview()
        replacement = self.write("nes/replacement.nes", b"x" * self.game.stat().st_size)
        replacement.replace(self.game)
        self.refused(request)
        self.assertEqual(self.game.read_bytes(), b"x" * len(b"disposable"))

    def test_replacement_during_final_rename_is_restored(self):
        request = self.preview()
        original = self.home / "original"
        replacement = self.home / "replacement"
        replacement.write_bytes(b"other game")
        rename = os.rename

        def swap(name, target, **kwargs):
            rename(self.game, original)
            rename(replacement, self.game)
            return rename(name, target, **kwargs)

        with patch.object(rom_delete.os, "rename", side_effect=swap):
            self.refused(request)
        self.assertEqual(original.read_bytes(), b"disposable")
        self.assertEqual(self.game.read_bytes(), b"other game")

    def test_modified_in_place_after_preview(self):
        request = self.preview()
        self.game.write_bytes(b"changed")
        self.refused(request)
        self.assertEqual(self.game.read_bytes(), b"changed")

    def test_directory_swapped_for_symlink_after_preview(self):
        request = self.preview()
        moved = self.home / "moved"
        self.game.parent.rename(moved)
        self.game.parent.symlink_to(moved, target_is_directory=True)
        self.refused(request)
        self.assertEqual((moved / self.game.name).read_bytes(), b"disposable")

    def test_link_made_after_preview(self):
        request = self.preview()
        alias = self.home / "alias"
        alias.hardlink_to(self.game)
        self.refused(request)
        self.assertEqual(self.game.stat().st_nlink, 2)

    def scan_downloads(self):
        monitor = downloads.Downloads(self.library.parent / "Downloads", self.library, launcher.SYSTEMS)
        try:
            monitor.scan()
            monitor.scan()  # The importer waits for the file to stop changing.
        finally:
            monitor.close()

    def download_pair(self, archive=False):
        folder = self.library.parent / "Downloads"
        folder.mkdir()
        self.game = self.library / "nes/Test.nes"
        self.key = local_id("nes/Test.nes")
        if archive:
            source = folder / "Archiv.zip"
            with ZipFile(source, "w") as payload:
                payload.writestr(self.game.name, NES)
        else:
            source = folder / self.game.name
            source.write_bytes(NES)
        self.scan_downloads()
        self.assertEqual(self.game.read_bytes(), NES)
        return source

    def test_verified_browser_hardlink_is_shown_and_removed(self):
        source = self.download_pair()
        self.assertTrue(source.samefile(self.game))
        foreign = source.with_name("Other.nes")
        foreign.write_bytes(NES)
        result = self.request(self.preview(source))
        self.assertTrue(result["ok"], result)
        self.scan_downloads()
        self.assertFalse(source.exists() or self.game.exists())
        self.assertEqual(foreign.read_bytes(), NES)

    def test_single_game_zip_cannot_restore_a_deleted_game(self):
        source = self.download_pair(archive=True)
        result = self.request(self.preview(source))
        self.assertTrue(result["ok"], result)
        self.scan_downloads()
        self.assertFalse(source.exists() or self.game.exists())

    def test_repeated_browser_download_cannot_reimport_game(self):
        source = self.download_pair()
        duplicate = source.with_name("Test (1).nes")
        duplicate.write_bytes(NES)
        self.scan_downloads()
        request = self.preview(source, duplicate)
        result = self.request(request)
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["size"], 2 * len(NES))
        self.scan_downloads()
        self.assertFalse(any(path.exists() for path in (source, duplicate, self.game)))

    def test_download_replaced_after_preview_preserves_both_files(self):
        source = self.download_pair(archive=True)
        request = self.preview(source)
        source.write_bytes(b"other download")
        self.refused(request)
        self.assertEqual(self.game.read_bytes(), NES)
        self.assertEqual(source.read_bytes(), b"other download")

    def test_multi_game_zip_and_different_download_are_never_removed(self):
        source = self.download_pair(archive=True)
        with ZipFile(source, "a") as payload:
            payload.writestr("Other.nes", NES)
        other = source.with_name(self.game.name)
        other.write_bytes(NES[:-1] + b"x")
        original = source.read_bytes()
        self.assertTrue(self.request(self.preview())["ok"])
        self.assertFalse(self.game.exists())
        self.assertEqual(source.read_bytes(), original)
        self.assertEqual(other.read_bytes(), NES[:-1] + b"x")


if __name__ == "__main__":
    unittest.main()
