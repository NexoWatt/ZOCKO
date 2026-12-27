"""One-shot Wii Remote player lights for ZOCKO's existing input monitor.

Linux hid-wiimote-modules.c registers four binary LEDs named after the
HID device, with zero-based suffixes :blue:p0 ... :blue:p3. They exist
before hid-wiimote-core.c registers the main input device.
"""
from contextlib import ExitStack, contextmanager
import os
from pathlib import Path
import re
import stat
import sys


_SYS = Path("/sys")


def _remote(event_path):
    match = re.fullmatch(r"/dev/input/(event[0-9]+)", str(event_path))
    if not match:
        raise ValueError("Invalid input path")
    node = match[1]
    event = (_SYS / "class/input" / node).resolve(strict=True)
    source = event.parent
    hid = source.parent.parent
    remote = re.fullmatch(r"0005:057E:(0306|0330)\.[0-9A-F]{4,8}", hid.name)
    if (not remote or not hid.is_relative_to(_SYS / "devices")
            or event.name != node or not re.fullmatch(r"input[0-9]+", source.name)
            or source.parent.name != "input"
            or (hid / "driver").resolve(strict=True) != _SYS / "bus/hid/drivers/wiimote"
            or (source / "name").read_text().strip() not in ("Nintendo Wii Remote", "Nintendo Wii Remote TR")
            or (source / "id/bustype").read_text().strip() != "0005"
            or (source / "id/vendor").read_text().strip().lower() != "057e"
            or (source / "id/product").read_text().strip() != remote[1]):
        raise ValueError("Not the main hid-wiimote input")
    return hid


@contextmanager
def _lights(event_path, mode):
    """Pin all four exact attributes before changing any of them."""
    hid = _remote(event_path)
    with ExitStack() as stack:
        fds = []
        for i in range(4):
            name = f"{hid.name}:blue:p{i}"
            led = hid / "leds" / name
            if ((_SYS / "class/leds" / name).resolve(strict=True) != led
                    or (led / "max_brightness").read_text().strip() != "1"):
                raise ValueError("Unexpected Wii LED")
            fd = os.open(led / "brightness", mode | os.O_NOFOLLOW)
            stack.callback(os.close, fd)
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                raise ValueError("Unexpected brightness attribute")
            fds.append(fd)
        yield fds


def set_player(event_path, slot):
    """Light exactly one player LED, returning False on hot-unplug or udev lag."""
    if type(slot) is not int or not 1 <= slot <= 4:
        return False
    try:
        with _lights(event_path, os.O_RDWR) as fds:
            # Some kernels report LED_FULL (255) even for a binary LED.
            states = [int(os.pread(fd, 16, 0)) > 0 for fd in fds]
            for i, fd in enumerate(fds):
                on = i == slot - 1
                if states[i] != on and os.write(fd, b"1\n" if on else b"0\n") != 2:
                    return False
    except (OSError, ValueError, RuntimeError):
        return False
    return True


def _grant(event_path):
    """Called once by eudev. No setuid executable or writable trigger files."""
    import grp

    if os.geteuid() != 0:
        return False
    try:
        group = grp.getgrnam("zocko").gr_gid
        with _lights(event_path, os.O_RDONLY) as fds:
            for fd in fds:
                os.fchown(fd, 0, group)
                os.fchmod(fd, 0o660)
    except (OSError, KeyError, ValueError, RuntimeError):
        return False
    return True


if __name__ == "__main__":
    sys.exit(0 if len(sys.argv) == 3 and sys.argv[1] == "--grant" and _grant(sys.argv[2]) else 1)
