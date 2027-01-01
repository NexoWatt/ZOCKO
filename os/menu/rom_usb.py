"""One read-only USB library. Only the kiosk scans games or launches emulators."""
import ctypes
import fcntl
import hashlib
import os
from pathlib import Path
import re
import stat
import tempfile
import threading

import ota
import usb_update as usb

ROOT = Path("/run/zocko-games/ROMs")
OS_ID = Path("/etc/zocko-id")
RECORD = "usb-games.json"
LOCK = threading.Lock()
_active = None
_restored = False
BUSY = "Beende zuerst alle Spiele, Apps und Browserfenster."
UPDATE = "Schließe zuerst das Softwareupdate oder den laufenden Import ab."
SYSTEM = "Bitte ein USB-Laufwerk ohne Startsystem oder USB-Update verwenden."
EJECT = "USB-Laufwerk noch in Benutzung. Beende die Spiele und versuche es erneut."
CHANGED = "USB-Laufwerk entfernt oder gewechselt. Bitte erneut verbinden."
UNREADABLE = "USB-Laufwerk nicht lesbar. Bitte FAT32 oder exFAT verwenden."
OTHER = "Das gespeicherte USB-Laufwerk fehlt. Zum Wechseln zuerst die Zuordnung löschen."
MS_BIND = 4096
UMOUNT_NOFOLLOW = 8


def _private():
    return ROOT.parent / ".private" / "volume"


def _reports():
    return ROOT.parent / "Messungen"


def _mounts():
    """Only our fixed mount sites, including leftovers after a service restart."""
    sites = {}
    paths = {bytes(p): p for p in (ROOT, _private(), _reports())}
    for line in usb.MOUNTS.read_bytes().splitlines():
        fields = line.split()
        if len(fields) >= 5 and any(fields[4].startswith(p + b"/") for p in paths):
            raise usb.Error(CHANGED)
        if len(fields) < 10 or fields[4] not in paths:
            continue
        path = paths[fields[4]]
        if path in sites or line.partition(b" - ")[2].split(b" ", 1)[0] not in (b"vfat", b"exfat"):
            raise usb.Error("Unerwarteter Datenträger am Spieleordner. Bitte neu starten.")
        sites[path] = (fields[0], fields[2], set(fields[5].split(b",")))
    return sites


def _folder(path, mode):
    path.mkdir(mode=mode, exist_ok=True)
    st = path.lstat()
    if not stat.S_ISDIR(st.st_mode) or st.st_uid != os.geteuid() or st.st_mode & 0o022:
        raise usb.Error("Der USB-Spieleordner ist nicht sicher. Bitte neu starten.")
    path.chmod(mode)  # The root service's umask is 077.


def _unmount(path):
    # No lazy unmount. An open file must prevent the "safe to remove" reply.
    if ctypes.CDLL(None).umount2(bytes(path), UMOUNT_NOFOLLOW):
        raise usb.Error(EJECT)


def _detach(sites):
    global _active
    for path in (_reports(), ROOT, _private()):
        if path in sites:
            _unmount(path)
    _active = None
    (ROOT.parent / "medium").unlink(missing_ok=True)


def _present(device):
    try:
        disk = usb.BLOCK / device.disk
        node = disk if device.name == device.disk else disk / device.name
        return (int((disk / "diskseq").read_text()) == device.sequence
                and usb._number(node) == device.number)
    except (OSError, ValueError):
        return False


def _verified_id(sites, path, device):
    site = sites.get(path)
    number = f"{os.major(device.number)}:{os.minor(device.number)}".encode()
    if (not site or site[1] != number or not _present(device)
            or b"rw" in site[2] or not {b"ro", b"nosuid", b"nodev", b"noexec"} <= site[2]):
        return None
    return site[0]


def _check_volume(volume):
    # Only inspect the root for system/update markers. No recursive scan as root.
    with os.scandir(volume) as entries:
        for index, entry in enumerate(entries):
            name = entry.name.casefold()
            if index >= 4096:
                raise usb.Error("Zu viele Dateien im Hauptordner des USB-Laufwerks.")
            if (name in {"efi", "bootmgr", "syslinux.cfg", "cmdline.txt", "kernel_2712.img",
                         "start4.elf", "config.txt", "vmlinuz", "initramfs"}
                    or name.endswith((".ota.zip", ".ota.zip.sig"))):
                raise usb.Error(SYSTEM)
    source = volume / "ROMs"
    try:
        info = source.lstat()
    except FileNotFoundError:
        raise usb.Error("Auf dem USB-Laufwerk fehlt der Ordner ROMs.") from None
    if not stat.S_ISDIR(info.st_mode) or info.st_dev != volume.stat().st_dev:
        raise usb.Error("Auf dem USB-Laufwerk fehlt der Ordner ROMs.")
    return source


