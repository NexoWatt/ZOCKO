"""Simulated sysfs, firmware and boot-local storage only. No Pi writes."""
import json
import os
from pathlib import Path
import stat
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engine import pi as mod


class PiFixture(unittest.TestCase):
    def put(self, rel, value):
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(str(value), encoding="ascii")
        return path

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / "run").mkdir()
        self.compat = self.put("proc/device-tree/compatible", "raspberrypi,5-model-b\0brcm,bcm2712\0")
        self.put("proc/device-tree/model", "Raspberry Pi 5 Model B Rev 1.0\0")
        self.mem = self.put("proc/meminfo", "MemTotal: 8388608 kB\nMemAvailable: 5242880 kB\n")
        self.put("sys/class/thermal/thermal_zone2/type", "cpu-thermal")
        self.temp = self.put("sys/class/thermal/thermal_zone2/temp", 62125)
        self.put("sys/class/hwmon/hwmon1/name", "pwmfan")
        self.put("sys/class/hwmon/hwmon1/fan1_input", 3405)
        self.gov = self.put(mod._CPU + "/scaling_governor", "schedutil")
        self.put(mod._CPU + "/scaling_available_governors", "power schedutil performance")
        self.put(mod._CPU + "/scaling_cur_freq", 2399600)
        self.put("sys/class/devfreq/v3d/device/uevent", "DRIVER=v3d")
        self.gpu = self.put("sys/class/devfreq/v3d/governor", "simple_ondemand")
        self.put("sys/class/devfreq/v3d/available_governors", "simple_ondemand performance")
        self.put("sys/class/devfreq/v3d/cur_freq", 960000000)
        self.flags = 0
        self.pi = mod.Pi(self.root)
        self.pi._property = lambda tag: self.flags if tag == mod._FLAGS else None
        self.b = mod.Boost(self.pi, enabled=True)
        self.addCleanup(self.b.close)

    def update(self):
        return self.b.update(self.pi.sample())

    def assert_original(self):
        self.assertEqual(self.gov.read_text().strip(), "schedutil")
        self.assertEqual(self.gpu.read_text().strip(), "simple_ondemand")
        self.assertFalse(self.b.journal.exists())

    def test_render_queue_is_bound_to_one_v3d_device(self):
        self.assertIsNone(self.pi.render_ticks())
        device="sys/class/drm/renderD129/device/"
        self.put(device+"uevent","DRIVER=v3d")
        header="queue\ttimestamp\tjobs\truntime\n"
        row="render 11111111111111111 7 125000\n"
        stats=self.put(device+"gpu_stats",header+"bin 11111111111111111 7 65000\n"+row)
        self.assertEqual(self.pi.render_ticks(),("renderD129",11111111111111111,7,125000))
        for value in (row,header,header+row+row,header+"render 20 1 21",header+"render 99 2 -1",
                      header+"render 99 20 10 ns",header+"render unknown 1 2"):
            stats.write_text(value)
            self.assertIsNone(self.pi.render_ticks())
        stats.write_text(header+row)
        self.put("sys/class/drm/renderD130/device/uevent","DRIVER=v3d")
        self.assertIsNone(self.pi.render_ticks())

    def test_sensors(self):
        data = self.pi.sample()
        json.dumps(data, allow_nan=False)
        self.assertTrue(data["pi5"])
        self.assertEqual((data["available_mib"], data["total_mib"]), (5120, 8192))
        self.assertEqual((data["temp_c"], data["fan_rpm"]), (62.125, 3405))
        self.assertEqual((data["cpu_mhz"], data["v3d_mhz"]), (2399.6, 960))
        self.assertEqual(data["v3d_source"], "devfreq")
        self.assertEqual(data["throttled"], 0)
        self.mem.write_text("MemTotal: 1024 kB\nMemAvailable: 2048 kB\n")
        self.assertIsNone(self.pi.sample()["available_mib"])

    def test_no_firmware_access_for_fixtures(self):
        with patch.object(mod, "_firmware", side_effect=AssertionError), \
                patch.object(mod, "_service", side_effect=AssertionError):
            board = mod.Pi(self.root)
            self.assertIsNone(board.sample()["throttled"])
            self.assertEqual(board.boot_profile(), "unbekannt")
        self.compat.write_text("raspberrypi,500-model-b")
        other = mod.Pi(self.root)
        with mod.Boost(other, True) as b:
            self.assertFalse(other.sample()["pi5"])
            self.assertEqual(b.update(other.sample()), "Nur Messung")
        with mod.Boost(self.pi) as b:
            self.assertEqual(b.update(self.pi.sample()), "Nur Messung")
        self.assertFalse(self.b.directory.exists())
        self.assert_original()

    def test_only_read_only_requests_to_root_service(self):
        with patch.object(mod.socket, "socket") as connect:
            self.assertEqual(mod._service("oc-on"), {})
            connect.assert_not_called()
            channel = connect.return_value.__enter__.return_value
            channel.getsockopt.return_value = struct.pack("3i", 13, 1000, 1000)
            self.assertEqual(mod._service("oc-sample"), {})
            channel.sendall.assert_not_called()
            channel.getsockopt.return_value = struct.pack("3i", 15, 0, 0)
            channel.recv.return_value = b'{"ok":true,"cpuNowMHz":2350.5}'
            self.assertEqual(mod._service("oc-sample")["cpuNowMHz"], 2350.5)
            self.assertEqual(json.loads(channel.sendall.call_args.args[0]), {"action":"oc-sample"})
            self.assertEqual(channel.connect.call_args.args[0], "/run/zocko-sensors.sock")
            self.assertLess(channel.settimeout.call_args.args[0], .2)
            for raw in (b"", b"not-json", b'{"ok":false}', b'{"ok":1}', b"[]",
                        b'{"ok":true}' + 1024 * b' '):
                channel.recv.return_value = raw
                self.assertEqual(mod._service("oc-sample"), {})
            channel.recv.side_effect = TimeoutError
            self.assertEqual(mod._service("oc-status"), {})
            self.assertEqual(channel.connect.call_args.args[0], "/run/zocko-os.sock")

    def test_sensor_socket_fallback_only_for_older_system(self):
        with patch.object(mod.socket, "socket") as connect:
            channel = connect.return_value.__enter__.return_value
            channel.getsockopt.return_value = struct.pack("3i", 15, 0, 0)
            channel.recv.return_value = b'{"ok":true,"throttled":0}'
            channel.connect.side_effect = [FileNotFoundError, None]
            self.assertEqual(mod._service("oc-sample")["throttled"], 0)
            self.assertEqual([c.args[0] for c in channel.connect.call_args_list],
                             ["/run/zocko-sensors.sock", "/run/zocko-os.sock"])
            for error in (PermissionError, ConnectionRefusedError, TimeoutError):
                channel.reset_mock()
                channel.connect.side_effect = error
                self.assertEqual(mod._service("oc-sample"), {})
                channel.connect.assert_called_once_with("/run/zocko-sensors.sock")
                channel.sendall.assert_not_called()

    def test_sample_waits_for_the_same_reply_once(self):
        with patch.object(mod.socket, "socket") as connect:
            channel = connect.return_value.__enter__.return_value
            channel.getsockopt.return_value = struct.pack("3i", 15, 0, 0)
            channel.recv.side_effect = [TimeoutError, b'{"ok":true,"throttled":1}']
            self.assertEqual(mod._service("oc-sample")["throttled"], 1)
            channel.sendall.assert_called_once()
            channel.settimeout.assert_called_once_with(.1)
            self.assertEqual(channel.recv.call_count, 2)
            channel.recv.reset_mock()
            channel.recv.side_effect = TimeoutError
            self.assertEqual(mod._service("oc-sample"), {})
            self.assertEqual(channel.recv.call_count, 2)
            channel.recv.reset_mock()
            self.assertEqual(mod._service("oc-status"), {})
            self.assertEqual(channel.recv.call_count, 1)

    def test_daemon_clock_values_are_live_and_do_not_use_limits(self):
        self.pi._zocko = True
        self.flags = None
        response = dict(cpuNowMHz=1111.2, v3dNowMHz=754.3, tempC=64, throttled=0,
                        cpuMHz=2800, v3dMHz=1050)
        with patch.object(mod, "_service", return_value=response) as service:
            data = self.pi.sample()
            service.assert_called_once_with("oc-sample")
            self.assertIs(data["sensor_reply"], True)
            self.assertEqual(data["arm_measured_mhz"], 1111.2)
            self.assertEqual(data["cpu_mhz"], 2399.6)
            self.assertEqual(data["v3d_mhz"], 754.3)
            self.assertEqual((data["arm_source"], data["v3d_source"]), ("system", "system"))
            self.assertEqual((data["temp_c"], data["throttled"]), (64, 0))
            response.update(tempC=40, throttled=4)
            warning = self.pi.sample()
            self.assertEqual((warning["temp_c"], warning["throttled"]), (62.125, 4))
            for bad in (None, True, 0.1, "1234", -1, 5000.5, float("nan")):
                response.update(cpuNowMHz=bad, v3dNowMHz=bad, throttled=bad)
                missing = self.pi.sample()
                self.assertIsNone(missing["arm_measured_mhz"])
                self.assertIsNone(missing["throttled"])
                self.assertEqual((missing["v3d_mhz"], missing["v3d_source"]), (960, "devfreq"))
            response.clear()
            (self.gpu.parent/"cur_freq").unlink()
            data = self.pi.sample()
            self.assertIsNone(data["v3d_mhz"])
            self.assertIs(data["sensor_reply"], False)

    def test_confirmed_boot_profiles_only(self):
        self.pi._zocko = True
        for value in ("werk", "cpu2800-v3d1050", "fixed2800-v3d1050", None, "arbitrary", {"test":"x"}):
            with patch.object(mod, "_service", return_value={"bootProfile":value}) as service:
                self.assertEqual(self.pi.boot_profile(), value if value in ("werk", "cpu2800-v3d1050", "fixed2800-v3d1050")
                                 else "unbekannt")
                service.assert_called_once_with("oc-status")

    def test_safe_limits_and_history(self):
        self.flags = 0xF0000
        self.assertIn("V3D", self.update())
        self.assertEqual(self.gpu.read_text().strip(), "performance")
        self.assertEqual(self.gov.read_text().strip(), "performance")
        self.temp.write_text("75000")
        self.assertIn("67", self.update())
        self.assert_original()
        self.temp.write_text("67001")
        self.assertIn("67", self.update())
        self.assert_original()
        self.temp.write_text("67000")
        self.assertIn("Aktiv", self.update())
        self.b.close()
        self.b.close()
        self.assert_original()

    def test_immediate_stop(self):
        for flag in (1, 2, 4, 8, None):
            self.flags = 0
            self.assertIn("Aktiv", self.update())
            self.flags = flag
            self.assertIn("Pause", self.update())
            self.assert_original()
        self.flags = 0
        self.update()
        for bad in ("", "None", "0", "9999999", "-7000"):
            self.temp.write_text(bad)
            self.assertIn("fehlt", self.update())
            self.assert_original()

    def test_reject_stale_or_modified_sample(self):
        self.update()
        frame = self.pi.sample()
        frame["temp_c"] = 20
        self.assertIn("veraltet", self.b.update(frame))
        self.assert_original()
        self.update()
        frame = self.pi.sample()
        with patch.object(mod.time, "monotonic_ns", return_value=frame["sample_ns"] + 3_000_000_001):
            self.assertIn("veraltet", self.b.update(frame))
        self.assert_original()

    def test_external_change_wins(self):
        self.update()
        self.gov.write_text("powersave")
        self.assertIn("extern", self.update())
        self.assertIn("Vorrang", self.update())
        self.b.close()
        self.assertEqual(self.gov.read_text(), "powersave")
        self.assertEqual(self.gpu.read_text().strip(), "simple_ondemand")

    def test_existing_os_service(self):
        self.put("data/zocko-game-boost", "")
        self.assertIn("ZOCKO verwaltet", self.update())
        self.assert_original()

    def test_no_shared_ownership(self):
        self.update()
        with mod.Boost(self.pi, True) as other:
            self.assertIn("gesperrt", other.update(self.pi.sample()))
        self.assertEqual(self.gov.read_text().strip(), "performance")
        self.b.close()
        self.assert_original()

    def test_interruption_recovery(self):
        self.update()
        # Emulate an abruptly terminated process, leaving the journal.
        os.close(self.b.lock)
        self.b.lock = None
        self.b.closed = True
        self.flags = 1
        with mod.Boost(self.pi, True) as other:
            self.assertIn("Unterspannung", other.update(self.pi.sample()))
            self.assert_original()

    def test_invalid_recovery(self):
        self.b.directory.mkdir(mode=0o700)
        self.b.journal.write_text('{"CPU": [4, "bad"]}')
        self.assertIn("gesperrt", self.update())
        self.assertEqual(self.gov.read_text(), "schedutil")
        self.assertTrue(self.b.journal.exists())

    def test_ambiguous_v3d_and_symlinks(self):
        self.put("sys/class/devfreq/fake/device/uevent", "DRIVER=v3d")
        victim = self.put("tmp/sentinel", "schedutil")
        self.gov.unlink()
        self.gov.symlink_to(victim)
        self.assertIn("unverändert", self.update())
        self.assertIsNone(self.pi.sample()["v3d_mhz"])
        self.assertEqual(victim.read_text(), "schedutil")
        self.assertEqual(self.gpu.read_text(), "simple_ondemand")

    def test_runtime_pm(self):
        self.put("sys/class/devfreq/v3d/device/uevent", "DRIVER=other")
        self.put("sys/class/drm/renderD128/device/uevent", "DRIVER=v3d")
        self.put("sys/class/drm/renderD128/device/power/runtime_status", "active")
        self.put("sys/class/drm/renderD128/device/power/control", "auto")
        delay = self.put("sys/class/drm/renderD128/device/power/autosuspend_delay_ms", "50")
        self.assertIn("V3D-PM", self.update())
        self.assertEqual(delay.read_text().strip(), "100")
        self.b.close()
        self.assertEqual(delay.read_text().strip(), "50")
        self.assert_original()

    def test_partial_write_rollback(self):
        orig = mod._write
        def fail_second(path, inode, value):
            if path == self.gpu:
                raise OSError("denied")
            orig(path, inode, value)
        with patch.object(mod, "_write", side_effect=fail_second):
            self.assertIn("gesperrt", self.update())
        self.assert_original()

    def test_failed_restore_retry(self):
        self.update()
        self.flags = 4
        with patch.object(mod, "_write", side_effect=OSError("denied")):
            self.assertIn("ausstehend", self.update())
            self.assertTrue(self.b.journal.exists())
        self.update()
        self.assert_original()

    def test_mailbox_protocol(self):
        with (patch.object(mod.os, "open", return_value=300),
              patch.object(mod.os, "close"),
              patch.object(mod.os, "fstat") as info,
              patch.object(mod.fcntl, "ioctl") as ioctl):
            info.return_value.st_mode = stat.S_IFCHR
            ioctl.return_value = struct.pack("<7I", 28, 0x80000000, mod._FLAGS, 4, 0x80000004, 0x10003, 0)
            self.assertEqual(mod._firmware(mod._FLAGS), 0x10003)
            ioctl.assert_called_with(300, 0xC0086400, struct.pack("<7I", 28, 0, mod._FLAGS, 4, 0, 0, 0))
            ioctl.return_value = struct.pack("<8I", 32, 0x80000000, mod._CLOCK, 8, 0x80000008, 5, 960000000, 0)
            self.assertEqual(mod._firmware(mod._CLOCK), 960000000)
            self.assertIsNone(mod._firmware(mod._CLOCK, 3))  # V3D answer is not ARM
            ioctl.return_value = struct.pack("<8I", 32, 0x80000000, mod._CLOCK, 8, 0x80000008, 3, 2800000000, 0)
            self.assertEqual(mod._firmware(mod._CLOCK, 3), 2800000000)
            ioctl.assert_called_with(300, 0xC0086400, struct.pack("<8I", 32, 0, mod._CLOCK, 8, 4, 3, 0, 0))
            self.assertIsNone(mod._firmware(mod._CLOCK, 4))
            ioctl.return_value = b"wrong"
            self.assertIsNone(mod._firmware(mod._FLAGS))
            self.assertIsNone(mod._firmware(0x38000))


if __name__ == "__main__":
    unittest.main()
