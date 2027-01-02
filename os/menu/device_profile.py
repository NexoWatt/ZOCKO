"""One launch policy for the Hardware Manager and the automatic game profile.

Uses kernel counters and the launcher's existing GL/Vulkan snapshot. It never
changes display modes, CPU/GPU clocks, persistent user choices or emulation speed.
"""
import re


def pressure(device):
    available = device.get("ramAvailable")
    if (device.get("cpuTemp") or 0) >= 70:
        return "Hohe CPU-Temperatur"
    if available is not None and available < 1024:
        return "Weniger als 1 GiB RAM verfügbar"
    return ""


def pc_compact(driver, ram, cores):
    # This is a joint system budget, not an estimate of GPU power. Do not
    # infer which adapter is being used if the render node is ambiguous.
    return bool(driver in ("i915", "xe", "amdgpu") and ram and cores and
                (ram < 6144 or (ram <= 8192 and cores <= 4)))


def automatic(device, required=0):
    """Baseline for demanding titles. Per-core exceptions live in game_graphics."""
    ram, cores = device.get("ramTotal") or 0, device.get("cores") or 0
    gpu = device.get("vulkan") or device.get("renderer") or ""
    if reason := pressure(device):
        return "performance", reason
    if not device.get("gpuReady"):
        return "performance", "Grafikbeschleunigung nicht bestätigt"
    if ram < max(3072, required) or cores < 4:
        return "performance", "Geringe oder unbekannte CPU- oder RAM-Reserve"
    if device.get("arch") == "aarch64":
        return "performance", "ARM64 · reduzierte Auflösung für aufwendige 3D-Spiele"
    if device.get("compactGPU"):
        return "performance", "Kompakter PC · Reserven für das Spiel freihalten"
    # A Vulkan enumeration may list a fast secondary GPU before the adapter
    # actually rendering the window. Never increase settings on that evidence.
    if (device.get("arch") == "x86_64" and device.get("renderCount", 1) == 1
            and cores >= 6 and ram >= max(12288, required * 1.5)
            and re.search(r"GeForce RTX|Radeon (?:RX |PRO W)[5-9]\d{3}|Arc(?:\(TM\))? [AB]\d{3}", gpu, re.I)):
        return "quality", "Leistungsfähige GPU und ausreichend RAM"
    return "balanced", "Mittlere Detailstufe bei bestätigter Beschleunigung"
