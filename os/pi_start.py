"""Pi 5 startup diagnostics. Only setup and shutdown write to /data.

The firmware may fail to start Linux at all. The saved phase is the last
observation on this medium, never evidence of what happened on every press.
"""
import os
from pathlib import Path
import stat
import sys

DATA = Path("/data")
RUN = Path("/run")
RECORD = ".zocko-start"
PHASES = {
    b"start": "Systemstart, kein Abschalteintrag",
    b"stop": "Abschaltroutine erreicht",
    b"early": "Abschaltung vor Menübestätigung",
    b"busy": "Datenordner beim Abschalten noch eingebunden",
}


def _read(path):
    try:
        info = path.lstat()
        if stat.S_ISREG(info.st_mode) and info.st_size <= 16:
            with path.open("rb") as stream:
                return stream.read(17)
    except OSError:
        pass
    return b""


def _phase(value):
    slot, _, phase = value.partition(b" ")
    if slot in (b"A", b"B") and phase in PHASES:
        return "Slot " + slot.decode() + " · " + PHASES[phase]


def record(event):
    """Best effort. Publish the old phase to the kiosk only on a fresh boot."""
    try:
        slot = _read(RUN / "slot").strip()
        info = DATA.lstat()
        if (slot not in (b"A", b"B") or not stat.S_ISDIR(info.st_mode)
                or info.st_uid != 0 or info.st_mode & 0o022 or not DATA.is_mount()):
            return
        path, previous = DATA / RECORD, RUN / RECORD
        if event == "start" and not previous.exists():
            old = _read(path)
            phase = b"start"
        elif event in ("stop", "busy") and previous.is_file():
            phase = b"busy" if event == "busy" else (
                b"stop" if (RUN / "healthy").is_file() else b"early")
        else:
            return
        # Both directories are root-controlled. Never follow a stale link or
        # modify an existing inode. An interrupted write leaves the old phase.
        tmp = DATA / (RECORD + ".tmp")
        tmp.unlink(missing_ok=True)
        try:
            with tmp.open("xb") as stream:
                stream.write(slot + b" " + phase)
                stream.flush()
                os.fsync(stream.fileno())
            tmp.replace(path)
        except OSError:
            tmp.unlink(missing_ok=True)
            return
        if event == "start":
            # A power loss during setup must not undo the rename. Shutdown
            # already flushes the entire filesystem when detaching /data.
            directory = os.open(DATA, os.O_DIRECTORY | os.O_RDONLY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
            with previous.open("xb") as stream:
                stream.write(old if _phase(old) else b"")
            previous.chmod(0o644)
    except OSError:
        pass


def report(proc):
    """Device-tree cells refer only to this boot. Never decode unknown flags."""
    def cell(name):
        data = _read(proc / "device-tree/chosen/power" / name)
        if len(data) == 4:
            return int.from_bytes(data, "big")

    fields = []
    slot = _read(RUN / "slot").strip()
    if slot in (b"A", b"B"):
        fields.append(("Teststart " if (RUN / "trial").exists() else "Slot ") + slot.decode())
    current = cell("max_current")
    if current and 100 <= current <= 5000:
        fields.append(f"max. {current} mA")
    reset = cell("reset_event")
    if reset is not None and reset <= 0xff:
        fields.append(f"PMIC 0x{reset:02X}")
    if cell("usb_over_current_detected") == 1:
        fields.append("USB-Überstrom gemeldet")
    return dict(current=" · ".join(fields) or "Keine Firmwaredaten",
                previous=_phase(_read(RUN / RECORD)) or "Kein Eintrag verfügbar")


if __name__ == "__main__" and len(sys.argv) == 2:
    record(sys.argv[1])
