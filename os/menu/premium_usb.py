"""OS-service-only publishing of the single, explicitly selected backup stick.

Use the same boot disk exclusion, USB enumeration and session lock as ROM USB.
No scan on boot, automatic mounting, formatting or writes to an existing mount.
"""
import ctypes
import fcntl
import os
from pathlib import Path
import re
import stat

import ota
import rom_usb
import usb_update as usb

ROOT = Path("/run/zocko-backup/usb")
LABEL = "ZOCKO-BACKUP"
STORE = "ZOCKO-Saves-v1"
OPTIONS = b"uid=1000,gid=1000,dmask=0077,fmask=0177"
SECURITY = {b"nodev", b"noexec", b"nosuid", b"nosymfollow"}
REMOUNT = 32
DENIED = "Nur einen separaten FAT32- oder exFAT-Stick mit dem Ordner ZOCKO-BACKUP verwenden."
CHANGED = "USB-Speicher nicht verfügbar oder gewechselt. Bitte erneut prüfen."
BUSY = "USB-Speicher noch in Benutzung. Bitte laufende Sicherungen und Spiele beenden."


def _private():
    return ROOT.parent / ".private" / "volume"


def _require(ok, message=CHANGED):
    if not ok:
        raise usb.Error(message)


def _sites():
    """Only our two sites qualify for eject, including after process restart."""
    sites = {}
    paths = {bytes(ROOT): (ROOT, b"/ZOCKO-BACKUP"), bytes(_private()): (_private(), b"/")}
    for line in usb.MOUNTS.read_bytes().splitlines():
        fields = line.split()
        if len(fields) < 10:
            continue
        _require(not any(fields[4].startswith(path + b"/") for path in paths))
        if fields[4] not in paths:
            continue
        path, subdir = paths[fields[4]]
        flags = set(fields[5].split(b","))
        _require(path not in sites and fields[3] == subdir and SECURITY <= flags
                 and fields[fields.index(b"-") + 1] in (b"vfat", b"exfat"))
        sites[path] = (fields[0], fields[2], flags)
    return sites


def _check_mount(path, device, writable):
    site = _sites().get(path)
    number = f"{os.major(device.number)}:{os.minor(device.number)}".encode()
    _require(site and site[1] == number and rom_usb._present(device)
             and (b"rw" if writable else b"ro") in site[2]
             and (b"ro" if writable else b"rw") not in site[2])
    return site[0]


def _directory(path):
    info = path.lstat()
    _require(stat.S_ISDIR(info.st_mode), DENIED)
    return info.st_dev


def _entries(path, count):
    with os.scandir(path) as entries:
        for i, entry in enumerate(entries):
            _require(i < count, DENIED)
            yield entry


def _check_volume(path):
    # Reject even mixed-use sticks. Inspect only bounded names/types as root,
    # never parse a save or mount a title path supplied by the user.
    disk = _directory(path)
    allowed = {LABEL, "System Volume Information", "$RECYCLE.BIN", ".Spotlight-V100", ".Trashes", ".fseventsd"}
    found = False
    for entry in _entries(path, len(allowed)):
        _require(entry.name in allowed and _directory(Path(entry.path)) == disk, DENIED)
        found |= entry.name == LABEL
    _require(found, DENIED)
    source = path / LABEL
    for store in _entries(source, 1):
        _require(store.name == STORE and _directory(Path(store.path)) == disk, DENIED)
        for title in _entries(store.path, 128):
            _require(re.fullmatch("[a-f0-9]{64}", title.name) and _directory(Path(title.path)) == disk, DENIED)
            for item in _entries(title.path, 6):
                info = item.stat(follow_symlinks=False)
                _require(re.fullmatch(r"[0-9]{13}-[a-f0-9]{64}\.zsave", item.name)
                         and stat.S_ISREG(info.st_mode) and info.st_dev == disk and info.st_size <= 2 << 20, DENIED)
    return source


def _unmount(path):
    # A busy descriptor must block removal, never lazy-detach.
    _require(not ctypes.CDLL(None).umount2(bytes(path), rom_usb.UMOUNT_NOFOLLOW), BUSY)


def _identity(fd, device):
    st = os.fstat(fd)
    _require(stat.S_ISBLK(st.st_mode) and st.st_rdev == device.number)
    seq = fcntl.ioctl(fd, usb._BLKGETDISKSEQ, bytes(8))
    _require(int.from_bytes(seq, "little") == device.sequence)


def _publish(fd, device):
    _identity(fd, device)
    _require(usb.devices() == (device,))
    header = os.pread(fd, 512, 0)
    fs = usb._filesystem(header)
    _require(fs == b"exfat" or fs == b"vfat" and header[82:90] == b"FAT32   ", DENIED)
    private = _private()
    for path in (ROOT.parent, private.parent, private, ROOT):
        rom_usb._folder(path, 0o755 if path == ROOT.parent else 0o700)
    for path in (private, ROOT):
        with os.scandir(path) as entries:
            _require(next(entries, None) is None)
    label = f"/proc/self/fd/{fd}".encode()
    libc = ctypes.CDLL(None)
    _require(not libc.mount(label, bytes(private), fs, ctypes.c_ulong(usb._READ_ONLY), OPTIONS), DENIED)
    published = False
    try:
        try:
            mid = _check_mount(private, device, False)
            source = _check_volume(private)
            _identity(fd, device)
            # Upgrade only this verified private mount, never the ROM library.
            flags = (usb._READ_ONLY & ~1) | REMOUNT
            _require(not libc.mount(label, bytes(private), fs, ctypes.c_ulong(flags), None),
                     "USB-Stick ist nicht beschreibbar.")
            _require(_check_mount(private, device, True) == mid)
            _require(_check_volume(private) == source)
            _require(not libc.mount(bytes(source), bytes(ROOT), None, ctypes.c_ulong(rom_usb.MS_BIND), None))
            published = True
        finally:
            _unmount(private)
        _check_mount(ROOT, device, True)
        _identity(fd, device)
    except BaseException:
        if published:
            _unmount(ROOT)
        raise


def _attach():
    devices = usb.devices()
    _require(len(devices) == 1, DENIED)
    device = devices[0]
    fd = os.open(usb.DEV / device.name, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
    try:
        _publish(fd, device)
    finally:
        os.close(fd)


def handle(request, updates):
    opening = request == {"action": "backup-usb-open", "confirm": "yes"}
    if (type(request) is not dict or not opening and request != {"action": "backup-usb-eject"}
            or os.getuid() != 0 or os.geteuid() != 0):
        return {"ok": False, "error": "Ungültige USB-Anfrage."}
    try:
        with rom_usb.LOCK, rom_usb.OS_ID.open("rb") as session:
            try:
                fcntl.flock(session, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise usb.Error(BUSY) from None
            _require(updates and not updates.busy, rom_usb.UPDATE)
            sites = _sites()
            if opening:
                _require(updates.ok and not any((ota.STATE / name).exists()
                                               for name in ("ready", "trial", "pending")), rom_usb.UPDATE)
                _require(not sites, "Bitte den Sicherungsstick zuerst auswerfen.")
                _attach()
            else:
                for path in (ROOT, _private()):
                    if path in sites:
                        _unmount(path)
                _require(not _sites(), BUSY)
            return {"ok": True, "active": opening}
    except usb.Error as exc:
        return {"ok": False, "error": str(exc)}
    except (OSError, ValueError, IndexError):
        return {"ok": False, "error": CHANGED}
