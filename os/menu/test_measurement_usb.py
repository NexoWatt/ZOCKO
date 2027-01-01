"""Simulate Linux bind mounts and media failures. Never touch a real block device."""
import fcntl
import os
from pathlib import Path
import unittest
from unittest.mock import patch

import test_rom_usb as fixture
import rom_usb as rom
import measurement_usb as export
import zocko_os as service

ON = {"action": "rom-usb-measure-on", "confirm": "yes"}
OFF = {"action": "rom-usb-measure-off"}


class Session(unittest.TestCase):
    def setUp(self):
        self.stick = stick = fixture.GameStick()
        self.addCleanup(stick.doCleanups)
        stick.setUp()
        self.target = rom._reports()
        self.source = stick.volume / "ZOCKO-MESSUNGEN/ASCHORBIT"
        self.libc = stick.libc
        self.error = ""
        self.enterContext(patch.object(service, "updates", stick.updates))
        self.enterContext(patch.multiple(os, getuid=lambda: 0, geteuid=lambda: 0))
        self.enterContext(patch.object(rom, "_folder", lambda path, mode: (path.mkdir(mode, exist_ok=True), path.chmod(mode))))
        self.libc.mount.side_effect = self.mount

    def mount(self, source, target, fs, flags, options):
        path = Path(os.fsdecode(target))
        s = self.stick
        if flags.value & export.REMOUNT:
            self.assertEqual(flags.value, (rom.usb._READ_ONLY & ~1) | export.REMOUNT)
            self.assertEqual(path, s.volume)
            self.assertIn("ro,", s.mounts[rom.ROOT][1])
            self.assertNotIn(self.target, s.mounts)
            if self.error == "write":
                return -1
            if self.error == "swap":
                (rom.usb.BLOCK / "sdb/diskseq").write_text("22")
            s.mounts[path] = (41, s.options.replace("ro,", "rw,"))
        elif path == self.target:
            self.assertEqual(flags.value, rom.MS_BIND)
            self.assertEqual(source, bytes(self.source))
            self.assertTrue(self.source.is_dir())
            self.assertIn("rw,", s.mounts[s.volume][1])
            if self.error == "bind":
                return -1
            s.mounts[path] = (44, "rw,nodev" if self.error == "flags" else s.options.replace("ro,", "rw,"))
        else:
            return s.mount(source, target, fs, flags, options)
        s.write_mounts()
        return 0

    def test_explicit_session_only_and_reopen(self):
        for exfat in (False, True):
            with self.subTest(exfat=exfat):
                if exfat:
                    self.stick.device.write_bytes(bytes(3) + b"EXFAT   " + bytes(499) + b"\x55\xaa")
                self.assertFalse(service.dispatch(ON)["ok"])
                self.assertTrue(self.stick.call("open")["active"])
                self.assertNotIn(self.target, self.stick.mounts)
                self.assertTrue(service.dispatch(ON)["measurements"])
                self.assertTrue(self.stick.call("status")["measurements"])
                self.assertEqual(set(self.stick.mounts), {rom.ROOT, self.target})
                self.assertIn("ro,", self.stick.mounts[rom.ROOT][1])
                self.assertIn("rw,", self.stick.mounts[self.target][1])
                n = self.libc.mount.call_count
                self.assertTrue(service.dispatch(ON)["measurements"])
                self.assertEqual(self.libc.mount.call_count, n)
                self.assertNotIn("measurements", service.dispatch(OFF))
                self.assertEqual(set(self.stick.mounts), {rom.ROOT})
                self.assertTrue(service.dispatch(ON)["measurements"])
                self.assertTrue(self.stick.call("eject")["ok"])
                self.assertFalse(self.stick.mounts)
                self.assertNotIn("measurements", self.stick.call("open"))
                self.assertEqual(set(self.stick.mounts), {rom.ROOT})
                self.assertTrue(self.stick.call("eject")["ok"])

    def test_no_path_input_and_no_autostart(self):
        self.stick.call("open")
        for data in ({'action':ON["action"]}, dict(ON,path="/tmp"), dict(ON,confirm="true"),
                     dict(OFF,device="sda"), dict(action="rom-usb-measure-sync")):
            self.assertFalse(rom.handle(data,self.stick.updates)["ok"])
        self.assertNotIn(self.target, self.stick.mounts)
        with patch.object(os, "getuid", return_value=1000):
            self.assertFalse(rom.handle(ON,self.stick.updates)["ok"])
        with self.stick.marker.open("rb") as session:
            fcntl.flock(session, fcntl.LOCK_SH)
            self.assertFalse(service.dispatch(ON)["ok"])
        self.stick.updates.busy = True
        self.assertFalse(service.dispatch(ON)["ok"])
        self.stick.updates.busy = False
        (self.stick.home / "ready").touch()
        self.assertFalse(service.dispatch(ON)["ok"])
        self.assertFalse(self.source.exists())

    def test_reject_swapped_device_even_during_mount(self):
        self.stick.call("open")
        self.error = "swap"
        self.assertFalse(service.dispatch(ON)["ok"])
        self.assertFalse(self.stick.mounts)
        self.assertFalse(self.source.exists())

    def test_no_follow_and_read_only_recovery(self):
        self.stick.call("open")
        for self.error in ("write", "bind", "flags"):
            self.assertFalse(service.dispatch(ON)["ok"])
            self.assertEqual(set(self.stick.mounts), {rom.ROOT})
            self.assertTrue(self.stick.call("status")["active"])
        self.error = ""
        self.source.rmdir()
        self.source.symlink_to(self.stick.home)
        self.assertFalse(service.dispatch(ON)["ok"])
        self.assertEqual(set(self.stick.mounts), {rom.ROOT})

    def test_busy_export_prevents_eject_restart_clears_mounts(self):
        self.stick.call("open")
        self.assertTrue(service.dispatch(ON)["ok"])
        self.stick.inject = "busy"
        self.assertFalse(self.stick.call("eject")["ok"])
        self.assertTrue(self.stick.call("status")["measurements"])
        self.stick.inject = ""
        rom._active = None
        self.assertFalse(self.stick.call("status")["active"])
        self.assertFalse(self.stick.mounts)


if __name__ == "__main__":
    unittest.main()
