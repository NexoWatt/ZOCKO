"""USB updater tests use temporary directories, no real mounts or disks."""
import contextlib
from dataclasses import replace
import os
from pathlib import Path
import stat
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch, Mock

import slots
import usb_update as usb


class USBSource(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)
        self.root = self.work / "stick"
        self.root.mkdir()
        self.dest = self.work / "system.zip"
        self.sig = self.work / "signature"
        self.identity = usb.Identity("sdb", 31, "sdb1", os.makedev(8, 17))
        self.current = "0.11.9"
        self.new = "0.11.10"

    def plug(self):
        self.volumes = {self.identity: self.root}
        devices = patch.object(usb, "devices", side_effect=lambda: tuple(self.volumes))
        mounts = patch.object(usb, "_mounted", side_effect=lambda x: contextlib.nullcontext(self.volumes[x]))
        devices.start()
        self.addCleanup(devices.stop)
        self.mount = mounts.start()
        self.addCleanup(mounts.stop)

    def put(self, version=None, arch="aarch64", destination=None):
        file = (destination or self.root) / slots.name(arch, version or self.new)
        sig = file.with_name(file.name + ".sig")
        file.write_bytes(b"test" * 300000)
        sig.write_bytes(b"signature")
        return file, sig

    def find(self, arch="aarch64"):
        return usb.find(arch, self.current)

    def test_both_targets_scan_metadata_then_stage_private_files(self):
        self.plug()
        for arch in slots.MODELS:
            source, sig = self.put(arch=arch)
            with patch("builtins.open", side_effect=AssertionError("premature copy")):
                offer = self.find(arch)
            self.assertEqual((offer.identity, offer.size, offer.version),
                             (self.identity, source.stat().st_size, self.new))
            progress = []
            usb.copy(offer, self.dest, self.sig, progress.append)
            self.assertEqual(progress, [87, 100])
            for local, original in ((self.dest, source), (self.sig, sig)):
                self.assertEqual(local.read_bytes(), original.read_bytes())
                self.assertEqual(local.stat().st_mode & 0o077, 0)
                local.unlink()

    def test_insert_format_and_missing(self):
        self.plug()
        self.volumes.clear()
        with self.assertRaisesRegex(usb.Error, "Kein verfügbarer"):
            self.find()
        self.volumes[self.identity] = None
        with self.assertRaisesRegex(usb.Error, "FAT32"):
            self.find()
        self.volumes[self.identity] = self.root
        nested = self.root / "subdir"
        nested.mkdir()
        self.put(destination=nested)
        with self.assertRaisesRegex(usb.Error, "Hauptverzeichnis"):
            self.find()
        file, sig = self.put()
        for path in (file, sig):
            path.unlink()
            with self.assertRaisesRegex(usb.Error, "Datei fehlt"):
                self.find()
            self.put()

    def test_model_version_ambiguity(self):
        self.plug()
        self.put(arch="x86_64")
        with self.assertRaisesRegex(usb.Error, "RPi5-arm64"):
            self.find()
        self.put("0.11.8")
        with self.assertRaisesRegex(usb.Error, "Ältere"):
            self.find()
        self.put(self.current)
        with self.assertRaisesRegex(usb.Error, "bereits installiert"):
            self.find()
        self.put()
        self.assertEqual(self.find().version, self.new)
        self.volumes[replace(self.identity, name="sdb2")] = self.root
        with self.assertRaisesRegex(usb.Error, "Mehrere"):
            self.find()

    def test_strict_files_and_bounds(self):
        self.plug()
        file, sig = self.put()
        file.rename(file.with_name(file.name.lower()))
        sig.rename(sig.with_name(sig.name + ".txt"))
        with self.assertRaisesRegex(usb.Error, "Hauptverzeichnis"):
            self.find()
        for which, size in [(0, 0), (1, 0), (1, 4097), (0, usb.MAX_PACKAGE + 1)]:
            with self.put()[which].open("wb") as stream:
                stream.truncate(size)
            with self.assertRaisesRegex(usb.Error, "Ungültige"):
                self.find()

    def test_reinserted_stick_is_not_the_offer(self):
        self.plug()
        self.put()
        offer = self.find()
        self.volumes.clear()
        self.volumes[replace(self.identity, sequence=32)] = self.root
        self.mount.reset_mock()
        with self.assertRaisesRegex(usb.Error, "gewechselt"):
            usb.copy(offer, self.dest, self.sig, self.fail)
        self.mount.assert_not_called()

    def test_changed_files_cleanup_and_do_not_follow_links(self):
        self.plug()
        file, sig = self.put()
        offer = self.find()
        file.write_bytes(b"short")
        with self.assertRaisesRegex(usb.Error, "geändert"):
            usb.copy(offer, self.dest, self.sig, self.fail)
        self.assertFalse(self.sig.exists())
        self.put()
        file.unlink()
        file.symlink_to(sig)
        with self.assertRaises(usb.Error):
            self.find()
        with self.assertRaises(usb.Error):
            usb.copy(offer, self.dest, self.sig, self.fail)
        self.assertFalse(self.dest.exists())
        self.assertFalse(self.sig.exists())

    def test_partial_copy_and_existing_destination(self):
        self.plug()
        self.put()
        offer = self.find()
        def unplug(percent):
            raise OSError("private detail")
        with self.assertRaisesRegex(usb.Error, "abgebrochen") as ctx:
            usb.copy(offer, self.dest, self.sig, unplug)
        self.assertNotIn("private detail", str(ctx.exception))
        self.assertFalse(self.dest.exists())
        self.assertFalse(self.sig.exists())
        self.dest.write_bytes(b"existing")
        with self.assertRaises(usb.Error):
            usb.copy(offer, self.dest, self.sig, self.fail)
        self.assertEqual(self.dest.read_bytes(), b"existing")
        self.assertFalse(self.sig.exists())

    def test_filesystem_types(self):
        sector = bytearray(512)
        sector[-2:] = b"\x55\xaa"
        self.assertIsNone(usb._filesystem(sector))
        sector[3:11] = b"EXFAT   "
        self.assertEqual(usb._filesystem(sector), b"exfat")
        sector[3:11] = b"MSDOS5.0"
        sector[82:90] = b"FAT32   "
        self.assertEqual(usb._filesystem(sector), b"vfat")
        sector[-1] = 0
        self.assertIsNone(usb._filesystem(sector))

    def test_native_mount_flags_and_cleanup_on_exception(self):
        source = self.root / self.identity.name
        sector = bytearray(512)
        sector[-2:] = b"\x55\xaa"
        sector[82:90] = b"FAT32   "
        source.write_bytes(sector)
        tmp = self.work / "private"
        tmp.mkdir(mode=0o700)
        ident = replace(self.identity, number=tmp.stat().st_dev)
        libc = Mock()
        libc.mount.return_value = libc.umount2.return_value = 0
        disk = SimpleNamespace(st_mode=stat.S_IFBLK, st_rdev=ident.number)
        flags = SimpleNamespace(f_flag=os.ST_RDONLY)
        with patch.object(usb, "DEV", self.root), patch.object(os, "fstat", return_value=disk), \
             patch.object(usb.fcntl, "ioctl", return_value=ident.sequence.to_bytes(8, "little")), \
             patch.object(os, "statvfs", return_value=flags), patch.object(usb.ctypes, "CDLL", return_value=libc), \
             patch.object(tempfile, "mkdtemp", return_value=str(tmp)):
            with self.assertRaisesRegex(usb.Error, "removed"):
                with usb._mounted(ident) as root:
                    self.assertEqual(root, tmp / "media")
                    raise usb.Error("removed")
        args = libc.mount.call_args.args
        self.assertTrue(args[0].startswith(b"/proc/self/fd/"))
        self.assertEqual(args[2], b"vfat")
        self.assertEqual(args[3].value & 15, 15)
        libc.umount2.assert_called_once_with(bytes(tmp / "media"), 10)
        self.assertFalse(tmp.exists())

    def test_sysfs_usb_only_unmounted_and_not_boot(self):
        block, dev, boot, mounted = (self.work / x for x in ("block", "dev", "boot", "mounts"))
        block.mkdir()
        boot.write_text("sda\n")
        mounted.write_text("27 14 8:49 / /mnt ro - vfat /dev/sdd1 ro\n")
        numbers = {}
        for index, disk in enumerate(("sda", "sdb", "sdc", "sdd", "sde", "sdf")):
            diskpath = self.work / ("ata0" if disk == "sdc" else "usb2") / disk
            diskpath.mkdir(parents=True)
            (block / disk).symlink_to(diskpath)
            (diskpath / "diskseq").write_text("31")
            for part in range(1 if disk == "sdf" else 2):
                node = diskpath / (disk + "1") if part else diskpath
                node.mkdir(exist_ok=True)
                if part:
                    (node / "partition").write_text("1")
                (node / "holders").mkdir()
                (node / "dev").write_text(f"8:{index*16+part}")
                (node / "size").write_text("16384")
                numbers[node.name] = os.makedev(8, index * 16 + part)
            if disk == "sde":
                (diskpath / "holders" / "dm-1").touch()
        def fake_lstat(path):
            return SimpleNamespace(st_mode=stat.S_IFBLK, st_rdev=numbers[path.name])
        with patch.multiple(usb, BLOCK=block, DEV=dev, BOOT_DISK=boot, MOUNTS=mounted), \
             patch.object(Path, "lstat", fake_lstat), patch.object(usb, "_mounted") as mount:
            first, second = usb.devices()
            self.assertEqual(first, self.identity)
            self.assertEqual(second.name, "sdf")
            (block / "sdb" / "diskseq").write_text("32")
            self.assertNotIn(first, usb.devices())
            numbers["sdb1"] = 0
            self.assertEqual(usb.devices(), (second,))
            boot.unlink()
            self.assertEqual(usb.devices(), ())
            mount.assert_not_called()


if __name__ == "__main__":
    unittest.main()
