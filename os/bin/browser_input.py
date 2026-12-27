"""One-way key delivery from the OS dock to the focused external browser.

No text buffers, clipboard, subprocesses or per-key diagnostics. The dock
selects a browser XID. Verify that same XID again while sending every key.
"""
import contextlib
import ctypes as c
import time


_CLASSES = {b"ZockoBrowser", b"ZockoStream", b"ZockoCatalog"}
_COMMANDS = {
    "Tab": (None, "Tab"), "Shift+Tab": ("Shift_L", "Tab"),
    "Return": (None, "Return"), "BackSpace": (None, "BackSpace"),
    "Escape": (None, "Escape"), "Left": (None, "Left"), "Right": (None, "Right"),
    "Up": (None, "Up"), "Down": (None, "Down"),
    "Page_Up": (None, "Page_Up"), "Page_Down": (None, "Page_Down"),
    "Alt+Left": ("Alt_L", "Left"), "Alt+Right": ("Alt_L", "Right"),
    "Ctrl+r": ("Control_L", "r"), "Ctrl+plus": ("Control_L", "plus"),
    "Ctrl+minus": ("Control_L", "minus"), "Ctrl+0": ("Control_L", "0"),
    "Ctrl+j": ("Control_L", "j"),
}
_U = c.c_ulong
_PTR = c.c_void_p


@contextlib.contextmanager
def _atomic(x, display):
    # Prevent a different X client taking focus between the checks and XTest.
    x.XGrabServer(display)
    try:
        yield
    finally:
        x.XUngrabServer(display)
        x.XSync(display, 0)


def _active(x, display, xid):
    focus, revert = _U(), c.c_int()
    x.XGetInputFocus(display, c.byref(focus), c.byref(revert))
    if focus.value != xid:
        return False

    # Openbox's foreground client must also agree with the keyboard focus.
    prop = _U(x.XInternAtom(display, b"_NET_ACTIVE_WINDOW", 1))
    if not prop.value:
        return False
    actual, fmt, count, pending, data = _U(), c.c_int(), _U(), _U(), _PTR()
    hint = (_PTR * 2)()
    try:
        result = x.XGetWindowProperty(display, _U(x.XDefaultRootWindow(display)), prop,
                                      0, 1, 0, 33, c.byref(actual), c.byref(fmt),
                                      c.byref(count), c.byref(pending), c.byref(data))
        if (result or not data or actual.value != 33 or fmt.value != 32 or
                count.value != 1 or pending.value or c.cast(data, c.POINTER(_U))[0] != xid):
            return False
        if not (x.XGetClassHint(display, focus, hint) and hint[1] and c.string_at(hint[1]) in _CLASSES):
            return False
        # XkbStateRec.mods. Refuse held shortcuts or shifted/locked input.
        # Num Lock (Mod2) does not affect the non-keypad keys used below.
        state = (c.c_ubyte * 32)()
        return x.XkbGetState(display, 0x0100, state) == 0 and not state[6] & ~16
    finally:
        for pointer in (data, *hint):
            if pointer:
                x.XFree(_PTR(pointer) if isinstance(pointer, int) else pointer)


def _press(xt, display, codes):
    if not all(codes):
        return False
    pressed = []
    ok = True
    try:
        for code in codes:
            if not xt.XTestFakeKeyEvent(display, code, 1, _U(0)):
                ok = False
                break
            pressed.append(code)
    finally:
        for code in reversed(pressed):
            if not xt.XTestFakeKeyEvent(display, code, 0, _U(0)):
                ok = False
    return ok


def _spare(x, display):
    low, high, width = c.c_int(), c.c_int(), c.c_int()
    x.XDisplayKeycodes(display, c.byref(low), c.byref(high))
    rows = x.XGetKeyboardMapping(display, low, high.value - low.value + 1, c.byref(width))
    if not rows:
        return 0
    try:
        for code in range(high.value, low.value, -1):
            start = (code - low.value) * width.value
            if width.value and not any(rows[start:start + width.value]):
                return code
    finally:
        x.XFree(rows)
    return 0


def _deliver(x, xt, display, xid, key):
    def code_for(name):
        return x.XKeysymToKeycode(display, _U(x.XStringToKeysym(name.encode("ascii"))))

    with _atomic(x, display):
        if not _active(x, display, xid):
            return False
        mods = []
        if key in _COMMANDS:
            modifier, name = _COMMANDS[key]
            if modifier:
                mods.append(code_for(modifier))
            if key != "Ctrl+plus":
                return _press(xt, display, [*mods, code_for(name)])
            key = "+"
        value = ord(key)
        symbol = value if value < 256 else 0x01000000 | value
        code = x.XKeysymToKeycode(display, _U(symbol))
        for level in (0, 1):
            if code and x.XkbKeycodeToKeysym(display, code, 0, level) == symbol:
                if level:
                    mods.append(code_for("Shift_L"))
                return _press(xt, display, [*mods, code])

        # An unmapped character (e.g. ü on a US layout) needs a temporary
        # keysym. Never overwrite an assigned key. X clients must process the
        # mapping notification outside the grab before and after the key.
        spare = _spare(x, display)
        if not spare:
            return False
        x.XChangeKeyboardMapping(display, spare, 2, (_U * 2)(symbol, symbol), 1)
    try:
        time.sleep(0.04)
        with _atomic(x, display):
            if not _active(x, display, xid):
                return False
            ok = _press(xt, display, [*mods, spare])
        time.sleep(0.04)
        return ok
    finally:
        with _atomic(x, display):
            x.XChangeKeyboardMapping(display, spare, 1, c.byref(_U(0)), 1)


def send(xid, key):
    """Send exactly one printable character or one supported browser action."""
    if type(xid) is not int or not 1 < xid <= 0xffffffff or type(key) is not str:
        return False
    if key not in _COMMANDS and not (len(key) == 1 and key.isprintable()):
        return False
    try:
        x, xt = c.CDLL("libX11.so.6"), c.CDLL("libXtst.so.6")
        x.XOpenDisplay.restype = _PTR
        x.XGetKeyboardMapping.restype = c.POINTER(_U)
        for func in (x.XDefaultRootWindow, x.XInternAtom, x.XStringToKeysym, x.XkbKeycodeToKeysym):
            func.restype = _U
        display = _PTR(x.XOpenDisplay(None))
        if not display:
            return False
        try:
            event, error, major, minor = (c.c_int() for _ in range(4))
            if not xt.XTestQueryExtension(display, c.byref(event), c.byref(error), c.byref(major), c.byref(minor)):
                return False
            return _deliver(x, xt, display, xid, key)
        finally:
            x.XCloseDisplay(display)
    except (OSError, AttributeError, c.ArgumentError):
        return False
