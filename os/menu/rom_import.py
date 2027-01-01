"""Explicit USB/boot-volume ROM import. The root service only reads source files.

The writer gets individual read-only descriptors over a private socket. It
runs as the kiosk user, uses a fixed destination and publishes no partial files.
"""
from contextlib import contextmanager, suppress
from dataclasses import dataclass
import errno
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import socket
import stat
import subprocess
import sys
import threading
import time

if __name__ == "__main__":
    # -I drops the script directory. Only load siblings of our immutable script.
    sys.path.insert(0, str(Path(__file__).resolve().parent))
import downloads
import usb_update as usb

USER = 1000
ARCH = os.uname().machine
HOME = Path("/home/zocko")
DATA = Path("/data")
BOOT = Path("/media/zocko")
MEDIUM = Path("/run/medium")
OS_ID = Path("/etc/zocko-id")
CATALOG = Path(__file__).with_name("catalog.json")
RESERVE = 1536 << 20
BLOCK = 1 << 20
DIR = os.O_DIRECTORY | os.O_RDONLY | os.O_NOFOLLOW
READ = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
LIMIT, MAX_FILES, DEPTH = 8192, 2048, 4
# Exclude executable programs and descriptors that can reference other paths.
SKIP = {"exe", "elf", "3dsx", "prg", "scummvm", "dosz", "cue", "m3u", "gdi"}
ALIASES = {"ps1": "psx", "playstation": "psx", "playstation 2": "ps2", "nintendo 64": "n64",
           "chip-8": "chip8", "super-chip": "schip"}
CHANGED = "Quelle entfernt oder geändert. Bitte erneut suchen."
FULL = "Zu wenig Platz für die neuen Spiele und 1,5 GiB Reserve. Prüfe System → Speicherplatz."
FAILED = "Import unterbrochen. Prüfe Datenträger, Speicher und Spielordner. Bereits kopierte Dateien bleiben erhalten."


class Error(Exception):
    """Fixed messages only. The API never exposes filenames or user paths."""


def check(ok, message=FAILED):
    if not ok:
        raise Error(message)


@dataclass(frozen=True)
class Item:
    parts: tuple
    size: int
    modified: int
    sample: bytes


def systems():
    data = json.loads(CATALOG.read_bytes())
    return {entry["id"]: set(entry["ext"]) - SKIP for entry in data["systems"]
            if re.fullmatch("[a-z0-9_-]+", entry["id"])}


def allowed(parts, catalog):
    if not 2 <= len(parts) <= DEPTH + 2 or not all(downloads.safe(p) for p in parts):
        return False
    key = parts[0].lower()
    extension = Path(parts[-1]).suffix[1:].lower()
    return extension in catalog.get(ALIASES.get(key, key), ())


@contextmanager
def directory(root, parts, create=False):
    """Descend from a pinned directory, never following symlinks or other filesystems."""
    dev = os.fstat(root).st_dev
    fd = os.dup(root)
    try:
        for name in parts:
            check(downloads.safe(name))
            if create:
                with suppress(FileExistsError):
                    os.mkdir(name, 0o700, dir_fd=fd)
                    os.fsync(fd)
            child = os.open(name, DIR, dir_fd=fd)
            os.close(fd)
            fd = child
            check(os.fstat(fd).st_dev == dev)
        yield fd
    finally:
        os.close(fd)


@contextmanager
def rom_root(volume):
    check(volume is not None, CHANGED)
    fd = os.open(volume, DIR)
    try:
        with directory(fd, ("ROMs",)) as root:
            yield root
    finally:
        os.close(fd)


def card():
    # The boot partition is mounted read-only by setup. Never mount, remount
    # or derive an arbitrary device from client data.
    prefix = MEDIUM.read_text().strip()
    check(re.fullmatch(r"/dev/(?:mmcblk[0-9]+p|nvme[0-9]+n[0-9]+p|sd[a-z]+|vd[a-z]+)", prefix), CHANGED)
    device = Path(prefix + "1").lstat()
    check(stat.S_ISBLK(device.st_mode) and BOOT.lstat().st_dev == device.st_rdev
          and os.statvfs(BOOT).f_flag & os.ST_RDONLY, "Die Startpartition ist nicht schreibgeschützt.")
    return ("card", prefix, device.st_rdev)


def card_source():
    """Older PC boot volumes may still contain ROMs. Do not scan or create them."""
    try:
        card()
        with rom_root(BOOT):
            return True
    except (Error, OSError, ValueError):
        return False


