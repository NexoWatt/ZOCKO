"""One-shot confirmation for a single file in the internal game library."""
from contextlib import contextmanager, suppress
import fcntl
import hashlib
import os
from pathlib import Path
import re
import secrets
import stat
import threading
import time

import downloads
import rom_sources

OS_ID = Path("/etc/zocko-id")
TTL = 90
CHANGED = "Die Spieldatei oder ihr Ordner hat sich geändert. Bitte erneut prüfen."
INVALID = "Bitte das Spiel erneut auswählen und das Löschen bestätigen."
UNSAFE = "Nur einzelne Spieldateien im internen Speicher können gelöscht werden."
BUSY = "Bitte laufende Spiele und Browser schließen und das Löschen erneut bestätigen."
MULTI = "Diese Datei gehört möglicherweise zu einem mehrteiligen Spiel. Bitte den Satz gemeinsam verwalten."
DESCRIPTORS = {".cue", ".gdi", ".m3u", ".m3u8", ".ccd", ".mds"}
PROTECTED = {"save", "saves", "savedata", "savegame", "savegames", "state", "states",
             "savestate", "savestates", "spielstand", "spielstände", "memorycard", "memorycards",
             "memcard", "memcards", "bios", "firmware", "config", "covers", "screenshots", "backup", "backups"}
SAVE_SUFFIX = re.compile(r"\.(?:sav|srm|dsv|state\d*|savestate|mcd|mcr|eeprom|nvram)$", re.I)


class Refused(Exception):
    """Fixed German messages, no user-supplied paths or system diagnostics."""


def check(ok, message=CHANGED):
    if not ok:
        raise Refused(message)


def stamp(st):
    # Same identity as launcher.GameIndex.stamps, including ctime and link count.
    return (st.st_dev, st.st_ino, st.st_mode, st.st_nlink, st.st_size, st.st_ctime_ns, st.st_mtime_ns)


def _mount(fd):
    # A bind mount can share st_dev with its parent. Require the home mount.
    with open(f"/proc/self/fdinfo/{fd}", encoding="ascii") as info:
        for line in info:
            if line.startswith("mnt_id:"):
                return int(line.split()[1])
    raise Refused(UNSAFE)


@contextmanager
def directory(root, entry):
    """Walk from / by descriptor. Never create missing library folders."""
    fd = os.open("/", downloads.DIR)
    try:
        for name in root.parent.parent.parts[1:]:
            child = os.open(name, downloads.DIR, dir_fd=fd)
            os.close(fd)
            fd = child
        mount = _mount(fd)
        chain = []
        for name in (*root.parts[-2:], *entry.parent.parts):
            child = os.open(name, downloads.DIR, dir_fd=fd)
            os.close(fd)
            fd = child
            info = os.fstat(fd)
            check(_mount(fd) == mount, UNSAFE)
            chain.append((info.st_dev, info.st_ino))
        yield fd, (mount, *chain)
    finally:
        os.close(fd)


