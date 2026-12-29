"""Stateless evdev snapshots for the emulator's fixed Xbox-style ports.

The input is one validated emulator_pads.inventory() entry. Keep discovery,
sync, focus, Home and uinput in the caller. Never merge players' snapshots.
"""

# Output codes match os/bin/nintendo.py Virtual. xpad calls the *west*
# position BTN_X (307) rather than BTN_WEST (308).
SOUTH, EAST, WEST, NORTH = 304, 305, 307, 308
LB, RB, SELECT, START, LS, RS = 310, 311, 314, 315, 317, 318
X, Y, LT, RX, RY, RT = range(6)
HX, HY = 16, 17
DPADS = ((544, 545, 546, 547), (103, 108, 105, 106), (706, 707, 704, 705))


def _stick(raw, bounds):
    low, high = bounds
    span = high - low
    delta = 2 * raw - low - high
    # Both middle samples of 0..255 and -32768..32767 are neutral. Keep
    # the emulator's dead zone and avoid reapplying a Pro proxy's dead zone.
    if abs(delta) <= 1 and span > 1:
        return 0
    return max(-32767, min(32767, round(32767 * delta / span)))


def _pressure(raw, bounds):
    low, high = bounds
    return max(0, min(255, round(255 * (raw - low) / (high - low))))


