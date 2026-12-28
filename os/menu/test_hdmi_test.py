"""Simulate XRandR 1.5 verbose output, hotplug and an abandoned kiosk dialog."""
from concurrent.futures import ThreadPoolExecutor
import os
import subprocess as sp
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import hdmi_test as hdmi


def edid(serial=0):
    data = bytearray.fromhex("00ffffffffffff00") + bytearray(120)
    data[12] = serial
    data[-1] = -sum(data) % 256
    return "".join("\t\t" + data[i:i+16].hex() + "\n" for i in range(0, 128, 16))


def mode(res, hz, xid, current, extra=""):
    w, h = res.split("x")
    return (f"  {res} ({xid}) 148.500MHz +HSync +VSync{extra}{' *current' if current == xid else ''}\n"
            f"        h: width  {w:>4} start 2008 end 2052 total 2200 skew    0 clock  67.50KHz\n"
            f"        v: height {h:>4} start 1084 end 1089 total 1125           clock {hz:>6}Hz\n")


def output(current="0xab", res="3840x2160", hz="30.00", connector="HDMI-1", serial=0):
    size = res if current == "0xab" else "1920x1080"
    return (f"Screen 0: minimum 320 x 200, current {size.replace('x', ' x ')}, maximum 7680 x 4320\n"
            f"{connector} connected primary {size}+0+0 ({current}) normal "
            "(normal left inverted right x axis y axis) 1000mm x 600mm\n"
            "\tIdentifier: 0x45\n\tCRTC:       0\n"
            "\tTransform:  1.000000 0.000000 0.000000\n"
            "\t            0.000000 1.000000 0.000000\n"
            "\t            0.000000 0.000000 1.000000\n"
            "\t           filter: \n\tEDID: \n" + edid(serial) + "\tlink-status: Good\n"
            + mode(res, hz, "0xab", current)
            + mode("1920x1080", "59.94", "0xc0", current)
            + mode("1920x1080", "60.00", "0xc1", current)
            + "HDMI-2 disconnected (normal left inverted right x axis y axis)\n")


class Modes(unittest.TestCase):
    def selected(self, text):
        screen = hdmi._target(hdmi._parse(text))
        return screen.current if screen else None

    def test_allowed_changes(self):
        for text in (output(), output(hz="60.00"), output(res="1920x1080", hz="50.00"),
                     output(res="1280x720", hz="59.00"), output(connector="HDMI-A-1"),
                     output().replace(" primary", ""), output().replace("HDMI-1", "HDMI-2").replace(
                         "HDMI-2 disconnected", "HDMI-1 disconnected")):
            self.assertEqual(self.selected(text), "0xc1")
        self.assertEqual(self.selected(output().replace("60.00Hz", "61.00Hz")), "0xc0")

    def test_no_downgrades_or_ambiguous_modes(self):
        for text in ("", "None", output(hz="119.88"), output(hz="60.01"),
                     output(res="1920x1080", hz="59.94"), output(res="1280x720", hz="60.00"),
                     output(hz="60.00").replace("0xc1) 148.500MHz", "0xc1) 148.500MHz Interlace"),
                     output().replace("0xc1)", "0xc0)"), output().replace("59.94Hz", "60.00Hz"),
                     output().replace("+VSync", "+VSync Interlace"),
                     output().replace("+VSync", "+VSync DoubleScan"),
                     output().replace(" *current", ""), output().replace(" *current", " *current *current"),
                     output().replace("(0xab) normal", "(0xc1) normal"),
                     output().replace("height 1080", "height 1088"),
                     output().replace("60.00Hz", "50.00Hz").replace("59.94Hz", "29.97Hz")):
            with self.subTest(text=text[:85]):
                self.assertIsNone(self.selected(text))

    def test_exclude_complex_desktops_or_missing_identification(self):
        for text in (output(connector="DP-1"), output(connector="HDMI-1;echo"),
                     output().replace("+0+0", "+0+1"), output().replace(" normal ", " left "),
                     output().replace(" normal ", " normal x "), output().replace("600mm", "600mm panning 1x2"),
                     output().replace("disconnected", "connected"), output().replace("disconnected", "unknown"),
                     output().replace("disconnected", "disconnected 1920x1080+0+0"),
                     output().replace("1.000000", "0.999999"), output().replace("EDID:", "missing:"),
                     output().replace("00ffffffffffff00", "00ffffffffffff01"),
                     output().replace("current 3840", "current 7680"), output().replace("0xab", "0x0")):
            with self.subTest(text=text[:110]):
                self.assertIsNone(self.selected(text))


