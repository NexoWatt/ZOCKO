"""Read-only, on-demand inventory of kernel bindings and signed image packages.

udev handles modaliases at boot and hotplug. Never pass device strings to a
shell or to the package manager. No network, subprocess or background scan.
"""
from pathlib import Path
import re

SYS = Path("/sys")
# The SquashFS intentionally excludes /lib/apk. Use the small manifest in
# this particular A/B slot, not the boot partition's original Alpine.tsv.
APK_DB = Path("/usr/share/zocko/installed-packages")
GPU = {
    "0x8086": ("Intel", {"i915": ("mesa-dri-gallium", "mesa-vulkan-intel", "linux-firmware-i915"),
                        "xe": ("mesa-dri-gallium", "mesa-vulkan-intel", "linux-firmware-xe")}),
    "0x1002": ("AMD", {"amdgpu": ("mesa-dri-gallium", "mesa-vulkan-ati", "linux-firmware-amdgpu"),
                       "radeon": ("mesa-dri-gallium", "linux-firmware-radeon")}),
    "0x10de": ("NVIDIA", {"nouveau": ("mesa-dri-gallium", "mesa-vulkan-nouveau", "linux-firmware-nvidia")}),
}
FIRMWARE = {
    "iwlwifi": "linux-firmware-intel", "ath10k_pci": "linux-firmware-ath10k",
    "ath11k_pci": "linux-firmware-ath11k", "ath12k_pci": "linux-firmware-ath12k",
    "rtw_8822ce": "linux-firmware-rtw88", "rtw89_8852be": "linux-firmware-rtw89",
    "r8169": "linux-firmware-rtl_nic", "r8152": "linux-firmware-rtl_nic",
    "brcmfmac": "linux-firmware-brcm", "rtl8192cu": "linux-firmware-rtlwifi",
    "rtl8xxxu": "linux-firmware-rtlwifi", "ath9k_htc": "linux-firmware-ath9k_htc",
    "ath6kl_usb": "linux-firmware-ath6k", "mt7921e": "linux-firmware-mediatek",
    "mt7921u": "linux-firmware-mediatek", "mt7925u": "linux-firmware-mediatek",
}
USB_NET = {"asix", "ax88179_178a", "cdc_ether", "cdc_ncm", "cdc_mbim",
           "rndis_host", "rt2800usb", "smsc95xx", "lan78xx"}
BT_FIRMWARE = {
    "8087": "linux-firmware-intel", "0bda": "linux-firmware-rtl_bt",
    "0a5c": "linux-firmware-brcm", "0e8d": "linux-firmware-mediatek",
}
KNOWN_PACKAGES = (set(FIRMWARE.values()) | set(BT_FIRMWARE.values()) |
                  {name for _, drivers in GPU.values() for packages in drivers.values() for name in packages} |
                  {"mesa-vulkan-broadcom", "sof-firmware"})
SAFE = re.compile(r"[a-zA-Z0-9_.-]{1,64}")


def read(path):
    try:
        return path.read_text().strip().lower()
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
            return {line[2:].strip() for line in stream if line.startswith("P:")} or None
    except (OSError, UnicodeError):
        return None


def _usb_kind(dev, drv):
    # Many Ethernet/Wi-Fi dongles use a vendor-specific USB class. A network
    # interface or a known driver identifies these without reading its MAC.
    if drv in USB_NET or drv in FIRMWARE or (dev / "net").is_dir():
        return "Netzwerk"
    cls = read(dev / "bInterfaceClass")
    if cls == "02" and read(dev / "bInterfaceSubClass") in ("06", "0d", "0e"):
        return "Netzwerk"
    if cls == "e0" and read(dev / "bInterfaceSubClass") == "01" and read(dev / "bInterfaceProtocol") == "03":
        return "Netzwerk"  # RNDIS also uses the wireless controller class.
    if drv == "btusb" or cls == "e0":
        return "Bluetooth/Funk"
    if drv == "xpad":
        return "Eingabe"
    return {"01": "Audio", "03": "Eingabe"}.get(cls)


