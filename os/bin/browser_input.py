"""One-way key and pointer delivery to the focused external browser.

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
    "Ctrl+j": ("Control_L", "j"), "Ctrl+l": ("Control_L", "l"),
}
# Keep tab and page operations explicit. Never turn arbitrary UI text into
# a sequence of X keysyms (especially clipboard or system shortcuts).
_BROWSER_SHORTCUTS = {
    "Ctrl+t": ("Control_L", "t"),
    "Ctrl+w": ("Control_L", "w"),
    "Ctrl+Page_Up": ("Control_L", "Page_Up"),
    "Ctrl+Page_Down": ("Control_L", "Page_Down"),
    "Ctrl+f": ("Control_L", "f"),
    "Ctrl+h": ("Control_L", "h"),
    "Ctrl+d": ("Control_L", "d"),
    "Ctrl+Shift+t": ("Control_L", "Shift_L", "t"),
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


def _active(x, display, xid, classes=_CLASSES):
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
        if not (x.XGetClassHint(display, focus, hint) and hint[1] and c.string_at(hint[1]) in classes):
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
        if key in _BROWSER_SHORTCUTS:
            return _press(xt, display, [code_for(name) for name in _BROWSER_SHORTCUTS[key]])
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


def _query(x, display, window):
    root, child, mask = _U(), _U(), c.c_uint()
    rx, ry, wx, wy = (c.c_int() for _ in range(4))
    if not x.XQueryPointer(display, _U(window), c.byref(root), c.byref(child),
                           c.byref(rx), c.byref(ry), c.byref(wx), c.byref(wy), c.byref(mask)):
        return None
    # Refuse a drag, modified click, or a button already held on a real mouse.
    if mask.value & ~16:
        return None
    return root.value, child.value, rx.value, ry.value, wx.value, wy.value


def _destination(x, display, xid, dx, dy):
    current = _query(x, display, xid)
    if not current:
        return None
    root, _, rx, ry, wx, wy = current
    base = _U()
    left, top = c.c_int(), c.c_int()
    w, h, border, depth = (c.c_uint() for _ in range(4))
    if not x.XGetGeometry(display, _U(xid), c.byref(base), c.byref(left), c.byref(top),
                          c.byref(w), c.byref(h), c.byref(border), c.byref(depth)):
        return None
    if base.value != root or root != x.XDefaultRootWindow(display):
        return None
    # Geometry is parent-relative under Openbox. Get the client origin in
    # physical root pixels from the same pointer sample on both windows.
    screen = x.XDefaultScreen(display)
    x0, y0 = rx - wx, ry - wy
    right = min(x.XDisplayWidth(display, screen), x0 + w.value)
    bottom = min(x.XDisplayHeight(display, screen), y0 + h.value)
    x0, y0 = max(0, x0), max(0, y0)
    if x0 >= right or y0 >= bottom:
        return None
    if not (x0 <= rx < right and y0 <= ry < bottom):
        if not (dx or dy):
            return None  # Never turn a click on the dock into a page click.
        rx, ry = (x0 + right) // 2, (y0 + bottom) // 2
    return root, screen, max(x0, min(rx + dx, right - 1)), max(y0, min(ry + dy, bottom - 1))


def _under_pointer(x, display, root, xid, px, py):
    # A rectangle test alone would click an overlapping panel or popup.
    # Follow the visible hit-test path through the window manager's frames.
    parent = root
    for _ in range(8):
        hit = _query(x, display, parent)
        if not hit or hit[0] != root or hit[2:4] != (px, py) or not hit[1]:
            return False
        parent = hit[1]
        if parent == xid:
            return True
    return False


def _point(x, xt, display, xid, dx, dy, wheel, click):
    with _atomic(x, display):
        if not _active(x, display, xid):
            return False
        target = _destination(x, display, xid, dx, dy)
        if not target:
            return False
        root, screen, px, py = target
        if (dx or dy) and not xt.XTestFakeMotionEvent(display, screen, px, py, _U(0)):
            return False
        if not click and not wheel:
            return True
        # A context menu can own the pointer even if it is nowhere near
        # the cursor. Probe for an existing grab, then release ours before
        # sending any buttons. No other client can grab while _atomic holds.
        if x.XGrabPointer(display, _U(xid), 1, 0, 1, 1, _U(0), _U(0), _U(0)) != 0:
            return False
        x.XUngrabPointer(display, _U(0))
        button = 1 if click else 5 if wheel > 0 else 4
        for _ in range(abs(wheel) or 1):
            if not _under_pointer(x, display, root, xid, px, py):
                return False
            if not xt.XTestFakeButtonEvent(display, button, 1, _U(0)):
                return False
            if not xt.XTestFakeButtonEvent(display, button, 0, _U(0)):
                return False
        return True


def _dispatch(fn, xid, *args):
    if type(xid) is not int or not 1 < xid <= 0xffffffff:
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
            return fn(x, xt, display, xid, *args)
        finally:
            x.XCloseDisplay(display)
    except (OSError, AttributeError, c.ArgumentError):
        return False


def send(xid, key):
    """Send exactly one printable character or one supported browser action."""
    if type(key) is not str or not (key in _COMMANDS or key in _BROWSER_SHORTCUTS or
                                    len(key) == 1 and key.isprintable()):
        return False
    return _dispatch(_deliver, xid, key)


def _stream_toggle(x, xt, display, xid):
    with _atomic(x, display):
        if not _active(x, display, xid, (b"ZockoStream",)):
            return False
        code = x.XKeysymToKeycode(display, _U(x.XStringToKeysym(b"F11")))
        return _press(xt, display, [code])


def toggle_stream(xid):
    """Keep browser fullscreen separate from both ordinary keyboard input and other windows."""
    return _dispatch(_stream_toggle, xid)


def pointer(xid, dx=0, dy=0, wheel=0, click=False):
    """Move in X11 pixels or send a primary click or wheel steps (positive down)."""
    if (type(click) is not bool or any(type(n) is not int for n in (dx, dy, wheel))
            or abs(wheel) > 8 or click and wheel or not (dx or dy or wheel or click)):
        return False
    return _dispatch(_point, xid, dx, dy, wheel, click)
