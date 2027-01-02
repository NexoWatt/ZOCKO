"""One confirmed, local Pi 5 USB boot. Run only inside zocko_os.dispatch.

No path, image, package, boot order or drive number comes from the UI.
No persistent boot settings are changed. This checks boot prerequisites,
not the authenticity of arbitrary media. Use personally verified drives.
"""
from datetime import datetime, timezone
import fcntl
import hashlib
import os
from pathlib import Path
import re
import secrets
import stat
import struct
import subprocess
import time

import usb_update as usb

DEVICE_TREE = Path("/proc/device-tree")
USB_BUS = Path("/sys/bus/usb/devices")
OS_ID = Path("/etc/zocko-id")
PI5 = Path("/etc/pi5")
VCIO = Path("/dev/vcio")
RUN = Path("/run")
STATE = Path("/data/ota")
MIN_FIRMWARE = int(datetime(2025, 1, 14, tzinfo=timezone.utc).timestamp())
# AArch64 _IOWR(100, 0, char *), Raspberry Pi firmware property channel.
IOCTL_PROPERTY = 0xc0086400
GET_BOARD_REVISION = 0x00010002
SET_REBOOT_ORDER = 0x0003808b
USB_THEN_SD = 0xf14
SD_ONLY = 0xf1
TIMEOUT = 90
_offer = None


class Unavailable(Exception):
    """Fixed German messages, no device names or media contents."""


def require(condition, message):
    if not condition:
        raise Unavailable(message)


def property_call(tag, value=None):
    # vcmailbox 0x0003808b 4 4 0xf14. The kernel sets outer status even if
    # a tag is unknown. Require the firmware's tag response bit too.
    request = struct.pack("<7I", 28, 0, tag, 4, 4 if value is not None else 0, value or 0, 0)
    try:
        fd = os.open(VCIO, os.O_RDONLY | os.O_NOFOLLOW)
        try:
            require(stat.S_ISCHR(os.fstat(fd).st_mode), "Pi-Firmware-Schnittstelle fehlt.")
            reply = fcntl.ioctl(fd, IOCTL_PROPERTY, request)
        finally:
            os.close(fd)
    except OSError as exc:
        raise Unavailable("Pi-Firmware nicht erreichbar. Prüfe Bootloader und Kernel.") from exc
    size, code, ident, length, response, result, end = struct.unpack("<7I", reply)
    require((size, code, ident, length, end) == (28, 0x80000000, tag, 4, 0)
            and (response == 0x80000004 or value is not None and response == 0x80000000),
            "Die Pi-Firmware hat die Anfrage nicht bestätigt.")
    return result


def check_system(updates):
    require(updates is not None and updates.ok and not updates.busy
            and (RUN / "healthy").is_file() and not (RUN / "tryboot").exists()
            and not any((STATE / name).exists() for name in ("trial", "ready", "pending")),
            "Schließe zuerst die Systemprüfung oder das Softwareupdate ab.")
    require(PI5.is_file() and os.uname().machine == "aarch64"
            and b"raspberrypi,5-model-b" in (DEVICE_TREE / "compatible").read_bytes().split(b"\0"),
            "Der Android-USB-Start ist nur für Raspberry Pi 5 Model B verfügbar.")
    boot = DEVICE_TREE / "chosen/bootloader"
    require(re.fullmatch(r"mmcblk[0-9]+", (RUN / "disk").read_text().strip())
            and (boot / "boot-mode").read_bytes() == struct.pack(">I", 1),
            "GALAXIO OS muss von der microSD-Karte gestartet sein.")
    stamp_path = boot / "build-timestamp"
    if not stamp_path.is_file():
        stamp_path = boot / "build_timestamp"
    stamp = stamp_path.read_bytes()
    require(len(stamp) == 4 and int.from_bytes(stamp, "big") >= MIN_FIRMWARE,
            "Ein Pi-5-Bootloader ab 14.01.2025 ist erforderlich.")
    revision = property_call(GET_BOARD_REVISION)
    require((revision >> 4) & 0xff == 0x17, "Pi-5-Board wurde nicht erkannt.")
    memory = DEVICE_TREE / "chosen/rpi-sdram-size-gbit"
    code = (revision >> 20) & 7
    gbit = int.from_bytes(memory.read_bytes(), "big") if memory.is_file() else (2 << code if code < 7 else 0)
    require(gbit >= 16, "Das Android-Abbild benötigt einen Pi 5 mit mindestens 2 GB RAM.")


def medium():
    # The firmware selects a bus, not a Linux device name. Reject even an
    # extra mounted drive, an empty card reader or a second mass-storage LUN.
    interfaces = [node.resolve(strict=True) for node in USB_BUS.glob("*:*")
                  if (node / "bInterfaceClass").read_text().strip() == "08"]
    disks = [node for node in usb.BLOCK.glob("sd*") if re.fullmatch("sd[a-z]+", node.name)]
    require(interfaces and disks, "Schließe den vorbereiteten Android-USB-Datenträger an.")
    require(len(interfaces) == len(disks) == 1 and interfaces[0] in disks[0].resolve(strict=True).parents,
            "Lass nur den Android-Datenträger als USB-Speicher angeschlossen.")
    disk = disks[0].name
    volumes = {dev.name: dev for dev in usb.devices() if dev.disk == disk}
    require(all(disk + n in volumes for n in ("1", "2", "3")),
            "Kein freier Android-Datenträger mit passenden Partitionen gefunden.")
    return volumes[disk + "1"]


