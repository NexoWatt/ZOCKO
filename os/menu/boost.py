"""Opt-in CPU policy for focused games on Pi 5 and x86 PCs. V3D is Pi-only.

Only the system daemon writes kernel-enumerated governor files. Never touch the
frequency limits, voltage, clocks, firmware configuration or fan controls.
"""
from pathlib import Path
import os
import re
import threading
import tempfile
import time
import cloud_boost

POLICY = Path("/sys/devices/system/cpu/cpufreq/policy0")
GOV = POLICY / "scaling_governor"
CPUINFO = Path("/proc/cpuinfo")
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


def supported_pc():
    return (os.uname().machine == "x86_64"
            and bool(re.search(r"^vendor_id[ \t]*:[ \t]*(GenuineIntel|AuthenticAMD)$",
                               read(CPUINFO), re.M)))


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


def sample_temperature():
    try:
        value = temperature()
        return value if type(value) in (float, int) and 0 < value < 150 else None
    except (OSError, ValueError):
        return None


def frequency():
    try:
        n = int(read(POLICY / "scaling_cur_freq"))
        return round(n / 1000) if 0 < n <= 10000000 else None
    except ValueError:
        return None


DYNAMIC = ("schedutil", "ondemand")
GOVERNORS = NORMAL | {"performance"}


def cpu_range(policy=None):
    # kHz, as advertised by the active cpufreq policy. A fixed boot, a
    # thermal clamp or an unreadable range is not a scaling opportunity.
    try:
        low, high = (int(read((policy or POLICY) / f"scaling_{key}_freq")) for key in ("min", "max"))
        if 0 < low <= high <= 10_000_000:
            return low, high
    except ValueError:
        pass
    return 0, 0


def adaptive_target():
    low, high = cpu_range()
    if not pi5() or low >= high:
        return ""
    available = read(POLICY / "scaling_available_governors").split()
    if read(GOV) not in GOVERNORS.intersection(available):
        return ""
    # The kernel sees scheduler activity between individual 60 Hz frames.
    # Avoid a userspace load loop or raising minimum frequencies.
    return next((name for name in DYNAMIC if name in available), "")


def game_mode(pc=False):
    try:
        if not ENABLED.is_symlink() and ENABLED.is_file():
            with ENABLED.open("rb") as f:
                # Reject corrupt or truncated markers, never infer maximum
                # performance from an unknown value.
                modes = {b"pc\n": "performance"} if pc else {b"": "performance", b"dynamic\n": "dynamic"}
                return modes.get(f.read(9))
    except OSError:
        pass
    return None


def save_mode(dynamic, pc=False):
    # Older images used a zero-byte file for performance mode. Keep it
    # compatible with the unprivileged helper's file-existence check.
    with tempfile.NamedTemporaryFile(dir=ENABLED.parent, delete=False) as tmp:
        try:
            tmp.write(b"pc\n" if pc else b"dynamic\n" if dynamic else b"")
            tmp.flush()
            os.fsync(tmp.fileno())
            Path(tmp.name).replace(ENABLED)
        finally:
            Path(tmp.name).unlink(missing_ok=True)


def set_policy(value, policy=None):
    if value not in NORMAL | {"performance"}:
        return False
    try:
        governor = (policy or POLICY) / "scaling_governor"
        governor.write_text(value + "\n")
        return read(governor) == value
    except OSError:
        return False


def policies(pc):
    # A policy may cover several CPUs. Select kernel directories, never
    # individual /cpuN/cpufreq symlinks or a name supplied by the launcher.
    if not pc:
        return (POLICY,) if pi5() else ()
    try:
        return tuple(sorted(p for p in POLICY.parent.iterdir()
                            if re.fullmatch(r"policy[0-9]+", p.name)
                            and not p.is_symlink() and p.is_dir()))
    except OSError:
        return ()


def performance_available(policy, current):
    low, high = cpu_range(policy)
    available = read(policy / "scaling_available_governors").split()
    return (0 < low < high and current in GOVERNORS and current in available
            and "performance" in available)


def record(policy, pc):
    return RESTORE.with_name(RESTORE.name + "-" + policy.name) if pc else RESTORE


def pending(pc):
    # Look up PC journals independently of online CPUs. A temporarily
    # unavailable policy must still be restored when it comes back.
    previous = {}
    if pc:
        prefix = RESTORE.name + "-"
        names = (f.name[len(prefix):] for f in RESTORE.parent.glob(prefix + "policy*"))
        saved = (POLICY.parent / n for n in names if re.fullmatch(r"policy[0-9]+", n))
    else:
        saved = (POLICY,)
    for policy in saved:
        fields = read(record(policy, pc)).split()
        if not pc and len(fields) == 1 and fields[0] in NORMAL:
            fields.append("performance")  # recover after an older daemon
        if (len(fields) == 2 and fields[0] in GOVERNORS and
                (fields[1] == "performance" or (not pc and fields[1] in DYNAMIC))):
            previous[policy] = tuple(fields)
    return previous


