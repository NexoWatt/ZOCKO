"""Simulated Linux counters, optional GPU driver paths and bounded A/B sessions."""
import subprocess
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

import premium_monitor as monitor


class MonitorTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.multiple(monitor, DRM=self.home/"drm", NVIDIA=self.home/"driver",
                                         SMI="/usr/bin/nvidia-smi", _last=None, _runs=[], _doctor=None))
        self.enterContext(patch.object(monitor.os, "getuid", return_value=1000))
        self.enterContext(patch.object(monitor.os, "geteuid", return_value=1000))
        self.hardware = self.enterContext(patch.object(
            monitor.hardware, "request", return_value=dict(ok=True, cpuLoad=42, cpuTemp=61,
                                                          ramTotal=32768, ramAvailable=8192)))
        self.network = self.enterContext(patch.object(monitor.link_speed, "_defaults", return_value={"IPv4": "eth0"}))
        self.command = self.enterContext(patch.object(monitor.subprocess, "run",
                                                    side_effect=AssertionError("Unrequested GPU command")))

    def tearDown(self):
        for run in monitor._runs:
            run.finish()
        if monitor._doctor:
            monitor._doctor.finish()

    @staticmethod
    def request(op, **extra):
        return monitor.handle(dict(action="monitor-"+op, **extra))

    def test_idle_status_and_rejected_inputs_do_not_poll(self):
        self.assertEqual(self.request("summary"), {"ok": True, "reports": []})
        for payload in (None, {}, {"action": "monitor-sample", "path": "/tmp"},
                        {"action": "monitor-start", "duration": "601"},
                        {"action": "monitor-start", "duration": 180},
                        {"action": "monitor-start", "duration": "180", "pid": "10"},
                        {"action": "monitor-stop", "id": "test"},
                        {"action": "monitor-clear", "id": "test"}):
            self.assertFalse(monitor.handle(payload)["ok"])
        for attr in ("getuid", "geteuid"):
            with patch.object(monitor.os, attr, return_value=0):
                self.assertFalse(self.request("sample")["ok"])
        self.hardware.assert_not_called()
        self.command.assert_not_called()
        self.network.assert_not_called()

    def test_snapshot_and_cache(self):
        with patch.object(monitor.time, "monotonic", side_effect=[2, 2.25, 3]):
            live = self.request("sample")["live"]
            self.assertEqual(live, dict(cpu=42, temp=61, ram=24576, capacity=32768, route=True, devices=[]))
            self.hardware.return_value = {"ok": True, "ramTotal": 16384, "ramAvailable": None}
            self.network.return_value = {}
            self.assertEqual(self.request("sample")["live"], live)
            next_live = self.request("sample")["live"]
            self.assertIsNone(next_live["ram"])
            self.assertIsNone(next_live["cpu"])
            self.assertFalse(next_live["route"])
        self.assertEqual(self.hardware.call_count, 2)
        self.command.assert_not_called()

    def test_linux_gpu_measurements_and_unavailable_sensors(self):
        card = self.home/"drm/card1/device"
        sensor = card/"hwmon/hwmon2"
        sensor.mkdir(parents=True)
        for key, value in {"vendor": "0x1002", "gpu_busy_percent": 85,
                           "mem_info_vram_used": 3 << 30, "mem_info_vram_total": 16 << 30}.items():
            (card/key).write_text(str(value))
        (sensor/"name").write_text("amdgpu")
        (sensor/"temp1_input").write_text("66000")
        (sensor/"power1_average").write_text("173500000")
        self.assertEqual(monitor._devices(),
                         [dict(name="AMD 1", load=85, temp=66, watts=173.5, vram=3072, capacity=16384)])
        (card/"gpu_busy_percent").write_text("101")
        (sensor/"temp1_input").write_text("-32000")
        (sensor/"power1_average").write_text("unknown")
        (card/"mem_info_vram_used").write_text(str(17 << 30))
        self.assertEqual(monitor._devices(), [])
        (card/"vendor").write_text("0x8086")
        (card/"gpu_busy_percent").write_text("0")
        self.assertEqual(monitor._devices(),
                         [dict(name="Intel 1", load=0, temp=None, watts=None, vram=None, capacity=None)])

    def test_nvidia_query_only_if_present_and_bounded(self):
        monitor.NVIDIA.mkdir()
        with patch.object(monitor.os, "access", return_value=True):
            self.command.side_effect = None
            self.command.return_value.stdout = b"43, 62, 8192, 24576, 254.33\n[N/A], 51, N/A, N/A, N/A\nbad\n"
            self.assertEqual(monitor._devices(), [
                dict(name="NVIDIA 1", load=43, temp=62, watts=254.3, vram=8192, capacity=24576),
                dict(name="NVIDIA 2", load=None, temp=51, watts=None, vram=None, capacity=None)])
            args, kw = self.command.call_args
            self.assertEqual(args[0][0], "/usr/bin/nvidia-smi")
            self.assertLess(kw["timeout"], 1)
            self.assertNotIn("shell", kw)
            self.assertEqual(set(kw["env"]), {"LC_ALL", "PATH"})
            self.command.side_effect = subprocess.TimeoutExpired("smi", 1)
            self.assertEqual(monitor._devices(), [])

    def test_bounded_ab_and_stale_buttons(self):
        with patch.object(monitor.threading, "Thread") as thread:
            self.assertTrue(self.request("start", duration="180")["ok"])
            thread.return_value.start.assert_called_once()
            first = monitor._runs[0]
            self.assertFalse(self.request("start", duration="600")["ok"])
            self.assertFalse(self.request("clear", id=first.id)["ok"])
            self.assertFalse(self.request("stop", id="0"*16)["ok"])
            first.points.extend([
                dict(cpu=30, temp=None, ram=256, devices=[dict(name="AMD 1", load=60, vram=8192)]),
                dict(cpu=70, temp=65, ram=384, devices=[dict(name="AMD 1", load=90, watts=150)]),
            ])
            self.assertTrue(self.request("stop", id=first.id)["ok"])
            self.assertTrue(self.request("start", duration="600")["ok"])
            second = monitor._runs[1]
            self.assertEqual(second.duration, 600)
            self.assertTrue(self.request("stop", id=second.id)["ok"])
            self.assertFalse(self.request("start", duration="180")["ok"])
            a, b = self.request("summary")["reports"]
            self.assertEqual(a["system"]["cpu"], dict(avg=50, peak=70))
            self.assertEqual(a["system"]["temp"], dict(avg=65, peak=65))
            self.assertEqual(a["devices"][0]["load"], dict(avg=75, peak=90))
            self.assertEqual(a["devices"][0]["watts"], dict(avg=150, peak=150))
            self.assertEqual(b["system"], {})
            self.assertFalse(a["running"])
            self.assertTrue(self.request("clear", id=first.id)["ok"])
            self.assertFalse(self.request("clear", id=first.id)["ok"])
            self.assertEqual(self.request("summary")["reports"], [b])

    def test_rolling_window_stop_and_reset(self):
        self.assertIsNone(self.request("doctor-summary")["report"])
        self.assertFalse(self.request("doctor-start", duration="30")["ok"])
        self.hardware.assert_not_called()
        with patch.object(monitor.threading, "Thread"), patch.object(monitor.time, "monotonic") as clock:
            clock.return_value = 10
            token = self.request("doctor-start")["report"]["id"]
            self.assertFalse(self.request("doctor-start")["ok"])
            self.assertFalse(self.request("doctor-stop", id="stale")["ok"])
            self.assertTrue(self.request("start", duration="180")["ok"])  # A/B remains separate.
            doctor = monitor._doctor
            for i in range(32):
                clock.return_value = 10 + 2*i
                doctor.add(dict(cpu=i, ram=600, capacity=800,
                                devices=[dict(load=31), dict(load=95, vram=12, capacity=16)]))
            self.assertEqual(len(doctor.points), 15)
            clock.return_value += 6
            stopped = self.request("doctor-stop", id=token)["report"]
            self.assertFalse(stopped["running"])
            self.assertEqual(stopped["window"], 30)
            self.assertEqual(stopped["count"], 12)
            self.assertEqual(stopped["system"]["cpu"], dict(avg=25.5, peak=31))
            self.assertEqual(stopped["system"]["gpu_load"]["peak"], 95)
            self.assertEqual(stopped["system"]["ram"]["peak"], 75)
            self.assertEqual(stopped["system"]["gpu_vram"]["peak"], 75)
            clock.return_value += 340
            self.assertEqual(self.request("doctor-summary")["report"], stopped)
            self.assertFalse(self.request("doctor-clear", id="stale")["ok"])
            self.assertTrue(self.request("doctor-clear", id=token)["ok"])
            self.assertTrue(doctor.stop.is_set())
            self.assertIsNone(self.request("doctor-summary")["report"])

    def test_doctor_expires_even_if_menu_hidden(self):
        run = monitor._Doctor()
        with patch.object(monitor.time, "monotonic", return_value=run.start+1800):
            run.record()
        self.assertTrue(run.stop.is_set())
        self.hardware.assert_not_called()
        with patch.object(monitor.threading, "Thread", side_effect=RuntimeError):
            self.assertFalse(self.request("doctor-start")["ok"])
        self.assertIsNone(monitor._doctor)

    def test_elapsed_at_fractional_start(self):
        # (124.4 + 180) - 124.4 rounds down to 179.99999999999997.
        with patch.object(monitor.time, "monotonic", return_value=124.4) as clock:
            run = monitor._Run(180)
            clock.return_value = run.start + 179.99
            self.assertEqual(run.report()["elapsed"], 179)
            clock.return_value = run.start + 180
            run.record()
            self.assertEqual(run.report()["elapsed"], 180)
            clock.return_value += 30
            self.assertEqual(run.report()["elapsed"], 180)
            self.hardware.assert_not_called()

    def test_deadline_and_sample_bound(self):
        run = monitor._Run(180)
        with patch.object(monitor.time, "monotonic", return_value=run.start+180):
            run.record()
        self.assertTrue(run.stop.is_set())
        self.assertEqual(run.report()["elapsed"], 180)
        self.hardware.assert_not_called()
        run = monitor._Run(600)
        with patch.object(run.stop, "wait"), patch.object(monitor.time, "monotonic", return_value=run.start):
            run.record()
        self.assertTrue(run.stop.is_set())
        self.assertEqual(run.report()["count"], 300)

    def test_stop_during_slow_query(self):
        run = monitor._Run(180)
        monitor._runs.append(run)
        entered, release = threading.Event(), threading.Event()

        def wait_on_device():
            entered.set()
            release.wait(2)
            return {"devices": []}

        with patch.object(monitor, "_sample", side_effect=wait_on_device):
            thread = threading.Thread(target=run.record, daemon=True)
            thread.start()
            try:
                self.assertTrue(entered.wait(2))
                self.assertTrue(self.request("stop", id=run.id)["ok"])
                self.assertTrue(self.request("clear", id=run.id)["ok"])
            finally:
                release.set()
                thread.join(2)
            self.assertFalse(thread.is_alive())
            self.assertFalse(run.points)

    def test_failed_thread_launch(self):
        with patch.object(monitor.threading, "Thread", side_effect=RuntimeError):
            self.assertFalse(self.request("start", duration="180")["ok"])
            self.assertEqual(self.request("summary")["reports"], [])


if __name__ == "__main__":
    unittest.main()