def _fingerprint(device, fs, header):
    # VolumeSerialNumber (exFAT boot sector) / BS_VolID (FAT32 EBPB).
    # Names and diskseq change after a reboot. Keep only a local digest,
    # never put a USB serial number or path in the status response.
    if fs == b"vfat" and header[66] not in (0x28, 0x29):
        return None  # No extended boot signature guaranteeing a volume ID.
    offset = 100 if fs == b"exfat" else 67
    serial = header[offset:offset + 4]
    if serial in (bytes(4), b"\xff" * 4):
        return None
    try:
        disk = usb.BLOCK / device.disk
        node = disk if device.name == device.disk else disk / device.name
        sectors = int((node / "size").read_text())
        if sectors <= 0:
            return None
        values = [b"zocko-usb-v1", fs, serial, str(sectors).encode()]
        for parent in disk.resolve(strict=True).parents:
            if re.fullmatch(r"[0-9]+-[0-9]+(?:[.][0-9]+)*", parent.name):
                for key in ("idVendor", "idProduct", "serial"):
                    try:
                        values.append((parent / key).read_bytes().strip())
                    except FileNotFoundError:
                        values.append(b"")
                break
        return hashlib.sha256(b"\0".join(values)).hexdigest()
    except (OSError, ValueError):
        return None  # Manual use remains available without a stable identity.


