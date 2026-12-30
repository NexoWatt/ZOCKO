"""Opt-in stock CPU and V3D response policy while a game has focus on Pi 5.

Only the system daemon writes the fixed governor file. Never touch the
frequency limits, voltage, clocks, firmware configuration or fan controls.
"""
from pathlib import Path
import contextlib
import re
import threading
import time
import cloud_boost

POLICY = Path("/sys/devices/system/cpu/cpufreq/policy0")
GOV = POLICY / "scaling_governor"
DT = Path("/proc/device-tree/compatible")
ENABLED = Path("/data/zocko-game-boost")
RESTORE = Path("/run/zocko-previous-governor")
NORMAL = {"schedutil", "ondemand", "conservative", "powersave"}
LEASE = 9
HOT, COOL = 75, 67


def read(path):
    try:
        return path.read_text().strip()
    except (OSError, UnicodeError):
        return ""


def pi5():
    return "raspberrypi,5-model-b" in read(DT).split("\0")


def flags():
    # GET_THROTTLED, read only. The upper, historical flags do not say
    # whether the board is currently throttling. Never clear those flags.
    import android_boot
    try:
        return android_boot.property_call(0x00030046) & 15
    except android_boot.Unavailable:
        return None


def temperature():
    import hardware
    return hardware._temperature()


def frequency():
    try:
        n = int(read(POLICY / "scaling_cur_freq"))
        return round(n / 1000) if 0 < n <= 10000000 else None
    except ValueError:
        return None


def set_policy(value):
    if value not in NORMAL | {"performance"}:
        return False
    try:
        GOV.write_text(value + "\n")
        return read(GOV) == value
    except OSError:
        return False


