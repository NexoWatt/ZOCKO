"""Pi 5 sensor readings and opt-in, bounded Linux performance profiles.

No external executables. No firmware writes. Call update(pi.sample()) every
second in the supervisor and close() in its finally block. The supervisor must
use its *own* Pi('/'), never data, root paths or code supplied by a game.
An enabled successor recovers an interrupted session from boot-local /run.
"""
from __future__ import annotations

import fcntl
import json
import os
from pathlib import Path
import socket
import stat
import struct
import tempfile
import time

_CPU = "sys/devices/system/cpu/cpufreq/policy0"
_FLAGS, _CLOCK = 0x30046, 0x30047
_SOCKET = "/run/zocko-os.sock"
_SENSORS = "/run/zocko-sensors.sock"
_HOT, _COOL = 75, 67
# No userspace/custom governors, unknown settings or paths in the journal.
_RULES = {
    "CPU": ({"ondemand", "schedutil", "powersave", "conservative"}, "performance"),
    "V3D": ({"simple_ondemand"}, "performance"),
    "V3D-PM": ({"50"}, "100"),
}


def _read(path):
    try:
        return path.read_text(encoding="ascii").strip("\0\r\n\t ")
    except (OSError, UnicodeError):
        return ""


def _number(text, low, high):
    if text.isascii() and text.isdecimal() and len(text) <= 16:
        n = int(text)
        if low <= n <= high:
            return n
    return None


def _service(action):
    """No client-supplied paths, tags or values. Do not retain old readings."""
    if action not in ("oc-status", "oc-sample"):
        return {}
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as channel:
            channel.settimeout(0.10 if action == "oc-sample" else 0.5)
            if action == "oc-sample":
                try:
                    channel.connect(_SENSORS)
                except FileNotFoundError:
                    # Older kiosks serve the same fixed query on the OS
                    # socket. Never bypass a rejected sensor connection.
                    channel.connect(_SOCKET)
            else:
                channel.connect(_SOCKET)
            peer = channel.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12)
            if struct.unpack("3i", peer)[1] != 0:
                return {}
            channel.sendall(json.dumps({"action": action}).encode("ascii"))
            try:
                packet = channel.recv(1025)
            except TimeoutError:
                # The serial OS service may still be answering a previous
                # client. Allow one more 100 ms window for this very reply.
                # Never resend, use a cached sample or retry a warning.
                if action != "oc-sample":
                    return {}
                packet = channel.recv(1025)
        if len(packet) <= 1024:
            reply = json.loads(packet)
            if isinstance(reply, dict) and reply.get("ok") is True:
                return reply
    except (OSError, ValueError, RecursionError, struct.error):
        pass
    return {}


def _mhz(value, upper):
    return round(value, 1) if type(value) in (float, int) and 1 <= value <= upper else None


def _firmware(tag, clock_id=5):
    # AArch64 mailbox _IOWR(100, 0, char *). GET_THROTTLED request has
    # zero arguments, so historical bits are never acknowledged or cleared.
    if tag not in (_FLAGS, _CLOCK) or clock_id not in (3, 5):
        return None
    clock = tag == _CLOCK
    args = (clock_id, 0) if clock else (0,)  # ID 3 ARM, ID 5 V3D
    length = 4 * len(args)
    size = 24 + length
    fmt = "<8I" if clock else "<7I"
    buf = struct.pack(fmt, size, 0, tag, length, 4 if clock else 0, *args, 0)
    try:
        fd = os.open("/dev/vcio", os.O_RDONLY | os.O_NOFOLLOW)
        try:
            if not stat.S_ISCHR(os.fstat(fd).st_mode):
                return None
            answer = struct.unpack(fmt, fcntl.ioctl(fd, 0xC0086400, buf))
        finally:
            os.close(fd)
    except (OSError, struct.error):
        return None
    if (answer[:5] != (size, 0x80000000, tag, length, 0x80000000 | length)
            or answer[-1] != 0 or (clock and answer[5] != clock_id)):
        return None
    return answer[-2]


def _v3d(sysclass, devfreq=False):
    """Match the bound driver instead of a guessed card/render number."""
    nodes = sysclass.glob("devfreq/*" if devfreq else "drm/renderD[0-9]*")
    matches = []
    for node in nodes:
        device = node / "device"
        try:
            driver = (device / "driver").readlink().name
        except OSError:
            driver = "v3d" if "DRIVER=v3d" in _read(device / "uevent").splitlines() else ""
        if driver == "v3d":
            matches.append(node)
    return matches[0] if len(matches) == 1 else None


