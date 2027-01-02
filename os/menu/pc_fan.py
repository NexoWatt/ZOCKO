"""Optional assistance for one CPU-associated ACPI fan, never raw PWM or EC.

Use the documented Linux thermal cooling device interface. cur_state requests
a state, not a lease. Leave the kernel governor and every trip point intact.
A requested speed can persist until the kernel's next change or a reboot.
"""
from dataclasses import dataclass
import hashlib
import os
from pathlib import Path
import re
import tempfile
import threading

SYS = Path("/sys")
CHOICE = Path("/data/zocko-pc-fan")
WARM, FULL, RELEASE = 60_000, 70_000, 65_000
NO_CONTROL = "Kein eindeutig steuerbarer CPU-Lüfter erkannt. Die Geräteautomatik bleibt zuständig."
ERROR = "Lüfteranforderung nicht bestätigt. Kühlung prüfen."


def read(path):
    try:
        return path.read_text(encoding="ascii").strip()
    except (OSError, UnicodeError):
        return ""


def number(path, limit):
    value = read(path)
    if re.fullmatch(r"[0-9]{1,6}", value) and int(value) <= limit:
        return int(value)


def cpu_temp():
    # Keep millidegrees at the threshold. Neither GPU nor ACPI case temps.
    samples = []
    for zone in (SYS / "class/thermal").glob("thermal_zone[0-9]*"):
        if read(zone / "type") in ("x86_pkg_temp", "cpu-thermal", "cpu_thermal"):
            samples.append(number(zone / "temp", 149999))
    if not any(samples):
        for chip in (SYS / "class/hwmon").glob("hwmon[0-9]*"):
            if read(chip / "name") in ("coretemp", "k10temp"):
                samples.append(number(chip / "temp1_input", 149999))
    return max(filter(None, samples), default=None)


def cpu_rpm():
    # A missing tachometer is different from zero RPM. Ignore unlabeled
    # channels (fan1 may be a GPU fan, a pump or an unused socket).
    labels = [p for p in (SYS / "class/hwmon").glob("hwmon[0-9]*/fan[0-9]*_label")
              if re.fullmatch(r"CPU[ _-]?FAN(?:[ _-]?1)?", read(p), re.I)]
    if len(labels) == 1:
        return number(labels[0].with_name(labels[0].name.replace("_label", "_input")), 65000)


def reported_rpm(fan):
    # Many ACPI devices expose only a cooling state. A single explicit
    # CPU tachometer is useful feedback, never authority to control it.
    if fan:
        rpm = number(fan.firmware / "fan_speed_rpm", 65000)
        if rpm is not None:
            return rpm
    return cpu_rpm()


def cpu_zone(fan):
    bindings = []
    for zone in (SYS / "class/thermal").glob("thermal_zone[0-9]*"):
        active = False
        processor = False
        for link in zone.glob("cdev[0-9]*"):
            if not re.fullmatch(r"cdev[0-9]+", link.name) or not link.is_symlink():
                continue
            trip = number(zone / (link.name + "_trip_point"), 255)
            kind = read(zone / f"trip_point_{trip}_type") if trip is not None else ""
            if link.samefile(fan):
                if not re.fullmatch(r"active[0-9]*", kind):
                    return None
                active = True
            if kind == "passive" and read(link / "type") == "Processor":
                processor = True
        if active:
            name = read(zone / "type")
            if (read(zone / "mode") != "enabled" or
                    not (name in ("cpu-thermal", "cpu_thermal", "x86_pkg_temp")
                         or name == "acpitz" and processor)):
                return None
            bindings.append(zone)
    return bindings[0] if len(bindings) == 1 else None


@dataclass(frozen=True)
class Fan:
    node: Path
    firmware: Path
    zone: Path
    top: int
    warm: int
    identity: str


