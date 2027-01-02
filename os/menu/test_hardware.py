"""Simulate Linux probe output and kernel counters without requiring X11."""
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import hardware
import zocko_os

HERE = Path(__file__).resolve().parent
sys.path.extend((str(HERE.parent / "steam"), str(HERE.parents[1] / "linux"), str(HERE.parent)))
import pi_start
import zocko_deck


GL = b"""direct rendering: Yes
Extended renderer info (GLX_MESA_query_renderer):
    Accelerated: yes
OpenGL renderer string: V3D 7.1.10.2
"""
VK = b"""Vulkan Instance Version: 1.4.360
GPU0:
  apiVersion = 1.4.318
  deviceType = PHYSICAL_DEVICE_TYPE_CPU
  deviceName = llvmpipe
GPU1:
  apiVersion = 1.3.318
  deviceType = PHYSICAL_DEVICE_TYPE_INTEGRATED_GPU
  deviceName = V3D 7.1.10.2
  driverName = V3DV Mesa
  deviceUUID = private
"""
TV = b"""HDMI-1 connected 1920x1080+0+0
   1920x1080    60.00*+
HDMI-2 connected primary 3840x2160+1920+0
   3840x2160    60.00+   29.97*
"""


class HardwareTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.enterContext(patch.object(hardware, "PROC", self.root / "proc"))
        self.enterContext(patch.object(hardware, "SYS", self.root / "sys"))
        self.enterContext(patch.object(hardware, "_previous", None))
        self.enterContext(patch.object(hardware, "_snapshot", None))
        self.enterContext(patch.object(hardware, "_expires", 0))
        self.enterContext(patch.object(zocko_deck, "DMI", self.root / "dmi"))
        self.enterContext(patch.object(hardware.os, "getuid", return_value=1000))
        self.enterContext(patch.object(hardware.os, "geteuid", return_value=1000))
        self.enterContext(patch.object(hardware.os, "uname", return_value=SimpleNamespace(machine="aarch64")))
        self.clock = self.enterContext(patch.object(hardware.time, "monotonic", return_value=20))
        self.run = self.enterContext(patch.object(hardware.subprocess, "run", side_effect=self.probe))

    def probe(self, argv, **kwargs):
        self.assertEqual(kwargs["timeout"], 2)
        self.assertNotIn("shell", kwargs)
        self.assertEqual(kwargs["env"]["LC_ALL"], "C")
        out = {("/usr/bin/glxinfo", "-B"): GL, ("/usr/bin/vulkaninfo", "--summary"): VK,
               ("/usr/bin/xrandr", "--current"): TV}
        return SimpleNamespace(stdout=out[argv])

    def write(self, name, value):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(value)

    def sample(self, action="performance"):
        return zocko_os.request({"action": action})

    def test_compact_intel_detection_uses_exact_model_and_bound_render_node(self):
        cpu = "Intel(R) Celeron(R) CPU J3455 @ 1.50GHz"
        def set_cpu(value):
            self.write("proc/cpuinfo", "model name : " + value)
        set_cpu(cpu)
        self.assertFalse(hardware.intel_compact())
        hardware.os.uname.return_value.machine = "x86_64"
        for value in ("Intel Celeron J34550", "Intel Core i7", "AMD Celeron J3455", ""):
            set_cpu(value)
            self.assertFalse(hardware.intel_compact())
        for value in ("Intel Celeron N4100", "Intel(R) Celeron(R) J4125", cpu):
            set_cpu(value)
            self.assertTrue(hardware.intel_compact())
        self.assertIsNone(hardware.intel_render())
        dev = "sys/class/drm/renderD129/device/"
        self.write(dev+"vendor", "0x8086")
        self.write(dev+"uevent", "DRIVER=i915\n")
        with patch.object(Path, "is_char_device", return_value=True), patch.object(os, "access", return_value=True):
            self.assertEqual(hardware.intel_render(), Path("/dev/dri/renderD129"))
            self.write(dev+"uevent", "DRIVER=i915_other")
            self.assertIsNone(hardware.intel_render())
            self.write(dev+"uevent", "DRIVER=i915")
            self.write(dev+"vendor", "0x1002")
            self.assertIsNone(hardware.intel_render())
            self.write(dev+"vendor", "0x8086")
            with patch.object(os, "access", return_value=False):
                self.assertIsNone(hardware.intel_render())
            self.write("sys/class/drm/renderD128/device/vendor", "0x1002")
            self.assertIsNone(hardware.intel_render())
        self.run.assert_not_called()

    def test_va_probe_needs_h264_decode_and_bounds_slow_or_broken_drivers(self):
        self.enterContext(patch.object(hardware, "_va_result", None))
        node = Path("/dev/dri/renderD129")
        self.run.side_effect = [
            SimpleNamespace(stdout=b"   VAProfileH264High : VAEntrypointVLD\n"),
            SimpleNamespace(stdout=b"VAProfileH264Main : VAEntrypointEncSlice\nVAProfileVP9Profile0 : VAEntrypointVLD"),
            subprocess.TimeoutExpired("vainfo", .65), FileNotFoundError()]
        with patch.object(hardware.os, "geteuid", return_value=0):
            self.assertIsNone(hardware.va_h264(node))
        with hardware._va_lock:
            self.assertIsNone(hardware.va_h264(node))
        self.run.assert_not_called()
        self.assertTrue(hardware.va_h264(node))
        self.assertTrue(hardware.va_h264(node))
        self.assertEqual(self.run.call_count, 1)
        self.assertEqual(self.run.call_args.args[0], ("/usr/bin/vainfo","--display","drm","--device",str(node)))
        self.assertLess(self.run.call_args.kwargs["timeout"], 1)
        self.clock.return_value += 301
        self.assertIs(hardware.va_h264(node), False)
        for _ in range(2):
            self.clock.return_value += 21
            self.assertIsNone(hardware.va_h264(node))
        self.assertEqual(self.run.call_count, 4)

    def test_va_warmup_never_waits_in_the_launcher_or_starts_two_probes(self):
        self.enterContext(patch.object(hardware, "_va_result", None))
        node = Path("/dev/dri/renderD129")
        started, release = threading.Event(), threading.Event()
        def delayed(*args, **kwargs):
            started.set()
            if not release.wait(3):
                raise subprocess.TimeoutExpired("vainfo", .65)
            return SimpleNamespace(stdout=b"VAProfileH264Main : VAEntrypointVLD")
        self.run.side_effect = delayed
        try:
            self.assertIsNone(hardware.va_h264(node, background=True))
            self.assertTrue(started.wait(1))
            for _ in range(10):
                self.assertIsNone(hardware.va_h264(node, background=True))
            self.run.assert_called_once()
        finally:
            release.set()
        self.assertTrue(hardware._va_lock.acquire(timeout=2))
        hardware._va_lock.release()
        self.assertTrue(hardware.va_h264(node, background=True))
        with patch.object(threading.Thread, "start", side_effect=RuntimeError):
            self.clock.return_value += 301
            self.assertIsNone(hardware.va_h264(node, background=True))
            self.assertFalse(hardware._va_lock.locked())

    def test_stream_display_reads_primary_only_without_gpu_probes_or_mode_changes(self):
        self.assertEqual(self.sample("display-mode"),
                         dict(ok=True, display=dict(width=3840, height=2160, hz=30)))
        self.assertEqual(self.run.call_count, 1)
        self.assertEqual(self.run.call_args.args[0], ("/usr/bin/xrandr", "--current"))
        with patch.object(hardware.os, "geteuid", return_value=0):
            self.assertFalse(self.sample("display-mode")["ok"])
        self.assertFalse(zocko_os.request({"action":"display-mode", "output":"HDMI-1"})["ok"])
        self.assertEqual(self.run.call_count, 1)
        self.run.side_effect = OSError
        self.assertIsNone(self.sample("display-mode")["display"])

    def test_pi_hardware_and_private_fields(self):
        self.write("proc/device-tree/model", "Raspberry Pi 5 Model B Rev 1.0\0")
        self.write("proc/cpuinfo", "processor : 0\nSerial : private\nCPU part : 0xd0b")
        self.write("proc/meminfo", "MemTotal:  8150016 kB\nMemAvailable: 3145728 kB\n")
        self.write("sys/class/thermal/thermal_zone0/type", "cpu-thermal")
        self.write("sys/class/thermal/thermal_zone0/temp", "56300")
        data = self.sample("hardware")
        self.assertTrue(data["ok"])
        self.assertEqual(data["model"], "Raspberry Pi 5 Model B Rev 1.0")
        self.assertEqual(data["cpuModel"], "Arm Cortex-A76")
        self.assertEqual((data["ramTotal"], data["ramAvailable"], data["cpuTemp"]), (7959, 3072, 56))
        self.assertIs(data["accelerated"], True)
        self.assertEqual(data["renderer"], "V3D 7.1.10.2")
        self.assertEqual(data["vulkan"], "V3D 7.1.10.2")
        self.assertEqual(data["vulkanVersion"], "1.3.318")
        self.assertEqual(data["vulkanDriver"], "V3DV Mesa")
        self.assertNotIn("private", str(data))

    def test_ak1_panel_reads_cpu_and_render_node_once_then_rechecks_access(self):
        hardware.os.uname.return_value.machine = "x86_64"
        self.write("proc/cpuinfo", "model name : Intel(R) Celeron(R) CPU J3455 @ 1.50GHz")
        dev = "sys/class/drm/renderD128/device/"
        self.write(dev + "vendor", "0x8086")
        self.write(dev + "uevent", "DRIVER=i915")
        panel = {"action": "hardware", "display": "current"}
        self.enterContext(patch.object(Path, "is_char_device", return_value=True))
        access = self.enterContext(patch.object(os, "access", return_value=True))
        va = self.enterContext(patch.object(hardware, "va_h264", side_effect=lambda n: True if n else None))
        with patch.object(hardware, "_cpu_model", wraps=hardware._cpu_model) as cpu, \
                patch.object(hardware, "_render_nodes", wraps=hardware._render_nodes) as nodes, \
                patch.object(hardware, "pc_adapter", wraps=hardware.pc_adapter) as adapter:
            data = zocko_os.request(panel)
            cpu.assert_called_once()
            nodes.assert_called_once()
            adapter.assert_called_once()
        self.assertTrue(data["compactGPU"])
        self.assertTrue(data["hardwareManager"]["videoH264"])
        va.assert_called_once_with(hardware.RENDER / "renderD128")
        access.return_value = False
        denied = zocko_os.request(panel)
        self.assertFalse(denied["compactGPU"])
        self.assertIsNone(denied["hardwareManager"]["videoH264"])
        va.assert_called_with(None)

    def test_pi_panel_shares_render_scan_and_detects_hotplug(self):
        self.write("proc/device-tree/model", "Raspberry Pi 5 Model B")
        panel = {"action": "hardware", "display": "current"}
        with patch.object(Path, "glob", autospec=True, side_effect=Path.glob) as scan:
            before = zocko_os.request(panel)
            self.assertEqual(sum(call.args[1].startswith("renderD") for call in scan.call_args_list), 1)
        self.assertEqual(before["renderCount"], 0)
        self.assertIsNone(before["hardwareManager"]["devices"][0]["driver"])
        device = hardware.SYS / "class/drm/renderD128/device"
        device.mkdir(parents=True)
        (device / "driver").symlink_to("/drivers/v3d")
        after = zocko_os.request(panel)
        self.assertEqual(after["renderCount"], 1)
        self.assertEqual(after["hardwareManager"]["devices"][0]["driver"], "v3d")

    def test_deck_and_pc(self):
        hardware.os.uname.return_value = SimpleNamespace(machine="x86_64")
        self.write("dmi/sys_vendor", "Valve")
        self.write("proc/cpuinfo", "model name\t: AMD Custom APU\n")
        self.write("sys/class/hwmon/hwmon2/name", "k10temp")
        self.write("sys/class/hwmon/hwmon2/temp1_input", "61000")
        for product, label in (("Jupiter", "Steam Deck LCD"), ("Galileo", "Steam Deck OLED"), ("X", "ZOCKO PC")):
            self.write("dmi/product_name", product)
            data = self.sample("hardware")
            self.assertEqual(data["model"], label)
            self.assertEqual(data["arch"], "x86_64")
            self.assertEqual(data["cpuModel"], "AMD Custom APU")
            self.assertEqual(data["cpuTemp"], 61)

    def test_only_pi_panel_reads_current_boot_and_previous_observation(self):
        self.write("proc/device-tree/model", "Raspberry Pi 5 Model B Rev 1.0\0")
        self.write("run/slot", "B\n")
        self.write("run/.zocko-start", "A stop")
        self.write("run/trial", "")
        self.enterContext(patch.object(pi_start, "RUN", self.root / "run"))
        with patch.object(pi_start, "report", wraps=pi_start.report) as report:
            for action in ("hardware", "performance", "display-mode"):
                self.assertNotIn("startInfo", self.sample(action))
            report.assert_not_called()
            panel = {"action": "hardware", "display": "current"}
            power = self.root / "proc/device-tree/chosen/power"
            power.mkdir(parents=True)
            for key, value in (("max_current", 5000), ("reset_event", 2), ("usb_over_current_detected", 1)):
                (power / key).write_bytes(value.to_bytes(4, "big"))
            info = zocko_os.request(panel)["startInfo"]
            self.assertEqual(info["current"], "Teststart B · max. 5000 mA · PMIC 0x02 · USB-Überstrom gemeldet")
            self.assertEqual(info["previous"], "Slot A · Abschaltroutine erreicht")
            hardware.os.uname.return_value = SimpleNamespace(machine="x86_64")
            self.assertNotIn("startInfo", zocko_os.request(panel))
            report.assert_called_once_with(hardware.PROC)

    def test_acceleration_requires_evidence(self):
        self.assertIsNone(hardware._gl("direct rendering: Yes\nOpenGL renderer string: Unknown")[1])
        self.assertIs(hardware._gl(GL.decode().replace("V3D", "llvmpipe"))[1], False)
        self.assertIs(hardware._gl(GL.decode().replace("Yes", "No"))[1], False)
        for text in ("Vulkan Instance Version: 1.4.360", VK.decode().split("GPU1:")[0],
                     VK.decode().replace("V3D", "Lavapipe"), VK.decode().replace("1.3.318", "bad")):
            self.assertEqual(hardware._vk(text), (None, None, None))
        info = VK.decode().replace("INTEGRATED", "DISCRETE").replace("V3D 7.1.10.2", "AMD Radeon")
        self.assertEqual(hardware._vk(info)[0], "AMD Radeon")

    def test_performance_is_read_only_without_probes(self):
        self.write("proc/stat", "cpu 100 0 0 400 0 0 0 0 2 0")
        self.assertIsNone(self.sample()["cpuLoad"])
        self.clock.return_value += 1
        self.write("proc/stat", "cpu 130 0 0 450 20 0 0 0 10 0")
        self.assertEqual(self.sample()["cpuLoad"], 30)
        self.assertEqual(self.sample()["cpuLoad"], 30)
        self.clock.return_value += 15
        self.write("proc/stat", "cpu 150 0 0 460 20 0 0 0 10 0")
        self.assertIsNone(self.sample()["cpuLoad"])
        self.run.assert_not_called()

    def test_cpu_window_shares_one_read_without_caching_ram_or_temperature(self):
        self.write("proc/stat", "cpu 100 0 0 400 0 0 0 0")
        self.write("sys/class/thermal/thermal_zone0/type", "cpu-thermal")
        self.write("sys/class/thermal/thermal_zone0/temp", "56000")
        self.assertIsNone(self.sample()["cpuLoad"])
        self.clock.return_value += 1
        self.write("proc/stat", "cpu 130 0 0 470 0 0 0 0")
        with patch.object(Path, "open", autospec=True, side_effect=Path.open) as reads:
            with ThreadPoolExecutor(4) as pool:
                replies = list(pool.map(self.sample, ["performance"] * 8))
            self.assertEqual(sum(call.args[0] == hardware.PROC / "stat" for call in reads.call_args_list), 1)
        self.assertTrue(all(r["cpuLoad"] == 30 and r["cpuTemp"] == 56 for r in replies))
        self.write("sys/class/thermal/thermal_zone0/temp", "74000")
        self.write("proc/meminfo", "MemTotal: 8150016 kB\nMemAvailable: 524288 kB")
        self.write("proc/stat", "cpu 210 0 0 490 0 0 0 0")
        self.clock.return_value += .099
        fresh = self.sample()
        self.assertEqual((fresh["cpuLoad"], fresh["cpuTemp"], fresh["ramAvailable"]), (30, 74, 512))
        self.clock.return_value += .002
        self.assertEqual(self.sample()["cpuLoad"], 80)
        self.run.assert_not_called()

    def test_gpu_cache_shared_between_callers(self):
        with ThreadPoolExecutor(4) as pool:
            replies = list(pool.map(self.sample, ["hardware"] * 8))
        self.assertTrue(all(item["vulkanVersion"] == "1.3.318" for item in replies))
        self.assertEqual(self.run.call_count, 2)
        self.clock.return_value += 31
        self.sample("hardware")
        self.assertEqual(self.run.call_count, 4)

    def test_primary_output_sampled_only_when_opening_panel(self):
        panel = {"action": "hardware", "display": "current"}
        self.assertNotIn("display", self.sample("hardware"))
        self.run.reset_mock()
        self.assertEqual(zocko_os.request(panel)["display"], dict(width=3840, height=2160, hz=30))
        self.assertNotIn("display", self.sample())
        self.assertNotIn("display", self.sample("hardware"))
        self.assertEqual(self.run.call_count, 1)
        self.assertEqual(self.run.call_args.args[0], ("/usr/bin/xrandr", "--current"))
        # A previously cached GPU must not hide a monitor switch or fake 60 Hz.
        self.run.side_effect = [SimpleNamespace(stdout=b"eDP connected primary 1280x800+0+0\n"),
                                subprocess.TimeoutExpired("private", 2)]
        self.assertEqual(zocko_os.request(panel)["display"], dict(width=1280, height=800, hz=None))
        missing = zocko_os.request(panel)
        self.assertTrue(missing["ok"])
        self.assertIsNone(missing["display"])
        self.assertIs(missing["accelerated"], True)

    def test_failures_are_local_and_retryable(self):
        self.run.side_effect = [OSError("private"), subprocess.TimeoutExpired("private", 2)]
        self.write("proc/stat", "cpu invalid")
        self.write("sys/class/thermal/thermal_zone1/type", "battery")
        self.write("sys/class/thermal/thermal_zone1/temp", "31000")
        result = self.sample("hardware")
        self.assertTrue(result["ok"])
        for key in ("renderer", "vulkan", "accelerated", "ramTotal", "ramAvailable", "cpuLoad", "cpuTemp"):
            self.assertIsNone(result[key])
        self.assertNotIn("private", str(result))
        self.clock.return_value += 4
        self.run.side_effect = self.probe
        self.assertIs(self.sample("hardware")["accelerated"], True)

    def test_only_exact_unprivileged_user_requests(self):
        for action, display in [("performance", "current"), ("hardware", "--output"), ("hardware", True)]:
            self.assertFalse(zocko_os.request({"action": action, "display": display})["ok"])
        for action in ("hardware", "performance"):
            self.assertFalse(zocko_os.request({"action": action, "path": "/test"})["ok"])
            self.assertFalse(zocko_os.dispatch({"action": action})["ok"])
            with patch.object(hardware.os, "geteuid", return_value=0):
                self.assertFalse(self.sample(action)["ok"])
        self.run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
