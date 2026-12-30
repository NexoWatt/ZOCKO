"""Opt-in, bounded system measurements for the unprivileged kiosk.

The launcher verifies the premium receipt before dispatch. No game names,
window contents, connection endpoints or measurements are stored on disk.
"""
from collections import deque
import os
from pathlib import Path
import re
import secrets
import subprocess
import threading
import time

import hardware
import link_speed

DRM = Path("/sys/class/drm")
NVIDIA = Path("/proc/driver/nvidia")
SMI = "/usr/bin/nvidia-smi"
INTERVAL = 2
_MAX_GPUS = 4
_ERROR = {"ok": False, "error": "Messung nicht verfügbar. Öffne den Monitor erneut."}


def _number(path, limit, divisor=1):
    try:
        raw = path.read_text(encoding="ascii").strip()
        if re.fullmatch(r"[0-9]{1,18}", raw):
            n = int(raw) / divisor
            if n <= limit:
                return round(n, 1)
    except (OSError, UnicodeError):
        pass


def _device(name, load, temp, used, total, watts):
    if not total or (used is not None and used > total):
        used = total = None
    if load is None and temp is None and used is None and watts is None:
        return None
    return dict(name=name, load=load, temp=temp, vram=used, capacity=total, watts=watts)


def _nvidia():
    # The fixed local query has no client-supplied argument. Use no shell,
    # ambient library search path, remote management endpoint or device ID.
    if not NVIDIA.is_dir() or not os.access(SMI, os.X_OK):
        return []
    try:
        result = subprocess.run(
            [SMI, "--query-gpu=utilization.gpu,temperature.gpu,memory.used,memory.total,power.draw",
             "--format=csv,noheader,nounits"],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            timeout=.65, check=True, env={"LC_ALL": "C", "PATH": "/usr/bin:/bin"})
    except (OSError, subprocess.SubprocessError):
        return []
    rows = []
    for i, line in enumerate(result.stdout[:2048].decode("ascii", "replace").splitlines()[:_MAX_GPUS]):
        fields = [s.strip() for s in line.split(",")]
        if len(fields) != 5:
            continue
        values = [round(float(s), 1) if re.fullmatch(r"[0-9]{1,8}(?:[.][0-9]{1,6})?", s) and
                  float(s) <= maximum else None
                  for s, maximum in zip(fields, (100, 150, 2**22, 2**22, 3000))]
        row = _device("NVIDIA " + str(i+1), *values)
        if row:
            rows.append(row)
    return rows


def _devices():
    result = []
    for card in sorted(DRM.glob("card[0-9]*")):
        if not re.fullmatch("card[0-9]{1,3}", card.name):
            continue
        device = card / "device"
        vendor = {"0x1002": "AMD", "0x8086": "Intel"}.get(hardware._read(device / "vendor"))
        if not vendor:
            continue
        hwmon = next((h for h in sorted((device / "hwmon").glob("hwmon*"))
                      if hardware._read(h / "name") in ("amdgpu", "i915", "xe")), None)
        temp = _number(hwmon / "temp1_input", 150, 1000) if hwmon else None
        watts = _number(hwmon / "power1_average", 3000, 1000000) if hwmon else None
        row = _device(vendor+" "+card.name[4:], _number(device / "gpu_busy_percent", 100), temp,
                      _number(device / "mem_info_vram_used", 2**22, 2**20),
                      _number(device / "mem_info_vram_total", 2**22, 2**20), watts)
        if row:
            result.append(row)
        if len(result) == _MAX_GPUS:
            return result
    return (result + _nvidia())[:_MAX_GPUS]


def _snapshot():
    raw = hardware.request({"action": "performance"})
    total, available = raw.get("ramTotal"), raw.get("ramAvailable")
    used = total - available if total and available is not None else None
    return dict(cpu=raw.get("cpuLoad"), temp=raw.get("cpuTemp"), ram=used, capacity=total,
                route=bool(link_speed._defaults()), devices=_devices())


_sample_lock = threading.Lock()
_last = None


def _sample():
    # The dashboard and the optional recorder share one recent reading.
    global _last
    with _sample_lock:
        now = time.monotonic()
        if _last is None or now - _last[0] >= 1:
            _last = now, _snapshot()
        return _last[1]


def _values(rows, keys):
    result = {}
    for key in keys:
        series = [r[key] for r in rows if r.get(key) is not None]
        if series:
            result[key] = {"avg": round(sum(series) / len(series), 1), "peak": max(series)}
    return result


