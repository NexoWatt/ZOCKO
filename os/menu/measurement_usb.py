"""Privileged setup of a session-only ASCHORBIT output directory.

Called only under both game-stick locks. Never accept names, paths, report
contents or device identities from the kiosk. Only the private view changes
access mode, after the public ROMs bind has inherited its own read-only flag.
"""
import ctypes
import fcntl
import os
import stat

import rom_usb as rom
import usb_update as usb

REMOUNT = 32
FOLDER = ("ZOCKO-MESSUNGEN", "ASCHORBIT")
PROTECTION = {b"nosuid", b"noexec", b"nodev", b"nosymfollow"}
DENIED = "Messordner nicht beschreibbar. Prüfe Schreibschutz und freien Platz auf dem Spielestick."


def _require(ok, message=rom.CHANGED):
    if not ok:
        raise usb.Error(message)


def _identity(fd, device):
    st = os.fstat(fd)
    _require(stat.S_ISBLK(st.st_mode) and st.st_rdev == device.number and rom._present(device))
    _require(int.from_bytes(fcntl.ioctl(fd, usb._BLKGETDISKSEQ, bytes(8)), "little") == device.sequence)


def _writable(sites, path, device):
    site = sites.get(path)
    number = f"{os.major(device.number)}:{os.minor(device.number)}".encode()
    _require(site and site[1] == number and PROTECTION <= site[2]
             and b"rw" in site[2] and b"ro" not in site[2])
    return site[0]


def _prepare(volume):
    current = volume
    disk = volume.lstat().st_dev
    for part in FOLDER:
        current = current / part
        # The ancestor of the entire volume is root-only. FAT and exFAT have
        # no symlinks. Reject wrong types, mounts and FAT short-name aliases.
        current.mkdir(mode=0o700, exist_ok=True)
        st = current.lstat()
        _require(stat.S_ISDIR(st.st_mode) and st.st_dev == disk, DENIED)
        with os.scandir(current.parent) as entries:
            for index, entry in enumerate(entries):
                _require(index < 4096, DENIED)
                if entry.name == part:
                    break
            else:
                raise usb.Error(DENIED)
    return current


def publish(fd, device, fs):
    public, volume, target = rom.ROOT, rom._private(), rom._reports()
    sites = rom._mounts()
    private_id = rom._verified_id(sites, volume, device)
    games_id = rom._verified_id(sites, public, device)
    _require(private_id and games_id and target not in sites and PROTECTION <= sites[public][2])
    rom._folder(target, 0o700)
    with os.scandir(target) as entries:
        _require(next(entries, None) is None)
    _identity(fd, device)
    libc = ctypes.CDLL(None)
    flags = (usb._READ_ONLY & ~1) | REMOUNT
    _require(not libc.mount(f"/proc/self/fd/{fd}".encode(), bytes(volume), fs,
                            ctypes.c_ulong(flags), None), DENIED)
    sites = rom._mounts()
    _require(_writable(sites, volume, device) == private_id)
    _require(rom._verified_id(sites, public, device) == games_id)
    _identity(fd, device)
    rom._check_volume(volume)
    try:
        folder = _prepare(volume)
    except OSError:
        raise usb.Error(DENIED) from None
    _require(not libc.mount(bytes(folder), bytes(target), None, ctypes.c_ulong(rom.MS_BIND), None), DENIED)
    sites = rom._mounts()
    _writable(sites, target, device)
    _require(rom._verified_id(sites, public, device) == games_id)
    _identity(fd, device)


def switch(current, sites, enabled):
    """Revalidate the selected disk from scratch, never fall back to another."""
    device, _, fingerprint = current
    rom._detach(sites)
    # _publish rechecks physical USB ancestry, mount exclusions, block
    # identity, filesystem, disk sequence, and optional volume fingerprint.
    fd = os.open(usb.DEV / device.name, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
    try:
        try:
            return rom._publish(fd, device, fingerprint, measurements=enabled)
        except (usb.Error, OSError):
            # A write-protected stick can still operate as a game library.
            if enabled and not rom._mounts() and rom._present(device):
                rom._active = rom._publish(fd, device, fingerprint)
            raise
    finally:
        os.close(fd)
