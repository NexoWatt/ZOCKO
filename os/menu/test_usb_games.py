"""Use the real launcher with temporary game files, simulated mountinfo and sysfs."""
import base64
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "linux"))
import launcher
import usb_games as usb


NES = b"NES\x1a\x01" + bytes(11 + 16384)
PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=")
OPTIONS = "ro,nosuid,nodev,noexec,nosymfollow"


class GameStick(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.multiple(usb, ROOT=self.home / "zocko-games/ROMs",
                                         MOUNTS=self.home / "mountinfo", BLOCK=self.home / "block",
                                         BOOT_ID=self.home / "boot-id"))
        self.enterContext(patch.object(launcher, "ROM_HOME", self.home / "ZOCKO/ROMs"))
        self.game = self.write("nes/Übung 1/Test.NES", NES)
        self.game.with_suffix(".png").write_bytes(PNG)
        dev = self.game.stat().st_dev
        self.number = f"{os.major(dev)}:{os.minor(dev)}"
        self.disk = self.home / "sys/sdb"
        partition = self.disk / "sdb1"
        partition.mkdir(parents=True)
        (partition / "partition").write_text("1")
        (partition / "dev").write_text(self.number)
        (self.disk / "diskseq").write_text("45")
        usb.BLOCK.mkdir()
        (usb.BLOCK / self.number).symlink_to(partition)
        usb.BOOT_ID.write_text("test-boot")
        self.marker = usb.ROOT.parent / "medium"
        with launcher.directory(usb.ROOT) as fd:
            self.mid = usb._mount_id(fd).decode()
        self.mount()
        self.scan = Mock(side_effect=launcher.scan_games)
        self.library = usb.Library(self.scan, launcher.SYSTEMS)

    def write(self, name, data=b"test"):
        path = usb.ROOT / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path

    def mount(self, fs="vfat", flags=OPTIONS, medium="a"):
        usb.MOUNTS.write_text(f"{self.mid} 1 {self.number} /ROMs {usb.ROOT} {flags} - {fs} /dev/sdb1 ro\n")
        self.marker.write_text(f"{self.mid} {medium * 64}\n")

    def key(self):
        games, partial = self.library.snapshot()
        self.assertFalse(partial)
        self.assertEqual(list(games.values()), [self.game.relative_to(usb.ROOT)])
        key, = games
        self.assertRegex(key, "^rom:[0-9a-f]{32}$")
        return key

    def test_scan_lookup_cart_cover_and_storage(self):
        raw, = launcher.scan_games(usb.ROOT)[0]
        self.assertEqual(self.library.lookup(raw), (None, None))
        key = self.key()
        self.assertNotEqual(key, raw)
        self.assertEqual(key, self.key())
        self.scan.assert_called_once_with(usb.ROOT)
        root, entry = self.library.lookup(key)
        self.assertEqual(root / entry, self.game)
        with self.library.pin(key):
            self.assertEqual(base64.b64decode(launcher.read_cart(root, entry)), NES)
        cover = "data:image/png;base64," + base64.b64encode(PNG).decode()
        self.assertEqual(self.library.cover(key), cover)
        storage = self.library.storage()
        self.assertGreaterEqual(storage["total"], storage["free"])
        self.assertGreater(storage["total"], 0)
        self.assertFalse(launcher.ROM_HOME.exists())

    def test_filtered_single_file_formats_and_aliases(self):
        self.mount("exfat")
        for path in ("psx/Boot.exe", "ps2/Boot.elf", "psx/Disc.cue", "psx/Track.bin",
                     "psx/Playlist.m3u", "dreamcast/Game.gdi", "scummvm/Demo.scummvm",
                     "c64/Boot.prg", "3ds/App.3dsx", "dos/Demo.dosz", "nes/Other.sav",
                     "nes/Invalid.nes", "nes/.hidden.nes", "psx/Trick.exe.iso"):
            self.write(path)
        self.write("psx/Other.iso", b"MZ" + bytes(90))
        self.write("ps2/Hidden.iso", b"\x7fELF" + bytes(90))
        self.write("dos/Program.zip", b"PK\x03\x04")
        self.write("nes/-option.nes", NES)
        self.write("nes/Executable.nes", NES).chmod(0o700)
        (usb.ROOT / "nes/Link.nes").symlink_to(self.game)
        self.write("nes/Copy.nes", NES)
        (self.home / "linked.nes").hardlink_to(usb.ROOT / "nes/Copy.nes")
        allowed = [self.game, self.write("PlayStation 2/Game.iso"), self.write("PS1/Disc.chd"),
                   self.write("arcade/test.zip", b"PK\x03\x04")]
        games, partial = self.library.snapshot()
        self.assertFalse(partial)
        self.assertCountEqual(games.values(), [p.relative_to(usb.ROOT) for p in allowed])

    def test_no_scan_for_missing_ambiguous_or_unsafe_mounts(self):
        mount = usb.MOUNTS.read_text()
        invalid = ["", mount * 2, mount + mount.replace(str(usb.ROOT), str(usb.ROOT / "nes")),
                   mount.replace("vfat", "ext4"), mount.replace("ro,", "rw,"),
                   mount.replace(self.number, "9:999"), "999999 " + mount.split(" ", 1)[1]]
        invalid.extend(mount.replace(option + ",", "") for option in ("noexec", "nodev", "nosuid"))
        for data in invalid:
            with self.subTest(data=data):
                usb.MOUNTS.write_text(data)
                self.assertEqual(self.library.snapshot(), ({}, False))
                self.assertEqual(self.library.storage(), {})
        self.scan.assert_not_called()

    def test_stale_cover_and_launch_when_stick_disappears(self):
        key = self.key()
        self.assertTrue(self.library.cover(key))
        (self.disk / "diskseq").unlink()
        self.assertEqual(self.library.lookup(key), (None, None))
        self.assertEqual(self.library.cover(key), "")
        self.assertEqual(self.library.storage(), {})
        self.assertRaises(OSError, self.enterContext, self.library.pin(key))
        self.assertEqual(self.library.snapshot(), ({}, False))

    def test_same_medium_keeps_ids_but_launch_needs_new_scan_after_remount(self):
        key = self.key()
        (self.disk / "diskseq").write_text("72")
        self.assertEqual(self.library.lookup(key), (None, None))
        self.assertEqual(self.key(), key)
        self.mount(medium="b")
        self.assertEqual(self.library.lookup(key), (None, None))
        self.assertNotEqual(self.key(), key)
        self.assertEqual(self.library.cover(key), "")
        self.assertEqual(self.library.lookup(key), (None, None))

    def test_old_marker_never_assigns_next_device_previous_ids(self):
        key = self.key()
        self.marker.write_text("999999 " + "a" * 64 + "\n")
        fallback = self.key()
        self.assertNotEqual(fallback, key)
        self.marker.unlink()
        self.assertEqual(self.key(), fallback)
        (self.disk / "diskseq").write_text("46")
        self.assertNotEqual(self.key(), fallback)

    def test_exfat_volume_without_partition_table(self):
        self.mount("exfat")
        node = usb.BLOCK / self.number
        node.unlink()
        (self.disk / "dev").write_text(self.number)
        node.symlink_to(self.disk)
        self.assertEqual(self.library.lookup(self.key())[0], usb.ROOT)

    def test_unplug_while_scanning(self):
        def detach(root):
            found = launcher.scan_games(root)
            usb.MOUNTS.write_text("")
            return found
        self.scan.side_effect = detach
        self.assertEqual(self.library.snapshot(), ({}, False))

    def test_lost_mount_during_cover_or_launch_rejected(self):
        key = self.key()
        with patch.object(launcher.GameIndex, "cover", side_effect=lambda _: usb.MOUNTS.write_text("") or "img"):
            self.assertEqual(self.library.cover(key), "")
        self.mount()
        with self.assertRaises(OSError):
            with self.library.pin(key):
                self.mount(flags="rw")

    def test_file_swap_after_lookup_fails_before_launch(self):
        key = self.key()
        self.assertEqual(self.library.lookup(key)[0], usb.ROOT)
        self.write("nes/Replacement.nes", NES).replace(self.game)
        with self.assertRaises(OSError):
            with self.library.pin(key):
                self.fail("A replacement file must never reach the launcher")
        self.assertEqual(self.library.cover(key), "")

    def test_partial_scans_propagated(self):
        index, _ = launcher.scan_games(usb.ROOT)
        self.scan.side_effect = None
        self.scan.return_value = index, True
        games, partial = self.library.snapshot()
        self.assertTrue(partial)
        self.assertEqual(list(games.values()), list(index.values()))


if __name__ == "__main__":
    unittest.main()