class _Run:
    """One explicit, time-boxed measurement even while ZOCKO is in the background."""
    def __init__(self, duration):
        self.id = secrets.token_hex(8)
        self.duration = duration
        self.start = time.monotonic()
        self.end = None
        self.stop = threading.Event()
        self.points = []

    def finish(self):
        if self.end is None:
            self.end = min(self.start + self.duration, time.monotonic())
            self.stop.set()

    def add(self, values):
        self.points.append(values)

    def record(self):
        try:
            for _ in range(self.duration // INTERVAL):
                began = time.monotonic()
                if self.stop.is_set() or began >= self.start + self.duration:
                    break
                values = _sample()
                with _lock:
                    if self.stop.is_set() or time.monotonic() >= self.start + self.duration:
                        break
                    self.add(values)
                due = min(began + INTERVAL, self.start + self.duration)
                self.stop.wait(max(0, due - time.monotonic()))
        finally:
            with _lock:
                self.finish()

    def report(self):
        devices = {}
        for point in self.points:
            for d in point["devices"]:
                devices.setdefault(d["name"], []).append(d)
        end = self.end if self.end is not None else time.monotonic()
        # Use the same deadline as record() and finish() before truncating seconds.
        elapsed = self.duration if end >= self.start + self.duration else int(end - self.start)
        return dict(id=self.id, running=self.end is None, duration=self.duration,
                    elapsed=elapsed, count=len(self.points),
                    system=_values(self.points, ("cpu", "temp", "ram")),
                    devices=[dict(name=name, **_values(rows, ("load", "temp", "vram", "watts")))
                             for name, rows in list(devices.items())[:_MAX_GPUS]])


class _Doctor(_Run):
    """Keep 30 seconds in memory even while a PC game owns the display."""
    def __init__(self):
        super().__init__(1800)
        self.points = deque(maxlen=30 // INTERVAL)

    def add(self, values):
        def percent(used, total):
            return 100 * used / total if used is not None and total else None

        row = dict(cpu=values.get("cpu"), temp=values.get("temp"),
                   ram=percent(values.get("ram"), values.get("capacity")))
        for key in ("load", "temp", "vram"):
            readings = [percent(d.get("vram"), d.get("capacity")) if key == "vram" else d.get(key)
                        for d in values.get("devices", [])]
            row["gpu_" + key] = max((x for x in readings if x is not None), default=None)
        self.points.append((time.monotonic(), row))

    def report(self):
        end = self.end if self.end is not None else time.monotonic()
        rows = [row for stamp, row in self.points if 0 <= end - stamp < 30]
        return dict(id=self.id, running=self.end is None, count=len(rows),
                    window=min(30, int(end - self.start)), remaining=max(0, int(self.start+self.duration-end)),
                    system=_values(rows, ("cpu", "temp", "ram", "gpu_load", "gpu_temp", "gpu_vram")))


_lock = threading.Lock()
_runs = []
_doctor = None


def handle(data):
    global _doctor
    if (type(data) is not dict or os.getuid() != 1000 or os.geteuid() != 1000 or
            not all(type(v) is str for v in data.values())):
        return dict(_ERROR)
    if data == {"action": "monitor-sample"}:
        try:
            return dict(ok=True, live=_sample())
        except (OSError, ValueError, RuntimeError):
            return dict(_ERROR)
    with _lock:
        if data == {"action": "monitor-doctor-summary"}:
            return dict(ok=True, report=_doctor.report() if _doctor else None)
        if data == {"action": "monitor-doctor-start"}:
            if _doctor:
                return dict(ok=False, error="Beende und lösche zuerst die bisherige Diagnose.")
            _doctor = _Doctor()
            try:
                threading.Thread(target=_doctor.record, name="zocko-doctor", daemon=True).start()
            except RuntimeError:
                _doctor = None
                return dict(_ERROR)
            return dict(ok=True, report=_doctor.report())
        if _doctor and data == {"action": "monitor-doctor-stop", "id": _doctor.id}:
            _doctor.finish()
            return dict(ok=True, report=_doctor.report())
        if _doctor and data == {"action": "monitor-doctor-clear", "id": _doctor.id}:
            _doctor.finish()
            _doctor = None
            return dict(ok=True, report=None)
        if data == {"action": "monitor-summary"}:
            return dict(ok=True, reports=[r.report() for r in _runs])
        if data.get("action") == "monitor-start" and set(data) == {"action", "duration"}:
            if data["duration"] not in ("180", "600"):
                return dict(_ERROR)
            if any(not r.stop.is_set() for r in _runs):
                return dict(ok=False, error="Eine Messung läuft bereits.")
            if len(_runs) >= 2:
                return dict(ok=False, error="Lösche zuerst einen der beiden Berichte.")
            run = _Run(int(data["duration"]))
            _runs.append(run)
            try:
                threading.Thread(target=run.record, name="zocko-monitor", daemon=True).start()
            except RuntimeError:
                _runs.pop()
                return dict(_ERROR)
            return dict(ok=True)
        for run in _runs:
            if data == {"action": "monitor-stop", "id": run.id}:
                run.finish()
                return dict(ok=True)
            if run.end is not None and data == {"action": "monitor-clear", "id": run.id}:
                _runs.remove(run)
                return dict(ok=True)
        return dict(_ERROR)
