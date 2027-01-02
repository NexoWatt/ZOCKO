"""Read-only hardware diagnostics for the unprivileged kiosk.

The frequent performance sample reads kernel counters only. Graphics commands
run on demand in the same X11 session as the games. Keep device names, never
the probe logs, UUIDs, serial numbers or the launcher's environment.
"""
import os
from pathlib import Path
import re
import subprocess
import threading
import time

import device_profile

PROC = Path("/proc")
SYS = Path("/sys")
RENDER = Path("/dev/dri")
SOFTWARE = re.compile(r"llvmpipe|softpipe|swrast|lavapipe|swiftshader|software rasterizer", re.I)


def _read(path):
    try:
        return path.read_text().strip().rstrip("\x00")
    except (OSError, UnicodeError):
        return ""


def _cpu_model(model):
    for line in _read(PROC / "cpuinfo").splitlines():
        key, _, value = line.partition(":")
        if key.strip() == "model name" and value.strip():
            return value.strip()[:96]
    # Linux arm64 often reports only the numeric CPU implementer and part.
    if model.startswith("Raspberry Pi 5"):
        return "Arm Cortex-A76"


def _intel_model(cpu):
    return bool(re.search(
        r"\bIntel(?:\(R\)|®)?\s+Celeron(?:\(R\)|®)?\s+(?:CPU\s+)?"
        r"(?:J3355|J3455|N3350|N3450|J4005|J4105|J4115|J4125|N4000|N4020|N4100|N4120)\b",
        cpu or "", re.I))


def intel_compact():
    """Only known low-power Apollo/Gemini Lake Celerons. No GL probe at boot."""
    return os.uname().machine == "x86_64" and _intel_model(_cpu_model(""))


def _render_nodes():
    try:
        return [n for n in (SYS / "class/drm").glob("renderD*")
                if re.fullmatch(r"renderD[0-9]+", n.name)]
    except OSError:
        return []


def pc_adapter(nodes=None):
    """One accessible render node with a matching PCI vendor and kernel driver."""
    if os.uname().machine != "x86_64":
        return None, None
    nodes = _render_nodes() if nodes is None else nodes
    if len(nodes) == 1:
        device = nodes[0] / "device"
        node = RENDER / nodes[0].name
        drivers = {"0x8086": ("i915", "xe"), "0x1002": ("amdgpu",)}
        lines = _read(device / "uevent").splitlines()
        for drv in drivers.get(_read(device / "vendor"), ()):
            if "DRIVER=" + drv in lines and node.is_char_device() and os.access(node, os.R_OK | os.W_OK):
                return drv, node
    return None, None


def intel_render():
    if intel_compact():
        driver, node = pc_adapter()
        return node if driver == "i915" else None


def compact_adapter():
    """Cheap at app discovery and stream launch. No GL probe or device inventory."""
    driver, node = pc_adapter()
    if driver and device_profile.pc_compact(driver, _memory()[0], os.cpu_count()):
        return driver, node
    return None, None


def local_limit():
    """Automatic ceiling for verified, demanding studio games only."""
    total, free = _memory()
    temp = _temperature()
    if device_profile.pressure(dict(cpuTemp=temp, ramAvailable=free)):
        return 30
    if os.uname().machine == "aarch64" and _model("aarch64").startswith("Raspberry Pi 5"):
        return 30 if total and total < 4096 else 60
    driver, node = pc_adapter()
    if node and (device_profile.pc_compact(driver, total, os.cpu_count())
                 or (driver == "i915" and intel_compact())):
        return 30
    return 0


def _profile_inputs(result, render_count, driver, intel):
    ready = ((result.get("accelerated") is True or bool(result.get("vulkan")))
             and result.get("accelerated") is not False and
             not SOFTWARE.search(result.get("renderer") or result.get("vulkan") or ""))
    compact = (device_profile.pc_compact(driver, result["ramTotal"], result["cores"])
               or (driver == "i915" and intel))
    result.update(renderCount=render_count, compactGPU=compact, gpuReady=bool(ready))


_va_lock = threading.Lock()
_va_result = None


