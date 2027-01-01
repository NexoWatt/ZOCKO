"""Copy only completed ASCHORBIT benchmarks. Runs as the kiosk, never as root.

The caller supplies a verified open descriptor for ZOCKO-MESSUNGEN/ASCHORBIT.
Neither the UI nor the report can choose a local path, USB folder or filename.
"""
from contextlib import ExitStack, suppress
import ctypes
from datetime import datetime
import errno
import json
import math
import os
from pathlib import Path
import re
import stat

import downloads
import usb_games

USER = 1000
DEVICES = {"aarch64": ("arm64", "Pi5-ARM64"), "x86_64": ("x86_64", "AK1-PC-x86_64")}
NAME = re.compile(r"ASCHORBIT-([0-9]{8}T[0-9]{6}Z-[0-9a-f]{16})\.json")
MAX_SCAN = 4096
LIMIT = 32
MAX_BYTES = 512 * 1024
COLUMNS = ["bild", "ende_us", "dauer_us", "breite_px", "gegner", "bossphase", "geschosse"]
# Schema 2 metadata, including optional board readings and the previous-run delta.
# Reject unrelated keys instead of exporting arbitrary data under a matching name.
FIELDS = frozenset("""
    datei schema lauf_id zeit_utc engine fassung profil architektur grafik grafik_api
    szene lastprofil vergleichslauf fenstersystem schwierigkeit ausgabe_px vsync
    ziel_30 ziel_60 ziel_fps bewertung software_rendering_erkannt ab_11_gegnern
    ab_49_ms_ab_11_gegnern bilder_ab_11_gegnern bilder_mit_24 bildzeitdifferenz_p95_ms
    breite_max breite_median breite_min breitenwechsel gegner langsame_bilder_in_folge
    min_fps_30_bilder max_ms ueber_18_ms ueber_33_333_ms ueber_50_ms
    spiel_us_p50_p95 darstellung_us_p50_p95 ab_49_ms bilder fps p95_ms p99_ms sekunden
    ueber_35_5_ms bossphasen 1 2 vergleich fps_delta p95_delta_ms
    system proben prozess_aktuell_kib prozess_spitze_kib system_verfuegbar_min_kib
    modell cpu_c cpu_max_c v3d_min_mhz v3d_max_mhz sensordaten ab_messbeginn_s
    cpu_mhz v3d_mhz system_verfuegbar_kib zge abi backend version failed_probes
    frames frames_by_level late_10pct level level_changes over_100ms over_50ms
    recovery_windows resumes target_fps worst_ms spalten verlauf vollstaendige_bildfolge
""".split())


def _check(condition):
    if not condition:
        raise ValueError


def _fields(pairs):
    result = dict(pairs)
    _check(len(result) == len(pairs) and result.keys() <= FIELDS)
    for value in result.values():
        if isinstance(value, str):
            _check(len(value) <= 2048)
        elif isinstance(value, float):
            _check(math.isfinite(value))
    return result


