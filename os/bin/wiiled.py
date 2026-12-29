"""Wii Remote and Switch Pro player lights.

Linux hid-wiimote-modules.c registers four binary LEDs named after the
HID device, with zero-based suffixes :blue:p0 ... :blue:p3. They exist
before hid-wiimote-core.c registers the main input device. Likewise,
hid-nintendo.c registers :green:player-1 ... :green:player-4 on the
Pro Controller HID device before the main gamepad and IMU inputs.
"""
from contextlib import ExitStack, contextmanager
import os
from pathlib import Path
import re
import stat
import sys


_SYS = Path("/sys")


def _controller(event_path, joined=None):
    match = re.fullmatch(r"/dev/input/(event[0-9]+)", str(event_path))
    if not match:
        raise ValueError("Invalid input path")
    node = match[1]
    event = (_SYS / "class/input" / node).resolve(strict=True)
    source = event.parent
    hid = source.parent.parent
    device = re.fullmatch(r"(000[35]):057E:(0306|0330|2009)\.[0-9A-F]{4,8}", hid.name)
    if (not device or not hid.is_relative_to(_SYS / "devices")
            or event.name != node or not re.fullmatch(r"input[0-9]+", source.name)
            or (joined is not None and source.name != f"input{joined}")
            or source.parent.name != "input"
            or (source / "id/bustype").read_text().strip() != device[1]
            or (source / "id/vendor").read_text().strip().lower() != "057e"
            or (source / "id/product").read_text().strip() != device[2]):
        raise ValueError("Unexpected Nintendo input")
    pro = device[2] == "2009"
    driver = "nintendo" if pro else "wiimote"
    if (hid / "driver").resolve(strict=True) != _SYS / "bus/hid/drivers" / driver:
        raise ValueError("Unexpected HID driver")
    name = (source / "name").read_text().strip()
    if pro:
        # Clones can have a different name. Require the four face buttons
        # and Home reported by hid-nintendo, never its separate IMU.
        keys = 0
        for word in (source / "capabilities/key").read_text().split():
            keys = keys << 64 | int(word, 16)
        if name.endswith(" (IMU)") or not all(keys & (1 << k) for k in (304, 305, 307, 308, 316)):
            raise ValueError("Not the main hid-nintendo gamepad")
    elif device[1] != "0005" or name not in ("Nintendo Wii Remote", "Nintendo Wii Remote TR"):
        raise ValueError("Not the main hid-wiimote input")
    return hid, pro


@contextmanager
def _lights(event_path, mode, joined=None):
    """Pin all four exact attributes before changing any of them."""
    hid, pro = _controller(event_path, joined)
    with ExitStack() as stack:
        fds = []
        for i in range(4):
            name = f"{hid.name}:green:player-{i + 1}" if pro else f"{hid.name}:blue:p{i}"
            led = hid / "leds" / name
            if ((_SYS / "class/leds" / name).resolve(strict=True) != led
                    or (led / "max_brightness").read_text().strip() != "1"):
                raise ValueError("Unexpected player LED")
            fd = os.open(led / "brightness", mode | os.O_NOFOLLOW)
            stack.callback(os.close, fd)
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                raise ValueError("Unexpected brightness attribute")
            fds.append(fd)
        yield fds, pro, hid.name.startswith("0005:")


def set_player(event_path, slot, *, node=None, joined=None):
    """Wii uses a single LED. Switch uses the first N LEDs, none in reserve."""
    if type(slot) is not int or not 0 <= slot <= 4:
        return False
    try:
        with _lights(event_path, os.O_RDWR, joined) as (fds, pro, bluetooth):
            if not pro and slot == 0:
                return False
            if node is not None:
                # The Pro worker may have been scheduled before an unplug.
                # Revalidate after pinning all LEDs to avoid eventN reuse.
                info = os.lstat(event_path)
                if not pro or (info.st_dev, info.st_ino, info.st_rdev) != node:
                    return False
            # Some kernels report LED_FULL (255) even for a binary LED.
            states = [int(os.pread(fd, 16, 0)) > 0 for fd in fds]
            target = [i < slot if pro else i == slot - 1 for i in range(4)]
            changed = [i for i in range(4) if states[i] != target[i]]
            if not changed and node is not None and pro and bluetooth and slot:
                # The kernel caches its initial pattern. This is not a
                # receipt from the pad. hid-nintendo applies all four bits
                # on any player LED write, so reassert one without blinking.
                changed = [slot - 1]
            for i in changed:
                if os.write(fds[i], b"1\n" if target[i] else b"0\n") != 2:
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
        with _lights(event_path, os.O_RDONLY) as (fds, _, _):
            for fd in fds:
                os.fchown(fd, 0, group)
                os.fchmod(fd, 0o660)
    except (OSError, KeyError, ValueError, RuntimeError):
        return False
    return True


if __name__ == "__main__":
    sys.exit(0 if len(sys.argv) == 3 and sys.argv[1] == "--grant" and _grant(sys.argv[2]) else 1)
