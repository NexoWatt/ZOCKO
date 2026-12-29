"""Non-exclusive gamepad controls for the browser, pointer and on-screen keyboard."""
import fcntl
import math
import os
from pathlib import Path
import selectors
import stat
import struct
import time

import pad
from nintendo import (EV_ABS, EVIOCGID, EVIOCGBIT_ABS, EVIOCGABS, SOUTH, EAST, NORTH, WEST,
                      L, R, LS, RS, MINUS, PLUS, UP, DOWN, LEFT, RIGHT, X, Y, RX, RY, HX, HY,
                      ZL, ZR, LT, RT, REQUIRED, normalized)

BUTTONS = {SOUTH: "ok", EAST: "close", WEST: "delete", NORTH: "shift",
           L: "prev", R: "next", PLUS: "enter", MINUS: "toggle", LS: "mode", RS: "mode"}
DPAD = {UP: "up", DOWN: "down", LEFT: "left", RIGHT: "right"}
# hid-wiimote exposes KEY_PREVIOUS / KEY_NEXT for minus / plus.
WII = {412: "toggle", 407: "enter", 257: "delete", 258: "shift"}
WII_DPAD = {103: "up", 108: "down", 105: "left", 106: "right"}
XPAD_DPAD = {704: "left", 705: "right", 706: "up", 707: "down"}
STICKS = (X, Y, RX, RY)
AXES = STICKS + (HX, HY)
MODE_US = 800_000
PAIR_US = 1_200_000
DEAD_ZONE = 7000
REPEAT_DELAY = .45
REPEAT_INTERVAL = .14
TRIGGERS = {ZL: "at", ZR: "symbols"}
EDIT_KEYS = {"ok", "delete", "shift", "at", "symbols"}
IDLE = (0, 0, 0)
_SYS = Path("/sys")


def _xpad_driver(fd):
    """Check the kernel binding of this open device once, independent of its name."""
    try:
        info = os.fstat(fd)
        if not stat.S_ISCHR(info.st_mode):
            return False
        number = f"{os.major(info.st_rdev)}:{os.minor(info.st_rdev)}"
        event = (_SYS / "dev/char" / number).resolve(strict=True)
        return (event.is_relative_to(_SYS / "devices") and
                (event / "device/device/driver").resolve(strict=True) == _SYS / "bus/usb/drivers/xpad")
    except (OSError, RuntimeError):
        return False  # Missing sysfs or unplug during discovery.


def speed(value):
    # Fine aim near the centre, fast travel at the edge. Additional dead
    # zone for worn sticks, even if the driver advertises no flat region.
    amount = max(0, abs(value) - DEAD_ZONE) / (32767 - DEAD_ZONE)
    return math.copysign(amount * (4 + 40 * amount), value)


