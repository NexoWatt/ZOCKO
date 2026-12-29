"""Switch Pro controllers, one Joy-Con pair (or a sideways half) and Wii menu keys.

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
SIDES = {0x2006: "L", 0x2007: "R", 0x0306: "Wii", 0x0330: "Wii", 0x2009: "Pro"}
SOUTH, EAST, NORTH, WEST, CAPTURE = 304, 305, 307, 308, 309
L, R, ZL, ZR, MINUS, PLUS, HOME, LS, RS = range(310, 319)
UP, DOWN, LEFT, RIGHT = range(544, 548)
X, Y, LT, RX, RY, RT = range(6)
HX, HY = 16, 17
STICKS = {"L": (X, Y), "R": (RX, RY), "Wii": (), "Pro": (X, Y, RX, RY, HX, HY)}
# The order of these tokens is shared with os/menu/players.js. KEY_NEXT and
# KEY_PREVIOUS are Plus/Minus, not the BTN_START/SELECT used on Joy-Cons.
WII_KEYS = {103: "1", 108: "2", 105: "3", 106: "4", SOUTH: "5", EAST: "6",
            257: "7", 258: "8", 407: "9", 412: "0"}
REQUIRED = {
    "L": {L, ZL, MINUS, LS, UP, DOWN, LEFT, RIGHT, CAPTURE},
    "R": {R, ZR, PLUS, RS, SOUTH, EAST, NORTH, WEST, HOME},
    "Wii": (set(WII_KEYS) - {407, 412}) | {HOME},
    "Pro": {SOUTH, EAST, NORTH, WEST, L, R, ZL, ZR, MINUS, PLUS, HOME, LS, RS},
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
    if kind == "Pro" and not pad.gamepad(keys, axes):
        return False
    return all(axes & (1 << axis) for axis in STICKS[kind])


def wii_keys(keys):
    # Send the complete set of held buttons inside one short F8 chord. Only
    # JS holds game actions. No X key stays pressed across focus changes.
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
        def code(name):
            return x.XKeysymToKeycode(display, c.c_ulong(x.XStringToKeysym(name.encode("ascii"))))

        marker = code("F8")
        buttons = [code(WII_KEYS[k]) for k in sorted(keys)]
        if not marker or not all(buttons):
            return False
        x.XGrabServer(display)
        x.XGetInputFocus(display, c.byref(window), c.byref(revert))
        # A toolkit may give a child window focus. Stop at the first WM_CLASS.
        for _ in range(6):
            if window.value <= 1:
                break
            if x.XGetClassHint(display, window, hint):
                if not hint[1] or c.string_at(hint[1]) != b"ZockoConsole":
                    return False
                # Never turn an input into a desktop/browser shortcut or
                # release a key held by a real keyboard.
                state = (c.c_ubyte * 32)()
                held = (c.c_ubyte * 32)()
                if (x.XkbGetState(display, 0x0100, state) or state[6] & ~18 or
                        not x.XQueryKeymap(display, held) or
                        any(held[k // 8] & (1 << (k % 8)) for k in [marker, *buttons])):
                    return False
                if not xt.XTestFakeKeyEvent(display, marker, 1, c.c_ulong(0)):
                    return False
                try:
                    for button in buttons:
                        if not xt.XTestFakeKeyEvent(display, button, 1, c.c_ulong(0)):
                            return False
                        xt.XTestFakeKeyEvent(display, button, 0, c.c_ulong(0))
                finally:
                    xt.XTestFakeKeyEvent(display, marker, 0, c.c_ulong(0))
                return True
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
        self.menu = False
        self.sent = set()
        self.sync()

    def sync(self):
        bits = pad.bitmap(self.fd, pad.EVIOCGKEY)
        available = REQUIRED[self.kind] | ({407, 412} if self.kind == "Wii" else {L, R, ZL, ZR})
        self.down = {k for k in available if bits & (1 << k)}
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
        self.blocked_hats = {a for a in (HX, HY) if self.axes.get(a)}
        self.centered = not any(v for a, v in self.axes.items() if a not in (HX, HY))

    def clear_menu(self):
        if self.sent:
            self.sent.clear()
            self.send_menu()

    def send_menu(self):
        if not wii_keys(frozenset(self.sent)):
            self.sent.clear()

    def event(self, seconds, micros, kind, key, value):
        if self.dropped:
            if kind == pad.EV_SYN and key == pad.SYN_REPORT:
                self.sync()
                return self.kind != "Wii"
        elif kind == pad.EV_SYN:
            if key == pad.SYN_DROPPED:
                self.clear_menu()
                self.dropped = True
            elif key == pad.SYN_REPORT and self.kind != "Wii":
                if not self.centered:
                    self.centered = not any(v for a, v in self.axes.items() if a not in (HX, HY))
                return True
        elif kind == EV_ABS and key in self.limits:
            self.axes[key] = normalized(value, *self.limits[key])
            if not self.axes[key]:
                self.blocked_hats.discard(key)
        elif kind == pad.EV_KEY:
            if value == 0:
                self.down.discard(key)
                self.blocked.discard(key)
                if key in self.sent:
                    self.sent.remove(key)
                    self.send_menu()
            elif value == 1 and key not in self.down:
                if self.kind == "Wii" and self.menu and key in WII_KEYS:
                    self.sent.add(key)
                    self.send_menu()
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


def pro_frame(source):
    """Keep A/B and X/Y consistent with a joined Joy-Con pair."""
    keys = source.down - source.blocked
    pressed = {PAIR_RIGHT.get(key, key) for key in keys if key in BUTTONS}
    axes = {LT: 255 if ZL in keys else 0, RT: 255 if ZR in keys else 0}
    for axis, value in source.axes.items():
        if axis in (HX, HY):
            # A drifting stick must not prevent D-pad menu navigation.
            axes[axis] = 0 if axis in source.blocked_hats else (value > 0) - (value < 0)
        else:
            axes[axis] = value if source.centered else 0
    return pressed, axes


def pro_driver(device):
    # Match the physical source excluded by 72-zocko.rules. A third-party
    # driver may already present a usable pad and must not be duplicated.
    return (device / "device/driver").resolve(strict=True) == Path("/sys/bus/hid/drivers/nintendo")


def input_number(fd):
    # Bind this output to the source inputN, not a reusable event number,
    # MAC address, or a name reported by a Bluetooth peripheral.
    dev = os.fstat(fd).st_rdev
    path = Path("/sys/dev/char") / f"{os.major(dev)}:{os.minor(dev)}" / "device"
    match = re.fullmatch(r"input([0-9]+)", path.resolve(strict=True).name)
    if not match:
        raise ValueError("Invalid source input")
    return int(match[1])


class Virtual:
    def __init__(self, pro=None):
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
            label = b"ZOCKO Joy-Con"
            if pro is not None:
                # UI_SET_PHYS. The generated pair is verified in player_slots.
                fcntl.ioctl(self.fd, 0x4008556c, f"zocko-pro/input{pro}".encode() + b"\0")
                label = f"ZOCKO Pro Controller {pro}".encode()
            setup = struct.pack("HHHH80sI", 3, 0x045e, 0x028e, 0x0114, label, 0)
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
        super().__init__(selector, None)
        self.output = None
        self.sources = {}
        self.lights = {}

    def trigger(self, path):
        source = self.pads[path][1]
        if source.kind == "Pro":
            try:
                source.output.send(pro_frame(source))
            except OSError:
                self.remove(path)
                raise  # stop consuming this batch on the now-closed descriptor
            return
        # A Joy-Con SYN_REPORT feeds the virtual gamepad, not a menu
        # shortcut. Keep paired and single Joy-Cons working for players 2–4.
        self.publish()

    def probe(self, path):
        device = Path("/sys/class/input") / os.path.basename(path) / "device"
        if int((device / "id/vendor").read_text(), 16) != 0x057e:
            return None
        product = int((device / "id/product").read_text(), 16)
        if product not in SIDES or "IMU" in (device / "name").read_text():
            return None
        if product == 0x2009 and not pro_driver(device):
            return None
        return product

    def discover(self):
        # Ignore a stale Bluetooth link while its wired counterpart is live.
        # The source of a Pro proxy always remains the physical input.
        found = {}
        wii = False
        pro = set()
        for path, node in pad.devices():
            current = self.pads.get(path)
            if current and current[0] == node:
                side = current[1].kind
            else:
                try:
                    side = SIDES.get(self.probe(path))
                except (OSError, ValueError):
                    continue  # Retry incomplete hotplug on the next scan.
                if not side:
                    continue
            found[path] = node
            wii |= side == "Wii"
            if side == "Pro":
                pro.add(path)
        # Resolve all seats, including non-Nintendo pads, on the very
        # first Wii scan and every scan until the last remote disappears.
        seats = pad.player_table() if wii or pro else ()
        if pro and seats:
            for path in pro - {p.get("source", p["path"]) for p in seats}:
                found.pop(path)
        return found, seats if wii else ()

    def attach(self, fd, product):
        if not matches(fd, product):
            return None
        side = SIDES[product]
        if side == "Pro":
            # Chromium bypasses joydev for 057e:2009. Mirror one verified
            # evdev pad at a time without granting raw Bluetooth HID access.
            source = Source(fd, side)
            source.output = Virtual(input_number(fd))
            try:
                fcntl.ioctl(fd, EVIOCGRAB, 1)
            except OSError:
                source.output.close()
                raise
            return source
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
        lights = {}
        for path, (node, source) in self.pads.items():
            if source.kind != "Wii":
                continue
            if path != self.master:
                source.clear_menu()
            source.menu = path == self.master
            slot = self.players.get(path, {}).get("slot", 0)
            if slot not in range(1, 5):
                continue
            # The LED nodes may appear after evdev. Retry for up to three
            # scans per connection/slot, then leave the LEDs alone.
            key = path, node, slot
            remaining = self.lights.get(key, 3)
            if remaining:
                remaining -= 1
                try:
                    import wiiled
                    if wiiled.set_player(path, slot):
                        remaining = 0
                except (ImportError, OSError, ValueError):
                    pass  # LED support is optional. Never interrupt input.
            lights[key] = remaining
        self.lights = lights

    def remove(self, path):
        if path not in self.pads:
            return  # An earlier failed output may have released all Joy-Cons.
        source = self.pads[path][1]
        if source.kind == "Pro":
            source.output.close()
        source.clear_menu()
        super().remove(path)  # close always releases an evdev grab
        self.refresh()

    def refresh(self):
        sources = {s.kind: s for _, s in self.pads.values() if s.kind in ("L", "R")}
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
                    if source.kind in ("L", "R"):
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
