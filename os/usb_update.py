"""Read-only, short-lived Linux USB source for the OS updater.

The menu cannot supply a path, device, file name or key. Enumeration touches
only sysfs, /dev metadata and mountinfo. Files are staged in the updater's
private directory. The caller must authenticate that copy before opening it.
"""
import contextlib
import ctypes
from dataclasses import dataclass
import fcntl
import os
from pathlib import Path
import re
import stat
import tempfile

import slots


class Error(Exception):
    """Only these fixed messages should be shown by the UI."""


BLOCK = Path("/sys/block")
DEV = Path("/dev")
BOOT_DISK = Path("/run/disk")
MOUNTS = Path("/proc/self/mountinfo")
VERSION = r"(?:0|[1-9][0-9]{0,7})(?:\.(?:0|[1-9][0-9]{0,7})){2}"
FILE = re.compile(r"ZOCKO-OS-(" + VERSION + r")-([A-Za-z0-9_-]+)\.ota\.zip(\.sig)?")
UNPLUGGED = "USB-Stick entfernt oder gewechselt. Bitte erneut suchen."
UNREADABLE = "USB-Stick nicht lesbar. Bitte FAT32 oder exFAT verwenden."
CHANGED = "Update-Dateien geändert oder unvollständig. Bitte erneut suchen."
MAX_PACKAGE = 1153 * slots.MIB


@dataclass(frozen=True)
class Identity:
    disk: str
    sequence: int
    name: str
    number: int


@dataclass(frozen=True)
class Offer:
    identity: Identity
    arch: str
    version: str
    size: int
    signature_size: int


def _number(node):
    major, minor = (node / "dev").read_text().strip().split(":")
    return os.makedev(int(major), int(minor))


def _volumes(disk, mounted):
    # USB SSDs may report removable=0. Require actual USB bus ancestry.
    if not any(re.fullmatch(r"usb[0-9]+", p) for p in disk.resolve(strict=True).parts):
        return ()
    seq = int((disk / "diskseq").read_text())
    parts = sorted(p for p in disk.iterdir() if re.fullmatch(disk.name + r"[0-9]+", p.name)
                   and (p / "partition").is_file())
    for node in [disk, *parts]:
        if _number(node) in mounted or any((node / "holders").iterdir()):
            return ()
    found = []
    for node in parts or [disk]:
        if int((node / "size").read_text()) == 0:
            continue
        st = (DEV / node.name).lstat()
        if stat.S_ISBLK(st.st_mode) and st.st_rdev == _number(node):
            found.append(Identity(disk.name, seq, node.name, st.st_rdev))
    return found


def devices():
    """Poll without mounting. Disk sequence numbers change on reattachment."""
    result = []
    try:
        boot = BOOT_DISK.read_text().strip()
        if not re.fullmatch(r"[a-z0-9]+", boot):
            return ()
        mounted = {os.makedev(*map(int, line.split()[2].split(b":")))
                   for line in MOUNTS.read_bytes().splitlines()}
        for disk in sorted(BLOCK.glob("sd*")):
            if disk.name != boot and re.fullmatch(r"sd[a-z]+", disk.name):
                with contextlib.suppress(OSError, ValueError):
                    result.extend(_volumes(disk, mounted))
    except (OSError, ValueError, IndexError):
        return ()
    return tuple(result)


def _filesystem(header):
    if len(header) != 512 or header[510:] != b"\x55\xaa":
        return None
    if header[3:11] == b"EXFAT   ":
        return b"exfat"
    if header[82:90] == b"FAT32   " or header[54:62] in (b"FAT16   ", b"FAT12   "):
        return b"vfat"
    return None


# Linux mount(2) flags: RDONLY | NOSUID | NODEV | NOEXEC | NOSYMFOLLOW | NOATIME.
_READ_ONLY = 1 | 2 | 4 | 8 | 256 | 1024
_BLKGETDISKSEQ = 0x80081280


