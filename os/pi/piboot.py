#!/usr/bin/env python3
"""Stage a Raspberry Pi 5 FAT boot tree from Alpine's aarch64 linux-rpi package."""
import argparse
import gzip
import re
import shutil
import struct
from pathlib import Path

# Pi 5 uses its on-board EEPROM. No start.elf, fixup.dat or EEPROM update files.
# The EEPROM chooses the board-revision DTB. overlay_map selects the Pi 5 KMS overlay.
CONFIG = """# ZOCKO OS / Raspberry Pi 5
[all]
arm_64bit=1
kernel=kernel_2712.img
initramfs initramfs followkernel
cmdline=cmdline.txt
disable_splash=1
disable_overscan=1
display_auto_detect=1
dtparam=krnbt=on
dtoverlay=vc4-kms-v3d
max_framebuffers=2
disable_fw_kms_setup=1
"""
DTBS = ("bcm2712-rpi-5-b.dtb", "bcm2712-d-rpi-5-b.dtb", "bcm2712d0-rpi-5-b.dtb")


def fdt(path):
    data = path.read_bytes()
    if len(data) < 40 or struct.unpack_from(">II", data) != (0xd00dfeed, len(data)):
        raise ValueError(f"Bad device tree: {path}")
    return data


def build(root, initramfs, dest, cmdline):
    if not cmdline.strip() or not all(32 <= ord(ch) < 127 for ch in cmdline):
        raise ValueError("The kernel command line must be one nonempty ASCII line")
    if not initramfs.is_file() or not initramfs.stat().st_size:
        raise ValueError("Empty initramfs")
    boot = root / "boot"
    image = (boot / "vmlinuz-rpi").read_bytes()
    if image.startswith(b"\x1f\x8b"):
        image = gzip.decompress(image)
    version = re.search(rb"Linux version ([0-9][\w.+-]*-rpi) ", image)
    if image[56:60] != b"ARM\x64" or not version:
        raise ValueError("Expected an AArch64 linux-rpi Image")
    release = version.group(1).decode()
    if not (root / "lib/modules" / release).is_dir():
        raise ValueError(f"Missing modules for {release}")
    for name in DTBS:
        if b"raspberrypi,5-model-b" not in fdt(boot / name):
            raise ValueError(f"Not a Pi 5 DTB: {name}")
    overlays = boot / "overlays"
    if b"vc4-kms-v3d-pi5\0" not in fdt(overlays / "overlay_map.dtb"):
        raise ValueError("Missing Pi 5 KMS overlay mapping")
    for name in ("vc4-kms-v3d.dtbo", "vc4-kms-v3d-pi5.dtbo"):
        fdt(overlays / name)

    dest.mkdir(parents=True, exist_ok=True)
    if dest.is_symlink() or any(dest.iterdir()):
        raise ValueError("Use an empty boot staging directory")
    (dest / "kernel_2712.img").write_bytes(image)
    shutil.copyfile(initramfs, dest / "initramfs")
    for name in DTBS:
        shutil.copyfile(boot / name, dest / name)
    shutil.copytree(overlays, dest / "overlays")
    (dest / "overlays/README").write_text("GALAXIO OS / Pi 5 KMS overlays")
    (dest / "cmdline.txt").write_text(cmdline.strip() + "\n", encoding="ascii")
    (dest / "config.txt").write_text(CONFIG, encoding="ascii")
    print(f"Pi 5 / {release}: ARM64, {len(DTBS)} DTBs, VC4 KMS")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("initramfs", type=Path)
    parser.add_argument("bootdir", type=Path)
    parser.add_argument("cmdline")
    a = parser.parse_args()
    build(a.root, a.initramfs, a.bootdir, a.cmdline)