def external(stop):
    found = []
    devices = usb.devices()
    check(len(devices) <= 32, "Bitte nur den Datenträger mit den Spielen anschließen.")
    for device in devices:
        stop()
        with usb._mounted(device) as root:
            if root is not None:
                try:
                    with rom_root(root):
                        found.append(device)
                except (FileNotFoundError, NotADirectoryError):
                    pass
    check(found, "Kein ROMs-Ordner auf einem freien USB-Speicher gefunden. Verwende FAT32 oder exFAT.")
    check(len(found) == 1, "Mehrere ROMs-Ordner gefunden. Bitte nur einen USB-Speicher anschließen.")
    return found[0]


@contextmanager
def source(kind, expected, stop):
    if kind == "card":
        identity = card()
        check(expected is None or identity == expected, CHANGED)
        try:
            with rom_root(BOOT) as root:
                yield identity, root
        except FileNotFoundError as exc:
            raise Error("Auf der Startpartition fehlt der Ordner ROMs oder eine Spieldatei.") from exc
    else:
        identity = expected or external(stop)
        check(identity in usb.devices(), CHANGED)
        with usb._mounted(identity) as volume, rom_root(volume) as root:
            yield identity, root


def describe(fd, parts):
    info = os.fstat(fd)
    if not stat.S_ISREG(info.st_mode) or info.st_size <= 0:
        return None
    ext = Path(parts[-1]).suffix[1:].lower()
    sample = os.pread(fd, 512, 0)
    if ext in ("zip", "7z"):
        # Keep supported emulator archives opaque. Nothing is extracted or run.
        if not sample.startswith(b"PK\x03\x04" if ext == "zip" else b"7z\xbc\xaf\x27\x1c"):
            return None
    else:
        try:
            with os.fdopen(os.dup(fd), "rb") as stream:
                downloads.check_header(stream, ext, info.st_size)
        except ValueError:
            return None
    return Item(parts, info.st_size, info.st_mtime_ns, hashlib.sha256(sample).digest())


def inventory(root, stop):
    catalog = systems()
    items = []
    seen = skipped = 0

    def scan(fd, parts):
        nonlocal seen, skipped
        with os.scandir(fd) as entries:
            for entry in entries:
                stop()
                seen += 1
                check(seen <= LIMIT, "Mehr als 8192 Einträge. Teile den Import auf mehrere Durchgänge auf.")
                child = (*parts, entry.name)
                if downloads.safe(entry.name):
                    if entry.is_dir(follow_symlinks=False) and len(parts) <= DEPTH:
                        key = entry.name.lower()
                        if parts or ALIASES.get(key, key) in catalog:
                            with directory(fd, (entry.name,)) as nested:
                                scan(nested, child)
                            continue
                    if entry.is_file(follow_symlinks=False) and allowed(child, catalog):
                        handle = os.open(entry.name, READ, dir_fd=fd)
                        try:
                            check(os.fstat(handle).st_dev == os.fstat(root).st_dev, CHANGED)
                            item = describe(handle, child)
                            if item is not None:
                                items.append(item)
                                check(len(items) <= MAX_FILES, "Mehr als 2048 Spiele. Bitte in kleineren Gruppen kopieren.")
                                continue
                        finally:
                            os.close(handle)
                skipped += 1
    scan(root, ())
    return tuple(sorted(items, key=lambda x: x.parts)), skipped


def exists(home, parts):
    try:
        with directory(home, ("ZOCKO", "ROMs", *parts[:-1])) as fd:
            os.stat(parts[-1], dir_fd=fd, follow_symlinks=False)
        return True
    except FileNotFoundError:
        return False


def free_space(fd):
    usage = os.fstatvfs(fd)
    return usage.f_bavail * usage.f_frsize


def room(fd, needed):
    if free_space(fd) < RESERVE + needed:
        raise OSError(errno.ENOSPC, "space")


def copy_file(home, parts, src, report):
    info = os.fstat(src)
    check(stat.S_ISREG(info.st_mode) and info.st_size > 0)
    room(home, info.st_size)
    with directory(home, ("ZOCKO", "ROMs", *parts[:-1]), True) as dest:
        tmp = os.open(".", os.O_TMPFILE | os.O_RDWR, 0o600, dir_fd=dest)
        with os.fdopen(tmp, "w+b", buffering=0) as output:
            digest = hashlib.sha256()
            position = 0
            while position < info.st_size:
                block = os.pread(src, min(BLOCK, info.st_size - position), position)
                check(block, CHANGED)
                room(dest, len(block))
                check(output.write(block) == len(block))
                position += len(block)
                digest.update(block)
                report("write", position)
            os.fsync(tmp)
            check(downloads.identity(os.fstat(src)) == downloads.identity(info), CHANGED)
            output.seek(0)
            verified = hashlib.sha256()
            for block in iter(lambda: output.read(BLOCK), b""):
                verified.update(block)
                report("verify", position)
            check(verified.digest() == digest.digest() and output.tell() == info.st_size)
            # Finish only after the parent confirms this job is still active.
            report("publish", position)
            with directory(home, ("ZOCKO", "ROMs", *parts[:-1])) as current:
                check(os.path.samestat(os.fstat(dest), os.fstat(current)))
                os.link("/proc/self/fd/" + str(tmp), parts[-1], dst_dir_fd=dest, follow_symlinks=True)
                os.fsync(dest)