def cpu_ticks():
    # Aggregate over all CPUs. guest and guest_nice are already included in
    # user/nice by Linux. Do not count iowait as CPU execution.
    try:
        with open("/proc/stat", "rb") as f:
            fields = f.readline(512).split()
        if len(fields) >= 9 and fields[0] == b"cpu":
            ticks = tuple(int(x) for x in fields[1:9])
            if min(ticks) >= 0:
                return ticks
    except (OSError, ValueError):
        pass
    return None


def cpu_usage(start, end):
    if start is None or end is None:
        return None
    diff = [new - old for old, new in zip(start, end)]
    total = sum(diff)
    if min(diff) < 0 or not total:
        return None
    return round(100 * (total - diff[3] - diff[4]) / total, 1)


def render_usage(start, end):
    # Queues overlap. Summing bin, render, TFU etc. can exceed 100%.
    if not start or not end or start[0] != end[0] or end[2] < start[2]:
        return None
    elapsed = end[1] - start[1]
    busy = end[3] - start[3]
    if elapsed <= 0 or not 0 <= busy <= elapsed:
        return None
    return round(100 * busy / elapsed, 1)


class Pi:
    """Read-only. Non-default root is for local fixtures, never firmware."""
    def __init__(self, root=Path("/")):
        self.root = Path(root).resolve()
        self.sysclass = self.root / "sys/class"
        self.cpu = self.root / _CPU
        self.dt = self.root / "proc/device-tree"
        if not (self.dt / "compatible").is_file():
            self.dt = self.root / "sys/firmware/devicetree/base"
        self.pi5 = "raspberrypi,5-model-b" in _read(self.dt / "compatible").split("\0")
        self.model = _read(self.dt / "model") or ("Raspberry Pi 5 Model B" if self.pi5 else "Unbekannt")
        self._zocko = (self.pi5 and self.root == Path("/") and os.getuid() == os.geteuid() == 1000
                       and Path("/etc/zocko-id").is_file())
        self._last = None

    def boot_profile(self):
        """One check at start. The service validates the boot slot and trial."""
        profile = _service("oc-status").get("bootProfile") if self._zocko else None
        return profile if profile in ("werk", "cpu2800-v3d1050", "fixed2800-v3d1050") else "unbekannt"

    def render_ticks(self):
        """One device-wide V3D render-queue snapshot in kernel nanoseconds."""
        node = _v3d(self.sysclass) if self.pi5 else None
        if not node:
            return None
        lines = _read(node / "device/gpu_stats").splitlines()
        if not lines or lines[0].split() != ["queue", "timestamp", "jobs", "runtime"]:
            return None
        matches = [line.split() for line in lines[1:] if line.split()[:1] == ["render"]]
        if len(matches) != 1 or len(matches[0]) != 4:
            return None
        values = matches[0][1:]
        if not all(s.isascii() and s.isdecimal() and len(s) <= 20 for s in values):
            return None
        timestamp, jobs, runtime = map(int, values)
        if not (0 <= runtime <= timestamp < 2**64 and jobs < 2**64):
            return None
        return node.name, timestamp, jobs, runtime

    def _property(self, tag):
        return _firmware(tag) if self.pi5 and self.root == Path("/") else None

    def _sensors(self):
        temps, fans = [], []
        for zone in self.sysclass.glob("thermal/thermal_zone[0-9]*"):
            if _read(zone / "type") in ("cpu-thermal", "cpu_thermal", "x86_pkg_temp"):
                temps.append(_number(_read(zone / "temp"), 1, 150000))
        for chip in self.sysclass.glob("hwmon/hwmon[0-9]*"):
            name = _read(chip / "name")
            if name in ("cpu_thermal", "cpu-thermal", "k10temp", "coretemp"):
                temps.append(_number(_read(chip / "temp1_input"), 1, 150000))
            elif name in ("pwmfan", "pwm_fan", "cooling_fan"):
                fans.append(_number(_read(chip / "fan1_input"), 0, 100000))
        temp = max((x for x in temps if x is not None), default=None)
        return (None if temp is None else temp / 1000), (fans[0] if len(fans) == 1 else None)

    def sample(self):
        start = time.monotonic_ns()
        mem = {}
        for line in _read(self.root / "proc/meminfo").splitlines():
            fields = line.split()
            if len(fields) == 3 and fields[0] in ("MemTotal:", "MemAvailable:") and fields[2] == "kB":
                mem[fields[0]] = _number(fields[1], 0, 10**14)
        total, free = mem.get("MemTotal:"), mem.get("MemAvailable:")
        temp, rpm = self._sensors()
        cpu = _number(_read(self.cpu / "scaling_cur_freq"), 1, 10_000_000)
        sample = _service("oc-sample") if self._zocko else {}
        remote_temp = sample.get("tempC")
        if type(remote_temp) in (int, float) and 0 < remote_temp <= 150:
            temp = max(temp or 0, remote_temp)
        flags = sample.get("throttled")
        if type(flags) is not int or not 0 <= flags <= 0xffffffff:
            flags = self._property(_FLAGS)
        measured = _mhz(sample.get("cpuNowMHz"), 4000)
        arm_source = "system" if measured else None
        if measured is None and self.pi5 and self.root == Path("/"):
            arm = _number(str(_firmware(_CLOCK, 3)), 1_000_000, 4_000_000_000)
            if arm:
                measured, arm_source = round(arm / 1e6, 1), "firmware"
        dev = _v3d(self.sysclass, True) if self.pi5 else None
        v3d = _mhz(sample.get("v3dNowMHz"), 2000)
        source = "system" if v3d else None
        if v3d is None:
            hz = _number(str(self._property(_CLOCK)), 1_000_000, 2_000_000_000)
            if hz:
                v3d, source = round(hz / 1e6, 1), "firmware"
        if v3d is None and dev:
            hz = _number(_read(dev / "cur_freq"), 1_000_000, 2_000_000_000)
            if hz:
                v3d, source = round(hz / 1e6, 1), "devfreq"
        self._last = dict(
            model=self.model, pi5=self.pi5, sample_ns=start, temp_c=temp, fan_rpm=rpm,
            cpu_mhz=round(cpu / 1000, 1) if cpu else None,
            arm_measured_mhz=measured, arm_source=arm_source,
            cpu_governor=_read(self.cpu / "scaling_governor") or None,
            v3d_mhz=v3d, v3d_source=source,
            v3d_governor=(_read(dev / "governor") or None) if dev else None,
            throttled=flags,
            sensor_reply=bool(sample) if self._zocko else None,
            total_mib=total // 1024 if total else None,
            available_mib=free // 1024 if total and free is not None and free <= total else None,
        )
        return self._last.copy()