class Controls:
    def __init__(self, fd, caps, actions, pointer=False, virtual=False, game=False, keyboard=False):
        self.fd = fd
        self.actions = actions
        self.pointer = pointer
        self.virtual = virtual
        self.game = game
        self.keyboard = keyboard
        self.axes_masked = game and pad.ignore_axes(fd)
        self.buttons = BUTTONS.copy()
        self.top = NORTH
        self.analog_triggers = False
        self.digital_triggers = all(caps & (1 << k) for k in TRIGGERS)
        if caps & (1 << WEST) and caps & (1 << NORTH):
            # xpad exposes Xbox X as BTN_NORTH, Y as BTN_WEST. Keep the
            # keyboard, scrolling and L1+top shortcut in the same positions.
            bus, vendor, _, _ = struct.unpack("4H", fcntl.ioctl(fd, EVIOCGID, bytes(8)))
            xbox = vendor == 0x045e or (bus == 3 and _xpad_driver(fd))
            if xbox:
                self.buttons[NORTH], self.buttons[WEST] = "delete", "shift"
                self.top = WEST
            # Sony also reports L2/R2 as buttons. Use one source only. Never
            # guess whether a generic USB pad uses Z/RZ for its right stick.
            self.analog_triggers = (xbox or vendor == 0x054c) and not any(
                caps & (1 << k) for k in TRIGGERS)
        self.dpad = DPAD.copy()
        for group in (WII_DPAD, XPAD_DPAD):
            if all(caps & (1 << k) for k in group):
                self.dpad.update(group)
        if all(caps & (1 << k) for k in REQUIRED["Wii"]):
            self.buttons.update(WII)
        elif not caps & (1 << SOUTH):
            # Linux legacy joystick buttons for common USB DirectInput pads.
            self.buttons.update({288: "ok", 289: "close", 290: "delete", 291: "shift",
                                 292: "prev", 293: "next", 296: "toggle", 297: "enter"})
            # Use the same stick positions as native_pads. On mixed layouts
            # the explicit stick clicks take precedence over spare buttons.
            for legacy, stick in ((298, LS), (299, RS)):
                if caps & (1 << legacy) and not caps & (1 << stick):
                    self.buttons[legacy] = self.buttons[stick]
        elif caps & (1 << 306) and not caps & (1 << WEST):
            # Some USB controllers report four consecutive BTN_A/B/C/X codes.
            self.buttons[306] = "delete"
        # BTN_SELECT / BTN_START are Share / Options on PS and Back / Start
        # on Xbox. Use the actual capabilities, including Wii and USB aliases.
        self.pair_keys = {k: v for k, v in self.buttons.items()
                          if v in ("toggle", "enter") and caps & (1 << k)}
        self.no_start = "enter" not in self.pair_keys.values()
        self.has_pair = not self.no_start and "toggle" in self.pair_keys.values()
        self.modifiers = pad.GUIDE | {k for k, v in self.buttons.items() if v in ("prev", "next", "enter")}
        self.scroll_keys = {k for k, v in self.buttons.items() if v == "delete"}
        self.has_dpad = any(caps & (1 << k) for k in self.dpad)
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
        # Retro USB pads often expose the D-pad as their only "stick".
        self.xy_only = not self.has_dpad and set(self.limits) == {X, Y}
        self.trigger_axes = {}
        self.pressure = {}
        if self.analog_triggers:
            # Xbox Bluetooth may expose ABS_BRAKE/GAS instead of ABS_Z/RZ.
            # Only use Z/RZ when RX/RY already identify the right stick.
            pair = (10, 9) if axes & (1 << 10) and axes & (1 << 9) else (LT, RT)
            if (pair != (LT, RT) or {RX, RY} <= self.limits.keys()) and all(axes & (1 << a) for a in pair):
                for axis, key in zip(pair, (ZL, ZR)):
                    value, lo, hi, *_ = struct.unpack("6i", fcntl.ioctl(self.fd, EVIOCGABS + axis, bytes(24)))
                    if lo != 0 or hi <= 0:
                        self.trigger_axes.clear()
                        self.pressure.clear()
                        break
                    self.trigger_axes[axis] = key, hi
                    self.pressure[key] = value / hi
        self.keyboard_buttons = self.buttons | TRIGGERS if self.digital_triggers or self.trigger_axes else self.buttons
        self.reset()

    def reset(self):
        # A held stick/button must never act on the next page, keyboard
        # or game. Wait until it is centred/released before using it again.
        self.tap = None
        self.pair_since = None
        self.pair_action = None
        self.directions = {}
        self.pending_axis = None
        self.repeat = None
        self.held.difference_update(self.pressure)
        self.blocked_triggers = {key for key, value in self.pressure.items() if value > .2}
        self.neutral = 10000 if self.keyboard else DEAD_ZONE
        self.blocked = {axis for axis, pos in self.values.items() if abs(pos) > self.neutral}
        for pair in ((X, Y), (RX, RY)):
            if not self.blocked.isdisjoint(pair):
                self.blocked.update(pair)
        self.scroll_sign = self.scroll_wait = 0
        self.travel = (0, 0)
        self.ticks = 0
        self.nudge = set()
        self.wheel_tap = 0
        self.scroll_active = False

    def virtual_motion(self):
        # Keep a single small nudge for taps pressed and released within
        # one frame. A sustained direction accelerates for long distances.
        directions = set(self.directions.values()) or self.nudge
        self.nudge = set()
        horizontal = ("right" in directions) - ("left" in directions)
        vertical = ("down" in directions) - ("up" in directions)
        wheel = self.wheel_tap
        self.wheel_tap = 0
        if self.scroll_active:
            wheel = vertical or wheel
            horizontal = vertical = 0
        if self.travel != (horizontal, vertical):
            self.travel = horizontal, vertical
            self.ticks = 0
        step = 1 + self.ticks * self.ticks // 12
        self.ticks = min(self.ticks + 1, 20)
        if horizontal and vertical:
            step = round(step / math.sqrt(2))
        return horizontal * step, vertical * step, wheel * 26000

    def motion(self):
        if self.game or self.keyboard or not self.pointer or self.dropped or not self.held.isdisjoint(self.modifiers):
            return IDLE

        def position(axis):
            return 0 if axis in self.blocked else self.values.get(axis, 0)

        dx, dy, scroll = self.virtual_motion() if self.virtual else IDLE
        if not (dx or dy) and not (self.virtual and self.xy_only):
            dx, dy = speed(position(X)), speed(position(Y))
        scale = max(1, math.hypot(dx, dy) / 44)
        # One notch even on a short flick, then repeat at most every 120 ms
        # at full deflection. Never synthesize a burst after a slow frame.
        scroll = scroll or position(RY)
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
        if self.keyboard:
            # A D-pad takes priority over a drifting stick. A Joy-Con also
            # mirrors its own stick as a hat, so preserve that first step.
            if code not in STICKS:
                mirrored = name in self.directions.values()
                for axis in STICKS:
                    if self.directions.pop(axis, None):
                        self.blocked.update((X, Y) if axis in (X, Y) else (RX, RY))
                if mirrored:
                    self.directions[code] = name
                    return
            # Only one direction per tilt, including duplicate hat/key reports.
            other = any(source != code for source in self.directions)
            self.directions[code] = name
            if not other and not self.tap and self.held.issubset(self.dpad):
                self.actions.append(name)
                self.repeat = name, None
            return
        if name not in self.directions.values() and self.held.isdisjoint(self.modifiers):
            if self.pointer and self.virtual:
                if not self.scroll_active:
                    self.nudge.add(name)
                elif name in ("up", "down"):
                    self.wheel_tap = 1 if name == "down" else -1
            else:
                self.actions.append(name)
        self.directions[code] = name
        self.tap = None

    def keyboard_axis(self):
        # Choose the dominant stick axis after both samples in a report.
        # Lock it until centred so rolling off a diagonal cannot add a step.
        if self.pending_axis is None:
            return
        pair = (X, Y) if self.pending_axis in (X, Y) else (RX, RY)
        self.pending_axis = None
        active = next((a for a in pair if a in self.directions), None)
        code = active if active is not None else max(pair, key=lambda a: abs(self.values.get(a, 0)))
        pos = self.values.get(code, 0)
        if abs(pos) <= 10000:
            self.directions.pop(code, None)
            if active is not None and any(abs(self.values.get(a, 0)) > 10000 for a in pair):
                self.blocked.update(pair)
        elif abs(pos) >= 18000:
            if any(source not in STICKS for source in self.directions):
                self.blocked.update(pair)
                return
            names = ("left", "right") if code in (X, RX) else ("up", "down")
            self.direction(code, names[pos > 0])

    def keyboard_tick(self, now):
        self.keyboard_axis()
        if not self.repeat:
            return
        name, due = self.repeat
        if name not in self.directions.values():
            self.repeat = None
        elif due is None:
            self.repeat = name, now + REPEAT_DELAY
        elif now >= due and not self.actions:
            # No catch-up burst after a slow frame. Never repeat a character.
            self.actions.append(name)
            self.repeat = name, now + REPEAT_INTERVAL

    def axis(self, code, value):
        pos = normalized(value, *self.limits[code])
        self.values[code] = pos
        if self.game:
            return  # Keep the live position only, to block held axes on exit.
        if code in STICKS:
            if code in self.blocked:
                pair = (X, Y) if code in (X, Y) else (RX, RY)
                if all(abs(self.values.get(axis, 0)) <= self.neutral for axis in pair):
                    self.blocked.difference_update(pair)
                return
            if self.keyboard:
                self.pending_axis = code
                return
            if self.pointer and not (self.virtual and self.xy_only):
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
            self.reset()
            self.actions.clear()
            return
        if self.pending_axis is not None and (kind != EV_ABS or key not in STICKS or
                key == self.pending_axis or (key in (X, Y)) != (self.pending_axis in (X, Y))):
            self.keyboard_axis()
        if kind == EV_ABS and key in self.limits:
            self.axis(key, value)
            return
        if kind == EV_ABS and key in self.trigger_axes:
            key, hi = self.trigger_axes[key]
            self.pressure[key] = value / hi
            if self.game or not self.keyboard:
                return
            if self.pressure[key] <= .2:
                self.blocked_triggers.discard(key)
                if key not in self.held:
                    return
                value = 0
            elif self.pressure[key] >= .65 and key not in self.blocked_triggers:
                value = 1
            else:
                return
            kind = pad.EV_KEY
        if kind != pad.EV_KEY or value not in (0, 1):
            return
        keyboard = self.keyboard and not self.game
        buttons = self.keyboard_buttons if keyboard else self.buttons
        stamp = seconds * 1_000_000 + micros
        if value:
            if key in self.held:
                return
            if keyboard and key in self.dpad and self.tap and buttons[self.tap[0]] in EDIT_KEYS:
                # A late duplicate of a hat report must not cancel the letter
                # already being confirmed or move selection under the press.
                self.direction(key, self.dpad[key])
                self.held.add(key)
                return
            if keyboard and key not in self.dpad:
                self.repeat = None
            previous = self.tap
            self.tap = None
            self.pair_since = None  # Any third key cancels the chord.
            if not self.game and not keyboard and self.pointer and self.virtual:
                if key in self.modifiers:
                    self.reset()
                elif key in self.scroll_keys:
                    self.scroll_active = True
                    if self.directions:
                        self.held.add(key)
                        return
            # Both presses must be fresh on this controller. Never infer a
            # press from EVIOCGKEY after a mode change, hotplug or dropped SYN.
            pair = ({self.buttons.get(previous[0]), self.buttons.get(key)}
                    if previous and self.held == {previous[0]} and stamp >= previous[1] else set())
            if pair == {"toggle", "enter"} and key in self.pair_keys and previous[0] in self.pair_keys:
                self.pair_action = "hold-pair"
                self.pair_since = stamp
            elif pair == {"toggle", "shift"}:
                # View + Y / Share + triangle. Use the actual face position
                # (xpad swaps NORTH/WEST), not a hardcoded Linux button id.
                self.pair_action = "hold-keyboard"
                self.pair_since = stamp
            elif self.game:
                if not self.held and key in self.buttons:
                    self.tap = key, stamp
            elif key in self.dpad:
                self.direction(key, self.dpad[key])
            elif previous and {previous[0], key} == {L, self.top}:
                self.actions.append("toggle")
            elif key in buttons and (not self.held or
                    (keyboard and buttons[key] in EDIT_KEYS and self.held.issubset(self.directions)
                     and self.held.issubset(self.dpad))):
                self.tap = key, stamp
            self.held.add(key)
        else:
            if self.pair_since is not None and key in self.held:
                threshold = MODE_US if self.pair_action == "hold-keyboard" else PAIR_US
                if stamp - self.pair_since >= threshold:
                    self.actions.append(self.pair_action)
                self.pair_since = None
            self.held.discard(key)
            if key in self.dpad:
                self.directions.pop(key, None)
            # Delay actions until release so L1 + R1 + Start in any order
            # cannot move the cursor or submit a form on its way back home.
            if self.tap and self.tap[0] == key:
                action = buttons[key]
                duration = stamp - self.tap[1]
                if duration >= MODE_US and (action == "enter" or (action == "shift" and self.no_start)):
                    action = "hold-start"
                if self.game:
                    if not self.has_pair and action == "hold-start":
                        self.actions.append("hold-pair")
                elif duration >= 0 and (action != "toggle" or duration <= pad.SHORT_US):
                    self.actions.append(action)
                self.tap = None
            if not self.game and not keyboard and self.pointer and self.virtual and (key in self.modifiers or key in self.scroll_keys):
                # Discard held directions on modifier release. Only an
                # unconsumed wheel tap can survive to the end of this frame.
                wheel = self.wheel_tap if key in self.scroll_keys else 0
                self.reset()
                self.wheel_tap = wheel


