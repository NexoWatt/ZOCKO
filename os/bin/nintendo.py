"""One original Switch Joy-Con pair (or either half sideways) plus Wii menu keys.

Uses only Linux input, uinput and the kiosk user's existing X11 session. No
Bluetooth pairing, hidraw access, or Wii Remote grabs. See hid-nintendo.c and
hid-wiimote-modules.c in the kernel tree for the physical button assignments.
"""
import ctypes as c
import fcntl
import os
from pathlib import Path
import re
import selectors
import struct
import time

import pad

EV_ABS = 3
EVIOCGID, EVIOCGRAB = 0x80084502, 0x40044590
EVIOCGBIT_ABS, EVIOCGABS = 0x80084523, 0x80184540
SIDES = {0x2006: "L", 0x2007: "R", 0x0306: "Wii", 0x0330: "Wii"}
SOUTH, EAST, NORTH, WEST, CAPTURE = 304, 305, 307, 308, 309
L, R, ZL, ZR, MINUS, PLUS, HOME, LS, RS = range(310, 319)
UP, DOWN, LEFT, RIGHT = range(544, 548)
X, Y, LT, RX, RY, RT = range(6)
HX, HY = 16, 17
STICKS = {"L": (X, Y), "R": (RX, RY), "Wii": ()}
WII_KEYS = {103: "Up", 108: "Down", 105: "Left", 106: "Right",
            SOUTH: "Return", EAST: "Escape", 257: "Escape", 258: "Return"}
REQUIRED = {
    "L": {L, ZL, MINUS, LS, UP, DOWN, LEFT, RIGHT, CAPTURE},
    "R": {R, ZR, PLUS, RS, SOUTH, EAST, NORTH, WEST, HOME},
    "Wii": set(WII_KEYS) | {HOME},
}
# Output uses the standard Linux Xbox 360 button/axis order, so Chromium, SDL
# and RetroArch can use their built-in mappings. Keep the device name distinct.
BUTTONS = (SOUTH, EAST, NORTH, WEST, L, R, MINUS, PLUS, HOME, LS, RS)
AXES = {X: (-32767, 32767), Y: (-32767, 32767), RX: (-32767, 32767),
        RY: (-32767, 32767), LT: (0, 255), RT: (0, 255), HX: (-1, 1), HY: (-1, 1)}
PAIR_LEFT = {L: L, MINUS: MINUS, LS: LS, R: L, ZR: R}
PAIR_RIGHT = {R: R, PLUS: PLUS, HOME: HOME, RS: RS, ZL: R, L: L,
              EAST: SOUTH, SOUTH: EAST, NORTH: NORTH, WEST: WEST}
# Sideways with SL/SR on top. Rotate both the stick and the diamond of buttons.
SOLO_LEFT = {DOWN: SOUTH, LEFT: EAST, RIGHT: NORTH, UP: WEST,
             R: L, ZR: R, MINUS: MINUS, CAPTURE: PLUS, L: HOME, LS: LS}
SOLO_RIGHT = {NORTH: SOUTH, EAST: EAST, WEST: NORTH, SOUTH: WEST,
              L: L, ZL: R, R: MINUS, PLUS: PLUS, HOME: HOME, RS: LS}


def matches(fd, product):
    bus, vendor, actual, _ = struct.unpack("HHHH", fcntl.ioctl(fd, EVIOCGID, bytes(8)))
    if bus not in (3, 5) or vendor != 0x057e or product != actual:
        return False
    kind = SIDES[product]
    keys = pad.bitmap(fd, pad.EVIOCGBIT_KEY)
    if any(keys & (1 << k) for k in (30, 44, 272, 273)):
        return False
    if not all(keys & (1 << k) for k in REQUIRED[kind]):
        return False
    # IMU and Wii extension nodes share the same IDs but not the key layout.
    axes = int.from_bytes(fcntl.ioctl(fd, EVIOCGBIT_ABS, bytes(8)), "little")
    return all(axes & (1 << axis) for axis in STICKS[kind])