def _write(path, inode, value):
    """One sysfs write without file creation, then verify the applied value."""
    fd = os.open(path, os.O_WRONLY | os.O_NOFOLLOW | os.O_TRUNC)
    try:
        if os.fstat(fd).st_ino != inode:
            raise OSError("Sysfs-Knoten wurde ersetzt.")
        data = (value + "\n").encode("ascii")
        if os.write(fd, data) != len(data):
            raise OSError("Unvollständige Einstellung.")
    finally:
        os.close(fd)
    if _read(path) != value:
        raise OSError("Einstellung abgelehnt.")


class Boost:
    """One owner per boot. An external change wins until this session ends."""
    def __init__(self, pi, enabled=False):
        self.pi = pi
        self.enabled = enabled is True
        self.directory = pi.root / "run/zge-graphics"
        self.journal = self.directory / "previous.json"
        self.lock = None
        self.previous = {}
        self.blocked = self.closed = self.conflict = False
        self.status = "Nur Messung"

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def _paths(self):
        result = {"CPU": self.pi.cpu / "scaling_governor"}
        dev = _v3d(self.pi.sysclass, True)
        if dev:
            result["V3D"] = dev / "governor"
        drm = _v3d(self.pi.sysclass)
        if drm:
            result["V3D-PM"] = drm / "device/power/autosuspend_delay_ms"
        return {key: path for key, path in result.items()
                if not path.is_symlink() and path.resolve().is_relative_to(self.pi.root / "sys")}

    def _acquire(self):
        # /run must be trusted, boot-local storage. Never accept user paths.
        if self.directory.parent.resolve() != self.directory.parent:
            raise OSError("Ungültiges Laufzeitverzeichnis.")
        self.directory.mkdir(mode=0o700, exist_ok=True)
        mode = self.directory.lstat()
        if (mode.st_uid != os.geteuid() or not stat.S_ISDIR(mode.st_mode)
                or mode.st_mode & 0o077):
            raise OSError("Ungeeignetes Laufzeitverzeichnis.")
        fd = os.open(self.directory, os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            if self.journal.is_symlink():
                raise OSError("Ungültige Rücksicherung.")
            if self.journal.exists():
                saved = json.loads(self.journal.read_text(encoding="ascii"))
                if not isinstance(saved, dict) or not all(
                    k in _RULES and isinstance(v, list) and len(v) == 2 and
                    type(v[0]) is int and v[0] > 0 and isinstance(v[1], str)
                    and v[1] in _RULES[k][0] for k, v in saved.items()
                ):
                    raise OSError("Ungültige Rücksicherung.")
                self.previous = saved
            self.lock = fd
        except BaseException:
            os.close(fd)
            raise
        self._restore()

    def _save(self):
        if not self.previous:
            self.journal.unlink(missing_ok=True)
            return
        with tempfile.NamedTemporaryFile(mode="w", dir=self.directory, delete=False) as tmp:
            json.dump(self.previous, tmp)
        os.replace(tmp.name, self.journal)

    def _restore(self):
        if self.lock is None or not self.previous:
            return
        paths = self._paths()
        for key, (inode, old) in list(self.previous.items()):
            path = paths.get(key)
            if path is None:
                continue
            try:
                if path.stat().st_ino == inode:
                    current = _read(path)
                    if not current:
                        continue
                    if current == _RULES[key][1]:
                        _write(path, inode, old)
                del self.previous[key]
            except OSError:
                continue
        self._save()
        if self.previous:
            raise OSError("Rücknahme ausstehend.")

    def _pause(self, reason):
        try:
            self._restore()
        except (OSError, RuntimeError):
            self.conflict = True
            return "Rücknahme ausstehend. Einstellungen prüfen oder Pi neu starten."
        return reason

    def _guard(self, sample):
        if (not self.pi._last or not isinstance(sample, dict)
                or sample != self.pi._last
                or not 0 <= time.monotonic_ns() - self.pi._last["sample_ns"] <= 3_000_000_000):
            self.blocked = True
            return "Pause · Messung fehlt oder ist veraltet"
        temp, flags = self.pi._last["temp_c"], self.pi._last["throttled"]
        if temp is None or flags is None or temp >= _HOT or flags & 0xFFFF:
            self.blocked = True
            if flags is not None and flags & 1:
                return "Pause · Unterspannung"
            if flags is not None and flags & 0xFFFF:
                return "Pause · Leistung begrenzt"
            if temp is None or flags is None:
                return "Pause · Temperatur oder Versorgungszustand fehlt"
        elif temp <= _COOL:
            self.blocked = False
        return "Temperaturpause bis 67 °C" if self.blocked else ""

    def _apply(self):
        paths = self._paths()
        for key, (inode, _) in self.previous.items():
            path = paths.get(key)
            if path is None or path.stat().st_ino != inode or _read(path) != _RULES[key][1]:
                self.conflict = True
                return self._pause("Pause · Profil extern geändert")
        for key, path in paths.items():
            if key in self.previous or (key == "V3D-PM" and "V3D" in paths):
                continue
            allowed, target = _RULES[key]
            old = _read(path)
            if old not in allowed:
                continue
            if key == "V3D-PM":
                if (_read(path.parent / "control") != "auto" or
                        _read(path.parent / "runtime_status") not in {"active", "suspended"}):
                    continue
            else:
                options = "scaling_available_governors" if key == "CPU" else "available_governors"
                available = _read(path.parent / options).split()
                if target not in available or old not in available:
                    continue
            inode = path.stat().st_ino
            self.previous[key] = [inode, old]
            self._save()
            if _read(path) != old:
                del self.previous[key]
                self._save()
                self.conflict = True
                return self._pause("Pause · Profil extern geändert")
            _write(path, inode, target)
        if not self.previous:
            return "Bestehende Einstellungen unverändert"
        return "Aktiv · " + " + ".join(self.previous)

    def update(self, sample):
        if self.closed or not self.enabled or not self.pi.pi5:
            return self.status
        try:
            if self.lock is None:
                self._acquire()
            reason = self._guard(sample)
            if self.conflict:
                reason = "Pause · Systemprofil hat Vorrang"
            elif any((self.pi.root / name).exists() for name in (
                "data/zocko-game-boost", "run/zocko-previous-governor",
                "run/zocko-v3d-delay", "run/zocko-v3d-poll"
            )):
                reason = "ZOCKO verwaltet den Boost"
            self.status = self._pause(reason) if reason else self._apply()
        except (OSError, ValueError, RuntimeError):
            self.conflict = True
            self.status = self._pause("Nur Messung · Profil gesperrt oder nicht verfügbar")
        return self.status

    def close(self):
        if not self.closed:
            self.status = self._pause("Beendet")
            if self.lock is not None:
                os.close(self.lock)
                self.lock = None
            self.closed = True
        return self.status