STATUS = {"action": "hdmi-status"}
TEST = {"action": "hdmi-test", "confirm": "yes"}


class Session(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(hdmi, "_trial", None))
        self.enterContext(patch.dict(os.environ, {"DISPLAY": ":0", "XDG_SESSION_TYPE": "x11"}))
        self.enterContext(patch.object(hdmi.os, "getuid", return_value=1000))
        self.enterContext(patch.object(hdmi.os, "geteuid", return_value=1000))
        self.enterContext(patch.object(hdmi.os, "uname", return_value=SimpleNamespace(machine="aarch64")))
        self.enterContext(patch.object(hdmi.boost, "pi5", return_value=True))
        self.process = self.enterContext(patch.object(hdmi.sp, "run", side_effect=self.run_command))
        self.addCleanup(self.cancel)
        self.current = "0xab"
        self.changes = []
        self.alter = lambda s: s
        self.fail = None
        self.restored = threading.Event()

    def cancel(self):
        if hdmi._trial:
            hdmi._trial.timer.cancel()

    def run_command(self, command, **kwargs):
        self.assertEqual(command[0], "/usr/bin/xrandr")
        self.assertNotIn("shell", kwargs)
        self.assertEqual(kwargs["env"]["LC_ALL"], "C")
        self.assertTrue(kwargs["check"])
        self.assertLessEqual(kwargs["timeout"], 1)
        if command[1:] == ("--query", "--verbose"):
            if self.fail == "read":
                raise OSError()
            return SimpleNamespace(stdout=self.alter(output(self.current)).encode())
        dry = "--dryrun" in command
        self.assertEqual(command[2 if dry else 1:-1], ("--output", "HDMI-1", "--mode"))
        self.assertIn(command[-1], ("0xab", "0xc1"))
        if dry and self.fail == "dry":
            raise sp.CalledProcessError(1, command)
        if not dry:
            self.assertTrue(hdmi._trial.timer.is_alive() or self.changes)
            self.changes.append(command[-1])
            if not self.fail == "noop":
                self.current = command[-1]
            if self.current == "0xab":
                self.restored.set()
            elif self.fail == "timeout":
                raise sp.TimeoutExpired(command, 1)
        return SimpleNamespace(stdout=b"")

    def test_reject_arbitrary_inputs_and_other_machines(self):
        for req in (None, {}, {"action": ["hdmi-status"]}, {"action": "hdmi-test"},
                    dict(TEST, confirm=True), dict(TEST, output="HDMI-1"), dict(STATUS, id=None),
                    {"action": "hdmi-keep", "id": None}, {"action": "hdmi-restore", "id":"a"}):
            self.assertFalse(hdmi.request(req)["ok"])
        for mock in (patch.object(hdmi.os, "getuid", return_value=0),
                     patch.object(hdmi.os, "geteuid", return_value=0),
                     patch.object(hdmi.os, "uname", return_value=SimpleNamespace(machine="x86_64")),
                     patch.dict(os.environ, {"DISPLAY": ":1"}),
                     patch.dict(os.environ, {"XDG_SESSION_TYPE": "wayland"}),
                     patch.object(hdmi.boost, "pi5", return_value=False)):
            with mock:
                self.assertEqual(hdmi.request(STATUS)["state"], "unavailable")
                self.assertFalse(hdmi.request(TEST)["ok"])
        self.process.assert_not_called()

    def test_keep_and_explicit_restore(self):
        self.assertEqual(hdmi.request(STATUS), dict(ok=True, state="available", previous="3840 × 2160 · 30 Hz"))
        self.assertFalse(self.changes)
        result = hdmi.request(TEST)
        self.assertEqual(result["state"], "testing")
        self.assertIn(result["seconds"], range(1, 13))
        token = result["id"]
        self.assertFalse(hdmi.request(TEST)["ok"])
        for event in ("hdmi-keep", "hdmi-restore"):
            self.assertFalse(hdmi.request({"action": event, "id": "stale"})["ok"])
        self.assertEqual(hdmi.request({"action": "hdmi-keep", "id": token})["state"], "kept")
        hdmi._expire(token)
        self.assertEqual(hdmi.request(STATUS)["state"], "kept")
        self.assertEqual(self.changes, ["0xc1"])
        self.assertEqual(hdmi.request({"action": "hdmi-restore", "id": token})["state"], "available")
        self.assertEqual(self.changes, ["0xc1", "0xab"])

    def test_backend_timer_without_further_requests(self):
        with patch.object(hdmi, "_TRIAL_SECONDS", 0.07):
            result = hdmi.request(TEST)
            self.assertTrue(self.restored.wait(2))
            self.assertEqual(hdmi.request(STATUS)["state"], "available")
            self.assertFalse(hdmi.request({"action": "hdmi-keep", "id": result["id"]})["ok"])
            self.assertEqual(self.changes, ["0xc1", "0xab"])

    def test_hotplug_after_confirmation_invalidates_restore(self):
        token = hdmi.request(TEST)["id"]
        self.assertTrue(hdmi.request({"action": "hdmi-keep", "id": token})["ok"])
        self.alter = lambda s: output(self.current, serial=9)
        self.assertEqual(hdmi.request(STATUS)["state"], "unavailable")
        self.assertFalse(hdmi.request({"action": "hdmi-restore", "id": token})["ok"])
        self.assertEqual(self.changes, ["0xc1"])

    def test_reject_late_confirmation_and_old_timer(self):
        token = hdmi.request(TEST)["id"]
        hdmi._trial.deadline = 0
        self.assertFalse(hdmi.request({"action": "hdmi-keep", "id": token})["ok"])
        second = hdmi.request(TEST)
        hdmi._expire(token)
        self.assertEqual(hdmi.request(STATUS)["id"], second["id"])
        self.assertEqual(self.current, "0xc1")

    def test_concurrent_tests_and_cancel(self):
        with ThreadPoolExecutor(max_workers=4) as pool:
            successes = [r for r in pool.map(hdmi.request, [TEST]*8) if r["ok"]]
        self.assertEqual(len(successes), 1)
        token = successes[0]["id"]
        self.assertTrue(hdmi.request({"action":"hdmi-restore", "id":token})["ok"])
        self.assertEqual(self.changes, ["0xc1", "0xab"])

    def test_missing_mode_dry_run_error_and_timeout(self):
        for failure in ("read", "dry", "noop", "timeout"):
            with self.subTest(failure=failure):
                self.fail = failure
                self.assertFalse(hdmi.request(TEST)["ok"])
                self.assertIsNone(hdmi._trial)
                self.assertEqual(self.current, "0xab")
        self.assertEqual(self.changes, ["0xc1", "0xc1", "0xab"])
        self.alter = lambda s: s.replace("60.00Hz", "25.00Hz").replace("59.94Hz", "50.00Hz")
        self.assertEqual(hdmi.request(STATUS)["state"], "unavailable")
        self.assertFalse(hdmi.request(TEST)["ok"])

    def test_preflight_hotplug_and_timer_creation_failure(self):
        self.alter = lambda s: s if self.process.call_count == 1 else output(serial=3)
        self.assertFalse(hdmi.request(TEST)["ok"])
        self.alter = lambda s: s
        with patch.object(threading.Timer, "start", side_effect=RuntimeError):
            self.assertFalse(hdmi.request(TEST)["ok"])
        self.assertFalse(self.changes)

    def test_no_rollback_over_another_display_or_external_change(self):
        for changed in (output("0xc1", serial=10), output("0xc1", connector="HDMI-2"), output("0xc0"),
                        output("0xc1").replace("disconnected", "connected"), ""):
            with self.subTest(changed=changed[:100]):
                self.current = "0xab"
                self.changes.clear()
                self.alter = lambda s: s
                token = hdmi.request(TEST)["id"]
                self.alter = lambda s: changed
                self.assertFalse(hdmi.request({"action": "hdmi-keep", "id": token})["ok"])
                hdmi._expire(token)
                self.assertEqual(self.changes, ["0xc1"])
                self.assertIsNone(hdmi._trial)


if __name__ == "__main__":
    unittest.main()
