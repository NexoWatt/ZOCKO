"""Simulate Linux mountinfo and USB devices. Never mount a filesystem."""
from contextlib import contextmanager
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
import rom_usb as rom


class GameStick(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.identity = rom.usb.Identity("sdb", 21, "sdb1", os.makedev(8, 17))
        self.marker = self.home / "id"
        self.marker.touch()
        self.updates = SimpleNamespace(busy=False, ok=True)
        self.enterContext(patch.multiple(rom, ROOT=self.home / "games/ROMs", OS_ID=self.marker,
                                         _restored=False, _active=None))
        self.enterContext(patch.object(rom.ota, "STATE", self.home))
        self.enterContext(patch.multiple(rom.usb, MOUNTS=self.home / "mountinfo", DEV=self.home,
                                         BLOCK=self.home / "sys"))
        self.mounts = {}
        self.write_mounts()
        self.usb_parent = self.home / "usb1" / "1-3"
        self.usb_parent.mkdir(parents=True)
        for key, value in (("idVendor", "abcd"), ("idProduct", "0123"), ("serial", "SN123")):
            (self.usb_parent / key).write_text(value)
        disk = rom.usb.BLOCK / "sdb"
        disk.parent.mkdir()
        (self.usb_parent / "block/sdb").mkdir(parents=True)
        disk.symlink_to(self.usb_parent / "block/sdb")
        (disk / "sdb1").mkdir(parents=True)
        (disk / "diskseq").write_text("21")
        (disk / "sdb1/dev").write_text("8:17")
        (disk / "sdb1/size").write_text("126000000")
        self.device = self.home / "sdb1"
        self.device.write_bytes(bytes(66) + b"\x29ID01" + bytes(11) + b"FAT32   " + bytes(420) + b"\x55\xaa")
        self.devices = self.enterContext(patch.object(rom.usb, "devices", return_value=(self.identity,)))
        self.libc = self.enterContext(patch.object(rom.ctypes, "CDLL")).return_value
        self.chown = self.enterContext(patch.object(rom.os, "fchown"))
        self.libc.mount.side_effect = self.mount
        self.libc.umount2.side_effect = self.unmount
        self.seq = self.enterContext(patch.object(rom.fcntl, "ioctl", return_value=(21).to_bytes(8, "little")))
        real_stat = os.fstat
        self.block_numbers = {self.device.stat().st_ino: self.identity.number}

        def simulated_stat(fd):
            st = real_stat(fd)
            if st.st_ino in self.block_numbers:
                return SimpleNamespace(st_mode=stat.S_IFBLK, st_rdev=self.block_numbers[st.st_ino])
            return st

        self.enterContext(patch.object(rom.os, "fstat", side_effect=simulated_stat))
        self.volume = rom._private()
        (self.volume / "ROMs").mkdir(parents=True)
        self.options = "ro,nodev,nosuid,noexec,nosymfollow"
        self.inject = ""

    def write_mounts(self):
        rom.usb.MOUNTS.write_text("".join(
            f"{mid} 1 8:17 / {path} {opts} - vfat /dev/sdb1 ro\n"
            for path, (mid, opts) in self.mounts.items()))

    def mount(self, source, target, fs, flags, options):
        path = Path(os.fsdecode(target))
        if path == self.volume:
            self.assertTrue(source.startswith(b"/proc/self/fd/"))
            self.assertIn(fs, (b"vfat", b"exfat"))
            self.assertEqual(flags.value, 1 | 2 | 4 | 8 | 256 | 1024)
            self.assertEqual(options, b"uid=1000,gid=1000,dmask=0077,fmask=0177")
            self.assertEqual(stat.S_IMODE(path.parent.stat().st_mode), 0o700)
            self.mounts[path] = (41, self.options)
        else:
            self.assertEqual(path, rom.ROOT)
            self.assertEqual(source, bytes(self.volume / "ROMs"))
            self.assertEqual(flags.value, rom.MS_BIND)
            if self.inject == "bind":
                return -1
            self.mounts[path] = (42, "rw" if self.inject == "rw" else self.options)
        self.write_mounts()
        return 0

    def unmount(self, target, flags):
        self.assertEqual(flags, rom.UMOUNT_NOFOLLOW)
        if self.inject == "busy":
            return -1
        del self.mounts[Path(os.fsdecode(target))]
        self.write_mounts()
        return 0

    def call(self, operation):
        return rom.handle({"action": "rom-usb-" + operation}, self.updates)

    def extra_volume(self, separate=False):
        disk, name, minor = ("sdc", "sdc1", 33) if separate else ("sdb", "sdb2", 18)
        other = rom.usb.Identity(disk, 21, name, os.makedev(8, minor))
        node = rom.usb.BLOCK / disk / name
        node.mkdir(parents=True)
        (node / "size").write_text("65536")
        (node / "dev").write_text(f"8:{minor}")
        extra = self.home / name
        extra.write_bytes(bytes(3) + b"EXFAT   " + bytes(89) + b"ID02" + bytes(406) + b"\x55\xaa")
        self.block_numbers[extra.stat().st_ino] = other.number
        self.devices.return_value = (other, self.identity)
        root = self.home / (name + "-root")
        root.mkdir()
        self.probes = []

        @contextmanager
        def private_probe(device):
            self.probes.append(device)
            self.assertFalse(self.mounts)
            try:
                yield self.volume if device == self.identity else root
            finally:
                self.assertFalse(self.mounts)
                self.assertFalse((rom.ROOT.parent / "medium").exists())

        self.enterContext(patch.object(rom.usb, "_mounted", private_probe))
        return other, root

    def test_hidden_non_game_partition_ignores_unsupported_format(self):
        other, _ = self.extra_volume()
        (self.home / other.name).write_bytes(bytes(512))
        self.assertTrue(self.call("open")["active"])
        self.assertEqual(self.probes, [self.identity])
        self.assertEqual(rom._active[0], self.identity)
        self.assertEqual(set(self.mounts), {rom.ROOT})

    def test_only_eligible_roms_volume_is_published(self):
        other, root = self.extra_volume()
        self.assertTrue(self.call("open")["active"])
        self.assertEqual(self.probes, [other, self.identity])
        self.assertEqual(rom._active[0], self.identity)
        self.assertTrue(self.call("eject")["ok"])
        (root / "ROMs").mkdir()
        (root / "EFI").mkdir()
        self.devices.return_value = (self.identity, other)
        self.assertTrue(self.call("open")["active"])
        self.assertEqual(rom._active[0], self.identity)

    def test_ambiguous_roms_partitions_and_drives_stay_private(self):
        for separate in (False, True):
            with self.subTest(separate=separate):
                _, root = self.extra_volume(separate)
                (root / "ROMs").mkdir()
                result = self.call("open")
                self.assertFalse(result["ok"])
                self.assertIn("Mehrere", result["error"])
                self.assertIsNone(rom._active)
                self.libc.mount.assert_not_called()

    def test_restore_probes_only_the_remembered_partition(self):
        self.remember()
        self.reboot()
        _, root = self.extra_volume()
        (root / "ROMs").mkdir()
        self.assertTrue(rom.restore(self.updates))
        self.assertEqual(rom._active[0], self.identity)
        self.assertEqual(self.probes, [self.identity])

    def test_media_changed_during_private_scan(self):
        other, _ = self.extra_volume()
        devices = self.devices.return_value
        self.devices.side_effect = lambda: (other,) if self.identity in self.probes else devices
        self.assertEqual(self.call("open"), {"ok": False, "error": rom.CHANGED})
        self.libc.mount.assert_not_called()
        self.assertIsNone(rom._active)

    def test_open_status_eject_and_exfat(self):
        for exfat in (False, True):
            if exfat:
                self.device.write_bytes(bytes(3) + b"EXFAT   " + bytes(499) + b"\x55\xaa")
            self.assertEqual(self.call("status"), {"ok": True, "active": False, "remembered": False})
            self.assertEqual(self.call("open"), {"ok": True, "active": True, "remembered": False})
            self.assertEqual(self.call("open"), {"ok": True, "active": True, "remembered": False})
            self.assertTrue(self.call("status")["active"])
            self.assertEqual(set(self.mounts), {rom.ROOT})
            self.assertEqual(self.call("eject"), {"ok": True, "active": False, "remembered": False})
            self.assertFalse(self.mounts)
        self.assertEqual(self.libc.mount.call_count, 4)

    def test_no_paths_no_ambiguity_no_pending_updates(self):
        for req in (None, {}, {"action": "rom-usb-open", "device": "/dev/sda"}, {"action": "rom-usb"}):
            self.assertFalse(rom.handle(req, self.updates)["ok"])
        self.updates.busy = True
        self.assertFalse(self.call("open")["ok"])
        self.updates.busy = False
        for key in ("trial", "pending", "ready"):
            marker = self.home / key
            marker.touch()
            self.assertFalse(self.call("open")["ok"])
            marker.unlink()
        for devices in ((), (self.identity, self.identity)):
            self.devices.return_value = devices
            self.assertFalse(self.call("open")["ok"])
        self.libc.mount.assert_not_called()

    def test_identity_and_filesystem_before_mount(self):
        self.seq.return_value = bytes(8)
        self.assertFalse(self.call("open")["ok"])
        self.seq.return_value = (21).to_bytes(8, "little")
        self.device.write_bytes(bytes(54) + b"FAT16   " + bytes(448) + b"\x55\xaa")
        self.assertFalse(self.call("open")["ok"])
        self.libc.mount.assert_not_called()

    def test_system_update_and_missing_roms_refused(self):
        for name in ("EFI", "zocko-os-0.1.1-pi.ota.zip.sig", "cmdline.txt"):
            marker = self.volume / name
            marker.touch()
            self.assertFalse(self.call("open")["ok"])
            self.assertFalse(self.mounts)
            marker.unlink()
        (self.volume / "ROMs").rmdir()
        self.assertFalse(self.call("open")["ok"])
        (self.volume / "ROMs").symlink_to(self.home)
        self.assertFalse(self.call("open")["ok"])
        self.assertFalse(self.mounts)

    def test_lock_and_busy_files_prevent_ejection(self):
        self.assertTrue(self.call("open")["active"])
        with self.marker.open("rb") as session:
            fcntl.flock(session, fcntl.LOCK_SH)
            self.assertFalse(self.call("eject")["ok"])
            self.assertTrue(self.call("status")["active"])
        self.inject = "busy"
        self.assertFalse(self.call("eject")["ok"])
        self.inject = ""
        self.assertTrue(self.call("eject")["ok"])

    def test_restart_cleanup_and_replaced_disk(self):
        self.assertTrue(self.call("open")["ok"])
        rom._active = None
        self.assertFalse(self.call("status")["active"])
        self.assertFalse(self.mounts)
        self.assertTrue(self.call("open")["ok"])
        (rom.usb.BLOCK / "sdb/diskseq").write_text("22")
        self.assertFalse(self.call("open")["ok"])
        self.assertFalse(self.mounts)

    def test_mount_or_flag_failure_cleans_up(self):
        for self.inject in ("bind", "rw"):
            self.assertFalse(self.call("open")["ok"])
            self.assertFalse(self.mounts)

    def test_orphan_private_mount_and_changed_options(self):
        self.mounts[self.volume] = (41, self.options)
        self.write_mounts()
        self.assertFalse(self.call("status")["active"])
        self.assertFalse(self.mounts)
        self.assertTrue(self.call("open")["active"])
        self.mounts[rom.ROOT] = (42, "rw,nosuid,nodev,noexec")
        self.write_mounts()
        self.assertFalse(self.call("status")["active"])
        self.assertFalse(self.mounts)

    def test_symlink_target_aborts_before_mount(self):
        rom.ROOT.symlink_to(self.home)
        self.assertFalse(self.call("open")["ok"])
        self.libc.mount.assert_not_called()

    def reboot(self):
        self.mounts.clear()
        (rom.ROOT.parent / "medium").unlink(missing_ok=True)
        self.write_mounts()
        rom._active = None
        rom._restored = False
        self.libc.mount.reset_mock()
        self.devices.reset_mock()

    def remember(self):
        self.assertTrue(self.call("open")["active"])
        self.assertEqual(self.call("remember"), {"ok": True, "active": True, "remembered": True})
        stored = self.home / rom.RECORD
        self.assertEqual(stat.S_IMODE(stored.stat().st_mode), 0o600)
        self.assertNotIn("SN123", stored.read_text())
        self.assertNotIn("sdb", stored.read_text())

    def test_remember_opt_in_only_and_restore_once(self):
        self.assertFalse(self.call("remember")["ok"])
        self.assertFalse(rom.restore(self.updates))
        self.devices.assert_not_called()
        self.remember()
        self.reboot()
        self.assertTrue(self.call("status")["remembered"])
        self.devices.assert_not_called()
        self.assertTrue(rom.restore(self.updates))
        self.assertEqual(self.libc.mount.call_count, 2)
        (rom.usb.BLOCK / "sdb/diskseq").write_text("99")
        self.assertEqual(self.call("status"), {"ok": True, "active": False, "remembered": True})
        self.assertFalse(rom.restore(self.updates))
        self.assertEqual(self.libc.mount.call_count, 2)
        self.assertEqual(self.call("forget"), {"ok": True, "active": False, "remembered": False})

    def test_replacements_rejected_before_mount(self):
        self.remember()
        self.reboot()
        for path, data in ((self.usb_parent / "serial", b"OTHER"),
                           (rom.usb.BLOCK / "sdb/sdb1/size", b"6400000"),
                           (self.device, bytes(67) + b"DIFF" + self.device.read_bytes()[71:])):
            old = path.read_bytes()
            path.write_bytes(data)
            self.assertFalse(rom.restore(self.updates))
            self.assertFalse(self.call("open")["ok"])
            self.libc.mount.assert_not_called()
            self.assertTrue(self.call("status")["remembered"])
            path.write_bytes(old)
            self.reboot()

    def test_exfat_no_hardware_serial_and_changed_disk_name(self):
        (self.usb_parent / "serial").unlink()
        header = bytes(3) + b"EXFAT   " + bytes(89) + b"ID01" + bytes(406) + b"\x55\xaa"
        self.device.write_bytes(header)
        self.remember()
        self.reboot()
        (rom.usb.BLOCK / "sdb/sdb1").rename(rom.usb.BLOCK / "sdb/sdc1")
        (rom.usb.BLOCK / "sdb/diskseq").write_text("28")
        (rom.usb.BLOCK / "sdb").rename(rom.usb.BLOCK / "sdc")
        self.device = self.device.rename(self.home / "sdc1")
        self.seq.return_value = (28).to_bytes(8, "little")
        self.devices.return_value = (rom.usb.Identity("sdc", 28, "sdc1", self.identity.number),)
        self.assertTrue(rom.restore(self.updates))
        self.assertEqual(self.call("forget"), {"ok": True, "active": True, "remembered": False})
        self.assertIn(rom.ROOT, self.mounts)
        self.assertTrue(self.call("remember")["ok"])
        self.assertFalse(self.call("eject")["remembered"])
        self.assertFalse((self.home / rom.RECORD).exists())

    def test_eject_failure_keeps_link_and_updates_block_reconnect(self):
        self.remember()
        self.inject = "busy"
        self.assertFalse(self.call("eject")["ok"])
        self.assertTrue(self.call("status")["remembered"])
        self.reboot()
        self.updates.busy = True
        self.assertFalse(rom.restore(self.updates))
        self.libc.mount.assert_not_called()
        self.assertFalse(rom.handle({"action": "rom-usb-restore"}, self.updates)["ok"])

    def test_corrupt_state_and_symlink_never_select_a_disk(self):
        link = self.home / rom.RECORD
        link.write_text("invalid")
        self.assertFalse(rom.restore(self.updates))
        self.assertFalse(self.call("forget")["remembered"])
        link.symlink_to(self.device)
        self.assertFalse(self.call("open")["ok"])
        self.assertFalse(self.call("forget")["remembered"])
        self.assertTrue(self.device.is_file())
        self.libc.mount.assert_not_called()

    def test_invalid_fat_identifier_allows_manual_use_only(self):
        self.device.write_bytes(bytes(66) + b"\x29" + bytes(15) + self.device.read_bytes()[82:])
        self.assertTrue(self.call("open")["active"])
        self.assertFalse(self.call("remember")["ok"])
        self.assertFalse(self.call("status")["remembered"])
        self.assertFalse((rom.ROOT.parent / "medium").exists())

    def test_marker_read_only_for_kiosk_and_removed_on_eject(self):
        self.assertTrue(self.call("open")["active"])
        marker = rom.ROOT.parent / "medium"
        self.assertEqual(stat.S_IMODE(rom.ROOT.parent.stat().st_mode), 0o755)
        self.assertEqual(self.chown.call_args.args[1:], (-1, 1000))
        self.assertEqual(stat.S_IMODE(marker.stat().st_mode), 0o440)
        self.assertRegex(marker.read_text(), r"^42 [a-f0-9]{64}\n$")
        self.assertTrue(self.call("eject")["ok"])
        self.assertFalse(marker.exists())


if __name__ == "__main__":
    unittest.main()
