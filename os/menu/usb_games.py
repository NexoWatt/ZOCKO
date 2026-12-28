"""Kiosk-side view of the OS's read-only ROMs bind mount."""
from contextlib import contextmanager, ExitStack
import hashlib
import os
from pathlib import Path
import re
import stat
import threading

import downloads


ROOT = Path("/run/zocko-games/ROMs")
MOUNTS = Path("/proc/self/mountinfo")
BLOCK = Path("/sys/dev/block")
BOOT_ID = Path("/proc/sys/kernel/random/boot_id")
ALIASES = {"ps1": "psx", "playstation": "psx", "playstation 2": "ps2", "nintendo 64": "n64",
           "chip-8": "chip8", "super-chip": "schip"}
# Intersect with each system's actual extensions. Do not opt future catalogue
# additions into launching programs, playlists or external paths from a stick.
FORMATS = frozenset("""
    nes unif unf gb sfc smc fig swc gbc gba n64 v64 z64 nds iso gcm rvz gcz ciso wbfs
    vb vboy fds min 3ds cci cxi chd pbp cso isz md gen bin smd sms gg 32x cdi sg
    a26 a52 a78 lnx lyx j64 jag st stx msa dim zip 7z ngp ngc ngpc pce sgx ws wsc
    col rom int vec chf d64 t64 tap crt adf adz hdf dsk sna cdt mx1 mx2 cas z80 tzx ch8 sc8
""".split())
CHANGED = "USB-Spielestick nicht verfügbar oder gewechselt. Bitte die Bibliothek neu laden."


def _require(ok):
    if not ok:
        raise OSError(CHANGED)


def _mount_id(fd):
    with open(f"/proc/self/fdinfo/{fd}", "rb") as info:
        for line in info:
            if line.startswith(b"mnt_id:"):
                return line.split()[1]
    raise OSError(CHANGED)


def _media(site, sequence):
    # The privileged publisher writes a public fingerprint next to the bind.
    # No access to block devices or udev's private database is needed here.
    try:
        fd = os.open(ROOT.parent / "medium", downloads.READ)
        with os.fdopen(fd, "rb") as stream:
            marker = stream.read(128).split()
        if (len(marker) == 2 and marker[0] == site and re.fullmatch(b"[a-f0-9]{64}", marker[1])):
            return marker[1]
    except FileNotFoundError:
        pass
    # Without a volume ID, never reuse the previous occupant's /dev/sdX identity.
    return BOOT_ID.read_bytes().strip() + b":" + sequence


def _site(fd):
    """Match the descriptor to the only published mount. Reject nested mounts."""
    root = os.fstat(fd)
    target = bytes(ROOT)
    number = f"{os.major(root.st_dev)}:{os.minor(root.st_dev)}"
    site = None
    for line in MOUNTS.read_bytes().splitlines():
        fields = line.split()
        if len(fields) < 5:
            continue
        _require(not fields[4].startswith(target + b"/"))
        if fields[4] != target:
            continue
        tail = line.partition(b" - ")[2].split()
        _require(not site and len(fields) >= 10 and len(tail) == 3 and tail[0] in (b"vfat", b"exfat"))
        flags = set(fields[5].split(b","))
        _require({b"ro", b"noexec", b"nodev", b"nosuid"} <= flags and b"rw" not in flags)
        _require(fields[2] == number.encode() and fields[0] == _mount_id(fd))
        site = fields[0]
    _require(site and os.path.samestat(root, ROOT.lstat()))
    node = BLOCK / number
    disk = node.resolve(strict=True)
    if (disk / "partition").is_file():
        disk = disk.parent
    seq = (disk / "diskseq").read_bytes().strip()
    _require(seq.isdigit() and (node / "dev").read_text().strip() == number)
    return site, number, seq, root.st_ino, _media(site, seq)


@contextmanager
def _mounted():
    # A held directory descriptor prevents a normal unmount while using paths.
    fd = os.open(ROOT, downloads.DIR)
    try:
        session = _site(fd)
        yield fd, session
        _require(_site(fd) == session)
    finally:
        os.close(fd)


