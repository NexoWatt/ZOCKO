"""Non-exclusive evdev shortcuts for the ZOCKO kiosk, running as its user."""
import fcntl
import glob
import os
from pathlib import Path
import selectors
import stat
import struct
import time

EVENT = struct.Struct("llHHi")  # Linux input_event on x86_64 and aarch64
EV_SYN, EV_KEY = 0, 1
SYN_REPORT, SYN_DROPPED = 0, 3
CHORD = {310, 311, 315}  # BTN_TL, BTN_TR, BTN_START
GUIDE = {316, 102, 172}  # BTN_MODE, KEY_HOME, KEY_HOMEPAGE on gamepads only
SHORT_US = 650_000
# _IOC(_IOC_READ, 'E', nr, KEY_CNT/8) from linux/input.h on both OS targets.
KEY_BYTES = 0x300 // 8
EVIOCGBIT_KEY = 0x80004521 | (KEY_BYTES << 16)
EVIOCGKEY = 0x80004518 | (KEY_BYTES << 16)


def bitmap(fd, request):
    return int.from_bytes(fcntl.ioctl(fd, request, bytes(KEY_BYTES)), "little")


def gamepad(bits):
    def has(code):
        return bool(bits & (1 << code))

    # BTN_GAMEPAD or a legacy joystick. Never subscribe to keyboard/mouse nodes
    # of a composite device, even when they also advertise a Home key.
    if any(map(has, (30, 44, 272, 273))):  # KEY_A/Z and BTN_LEFT/RIGHT
        return False
    return (has(304) or (has(288) and has(289))) and (
        all(map(has, CHORD)) or any(map(has, GUIDE)))


def identity(info):
    return info.st_dev, info.st_ino, info.st_rdev


def devices():
    # Bluetooth devices do not necessarily have by-id or by-path links.
    for path in glob.glob("/dev/input/event[0-9]*"):
        try:
            info = os.lstat(path)
            if stat.S_ISCHR(info.st_mode):
                yield path, identity(info)
        except OSError:
            continue


def candidate(path):
    # Filter before opening the device. Sysfs lists native words highest first.
    filename = Path("/sys/class/input") / os.path.basename(path) / "device/capabilities/key"
    bits = 0
    for word in filename.read_text(encoding="ascii").split():
        bits = (bits << 64) | int(word, 16)
    return gamepad(bits)


class Buttons:
    def __init__(self, fd):
        self.fd = fd
        self.sync()

    def sync(self):
        bits = bitmap(self.fd, EVIOCGKEY)
        self.held = {key for key in CHORD if bits & (1 << key)}
        self.guide = None
        self.dropped = False

    def event(self, seconds, micros, kind, key, value):
        if self.dropped:
            if kind == EV_SYN and key == SYN_REPORT:
                self.sync()
            return False
        if kind == EV_SYN and key == SYN_DROPPED:
            self.dropped = True
            return False
        if kind != EV_KEY or value not in (0, 1):  # Ignore auto-repeat.
            return False
        if key in GUIDE:
            stamp = seconds * 1_000_000 + micros
            if value:
                if not self.held and self.guide is None:
                    self.guide = key, stamp
            elif self.guide and self.guide[0] == key:
                _, start = self.guide
                self.guide = None
                return 0 <= stamp - start <= SHORT_US
            return False
        if value:
            self.guide = None  # Do not consume Guide + another button as a tap.
        if key in CHORD:
            if not value:
                self.held.discard(key)
            elif key not in self.held:
                self.held.add(key)
                return self.held == CHORD
        return False


class Monitor:
    def __init__(self, selector, go_home):
        self.selector = selector
        self.go_home = go_home
        self.pads = {}

    def remove(self, path):
        _, pad = self.pads.pop(path)
        self.selector.unregister(pad.fd)
        os.close(pad.fd)

    def probe(self, path):
        return candidate(path)

    def attach(self, fd, kind):
        if gamepad(bitmap(fd, EVIOCGBIT_KEY)):
            return Buttons(fd)

    def scan(self):
        found = dict(devices())
        for path, (node, _) in list(self.pads.items()):
            if found.get(path) != node:
                self.remove(path)
        for path, node in found.items():
            if path in self.pads:
                continue
            fd = None
            try:
                kind = self.probe(path)
                if not kind:
                    continue
                fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
                # Revalidate the actual open node in case of a hotplug race.
                if identity(os.fstat(fd)) != node:
                    continue
                pad = self.attach(fd, kind)
                if pad is None:
                    continue
                self.selector.register(fd, selectors.EVENT_READ, path)
                self.pads[path] = node, pad
                fd = None  # Owned by self.pads.
            except (OSError, ValueError):
                pass  # Removed, sleeping, or still waiting for udev permissions. Retry.
            finally:
                if fd is not None:
                    os.close(fd)

    def read(self, path):
        _, pad = self.pads[path]
        try:
            data = os.read(pad.fd, EVENT.size * 128)
            if not data or len(data) % EVENT.size:
                self.remove(path)
                return
            for event in EVENT.iter_unpack(data):
                if pad.event(*event):
                    self.go_home()
        except BlockingIOError:
            pass
        except OSError:
            self.remove(path)

    def close(self):
        for path in list(self.pads):
            self.remove(path)

    def run(self):
        deadline = 0
        while True:
            # BOOTTIME includes suspend. Discard old events and held buttons
            # after resume instead of treating a wake-up as a shortcut.
            now = time.clock_gettime(time.CLOCK_BOOTTIME)
            if now >= deadline:
                self.scan()
                deadline = now + 1
            ready = self.selector.select(max(0, deadline - now))
            if time.clock_gettime(time.CLOCK_BOOTTIME) > deadline + 1:
                self.close()
                continue
            for key, _ in ready:
                if key.data in self.pads:
                    self.read(key.data)


if __name__ == "__main__":
    from browser_bar import go_home

    with selectors.DefaultSelector() as selector:
        monitor = Monitor(selector, go_home)
        try:
            monitor.run()
        finally:
            monitor.close()
