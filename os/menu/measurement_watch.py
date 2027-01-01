"""Kiosk-side ASCHORBIT measurement export. No changes to the game or its saves."""
from contextlib import contextmanager, suppress
import os
from pathlib import Path
import threading

import downloads
import measurement_copy
import usb_games as games

USER = 1000
HOME = Path.home()
LOCK = threading.Lock()
LAST = None
PERIOD = 1.0
CHANGED = "Messordner nicht erreichbar. Die Originale bleiben auf dem Gerät."
STATUS = {"action": "rom-usb-status"}
START = {"action": "rom-usb-measure-on", "confirm": "yes"}
STOP = {"action": "rom-usb-measure-off"}
SYNC = {"action": "rom-usb-measure-sync"}


def _require(condition):
    if not condition:
        raise OSError(CHANGED)


def _site(fd, target, root, session):
    """Match the writable bind to the same partition as the public read-only library."""
    stamp = os.fstat(fd)
    _require(stamp.st_dev == os.fstat(root).st_dev and stamp.st_uid == USER
             and not stamp.st_mode & 0o077 and os.path.samestat(stamp, target.lstat()))
    mid = games._mount_id(fd)
    seen = False
    for line in games.MOUNTS.read_bytes().splitlines():
        fields = line.split()
        if len(fields) < 5:
            continue
        _require(not fields[4].startswith(bytes(target) + b"/"))
        if fields[4] != bytes(target):
            continue
        tail = line.partition(b" - ")[2].split()
        _require(not seen and len(fields) >= 10 and len(tail) == 3 and fields[0] == mid
                 and fields[2] == session[1].encode() and fields[3] == b"/ZOCKO-MESSUNGEN/ASCHORBIT"
                 and tail[0] in (b"exfat", b"vfat"))
        flags = set(fields[5].split(b","))
        _require({b"rw", b"nosuid", b"nodev", b"noexec", b"nosymfollow"} <= flags and b"ro" not in flags
                 and b"rw" in tail[2].split(b","))
        seen = True
    _require(seen)
    return mid, session


@contextmanager
def _target():
    _require(os.getuid() == os.geteuid() == USER)
    target = games.ROOT.parent / "Messungen"
    with games._mounted() as (root, session):
        fd = os.open(target, downloads.DIR)
        try:
            token = _site(fd, target, root, session)
            yield fd, token
            _require(_site(fd, target, root, session) == token)
        finally:
            os.close(fd)


def _sync(expected=None, seen=None):
    global LAST
    with LOCK, _target() as (fd, token):
        _require(expected is None or token == expected)
        report = measurement_copy.sync(fd, HOME, os.uname().machine, seen=seen)
        if seen is None or any(report[k] for k in ("copied", "failed", "skipped")) or not LAST or LAST[0] != token:
            LAST = token, report
        return report


def request(data, system):
    """The privileged service manages mounts only. A copy always runs as uid 1000."""
    global LAST
    if data not in (STATUS, START, STOP, SYNC) or os.getuid() != USER or os.geteuid() != USER:
        return {"ok": False, "error": "Ungültige Anfrage für Messdaten."}
    result = system(STATUS if data == SYNC else data)
    if not result.get("ok"):
        return result
    if not (result.get("active") and result.get("measurements")):
        LAST = None
        if data in (START, SYNC):
            return {"ok": False, "error": CHANGED}
        return result
    try:
        if data in (START, SYNC):
            result["report"] = _sync()
        elif LAST:
            with _target() as (_, token):
                if LAST[0] == token:
                    result["report"] = LAST[1]
    except (OSError, ValueError, RuntimeError):
        result["report"] = {"error": CHANGED, "failed": 1}
    return result


def _stamp():
    # One local directory stat per second, never scan a USB device per frame.
    # ASCHORBIT atomically publishes the history file before its short summary.
    try:
        s = (HOME / ".local/share/ZOCKO/Aschorbit/Messungen").lstat()
        return s.st_dev, s.st_ino, s.st_mtime_ns, s.st_ctime_ns
    except OSError:
        return None


def _watch(stop, token):
    seen = set()
    before = object()
    while True:
        closing = stop.is_set()
        now = _stamp()
        if now != before:
            try:
                _sync(token, seen)
            except (OSError, ValueError, RuntimeError):
                return
            before = now
        if closing:
            return
        stop.wait(PERIOD)


def start(resources):
    """Run only for the lifetime of a verified ASCHORBIT session, including quit."""
    try:
        with _target() as (_, token):
            pass
    except (OSError, ValueError, RuntimeError):
        return
    stop = threading.Event()
    thread = threading.Thread(target=_watch, args=(stop, token), daemon=True,
                              name="aschorbit-reports")

    def finish():
        stop.set()
        # Do not let a stalled device hold up game shutdown indefinitely.
        # An open directory fd still prevents a false safe-eject notification.
        with suppress(RuntimeError):
            thread.join(4)

    thread.start()
    resources.callback(finish)
