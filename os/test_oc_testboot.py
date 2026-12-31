"""Simulate the private root socket, real OTA confirm() and both FAT sectors.

Run with python3 -IB os/test_oc_testboot.py in the integrated source tree.
All devices, firmware, reboot calls, mount transitions and session files are local fakes.
"""
import contextlib
import fcntl
import io
import json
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
import zipfile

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
FIXED_ON = {"action": "oc-fixed", "confirm": "yes"}
BOOST_ON = {"action": "oc-boost", "confirm": "yes"}
OFF = {"action": "oc-off", "confirm": "yes"}
STATUS = {"action": "oc-status"}
SAMPLE = {"action": "oc-sample"}
GAME = {"action": "oc-game", "token": "b1" * 32, "confirm": "yes"}
RESUME = {"action": "oc-resume"}
RETURN = {"action": "oc-return", "confirm": "yes"}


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
        self.pref, self.once = self.state / oc.PREF, self.state / oc.INTENT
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
        self.bind(patch.multiple(oc, PI=pi, DT=self.dt, VCIO=home/"vcio", HWMON=home/"hwmon"))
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

    def enable(self):
        self.assertEqual(daemon.dispatch(ON), {"ok":True, "reboot":False, "enabled":True})
        self.assertFalse(self.u.busy)
        self.assertFalse(self.flag.exists())
        self.assertFalse(self.once.exists())
        self.assertEqual(self.test.read_bytes(), self.cfg.read_bytes())
        self.assertEqual(stat.S_IMODE(self.pref.stat().st_mode), 0o600)
        state = daemon.dispatch(STATUS)
        self.assertTrue(state["gameOnly"] and state["enabled"] and state["canDisable"])
        self.assertFalse(state["active"] or state["canEnable"])
        self.assertEqual(state["bootProfile"], "werk")

    def game(self):
        self.assertEqual(daemon.dispatch(GAME), {"ok":True, "reboot":True})
        self.assertEqual(stat.S_IMODE(self.once.stat().st_mode), 0o600)
        self.assertTrue(self.flag.exists() and self.u.busy)

    def request_boost(self):
        response = daemon.dispatch(BOOST_ON)
        for field in ("ok", "enabled", "reboot"):
            self.assertIs(response.get(field), True, response)
        # Older versions must still be able to read the original opt-in.
        self.assertEqual(json.loads(self.pref.read_bytes()), {"enabled":True})
        self.assertEqual(stat.S_IMODE(self.pref.stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE((self.state/oc.BOOST).stat().st_mode), 0o600)
        self.assertTrue(self.flag.is_file() and self.u.busy)
        self.assertEqual(self.cfg.read_bytes(), slots.config(self.slot))
        self.assertEqual(self.test.read_bytes(), oc.profile(self.slot))
        self.assertFalse(self.once.exists())

    def boot_boost(self):
        self.set_clock(2800, 1050)
        self.assertTrue(self.next_boot(True)["ok"])
        state = daemon.dispatch(STATUS)
        for field in ("active", "verified", "continuous", "enabled"):
            self.assertIs(state.get(field), True, state)
        self.assertFalse(state["paused"])
        self.assertEqual(state["bootProfile"], "cpu2800-v3d1050")
        resume = daemon.dispatch(RESUME)
        self.assertTrue(resume["ok"])
        self.assertEqual(resume["token"], "")
        self.assertFalse(self.once.exists() or self.flag.exists())

    def stock_after(self, phase="stop", *, arm=2400, gpu=960):
        (self.run/".zocko-start").write_bytes(f"{self.slot} {phase}".encode())
        self.set_clock(arm, gpu)
        self.assertTrue(self.next_boot(False)["ok"])

    def assert_boost_paused(self):
        state = daemon.dispatch(STATUS)
        self.assertTrue(state["continuous"] and state["paused"], state)
        self.assertFalse(state["active"] or state["verified"])
        self.assertEqual(state["bootProfile"], "werk")
        self.assertTrue((self.state/oc.BOOST).is_file())
        self.assertFalse(daemon.dispatch(GAME)["ok"])
        self.assertFalse(self.flag.exists() or self.once.exists())
        self.assertEqual(self.test.read_bytes(), slots.config(self.slot))

    def start_fixed(self):
        self.assertEqual(daemon.dispatch(FIXED_ON), {"ok":True, "reboot":True, "enabled":True})
        self.assertTrue(self.flag.exists())
        self.assertEqual(self.cfg.read_bytes(), slots.config(self.slot))
        raw = self.test.read_bytes()
        self.assertEqual(raw, oc.profile(self.slot, fixed=True))
        self.assertEqual(len(raw), 512)
        self.assertNotEqual(raw, oc.profile(self.slot))
        self.assertIn(b"[board-type=0x17]\narm_freq=2800\narm_freq_min=2800\nv3d_freq=1050\nv3d_freq_min=1050\n[all]",raw)
        for option in (b"force_turbo", b"over_voltage", b"temp_limit", b"gpu_freq"):
            self.assertNotIn(option,raw)

    def verify_fixed(self):
        self.clock.side_effect = lambda tag, ident: 700 if tag == oc.MEASURED else {3:2800, 5:1050}[ident]
        self.assertTrue(self.next_boot(True)["ok"])
        state = daemon.dispatch(STATUS)
        self.assertEqual(state["bootProfile"], "fixed2800-v3d1050", state)
        for prop in ("fixed", "enabled", "active", "continuous", "verified", "canDisable"):
            self.assertIs(state[prop], True)
        self.assertEqual([state[k] for k in ("cpuMinMHz","v3dMinMHz","cpuNowMHz","v3dNowMHz")],
                         [2800,1050,700,700])
        self.assertEqual(daemon.dispatch(RESUME)["token"], "")
        self.assertTrue(all(oc.blocked(action) for action in oc.PROTECTED))
        self.assertFalse(daemon.dispatch(GAME)["ok"])

    def test_corrupt_fixed_record_restores_factory_and_offers_explicit_reset(self):
        self.start_fixed()
        broken = self.state / oc.BOOST
        broken.write_bytes(b'{"phase":"st')
        self.set_clock(2800, 1050)
        with patch.object(oc, "_sector", side_effect=AssertionError):
            self.assertTrue(self.next_boot(True)["ok"])
        self.assertTrue(self.u.busy)
        self.assertFalse(self.flag.exists())
        self.assertEqual(self.reboot.call_count, 2)
        self.stock_after()
        self.assertEqual(self.test.read_bytes(), self.cfg.read_bytes())
        self.assertEqual(broken.read_bytes(), b'{"phase":"st')
        status = daemon.dispatch(STATUS)
        self.assertTrue(status["canReset"])
        self.assertFalse(status["canBoost"] or status["active"])
        self.assertTrue(daemon.dispatch(OFF)["ok"])
        self.assertFalse(broken.exists())
        self.assertFalse(daemon.dispatch(STATUS)["enabled"])

    def test_manual_stock_return_even_after_boost_record_is_lost(self):
        self.start_fixed()
        self.verify_fixed()
        (self.state / oc.BOOST).write_bytes(b"broken")
        self.assertTrue(daemon.dispatch(STATUS)["canReset"])
        self.assertFalse(daemon.dispatch(STATUS)["verified"])
        self.assertTrue(daemon.dispatch(RETURN)["reboot"])
        self.assertFalse(self.flag.exists())
        self.stock_after()
        self.assertEqual(self.cfg.read_bytes(), self.test.read_bytes())

    def test_corrupt_boost_never_overwrites_ota_trial(self):
        ota.save_record(oc.BOOST, {"phase":"invalid"})
        self.test.write_bytes(slots.config("B"))
        (self.state/"ready").write_bytes(b"B")
        oc.healthy(self.u)
        self.assertFalse(daemon.dispatch(STATUS).get("canReset"))
        self.assertEqual(self.test.read_bytes(), slots.config("B"))
        self.reboot.assert_not_called()

    def legacy_rollback(self):
        self.start_fixed()
        self.verify_fixed()
        self.assertTrue(daemon.dispatch(RETURN)["reboot"])
        self.stock_after()
        self.assertEqual(oc._boost_record(), {"fixed":True,"phase":"armed"})
        record = dict(slot="B", version="0.12.34", boot={}, size=4096, sha256="fake")
        with patch.multiple(ota, devices=lambda: (None, {slots.SLOTS["B"]:None}, "A", 0, 0),
                            read_record=Mock(return_value=record), system_size=Mock(return_value=4096),
                            system_hash=Mock(return_value="fake"), pi_check=Mock()):
            return daemon.dispatch({"action":"ota-rollback","confirm":"yes"})

    def test_fixed_downgrade_is_readable_as_paused_by_legacy_os(self):
        self.assertTrue(self.legacy_rollback()["ok"])
        self.assertEqual(json.loads((self.state/oc.BOOST).read_bytes()), {"phase":"paused"})
        self.assertEqual(self.test.read_bytes(), slots.config("B"))

    def test_failed_legacy_rollback_restores_preference(self):
        self.reboot.side_effect=[None, None, subprocess.TimeoutExpired("reboot",10)]
        self.assertFalse(self.legacy_rollback()["ok"])
        self.assertEqual(oc._boost_record(), {"fixed":True,"phase":"armed"})
        self.assertFalse(oc._pending())

    def test_fixed_confirmed_slots_clean_rearm_and_off(self):
        for slot in "AB":
            self.load(slot)
            self.assertIs(daemon.dispatch(STATUS)["fixed"], False)
            self.start_fixed()
            self.verify_fixed()
            self.stock_after()
            self.assertEqual(self.test.read_bytes(), oc.profile(slot, fixed=True))
            self.verify_fixed()
            self.assertTrue(daemon.dispatch(OFF)["reboot"])
            self.stock_after()
            self.assertEqual(self.test.read_bytes(), slots.config(slot))
            self.assertFalse(daemon.dispatch(STATUS)["fixed"] or self.flag.exists())

    def test_fixed_reject_wrong_missing_bounds_or_sector(self):
        for error in ("minimum", "unknown", "sector", "upper", "thermal"):
            with self.subTest(error=error):
                self.start_fixed()
                if error=="sector":
                    self.test.write_bytes(oc.profile("A"))
                def value(tag, ident):
                    if tag==oc.MIN_CLOCK and ident==5 and error in ("minimum","unknown"):
                        return 500 if error=="minimum" else None
                    if tag==oc.MAX_CLOCK and ident==3 and error=="upper":return 2400
                    return {3:2800, 5:1050}[ident]
                self.clock.side_effect=value
                with patch.object(hardware,"_temperature",return_value=76 if error=="thermal" else 45):
                    self.assertTrue(self.next_boot(True)["ok"])
                self.assertTrue(self.u.busy)
                self.assertFalse(daemon.dispatch(STATUS)["verified"])
                self.stock_after()
                self.assert_boost_paused()
                state = daemon.dispatch(STATUS)
                self.assertTrue(state["fixed"])
                if error in ("upper","minimum","unknown"):
                    self.assertIn("Mindest- oder Höchstwerte",state["message"])
                if error=="thermal":
                    self.assertIn("Temperatur",state["message"])
                self.assertTrue(daemon.dispatch(OFF)["ok"])

    def test_stopped_fan_at_sixty_denies_boost_and_pauses_after_restart(self):
        fan=oc.HWMON/"hwmon1"
        fan.mkdir(parents=True)
        (fan/"name").write_text("pwmfan\n")
        (fan/"fan1_input").write_text("0\n")
        hardware._temperature=lambda:61
        self.assertIn("Lüfter",daemon.dispatch(STATUS)["message"])
        self.assertFalse(daemon.dispatch(FIXED_ON)["ok"])
        self.assertFalse(self.flag.is_file() or self.reboot.called)
        hardware._temperature=lambda:46
        self.start_fixed()
        hardware._temperature=lambda:60
        self.assertTrue(self.next_boot(True)["ok"])
        self.assertTrue(self.u.busy)
        (fan/"fan1_input").write_text("3100\n")
        self.stock_after()
        self.assert_boost_paused()
        self.assertIn("Lüfter",daemon.dispatch(STATUS)["message"])

    def test_fixed_ota_and_failure_recovery(self):
        self.start_fixed()
        self.verify_fixed()
        self.assertTrue(daemon.dispatch(RETURN)["reboot"])
        self.stock_after()
        self.assertTrue(daemon.dispatch(STATUS)["fixed"])
        self.test.write_bytes(slots.config("B"))
        ota.publish_ready("B")
        self.assertFalse(daemon.dispatch(FIXED_ON)["ok"])
        ota.arm_trial("A","B","ready")
        self.slot="B"
        (self.run/"slot").write_text("B")
        with patch.object(ota,"promote_previous"):
            self.assertTrue(self.next_boot(True)["ok"])
        self.assertTrue(daemon.dispatch(STATUS)["fixed"])
        self.assertFalse(self.flag.exists())
        self.stock_after()
        self.verify_fixed()
        self.stock_after(phase="crash")
        self.assert_boost_paused()
        self.request_boost()
        self.boot_boost()
        self.assertFalse(daemon.dispatch(STATUS)["fixed"])

    def test_fixed_only_via_confirmed_profile(self):
        for request in ({"action":"oc-fixed"},dict(FIXED_ON,confirm=True),
                        dict(FIXED_ON,min=2800),dict(BOOST_ON,fixed=True),dict(GAME,fixed=True)):
            self.assertFalse(daemon.dispatch(request)["ok"])
        with self.u.transfer_guard():
            self.assertFalse(daemon.dispatch(FIXED_ON)["ok"])
        for bogus in (1,"yes",False,None):
            ota.save_record(oc.BOOST,{"phase":"active","fixed":bogus})
            self.assertFalse(daemon.dispatch(FIXED_ON)["ok"])
        self.assertFalse(self.flag.exists() or self.reboot.called)

    def test_fixed_never_consumes_game_intent(self):
        self.enable()
        self.game()
        self.test.write_bytes(oc.profile("A",fixed=True))
        self.set_clock(2800,1050)
        self.assertTrue(self.next_boot(True)["ok"])
        self.assertFalse(daemon.dispatch(STATUS)["verified"])
        self.assertEqual(daemon.dispatch(RESUME)["token"],"")
        self.assertTrue(self.u.busy)

    def test_boost_rearms_once_after_clean_shutdown(self):
        self.request_boost()
        self.boot_boost()
        self.assertEqual(self.reboot.call_count, 1)
        self.stock_after()
        self.assertTrue(self.flag.is_file())
        self.assertEqual(self.test.read_bytes(), oc.profile("A"))
        self.assertEqual(self.cfg.read_bytes(), slots.config("A"))
        self.assertTrue(daemon.dispatch({"action":"ota-healthy"})["ok"])
        self.assertFalse(daemon.dispatch(BOOST_ON)["ok"])
        self.boot_boost()
        self.assertEqual(self.reboot.call_count, 2)

    def test_boost_off_removes_boost_and_existing_game_setting(self):
        self.load("B")
        self.enable()
        saved = self.pref.read_bytes()
        self.request_boost()
        self.boot_boost()
        self.assertEqual(self.pref.read_bytes(), saved)
        self.assertFalse(daemon.dispatch(GAME)["ok"])
        for action in oc.PROTECTED:
            self.assertFalse(daemon.dispatch({"action":action})["ok"])
        with patch.object(oc, "_sector", side_effect=AssertionError):
            self.assertTrue(daemon.dispatch(OFF)["reboot"])
        self.assertFalse(any(path.exists() for path in (self.pref, self.state/oc.BOOST, self.once, self.flag)))
        self.stock_after()
        self.stock_after()
        state = daemon.dispatch(STATUS)
        self.assertFalse(state["enabled"] or state["continuous"] or state["active"])
        self.assertEqual(self.reboot.call_count, 2)

    def test_boost_maintenance_returns_to_stock_once(self):
        self.request_boost()
        self.boot_boost()
        with self.u.transfer_guard():
            for req in (RETURN, OFF, BOOST_ON):
                self.assertFalse(daemon.dispatch(req)["ok"])
        self.assertEqual(self.reboot.call_count, 1)
        self.assertTrue(daemon.dispatch(RETURN)["reboot"])
        self.stock_after()
        state = daemon.dispatch(STATUS)
        self.assertTrue(state["continuous"] and state["enabled"])
        self.assertFalse(state["active"] or self.flag.exists() or oc.blocked("ota-install"))
        self.assertEqual(self.test.read_bytes(), slots.config("A"))
        self.assertEqual(self.reboot.call_count, 2)
        self.stock_after()
        self.assertTrue(self.flag.exists())
        self.assertEqual(self.reboot.call_count, 3)

    def offer_boost_update(self, *, fixed=False):
        # Exercise the actual dispatch, worker, ZIP layout, records, FAT checks
        # and reboot markers. No network, signature tool or block devices.
        self.u = daemon.updates = ota.Updater(self.session)
        self.assertTrue(daemon.dispatch({"action":"ota-healthy"})["ok"])
        if fixed:
            self.start_fixed()
            self.verify_fixed()
        else:
            self.request_boost()
            self.boot_boost()
        self.maintenance = self.state / ota.MAINTENANCE
        self.version = slots.VERSION.rsplit(".", 1)[0] + "." + str(ota.numeric(slots.VERSION)[2] + 1)
        self.stage = dict(action="ota-boost-stage", version=self.version, confirm="yes")
        self.apply = dict(self.stage, action="ota-boost-apply")
        package = io.BytesIO()
        dtb = (struct.pack(">II", 0xd00dfeed, 40) + b"raspberrypi,5-model-b").ljust(40, b"\0")
        with zipfile.ZipFile(package, "w") as archive:
            archive.writestr("system.json", json.dumps(dict(layout=1, arch="aarch64", version=self.version)))
            archive.writestr("rootfs", b"hsqs" + bytes(96))
            for name in ota.PI_FILES:
                data = {"kernel_2712.img": bytes(56) + b"ARM\x64", "initramfs": b"\x1f\x8b"}.get(name, dtb)
                archive.writestr("boot/" + name, data)
        payload = package.getvalue()
        asset = dict(browser_download_url="https://example.invalid/ota", size=len(payload))
        self.u.offer = self.version, [asset, {"size": 3}]
        self.verified_on = []

        def verify(path, signature):
            self.verified_on.append((oc._trial(), self.test.read_bytes()))
            ota.check(path.read_bytes() == payload and signature.read_bytes() == b"sig", "Signatur ungültig.")

        def install(path, version, progress):
            with zipfile.ZipFile(path) as archive:
                slots.validate(archive, "aarch64", version)
                ota.save_record("pi-boot.json", ota.pi_expected(archive))
                for name in ota.PI_FILES:
                    dest = self.boot/"B"/name
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    dest.write_bytes(archive.read("boot/" + name))
            (self.boot/"B/cmdline.txt").write_bytes(slots.cmdline("B"))
            self.test.write_bytes(slots.config("B"))
            ota.publish_ready("B")

        self.install = self.bind(patch.object(ota, "install", side_effect=install))
        self.bind(patch.object(ota, "verify", side_effect=verify))
        self.bind(patch.object(ota, "fetch", side_effect=lambda src, dest, *_:
                               dest.write_bytes(payload if src == asset else b"sig")))
        self.bind(patch.object(ota, "staging_area", return_value=self.state))
        self.bind(patch.object(ota.shutil, "disk_usage", return_value=SimpleNamespace(free=2*ota.STATE_MIN)))
        self.bind(patch.object(ota.usb_update, "Error", RuntimeError, create=True))
        self.bind(patch.object(ota.threading, "Thread", side_effect=lambda *, target, daemon:
                               SimpleNamespace(start=target)))

    def stage_boost_update(self, *, fixed=False):
        self.offer_boost_update(fixed=fixed)
        before = self.test.read_bytes()
        for request in (dict(self.stage, action="ota-install"), dict(self.stage, confirm="no"),
                        dict(self.stage, version=slots.VERSION)):
            self.assertFalse(daemon.dispatch(request)["ok"])
        result = daemon.dispatch(self.stage)
        self.assertEqual(result.get("prepared"), self.version, result)
        self.assertEqual(self.verified_on, [(True, before)])
        self.assertEqual(self.cfg.read_bytes(), slots.config("A"))
        self.assertEqual(self.test.read_bytes(), before)
        self.assertFalse(self.maintenance.exists() or self.flag.exists() or (self.state/"ready").exists())
        self.install.assert_not_called()
        self.assertEqual(self.reboot.call_count, 1)

    def plan_boost_update(self, *, fixed=False):
        self.stage_boost_update(fixed=fixed)
        result = daemon.dispatch(self.apply)
        self.assertTrue(result.get("reboot"), result)
        self.assertFalse(daemon.dispatch(self.apply)["ok"])
        self.assertEqual(self.reboot.call_count, 2)
        self.assertTrue(self.maintenance.exists())
        self.assertFalse(self.flag.exists())
        self.assertEqual(self.test.read_bytes(), oc.profile("A", fixed=fixed))
        self.install.assert_not_called()

    def boot_update(self, phase="stop", **clocks):
        # New service instance, as on a genuine power cycle. The stage must
        # survive startup cleanup only if a confirmed restart was recorded.
        self.u = daemon.updates = ota.Updater(self.session)
        self.stock_after(phase, **clocks)
        self.assertFalse(self.maintenance.exists())
        self.assertFalse(any((self.state/name).exists() for name in ota.STAGED))
        self.assertEqual(self.cfg.read_bytes(), slots.config("A"))
        self.assertFalse(self.u.busy or self.u.resuming)
        self.assertNotIn("updateResumed", daemon.dispatch({"action":"ota-healthy"}))

    def run_boost_update(self, *, fixed):
        self.plan_boost_update(fixed=fixed)
        self.boot_update()
        self.assertEqual(self.verified_on, [(True, oc.profile("A", fixed=fixed)), (False, slots.config("A"))],
                         self.u.message)
        self.install.assert_called_once()
        self.assertTrue(self.flag.exists(), self.u.message)
        self.assertEqual((self.state/"trial").read_text(), "B")
        self.assertEqual(self.reboot.call_count, 3)
        self.slot = "B"
        (self.run/"slot").write_text("B")
        self.u = daemon.updates = ota.Updater(self.session)
        with patch.object(ota, "promote_previous"), patch.object(slots, "VERSION", self.version):
            result = self.next_boot(True)
        self.assertTrue(result["ok"])
        self.assertNotIn("clockRestart", result)
        self.assertEqual(self.cfg.read_bytes(), slots.config("B"))
        self.assertFalse(self.flag.exists() or (self.state/"trial").exists())
        self.assertEqual(self.reboot.call_count, 3)
        self.stock_after()
        self.assertTrue(self.flag.exists())
        self.assertEqual(self.test.read_bytes(), oc.profile("B", fixed=fixed))
        self.install.assert_called_once()

    def test_update_boost_stage_stock_install_trial_and_restore(self):
        self.run_boost_update(fixed=False)

    def test_update_fixed_stage_stock_install_trial_and_restore(self):
        self.run_boost_update(fixed=True)

    def test_update_boost_reject_unverified_and_unsafe(self):
        self.offer_boost_update()
        self.set_clock(2400, 960)
        self.assertFalse(daemon.dispatch(self.stage)["ok"])
        self.set_clock(2800, 1050)
        hardware._temperature = lambda: 90
        self.assertFalse(daemon.dispatch(self.stage)["ok"])
        ota.fetch.assert_not_called()
        self.install.assert_not_called()

    def test_update_boost_rejects_one_game_only(self):
        self.enable()
        self.game()
        self.set_clock(2800, 1050)
        self.assertTrue(self.next_boot(True)["ok"])
        state = daemon.dispatch(STATUS)
        self.assertTrue(state["verified"] and state["active"] and not state["continuous"])
        with self.assertRaises(ota.Failure):
            oc.check_boost_update(self.u)

    def test_update_boost_game_lock_wrong_version_and_failed_restart_leave_no_plan(self):
        self.stage_boost_update()
        self.assertFalse(daemon.dispatch(dict(self.apply, version=slots.VERSION))["ok"])
        with self.u.transfer_guard():
            self.assertFalse(daemon.dispatch(self.apply)["ok"])
        self.assertEqual(self.reboot.call_count, 1)
        self.assertFalse(self.maintenance.exists())
        self.reboot.side_effect = subprocess.TimeoutExpired("reboot", 8)
        self.assertFalse(daemon.dispatch(self.apply)["ok"])
        self.assertFalse(self.maintenance.exists() or self.u.busy)
        self.assertTrue(daemon.dispatch(STATUS)["verified"])
        self.assertEqual(self.u.prepared, self.version)
        self.reboot.side_effect = None
        self.boot_update("run")
        self.install.assert_not_called()

    def test_update_boost_power_cut_never_retries(self):
        self.plan_boost_update()
        self.boot_update("run")
        self.assert_boost_paused()
        self.assertEqual(len(self.verified_on), 1)
        self.stock_after()
        self.assert_boost_paused()
        self.install.assert_not_called()

    def test_update_boost_service_restart_cannot_replace_stock_boot(self):
        self.plan_boost_update()
        self.u = daemon.updates = ota.Updater(self.session)
        self.assertNotIn("updateResumed", daemon.dispatch({"action":"ota-healthy"}))
        self.assertTrue(self.maintenance.exists())
        self.assertEqual(len(self.verified_on), 1)
        self.install.assert_not_called()
        self.boot_update()
        self.install.assert_called_once()

    def test_update_boost_rejects_remaining_arm_boost_on_stock_boot(self):
        self.plan_boost_update()
        self.boot_update(arm=2800)
        self.assertEqual(len(self.verified_on), 1)
        self.assertFalse(self.flag.exists())
        self.install.assert_not_called()

    def test_update_boost_rejects_remaining_v3d_boost_on_stock_boot(self):
        self.plan_boost_update(fixed=True)
        self.boot_update(gpu=1050)
        self.assertEqual(len(self.verified_on), 1)
        self.assertFalse(self.flag.exists())
        self.install.assert_not_called()

    def test_update_boost_missing_maintenance_preference_does_not_authorise_install(self):
        self.plan_boost_update()
        (self.state/oc.BOOST).unlink()
        self.boot_update()
        self.assertEqual(len(self.verified_on), 1)
        self.install.assert_not_called()

    def test_update_boost_unexpected_plan_cannot_trigger_reentry(self):
        self.plan_boost_update()
        # A reset after publishing the plan but before changing the phase.
        oc._phase("active")
        self.boot_update()
        self.assertFalse(self.flag.exists())
        self.assertEqual(self.reboot.call_count, 2)
        self.install.assert_not_called()

    def test_update_boost_game_started_before_worker_cancels_install(self):
        self.plan_boost_update()
        pending = []
        ota.threading.Thread.side_effect = lambda *, target, daemon: SimpleNamespace(start=lambda: pending.append(target))
        self.u = daemon.updates = ota.Updater(self.session)
        self.stock_after()
        self.assertEqual(len(pending), 1)
        self.assertTrue(self.u.busy)
        self.assertFalse(self.maintenance.exists())
        with self.u.transfer_guard():
            pending.pop()()
        self.assertFalse(self.u.busy or self.u.resuming or self.flag.exists())
        self.assertFalse(any((self.state/name).exists() for name in ota.STAGED))
        self.assertEqual(len(self.verified_on), 1)
        self.install.assert_not_called()

    def test_update_boost_stock_overheat_during_verification_stops_before_writing(self):
        self.plan_boost_update()
        verify = ota.verify.side_effect

        def verify_hot(*args):
            verify(*args)
            hardware._temperature = lambda: 80

        ota.verify.side_effect = verify_hot
        self.boot_update()
        self.assertEqual(len(self.verified_on), 2)
        self.assertFalse(self.flag.exists())
        self.assertEqual(self.reboot.call_count, 2)
        self.install.assert_not_called()

    def test_update_boost_changed_source_never_retries(self):
        self.plan_boost_update()
        with patch.object(slots, "VERSION", "0.0.1"):
            self.boot_update()
        self.stock_after()
        self.assertEqual(len(self.verified_on), 1)
        self.install.assert_not_called()

    def test_update_boost_bad_signature_under_stock_never_installs(self):
        self.plan_boost_update()
        (self.state/ota.STAGED[1]).write_bytes(b"bad")
        self.boot_update()
        self.assertEqual(self.u.message, "Signatur ungültig.")
        self.assertEqual(len(self.verified_on), 2)
        self.assertFalse(self.flag.exists())
        self.assertEqual(self.reboot.call_count, 2)
        self.install.assert_not_called()

    def test_update_boost_failed_trial_reboot_keeps_ready_without_reinstall(self):
        self.plan_boost_update()
        self.reboot.side_effect = subprocess.TimeoutExpired("reboot", 10)
        self.boot_update()
        self.assertFalse(self.flag.exists() or (self.state/"trial").exists())
        self.assertEqual((self.state/"ready").read_text(), "B")
        self.reboot.side_effect = None
        self.stock_after()
        self.assertEqual(self.reboot.call_count, 3)
        self.assertTrue(daemon.dispatch(dict(action="ota-apply", confirm="yes"))["ok"])
        self.assertEqual((self.state/"trial").read_text(), "B")
        self.install.assert_called_once()

    def test_boost_failed_return_does_not_consume_next_stock_boot(self):
        self.request_boost()
        self.boot_boost()
        original = (self.state/oc.BOOST).read_bytes()
        self.reboot.side_effect = subprocess.TimeoutExpired("reboot", 8)
        self.assertFalse(daemon.dispatch(RETURN)["ok"])
        self.assertFalse(self.u.busy or self.flag.exists())
        self.assertEqual((self.state/oc.BOOST).read_bytes(), original)
        self.reboot.side_effect = None
        self.stock_after()
        self.assertTrue(self.flag.exists())
        self.assertEqual(self.reboot.call_count, 3)

    def test_boost_service_restart_is_not_a_new_boot(self):
        self.request_boost()
        self.boot_boost()
        for maintenance in (False, True):
            with self.subTest(maintenance=maintenance):
                if maintenance:
                    self.assertTrue(daemon.dispatch(RETURN)["reboot"])
                    self.stock_after()
                before = (self.state/oc.BOOST).read_bytes()
                reboots = self.reboot.call_count
                # Restart only the updater, retaining the current boot's
                # /run/healthy and the last shutdown phase in tmpfs.
                self.u.ok = False
                result = daemon.dispatch({"action":"ota-healthy"})
                self.assertTrue(result["ok"] and self.u.ok)
                self.assertNotIn("clockRestart", result)
                self.assertEqual(self.reboot.call_count, reboots)
                self.assertFalse(self.flag.exists())
                self.assertEqual((self.state/oc.BOOST).read_bytes(), before)
                self.assertIs(daemon.dispatch(STATUS)["active"], not maintenance)

    def test_existing_healthy_marker_does_not_skip_ota_confirmation(self):
        self.u.ok = False
        self.assertTrue((self.run/"healthy").exists())
        self.test.write_bytes(slots.config("B"))
        (self.state/"trial").write_text("B")
        self.slot = "B"
        (self.run/"slot").write_text("B")
        (self.run/"trial").touch()
        (self.fw/"tryboot").write_bytes(bytes.fromhex("00000001"))
        with patch.object(ota, "promote_previous"), patch.object(rom, "restore", return_value=True):
            result = daemon.dispatch({"action":"ota-healthy"})
        self.assertTrue(result["ok"] and result["usbRestored"])
        self.assertNotIn("clockRestart", result)
        self.assertEqual(self.cfg.read_bytes(), slots.config("B"))
        self.assertFalse((self.state/"trial").exists())
        self.reboot.assert_not_called()

    def test_boost_failed_trial_stays_paused_even_after_clean_shutdown(self):
        self.request_boost()
        # A failed tryboot never reached the kiosk. Even the last recorded
        # clean shutdown is not evidence that the boost profile ran.
        for _ in range(2):
            self.stock_after()
            self.assert_boost_paused()
        self.assertEqual(self.reboot.call_count, 1)

    def test_boost_power_loss_requires_manual_recovery(self):
        self.request_boost()
        self.boot_boost()
        self.stock_after("start")
        self.assert_boost_paused()
        self.stock_after()
        self.assert_boost_paused()
        self.assertEqual(self.reboot.call_count, 1)
        self.request_boost()
        self.boot_boost()
        self.assertEqual(self.reboot.call_count, 2)

    def test_boost_unconfirmed_clock_never_rearms(self):
        self.request_boost()
        self.set_clock(2800, None)
        self.assertTrue(self.next_boot(True)["clockRestart"])
        self.assertFalse(daemon.dispatch(STATUS)["verified"])
        self.assertEqual(daemon.dispatch(RESUME)["token"], "")
        self.assertFalse(self.flag.exists())
        self.stock_after()
        self.assert_boost_paused()
        self.assertEqual(self.reboot.call_count, 2)

    def test_boost_missing_sensor_during_trial_returns_to_stock_once(self):
        self.request_boost()
        self.set_clock(2800, 1050)
        with patch.object(hardware, "_temperature", return_value=None):
            self.assertTrue(self.next_boot(True)["clockRestart"])
        self.assertFalse(self.flag.exists())
        self.stock_after()
        self.assert_boost_paused()
        self.assertEqual(self.reboot.call_count, 2)

    def test_boost_missing_sensor_prevents_automatic_retry(self):
        self.request_boost()
        self.boot_boost()
        with patch.object(hardware, "_temperature", return_value=None):
            self.stock_after()
        self.assert_boost_paused()
        self.stock_after()
        self.assert_boost_paused()
        self.assertEqual(self.reboot.call_count, 1)

    def test_boost_rejects_unconfirmed_busy_or_unsafe_request(self):
        for req in ({"action":"oc-boost"}, {**BOOST_ON, "confirm":"no"}, {**BOOST_ON, "freq":3000}):
            self.assertFalse(daemon.dispatch(req)["ok"])
        with self.u.transfer_guard():
            self.assertFalse(daemon.dispatch(BOOST_ON)["ok"])
        with patch.object(self.u, "busy", True):
            self.assertFalse(daemon.dispatch(BOOST_ON)["ok"])
        with patch.object(hardware, "_temperature", return_value=None):
            self.assertFalse(daemon.dispatch(BOOST_ON)["ok"])
        for marker in ("pending", "ready", "trial"):
            path = self.state/marker
            path.write_bytes(b"B")
            self.assertFalse(daemon.dispatch(BOOST_ON)["ok"])
            self.assertEqual(path.read_bytes(), b"B")
            path.unlink()
        self.reboot.assert_not_called()
        self.assertFalse(self.flag.exists() or self.once.exists() or self.pref.exists())
        self.assertEqual(self.test.read_bytes(), slots.config("A"))

    def test_boost_will_not_reboot_during_a_game_or_transfer(self):
        self.request_boost()
        self.boot_boost()
        with self.u.transfer_guard():
            self.stock_after()
            self.assertFalse(self.flag.exists())
            self.assertFalse(daemon.dispatch(BOOST_ON)["ok"])
        self.assertEqual(self.reboot.call_count, 1)

    def test_boost_does_not_replace_an_ota_target_on_startup(self):
        self.request_boost()
        self.boot_boost()
        self.test.write_bytes(slots.config("B"))
        for marker in ("pending", "ready"):
            path = self.state/marker
            path.write_bytes(b"B")
            self.stock_after()
            self.assertTrue(daemon.dispatch(STATUS)["continuous"])
            self.assertFalse(self.flag.exists() or self.once.exists())
            self.assertEqual(path.read_bytes(), b"B")
            self.assertEqual(self.test.read_bytes(), slots.config("B"))
            self.assertEqual(self.reboot.call_count, 1)
            path.unlink()

    def stage_boost_ota(self):
        self.request_boost()
        self.boot_boost()
        self.assertTrue(daemon.dispatch(RETURN)["reboot"])
        self.stock_after()
        self.test.write_bytes(slots.config("B"))
        ota.publish_ready("B")
        for req in (BOOST_ON, OFF, GAME):
            self.assertFalse(daemon.dispatch(req)["ok"])
        ota.arm_trial("A", "B", "ready")

    def test_boost_failed_ota_trial_never_hides_rollback_with_a_restart(self):
        self.stage_boost_ota()
        # Firmware never reached Linux in B. Even the last clean A stop
        # must not suppress the rollback notice by immediately rebooting.
        self.stock_after()
        self.assertIn("fehlgeschlagen", self.u.message)
        self.assertFalse((self.state/"trial").exists())
        self.assertEqual(self.cfg.read_bytes(), slots.config("A"))
        self.assert_boost_paused()
        self.stock_after()
        self.assert_boost_paused()
        self.assertEqual(self.reboot.call_count, 2)

    def test_boost_ota_trial_stays_stock_then_rearms_in_new_slot(self):
        self.stage_boost_ota()
        self.slot = "B"
        (self.run/"slot").write_text("B")
        with patch.object(ota, "promote_previous"):
            self.assertTrue(self.next_boot(True)["ok"])
        status = daemon.dispatch(STATUS)
        self.assertTrue(status["continuous"] and status["enabled"])
        self.assertFalse(status["active"] or status["canBoost"] or self.flag.exists())
        self.assertIn("Energie → Neu starten", status["message"])
        self.assertEqual(self.cfg.read_bytes(), slots.config("B"))
        self.assertEqual(self.test.read_bytes(), slots.config("B"))
        self.assertEqual(self.reboot.call_count, 2)
        self.stock_after()
        self.assertEqual(self.reboot.call_count, 3)
        self.assertTrue(self.flag.exists())
        self.assertEqual(self.test.read_bytes(), oc.profile("B"))
        self.boot_boost()

    def test_on_off_both_slots_real_confirm(self):
        for slot in "AB":
            self.load(slot)
            stock = slots.config(slot)
            self.assertTrue(daemon.dispatch(STATUS)["canEnable"])
            self.assertEqual(daemon.dispatch(STATUS)["bootProfile"], "werk")
            self.assertFalse(daemon.dispatch(GAME)["ok"])
            self.enable()
            self.game()
            self.assertTrue(self.flag.is_file())
            self.assertEqual(self.cfg.read_bytes(), stock)
            self.assertEqual(self.test.stat().st_size, 512)
            self.assertEqual(self.test.read_bytes(), oc.profile(slot))
            self.assertIn(f"os_prefix={slot}/".encode(), self.test.read_bytes().splitlines())
            self.assertIn(b"[board-type=0x17]\narm_freq=2800\nv3d_freq=1050\n[all]", self.test.read_bytes())
            self.assertEqual(set(self.state.iterdir()), {self.pref, self.once})
            self.assertEqual(self.reboot.call_args.args[0], ["/sbin/reboot"])
            self.assertTrue(self.u.busy)
            self.assertTrue(self.next_boot(True)["ok"])
            self.assertEqual(self.cfg.read_bytes(), stock)
            self.set_clock(2800, 1050)
            status = daemon.dispatch(STATUS)
            self.assertTrue(status["active"] and status["verified"] and status["canDisable"])
            self.assertEqual(status["bootProfile"], "cpu2800-v3d1050")
            self.assertEqual((status["cpuNowMHz"], status["v3dNowMHz"]), (600, 600))
            self.assertFalse(status["canEnable"])
            self.assertEqual(daemon.dispatch(RESUME), {"ok":True,"active":True,"token":GAME["token"]})
            self.assertFalse(self.once.exists())
            self.assertEqual(daemon.dispatch(RESUME), {"ok":True,"active":True,"token":""})
            self.set_clock(2800, None)
            self.assertFalse(daemon.dispatch(STATUS)["verified"])
            self.assertEqual(daemon.dispatch(STATUS)["bootProfile"], "unbekannt")
            self.assertFalse(daemon.dispatch(ON)["ok"])
            hardware._temperature = lambda: 80
            self.assertEqual(daemon.dispatch(OFF), {"ok":True, "reboot":True, "enabled":False})
            self.assertFalse(self.pref.exists())
            self.assertFalse(self.flag.exists())
            self.assertTrue(self.next_boot(False)["ok"])
            self.assertEqual(self.test.read_bytes(), stock)
            self.assertEqual(self.cfg.read_bytes(), stock)
            self.assertFalse(daemon.dispatch(STATUS)["active"])
            hardware._temperature = lambda: 47
            self.set_clock(2400, 960)

    def test_idle_toggle_never_changes_boot_media_or_reboots(self):
        with patch.object(oc, "_sector", side_effect=AssertionError):
            self.enable()
            self.assertFalse(oc.blocked("ota-install"))
            self.assertEqual(daemon.dispatch(RESUME), {"ok":True, "active":False, "token":""})
            self.assertFalse(daemon.dispatch(RETURN)["ok"])
            hardware._temperature = lambda: 82
            self.assertTrue(daemon.dispatch(STATUS)["canDisable"])
            self.assertFalse(daemon.dispatch(GAME)["ok"])
            self.assertEqual(daemon.dispatch(OFF), {"ok":True, "reboot":False, "enabled":False})
            self.assertFalse(self.pref.exists())
            ota.boot_hashes.assert_not_called()
            self.reboot.assert_not_called()

    def test_return_preserves_opt_in_and_respects_locks(self):
        self.enable()
        with self.u.transfer_guard():
            self.assertFalse(daemon.dispatch(GAME)["ok"])
        self.game()
        self.next_boot(True)
        self.set_clock(2800, 1050)
        self.assertEqual(daemon.dispatch(RESUME)["token"], GAME["token"])
        self.assertFalse(daemon.dispatch(GAME)["ok"])
        with self.u.transfer_guard():
            for req in (RETURN, OFF):
                self.assertFalse(daemon.dispatch(req)["ok"])
        self.assertTrue(self.pref.exists())
        self.assertEqual(self.reboot.call_count, 1)
        with patch.object(oc, "_sector", side_effect=AssertionError):
            self.assertEqual(daemon.dispatch(RETURN), {"ok":True,"reboot":True})
        self.assertEqual(self.reboot.call_count, 2)
        self.assertFalse(self.flag.exists())
        self.next_boot(False)
        self.assertEqual(self.test.read_bytes(), self.cfg.read_bytes())
        self.assertTrue(daemon.dispatch(STATUS)["enabled"])
        self.assertEqual(daemon.dispatch(RESUME), {"ok":True,"active":False,"token":""})
        self.assertFalse(daemon.dispatch(RETURN)["ok"])
        self.assertEqual(self.reboot.call_count, 2)

    def test_failed_checks_always_consume_intent(self):
        for bad in ("arm", "v3d", "temp", "flags", "slot", "token", "missing", "disabled"):
            with self.subTest(bad=bad):
                self.load("A")
                self.set_clock(2400, 960)
                self.enable()
                self.game()
                self.next_boot(True)
                self.set_clock(2400 if bad == "arm" else 2800, None if bad == "v3d" else 1050)
                if bad == "slot":
                    ota.save_record(oc.INTENT, {"slot":"B","token":GAME["token"]})
                if bad == "token":
                    self.once.write_bytes(b"bad")
                if bad == "missing":
                    self.once.unlink()
                if bad == "disabled":
                    self.pref.unlink()
                with patch.object(hardware, "_temperature", return_value=76 if bad == "temp" else 45), \
                        patch.object(android, "property_call", return_value=1 if bad == "flags" else 0):
                    self.assertEqual(daemon.dispatch(RESUME), {"ok":True,"active":True,"token":""})
                self.assertFalse(self.once.exists())
                self.set_clock(2800, 1050)
                self.assertEqual(daemon.dispatch(RESUME)["token"], "")
                self.assertTrue(daemon.dispatch(RETURN)["reboot"])
                self.next_boot(False)

    def test_no_permission_from_untrusted_files(self):
        self.pref.symlink_to(self.cfg)
        self.assertIsNone(daemon.dispatch(STATUS)["enabled"])
        self.assertFalse(daemon.dispatch(GAME)["ok"])
        self.pref.unlink()
        self.enable()
        self.pref.chmod(0o644)
        self.assertIsNone(daemon.dispatch(STATUS)["enabled"])
        self.assertFalse(daemon.dispatch(GAME)["ok"])
        self.pref.chmod(0o600)
        self.state.chmod(0o777)
        self.assertFalse(daemon.dispatch(GAME)["ok"])
        self.reboot.assert_not_called()
        self.assertFalse(self.once.exists())
        self.assertEqual(self.cfg.read_bytes(), slots.config("A"))

    def test_preference_and_boot_health_are_independent(self):
        self.assertIs(daemon.dispatch(STATUS)["enabled"], False)
        self.enable()
        self.assertIn("automatisch", daemon.dispatch(STATUS)["message"])
        for check in ("_sensors", "_trial", "_inspect"):
            with self.subTest(check=check), patch.object(oc, check, side_effect=OSError):
                state = daemon.dispatch(STATUS)
                self.assertIs(state["enabled"], True)
                self.assertFalse(state["canEnable"] or state["canDisable"])
        for bad in (b"{}", b"[]", b"bad", b'{"enabled":1}', b'{"enabled":true,"other":0}'):
            with self.subTest(bad=bad):
                self.pref.write_bytes(bad)
                state = daemon.dispatch(STATUS)
                self.assertIsNone(state["enabled"])
                self.assertIn("nicht lesbar", state["message"])
                self.assertFalse(state["canEnable"] or state["canDisable"])
                self.assertFalse(daemon.dispatch(GAME)["ok"])
                self.assertEqual(self.pref.read_bytes(), bad)
        self.reboot.assert_not_called()

    def test_unreadable_preference_does_not_hide_an_active_game_boot(self):
        self.enable()
        self.game()
        self.next_boot(True)
        self.set_clock(2800, 1050)
        self.pref.write_bytes(b"broken")
        status = daemon.dispatch(STATUS)
        self.assertIsNone(status["enabled"])
        self.assertTrue(status["active"] and status["verified"])
        self.assertFalse(status["canEnable"] or status["canDisable"])
        self.assertEqual(daemon.dispatch(RESUME), {"ok":True,"active":True,"token":""})
        self.assertTrue(daemon.dispatch(RETURN)["reboot"])

    def test_benchmark_reads_firmware_only(self):
        alt = Mock()
        self.bind(patch.dict(sys.modules, pi_throttled=alt))
        self.set_clock(2800, 1050)
        android.property_call = Mock(return_value=4)
        with patch.object(oc, "_inspect", side_effect=AssertionError), \
                patch.object(oc, "_switch", side_effect=AssertionError):
            with self.session.open("rb") as session:
                fcntl.flock(session, fcntl.LOCK_SH)
                self.assertEqual(daemon.dispatch(SAMPLE), dict(ok=True, cpuNowMHz=600,
                                 v3dNowMHz=600, throttled=4, tempC=47))
            self.assertEqual(self.clock.call_count, 2)
            self.clock.assert_any_call(oc.MEASURED, 3)
            self.clock.assert_any_call(oc.MEASURED, 5)
            android.property_call.assert_called_once_with(0x30046)
            alt.read.assert_not_called()
            alt.arm_mhz.assert_not_called()
            alt.v3d_mhz.assert_not_called()
            self.clock.side_effect = lambda tag, ident: None
            android.property_call.side_effect = android.Unavailable("no firmware")
            alt.arm_mhz.return_value = alt.v3d_mhz.return_value = None
            alt.read.return_value = None
            self.assertEqual(daemon.dispatch(SAMPLE), dict(ok=True, cpuNowMHz=None,
                             v3dNowMHz=None, throttled=None, tempC=47))
            alt.read.return_value = 1
            self.assertEqual(daemon.dispatch(SAMPLE)["throttled"], 1)
            alt.read.return_value = 0
            self.assertEqual(daemon.dispatch(SAMPLE)["throttled"], 0)
            self.assertIsNone(oc._sensors()["throttled"])
            self.assertEqual(alt.read.call_count, 3)
        self.reboot.assert_not_called()

    def test_clock_fallback_is_display_only_and_never_grants_boost(self):
        alt = Mock()
        self.bind(patch.dict(sys.modules, pi_throttled=alt))
        alt.arm_mhz.return_value, alt.v3d_mhz.return_value = 2800, 1050
        self.clock.side_effect = lambda tag, ident: 1500 if (tag, ident) == (oc.MEASURED, 3) else None
        first = daemon.dispatch(SAMPLE)
        self.assertEqual((first["cpuNowMHz"], first["v3dNowMHz"]), (1500, 1050))
        alt.arm_mhz.assert_not_called()
        alt.v3d_mhz.assert_called_once_with()
        self.clock.side_effect = lambda *_: None
        android.property_call = Mock(side_effect=android.Unavailable("no firmware"))
        alt.read.return_value = 0
        self.assertEqual(daemon.dispatch(SAMPLE)["throttled"], 0)
        status = daemon.dispatch(STATUS)
        self.assertEqual((status["cpuNowMHz"], status["v3dNowMHz"]), (2800, 1050))
        self.assertEqual((status["cpuMHz"], status["v3dMHz"], status["throttled"]), (None, None, None))
        self.assertFalse(status["verified"] or status["canBoost"] or status["canEnable"])
        alt.read.assert_called_once_with()
        self.assertTrue(all(v is None for k, v in oc._sensors().items() if k != "tempC"))
        self.reboot.assert_not_called()

    def test_sample_rejects_foreign_boards_and_arguments(self):
        with patch.object(oc, "_sample", side_effect=AssertionError):
            for arg in ("confirm", "path", "tag", "value"):
                self.assertFalse(daemon.dispatch({**SAMPLE, arg: "yes"})["ok"])
            with patch.object(ota, "ARCH", "x86_64"):
                self.assertFalse(daemon.dispatch(SAMPLE)["ok"])
            with patch.object(daemon, "updates", None):
                self.assertFalse(daemon.dispatch(SAMPLE)["ok"])
        self.reboot.assert_not_called()

    def test_failed_boot_or_power_cut(self):
        self.enable()
        self.game()
        self.assertTrue(self.next_boot(False)["ok"])
        self.assertFalse(self.flag.exists())
        self.assertFalse(self.once.exists())
        self.assertEqual(self.test.read_bytes(), slots.config("A"))
        self.assertTrue(daemon.dispatch(STATUS)["canDisable"])
        self.assertFalse(daemon.dispatch(RESUME)["active"])
        self.assertEqual(self.reboot.call_count, 1)

    def test_refuse_arbitrary_input(self):
        self.enable()
        for req in ({"action":"oc-on"}, {**ON, "slot":"B"}, {**ON, "freq":"3000"},
                    {**ON, "confirm":"true"}, {**STATUS, "path":"x"}, {**RESUME, "path":"/tmp"},
                    {**GAME, "args":"--other"}, {"action":"oc-game","confirm":"yes"},
                    {**GAME,"confirm":"1"}, {**GAME,"token":"A"*64}, {**GAME,"token":"a"*63},
                    {**GAME,"token":"a"*64+"\n"}, {**GAME,"token":"/usr/bin/game"},
                    {"action":"oc-return"}, {**RETURN,"game":"misc"}):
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
        self.enable()
        self.game()
        self.assertTrue(oc.blocked("ota-install"))
        self.next_boot(True)
        for action in oc.PROTECTED:
            self.assertEqual(daemon.dispatch({"action":action}), {"ok":False, "error":oc.NORMAL})
        self.assertFalse(oc.blocked("ota-status"))
        self.assertFalse(oc.blocked("ota-healthy"))

    def test_real_ota_success_and_failure(self):
        for enabled in (False, True):
            if enabled:
                self.enable()
            saved = self.pref.read_bytes() if enabled else None

            def check_status(locked=None):
                state = daemon.dispatch(STATUS)
                self.assertIs(state["enabled"], enabled)
                self.assertFalse(state["active"])
                if locked:
                    self.assertEqual(state["message"], locked)
                    self.assertFalse(state["canDisable"] or state["canEnable"])
                    for req in (ON, OFF, GAME):
                        self.assertFalse(daemon.dispatch(req)["ok"])
                else:
                    self.assertEqual((state["canDisable"], state["canEnable"]), (enabled, not enabled))
                self.assertEqual(self.pref.read_bytes() if self.pref.exists() else None, saved)
                self.assertFalse(self.once.exists())

            for success in (True, False):
                with self.subTest(enabled=enabled, success=success):
                    self.load("A")
                    self.test.write_bytes(slots.config("B"))
                    self.u.busy = self.u.install_job = True
                    check_status(oc.UPDATE)
                    ota.publish_ready("B")
                    self.u.busy = self.u.install_job = False
                    ota.clean_staging()
                    check_status(oc.UPDATE)
                    ota.arm_trial("A", "B", "ready")
                    check_status(oc.UPDATE)
                    if success:
                        self.slot = "B"
                        (self.run/"slot").write_text("B")
                    check_status(oc.UPDATE)
                    with patch.object(ota, "promote_previous"):
                        self.assertTrue(self.next_boot(success)["ok"])
                    self.assertEqual(self.cfg.read_bytes(), slots.config(self.slot))
                    self.assertEqual(self.test.read_bytes(), slots.config(self.slot))
                    self.assertFalse(oc.blocked("ota-install"))
                    self.assertFalse((self.state/"trial").exists())
                    check_status(oc.AFTER_UPDATE if success else None)
                    self.assertTrue(self.next_boot(False)["ok"])
                    check_status()
            self.reboot.assert_not_called()

            # Exercise the actual rollback and firmware selectors B -> A.
            self.load("B")
            record = dict(slot="A", boot={}, size=4096, sha256="fake")
            with patch.multiple(ota, devices=lambda: (None, {slots.SLOTS["A"]:None}, "B", 0, 0),
                                read_record=Mock(return_value=record), system_size=Mock(return_value=4096),
                                system_hash=Mock(return_value="fake"), pi_check=Mock()):
                self.assertTrue(daemon.dispatch({"action":"ota-rollback", "confirm":"yes"})["ok"])
            self.reboot.assert_called_once()
            self.reboot.reset_mock()
            self.assertEqual(self.test.read_bytes(), slots.config("A"))
            check_status(oc.UPDATE)
            self.slot = "A"
            (self.run/"slot").write_text("A")
            with patch.object(ota, "promote_previous"):
                self.assertTrue(self.next_boot(True)["ok"])
            check_status(oc.AFTER_UPDATE)
            self.assertTrue(self.next_boot(False)["ok"])
            check_status()
            self.reboot.assert_not_called()

    def test_confirmed_ota_trial_blocks_game_boot_but_not_another_update(self):
        self.enable()
        self.test.write_bytes(slots.config("B"))
        (self.state/"trial").write_text("B")
        self.slot = "B"
        (self.run/"slot").write_text("B")
        with patch.object(ota, "promote_previous"):
            self.assertTrue(self.next_boot(True)["ok"])
        state = daemon.dispatch(STATUS)
        self.assertTrue(state["enabled"])
        self.assertEqual(state["bootProfile"], "werk")
        self.assertFalse(state["active"] or state["canEnable"] or state["canDisable"])
        self.assertEqual(state["message"], oc.AFTER_UPDATE)
        self.assertEqual(daemon.dispatch(GAME), {"ok":False, "error":oc.AFTER_UPDATE})
        self.assertEqual(daemon.dispatch(RESUME), {"ok":True, "active":False, "token":""})
        self.reboot.assert_not_called()
        self.assertFalse(self.once.exists())
        self.assertFalse(self.flag.exists())
        self.assertEqual(self.cfg.read_bytes(), slots.config("B"))
        self.assertEqual(self.test.read_bytes(), slots.config("B"))
        self.u.offer, self.u.usb_offer = ("0.99.0", []), None
        self.u.settings, self.u.storage_help, self.u.install_job = {}, False, False
        with patch.object(self.u, "start", side_effect=lambda _:setattr(self.u, "busy", True)) as start:
            result = daemon.dispatch({"action":"ota-install","version":"0.99.0","confirm":"yes"})
            start.assert_called_once_with(self.u.install)
            self.assertTrue(result["ok"] and result["busy"])
        self.assertTrue(self.next_boot(False)["ok"])
        self.assertTrue(daemon.dispatch(STATUS)["canDisable"])
        self.game()

    def test_stale_cleanup_leaves_ota_ready_alone(self):
        self.test.write_bytes(oc.profile("A"))
        (self.state/"ready").write_bytes(b"B")
        self.next_boot(False)
        self.assertEqual(self.test.read_bytes(), oc.profile("A"))
        self.assertEqual((self.state/"ready").read_bytes(), b"B")

    def test_boot_validation(self):
        self.enable()
        for target in (self.test, self.cfg):
            for wrong in (slots.config("B"), b"truncated", bytes(512)):
                target.write_bytes(wrong)
                self.assertFalse(daemon.dispatch(GAME)["ok"])
                self.assertEqual(target.read_bytes(), wrong)
                self.load("A")
        for extra in ("autoboot.txt", "boot.img", "tryboot.img"):
            (self.boot/extra).touch()
            self.assertFalse(daemon.dispatch(GAME)["ok"])
            (self.boot/extra).unlink()
        ota.boot_hashes.side_effect = ota.Failure("Invalid DTB")
        self.assertFalse(daemon.dispatch(GAME)["ok"])
        self.reboot.assert_not_called()

    def test_guard_during_prepare(self):
        self.enable()
        hardware._temperature = Mock(side_effect=[50, 75])
        self.assertFalse(daemon.dispatch(GAME)["ok"])
        self.reboot.assert_not_called()
        self.assertFalse(self.flag.exists())
        self.assertFalse(self.once.exists())
        self.assertEqual(self.test.read_bytes(), self.cfg.read_bytes())

    def test_bad_sensor_or_model(self):
        self.enable()
        for temp in (None, 70, 90):
            hardware._temperature = lambda: temp
            self.assertFalse(daemon.dispatch(GAME)["ok"])
        hardware._temperature = lambda: 51
        for rev, flags in ((0xc04180, 0), (0xc04170, 1), (0xc04170, 0x10000)):
            android.property_call = lambda tag: rev if tag == android.GET_BOARD_REVISION else flags
            self.assertFalse(daemon.dispatch(GAME)["ok"])
        with patch.object(ota, "ARCH", "x86_64"):
            self.assertFalse(daemon.dispatch(STATUS)["supported"])
            self.assertFalse(daemon.dispatch(ON)["ok"])
            self.assertFalse(daemon.dispatch(GAME)["ok"])
        self.reboot.assert_not_called()

    def test_reboot_or_sync_failure(self):
        self.enable()
        self.reboot.side_effect = subprocess.TimeoutExpired("reboot", 8)
        self.assertFalse(daemon.dispatch(GAME)["ok"])
        self.assertFalse(self.flag.exists())
        self.assertFalse(self.once.exists())
        self.assertFalse(self.u.busy)
        self.assertEqual(self.test.read_bytes(), self.cfg.read_bytes())
        self.reboot.reset_mock()
        with patch.object(ota, "write", side_effect=OSError("FAT")):
            self.assertFalse(daemon.dispatch(GAME)["ok"])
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
