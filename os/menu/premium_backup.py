"""Private, unprivileged .zsave history. Entitlement is checked by the launcher.

No target URLs, filenames, account data or commands cross the API. A sync
folder is a local destination only. Its external client owns replication.
"""
from contextlib import contextmanager, ExitStack, suppress
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import threading
import time

import downloads
import rom_delete as safe

USER = 1000
HOME = Path.home()
USB = Path("/run/zocko-backup/usb")
AUTOMOUNT = Path("/run/media/zocko/ZOCKOBACKUP")
NAS = Path("/run/zocko-backup/nas")
MOUNTS = Path("/proc/self/mountinfo")
BLOCK = Path("/sys/dev/block")
BOOT = Path("/run/disk")
STORE = "ZOCKO-Saves-v1"
LABELS = {"local": "Auf diesem Gerät", "usb": "USB", "nas": "NAS", "cloud": "Sync-Ordner"}
LOCKS = {key: threading.Lock() for key in LABELS}
LIMIT, TITLES, MAX_BYTES = 5, 128, 2 << 20
TOKEN = re.compile(r"[0-9]{13}-[a-f0-9]{64}")
BAD = "Die Sicherung passt nicht zum Spiel oder ist beschädigt."
MISSING = "Sicherungsziel nicht bereit. Bitte die Verbindung prüfen."
FULL = "Nicht genug Platz für eine sichere neue Kopie."
INVALID = "Bitte das Spiel und das Sicherungsziel erneut auswählen."
# Version words and sizes from the five OS builds in retro/cores.js. A future
# core revision needs its own verified snapshot shape before it can opt in.
BINARY = {
    "gbc": ("mgba-0.10.5", 202752, "03004000"),
    "gba": ("mgba-0.10.5", 528384, "07000001"),
    **{s: ("totalsms-8b51c351", 94612, "6a5e0200") for s in ("sms", "sg1000", "gamegear")},
}
LIGHT = "039da60bc3e183e3fbf177d648cb47cf39224be09a0300341d740c0fd5aef9aa"


class Refused(Exception):
    pass


def _check(ok, message=BAD):
    if not ok:
        raise Refused(message)