def detect():
    if os.uname().machine != "x86_64":
        return None
    try:
        devices = [d for d in (SYS / "bus/acpi/devices").iterdir()
                   if re.fullmatch(r"(?:PNP0C0B|INT3404):[0-9A-Fa-f]{2}", d.name)]
        if len(devices) != 1:
            return None
        firmware = devices[0]
        platform = firmware / "physical_node"
        fan = (platform / "thermal_cooling").resolve(strict=True)
        if (not re.fullmatch("cooling_device[0-9]+", fan.name)
                or not (SYS / "class/thermal" / fan.name).samefile(fan)
                or not (fan / "device").samefile(platform)
                or not (platform / "firmware_node").samefile(firmware)
                or not (platform / "driver").samefile(SYS / "bus/platform/drivers/acpi-fan")
                or not read(fan / "type") or (fan / "cur_state").is_symlink()
                or not os.access(fan / "cur_state", os.W_OK)):
            return None
        zone = cpu_zone(fan)
        top = number(fan / "max_state", 100)
        if not zone or not top or number(fan / "cur_state", top) is None:
            return None
        fine = read(firmware / "fine_grain_control")
        # A binary on/off switch is not evidence of a 100% setting.
        if fine == "1" and top >= 2:
            warm = top // 2
        elif fine == "0":
            levels = []
            for i in range(top + 1):
                row = read(firmware / f"state{i}").split(":")
                if len(row) != 5 or not row[0].isdigit() or not row[2].isdigit():
                    return None
                control, rpm = int(row[0]), int(row[2])
                if rpm > 65000 or (levels and (control <= levels[-1][0] or rpm <= levels[-1][1])):
                    return None
                levels.append((control, rpm))
            if levels[-1][0] != 100:
                return None
            warm = next((i for i, (pct, speed) in enumerate(levels)
                         if 35 <= pct <= 55 and speed), 0)
        else:
            return None
        board = [read(SYS / "class/dmi/id" / field)
                 for field in ("sys_vendor", "product_name", "board_name", "bios_version")]
        if not any(s.lower() not in ("", "default string", "to be filled by o.e.m.", "unknown",
                                     "system product name", "not applicable") for s in board[1:3]):
            return None
        identity = hashlib.sha256(repr((board, firmware.name, top, warm, fine)).encode()).hexdigest()
        return Fan(fan, firmware, zone, top, warm, identity)
    except (OSError, ValueError, RuntimeError):
        return None


def early_ok(fan):
    # Only request an intermediate level below every firmware active trip.
    # No intermediate command on an unknown, shared or already hot zone.
    temp = number(fan.zone / "temp", 149999)
    trips = [number(p.with_name(p.name[:-4]+"temp"), 149999)
             for p in fan.zone.glob("trip_point_*_type") if read(p).startswith("active")]
    return bool(temp and trips and all(trips) and temp + 5000 < min(trips))


def raise_fan(fan, full):
    target = fan.top if full else fan.warm
    if not target or (not full and not early_ok(fan)):
        return False
    path = fan.node / "cur_state"
    # Pin the kernel attribute before the last check. Never direct a command
    # to a re-used cooling_device index, accept a client path or request zero.
    fd = os.open(path, os.O_WRONLY | os.O_NOFOLLOW)
    try:
        if detect() != fan:
            raise OSError("Cooling device changed")
        temp = cpu_temp()
        if temp is None or temp <= RELEASE and full:
            return False
        if not full and (not WARM <= temp < FULL or not early_ok(fan)):
            return False
        now = number(path, fan.top)
        if now is None or not os.path.samestat(os.fstat(fd), path.stat()):
            raise OSError("Fan state changed")
        if now >= target:
            return False
        payload = f"{target}\n".encode()
        if os.write(fd, payload) != len(payload):
            raise OSError("Short write")
        return True
    finally:
        os.close(fd)