def _validate(root, games, key):
    """Only read a bounded header, using the exact file identified by GameIndex."""
    entry = games[key]
    with ExitStack() as stack:
        directory = root
        for part in entry.parent.parts:
            directory = os.open(part, downloads.DIR, dir_fd=directory)
            stack.callback(os.close, directory)
        _require(os.path.samestat(games.parents[entry.parent], os.fstat(directory)))
        fd = os.open(entry.name, downloads.READ, dir_fd=directory)
        stream = stack.enter_context(os.fdopen(fd, "rb", buffering=0))
        info = os.fstat(fd)
        _require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and not info.st_mode & 0o111
                 and info.st_size > 0 and info.st_dev == os.fstat(root).st_dev)
        _require(games.stamps[key] == (info.st_dev, info.st_ino, info.st_mode, info.st_nlink,
                                       info.st_size, info.st_ctime_ns, info.st_mtime_ns))
        ext = entry.suffix[1:].lower()
        if ext in ("zip", "7z"):
            _require(stream.read(6).startswith(b"PK\x03\x04" if ext == "zip" else b"7z\xbc\xaf\x27\x1c"))
        else:
            downloads.check_header(stream, ext, info.st_size)


class Library:
    def __init__(self, scan_games, systems):
        self.scan_games = scan_games
        self.allowed = {key: FORMATS.intersection(spec["ext"]) for key, spec in systems.items()}
        self.lock = threading.Lock()
        self.session = None
        self.index = self.keys = {}
        self.partial = False

    def _allowed(self, entry):
        if not (isinstance(entry, Path) and not entry.is_absolute() and 2 <= len(entry.parts) <= 6
                and all(downloads.safe(p) for p in entry.parts)):
            return False
        name = entry.parts[0].lower()
        system = ALIASES.get(name, name)
        ext = entry.suffix[1:].lower()
        return (ext in self.allowed.get(system, ()) and system not in ("dos", "scummvm")
                and not (ext == "bin" and system in ("psx", "ps2")))

    def snapshot(self):
        with self.lock:
            try:
                with _mounted() as (fd, session):
                    if self.session != session:
                        index, partial = self.scan_games(ROOT)
                        _require(index.root == ROOT and os.path.samestat(index.parents[Path()], os.fstat(fd)))
                        prefix = b"usb\0" + session[-1] + b"\0"
                        keys = {}
                        for raw, entry in index.items():
                            if not self._allowed(entry):
                                continue
                            try:
                                _validate(fd, index, raw)
                            except (OSError, ValueError):
                                continue
                            key = "rom:" + hashlib.sha256(prefix + os.fsencode(entry)).hexdigest()[:32]
                            keys[key] = raw
                        self.index, self.keys, self.partial, self.session = index, keys, partial, session
                    return {key: self.index[raw] for key, raw in self.keys.items()}, self.partial
            except (OSError, ValueError, KeyError, AttributeError):
                self.session = None
                self.index = self.keys = {}
                return {}, False

    @contextmanager
    def _checked(self, key):
        with self.lock:
            raw = self.keys.get(key) if isinstance(key, str) else None
            index, expected = self.index, self.session
        _require(raw is not None)
        with _mounted() as (fd, session):
            _require(session == expected)
            try:
                _validate(fd, index, raw)
            except ValueError as exc:
                raise OSError(CHANGED) from exc
            yield index, raw

    @contextmanager
    def pin(self, key):
        """Close the gap between lookup and read_cart or the emulator's session lock."""
        with self._checked(key):
            yield

    def lookup(self, key):
        try:
            with self._checked(key) as (index, raw):
                return ROOT, index[raw]
        except OSError:
            return None, None

    def cover(self, key):
        try:
            with self._checked(key) as (index, raw):
                return index.cover(raw)
        except OSError:
            return ""

    def storage(self):
        try:
            with _mounted() as (fd, _):
                free, total = downloads.space(fd)
                return {"total": total, "free": free}
        except OSError:
            return {}
