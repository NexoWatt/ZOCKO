"""Non-exclusive browser keyboard controls. The GTK caller decides when to listen."""
import fcntl
import selectors
import struct
import time

import pad
from nintendo import (EV_ABS, EVIOCGBIT_ABS, EVIOCGABS, SOUTH, EAST, NORTH, WEST,
                      L, R, MINUS, PLUS, UP, DOWN, LEFT, RIGHT, X, Y, RX, RY, HX, HY,
                      REQUIRED, normalized)

BUTTONS = {SOUTH: "ok", EAST: "close", WEST: "delete", NORTH: "shift",
           L: "prev", R: "next", PLUS: "enter", MINUS: "toggle"}
DPAD = {UP: "up", DOWN: "down", LEFT: "left", RIGHT: "right"}
# hid-wiimote exposes KEY_PREVIOUS / KEY_NEXT for minus / plus.
WII = {412: "toggle", 407: "enter", 257: "delete", 258: "shift"}
WII_DPAD = {103: "up", 108: "down", 105: "left", 106: "right"}
AXES = (X, Y, RX, RY, HX, HY)


class Controls:
    def __init__(self, fd, caps, actions):
        self.fd = fd
        self.actions = actions
        self.buttons = BUTTONS.copy()
        self.dpad = DPAD.copy()
        if all(caps & (1 << k) for k in REQUIRED["Wii"]):
            self.buttons.update(WII)
            self.dpad.update(WII_DPAD)
        elif not caps & (1 << SOUTH):
            self.buttons.update({288: "ok", 289: "close"})
        self.sync()

    def sync(self):
        bits = pad.bitmap(self.fd, pad.EVIOCGKEY)
        self.held = {i for i in range(bits.bit_length()) if bits & (1 << i)}
        self.tap = None
        self.dropped = False
        self.limits = {}
        self.directions = {}
        self.blocked = set()
        axes = int.from_bytes(fcntl.ioctl(self.fd, EVIOCGBIT_ABS, bytes(8)), "little")
        for axis in AXES:
            if axes & (1 << axis):
                data = fcntl.ioctl(self.fd, EVIOCGABS + axis, bytes(24))
                value, lo, hi, _, flat, _ = struct.unpack("6i", data)
                if hi > lo:
                    self.limits[axis] = lo, hi, flat
                    if abs(normalized(value, lo, hi, flat)) > 10000:
                        self.blocked.add(axis)

    def direction(self, code, name):
        # A sideways Joy-Con can report the same move as a stick and a hat.
        if self.directions.get(code) == name:
            return  # Small movements of a held stick shouldn't cancel OK.
        if (name not in self.directions.values() and
                self.held.isdisjoint(pad.GUIDE | pad.CHORD)):
            self.actions.append(name)
        self.directions[code] = name
        self.tap = None

    def axis(self, code, value):
        pos = normalized(value, *self.limits[code])
        if abs(pos) <= 10000:
            self.blocked.discard(code)
            self.directions.pop(code, None)
        elif code not in self.blocked and abs(pos) >= 18000:
            pair = ("left", "right") if code in (X, RX, HX) else ("up", "down")
            self.direction(code, pair[pos > 0])

    def event(self, seconds, micros, kind, key, value):
        # Monitor.read() also serves the Home shortcut. Here events only append
        # local UI actions and never request a switch to another application.
        if self.dropped:
            if kind == pad.EV_SYN and key == pad.SYN_REPORT:
                self.sync()
            return
        if kind == pad.EV_SYN and key == pad.SYN_DROPPED:
            self.dropped = True
            return
        if kind == EV_ABS and key in self.limits:
            self.axis(key, value)
            return
        if kind != pad.EV_KEY or value not in (0, 1):
            return
        stamp = seconds * 1_000_000 + micros
        if value:
            if key in self.held:
                return
            previous = self.tap
            self.tap = None
            if key in self.dpad:
                self.direction(key, self.dpad[key])
            elif previous and {previous[0], key} == {L, NORTH}:
                self.actions.append("toggle")
            elif not self.held and key in self.buttons:
                self.tap = key, stamp
            self.held.add(key)
        else:
            self.held.discard(key)
            if key in self.dpad:
                self.directions.pop(key, None)
            # Delay actions until release so L1 + R1 + Start in any order
            # cannot move the cursor or submit a form on its way back home.
            if self.tap and self.tap[0] == key:
                action = self.buttons[key]
                if action != "toggle" or 0 <= stamp - self.tap[1] <= pad.SHORT_US:
                    self.actions.append(action)
                self.tap = None


class BrowserPads(pad.Monitor):
    """Call poll() regularly, including while hidden to discard unrelated inputs."""
    def __init__(self):
        super().__init__(selectors.DefaultSelector(), None)
        self.actions = []
        self.deadline = 0

    def attach(self, fd, kind):
        caps = pad.bitmap(fd, pad.EVIOCGBIT_KEY)
        if pad.gamepad(caps):
            return Controls(fd, caps, self.actions)

    def poll(self):
        if self.selector is None:
            return ()
        now = time.clock_gettime(time.CLOCK_BOOTTIME)
        if now >= self.deadline:
            if now > self.deadline + 1 and self.pads:
                super().close()  # Discard stale events after suspend.
            self.scan()
            self.deadline = now + 1
        self.actions.clear()
        for key, _ in self.selector.select(0):
            if key.data in self.pads:
                self.read(key.data)
        return tuple(self.actions)

    def close(self):
        if self.selector is not None:
            super().close()
            self.selector.close()
            self.selector = None
