"""Simulate the private root socket, real OTA confirm() and both FAT sectors.

Run with python3 -IB os/test_oc_testboot.py in the integrated source tree.
All devices, firmware, reboot calls, mount transitions and session files are local fakes.
"""
import contextlib
import fcntl
import os
from pathlib import Path
import stat
import struct
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parent
android = SimpleNamespace(GET_BOARD_REVISION=0x10002, Unavailable=RuntimeError)
hardware = SimpleNamespace()
rom = SimpleNamespace(restore=lambda _: False)
with patch.dict(sys.modules, usb_update=SimpleNamespace(), android_boot=android,
                hardware=hardware, rom_usb=rom), patch.object(sys, "path", [str(ROOT), str(ROOT/"menu"), *sys.path]):
    import ota
    import slots
    import oc_testboot as oc
    import zocko_os as daemon

ON = {"action": "oc-on", "confirm": "yes"}
OFF = {"action": "oc-off", "confirm": "yes"}
STATUS = {"action": "oc-status"}


class TestBoot(unittest.TestCase):
    def bind(self, patcher):
        self.addCleanup(patcher.stop)
        return patcher.start()

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home = Path(tmp.name)
        self.boot, self.run, self.state, self.dt = [home / x for x in ("boot", "run", "state", "dt")]
        self.fw = self.dt / "chosen/bootloader"
        for path in (self.boot, self.run, self.state, self.fw):
            path.mkdir(parents=True)
        self.session = home / "os-id"
        self.session.touch()
        pi = home / "pi5"
        pi.touch()
        self.dt.joinpath("compatible").write_bytes(b"raspberrypi,5-model-b\0brcm,bcm2712\0")
        (self.fw/"partition").write_bytes(bytes.fromhex("00000001"))
        self.flag = self.run / "tryboot"
        self.cfg, self.test = self.boot/"config.txt", self.boot/"tryboot.txt"
        self.u = ota.Updater.__new__(ota.Updater)
        self.u.session_marker, self.u.ok, self.u.busy = self.session, True, False
        self.bind(patch.dict(sys.modules, oc_testboot=oc, ota=ota, slots=slots,
                             android_boot=android, hardware=hardware, rom_usb=rom))
        self.bind(patch.multiple(daemon, updates=self.u, OS_ID=self.session))
        self.bind(patch.object(daemon, "ota", ota, create=True))
        self.bind(patch.multiple(ota, BOOT=self.boot, RUN=self.run, STATE=self.state, ARCH="aarch64",
                                 devices=Mock(side_effect=lambda: (None, {}, self.slot, 0, 0)),
                                 boot_hashes=Mock(return_value={}), writable=contextlib.nullcontext))
        # ota.confirm() hard-codes /run/healthy. Redirect every such access.
        self.bind(patch.object(ota, "Path", side_effect=lambda path:
                               self.run/Path(path).name if str(path).startswith("/run/") else Path(path)))
        self.bind(patch.multiple(oc, PI=pi, DT=self.dt, VCIO=home/"vcio"))
        self.bind(patch.object(os, "sync"))
        self.reboot = self.bind(patch.object(subprocess, "run"))
        self.set_clock(2400, 960)
        android.property_call = lambda tag: 0xc04170 if tag == 0x10002 else 0
        hardware._temperature = lambda: 47
        self.load("A")

    def load(self, slot):
        self.slot = slot
        (self.run/"slot").write_text(slot)
        (self.run/"healthy").touch()
        self.cfg.write_bytes(slots.config(slot))
        self.test.write_bytes(slots.config(slot))
        (self.fw/"tryboot").write_bytes(bytes(4))

    def set_clock(self, arm, gpu):
        values = {3: arm, 5: gpu}
        if not hasattr(self, "clock"):
            self.clock = self.bind(patch.object(oc, "_clock"))
        self.clock.side_effect = lambda tag, ident: values[ident] if tag == oc.MAX_CLOCK else 600

    def next_boot(self, trial):
        self.flag.unlink(missing_ok=True)
        (self.run/"healthy").unlink(missing_ok=True)
        (self.run/"trial").unlink(missing_ok=True)
        if trial:
            (self.run/"trial").touch()
        (self.fw/"tryboot").write_bytes(int(trial).to_bytes(4, "big"))
        self.u.ok = self.u.busy = False
        return daemon.dispatch({"action": "ota-healthy"})

    def test_on_off_both_slots_real_confirm(self):
        for slot in "AB":
            self.load(slot)
            stock = slots.config(slot)
            self.assertTrue(daemon.dispatch(STATUS)["canEnable"])
            self.assertEqual(daemon.dispatch(ON), {"ok": True, "reboot": True})
            self.assertTrue(self.flag.is_file())
            self.assertEqual(self.cfg.read_bytes(), stock)
            self.assertEqual(self.test.stat().st_size, 512)
            self.assertEqual(self.test.read_bytes(), oc.profile(slot))
            self.assertIn(f"os_prefix={slot}/".encode(), self.test.read_bytes().splitlines())
            self.assertIn(b"[board-type=0x17]\narm_freq=2800\nv3d_freq=1050\n[all]", self.test.read_bytes())
            self.assertFalse(any(self.state.iterdir()))
            self.assertEqual(self.reboot.call_args.args[0], ["/sbin/reboot"])
            self.assertTrue(self.u.busy)
            self.assertTrue(self.next_boot(True)["ok"])
            self.assertEqual(self.cfg.read_bytes(), stock)
            self.set_clock(2800, 1050)
            status = daemon.dispatch(STATUS)
            self.assertTrue(status["active"] and status["verified"] and status["canDisable"])
            self.assertEqual((status["cpuNowMHz"], status["v3dNowMHz"]), (600, 600))
            self.assertFalse(status["canEnable"])
            self.set_clock(2800, None)
            self.assertFalse(daemon.dispatch(STATUS)["verified"])
            self.assertFalse(daemon.dispatch(ON)["ok"])
            hardware._temperature = lambda: 80
            self.assertTrue(daemon.dispatch(OFF)["reboot"])
            self.assertFalse(self.flag.exists())
            self.assertTrue(self.next_boot(False)["ok"])
            self.assertEqual(self.test.read_bytes(), stock)
            self.assertEqual(self.cfg.read_bytes(), stock)
            self.assertFalse(daemon.dispatch(STATUS)["active"])
            hardware._temperature = lambda: 47
            self.set_clock(2400, 960)

    def test_failed_boot_or_power_cut(self):
        daemon.dispatch(ON)
        self.assertTrue(self.next_boot(False)["ok"])
        self.assertFalse(self.flag.exists())
        self.assertEqual(self.test.read_bytes(), slots.config("A"))
        self.assertTrue(daemon.dispatch(STATUS)["canEnable"])

    def test_refuse_arbitrary_input(self):
        for req in ({"action":"oc-on"}, {**ON, "slot":"B"}, {**ON, "freq":"3000"},
                    {**ON, "confirm":"true"}, {**STATUS, "path":"x"}, OFF):
            self.assertFalse(daemon.dispatch(req)["ok"])
        self.reboot.assert_not_called()
        self.assertEqual(self.test.read_bytes(), slots.config("A"))

    def test_busy_and_shared_game_lock(self):
        self.u.busy = True
        self.assertFalse(daemon.dispatch(ON)["ok"])
        self.u.busy, self.u.ok = False, False
        self.assertFalse(daemon.dispatch(ON)["ok"])
        self.u.ok = True
        with self.u.transfer_guard():
            self.assertFalse(daemon.dispatch(ON)["ok"])
        self.reboot.assert_not_called()

    def test_pending_ota_and_foreign_markers(self):
        for path in [self.flag, *(self.state/name for name in ("ready", "pending", "trial"))]:
            path.write_bytes(b"B")
            self.assertFalse(daemon.dispatch(ON)["ok"])
            self.assertEqual(path.read_bytes(), b"B")
            path.unlink()
        (self.state/"pending").symlink_to(self.state/"absent")
        self.assertFalse(daemon.dispatch(ON)["ok"])
        self.reboot.assert_not_called()

    def test_block_during_oc_only(self):
        self.assertFalse(oc.blocked("ota-install"))
        daemon.dispatch(ON)
        self.assertTrue(oc.blocked("ota-install"))
        self.next_boot(True)
        for action in oc.PROTECTED:
            self.assertEqual(daemon.dispatch({"action":action}), {"ok":False, "error":oc.NORMAL})
        self.assertFalse(oc.blocked("ota-status"))
        self.assertFalse(oc.blocked("ota-healthy"))

    def test_real_ota_success_and_failure(self):
        for success in (True, False):
            self.load("A")
            self.test.write_bytes(slots.config("B"))
            (self.state/"trial").write_text("B")
            if success:
                self.slot = "B"
                (self.run/"slot").write_text("B")
            with patch.object(ota, "promote_previous"):
                self.assertTrue(self.next_boot(success)["ok"])
            self.assertEqual(self.cfg.read_bytes(), slots.config(self.slot))
            self.assertEqual(self.test.read_bytes(), slots.config(self.slot))
            self.assertFalse(daemon.dispatch(STATUS)["active"])
            self.assertFalse(oc.blocked("ota-install"))
            self.assertFalse((self.state/"trial").exists())

    def test_stale_cleanup_leaves_ota_ready_alone(self):
        self.test.write_bytes(oc.profile("A"))
        (self.state/"ready").write_bytes(b"B")
        self.next_boot(False)
        self.assertEqual(self.test.read_bytes(), oc.profile("A"))
        self.assertEqual((self.state/"ready").read_bytes(), b"B")

    def test_boot_validation(self):
        for target in (self.test, self.cfg):
            for wrong in (slots.config("B"), b"truncated", bytes(512)):
                target.write_bytes(wrong)
                self.assertFalse(daemon.dispatch(ON)["ok"])
                self.assertEqual(target.read_bytes(), wrong)
                self.load("A")
        for extra in ("autoboot.txt", "boot.img", "tryboot.img"):
            (self.boot/extra).touch()
            self.assertFalse(daemon.dispatch(ON)["ok"])
            (self.boot/extra).unlink()
        ota.boot_hashes.side_effect = ota.Failure("Invalid DTB")
        self.assertFalse(daemon.dispatch(ON)["ok"])
        self.reboot.assert_not_called()

    def test_guard_during_prepare(self):
        hardware._temperature = Mock(side_effect=[50, 75])
        self.assertFalse(daemon.dispatch(ON)["ok"])
        self.reboot.assert_not_called()
        self.assertFalse(self.flag.exists())
        self.assertEqual(self.test.read_bytes(), self.cfg.read_bytes())

    def test_bad_sensor_or_model(self):
        for temp in (None, 70, 90):
            hardware._temperature = lambda: temp
            self.assertFalse(daemon.dispatch(ON)["ok"])
        hardware._temperature = lambda: 51
        for rev, flags in ((0xc04180, 0), (0xc04170, 1), (0xc04170, 0x10000)):
            android.property_call = lambda tag: rev if tag == android.GET_BOARD_REVISION else flags
            self.assertFalse(daemon.dispatch(ON)["ok"])
        with patch.object(ota, "ARCH", "x86_64"):
            self.assertFalse(daemon.dispatch(STATUS)["supported"])
            self.assertFalse(daemon.dispatch(ON)["ok"])
        self.reboot.assert_not_called()

    def test_reboot_or_sync_failure(self):
        self.reboot.side_effect = subprocess.TimeoutExpired("reboot", 8)
        self.assertFalse(daemon.dispatch(ON)["ok"])
        self.assertFalse(self.flag.exists())
        self.assertFalse(self.u.busy)
        self.assertEqual(self.test.read_bytes(), self.cfg.read_bytes())
        self.reboot.reset_mock()
        with patch.object(ota, "write", side_effect=OSError("FAT")):
            self.assertFalse(daemon.dispatch(ON)["ok"])
        self.reboot.assert_not_called()
        self.assertFalse(self.flag.exists())

    def test_startup_contract(self):
        if not (ROOT/"bin/shutdown").is_file():
            self.skipTest("Partial checkout without boot scripts")
        shutdown = (ROOT/"bin/shutdown").read_text()
        setup = (ROOT/"bin/setup").read_text()
        self.assertIn("[ -f /run/tryboot ]", shutdown)
        self.assertIn('0xa1b2c3d4, b"0 tryboot"', shutdown)
        self.assertIn("/proc/device-tree/chosen/bootloader/tryboot", setup)
        self.assertIn("/run/healthy", setup)
        self.assertIn("reboot -f", setup)


class Mailbox(unittest.TestCase):
    def test_mailbox_validation(self):
        packet = struct.pack("<8I", 32, 0x80000000, oc.MAX_CLOCK, 8, 0x80000008, 3, 2800000000, 0)
        with patch.object(os, "open", return_value=42), patch.object(os, "close"), \
                patch.object(os, "fstat", return_value=SimpleNamespace(st_mode=stat.S_IFCHR)), \
                patch.object(fcntl, "ioctl", return_value=packet) as ioctl:
            self.assertEqual(oc._clock(oc.MAX_CLOCK, 3), 2800)
            self.assertIsNone(oc._clock(oc.MAX_CLOCK, 5))
            self.assertIsNone(oc._clock(oc.MEASURED, 3))
            self.assertIsNone(oc._clock(0x38002, 3))
            self.assertEqual(ioctl.call_count, 3)
            ioctl.return_value = bytes(32)
            self.assertIsNone(oc._clock(oc.MAX_CLOCK, 3))


if __name__ == "__main__":
    unittest.main()