class Translator:
    """Translate complete reports, including releases and an empty snapshot."""

    def __init__(self, pad, system):
        keys = set(pad['keys'])
        device = (pad['vendor'], pad['product'])
        wii = device in ((0x057e, 0x0306), (0x057e, 0x0330))
        legacy = not {304, 305} <= keys
        limits = {axis: (lo, hi) for axis, (lo, hi) in pad['axis_ranges'].items()
                  if hi > lo and not wii}
        # Source key codes for each output position. A Pro *proxy* already
        # uses xpad positions. Never swap its buttons a second time.
        if wii:
            # Sideways Wii Remote, D-pad to the left, per the udev profiles.
            buttons = {SOUTH: 257, EAST: 258, WEST: 305, NORTH: 304, SELECT: 412, START: 407}
            triggers = (None, None)
            if system == 'n64':
                # Mupen64Plus-Next A/B/Z = RetroPad B/Y/L2. Use 2, 1, rear B.
                buttons = {SOUTH: 258, WEST: 257, NORTH: 304, SELECT: 412, START: 407}
                triggers = (305, None)
        elif not legacy:
            west = 306 if 306 in keys and 308 not in keys else pad['west']
            buttons = {SOUTH: 304, EAST: 305, WEST: west, NORTH: 308 if west == 307 else 307,
                       LB: 310, RB: 311, SELECT: 314, START: 315, LS: 317, RS: 318}
            if device == (0x057e, 0x2009):
                buttons.update({SOUTH: 305, EAST: 304, WEST: 307, NORTH: 308})
            triggers = (312, 313)
        elif {288, 289} <= keys:
            buttons = {SOUTH: 288, EAST: 289, WEST: 290, NORTH: 291, LB: 292, RB: 293,
                       SELECT: 314 if 314 in keys else 296, START: 315 if 315 in keys else 297,
                       LS: 317 if 317 in keys else 298, RS: 318 if 318 in keys else 299}
            triggers = (294, 295)
        else:
            raise ValueError('Missing gamepad action buttons')
        buttons = {out: code for out, code in buttons.items() if code in keys}
        if system in ('nes', 'fds'):
            for action, spare in ((START, NORTH), (SELECT, WEST)):
                if action not in buttons and spare in buttons:
                    buttons[action] = buttons.pop(spare)
        if system == 'n64':
            if WEST not in buttons and EAST in buttons:
                buttons[WEST] = buttons.pop(EAST)  # Two-button pad needs N64 B.
        if system in ('n64', 'sms', 'gg', 'gamegear', 'megadrive', 'md'):
            # Preserve the compact-pad Start/Pause fallback on fixed ports.
            if START not in buttons and NORTH in buttons:
                buttons[START] = buttons.pop(NORTH)

        self.dpad = (106, 105, 103, 108) if wii else next(
            (group for group in DPADS if keys.issuperset(group)), ())
        self.hat = {HX, HY} <= limits.keys()
        self.digital_stick = (not {X, Y} <= limits.keys()
                              and system in ('n64', 'gc', 'gamecube', 'wii', 'psp'))
        # DirectInput and some Bluetooth pads use Z/RZ for the right stick,
        # with separate digital or brake/gas trigger reports instead.
        alt_right = ({LT, RT} <= limits.keys() and RX not in limits and RY not in limits and
                     (legacy or keys.issuperset(triggers) or {9, 10} <= limits.keys()
                      or limits[LT][0] < 0 and limits[RT][0] < 0))
        right = (LT, RT) if alt_right else (RX, RY)
        self.sticks = tuple((output, raw) for output, raw in zip((X, Y, RX, RY), (X, Y, *right))
                            if raw in limits)
        # Linux also defines HAT1Y/X as pressure-sensitive left/right
        # shoulders and HAT2Y/X as the respective lower triggers.
        self.shoulders = tuple((out, a) for out, a in ((LB, 19), (RB, 18))
                               if a in limits and limits[a][0] >= 0 and out not in buttons)
        self.triggers = []
        for output, button, fallback in ((LT, triggers[0], (10, 21)), (RT, triggers[1], (9, 20))):
            axes = fallback if alt_right else (output, *fallback)
            axis = next((a for a in axes if a in limits and (a in (LT, RT) or limits[a][0] >= 0)), None)
            key = button if button in keys else None
            if output == LT and system == 'n64' and axis is None and key is None:
                # Give pads with just one shoulder pair or four face
                # buttons a Z trigger. Never bind a key to two controls.
                key = buttons.pop(LB, None)
                if key is None:
                    key = buttons.pop(EAST, None)
            self.triggers.append((output, axis, key))
        self.buttons = tuple(buttons.items())
        self.limits = limits
        self.keys = frozenset(buttons.values()) | frozenset(self.dpad)
        self.keys |= frozenset(k for _, _, k in self.triggers if k is not None)
        self.axes = frozenset(a for _, a in self.sticks + self.shoulders)
        self.axes |= frozenset(a for _, a, _ in self.triggers if a is not None)
        if self.hat:
            self.axes |= {HX, HY}

    def frame(self, down, values):
        pressed = {out for out, key in self.buttons if key in down}
        axes = {X: 0, Y: 0, LT: 0, RX: 0, RY: 0, RT: 0, HX: 0, HY: 0}
        for out, code in self.sticks:
            if code in values:
                axes[out] = _stick(values[code], self.limits[code])
        for out, code in self.shoulders:
            if code in values and _pressure(values[code], self.limits[code]) >= 128:
                pressed.add(out)
        for out, code, button in self.triggers:
            if code is not None and code in values:
                # Sony pads also report the trigger as a button. Preserve
                # partial pressure rather than snapping it to full travel.
                axes[out] = _pressure(values[code], self.limits[code])
            elif button is not None and button in down:
                axes[out] = 255
        if self.dpad:
            up, bottom, left, right = self.dpad
            axes[HX] = (right in down) - (left in down)
            axes[HY] = (bottom in down) - (up in down)
        if self.hat:
            for code in (HX, HY):
                if code in values:
                    value = _stick(values[code], self.limits[code])
                    if value:
                        axes[code] = (value > 0) - (value < 0)
        if not self.dpad and not self.hat:
            # Retro USB adapters often report their D-pad as ABS_X/Y.
            for code, hat in ((X, HX), (Y, HY)):
                axes[hat] = (axes[code] > 16384) - (axes[code] < -16384)
        if self.digital_stick:
            axes[X], axes[Y] = 32767 * axes[HX], 32767 * axes[HY]
        return pressed, axes