def check_disc(root, games, entry, parent):
    ext = entry.suffix.lower()
    check(ext not in DESCRIPTORS | {".scummvm"}, MULTI)
    # A descriptor may refer to a track in a subdirectory or a sibling folder.
    # Do not follow any embedded path. Bound the total read, even for bad lists.
    if ext not in {".iso", ".bin", ".chd", ".pbp", ".cdi", ".cso", ".img", ".wbfs", ".rvz", ".gcm"}:
        return
    lists = {path for path in games.values() if path.suffix.lower() in DESCRIPTORS}
    with os.scandir(parent) as children:
        for count, item in enumerate(children):
            check(count < 8192, MULTI)
            neighbor = entry.with_name(item.name)
            suffix = neighbor.suffix.lower()
            if neighbor.stem.casefold() == entry.stem.casefold():
                check(suffix not in DESCRIPTORS and not re.fullmatch(r"\.wbf\d+", suffix), MULTI)
            if suffix in DESCRIPTORS:
                lists.add(neighbor)
    budget = 4 << 20
    for path in lists:
        if path.suffix.lower() not in {".cue", ".gdi", ".m3u", ".m3u8"}:
            continue
        check(not path.is_absolute() and ".." not in path.parts, MULTI)
        with directory(root, path) as (folder, chain):
            with os.fdopen(os.open(path.name, downloads.READ, dir_fd=folder), "rb") as file:
                info = os.fstat(file.fileno())
                check(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and _mount(file.fileno()) == chain[0]
                      and info.st_size <= min(256 << 10, budget), MULTI)
                data = file.read(info.st_size + 1)
                check(len(data) == info.st_size and stamp(info) == stamp(os.fstat(file.fileno())), MULTI)
                budget -= len(data)
        text = data.decode("utf-8-sig")
        check("\0" not in text, MULTI)
        for line in text.splitlines():
            line = line.strip().replace("\\", "/")
            if line.startswith("#"):
                continue
            if path.suffix.lower() == ".cue":
                if not line.upper().startswith("FILE"):
                    continue
                line = line[4:].strip().rsplit(None, 1)[0] if line[4:].strip() else ""
            elif path.suffix.lower() == ".gdi":
                fields = line.split(None, 4)
                if len(fields) < 5:
                    continue
                line = fields[4].rsplit(None, 1)[0]
            target = os.path.normpath(root / path.parent / line.strip('"'))
            check(target.casefold() != str(root / entry).casefold(), MULTI)


def remove_file(parent_fd, name, fd):
    """Stage an atomic rename, then check the moved inode before unlinking it."""
    info = os.fstat(fd)
    check(stat.S_ISREG(info.st_mode) and downloads.safe(name) and info.st_uid == os.getuid()
          and info.st_nlink in (1, 2) and _mount(fd) == _mount(parent_fd), UNSAFE)
    private = ".zocko-delete-" + secrets.token_hex(16)
    os.mkdir(private, 0o700, dir_fd=parent_fd)
    try:
        work = os.open(private, downloads.DIR, dir_fd=parent_fd)
        try:
            check(stamp(info) == stamp(os.stat(name, dir_fd=parent_fd, follow_symlinks=False)))
            os.rename(name, "item", src_dir_fd=parent_fd, dst_dir_fd=work)
            try:
                moved = os.stat("item", dir_fd=work, follow_symlinks=False)
                # rename itself updates ctime. The open descriptor pins the inode.
                check(stamp(moved) == stamp(os.fstat(fd)) and stamp(moved)[:5] == stamp(info)[:5]
                      and moved.st_mtime_ns == info.st_mtime_ns)
                os.unlink("item", dir_fd=work)
            except BaseException:
                # A replacement is never deleted. Restore without overwriting a
                # concurrent new file. On collision keep the hidden copy intact.
                try:
                    os.link("item", name, src_dir_fd=work, dst_dir_fd=parent_fd, follow_symlinks=False)
                    os.unlink("item", dir_fd=work)
                except OSError as exc:
                    raise Refused("Die Datei wurde zur Sicherheit in einem versteckten Ordner gesichert.") from exc
                raise
        finally:
            os.close(work)
    finally:
        with suppress(OSError):
            os.rmdir(private, dir_fd=parent_fd)


@contextmanager
def exclusive(fd):
    try:
        lock = os.open(OS_ID, downloads.READ)
    except FileNotFoundError:
        lock = None
    try:
        try:
            for handle in (lock, fd):
                if handle is not None:
                    fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise Refused(BUSY) from exc
        yield
    finally:
        if lock is not None:
            os.close(lock)


