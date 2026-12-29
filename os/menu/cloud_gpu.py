"""Optional V3D devfreq response tuning during a verified Pi 5 cloud game."""
import os
from pathlib import Path
import re


DEVFREQ = Path("/sys/class/devfreq")
RECORD = Path("/run/zocko-v3d-poll")
# Request approximately one 60 Hz frame. Kernel timer granularity still applies.
INTERVAL = 16


def _device():
    # The Pi firmware may handle all clock changes. A DRM render node alone
    # does not mean that a Linux devfreq governor exists for this GPU.
    found = []
    for node in DEVFREQ.iterdir():
        try:
            if (node / "device/driver").readlink().name == "v3d":
                found.append(node)
        except FileNotFoundError:
            continue
    if len(found) == 1:
        return found[0]


def _identity(node):
    # Both sysfs inodes and /run are boot-local. Never restore by a device
    # name that a different driver instance may have reused.
    return node.stat().st_ino, (node / "device").stat().st_ino


def _dynamic(node):
    # Only use a governor which actually implements UPDATE_INTERVAL. Check
    # for two distinct usable operating points, including current thermal caps.
    if (node / "governor").read_bytes().strip() != b"simple_ondemand":
        return False
    low, high = [(node / key).read_bytes().strip() for key in ("min_freq", "max_freq")]
    rates = (node / "available_frequencies").read_bytes().split()
    if not all(re.fullmatch(rb"[0-9]{1,20}", x) for x in (low, high, *rates)):
        return False
    low, high = int(low), int(high)
    return 0 < low < high and len({hz for hz in map(int, rates) if low <= hz <= high}) >= 2


def _interval(node):
    raw = (node / "polling_interval").read_bytes().strip()
    if not re.fullmatch(rb"[0-9]{1,10}", raw) or int(raw) >= 1 << 31:
        raise OSError("Invalid devfreq interval")
    return int(raw)


def _set(node, interval):
    # No creation, no symlink target, one sysfs write and mandatory readback.
    fd = os.open(node / "polling_interval", os.O_WRONLY | os.O_TRUNC | os.O_NOFOLLOW)
    try:
        data = f"{interval}\n".encode("ascii")
        if os.write(fd, data) != len(data):
            raise OSError("Short devfreq write")
    finally:
        os.close(fd)
    if _interval(node) != interval:
        raise OSError("V3D polling interval unchanged")


def enable(device):
    """Return the requested interval in ms only after a confirmed change."""
    import boost
    import cloud_boost

    if device is None or not boost.pi5() or RECORD.exists():
        return None
    try:
        node = _device()
        if node is None or not (node / "device").samefile(device / "device") or not _dynamic(node):
            return None
        previous = _interval(node)
        if previous <= INTERVAL:  # Zero disables polling. Do not turn it on.
            return None
        inode, parent = _identity(node)
        cloud_boost.remember(RECORD, f"{inode} {parent} {previous}")
    except OSError:
        return None
    # A driver rebind or external policy change during journaling wins.
    try:
        unchanged = (_identity(node) == (inode, parent) and _interval(node) == previous and
                     (node / "governor").read_bytes().strip() == b"simple_ondemand")
    except OSError:
        unchanged = False
    if not unchanged:
        RECORD.unlink(missing_ok=True)
        return None
    try:
        _set(node, INTERVAL)
    except OSError:
        restore()
        return None
    return INTERVAL


def restore():
    """Restore after stop or daemon restart. Preserve external policy changes."""
    try:
        raw = RECORD.read_bytes()
    except FileNotFoundError:
        return
    saved = re.fullmatch(rb"([1-9][0-9]{0,19}) ([1-9][0-9]{0,19}) ([1-9][0-9]{0,9})", raw)
    if not saved or not INTERVAL < int(saved[3]) < 1 << 31:
        raise OSError("Invalid V3D polling record")
    node = _device()
    if node is None:
        raise OSError("V3D devfreq unavailable")
    if (_identity(node) == (int(saved[1]), int(saved[2])) and
            (node / "governor").read_bytes().strip() == b"simple_ondemand" and
            _interval(node) == INTERVAL):
        _set(node, int(saved[3]))
    RECORD.unlink(missing_ok=True)