def _remembered():
    # A corrupt record must never authorize a different drive. Allow the user
    # to clear it explicitly. The root-owned OTA store writes JSON atomically.
    try:
        fd = os.open(ota.STATE / RECORD, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
        try:
            st = os.fstat(fd)
            if stat.S_ISREG(st.st_mode) and st.st_uid == os.geteuid() and not st.st_mode & 0o077:
                value = os.read(fd, 67)
                if re.fullmatch(b'"[a-f0-9]{64}"', value):
                    return value[1:-1].decode("ascii")
        finally:
            os.close(fd)
    except FileNotFoundError:
        return None
    except OSError:
        pass
    return ""


def _session_marker(mount_id, fingerprint):
    # The unprivileged kiosk checks the mount ID before using this digest
    # for stable game identifiers. Never publish USB serials or a device path.
    fd, temporary = tempfile.mkstemp(dir=ROOT.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(mount_id + b" " + fingerprint.encode("ascii") + b"\n")
            os.fchown(fd, -1, 1000)
            os.fchmod(fd, 0o440)
        os.replace(temporary, ROOT.parent / "medium")
    finally:
        Path(temporary).unlink(missing_ok=True)


def _identify(fd, device):
    st = os.fstat(fd)
    if not stat.S_ISBLK(st.st_mode) or st.st_rdev != device.number:
        raise usb.Error(CHANGED)
    seq = fcntl.ioctl(fd, usb._BLKGETDISKSEQ, bytes(8))
    if int.from_bytes(seq, "little") != device.sequence or device not in usb.devices():
        raise usb.Error(CHANGED)
    header = os.pread(fd, 512, 0)
    fs = usb._filesystem(header)
    if not fs or (fs == b"vfat" and header[82:90] != b"FAT32   "):
        return None, None
    return fs, _fingerprint(device, fs, header)


def _publish(fd, device, expected, *, measurements=False):
    fs, fingerprint = _identify(fd, device)
    if not fs:
        raise usb.Error(UNREADABLE)

    if expected is not None and (not expected or fingerprint != expected):
        raise usb.Error(OTHER)

    # The kiosk may only traverse the ROMs bind. All other folders remain
    # behind a root-only parent, including during validation and on failures.
    volume = _private()
    # launcher.directory opens each ancestor O_RDONLY as the kiosk user.
    # Only the public bind and its marker are visible, .private stays 0700.
    _folder(ROOT.parent, 0o755)
    _folder(volume.parent, 0o700)
    _folder(volume, 0o700)
    _folder(ROOT, 0o700)
    (ROOT.parent / "medium").unlink(missing_ok=True)
    libc = ctypes.CDLL(None)
    if libc.mount(f"/proc/self/fd/{fd}".encode(), bytes(volume), fs, ctypes.c_ulong(usb._READ_ONLY),
                  b"uid=1000,gid=1000,dmask=0077,fmask=0177"):
        raise usb.Error(UNREADABLE)
    try:
        try:
            if not _verified_id(_mounts(), volume, device):
                raise usb.Error(CHANGED)
            source = _check_volume(volume)
            # A Linux bind inherits the source's read-only and security flags.
            if libc.mount(bytes(source), bytes(ROOT), None, ctypes.c_ulong(MS_BIND), None):
                raise usb.Error(UNREADABLE)
            if measurements:
                import measurement_usb
                measurement_usb.publish(fd, device, fs)
        finally:
            _unmount(volume)
        mount_id = _verified_id(_mounts(), ROOT, device)
        if not mount_id:
            raise usb.Error(CHANGED)
        if fingerprint:
            _session_marker(mount_id, fingerprint)
        return device, mount_id, fingerprint
    except Exception:
        for path in (_reports(), ROOT):
            if path in _mounts():
                _unmount(path)
        raise


def _select(devices, expected):
    """Resolve extra partitions privately. Never publish a trial mount."""
    if len(devices) == 1:
        return devices[0]
    if len(devices) > 16:
        raise usb.Error("Zu viele USB-Partitionen. Bitte nur den Spielestick verbinden.")
    if len(set(devices)) != len(devices):
        raise usb.Error(CHANGED)
    chosen = None
    problem = OTHER if expected is not None else UNREADABLE
    for device in devices:
        fd = os.open(usb.DEV / device.name, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
        try:
            fs, fingerprint = _identify(fd, device)
        finally:
            os.close(fd)
        if not fs or (expected is not None and fingerprint != expected):
            continue
        # Reuse the OS's short-lived read-only staging mount. Only inspect
        # the root, never scan games or read passes from unselected volumes.
        with usb._mounted(device) as root:
            if root is None:
                raise usb.Error(CHANGED)
            try:
                _check_volume(root)
            except usb.Error as exc:
                problem = str(exc)
                continue
        if chosen is not None:
            if chosen.disk == device.disk:
                raise usb.Error("Mehrere Spielepartitionen auf einem Laufwerk. Bitte nur eine mit ROMs verwenden.")
            raise usb.Error("Mehrere USB-Laufwerke mit ROMs erkannt. Bitte nur einen Spielestick anschließen.")
        chosen = device
    if tuple(devices) != tuple(usb.devices()):
        raise usb.Error(CHANGED)
    if chosen is None:
        raise usb.Error(problem)
    return chosen


def _attach(expected):
    if expected == "":
        raise usb.Error("Die USB-Zuordnung ist ungültig. Bitte zuerst die Zuordnung löschen.")
    devices = usb.devices()  # USB ancestry, no boot disk, mounted devices or holders.
    if not devices:
        raise usb.Error("Kein freies USB-Laufwerk gefunden. Verwende FAT32 oder exFAT.")
    device = _select(devices, expected)
    fd = os.open(usb.DEV / device.name, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
    try:
        return _publish(fd, device, expected)
    finally:
        os.close(fd)


def _run(action, updates):
    global _active, _restored
    try:
        with LOCK:
            expected = _remembered()
            sites = _mounts()
            valid = _active is not None and _verified_id(sites, ROOT, _active[0]) == _active[1]

            def status():
                result = {"ok": True, "active": valid, "remembered": expected is not None}
                if valid and _reports() in _mounts():
                    result["measurements"] = True
                return result

            if action == "restore":
                if _restored or expected is None:
                    action = "status"
                if updates and updates.ok:
                    _restored = True
            if action == "status" and (valid or (not sites and _active is None)):
                return status()
            if action in ("open", "restore") and valid:
                return status()
            if not updates or updates.busy:
                raise usb.Error(UPDATE)
            if action in ("open", "remember", "restore", "measure-on", "measure-off") and (
                    not updates.ok or any((ota.STATE / key).exists() for key in ("ready", "trial", "pending"))):
                raise usb.Error(UPDATE)
            if action == "remember":
                if not valid:
                    raise usb.Error("Verbinde zuerst das gewünschte USB-Laufwerk.")
                if not _active[2]:
                    raise usb.Error("Das USB-Laufwerk hat keine eindeutige Kennung. Verbinde es bei Bedarf manuell.")
                expected = _active[2]
                ota.save_record(RECORD, expected)
                return status()
            if action == "forget":
                ota.forget_record(RECORD)
                expected = None
                return status()  # A running game keeps its read-only mount.

            with OS_ID.open("rb") as session:
                try:
                    fcntl.flock(session, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    raise usb.Error(BUSY) from None
                if action in ("measure-on", "measure-off"):
                    if not valid:
                        raise usb.Error(CHANGED)
                    enabled = action == "measure-on"
                    if enabled != (_reports() in sites):
                        import measurement_usb
                        _active = measurement_usb.switch(_active, sites, enabled)
                    return status()
                if sites or _active is not None:
                    _detach(sites)
                    valid = False
                    if action == "open":
                        raise usb.Error(CHANGED)  # Never silently open a replacement.
                if action == "eject":
                    ota.forget_record(RECORD)
                    expected = None
                elif action in ("open", "restore"):
                    _active = _attach(expected)
                    valid = True
                return status()
    except usb.Error as exc:
        return {"ok": False, "error": str(exc)}
    except (OSError, ValueError):
        return {"ok": False, "error": "USB-Laufwerk oder gespeicherte Zuordnung nicht verfügbar."}


def restore(updates):
    """Called after the OS health check. Never expose this action to the kiosk."""
    return _run("restore", updates).get("active", False)


def handle(request, updates):
    if (type(request) is dict and os.getuid() == os.geteuid() == 0):
        if request == {"action": "rom-usb-measure-on", "confirm": "yes"}:
            return _run("measure-on", updates)
        if request == {"action": "rom-usb-measure-off"}:
            return _run("measure-off", updates)
    for action in ("open", "eject", "status", "remember", "forget"):
        if request == {"action": "rom-usb-" + action}:
            return _run(action, updates)
    return {"ok": False, "error": "Ungültige USB-Aktion."}