@contextlib.contextmanager
def _mounted(device):
    # Open a checked block node without following links and pin its descriptor.
    # /run is tmpfs. The parent stays root-only even while FAT is mounted.
    fd = os.open(DEV / device.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        st = os.fstat(fd)
        if not stat.S_ISBLK(st.st_mode) or st.st_rdev != device.number:
            raise Error(UNPLUGGED)
        seq = fcntl.ioctl(fd, _BLKGETDISKSEQ, bytes(8))
        if int.from_bytes(seq, "little") != device.sequence:
            raise Error(UNPLUGGED)
        fs = _filesystem(os.pread(fd, 512, 0))
        if not fs:
            yield None
            return
        libc = ctypes.CDLL(None)
        private = Path(tempfile.mkdtemp(dir="/run", prefix="zocko-usb-"))
        root = private / "media"
        target = bytes(root)
        try:
            root.mkdir(mode=0o700)
            if libc.mount(f"/proc/self/fd/{fd}".encode(), target, fs,
                          ctypes.c_ulong(_READ_ONLY), b"umask=077") != 0:
                raise Error(UNREADABLE)
            try:
                if root.stat().st_dev != device.number or not os.statvfs(root).f_flag & os.ST_RDONLY:
                    raise Error(UNPLUGGED)
                yield root
            finally:
                # Close all file handles before detaching, even on unplug.
                if libc.umount2(target, 2 | 8) != 0:  # MNT_DETACH | UMOUNT_NOFOLLOW
                    raise Error("USB-Stick konnte nicht getrennt werden. Bitte neu starten.")
        finally:
            # Never recursively clean up a mount point.
            with contextlib.suppress(OSError):
                root.rmdir()
                private.rmdir()
    finally:
        os.close(fd)


def _numeric(version):
    return tuple(map(int, version.split(".")))


def _scan(root, device, arch, current, problems):
    # Use directory entries for exact names, even on case-insensitive FAT.
    entries = {}
    with os.scandir(root) as files:
        for index, entry in enumerate(files):
            if index >= 4096:
                raise Error("Zu viele Dateien im Hauptordner. Bitte einen separaten USB-Stick verwenden.")
            match = FILE.fullmatch(entry.name)
            if not match:
                continue
            version, model, sig = match.groups()
            if model != slots.MODELS[arch]:
                problems[1] = "Falsches Gerät. Bitte das USB-Update für " + slots.MODELS[arch] + " verwenden."
                continue
            if _numeric(version) <= _numeric(current):
                if version == current:
                    problems[3] = "Diese Version ist bereits installiert."
                else:
                    problems[2] = "Ältere Version. Bitte ein neueres Update verwenden."
                continue
            st = entry.stat(follow_symlinks=False)
            limit = 4096 if sig else MAX_PACKAGE
            if not stat.S_ISREG(st.st_mode) or not 0 < st.st_size <= limit:
                raise Error("Ungültige USB-Update-Datei. Bitte beide Dateien erneut kopieren.")
            if entry.name in entries:
                raise Error("Doppelte Update-Dateien. Bitte nur ein Paket verwenden.")
            entries[entry.name] = st.st_size
    versions = {FILE.fullmatch(name)[1] for name in entries}
    for version in versions:
        name = slots.name(arch, version)
        if name in entries and name + ".sig" in entries:
            yield Offer(device, arch, version, entries[name], entries[name + ".sig"])
        else:
            problems[4] = "Datei fehlt. Kopiere .ota.zip und die zugehörige .ota.zip.sig zusammen auf den Stick."


def find(arch, current):
    volumes = devices()
    if not volumes:
        raise Error("Kein verfügbarer USB-Stick erkannt. Bitte einstecken und erneut suchen.")
    if len(volumes) > 16:
        raise Error("Zu viele USB-Partitionen. Bitte nur den Update-Stick anschließen.")
    problems = {-1: UNREADABLE}
    offers = []
    for device in volumes:
        try:
            with _mounted(device) as root:
                if root is not None:
                    problems[0] = "Kein Update gefunden. Lege .ota.zip und .ota.zip.sig direkt ins Hauptverzeichnis."
                    offers.extend(_scan(root, device, arch, current, problems))
        except OSError:
            raise Error(UNPLUGGED) from None
    if not offers:
        raise Error(problems[max(problems)])
    if len(offers) != 1:
        raise Error("Mehrere USB-Updates gefunden. Bitte nur ein passendes Dateipaar verwenden.")
    return offers[0]


def _stage(source, dest, expected, cleanup, progress=None):
    opener = lambda path, flags: os.open(path, flags | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    with open(source, "rb", opener=opener) as src:
        st = os.fstat(src.fileno())
        if not stat.S_ISREG(st.st_mode) or st.st_size != expected:
            raise Error(CHANGED)
        with open(dest, "xb", opener=opener) as out:
            cleanup.callback(dest.unlink, missing_ok=True)
            count = 0
            while count < expected:
                data = src.read(min(expected - count, slots.MIB))
                if not data or out.write(data) != len(data):
                    raise Error(CHANGED)
                count += len(data)
                if progress:
                    progress(100 * count // expected)
            if src.read(1):
                raise Error(CHANGED)


def copy(offer, package, signature, progress):
    if (offer.identity not in devices() or offer.arch not in slots.MODELS or
            not re.fullmatch(VERSION, offer.version) or not 0 < offer.size <= MAX_PACKAGE or
            not 0 < offer.signature_size <= 4096):
        raise Error(UNPLUGGED)
    name = slots.name(offer.arch, offer.version)
    try:
        with contextlib.ExitStack() as cleanup:
            with _mounted(offer.identity) as root:
                if root is None:
                    raise Error(UNREADABLE)
                _stage(root / (name + ".sig"), signature, offer.signature_size, cleanup)
                _stage(root / name, package, offer.size, cleanup, progress)
            cleanup.pop_all()
    except OSError:
        raise Error("USB-Kopie abgebrochen. Prüfe Stick und freien Speicher. Bitte erneut suchen.") from None
