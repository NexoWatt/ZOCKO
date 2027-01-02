"""Disk and OTA format shared by the image builder and the system service."""
import hashlib
import json
from pathlib import Path
import re
import shutil
import zipfile

VERSION = "0.12.50"
MODELS = {"aarch64": "RPi5-arm64", "x86_64": "PC-x86_64"}
# Base layout shared by standard Pi images and existing 3 GiB PC installs.
PARTS = ((1,3072,12), (3073,1024,131), (4097,1024,131), (5121,2047,131))
MIB = 1024**2
SLOTS = {"A": 2, "B": 3}
FLAGS = "quiet loglevel=0 logo.nologo vt.global_cursor_default=0 console=tty3 panic=10"

# Only these explicitly generated FAT sizes are supported. AB1 retains its
# marker, sector size and MBR partition numbers on all existing installations.
PI_ROM_GIB = (8, 16, 40, 88, 176)
PC_FAT_MIB = 5 * 1024
PC_SLOT_MIB = 5 * 1024


def card_parts(fat_mib, arch, slot_mib=None):
    if arch not in MODELS:
        raise ValueError("Unbekannte Plattform")
    # Only the PC's 5 GiB boot partition may be paired with larger slots.
    # Previously written 3/1/1 and 5/1/1 GiB PC layouts keep their offsets.
    pc = arch == "x86_64" and fat_mib == PC_FAT_MIB
    pi = arch == "aarch64" and fat_mib in (n * 1024 for n in PI_ROM_GIB)
    if not (fat_mib == PARTS[0][1] or pc or pi):
        raise ValueError("Unbekannte Kartengröße")
    if slot_mib is None:
        slot_mib = PC_SLOT_MIB if pc else PARTS[1][1]
    if slot_mib != PARTS[1][1] and not (pc and slot_mib == PC_SLOT_MIB):
        raise ValueError("Unbekannte Größe der Systempartitionen")
    start = 1 + fat_mib
    return ((1, fat_mib, 12), (start, slot_mib, 131), (start + slot_mib, slot_mib, 131),
            (start + 2 * slot_mib, PARTS[3][1], 131))


def image_parts(arch):
    """Layout for a fresh standard image. OTA uses the existing disk's layout."""
    return card_parts(PC_FAT_MIB if arch == "x86_64" else PARTS[0][1], arch)


def image_bytes(arch):
    start, size, _ = image_parts(arch)[-1]
    return (start + size) * MIB


def large_image(version=VERSION):
    return f"ZOCKO-OS-{version}-RPi5-arm64-ROMs-40GiB.img.xz"


def marker(arch):
    return hashlib.sha256(("ZOCKO OS / AB1 / "+arch).encode()).hexdigest()[:32]

def name(arch, version=VERSION):
    return f"ZOCKO-OS-{version}-{MODELS[arch]}.ota.zip"

def env(active, trial=""):
    assert active in SLOTS and (not trial or trial in SLOTS)
    return f"# GRUB Environment Block\nactive={active}\ntrial={trial}\n".encode().ljust(1024,b"#")

def config(slot):
    assert slot in SLOTS
    return (f"# ZOCKO OS\n[all]\nos_prefix={slot}/\narm_64bit=1\nkernel=kernel_2712.img\n"
            "initramfs initramfs followkernel\ncmdline=cmdline.txt\ndisable_splash=1\n"
            "disable_overscan=1\ndisplay_auto_detect=1\ndtparam=krnbt=on\ndtoverlay=vc4-kms-v3d\n"
            "max_framebuffers=2\ndisable_fw_kms_setup=1\n#").encode().ljust(511,b" ")+b"\n"

def cmdline(slot):
    assert slot in SLOTS
    return f"{FLAGS} zocko.slot={slot}\n".encode()

def bundle(work, arch, dest):
    start = work/"boot/A"
    with zipfile.ZipFile(dest,"x",compression=zipfile.ZIP_STORED) as z:
        z.writestr("system.json", json.dumps(dict(layout=1, arch=arch, version=VERSION)))
        z.write(work/"rootfs","rootfs")
        for p in sorted(start.rglob("*")):
            if p.is_file() and p.name not in ("cmdline.txt","config.txt"):
                z.write(p,"boot/"+p.relative_to(start).as_posix())
    with zipfile.ZipFile(dest) as z:
        validate(z,arch,VERSION)
        if z.testzip(): raise ValueError("OTA-Archiv beschädigt")

def validate(z,arch,version):
    names=set(z.namelist())
    if (len(names)!=len(z.infolist()) or not 4<=len(names)<=2000 or
            any(t.compress_type!=zipfile.ZIP_STORED or t.flag_bits&1 for t in z.infolist())):
        raise ValueError("Invalid layout")
    if z.getinfo("system.json").file_size>512 or json.loads(z.read("system.json"))!=dict(layout=1,arch=arch,version=version):
        raise ValueError("Wrong target")
    if not 96<z.getinfo("rootfs").file_size<image_parts(arch)[1][1]*MIB:
        raise ValueError("Slot size")
    with z.open("rootfs") as f:
        if f.read(4)!=b"hsqs": raise ValueError("Invalid system")
    items=names-{"rootfs","system.json"}
    required={"boot/initramfs","boot/vmlinuz"}
    if arch=="aarch64":
        required={"boot/initramfs","boot/kernel_2712.img","boot/bcm2712-rpi-5-b.dtb",
                  "boot/overlays/vc4-kms-v3d-pi5.dtbo","boot/overlays/overlay_map.dtb","boot/overlays/README"}
    if not required<=items or sum(z.getinfo(n).file_size for n in items)>128*MIB:
        raise ValueError("Boot files")
    for n in items:
        if not re.fullmatch(r"boot/(?:vmlinuz|initramfs|kernel_2712\.img|bcm2712[\w.-]*\.dtb|overlays/[\w.+-]+)",n) or ".." in n:
            raise ValueError("Invalid boot path")
    return sorted(items)

if __name__=="__main__":
    import sys
    work, arch, dest=sys.argv[1:]
    bundle(Path(work),arch,Path(dest)/name(arch))