class Removals:
    def __init__(self, root, scan_games):
        self.root = Path(root)
        self.scan_games = scan_games
        self.lock = threading.Lock()
        self.pending = {}

    def request(self, data):
        try:
            with self.lock:
                return self._request(data)
        except Refused as exc:
            return dict(ok=False, error=str(exc))
        except (OSError, ValueError, TypeError, AttributeError, KeyError, RuntimeError):
            return dict(ok=False, error=CHANGED)

    def _request(self, data):
        check(type(data) is dict, INVALID)
        action, key = data.get("action"), data.get("id")
        check(type(key) is str and re.fullmatch("rom:[a-f0-9]{32}", key), INVALID)
        now = time.monotonic()
        self.pending = {t: item for t, item in self.pending.items() if now < item[0]}
        preview = action == "rom-delete-preview"
        if preview:
            check(set(data) == {"action", "id"}, INVALID)
        else:
            check(action == "rom-delete" and set(data) == {"action", "id", "token", "confirm"}
                  and data["confirm"] == "yes" and type(data["token"]) is str, INVALID)
            ticket = self.pending.pop(data["token"], None)
            check(ticket and ticket[1] == key, INVALID)

        root = self.root
        check(root.is_absolute() and ".." not in root.parts and root.parts[-2:] == ("ZOCKO", "ROMs"), UNSAFE)
        games, truncated = self.scan_games()
        check(not truncated and key in games and games.root == root, UNSAFE)
        entry = games[key]
        check(isinstance(entry, Path) and not entry.is_absolute() and 2 <= len(entry.parts) <= 6
              and all(downloads.safe(p) for p in entry.parts)
              and key == "rom:" + hashlib.sha256(os.fsencode(entry)).hexdigest()[:32], UNSAFE)
        check(not any(re.sub(r"[ _-]", "", p.casefold()) in PROTECTED for p in entry.parent.parts), UNSAFE)
        check(not SAVE_SUFFIX.search(entry.stem), UNSAFE)
        if entry.suffix.lower() in {".bin", ".zip", ".7z", ".rom"}:
            check(not re.fullmatch(r"(?:save|savestate|state|memorycard|memcard|bios|eeprom|nvram)\d*",
                                   re.sub(r"[ _-]", "", entry.stem.casefold())), UNSAFE)
        with directory(root, entry) as (parent, chain):
            # chain holds the mount, ZOCKO, ROMs and the nested folder identities.
            for folder, position in ((Path(), 2), (entry.parent, -1)):
                info = games.parents[folder]
                check(chain[position] == (info.st_dev, info.st_ino))
            before = os.stat(entry.name, dir_fd=parent, follow_symlinks=False)
            check(stat.S_ISREG(before.st_mode) and before.st_nlink in (1, 2)
                  and before.st_uid == os.getuid() and stamp(before) == games.stamps[key], UNSAFE)
            check_disc(root, games, entry, parent)
            with os.fdopen(os.open(entry.name, downloads.READ, dir_fd=parent), "rb") as file:
                fd = file.fileno()
                check(_mount(fd) == chain[0] and stamp(os.fstat(fd)) == stamp(before))
                sources = rom_sources.match(root, entry, fd)
                linked = sum(st[:2] == (before.st_dev, before.st_ino) for _, _, st in sources)
                check(linked == before.st_nlink - 1, UNSAFE)
                check(stamp(os.fstat(fd)) == stamp(before))
                identity = entry, chain, stamp(before), sources
                result = dict(ok=True, size=before.st_size + sum(s[1] for s in sources),
                              downloads=[s[0] for s in sources])
                if preview:
                    if len(self.pending) >= 16:
                        self.pending.pop(next(iter(self.pending)))
                    token = secrets.token_hex(24)
                    self.pending[token] = time.monotonic() + TTL, key, identity
                    return dict(result, token=token, path=entry.as_posix())
                check(ticket[2] == identity and time.monotonic() < ticket[0])
                with exclusive(fd), directory(root, entry) as (current, actual):
                    check(actual == chain and stamp(os.stat(entry.name, dir_fd=current,
                                                          follow_symlinks=False)) == stamp(before))
                    if sources:
                        rom_sources.remove(root, sources)
                    final = os.fstat(fd)
                    check(final.st_nlink == 1 and os.path.samestat(before, final)
                          and final.st_size == before.st_size and final.st_mtime_ns == before.st_mtime_ns
                          and final.st_mode == before.st_mode and (linked or final.st_ctime_ns == before.st_ctime_ns))
                    with directory(root, entry) as (verified, path):
                        check(path == chain)
                        remove_file(verified, entry.name, fd)
                        with suppress(OSError):
                            os.fsync(verified)
                return result
