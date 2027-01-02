"""Read-only, on-demand inventory of kernel-bound hardware and image drivers.

udev binds modaliases at boot and hotplug. ZOCKO installs driver packages in
signed A/B images, never by modifying the running system or downloading a
driver based on untrusted device names. No network, subprocess or daemon.
"""
from pathlib import Path
import re

SYS = Path("/sys")
APK_DB = Path("/lib/apk/db/installed")
GPU = {
    "0x8086": ("Intel", {"i915": ("mesa-dri-gallium", "mesa-vulkan-intel", "linux-firmware-i915"),
                        "xe": ("mesa-dri-gallium", "mesa-vulkan-intel", "linux-firmware-xe")}),
    "0x1002": ("AMD", {"amdgpu": ("mesa-dri-gallium", "mesa-vulkan-ati", "linux-firmware-amdgpu"),
                       "radeon": ("mesa-dri-gallium", "linux-firmware-radeon")}),
    "0x10de": ("NVIDIA", {"nouveau": ("mesa-dri-gallium", "mesa-vulkan-nouveau", "linux-firmware-nvidia")}),
}
FIRMWARE = {
    "iwlwifi": "linux-firmware-intel", "btusb": None, "ath10k_pci": "linux-firmware-ath10k",
    "ath11k_pci": "linux-firmware-ath11k", "ath12k_pci": "linux-firmware-ath12k",
    "rtw_8822ce": "linux-firmware-rtw88", "rtw89_8852be": "linux-firmware-rtw89",
    "r8169": "linux-firmware-rtl_nic", "brcmfmac": "linux-firmware-brcm",
    "mt7921e": "linux-firmware-mediatek",
}
SAFE = re.compile(r"[a-zA-Z0-9_.-]{1,64}")

def read(path):
    try:
        return path.read_text().strip()
    except (OSError, UnicodeError):
        return ""

def driver(device):
    try:
        value = (device / "driver").readlink().name
    except OSError:
        return ""
    return value if SAFE.fullmatch(value) else ""

def packages(db):
    try:
        with db.open() as stream:
            return {line[2:].strip() for line in stream if line.startswith("P:")}
    except (OSError, UnicodeError):
        return None

def inventory(arch, model, ram_mib, compact=False, *, sys=None, db=None):
    sys = SYS if sys is None else sys
    installed = packages(APK_DB if db is None else db)
    rows = []
    def add(kind, vendor, drv, needed=()):
        missing = sorted(set(needed) - installed) if installed is not None else []
        status = "nicht gebunden" if not drv else "Paket fehlt" if missing else "gebunden"
        rows.append(dict(kind=kind, vendor=vendor, driver=drv or None, missing=missing,
                         status=status))
    for dev in sorted((sys / "bus/pci/devices").glob("*")):
        cls = read(dev / "class")
        drv = driver(dev)
        if cls.startswith("0x03"):
            vendor, mapping = GPU.get(read(dev / "vendor"), ("Andere GPU", {}))
            add("Grafik", vendor, drv, mapping.get(drv, ()))
        elif cls.startswith("0x02"):
            pkg = FIRMWARE.get(drv)
            add("Netzwerk", "PCI", drv, (pkg,) if pkg else ())
        elif cls.startswith("0x0403") or cls.startswith("0x0401"):
            add("Audio", "PCI", drv)
    if arch == "aarch64" and model.startswith("Raspberry Pi 5"):
        # Platform V3D/VC4 are not PCI GPUs. Inspect actual bound render devices.
        bound = {driver(node / "device") for node in (sys / "class/drm").glob("renderD*")}
        add("Grafik", "Broadcom", "v3d" if "v3d" in bound else "",
            ("mesa-dri-gallium", "mesa-vulkan-broadcom"))
    for dev in sorted((sys / "bus/usb/devices").glob("*:*")):
        cls = read(dev / "bInterfaceClass")
        drv = driver(dev)
        kind = {"01": "Audio", "03": "Eingabe", "e0": "Bluetooth/Funk"}.get(cls)
        if kind:
            add(kind, "USB", drv)
    # No bus addresses, serials, MACs or user-chosen labels leave this function.
    # Consolidate identical rows, preserving counts and multi-GPU visibility.
    unique = []
    for row in rows:
        duplicate = next((r for r in unique if all(r[k] == v for k,v in row.items())), None)
        if duplicate:
            duplicate["count"] += 1
        else:
            unique.append(dict(row, count=1))
    # A recommendation, not an FPS guarantee or an overclock. Existing
    # per-game settings and user-selected driver profiles remain authoritative.
    profile = ("Performance" if compact or arch == "aarch64" or not ram_mib or ram_mib < 8192
               else "Ausgewogen")
    return dict(devices=unique, packageInventory=installed is not None,
                recommendedProfile=profile, cloudTarget="720p/60",
                updateMethod="Signiertes Systemupdate")
