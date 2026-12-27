"""Optional Chromium download metadata, local to the ZOCKO inbox.

Only the unprivileged launcher calls this helper. It never uses the database
as proof a file exists, is complete, or is safe to open. Disk checks remain
authoritative when Chromium is busy, uses a different schema or has no sizes.
"""
import contextlib
import os
from pathlib import Path
import sqlite3
import stat
import time

from downloads import safe, TEMP


# Chromium components/history/core/browser/download_database.cc. An interrupted
# transfer can have a useful size even after its .crdownload file was removed.
_STATES = {0: "running", 1: "complete", 2: "cancelled", 4: "partial"}
_EPOCH = 11644473600  # Chromium base::Time microseconds since 1601.
_MAX_FILES = 128
_FIELDS = {"target_path", "received_bytes", "total_bytes", "state", "start_time", "end_time", "id", "rowid"}
_QUERY = """
    SELECT target_path, received_bytes, total_bytes, state, start_time, end_time
    FROM main.downloads NOT INDEXED
    WHERE instr(target_path, ?) = 1 AND instr(substr(target_path, ?), '/') = 0
      AND length(CAST(target_path AS BLOB)) <= 4096
      AND typeof(received_bytes) = 'integer' AND typeof(total_bytes) = 'integer'
      AND typeof(state) = 'integer' AND typeof(start_time) = 'integer'
    ORDER BY rowid DESC LIMIT ?
"""


def _authorize(action, table, column, database, source):
    # Refuse views, triggers and virtual queries into other profile data.
    if source is None and (action == sqlite3.SQLITE_SELECT or
            (action == sqlite3.SQLITE_READ and database == "main" and table == "downloads"
             and column and column.lower() in _FIELDS) or
            (action == sqlite3.SQLITE_FUNCTION and column in ("instr", "substr", "length", "typeof"))):
        return sqlite3.SQLITE_OK
    return sqlite3.SQLITE_DENY


def _rows(history, prefix, deadline):
    if not history.is_absolute() or history.resolve(strict=True) != history:
        return ()
    info = history.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        return ()
    # Even a read-only SQLite connection can create -wal / -shm companions.
    # Skip WAL rather than opening a mutable database with immutable=1.
    fd = os.open(history, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
    try:
        header = os.pread(fd, 20, 0)
        if header[:16] != b"SQLite format 3\0" or header[18:20] != b"\x01\x01":
            return ()
    finally:
        os.close(fd)
    if any((history.parent / ("History" + suffix)).is_symlink()
           for suffix in ("-wal", "-shm", "-journal")):
        return ()

    uri = history.as_uri() + "?mode=ro&cache=private"
    with contextlib.closing(sqlite3.connect(uri, uri=True, timeout=0)) as db:
        if hasattr(db, "setconfig"):
            db.setconfig(sqlite3.SQLITE_DBCONFIG_TRUSTED_SCHEMA, False)
            db.setconfig(sqlite3.SQLITE_DBCONFIG_DEFENSIVE, True)
        db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 1 << 20)
        db.set_authorizer(_authorize)
        budget = 256

        def stop():
            nonlocal budget
            budget -= 1
            return budget <= 0 or time.monotonic() >= deadline

        db.set_progress_handler(stop, 256)
        args = (prefix, len(prefix) + 1, _MAX_FILES)
        try:
            rows = db.execute(_QUERY, args).fetchall()
        except sqlite3.OperationalError as exc:
            if str(exc) != "no such column: end_time":
                raise
            rows = db.execute(_QUERY.replace("end_time", "0"), args).fetchall()
        return rows if os.path.samestat(info, history.lstat()) else ()


def browser_progress(inbox: Path, profiles: list[Path]) -> list[dict]:
    """Return one recent record per direct inbox child. Sizes are bytes, time is Unix seconds."""
    try:
        if not inbox.is_absolute() or inbox.resolve(strict=True) != inbox or not inbox.is_dir():
            return []
    except (OSError, RuntimeError, ValueError):
        return []
    prefix = str(inbox) + "/"
    latest = {}
    deadline = time.monotonic() + 0.15
    for profile in profiles[:12]:
        if time.monotonic() >= deadline:
            break
        try:
            rows = _rows(profile / "Default" / "History", prefix, deadline)
        except (sqlite3.Error, OSError, RuntimeError, ValueError, OverflowError):
            continue
        for path, received, total, state, start, end in rows:
            if (not isinstance(path, str) or not path.startswith(prefix) or
                    not all(type(v) is int for v in (received, total, state, start)) or
                    state not in _STATES or received < 0 or start < 0):
                continue
            name = path[len(prefix):]
            if not name or not safe(name) or name.lower().endswith(TEMP):
                continue
            if name in latest and latest[name][0] >= start:
                continue
            stamp = end if type(end) is int and end >= start else start
            latest[name] = (start, dict(name=name, received=received, total=max(0, total),
                                        state=_STATES[state], time=max(0, stamp // 1_000_000 - _EPOCH)))
    newest = sorted(latest.values(), key=lambda item: item[0], reverse=True)
    return [record for _, record in newest[:_MAX_FILES]]