class Controller:
    def __init__(self):
        self.lock = threading.Lock()
        self.until = 0
        self.blocked = False
        self.last = ""
        self.previous = read(RESTORE)
        if self.previous not in NORMAL:
            self.previous = ""
        self.enabled = pi5() and ENABLED.is_file()
        self.cloud_enabled = self.enabled and cloud_boost.ENABLED.is_file()
        self.cloud = cloud_boost.Cloud()
        self.stream = None
        self.local_requested = False
        self.local_gpu = None
        self.recovery = False
        self.active = False
        self.worker = None
        self.event = threading.Event()

    def restore(self):
        self.local_gpu = None
        self.recovery = not self.cloud.stop()
        self.active = False
        if self.previous:
            # Respect a policy changed by another system component.
            now = read(GOV)
            if not now or (now == "performance" and not set_policy(self.previous)):
                return False
            self.previous = ""
            with contextlib.suppress(OSError):
                RESTORE.unlink(missing_ok=True)
        return True

    def activate(self, now):
        self.active = True
        self.last = ""
        if not self.local_requested:
            # Cloud.apply always stops pending V3D work before taking ownership.
            self.local_gpu = None
            self.recovery = not self.cloud.apply(self.stream if self.cloud_enabled else None, now)
            return
        if self.local_gpu is not None:
            return  # at most one attempt per focus period, leave external changes alone
        from_stream = self.cloud.pid is not None
        self.recovery = not self.cloud.stop()
        if self.recovery or from_stream:
            # Drain the previous stream before a fresh local tick with new sensor data.
            return
        device = cloud_boost.v3d_device()
        self.local_gpu = {}
        if device is None:
            return
        # Both focus types use the very same boot-local recovery records. Set
        # pending BEFORE either change so even partial failures are reversible.
        self.cloud.pending = True
        try:
            if cloud_boost.gpu_delay(device):
                self.local_gpu["autosuspendMs"] = 100
            interval = cloud_boost.cloud_gpu.enable(device)
            if interval is not None:
                self.local_gpu["pollMs"] = interval
        except OSError:
            self.local_gpu = None
            self.recovery = not self.cloud.stop()

    def support(self):
        return (pi5() and read(GOV) in NORMAL | {"performance"}
                and "performance" in read(POLICY / "scaling_available_governors").split())

    def check(self, now, temp, state):
        if temp is None or temp >= HOT or state is None or state:
            self.blocked = True
        elif temp <= COOL:
            self.blocked = False
        if temp is None:
            return "CPU-Temperatur nicht lesbar."
        if state is None:
            return "Versorgungszustand nicht lesbar."
        if state & 1:
            return "Unterspannung. Prüfe Netzteil und USB-C-Kabel."
        if state & 14:
            return "Der Pi begrenzt die Leistung. Prüfe Kühlung und Stromversorgung."
        if self.blocked:
            return "Temperaturpause. Bis auf 67 °C abkühlen lassen."
        if self.until <= now:
            return "Bereit. Der Boost startet mit einem unterstützten Spiel."
        return ""

    def update(self, now):
        cause = ""
        if self.enabled and now < self.until:
            cause = self.check(now, temperature(), flags())
            if not cause and not self.support():
                cause = "CPU-Leistungsprofil nicht verfügbar."
            elif not cause:
                current = read(GOV)
                if self.previous and current != "performance":
                    self.until = 0
                    cause = "Leistungsprofil wurde extern geändert."
                elif current == "performance":
                    return self.activate(now)
                elif current in NORMAL:
                    # Root-owned tmpfs survives a system-daemon restart.
                    RESTORE.write_text(current)
                    self.previous = current
                    if set_policy("performance"):
                        return self.activate(now)
                    cause = "Leistungsprofil konnte nicht aktiviert werden."
        if cause:
            self.last = cause
        if not self.restore():
            self.last = "CPU-Profil konnte nicht zurückgesetzt werden. Starte den Pi neu."

    def tick(self):
        with self.lock:
            try:
                self.update(time.monotonic())
            except Exception:
                self.last = "Messung unterbrochen. Boost pausiert."
                self.restore()

    def loop(self):
        while True:
            self.event.wait(1.5)
            self.event.clear()
            self.tick()

    def start(self):
        if not pi5():
            return
        self.restore()
        self.worker = threading.Thread(target=self.loop, name="game-boost", daemon=True)
        self.worker.start()

    def handle(self, request):
        with self.lock:
            setting = request.get("action")
            if request == {"action":"boost-stop"}:
                self.local_requested = False
                self.stream = None
                self.until = 0
                self.event.set()
                return {"ok": True}
            local = request == {"action": "boost-play"}
            if local or request == {"action": "boost-play", "scope": "cpu"} or setting == "boost-stream":
                pid = None
                if setting == "boost-stream":
                    if (set(request) != {"action","pid","at"} or
                            not re.fullmatch(r"[1-9][0-9]{0,6}", request["pid"]) or
                            not 1 < int(request["pid"]) <= 4194304 or
                            not re.fullmatch(r"[1-9][0-9]{0,18}", request["at"]) or
                            not 0 <= time.monotonic_ns() - int(request["at"]) <= 3_000_000_000):
                        return {"ok": False}
                    pid = int(request["pid"])
                if self.enabled:
                    now = time.monotonic()
                    first = now >= self.until or pid != self.stream or local != self.local_requested
                    self.local_requested = local
                    self.stream = pid
                    self.until = now + LEASE
                    if first:
                        self.event.set()
                return {"ok": True}
            if request not in ({"action":"boost-status"}, {"action":"boost-on","confirm":"yes"},
                               {"action":"boost-cloud-on","confirm":"yes"},
                               {"action":"boost-cloud-off","confirm":"yes"},
                               {"action":"boost-off","confirm":"yes"}):
                return {"ok":False, "error":"Unbekannte Boost-Einstellung."}
            available = self.support()
            if setting in ("boost-on", "boost-cloud-on"):
                if not available:
                    return {"ok":False, "error":"Dieses Gerät bietet keinen Pi-5-Boost."}
                # A boolean, root-owned marker only. No user-provided filenames.
                if setting == "boost-cloud-on":
                    cloud_boost.ENABLED.touch(mode=0o600)
                    self.cloud_enabled = True
                elif not self.enabled:
                    cloud_boost.ENABLED.unlink(missing_ok=True)
                ENABLED.touch(mode=0o600)
                self.enabled = True
                self.last = ""
                self.event.set()
            elif setting == "boost-cloud-off":
                cloud_boost.ENABLED.unlink(missing_ok=True)
                self.cloud_enabled = False
                if self.local_gpu is None:
                    self.recovery = not self.cloud.stop()
                self.event.set()
            elif setting == "boost-off":
                self.enabled = False
                self.local_requested = False
                self.cloud_enabled = False
                self.stream = None
                self.until = 0
                self.last = ""
                self.event.set()
                self.restore()
                ENABLED.unlink(missing_ok=True)
                cloud_boost.ENABLED.unlink(missing_ok=True)
            temp = temperature() if pi5() else None
            if self.recovery:
                message = "Grafik- oder Cloud-Profil konnte nicht zurückgesetzt werden. Starte den Pi neu."
            elif self.previous and not self.enabled:
                message = "Das CPU-Profil wird zurückgesetzt. Falls das fehlschlägt, starte den Pi neu."
            elif not available:
                message = "CPU-Boost ist auf diesem Gerät nicht verfügbar."
            elif not self.enabled:
                message = "Aus. Der Pi regelt die CPU wie bisher."
            elif self.active:
                message = "Aktiv. Der Pi nutzt sein Leistungsprofil."
                if self.local_gpu:
                    changes = []
                    if "autosuspendMs" in self.local_gpu:
                        changes.append("Ruhepause 100 ms")
                    if "pollMs" in self.local_gpu:
                        changes.append("Prüfintervall 16 ms")
                    message += " V3D · " + ", ".join(changes) + "."
            else:
                message = self.check(time.monotonic(), temp, flags()) or self.last or "Spiel erkannt."
                if self.last and time.monotonic() >= self.until:
                    message += " Zuletzt · " + self.last
            return dict(ok=True, enabled=self.enabled, available=available, active=self.active,
                        localV3d=dict(self.local_gpu) if self.local_gpu else None,
                        cloud=self.cloud_enabled, cloudActive=self.cloud.pid is not None,
                        lastCloud=self.cloud.last.copy() if self.cloud.last else None,
                        mhz=frequency() if pi5() else None, temp=temp, message=message)