def _hint(kind, vendor, driver_name, missing):
    if not driver_name:
        if vendor == "USB":
            return "USB-Gerät direkt neu anschließen und erneut prüfen."
        if kind == "Grafik":
            return "Systemupdate prüfen und den 3D-Test nach dem Neustart wiederholen."
        if kind == "Audio":
            return "Systemupdate prüfen und nach dem Neustart den Tontest starten."
        if kind == "Bluetooth/Funk":
            return "Neu starten und Bluetooth unter Geräte prüfen."
        return "Netzwerk nach dem Neustart testen. Bei Bedarf über LAN aktualisieren."
    return "Signiertes Systemupdate prüfen." if missing else ""


def inventory(arch, model, *, sys=None, db=None, render_nodes=None):
    sys = SYS if sys is None else sys
    installed = packages(APK_DB if db is None else db)
    rows = {}

    def add(kind, vendor, drv, needed=()):
        if kind == "Netzwerk" and drv in FIRMWARE:
            needed = (FIRMWARE[drv],)
        missing = sorted(set(needed) - installed) if installed is not None else []
        # Identical interfaces on composite USB devices share one display row.
        key = (kind, vendor, drv, tuple(missing))
        if key in rows:
            rows[key]["count"] += 1
            return
        status = "nicht gebunden" if not drv else "Paket fehlt" if missing else "gebunden"
        rows[key] = dict(kind=kind, vendor=vendor, driver=drv or None, missing=missing,
                         status=status, hint=_hint(kind, vendor, drv, missing), count=1)

    for dev in sorted((sys / "bus/pci/devices").glob("*")):
        cls = read(dev / "class")
        if cls.startswith("0x03"):
            drv = driver(dev)
            vendor, mapping = GPU.get(read(dev / "vendor"), ("Andere GPU", {}))
            add("Grafik", vendor, drv, mapping.get(drv, ()))
        elif cls.startswith("0x02"):
            add("Netzwerk", "PCI", driver(dev))
        elif cls.startswith(("0x0403", "0x0401")):
            drv = driver(dev)
            add("Audio", "PCI", drv, ("sof-firmware",) if drv.startswith("sof-audio-pci") else ())

    if arch == "aarch64" and model.startswith("Raspberry Pi 5"):
        # V3D is the renderer, VC4 drives the display. A VC4 card alone
        # doesn't establish 3D acceleration. Inspect the render node itself.
        drm = sys / "class/drm"
        if render_nodes is None:
            render_nodes = drm.glob("renderD[0-9]*")
        bound = {driver(node / "device") for node in render_nodes}
        add("Grafik", "Broadcom", "v3d" if "v3d" in bound else "",
            ("mesa-dri-gallium", "mesa-vulkan-broadcom"))
        for card in drm.glob("card[0-9]*"):
            if card.name[4:].isdigit():
                drv = driver(card / "device")
                if drv in ("vc4", "vc4-drm"):
                    add("Bildausgabe", "Broadcom", drv)
        for card in (sys / "class/sound").glob("card[0-9]*"):
            if driver(card / "device") == "vc4_hdmi":
                add("Audio", "HDMI", "vc4_hdmi")
        for iface in (sys / "class/net").glob("*"):
            if driver(iface / "device") == "macb":
                add("Netzwerk", "Ethernet", "macb")
        # Onboard Bluetooth uses a serial bus, independently of USB radios.
        for dev in sorted((sys / "bus/serial/devices").glob("*")):
            drv = driver(dev)
            compat = read(dev / "of_node/compatible").split("\0")
            if drv == "hci_uart_bcm" or any(c.startswith("brcm,") and c.endswith("-bt") for c in compat):
                add("Bluetooth/Funk", "Broadcom", drv, ("linux-firmware-brcm",))

    for dev in sorted((sys / "bus/sdio/devices").glob("*")):
        drv = driver(dev)
        if drv == "brcmfmac" or read(dev / "class") in ("0x07", "07"):
            add("Netzwerk", "SDIO", drv)

    usb = sys / "bus/usb/devices"
    for dev in sorted(usb.glob("*:*")):
        drv = driver(dev)
        kind = _usb_kind(dev, drv)
        if kind:
            pkg = None
            if drv == "btusb":
                pkg = BT_FIRMWARE.get(read(usb / dev.name.partition(":")[0] / "idVendor"))
            add(kind, "USB", drv, (pkg,) if pkg else ())

    # Do not export bus addresses, serials, MACs or user-chosen labels.
    devices = list(rows.values())
    return dict(devices=devices, packageInventory=installed is not None,
                issueCount=sum(bool(row["hint"]) for row in devices),
                updateMethod="Signiertes Systemupdate")
