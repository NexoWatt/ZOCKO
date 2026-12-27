"""Non-exclusive gamepad controls for the browser, pointer and on-screen keyboard."""
import fcntl
import math
import selectors
import struct
import time

import pad
from nintendo import (EV_ABS, EVIOCGBIT_ABS, EVIOCGABS, SOUTH, EAST, NORTH, WEST,
                      L, R, LS, RS, MINUS, PLUS, UP, DOWN, LEFT, RIGHT, X, Y, RX, RY, HX, HY,
                      REQUIRED, normalized)

BUTTONS = {SOUTH: "ok", EAST: "close", WEST: "delete", NORTH: "shift",
           L: "prev", R: "next", PLUS: "enter", MINUS: "toggle", LS: "mode", RS: "mode"}
DPAD = {UP: "up", DOWN: "down", LEFT: "left", RIGHT: "right"}
# hid-wiimote exposes KEY_PREVIOUS / KEY_NEXT for minus / plus.
WII = {412: "toggle", 407: "enter", 257: "delete", 258: "shift"}
WII_DPAD = {103: "up", 108: "down", 105: "left", 106: "right"}
STICKS = (X, Y, RX, RY)
AXES = STICKS + (HX, HY)
MODE_US = 800_000
DEAD_ZONE = 7000
IDLE = (0, 0, 0)


def speed(value):
    # Fine aim near the centre, fast travel at the edge. Additional dead
    # zone for worn sticks, even if the driver advertises no flat region.
    amount = max(0, abs(value) - DEAD_ZONE) / (32767 - DEAD_ZONE)
    return math.copysign(amount * (4 + 40 * amount), value)


class Controls:
    def __init__(self, fd, caps, actions, pointer=False):
        self.fd = fd
        self.actions = actions
        self.pointer = pointer
        self.buttons = BUTTONS.copy()
        self.dpad = DPAD.copy()
        if all(caps & (1 << k) for k in REQUIRED["Wii"]):
            self.buttons.update(WII)
            self.dpad.update(WII_DPAD)
        elif not caps & (1 << SOUTH):
            # Linux legacy joystick buttons for common USB DirectInput pads.
            self.buttons.update({288: "ok", 289: "close", 290: "delete", 291: "shift",
                                 292: "prev", 293: "next", 296: "toggle", 297: "enter"})
        self.sync()

    def sync(self):
        bits = pad.bitmap(self.fd, pad.EVIOCGKEY)
        self.held = {i for i in range(bits.bit_length()) if bits & (1 << i)}
        self.dropped = False
        self.limits = {}
        self.values = {}
        axes = int.from_bytes(fcntl.ioctl(self.fd, EVIOCGBIT_ABS, bytes(8)), "little")
        for axis in AXES:
            if axes & (1 << axis):
                data = fcntl.ioctl(self.fd, EVIOCGABS + axis, bytes(24))
                value, lo, hi, _, flat, _ = struct.unpack("6i", data)
                if hi > lo:
                    self.limits[axis] = lo, hi, flat
                    self.values[axis] = normalized(value, lo, hi, flat)
        self.reset()

    def reset(self):
        # A held stick/button must never act on the next page, keyboard
        # or game. Wait until it is centred/released before using it again.
        self.tap = None
        self.directions = {}
        self.blocked = {axis for axis, pos in self.values.items() if abs(pos) > DEAD_ZONE}
        for pair in ((X, Y), (RX, RY)):
            if not self.blocked.isdisjoint(pair):
                self.blocked.update(pair)
        self.scroll_sign = self.scroll_wait = 0

    def motion(self):
        if not self.pointer or self.dropped or not self.held.isdisjoint(pad.GUIDE | pad.CHORD):
            return IDLE

        def position(axis):
            return 0 if axis in self.blocked else self.values.get(axis, 0)

        dx, dy = speed(position(X)), speed(position(Y))
        scale = max(1, math.hypot(dx, dy) / 44)
        # One notch even on a short flick, then repeat at most every 120 ms
        # at full deflection. Never synthesize a burst after a slow frame.
        scroll = position(RY)
        # A lower release threshold prevents jitter from restarting repeats.
        threshold = DEAD_ZONE if self.scroll_sign else 11000
        sign = (scroll > threshold) - (scroll < -threshold)
        wheel = 0
        if sign and (sign != self.scroll_sign or not self.scroll_wait):
            wheel = sign
            self.scroll_wait = 3 + (32767 - abs(scroll)) // 2000
        elif self.scroll_wait:
            self.scroll_wait -= 1
        self.scroll_sign = sign
        return round(dx / scale), round(dy / scale), wheel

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
        self.values[code] = pos
        if code in STICKS:
            if code in self.blocked:
                pair = (X, Y) if code in (X, Y) else (RX, RY)
                if all(abs(self.values.get(axis, 0)) <= DEAD_ZONE for axis in pair):
                    self.blocked.difference_update(pair)
                return
            if self.pointer:
                return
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
                duration = stamp - self.tap[1]
                if action == "enter" and duration >= MODE_US:
                    action = "hold-start"
                if duration >= 0 and (action != "toggle" or duration <= pad.SHORT_US):
                    self.actions.append(action)
                self.tap = None


class BrowserPads(pad.Monitor):
    """Call poll() regularly, including while hidden to discard unrelated inputs."""
    def __init__(self):
        super().__init__(selectors.DefaultSelector(), None)
        self.actions = []
        self.deadline = 0
        self.last_poll = 0
        self.pointer = False

    def attach(self, fd, kind):
        caps = pad.bitmap(fd, pad.EVIOCGBIT_KEY)
        if pad.gamepad(caps):
            return Controls(fd, caps, self.actions, self.pointer)

    def set_pointer(self, enabled):
        if self.pointer != enabled:
            self.pointer = enabled
            for _, controls in self.pads.values():
                controls.pointer = enabled
                controls.reset()

    def motion(self):
        """One 30 ms tick in 1080p pixels and wheel notches (+ down)."""
        if self.pointer:
            for _, controls in self.pads.values():
                movement = controls.motion()
                if movement != IDLE:
                    return movement  # Never add up drift or speed across pads.
        return IDLE

    def poll(self):
        if self.selector is None:
            return ()
        now = time.clock_gettime(time.CLOCK_BOOTTIME)
        if now > self.last_poll + 1 and self.pads:
            # Reopen evdev to discard queued clicks after suspend or a stall.
            super().close()
            self.deadline = 0
        self.last_poll = now
        if now >= self.deadline:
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