def wii_key(key):
    # GTK and Chromium can ignore XSendEvent. Use XTest (also used by xdotool)
    # only if the actual keyboard focus belongs to our console. Serialize this
    # very short check and both events so a game cannot take focus in between.
    try:
        x = c.CDLL("libX11.so.6")
        xt = c.CDLL("libXtst.so.6")
    except OSError:
        return
    x.XOpenDisplay.restype = c.c_void_p
    display = c.c_void_p(x.XOpenDisplay(None))
    if not display:
        return
    window, revert = c.c_ulong(), c.c_int()
    hint = (c.c_void_p * 2)()  # XClassHint.res_name, res_class
    try:
        code = x.XKeysymToKeycode(display, c.c_ulong(x.XStringToKeysym(key.encode("ascii"))))
        x.XGrabServer(display)
        x.XGetInputFocus(display, c.byref(window), c.byref(revert))
        # A toolkit may give a child window focus. Stop at the first WM_CLASS.
        for _ in range(6):
            if not code or window.value <= 1:
                break
            if x.XGetClassHint(display, window, hint):
                if hint[1] and c.string_at(hint[1]) == b"ZockoConsole":
                    xt.XTestFakeKeyEvent(display, code, 1, c.c_ulong(0))
                    xt.XTestFakeKeyEvent(display, code, 0, c.c_ulong(0))
                break
            root, parent = c.c_ulong(), c.c_ulong()
            children, count = c.c_void_p(), c.c_uint()
            if not x.XQueryTree(display, window, c.byref(root), c.byref(parent),
                                c.byref(children), c.byref(count)):
                break
            if children:
                x.XFree(children)
            window = parent
    finally:
        x.XUngrabServer(display)
        for value in hint:
            if value:
                x.XFree(c.c_void_p(value))
        x.XCloseDisplay(display)