def _report(raw, name, machine):
    d = json.loads(raw.decode("utf-8"), object_pairs_hook=_fields,
                   parse_constant=lambda _: _check(False))
    uid = NAME.fullmatch(name)[1]
    _check(d["schema"] == 2 and d["datei"] == name and d["lauf_id"] == uid
           and d["architektur"] == machine and d["spalten"] == COLUMNS)
    utc = d["zeit_utc"]
    _check(len(utc) == 20 and datetime.fromisoformat(utc).strftime("%Y%m%dT%H%M%SZ") == uid[:16]
           and utc.endswith("Z"))
    n, seconds, fps, frames = d["bilder"], d["sekunden"], d["fps"], d["verlauf"]
    _check(type(n) is int and 2 <= n <= 100000 and type(seconds) in (float, int)
           and type(fps) in (float, int) and 0 < seconds <= 86400 and fps > 0
           and abs(fps * seconds - n) <= 1 and type(frames) is list)
    # ASCHORBIT samples unusually long runs down to at most 4096 rows.
    step = (n - 1 + 4094) // 4095
    _check(len(frames) == (n - 2) // step + 2 and d["vollstaendige_bildfolge"] is (len(frames) == n))
    end = 0
    for i, row in enumerate(frames):
        _check(type(row) is list and len(row) == len(COLUMNS)
               and all(type(v) is int and v >= 0 for v in row)
               and row[0] == min(n, 1 + i * step) and end < row[1] and 0 < row[2] <= row[1])
        end = row[1]
    _check(abs(end - seconds * 1e6) <= 1)


def _own(fd, mount):
    info = os.fstat(fd)
    _check(info.st_uid == USER and not info.st_mode & 0o022 and usb_games._mount_id(fd) == mount)
    return info


def _folder(stack, parent, part):
    fd = os.open(part, downloads.DIR, dir_fd=parent)
    stack.callback(os.close, fd)
    return fd


def _history(stack, home):
    _check(home.is_absolute() and ".." not in home.parts)
    fd = _folder(stack, None, "/")
    for part in home.parts[1:]:
        fd = _folder(stack, fd, part)
    mount = usb_games._mount_id(fd)
    _own(fd, mount)
    for part in (".local", "share", "ZOCKO", "Aschorbit", "Messungen"):
        fd = _folder(stack, fd, part)
        _own(fd, mount)
    return fd, mount


def _read(folder, mount, name):
    with os.fdopen(os.open(name, downloads.READ, dir_fd=folder), "rb") as stream:
        info = _own(stream.fileno(), mount)
        _check(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and 0 < info.st_size <= MAX_BYTES)
        raw = stream.read(info.st_size + 1)
        after = os.fstat(stream.fileno())
        _check(len(raw) == info.st_size == after.st_size and after.st_nlink == 1
               and after.st_ctime_ns == info.st_ctime_ns and after.st_mtime_ns == info.st_mtime_ns)
        return raw


def _publish(folder, stage, name):
    # No hard links on FAT. Never fall back to a check-then-replace operation.
    libc = ctypes.CDLL(None, use_errno=True)
    args = (folder, os.fsencode(stage), folder, os.fsencode(name), 1)  # RENAME_NOREPLACE
    if hasattr(libc, "renameat2"):
        rc = libc.renameat2(*args)
    else:
        # Some musl releases lack the libc wrapper. Use the native Linux ABI.
        nr = {"aarch64": 276, "x86_64": 316}.get(os.uname().machine)
        if not nr or ctypes.sizeof(ctypes.c_long) != 8:
            raise OSError(errno.ENOSYS, "renameat2")
        rc = libc.syscall(nr, *args)
    if rc:
        raise OSError(ctypes.get_errno(), "renameat2")


def _copy(folder, mount, name, raw):
    try:
        _check(_read(folder, mount, name) == raw)
        return "existing"
    except FileNotFoundError:
        pass
    stage = ".tmp-" + os.urandom(16).hex()
    fd = os.open(stage, os.O_CREAT | os.O_EXCL | os.O_RDWR | os.O_NOFOLLOW, 0o600, dir_fd=folder)
    with os.fdopen(fd, "w+b") as output:
        try:
            _check(output.write(raw) == len(raw))
            output.flush()
            os.fsync(fd)
            output.seek(0)
            _check(output.read(MAX_BYTES + 1) == raw)
            _check(os.path.samestat(_own(fd, mount), os.stat(stage, dir_fd=folder, follow_symlinks=False)))
            _publish(folder, stage, name)
        except BaseException:
            with suppress(OSError):
                if os.path.samestat(os.fstat(fd), os.stat(stage, dir_fd=folder, follow_symlinks=False)):
                    os.unlink(stage, dir_fd=folder)
            raise
    os.fsync(folder)
    return "copied"


def sync(target_fd: int, home: Path, arch: str, *, seen=None) -> dict:
    """Optionally reuse a set for this one game session and USB attachment.

    Committed report names are unique and immutable. Once considered, they
    need no further I/O during play. A manual copy always rescans the window.
    """
    result = dict(copied=0, existing=0, failed=0, skipped=0, limited=False)
    try:
        with ExitStack() as stack:
            _check(os.getuid() == os.geteuid() == USER and USER > 0)
            machine, part = DEVICES[arch]
            mount = usb_games._mount_id(target_fd)
            _check(stat.S_ISDIR(_own(target_fd, mount).st_mode))
            try:
                source, local = _history(stack, home)
            except FileNotFoundError:
                return result
            names = []
            with os.scandir(source) as entries:
                for i, entry in enumerate(entries):
                    if i >= MAX_SCAN:
                        result["limited"] = True
                        break
                    if NAME.fullmatch(entry.name) and (seen is None or entry.name not in seen):
                        names.append(entry.name)
            names.sort(reverse=True)
            result["limited"] |= len(names) > LIMIT
            if seen is not None:
                # Mark even older records outside the initial window. New
                # reports must not cause a rolling replay of old USB writes.
                seen.update(names if not seen else names[LIMIT:])
            folder = None
            for name in names[:LIMIT]:
                try:
                    raw = _read(source, local, name)
                    _report(raw, name, machine)
                except (ValueError, KeyError, TypeError, RecursionError, OverflowError, OSError):
                    result["skipped"] += 1
                    if seen is not None:
                        seen.add(name)
                    continue
                if folder is None:
                    try:
                        os.mkdir(part, 0o700, dir_fd=target_fd)
                        os.fsync(target_fd)
                    except FileExistsError:
                        pass
                    folder = _folder(stack, target_fd, part)
                    _own(folder, mount)
                try:
                    result[_copy(folder, mount, name, raw)] += 1
                    if seen is not None:
                        seen.add(name)
                except (FileExistsError, ValueError):
                    result["failed"] += 1  # Conflicting file. Continue with unrelated reports.
    except (OSError, ValueError, KeyError, TypeError):
        result["failed"] += 1
        result["error"] = "Messungen konnten nicht vollständig kopiert werden. Bitte Stick und Speicherplatz prüfen."
    return result