class BrowserPads(pad.Monitor):
    """Poll while browsing. Reopen evdev on entry to drop all old inputs."""
    def __init__(self):
        super().__init__(selectors.DefaultSelector(), None)
        self.actions = []
        self.deadline = 0
        self.last_poll = 0
        self.pointer = False
        self.virtual = False
        self.game = False
        self.keyboard = False

    def scan(self):
        # Only produce keyboard and pointer input for the current master.
        # Games keep their own independent readers for all controllers.
        super().scan(master_only=True)

    def attach(self, fd, kind):
        caps = pad.bitmap(fd, pad.EVIOCGBIT_KEY)
        if pad.controller_fd(fd, caps):
            return Controls(fd, caps, self.actions, self.pointer, self.virtual, self.game, self.keyboard)

    def set_game(self, enabled):
        """Lock this browser reader to the deliberate mode chord. Leave evdev ungrabbed."""
        if self.game != enabled:
            self.game = enabled
            self.actions.clear()
            if not enabled and any(c.axes_masked for _, c in self.pads.values()):
                # Reopen unfiltered and sample the current stick/button state
                # so a held control cannot move or click in the browser.
                self.refocus()
                return
            for _, controls in self.pads.values():
                controls.game = enabled
                controls.axes_masked = enabled and pad.ignore_axes(controls.fd)
                controls.reset()

    def set_pointer(self, enabled):
        self._set_modes(enabled, self.virtual)

    def set_keyboard(self, enabled):
        """Only the visible key grid opts in to repeats and trigger shortcuts."""
        if self.keyboard != enabled:
            self.keyboard = enabled
            for _, controls in self.pads.values():
                controls.keyboard = enabled
                controls.reset()

    def set_virtual_pointer(self, enabled):
        """Use the D-pad as a mouse only while web pointer input is active."""
        self._set_modes(self.pointer, enabled)

    def _set_modes(self, pointer, virtual):
        if (self.pointer, self.virtual) != (pointer, virtual):
            self.pointer, self.virtual = pointer, virtual
            for _, controls in self.pads.values():
                controls.pointer, controls.virtual = pointer, virtual
                controls.reset()

    def motion(self):
        """One 30 ms tick in 1080p pixels and wheel notches (+ down)."""
        if not self.game and self.pointer and self.master in self.pads:
            return self.pads[self.master][1].motion()
        return IDLE

    def refocus(self):
        # A single read can leave more than 128 old events queued. New evdev
        # clients start empty and Controls.sync() blocks held buttons/sticks.
        super().close()
        self.deadline = 0
        self.poll()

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
        if self.keyboard and not self.game and self.master in self.pads:
            self.pads[self.master][1].keyboard_tick(now)
        return tuple(self.actions)

    def close(self):
        if self.selector is not None:
            super().close()
            self.selector.close()
            self.selector = None