def inspect_boot(root):
    invalid = "Kein passendes Android-Startmedium für den Pi 5 erkannt."
    require(root is not None, invalid)
    for name in ("recovery.bin", "pieeprom.upd", "pieeprom.bin", "vl805.bin", "autoboot.txt", "boot.img"):
        require(not (root / name).exists(), "Das USB-Medium enthält weitere Start- oder Firmwaredateien.")
    digest = hashlib.sha256()

    def read(name, lower, upper, prefix=8192):
        path = root / name
        info = path.lstat()
        require(stat.S_ISREG(info.st_mode) and lower <= info.st_size <= upper, invalid)
        digest.update(struct.pack("<Q", info.st_size))
        with path.open("rb") as source:
            start = source.read(prefix)
            digest.update(start)
            size = len(start)
            for block in iter(lambda: source.read(1 << 20), b""):
                size += len(block)
                require(size <= info.st_size, invalid)
                digest.update(block)
        require(size == info.st_size, invalid)
        return start

    cfg = read("config.txt", 1, 65536, 65536).decode("utf-8-sig")
    if (root / "config_user.txt").exists():
        cfg += "\n" + read("config_user.txt", 0, 65536, 65536).decode("utf-8-sig")
    lines = [line.partition("#")[0].strip() for line in cfg.splitlines()]
    targets = [line.partition(",")[0] for line in lines if line.startswith("dtoverlay=android-")]
    require([item for item in targets if item in ("dtoverlay=android-sdcard", "dtoverlay=android-usb",
                                                  "dtoverlay=android-nvme")] == ["dtoverlay=android-usb"],
            "Aktiviere auf dem Android-Medium nur die Startoption dtoverlay=android-usb.")
    require([line for line in lines if line.startswith("kernel=")] == ["kernel=Image"]
            and any(line.split()[:2] == ["initramfs", "ramdisk.img"] for line in lines)
            and not any(line.startswith(("set_reboot_order", "boot_partition", "os_prefix", "erase_eeprom"))
                        for line in lines), invalid)
    cmdline = read("cmdline.txt", 1, 8192).split()
    # Some kernels obtain hardware from the device tree. Never accept a
    # conflicting explicit hardware value or a non-Android command line.
    hardware = [arg for arg in cmdline if arg.startswith(b"androidboot.hardware=")]
    require(any(arg.startswith(b"androidboot.") for arg in cmdline)
            and all(arg == b"androidboot.hardware=rpi5" for arg in hardware), invalid)
    require(read("Image", 1 << 20, 128 << 20)[56:60] == b"ARM\x64", invalid)
    read("ramdisk.img", 4096, 64 << 20)
    trees = ["bcm2712-rpi-5-b.dtb", "overlays/android-usb.dtbo"]
    trees.extend(name for name in ("bcm2712d0-rpi-5-b.dtb", "bcm2712-d-rpi-5-b.dtb") if (root / name).exists())
    for name in trees:
        blob = read(name, 40, 2 << 20)
        require(blob[:4] == b"\xd0\x0d\xfe\xed", invalid)
    return digest.digest()


def fat_volume(root, device):
    # The updater accepts exFAT too. The Pi firmware needs a FAT boot volume.
    dev = f"{os.major(device.number)}:{os.minor(device.number)}".encode()
    for line in usb.MOUNTS.read_bytes().splitlines():
        header, _, tail = line.partition(b" - ")
        fields = header.split()
        if len(fields) > 5 and fields[2] == dev and fields[4] == bytes(root):
            return tail.startswith(b"vfat ")
    return False


def inspect_medium():
    device = medium()
    with usb._mounted(device) as root:
        require(root is not None and fat_volume(root, device),
                "Die erste Android-Partition muss eine FAT-Startpartition sein.")
        digest = inspect_boot(root)
    require(medium() == device, "USB-Medium gewechselt. Bitte erneut prüfen.")
    return device, digest


def restart(updates, device):
    os.sync()
    check_system(updates)
    require(medium() == device, "USB-Medium gewechselt. Bitte erneut prüfen.")
    try:
        property_call(SET_REBOOT_ORDER, USB_THEN_SD)
        subprocess.run(["/sbin/reboot"], check=True, timeout=8, stdin=subprocess.DEVNULL,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except (Unavailable, OSError, subprocess.SubprocessError) as exc:
        # Even a failed ioctl/reboot might have armed the volatile register.
        try:
            property_call(SET_REBOOT_ORDER, SD_ONLY)
        except Unavailable:
            raise Unavailable("Start nicht bestätigt. Entferne vor dem nächsten Start alle USB-Speicher.") from exc
        raise Unavailable("Android-Start fehlgeschlagen. Der nächste Start verwendet die microSD-Karte.") from exc
    # dispatch() is serial. Prevent another operation while init shuts down.
    updates.busy = True


def handle(request, updates):
    global _offer
    try:
        if request == {"action": "android-check"}:
            _offer = None
            check_system(updates)
            device, digest = inspect_medium()
            token = secrets.token_hex(16)
            _offer = token, time.monotonic() + TIMEOUT, device, digest
            return {"ok": True, "token": token}
        offer, _offer = _offer, None
        expired = "Bestätigung ungültig oder abgelaufen. Bitte erneut prüfen."
        require(offer and request == {"action": "android-boot", "confirm": "yes", "token": offer[0]}
                and time.monotonic() < offer[1], expired)
        with OS_ID.open("rb") as session:
            try:
                fcntl.flock(session, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise Unavailable("Beende zuerst alle Spiele, Apps und Browserfenster.") from exc
            check_system(updates)
            require(inspect_medium() == offer[2:], "Android-Medium geändert. Bitte erneut prüfen.")
            require(time.monotonic() < offer[1], expired)
            restart(updates, offer[2])
        return {"ok": True}
    except Unavailable as exc:
        return {"ok": False, "error": str(exc)}
    except (OSError, ValueError, usb.Error):
        return {"ok": False, "error": "Pi-Firmware oder Android-USB-Medium nicht lesbar. Bitte erneut prüfen."}