def packet(channel, key, value=0):
    channel.sendall(json.dumps([key, value]).encode())


def writer(channel, home):
    """Only unprivileged code below this boundary writes to the user library."""
    catalog = systems()

    def report(key, value):
        packet(channel, key, value)
        if key == "publish":
            check(channel.recv(16) == b"commit")

    while True:
        body, fds, flags, _ = socket.recv_fds(channel, 16384, 1)
        if not body:
            return
        try:
            check(not flags & (socket.MSG_TRUNC | socket.MSG_CTRUNC))
            parts = json.loads(body)
            check(isinstance(parts, list) and allowed(parts, catalog))
            if exists(home, parts):
                result = "skip"
            elif not fds:
                result = "new"
            else:
                copy_file(home, parts, fds[0], report)
                result = "saved"
        except FileExistsError:
            result = "skip"
        except OSError as exc:
            result = "full" if exc.errno in (errno.EDQUOT, errno.ENOSPC) else "error"
        finally:
            for fd in fds:
                os.close(fd)
        packet(channel, result, free_space(home))


def run_writer():
    check(os.getuid() == os.geteuid() == USER and os.getgid() == os.getegid() == USER and not os.getgroups())
    with socket.socket(fileno=int(sys.argv[2])) as channel:
        home = os.open(HOME, DIR)
        try:
            info = os.fstat(home)
            check(info.st_uid == USER and info.st_dev == DATA.lstat().st_dev)
            writer(channel, home)
        finally:
            os.close(home)