def _read_h264(node):
    global _va_result
    try:
        try:
            check = subprocess.run(("/usr/bin/vainfo", "--display", "drm", "--device", str(node)),
                                   stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                   stderr=subprocess.DEVNULL, timeout=0.65, check=True,
                                   env=dict(os.environ, LC_ALL="C"))
            supported = any(re.fullmatch(
                rb"\s*VAProfileH264(?:ConstrainedBaseline|Baseline|Main|High)\s*:\s*VAEntrypointVLD\s*", line)
                for line in check.stdout.splitlines())
        except (OSError, subprocess.SubprocessError):
            supported = None
        _va_result = node, time.monotonic() + (300 if supported else 20), supported
        return supported
    finally:
        _va_lock.release()


def va_h264(node, *, background=False):
    """Prime the result during discovery. Never hold up a stream or start twice."""
    if not node or os.geteuid() != 1000 or not _va_lock.acquire(blocking=False):
        return None
    if _va_result and _va_result[0] == node and time.monotonic() < _va_result[1]:
        _va_lock.release()
        return _va_result[2]
    if not background:
        return _read_h264(node)
    try:
        threading.Thread(target=_read_h264, args=(node,), daemon=True, name="zocko-vaapi").start()
    except (OSError, RuntimeError):
        _va_lock.release()
    return None


def _model(arch):
    if arch == "aarch64":
        name = _read(PROC / "device-tree/model")
        return name[:80] if name.startswith("Raspberry Pi") else "ZOCKO ARM64"
    try:
        import zocko_deck
        return zocko_deck.model()
    except (ImportError, UnicodeError):
        return "ZOCKO PC"


def _temperature():
    def read_temp(path):
        try:
            value = int(_read(path))
            if 0 < value < 150000:
                return round(value / 1000)
        except ValueError:
            pass

    for zone in (SYS / "class/thermal").glob("thermal_zone[0-9]*"):
        if _read(zone / "type") in ("cpu-thermal", "cpu_thermal", "x86_pkg_temp"):
            temp = read_temp(zone / "temp")
            if temp is not None:
                return temp
    # AMD APUs (including Steam Deck) often have k10temp only. Do not mix
    # battery, GPU or ACPI temperatures into the CPU readout.
    for chip in (SYS / "class/hwmon").glob("hwmon[0-9]*"):
        if _read(chip / "name") in ("k10temp", "coretemp", "cpu_thermal"):
            temp = read_temp(chip / "temp1_input")
            if temp is not None:
                return temp


def _memory():
    fields = dict(re.findall(r"^(MemTotal|MemAvailable):\s+(\d{1,15}) kB$", _read(PROC / "meminfo"), re.M))
    total = int(fields.get("MemTotal", 0)) // 1024 or None
    available = int(fields.get("MemAvailable", -1024)) // 1024
    return total, available if total and 0 <= available <= total else None


_cpu_lock = threading.Lock()
_previous = None


def _load():
    """Aggregate utilization since the last recent sample, without waiting."""
    global _previous
    with _cpu_lock:
        # Concurrent consumers share the existing 100 ms sample window.
        old = _previous
        if old and time.monotonic() - old[0] < 0.1:
            return old[3]
        try:
            with (PROC / "stat").open() as counters:
                parts = counters.readline(512).split()
            if len(parts) < 9 or parts[0] != "cpu":
                return None
            # guest and guest_nice are already included in user and nice.
            values = list(map(int, parts[1:9]))
        except (OSError, ValueError):
            return None
        total = sum(values)
        idle = values[3] + values[4]
        now = time.monotonic()
        load = None
        if old and now - old[0] <= 10 and total > old[1]:
            ticks = total - old[1]
            busy = ticks - (idle - old[2])
            if 0 <= busy <= ticks:
                load = round(100 * busy / ticks)
        _previous = (now, total, idle, load)
        return load


def _probe(*args):
    try:
        process = subprocess.run(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                 stderr=subprocess.DEVNULL, timeout=2, check=True,
                                 env=dict(os.environ, LC_ALL="C"))
        return process.stdout.decode("utf-8", "replace")
    except (OSError, subprocess.SubprocessError):
        return ""


def _gl(text):
    fields = {k.strip(): v.strip() for k, sep, v in
              (line.partition(":") for line in text.splitlines()) if sep}
    renderer = fields.get("OpenGL renderer string", "")[:120] or None
    accelerated = None
    if renderer:
        if SOFTWARE.search(renderer) or fields.get("direct rendering") == "No":
            accelerated = False
        else:
            accelerated = {"yes": True, "no": False}.get(fields.get("Accelerated", "").lower())
    return renderer, accelerated


