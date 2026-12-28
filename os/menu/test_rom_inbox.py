"""Exercise the browser inbox and deletion flow on a disposable ZOCKO home."""
import fcntl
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
import rom_inbox


class InboxTest(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.root = self.home / "ZOCKO/ROMs"
        self.folder = self.root.parent / "Downloads"
        self.root.mkdir(parents=True)
        self.folder.mkdir()
        self.marker = self.home / "zocko-id"
        self.marker.touch()
        self.enterContext(patch.object(rom_delete, "OS_ID", self.marker))
        self.files = downloads.Downloads(self.folder, self.root, launcher.SYSTEMS)
        self.addCleanup(self.files.close)
        self.inbox = rom_inbox.Inbox(self.root, self.files)

    def write(self, name, data=b"test disc"):
        file = self.folder / name
        file.write_bytes(data)
        return file

    def request(self, data):
        with self.files.guard:
            self.files._scan()
            return self.inbox.request(data)

    def items(self):
        result = self.request({"action": "rom-inbox"})
        self.assertTrue(result["ok"], result)
        for item in result["items"]:
            self.assertEqual(set(item), {"id", "name", "size"})
            self.assertRegex(item["id"], r"^inbox:[a-f0-9]{32}$")
            self.assertEqual(item["size"], (self.folder / item["name"]).stat().st_size)
        return {item["name"]: item["id"] for item in result["items"]}

    def preview(self, file):
        self.files.scan()
        key = self.items()[file.name]
        result = self.request({"action": "rom-delete-preview", "id": key})
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["path"], "Downloads/" + file.name)
        self.assertEqual(result["downloads"], [])
        self.assertEqual(result["size"], file.stat().st_size)
        self.assertTrue(result["token"])
        return dict(action="rom-delete", id=key, confirm="yes", token=result["token"])

    def refused(self, data):
        result = self.request(data)
        self.assertIs(result["ok"], False, result)
        self.assertTrue(result.get("error"))
        self.assertNotIn(str(self.home), result["error"])
        self.assertNotIn("token", result)

    def test_manual_n64_link_uses_no_extra_space_and_survives_rescan(self):
        import n64_file
        game = self.folder/"Archive.zip"
        other = self.write("Other.7z", b"bad data")
        with ZipFile(game, "w") as archive:
            archive.writestr("Readme.txt", b"Own cartridge")
            archive.writestr("Test/Demo.n64", bytes.fromhex("40123780")+bytes(8188))
        self.files.scan()
        keys = self.items()
        with patch.object(n64_file,"RUNTIME",self.home):
            self.refused(dict(action="n64-import", id=keys[other.name]))
            self.refused(dict(action="n64-import", id=keys[game.name], path="/etc"))
            result = self.request(dict(action="n64-import", id=keys[game.name]))
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["format"], "n64")
        self.assertTrue(os.path.samefile(game, self.root/"n64"/game.name))
        self.files.scan()
        self.assertNotIn(game.name,self.items())
        self.assertEqual(self.files.cache[game.name][1][0], "library")
        self.assertTrue(other.is_file())

    def test_only_stable_unimported_files_are_offered(self):
        disc = self.write("Übung.ISO")
        archive = self.write("Bad.zip", b"broken zip")
        self.assertEqual(self.items(), {})
        disc.write_bytes(b"still growing")
        self.assertEqual(set(self.items()), {archive.name})
        items = self.items()
        self.assertEqual(set(items), {archive.name, disc.name})
        self.assertNotEqual(items[archive.name], items[disc.name])
        self.assertEqual({name: row[0] for name, (_, row) in self.files.cache.items()},
                         {archive.name: "error", disc.name: "unknown"})

    def test_confirmation_removes_just_the_download(self):
        disc = self.write("Übung 1.iso")
        saved = self.write("Übung 1.sav")
        other = self.write("Other.zip")
        local = self.root / disc.name
        local.write_bytes(b"separate library copy")
        request = self.preview(disc)
        self.assertEqual(disc.read_bytes(), b"test disc")
        result = self.request(request)
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["size"], len(b"test disc"))
        self.assertFalse(disc.exists())
        self.assertNotIn(disc.name, self.files.cache)
        self.assertEqual(set(self.items()), {other.name})
        self.assertEqual(saved.read_bytes(), b"test disc")
        self.assertEqual(local.read_bytes(), b"separate library copy")
        disc.write_bytes(b"downloaded again")
        self.files.scan()
        self.refused(request)
        self.assertEqual(disc.read_bytes(), b"downloaded again")

    def test_imported_archive_is_not_offered_even_without_hardlink(self):
        game = b"NES\x1a\x01" + bytes(11 + 16384)
        (self.root / "nes").mkdir()
        (self.root / "nes/Example.nes").write_bytes(game)
        archive = self.folder / "Example.zip"
        with ZipFile(archive, "w") as out:
            out.writestr("Example.nes", game)
        self.files.scan()
        self.assertEqual(self.items(), {})
        self.assertEqual(self.files.cache[archive.name][1][0], "library")
        self.assertEqual(archive.stat().st_nlink, 1)

    def test_ignore_unfinished_unsafe_and_unrelated_files(self):
        for name in ("Game.iso.crdownload", "Ignore.iso.part", "Run.exe", "Run.sh", "Run.js",
                     "Notes.txt", "Game.srm", "Game.state2", "Game.sav.zip", "Game.state2 (1).zip",
                     "Savegames.zip", "Memory Card.zip", "BIOS.zip", "System.OTA.ZIP", ".hidden.iso"):
            self.write(name)
        os.utime(self.folder / "Ignore.iso.part", (1, 1))
        self.write("Empty.iso", b"")
        self.write("Executable.iso").chmod(0o700)
        (self.folder / "Directory.iso").mkdir()
        os.mkfifo(self.folder / "Pipe.iso")
        target = self.root / "Original.iso"
        target.write_bytes(b"keep")
        (self.folder / "Link.iso").symlink_to(target)
        os.link(target, self.folder / "Hardlink.iso")
        # The real scanner attempts at most six imports per pass.
        for _ in range(5):
            self.files.scan()
        self.assertEqual(self.items(), {})
        self.assertEqual(target.read_bytes(), b"keep")

    def test_reject_paths_ids_extra_fields_and_wrong_confirmation(self):
        first, second = self.write("First.iso"), self.write("Second.iso")
        self.files.scan()
        keys = self.items()
        for key in (None, [], "../First.iso", str(first), "rom:" + "a" * 32, "inbox:" + "0" * 32):
            with self.subTest(key=key):
                self.refused(dict(action="rom-delete-preview", id=key))
        self.refused(dict(action="rom-inbox", path=str(first)))
        self.refused(dict(action="rom-delete-preview", id=keys[first.name], path=second.name))
        for change in ({"confirm": True}, {"token": []}, {"token": "wrong"},
                       {"id": keys[second.name]}, {"path": second.name}):
            with self.subTest(change=change):
                self.refused(dict(self.preview(first), **change))
        self.assertTrue(first.exists() and second.exists())

    def test_expired_ticket_and_busy_lock(self):
        disc = self.write("Disc.iso")
        with patch.object(rom_inbox.time, "monotonic", return_value=100) as clock:
            request = self.preview(disc)
            clock.return_value += rom_delete.TTL + 1
            self.refused(request)
        for path in (self.marker, disc):
            with path.open("rb") as file:
                fcntl.flock(file, fcntl.LOCK_SH)
                self.refused(self.preview(disc))
        self.assertTrue(disc.exists())

    def test_replacement_same_size_and_mtime_needs_new_preview(self):
        disc = self.write("Disc.iso")
        request = self.preview(disc)
        mtime = disc.stat().st_mtime_ns
        replacement = self.write("Replacement.tmp", b"new bytes")
        os.utime(replacement, ns=(mtime, mtime))
        replacement.replace(disc)
        self.files.scan()
        self.assertNotEqual(self.items()[disc.name], request["id"])
        self.refused(request)
        self.assertEqual(disc.read_bytes(), b"new bytes")

    def test_links_after_preview_are_refused(self):
        external = self.root / "External.iso"
        external.write_bytes(b"keep")
        for kind in ("symlink", "hardlink"):
            with self.subTest(kind=kind):
                disc = self.write(kind + ".iso")
                request = self.preview(disc)
                if kind == "symlink":
                    disc.unlink()
                    disc.symlink_to(external)
                else:
                    os.link(disc, self.root / disc.name)
                self.refused(request)
                self.assertTrue(disc.exists())
        self.assertEqual(external.read_bytes(), b"keep")

    def test_descriptor_created_after_preview_preserves_disc(self):
        disc = self.write("Disc.iso")
        request = self.preview(disc)
        playlist = self.write("Game.m3u", b"Disc.iso\n")
        self.refused(request)
        self.assertTrue(playlist.exists() and disc.exists())


if __name__ == "__main__":
    unittest.main()