def normalized(raw, minimum, maximum, flat):
    if maximum <= minimum:
        raise ValueError("Invalid stick limits")
    delta = 2 * raw - maximum - minimum
    if abs(delta) <= max(flat * 2, (maximum - minimum) // 12):
        return 0
    return max(-32767, min(32767, round(32767 * delta / (maximum - minimum))))


class Source:
    def __init__(self, fd, kind):
        self.fd = fd
        self.kind = kind
        self.sync()

    def sync(self):
        bits = pad.bitmap(self.fd, pad.EVIOCGKEY)
        self.down = {k for k in (REQUIRED[self.kind] | {L, R, ZL, ZR}) if bits & (1 << k)}
        self.limits, self.axes = {}, {}
        for axis in STICKS[self.kind]:
            data = fcntl.ioctl(self.fd, EVIOCGABS + axis, bytes(24))
            value, minimum, maximum, _, flat, _ = struct.unpack("6i", data)
            self.limits[axis] = minimum, maximum, flat
            self.axes[axis] = normalized(value, *self.limits[axis])
        self.dropped = False
        self.reorient()

    def reorient(self):
        # A held button must not become a different action when a partner joins.
        self.blocked = self.down.copy()
        self.centered = not any(self.axes.values())

    def event(self, seconds, micros, kind, key, value):
        if self.dropped:
            if kind == pad.EV_SYN and key == pad.SYN_REPORT:
                self.sync()
                return self.kind != "Wii"
        elif kind == pad.EV_SYN:
            if key == pad.SYN_DROPPED:
                self.dropped = True
            elif key == pad.SYN_REPORT and self.kind != "Wii":
                self.centered |= not any(self.axes.values())
                return True
        elif kind == EV_ABS and key in self.limits:
            self.axes[key] = normalized(value, *self.limits[key])
        elif kind == pad.EV_KEY:
            if value == 0:
                self.down.discard(key)
                self.blocked.discard(key)
            elif value == 1 and key not in self.down:
                if self.kind == "Wii" and key in WII_KEYS:
                    if not any(WII_KEYS.get(k) == WII_KEYS[key] for k in self.down):
                        wii_key(WII_KEYS[key])
                # Home on Wii is already handled by pad.py. No second shortcut.
                self.down.add(key)
        return False


def frame(sources):
    pressed = set()
    axes = dict.fromkeys(AXES, 0)
    paired = len(sources) == 2
    for side, source in sources.items():
        keys = source.down - source.blocked
        x, y = (source.axes[a] if source.centered else 0 for a in STICKS[side])
        if side == "L":
            mapping = PAIR_LEFT if paired else SOLO_LEFT
            axes[LT] = 255 if ZL in keys else 0
            if paired:
                axes[X], axes[Y] = x, y
                axes[HX] = (RIGHT in keys) - (LEFT in keys)
                axes[HY] = (DOWN in keys) - (UP in keys)
            else:
                axes[X], axes[Y] = y, -x
        else:
            mapping = PAIR_RIGHT if paired else SOLO_RIGHT
            axes[RT] = 255 if ZR in keys else 0
            if paired:
                axes[RX], axes[RY] = x, y
            else:
                axes[X], axes[Y] = -y, x
        pressed.update(mapping[k] for k in keys if k in mapping)
    if not paired:
        # Keep digital-only emulators usable with the one remaining stick.
        for axis, hat in ((X, HX), (Y, HY)):
            axes[hat] = (axes[axis] > 17000) - (axes[axis] < -17000)
    return pressed, axes


class Virtual:
    def __init__(self):
        self.fd = os.open("/dev/uinput", os.O_WRONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
        self.previous = frame({})
        try:
            # Constants from linux/uinput.h, identical on x86_64 and aarch64.
            for kind in (pad.EV_KEY, EV_ABS):
                fcntl.ioctl(self.fd, 0x40045564, kind)  # UI_SET_EVBIT
            for key in BUTTONS:
                fcntl.ioctl(self.fd, 0x40045565, key)  # UI_SET_KEYBIT
            for code, (low, high) in AXES.items():
                axis = struct.pack("H2x6i", code, 0, low, high, 0, 0, 0)
                fcntl.ioctl(self.fd, 0x401c5504, axis)  # UI_ABS_SETUP
            setup = struct.pack("HHHH80sI", 3, 0x045e, 0x028e, 0x0114, b"ZOCKO Joy-Con", 0)
            fcntl.ioctl(self.fd, 0x405c5503, setup)  # UI_DEV_SETUP
            fcntl.ioctl(self.fd, 0x5501)  # UI_DEV_CREATE
            name = fcntl.ioctl(self.fd, 0x8040552c, bytes(64)).split(b"\0")[0]
            if not re.fullmatch(rb"input\d+", name):
                raise OSError("Unexpected virtual input name")
            directory = Path("/sys/class/input") / name.decode()
            for _ in range(40):
                if any(os.access("/dev/input/" + p.name, os.R_OK) for p in directory.glob("event[0-9]*")):
                    break
                time.sleep(.025)
            else:
                raise OSError("Virtual controller was not made readable")
        except Exception:
            self.close()
            raise

    def send(self, state):
        old_keys, old_axes = self.previous
        keys, axes = state
        changes = [(pad.EV_KEY, k, int(k in keys)) for k in sorted(old_keys ^ keys)]
        changes += [(EV_ABS, k, v) for k, v in axes.items() if old_axes[k] != v]
        if changes:
            changes.append((pad.EV_SYN, pad.SYN_REPORT, 0))
            data = b"".join(pad.EVENT.pack(0, 0, *event) for event in changes)
            if os.write(self.fd, data) != len(data):
                raise OSError("Short uinput write")
            self.previous = state

    def close(self):
        # Closing the descriptor destroys the uinput device, including on exit.
        os.close(self.fd)


class Mapper(pad.Monitor):
    def __init__(self, selector):
        super().__init__(selector, self.publish)
        self.output = None
        self.sources = {}

    def probe(self, path):
        device = Path("/sys/class/input") / os.path.basename(path) / "device"
        if int((device / "id/vendor").read_text(), 16) != 0x057e:
            return None
        product = int((device / "id/product").read_text(), 16)
        if product not in SIDES or "IMU" in (device / "name").read_text():
            return None
        return product

    def attach(self, fd, product):
        if not matches(fd, product):
            return None
        side = SIDES[product]
        if side != "Wii":
            if any(source.kind == side for _, source in self.pads.values()):
                return None  # Additional controllers remain available unmodified.
            if self.output is None:
                self.output = Virtual()
            # No grabbing until the virtual controller is available. If this
            # fails, Monitor closes our fd and leaves the original usable.
            fcntl.ioctl(fd, EVIOCGRAB, 1)
        return Source(fd, side)

    def scan(self):
        super().scan()
        self.refresh()

    def remove(self, path):
        if path not in self.pads:
            return  # An earlier failed output may have released all Joy-Cons.
        super().remove(path)  # close always releases an evdev grab
        self.refresh()

    def refresh(self):
        sources = {s.kind: s for _, s in self.pads.values() if s.kind != "Wii"}
        if not sources and self.output:
            try:
                self.output.send(frame({}))
            except OSError:
                pass
            self.output.close()
            self.output = None
        if sources != self.sources:
            self.sources = sources
            for source in sources.values():
                source.reorient()
            self.publish()

    def publish(self):
        if self.output:
            try:
                self.output.send(frame(self.sources))
            except OSError:
                # A failed virtual pad must never leave the physical ones grabbed.
                for path, (_, source) in list(self.pads.items()):
                    if source.kind != "Wii":
                        super().remove(path)
                self.sources.clear()
                self.output.close()
                self.output = None


if __name__ == "__main__":
    with selectors.DefaultSelector() as selector:
        mapper = Mapper(selector)
        try:
            mapper.run()
        finally:
            mapper.close()