class Controller:
    def __init__(self, *, fixed=False):
        self.fixed = fixed
        self.lock = threading.Lock()
        self.until = 0
        self.blocked = False
        self.last = ""
        pi = pi5()
        self.pc = not pi and supported_pc()
        self.previous = pending(self.pc) if self.pc or pi else {}
        self.applied = {}
        self.override = False
        mode = game_mode(self.pc) if self.pc or pi else None
        self.enabled = mode is not None
        self.dynamic = mode == "dynamic"
        self.cloud_enabled = self.enabled and not self.pc and cloud_boost.ENABLED.is_file()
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
        try:
            self.recovery = not self.pc and not self.cloud.stop()
        except (OSError, RuntimeError, ValueError):
            # A failed V3D/stream cleanup must not strand the CPU governor.
            self.recovery = True
        self.active = False
        self.applied.clear()
        for policy, (original, target) in tuple(self.previous.items()):
            # Retry a missing or read-only policy without blocking the others.
            # An unrelated external change takes precedence.
            now = read(policy / "scaling_governor")
            if not now or (now == target and not set_policy(original, policy)):
                continue
            try:
                record(policy, self.pc).unlink(missing_ok=True)
            except OSError:
                continue
            del self.previous[policy]
        return not self.previous

    def activate(self, now):
        self.active = True
        self.last = ""
        if self.pc:
            return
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

    def current(self):
        return {p: read(p / "scaling_governor") for p in policies(self.pc)}

    def support(self, current):
        return (not self.fixed and bool(current) and
                all(performance_available(p, gov) for p, gov in current.items()))

    def apply_cpu(self, current, target):
        for policy, governor in current.items():
            if governor == target:
                continue
            # Journal each transition before writing. A failure on a later
            # policy rolls back all earlier changes through restore().
            path = record(policy, self.pc)
            if path.exists():
                return False
            cloud_boost.remember(path, governor + " " + target)
            self.previous[policy] = governor, target
            if read(policy / "scaling_governor") != governor:
                # The kernel state changed before our first write. There is
                # no change to roll back on this policy.
                del self.previous[policy]
                self.override = True
                path.unlink(missing_ok=True)
                return False
            if not set_policy(target, policy):
                return False
        self.applied = dict.fromkeys(current, target)
        return True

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
        if self.previous and not self.active:
            # Never start a new lease on top of a failed rollback.
            if not self.restore():
                self.last = "CPU-Profil wird zurückgesetzt."
                return
        if self.enabled and now < self.until:
            cause = self.check(now, sample_temperature(), 0 if self.pc else flags())
            if not cause:
                current = self.current()
                if self.dynamic:
                    target = "" if self.fixed else adaptive_target()
                else:
                    target = "performance" if self.support(current) else ""
                if any(current.get(p) and current[p] != gov for p, gov in self.applied.items()):
                    self.override = True
                if self.override:
                    cause = "Externes CPU-Profil hat bis zum nächsten Spiel Vorrang."
                elif not target or not current or any(gov not in GOVERNORS for gov in current.values()):
                    cause = "Dynamischer CPU-Takt nicht verfügbar." if self.dynamic else "CPU-Leistungsprofil nicht verfügbar."
                elif self.applied and self.applied != dict.fromkeys(current, target):
                    cause = "CPU-Profil wird neu geprüft."
                elif self.apply_cpu(current, target):
                    return self.activate(now)
                else:
                    cause = "CPU-Leistungsprofil konnte nicht aktiviert werden."
        else:
            self.until = 0
            self.override = False
        if cause:
            self.last = cause
        if not self.restore():
            self.last = "CPU-Profil konnte nicht zurückgesetzt werden. GALAXIO versucht es erneut."

    def tick(self):
        with self.lock:
            try:
                self.update(time.monotonic())
            except Exception:
                self.blocked = True
                self.last = "Messung unterbrochen. Boost pausiert."
                self.restore()

    def loop(self):
        while True:
            # No idle timer while there is neither a lease nor pending work.
            self.event.wait(1.5 if self.until or self.previous or self.recovery else None)
            self.event.clear()
            self.tick()

    def start(self):
        if not self.pc and not pi5():
            return
        self.restore()
        self.worker = threading.Thread(target=self.loop, name="game-boost", daemon=True)
        self.worker.start()

    def handle(self, request):
        with self.lock:
            setting = request.get("action")
            if request == {"action":"boost-stop"}:
                self.override = False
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
                    if now >= self.until:
                        self.override = False
                    first = now >= self.until or pid != self.stream or local != self.local_requested
                    self.local_requested = local
                    self.stream = pid
                    self.until = now + LEASE
                    if first:
                        self.event.set()
                return {"ok": True}
            if request not in ({"action":"boost-status"}, {"action":"boost-on","confirm":"yes"},
                               {"action":"boost-dynamic","confirm":"yes"},
                               {"action":"boost-cloud-on","confirm":"yes"},
                               {"action":"boost-cloud-off","confirm":"yes"},
                               {"action":"boost-off","confirm":"yes"}):
                return {"ok":False, "error":"Unbekannte Boost-Einstellung."}
            if self.pc and setting in ("boost-cloud-on", "boost-cloud-off", "boost-dynamic"):
                return {"ok":False, "error":"Dieses Profil ist nur auf dem Pi 5 verfügbar."}
            temp = sample_temperature() if self.pc or pi5() else None
            available = self.support(self.current()) and (not self.pc or temp is not None)
            adaptive = "" if self.pc or self.fixed else adaptive_target()
            if setting in ("boost-on", "boost-dynamic", "boost-cloud-on"):
                dynamic = setting == "boost-dynamic" or (setting == "boost-cloud-on" and self.dynamic)
                if dynamic and not adaptive:
                    return {"ok":False, "error":"Keine regelbaren CPU-Stufen. Bei Festtakt zuerst mit Werkstakt neu starten."}
                if not dynamic and not available:
                    return {"ok":False, "error":"Kein regelbares CPU-Leistungsprofil oder kein Temperatursensor verfügbar."}
                if self.enabled and dynamic != self.dynamic:
                    if not self.restore() or self.recovery:
                        return {"ok":False, "error":"Laufendes Profil konnte nicht zurückgesetzt werden."}
                if not self.enabled or dynamic != self.dynamic:
                    save_mode(dynamic, self.pc)
                    self.override = False
                    self.dynamic = dynamic
                if setting == "boost-cloud-on":
                    cloud_boost.ENABLED.touch(mode=0o600)
                    self.cloud_enabled = True
                elif not self.enabled and not self.pc:
                    cloud_boost.ENABLED.unlink(missing_ok=True)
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
                self.enabled = self.dynamic = False
                self.local_requested = False
                self.cloud_enabled = False
                self.stream = None
                self.until = 0
                self.last = ""
                self.event.set()
                self.restore()
                ENABLED.unlink(missing_ok=True)
                if not self.pc:
                    cloud_boost.ENABLED.unlink(missing_ok=True)
            if self.recovery:
                message = "Grafik- oder Cloud-Profil konnte nicht zurückgesetzt werden. Starte den Pi neu."
            elif self.previous and not self.active:
                message = "CPU-Profil wird zurückgesetzt. GALAXIO versucht es erneut."
            elif self.pc and temp is None:
                message = "CPU-Temperatur nicht lesbar."
            elif self.dynamic and not adaptive:
                message = "Keine regelbaren CPU-Stufen. Festtakt oder Systemgrenzen prüfen."
            elif not available and not self.dynamic:
                message = "CPU-Boost ist auf diesem Gerät nicht verfügbar."
            elif not self.enabled:
                message = "Aus. Linux regelt die CPU wie bisher."
            elif self.active:
                message = "CPU nach Auslastung." if self.dynamic else "Aktiv. Linux nutzt sein Leistungsprofil."
                if self.local_gpu:
                    changes = []
                    if "autosuspendMs" in self.local_gpu:
                        changes.append("Ruhepause 100 ms")
                    if "pollMs" in self.local_gpu:
                        changes.append("Prüfintervall 16 ms")
                    message += " V3D · " + ", ".join(changes) + "."
            else:
                message = self.check(time.monotonic(), temp, 0 if self.pc else flags()) or self.last or "Spiel erkannt."
                if self.last and time.monotonic() >= self.until:
                    message += " Zuletzt · " + self.last
            low, high = cpu_range() if self.pc or pi5() else (0, 0)
            return dict(ok=True, pc=self.pc, enabled=self.enabled, available=available, active=self.active,
                        dynamic=self.dynamic, canDynamic=bool(adaptive), fixed=self.fixed,
                        minMHz=round(low/1000) or None, maxMHz=round(high/1000) or None,
                        localV3d=dict(self.local_gpu) if self.local_gpu else None,
                        cloud=self.cloud_enabled, cloudActive=self.cloud.pid is not None,
                        lastCloud=self.cloud.last.copy() if self.cloud.last else None,
                        mhz=frequency() if self.pc or pi5() else None, temp=temp, message=message)