def _vk(text):
    # The loader can work even if there is no GPU. Report the first hardware
    # device's Vulkan version, not the instance version or a CPU fallback.
    for device in re.split(r"^[ \t]*GPU\d+:[ \t]*$", text, flags=re.M)[1:]:
        data = {k.strip(): v.strip() for k, sep, v in
                (line.partition("=") for line in device.splitlines()) if sep}
        if not re.fullmatch(r"(VK_)?PHYSICAL_DEVICE_TYPE_(INTEGRATED|DISCRETE)_GPU",
                            data.get("deviceType", "")):
            continue
        name = data.get("deviceName", "")[:120]
        version = data.get("apiVersion", "")
        driver = data.get("driverName", "")[:60]
        if (name and not SOFTWARE.search(name + " " + driver)
                and re.fullmatch(r"\d{1,2}\.\d{1,3}\.\d{1,4}", version)):
            return name, version, driver or None
    return None, None, None


_graphics_lock = threading.Lock()
_snapshot = None
_expires = 0


def _graphics():
    global _snapshot, _expires
    with _graphics_lock:
        if _snapshot is None or time.monotonic() >= _expires:
            renderer, accelerated = _gl(_probe("/usr/bin/glxinfo", "-B"))
            vulkan, version, driver = _vk(_probe("/usr/bin/vulkaninfo", "--summary"))
            _snapshot = dict(renderer=renderer, accelerated=accelerated, vulkan=vulkan,
                             vulkanVersion=version, vulkanDriver=driver)
            _expires = time.monotonic() + (30 if renderer or vulkan else 3)
        return _snapshot


def _display():
    # One read-only X11 query on demand. No mode setting or driver probes.
    from game_graphics import _screen
    mode = _screen(_probe("/usr/bin/xrandr", "--current"), default_refresh=None)
    return dict(width=mode[0], height=mode[1], hz=mode[2]) if mode else None


def request(data):
    if data not in ({"action": "hardware"}, {"action": "hardware", "display": "current"},
                    {"action": "display-mode"}, {"action": "performance"}) or os.getuid() != 1000 or os.geteuid() != 1000:
        return {"ok": False}
    if data["action"] == "display-mode":
        return {"ok": True, "display": _display()}
    result = {"ok": True}
    if data["action"] == "hardware":
        arch = os.uname().machine
        model = _model(arch)
        result.update(_graphics(), arch=arch, model=model, cores=os.cpu_count(),
                      cpuModel=_cpu_model(model))
        if "display" in data:
            # Only on opening the panel. Game launches probe their own mode
            # and the periodic CPU/RAM samples must not spawn X11 clients.
            result["display"] = _display()
        # Share only within this request. Recheck drivers and device access
        # on the next call, even when the graphics probe is still cached.
        intel = arch == "x86_64" and _intel_model(result["cpuModel"])
        nodes = _render_nodes()
        driver, node = pc_adapter(nodes)
        if "display" in data:
            if intel:
                result["intelH264"] = va_h264(node if driver == "i915" else None)
            if arch == "aarch64" and model.startswith("Raspberry Pi 5"):
                try:
                    import pi_start
                except ImportError:
                    pass  # The standalone menu ships without the Pi boot scripts.
                else:
                    result["startInfo"] = pi_start.report(PROC)
    total, available = _memory()
    result.update(ramTotal=total, ramAvailable=available, cpuLoad=_load(), cpuTemp=_temperature())
    if data["action"] == "hardware":
        _profile_inputs(result, len(nodes), driver, intel)
        if "display" in data:
            import hardware_manager
            manager = hardware_manager.inventory(arch, model, sys=SYS, render_nodes=nodes)
            profile, reason = device_profile.automatic(result)
            hd = (result["compactGPU"] or intel or model.startswith("Raspberry Pi 5")
                  or model in ("Steam Deck LCD", "Steam Deck OLED"))
            manager.update(recommendedProfile={"performance": "Leistung", "balanced": "Ausgewogen",
                                               "quality": "Qualität"}[profile],
                           reason=reason, cloudTarget="720p · Ziel 60 FPS" if hd else "Anbietervorgabe")
            if intel:
                manager.update(videoH264=result["intelH264"])
            elif node:
                manager.update(videoDriver=driver, videoH264=va_h264(node))
            result["hardwareManager"] = manager
    return result