class Controller:
    def __init__(self):
        self.lock = threading.Lock()
        self.wake = threading.Event()
        self.enabled = ""
        self.hot = False
        self.last = 0
        self.stopped = 0
        self.message = ""
        self.worker = None

    def start(self):
        if os.uname().machine != "x86_64":
            return
        saved = "" if CHOICE.is_symlink() else read(CHOICE)
        if re.fullmatch("[a-f0-9]{64}", saved):
            self.enabled = saved
            self.ensure_worker()

    def ensure_worker(self):
        if not self.worker or not self.worker.is_alive():
            thread = threading.Thread(target=self.loop, name="zocko-cpu-fan", daemon=True)
            thread.start()
            self.worker = thread
        self.wake.set()

    def tick(self):
        fan, temp = detect(), cpu_temp()
        if not fan or self.enabled != fan.identity or temp is None:
            self.stopped = 0
            self.message = "Kühlung nicht steuerbar. Geräteautomatik prüfen."
            return
        if temp >= FULL:
            self.hot = True
        elif temp <= RELEASE:
            self.hot = False
        target = fan.top if self.hot else fan.warm if temp >= WARM else 0
        current = number(fan.node / "cur_state", fan.top)
        if current is None:
            self.message = ERROR
            return
        if target and current < target:
            if self.last == target:
                self.message = "Geräteautomatik hat Vorrang. Kühlung prüfen."
                return
            if raise_fan(fan, self.hot):
                self.last = target
                current = number(fan.node / "cur_state", fan.top)
                if current is None or current < target:
                    self.message = ERROR
                    return
        if not target or target < self.last:
            self.last = 0
        rpm = reported_rpm(fan) if current == fan.top else None
        if current == fan.top and rpm == 0:
            self.stopped += 1
        else:
            self.stopped = 0
        if self.stopped >= 3:
            self.message = "0 U/min trotz höchster Stufe. Spiel beenden und Kühlung prüfen."
        elif self.stopped:
            self.message = "Höchste Stufe angefordert. Warte auf die Drehzahl."
        elif current == fan.top and rpm is None:
            self.message = "Höchste Lüfterstufe gemeldet. Drehzahl nicht messbar."
        elif current == fan.top:
            self.message = "Höchste Lüfterstufe gemeldet."
        elif target and current >= target:
            self.message = "Erhöhte Kühlstufe erreicht."
        else:
            self.message = "Geräteautomatik. Ab 70 °C fordert GALAXIO die höchste Stufe an."

    def loop(self):
        while True:
            self.wake.wait(1 if self.enabled else None)
            self.wake.clear()
            with self.lock:
                if self.enabled:
                    try:
                        self.tick()
                    except (OSError, RuntimeError, ValueError):
                        self.message = ERROR

    def handle(self, request):
        if (os.uname().machine != "x86_64" or request not in (
                {"action":"fan-status"}, {"action":"fan-on","confirm":"yes"},
                {"action":"fan-off","confirm":"yes"})):
            return {"ok":False}
        with self.lock:
            fan, temp = detect(), cpu_temp()
            rpm = reported_rpm(fan)
            available = bool(fan and temp is not None and
                             (not self.enabled or self.enabled == fan.identity))
            if request["action"] == "fan-on":
                if not available or self.enabled:
                    return {"ok":False, "error":NO_CONTROL}
                self.ensure_worker()
                with tempfile.NamedTemporaryFile(dir=CHOICE.parent, mode="w", delete=False) as f:
                    f.write(fan.identity+"\n")
                try:
                    os.replace(f.name, CHOICE)
                finally:
                    Path(f.name).unlink(missing_ok=True)
                self.enabled = fan.identity
                self.wake.set()
            elif request["action"] == "fan-off":
                CHOICE.unlink(missing_ok=True)
                self.enabled = ""
                self.hot = False
                self.last = 0
                self.stopped = 0
                self.message = ""
            message = self.message or "Geräteautomatik."
            if not available:
                message = NO_CONTROL
            elif not self.enabled:
                message = ("Ab 60 °C eine Zwischenstufe bei passender Automatik. " if fan.warm else "") + \
                          "Ab 70 °C höchste Stufe anfordern."
            if (not self.enabled or not available) and rpm == 0 and temp is not None and temp >= FULL:
                message = "CPU ab 70 °C und 0 U/min gemeldet. Spiel beenden und Kühlung prüfen."
            return dict(ok=True, enabled=bool(self.enabled), available=available,
                        temp=temp/1000 if temp is not None else None, rpm=rpm, message=message)