@contextmanager
def worker():
    parent, child = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    with parent, child:
        fd = child.fileno()
        process = subprocess.Popen(
            ["/usr/bin/python3", "-I", "-B", str(Path(__file__).resolve()), "--writer", str(fd)],
            pass_fds=(fd,), env={"LANG": "C.UTF-8"}, cwd="/", umask=0o077,
            user=USER, group=USER, extra_groups=[], stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        child.close()
        try:
            parent.settimeout(0.5)
            yield parent
        finally:
            parent.close()
            try:
                process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                process.terminate()
                process.wait()


def exchange(channel, item, stop, progress=None, fd=None):
    stop()
    data = json.dumps(item.parts).encode()
    if fd is None:
        channel.sendall(data)
    else:
        check(socket.send_fds(channel, [data], [fd]) == len(data))
    publishing = False
    while True:
        try:
            raw = channel.recv(128)
        except socket.timeout:
            if not publishing:
                stop()
            continue
        check(raw)
        key, value = json.loads(raw)
        check(type(value) is int and value >= 0)
        if key in ("write", "verify", "publish") and fd is not None:
            stop()
            check(not publishing and value <= item.size)
            progress(key, value)
            if key == "publish":
                channel.sendall(b"commit")
                publishing = True
        else:
            check(key != "full", FULL)
            check(key == "skip" or key == "new" and fd is None or key == "saved" and publishing)
            return key, value


@dataclass(frozen=True)
class Offer:
    kind: str
    identity: object
    inventory: tuple
    items: tuple
    token: str
    expires: float


def initial():
    return dict(ok=True, stage="idle", source="", token="", count=0, bytes=0, free=0, reserve=RESERVE,
                done=0, copied=0, verified=0, skipped=0, busy=False, message="", allVerified=False)


class Importer:
    def __init__(self):
        self.lock = threading.Lock()
        self.status = initial()
        self.cancel = threading.Event()
        self.offer = None

    def stop(self):
        check(not self.cancel.is_set(), "Import abgebrochen. Bereits geprüfte Kopien bleiben in der Bibliothek.")

    def update(self, **fields):
        with self.lock:
            self.status.update(fields)

    def scan(self, kind):
        with source(kind, None, self.stop) as (identity, root):
            layout = inventory(root, self.stop)
            files, skipped = layout
        new, total, free = [], 0, 0
        if files:
            with worker() as channel:
                for item in files:
                    result, free = exchange(channel, item, self.stop)
                    if result == "new":
                        new.append(item)
                        total += item.size
                    else:
                        skipped += 1
        self.update(count=len(new), bytes=total, skipped=skipped, free=free)
        if not new:
            return None, "Keine neuen unterstützten Spieldateien gefunden. Vorhandene Dateien bleiben unverändert."
        check(total + RESERVE <= free, FULL)
        offer = Offer(kind, identity, layout, tuple(new), secrets.token_hex(16), time.monotonic() + 300)
        return offer, "Bereit zum Kopieren. Vorhandene Dateien werden übersprungen."

    def copy(self, offer):
        completed = copied = 0
        skipped = self.status["skipped"]

        def progress(mode, value):
            self.update(done=completed + value, message="Kopiere Spiele …" if mode == "write" else "Prüfe Kopie …")

        with source(offer.kind, offer.identity, self.stop) as (_, root):
            check(inventory(root, self.stop) == offer.inventory, CHANGED)
            with worker() as channel:
                for item in offer.items:
                    self.stop()
                    with directory(root, item.parts[:-1]) as folder:
                        src = os.open(item.parts[-1], READ, dir_fd=folder)
                        try:
                            check(os.fstat(src).st_dev == os.fstat(root).st_dev and describe(src, item.parts) == item, CHANGED)
                            result, free = exchange(channel, item, self.stop, progress, src)
                        finally:
                            os.close(src)
                    if result == "saved":
                        copied += 1
                    else:
                        skipped += 1
                    completed += item.size
                    self.update(done=completed, copied=copied, verified=copied, free=free, skipped=skipped)
        return None, "Import abgeschlossen. Die Originale sind unverändert."

    def run(self, updates, kind, offer):
        result = None
        stage, message = "error", FAILED
        try:
            with OS_ID.open("rb") as session:
                try:
                    fcntl.flock(session, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError as exc:
                    raise Error("Beende zuerst alle Spiele, Apps und Browserfenster.") from exc
                result, message = self.copy(offer) if offer else self.scan(kind)
                self.stop()
                stage = "ready" if result else "done"
        except Error as exc:
            message = str(exc)
            if self.cancel.is_set():
                stage = "cancelled"
        except usb.Error:
            message = "USB-Speicher nicht lesbar oder entfernt. Prüfe FAT32 oder exFAT."
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
            pass
        finally:
            with self.lock:
                self.offer = result if stage == "ready" else None
                verified = (stage == "done" and offer is not None and not self.status["skipped"]
                            and self.status["verified"] == self.status["count"] > 0)
                self.status.update(stage=stage, message=message, busy=False, allVerified=verified,
                                   token=self.offer.token if self.offer else "")
                updates.busy = False

    def handle(self, request, updates):
        with self.lock:
            if self.offer and time.monotonic() >= self.offer.expires:
                self.offer = None
                self.status.update(stage="error", token="", message="Bestätigung abgelaufen. Bitte erneut suchen.")
            if request == {"action": "rom-status"}:
                result = self.status.copy()
                if ARCH == "x86_64":
                    result["cardSource"] = card_source()
                return result
            if request == {"action": "rom-cancel"}:
                if self.status["busy"]:
                    self.cancel.set()
                    self.status["message"] = "Import wird angehalten …"
                elif self.offer:
                    self.offer = None
                    self.status.update(stage="cancelled", token="", message="Keine Dateien kopiert.")
                return self.status.copy()
            if (self.status["busy"] or not updates or updates.busy or not updates.ok
                    or any((DATA / "ota" / name).exists() for name in ("ready", "trial", "pending"))):
                return {"ok": False, "error": "Schließe zuerst das Softwareupdate oder den laufenden Import ab."}
            offer = None
            if request in ({"action": "rom-scan"}, {"action": "rom-card-scan"}):
                kind = "usb" if request["action"] == "rom-scan" else "card"
                self.status = initial()
                self.status.update(stage="scan", source=kind, message="Suche nach Spielen …")
            elif self.offer and request == {"action": "rom-import", "confirm": "yes", "token": self.offer.token}:
                offer = self.offer
                kind = offer.kind
                self.status.update(stage="copy", token="", message="Prüfe die Quelle erneut …")
            else:
                return {"ok": False, "error": "Bitte die Spiele erneut suchen und den Import bestätigen."}
            self.offer = None
            self.cancel.clear()
            self.status["busy"] = updates.busy = True
            try:
                threading.Thread(target=self.run, args=(updates, kind, offer), daemon=True, name="rom-import").start()
            except RuntimeError:
                self.status.update(stage="error", busy=False, message=FAILED)
                updates.busy = False
            return self.status.copy()


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] != "--writer":
        raise SystemExit(2)
    run_writer()
else:
    handle = Importer().handle