class InputWatch:
    """Wake the locked helper on input. The browser has its own gamepad reader."""

    def __init__(self, glib, pads, requests, poll):
        self.glib, self.pads, self.requests, self.poll = glib, pads, requests, poll
        self.sources = []
        self.period = 0
        self.failed = False
        self.last = self.retry = 0

    def close(self):
        for source in self.sources:
            self.glib.source_remove(source)
        self.sources.clear()
        self.period = 0

    def _tick(self):
        if self.poll():
            return True
        self.close()
        return False

    def _ready(self, _fd, condition):
        now = time.monotonic()
        if condition != self.glib.IOCondition.IN:
            self.failed = True
        elif now - self.last >= .030:
            self.last = now
            return self._tick()
        # A request for a new window must stay queued until focus catches
        # up. Avoid spinning on that pipe or on a noisy pad. The next
        # regular focus refresh can restore the watches after the cooldown.
        self.retry = now + .5
        self.update(True)
        return False

    def update(self, active):
        """Call on mode changes and the existing periodic focus refresh."""
        period = 30 if active else 0
        if (active and self.pads.game and not self.failed and time.monotonic() >= self.retry
                and all(ctrl.axes_masked for _, ctrl in self.pads.pads.values())):
            period = 500  # Still scan for hotplug, refresh the boost lease and heartbeat.
        if period == self.period:
            return
        self.close()
        if period == 500:
            try:
                # epoll's descriptor stays valid when gamepads come and go.
                # Keep all key events: a third button must cancel a shortcut.
                io = self.glib.IOCondition
                for fd in (self.pads.selector.fileno(), self.requests):
                    if fd is not None:
                        self.sources.append(self.glib.io_add_watch(
                            fd, self.glib.PRIORITY_DEFAULT, io.IN | io.ERR | io.HUP | io.NVAL, self._ready))
            except (AttributeError, OSError, TypeError, ValueError, RuntimeError):
                self.close()
                self.failed = True
                period = 30
        if period:
            self.sources.append(self.glib.timeout_add(period, self._tick))
        self.period = period
