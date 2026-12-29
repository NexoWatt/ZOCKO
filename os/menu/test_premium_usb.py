"""Simulate every privileged operation. No devices or actual mounts are used."""
import fcntl
import os
from pathlib import Path
import stat
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import premium_usb as usb

OPEN = {"action": "backup-usb-open", "confirm": "yes"}
EJECT = {"action": "backup-usb-eject"}
FLAGS = "nodev,noexec,nosuid,nosymfollow"


class BackupUSB(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.updates = SimpleNamespace(ok=True, busy=False)
        self.marker = self.home / "session"
        self.marker.touch()
        self.enterContext(patch.object(usb, "ROOT", self.home / "backups/usb"))
        self.enterContext(patch.object(usb.ota, "STATE", self.home))
        self.enterContext(patch.multiple(usb.usb, MOUNTS=self.home / "mountinfo", DEV=self.home))
        self.enterContext(patch.multiple(os, getuid=lambda: 0, geteuid=lambda: 0))
        self.enterContext(patch.multiple(usb.rom_usb, OS_ID=self.marker, _present=lambda device: True,
                                         _folder=lambda p, mode: p.mkdir(mode, exist_ok=True)))
        self.drive = usb.usb.Identity("sdb", 31, "sdb1", os.makedev(8, 17))
        self.devices = self.enterContext(patch.object(usb.usb, "devices", return_value=(self.drive,)))
        self.device = self.home / "sdb1"
        self.device.write_bytes(bytes(82) + b"FAT32   " + bytes(420) + b"\x55\xaa")
        self.sequence = self.enterContext(patch.object(usb.fcntl, "ioctl", return_value=(31).to_bytes(8, "little")))
        real = os.fstat

        def synthetic(fd):
            if real(fd).st_ino == self.device.stat().st_ino:
                return SimpleNamespace(st_mode=stat.S_IFBLK, st_rdev=self.drive.number)
            return real(fd)

        self.enterContext(patch.object(os, "fstat", side_effect=synthetic))
        self.volume = self.home / "simulated-media"
        self.folder = self.volume / usb.LABEL
        self.folder.mkdir(parents=True)
        self.sites = {}
        self.write_mounts()
        self.failure = ""
        self.libc = self.enterContext(patch.object(usb.ctypes, "CDLL")).return_value
        self.libc.mount.side_effect = self.mount
        self.libc.umount2.side_effect = self.unmount

    def write_mounts(self):
        usb.usb.MOUNTS.write_text("".join(
            f"{mid} 1 8:17 {subdir} {path} {opts} - vfat /dev/sdb1 rw\n"
            for path, (mid, subdir, opts) in self.sites.items()))

    def mount(self, source, target, fs, flags, options):
        path = Path(os.fsdecode(target))
        if path == usb._private():
            self.assertTrue(source.startswith(b"/proc/self/fd/"))
            self.assertIn(fs, (b"vfat", b"exfat"))
            if path not in self.sites:
                self.assertEqual(flags.value, usb.usb._READ_ONLY)
                self.assertEqual(options, b"uid=1000,gid=1000,dmask=0077,fmask=0177")
                self.volume.rename(path)
                self.sites[path] = (51, "/", "ro," + FLAGS)
            else:
                self.assertEqual(flags.value, (usb.usb._READ_ONLY & ~1) | usb.REMOUNT)
                self.assertIn("ro,", self.sites[path][2])
                if self.failure == "readonly":
                    return -1
                self.sites[path] = (51, "/", "rw," + FLAGS)
        else:
            self.assertEqual(path, usb.ROOT)
            self.assertEqual(source, bytes(usb._private() / usb.LABEL))
            self.assertEqual(flags.value, usb.rom_usb.MS_BIND)
            self.assertIn("rw,", self.sites[usb._private()][2])
            if self.failure == "bind":
                return -1
            self.sites[path] = (52, "/ZOCKO-BACKUP", "rw," + (FLAGS if self.failure != "unsafe" else "nodev"))
        self.write_mounts()
        return 0

    def unmount(self, target, flags):
        self.assertEqual(flags, usb.rom_usb.UMOUNT_NOFOLLOW)
        if self.failure == "busy":
            return -1
        path = Path(os.fsdecode(target))
        if path == usb._private():
            path.rename(self.volume)
            path.mkdir(mode=0o700)
        del self.sites[path]
        self.write_mounts()
        return 0

    def test_explicit_mount_fat_and_exfat_then_eject(self):
        for exfat in (False, True):
            if exfat:
                self.device.write_bytes(bytes(3) + b"EXFAT   " + bytes(499) + b"\x55\xaa")
            self.assertEqual(usb.handle(OPEN, self.updates), dict(ok=True, active=True))
            self.assertEqual(set(self.sites), {usb.ROOT})
            self.assertFalse(usb.handle(OPEN, self.updates)["ok"])
            self.assertEqual(usb.handle(EJECT, self.updates), dict(ok=True, active=False))
            self.assertFalse(self.sites)
        self.assertEqual(self.libc.mount.call_count, 6)

    def test_only_confirmed_command_and_one_free_stick(self):
        for req in (None, {}, {"action": "backup-usb-open"}, dict(OPEN, path="/dev/sda"),
                    dict(OPEN, confirm=True), dict(EJECT, id=1), {"action": "rom-usb-eject"}):
            self.assertFalse(usb.handle(req, self.updates)["ok"])
        with patch.object(os, "geteuid", return_value=1000):
            self.assertFalse(usb.handle(OPEN, self.updates)["ok"])
        for devices in ((), (self.drive, self.drive)):
            self.devices.return_value = devices
            self.assertFalse(usb.handle(OPEN, self.updates)["ok"])
        self.libc.mount.assert_not_called()

    def test_update_guard_and_busy_session(self):
        for status in (None, SimpleNamespace(busy=True), SimpleNamespace(ok=False, busy=False)):
            self.assertFalse(usb.handle(OPEN, status)["ok"])
        for key in ("ready", "pending", "trial"):
            path = self.home / key
            path.touch()
            self.assertFalse(usb.handle(OPEN, self.updates)["ok"])
            path.unlink()
        with self.marker.open("rb") as session:
            fcntl.flock(session, fcntl.LOCK_SH)
            self.assertFalse(usb.handle(OPEN, self.updates)["ok"])
            self.assertFalse(usb.handle(EJECT, self.updates)["ok"])
        self.libc.mount.assert_not_called()

    def test_never_make_mixed_or_unprepared_media_writable(self):
        for marker in ("ROMs", "EFI", "config.txt", "test.ota.zip", "foo"):
            path = self.volume / marker
            path.mkdir()
            self.assertFalse(usb.handle(OPEN, self.updates)["ok"])
            path.rmdir()
        other = self.folder / "other"
        other.touch()
        self.assertFalse(usb.handle(OPEN, self.updates)["ok"])
        other.unlink()
        self.folder.rmdir()
        self.assertFalse(usb.handle(OPEN, self.updates)["ok"])
        self.folder.symlink_to(self.home)
        self.assertFalse(usb.handle(OPEN, self.updates)["ok"])
        self.assertFalse(self.sites)
        self.assertTrue(all(call.args[3].value == usb.usb._READ_ONLY for call in self.libc.mount.call_args_list))

    def test_existing_history_accepts_only_the_expected_layout(self):
        title = self.folder / usb.STORE / ("a" * 64)
        title.mkdir(parents=True)
        save = title / ("1798549200000-" + "0" * 64 + ".zsave")
        save.write_bytes(b"Only file metadata is inspected as root.")
        self.assertTrue(usb.handle(OPEN, self.updates)["ok"])
        self.assertTrue(usb.handle(EJECT, self.updates)["ok"])
        save.unlink()
        save.symlink_to(self.marker)
        self.assertFalse(usb.handle(OPEN, self.updates)["ok"])
        self.assertFalse(self.sites)

    def test_identity_change_and_unsupported_partition(self):
        self.sequence.return_value = bytes(8)
        self.assertFalse(usb.handle(OPEN, self.updates)["ok"])
        self.sequence.return_value = (31).to_bytes(8, "little")
        self.device.write_bytes(bytes(54) + b"FAT16   " + bytes(448) + b"\x55\xaa")
        self.assertFalse(usb.handle(OPEN, self.updates)["ok"])
        self.libc.mount.assert_not_called()

    def test_failures_clean_up_and_block_unsafe_eject(self):
        for self.failure in ("readonly", "bind", "unsafe"):
            self.assertFalse(usb.handle(OPEN, self.updates)["ok"])
            self.assertFalse(self.sites)
        self.failure = ""
        self.assertTrue(usb.handle(OPEN, self.updates)["ok"])
        self.failure = "busy"
        self.assertFalse(usb.handle(EJECT, self.updates)["ok"])
        self.assertIn(usb.ROOT, self.sites)
        self.failure = ""
        self.assertTrue(usb.handle(EJECT, self.updates)["ok"])

    def test_foreign_mount_never_touched(self):
        self.sites[usb.ROOT] = (51, "/ROMs", "ro," + FLAGS)
        self.write_mounts()
        self.assertFalse(usb.handle(EJECT, self.updates)["ok"])
        self.assertFalse(usb.handle(OPEN, self.updates)["ok"])
        self.libc.umount2.assert_not_called()
        self.libc.mount.assert_not_called()


if __name__ == "__main__":
    unittest.main()