def _decode(text, maximum):
    _check(isinstance(text, str) and len(text) <= 4 * ((maximum + 2) // 3))
    raw = base64.b64decode(text, validate=True)
    _check(len(raw) <= maximum and base64.b64encode(raw).decode() == text)
    return raw


def _unique(pairs):
    result = dict(pairs)
    _check(len(result) == len(pairs))
    return result


def _verify(raw, system, digest):
    # Check the exact JS UTF-8 bytes before the final checksum member. Re-encoding
    # a parsed object in Python can change float formatting in the GB sound state.
    _check(0 < len(raw) <= MAX_BYTES)
    record = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique)
    _check(type(record) is dict and list(record) == ["format", "version", "system", "rom", "state", "checksum"])
    _check(record["format"] == "ZOCKO" and type(record["version"]) is int and record["version"] == 1
           and record["system"] == system and _decode(record["rom"], 32).hex() == digest)
    checksum = _decode(record["checksum"], 32)
    suffix = b',"checksum":"' + base64.b64encode(checksum) + b'"}'
    _check(raw.endswith(suffix) and hashlib.sha256(raw[:-len(suffix)] + b"}").digest() == checksum)
    state = record["state"]
    _check(type(state) is dict)
    if system == "gb":
        _check(set(state) == {"version", "cycles", "arrays", "parts"} and type(state["version"]) is int
               and state["version"] == 1 and type(state["cycles"]) is int and 0 <= state["cycles"] < 128)
        arrays, parts = state["arrays"], state["parts"]
        _check(type(arrays) is list and len(arrays) == 4 and type(parts) is list and len(parts) == 12)
        _check([len(_decode(value, 131072)) for value in arrays[:3]] == [12, 65536, 92160])
        _check(len(_decode(arrays[3], 131072)) in (0, 2048, 8192, 32768, 65536, 131072))
        _check(all(type(row) is list and len(row) <= 128 and
                   all(type(value) in (bool, int, float) and abs(value) < 2**48 for value in row)
                   for row in parts))
    else:
        version, size, header = BINARY[system]
        _check(set(state) == {"format", "data"} and state["format"] == system + "-" + version)
        content = _decode(state["data"], size)
        _check(len(content) == size and content[:4].hex() == header)


def _external(target):
    """Match only fixed mount sites. Never use a directory left after unmount."""
    paths = (USB, AUTOMOUNT) if target == "usb" else (NAS,)
    mounts = [line.split() for line in MOUNTS.read_bytes().splitlines()]
    matching = [(p, fields) for p in paths for fields in mounts if len(fields) >= 10 and fields[4] == bytes(p)]
    _check(len(matching) == 1, MISSING)
    path, fields = matching[0]
    kind = fields[fields.index(b"-") + 1]
    flags = set(fields[5].split(b","))
    _check({b"rw", b"noexec", b"nodev", b"nosuid"} <= flags and b"ro" not in flags, MISSING)
    _check(not any(len(row) > 4 and row[4].startswith(bytes(path) + b"/") for row in mounts), MISSING)
    managed = False
    if target == "usb":
        _check(kind in (b"vfat", b"exfat", b"ext4") and
               sum(len(row) > 2 and row[2] == fields[2] for row in mounts) == 1, MISSING)
        node = (BLOCK / fields[2].decode("ascii")).resolve(strict=True)
        disk = node.parent if (node / "partition").is_file() else node
        _check(any(re.fullmatch(r"usb[0-9]+", part) for part in disk.parts)
               and disk.name != BOOT.read_text().strip(), MISSING)
        managed = path == USB and fields[3] == b"/ZOCKO-BACKUP"
    else:
        _check(kind in (b"cifs", b"smb3", b"nfs", b"nfs4"), MISSING)
    return path, int(fields[0]), fields[2], managed


def _directory(stack, parent, name, mount=None, create=False):
    if create:
        try:
            os.mkdir(name, 0o700, dir_fd=parent)
        except FileExistsError:
            pass
        else:
            os.fsync(parent)
    fd = os.open(name, downloads.DIR, dir_fd=parent)
    stack.callback(os.close, fd)
    _check(mount is None or safe._mount(fd) == mount, MISSING)
    return fd


@contextmanager
def _target(target, create=False, probe=False):
    external = target in ("usb", "nas")
    if external:
        site = _external(target)
        path, mount, device, _ = site
    else:
        path = HOME
    with ExitStack() as stack:
        fd = _directory(stack, None, "/")
        for part in path.parts[1:]:
            fd = _directory(stack, fd, part)
        info = os.fstat(fd)
        if external:
            number = f"{os.major(info.st_dev)}:{os.minor(info.st_dev)}".encode()
            _check(number == device and safe._mount(fd) == mount, MISSING)
        else:
            _check(info.st_uid == os.getuid() and not info.st_mode & 0o022, MISSING)
            mount = safe._mount(fd)
            parts = (".local", "share", "zocko", "Backups") if target == "local" else ("ZOCKO", "Cloud")
            for name in parts:
                try:
                    fd = _directory(stack, fd, name, mount, create and target == "local")
                except FileNotFoundError:
                    if target == "local" and not create and not probe:
                        yield None, mount
                        return
                    if target != "local" or create:
                        raise
                    break
                info = os.fstat(fd)
                _check(info.st_uid == os.getuid() and not info.st_mode & 0o022, MISSING)
            if target == "cloud":
                with _file(fd, ".zocko-sync", 32) as (_, raw):
                    _check(raw.strip() == b"ZOCKO-SYNC-1", MISSING)
        _check(not os.fstatvfs(fd).f_flag & os.ST_RDONLY and os.access(".", os.W_OK | os.X_OK, dir_fd=fd), MISSING)
        yield fd, mount
        if external:
            _check(_external(target) == site, MISSING)


@contextmanager
def _file(folder, name, limit):
    before = os.stat(name, dir_fd=folder, follow_symlinks=False)
    _check(stat.S_ISREG(before.st_mode) and before.st_nlink == 1 and before.st_uid == os.getuid())
    with os.fdopen(os.open(name, downloads.READ, dir_fd=folder), "rb") as stream:
        fd = stream.fileno()
        info = os.fstat(fd)
        _check(safe.stamp(before) == safe.stamp(info)
               and safe._mount(folder) == safe._mount(fd) and 0 < info.st_size <= limit)
        raw = stream.read(limit + 1)
        _check(len(raw) == info.st_size and safe.stamp(info) == safe.stamp(os.fstat(fd)))
        yield fd, raw


def _available(target):
    row = dict(id=target, label=LABELS[target], managed=False, available=False, detail=MISSING)
    try:
        if target in ("usb", "nas"):
            # Avoid contacting a mounted but sleeping NAS merely to show a menu.
            row["managed"] = _external(target)[3]
        else:
            with _target(target, probe=True):
                pass
        row.update(available=True, detail={"local": "Gleiche Karte oder SSD wie GALAXIO.",
                   "usb": "Separater USB-Speicher.", "nas": "Freigabe eingehängt. Zugriff wird beim Sichern geprüft.",
                   "cloud": "Lokaler Ordner. Nur der externe Sync-Dienst überträgt Dateien."}[target])
    except (OSError, ValueError, Refused, RuntimeError, IndexError):
        if target == "cloud":
            row["detail"] = "Eigenen Sync-Ordner zuerst einrichten."
        if target == "usb":
            # A physically unplugged device may still need a clean unmount.
            with suppress(OSError):
                row["managed"] = any(len(parts) > 5 and parts[4] == bytes(USB)
                                     and parts[3] == b"/ZOCKO-BACKUP"
                                     for parts in map(bytes.split, MOUNTS.read_bytes().splitlines()))
    return row


def _names(fd, pattern, maximum):
    names = []
    with os.scandir(fd) as entries:
        for i, entry in enumerate(entries):
            _check(i < maximum + 32, FULL)
            if re.fullmatch(pattern, entry.name):
                names.append(entry.name)
                _check(len(names) <= maximum, FULL)
    return sorted(names, reverse=True)


def _token(game, date, raw):
    return date + "-" + hashlib.sha256(game.encode() + b":" + date.encode() + b":" + raw).hexdigest()


def _history(folder, game, system, digest):
    history = []
    for name in _names(folder, TOKEN.pattern + r"\.zsave", LIMIT + 1):
        token = name[:-6]
        try:
            with _file(folder, name, MAX_BYTES) as (_, raw):
                _check(_token(game, token[:13], raw) == token)
                _verify(raw, system, digest)
                history.append(dict(token=token, date=int(token[:13]), size=len(raw)))
        except (Refused, OSError, ValueError, TypeError, RecursionError):
            continue  # Never offer or delete a damaged, foreign or inaccessible file.
    return history


def _publish(folder, game, date, raw):
    # Exclusive creation works on FAT and network shares without hard links.
    # An interrupted copy cannot pass the size and content checks in _history.
    token = _token(game, date, raw)
    name = token + ".zsave"
    fd = os.open(name, os.O_CREAT | os.O_EXCL | os.O_RDWR | os.O_NOFOLLOW, 0o600, dir_fd=folder)
    with os.fdopen(fd, "w+b") as output:
        try:
            output.write(raw)
            output.flush()
            os.fsync(fd)
            output.seek(0)
            _check(output.read(MAX_BYTES + 1) == raw)
            os.fsync(folder)
        except BaseException:
            with suppress(OSError, safe.Refused):
                safe.remove_file(folder, name, fd)
            raise
    return dict(token=token, date=int(date), size=len(raw))


def _trim(folder, game, history):
    # Recover a complete sixth copy left by a power cut too. Require the
    # newest version to still exist by name before removing the oldest one.
    if len(history) <= LIMIT:
        return
    newest = history[0]["token"]
    with _file(folder, newest + ".zsave", MAX_BYTES) as (_, saved):
        _check(_token(game, newest[:13], saved) == newest)
    for row in history[LIMIT:]:
        token = row["token"]
        with _file(folder, token + ".zsave", MAX_BYTES) as (fd, saved):
            _check(_token(game, token[:13], saved) == token)
            safe.remove_file(folder, token + ".zsave", fd)
        os.fsync(folder)
    del history[LIMIT:]


def _operation(data, game, system, digest, raw, target):
    write = raw is not None
    with _target(target, write) as (root, mount), ExitStack() as stack:
        if root is None:
            _check(data["action"] == "backup-list", MISSING)
            return dict(ok=True, items=[], limit=LIMIT)
        try:
            base = _directory(stack, root, STORE, mount, write)
            if write:
                known = _names(base, r"[a-f0-9]{64}", TITLES)
                _check(game in known or len(known) < TITLES, FULL)
            folder = _directory(stack, base, game, mount, write)
        except FileNotFoundError:
            if data["action"] == "backup-list":
                return dict(ok=True, items=[], limit=LIMIT)
            raise
        if data["action"] == "backup-read":
            token = data["token"]
            with _file(folder, token + ".zsave", MAX_BYTES) as (_, saved):
                _check(_token(game, token[:13], saved) == token)
                _verify(saved, system, digest)
                return dict(ok=True, token=token, date=int(token[:13]), size=len(saved),
                            file=base64.b64encode(saved).decode())
        history = _history(folder, game, system, digest)
        if write:
            _trim(folder, game, history)
            latest = history[0] if history else None
            if latest and _token(game, latest["token"][:13], raw) == latest["token"]:
                return dict(ok=True, items=history[:LIMIT], limit=LIMIT, unchanged=True, **latest)
            _check(len(_names(folder, TOKEN.pattern + r"\.zsave", LIMIT + 1)) <= LIMIT,
                   "Mindestens eine Sicherung ist nicht lesbar. Bitte den Zielordner prüfen.")
            _check(downloads.space(folder)[0] >= downloads.RESERVE + len(raw), FULL)
            date = str(max(time.time_ns() // 1_000_000, (latest["date"] + 1) if latest else 0))
            _check(re.fullmatch("[0-9]{13}", date), "Bitte die Systemzeit prüfen.")
            history.insert(0, _publish(folder, game, date, raw))
            _trim(folder, game, history)
            return dict(ok=True, items=history[:LIMIT], limit=LIMIT, unchanged=False, **history[0])
        return dict(ok=True, items=history[:LIMIT], limit=LIMIT)


def handle(data):
    if (os.getuid() != USER or os.geteuid() != USER or type(data) is not dict
            or not all(isinstance(value, str) for value in data.values())):
        return {"ok": False, "error": INVALID}
    try:
        if data == {"action": "backup-targets"}:
            return dict(ok=True, targets=[_available(t) for t in LABELS], limit=LIMIT)
        action, target = data.get("action"), data.get("target")
        extra = {"backup-write": {"file"}, "backup-read": {"token"}, "backup-list": set()}
        _check(action in extra and target in LABELS and
               set(data) - {"player"} == {"action", "target", "id", "system"} | extra[action], INVALID)
        player = data.get("player")
        _check(player is None or player in ("1", "2", "3", "4"), INVALID)
        system, title = data["system"], data["id"]
        # JSNES serialises mapped program and graphics banks. Never send these snapshots.
        _check(system in ("gb", *BINARY), INVALID)
        if title == "demo:lichtspur" and system == "gb":
            digest = LIGHT
        else:
            _check(re.fullmatch("cart:[a-f0-9]{64}", title), INVALID)
            digest = title[5:]
        scope = f"player:{player}:" if player else ""
        game = hashlib.sha256((scope + system + ":" + title).encode()).hexdigest()
        if action == "backup-read":
            _check(TOKEN.fullmatch(data["token"]), INVALID)
        lock = LOCKS[target]
        _check(lock.acquire(blocking=False), "Sicherung läuft bereits. Bitte kurz warten.")
        try:
            raw = _decode(data["file"], MAX_BYTES) if action == "backup-write" else None
            if raw is not None:
                _verify(raw, system, digest)
            return _operation(data, game, system, digest, raw, target)
        finally:
            lock.release()
    except Refused as exc:
        return {"ok": False, "error": str(exc)}
    except (OSError, ValueError, TypeError, RuntimeError, IndexError, safe.Refused):
        return {"ok": False, "error": "Sicherung nicht verfügbar. Prüfe Speicher, Verbindung und Datei."}
