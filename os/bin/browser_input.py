"""One-way key and pointer delivery to a browser or verified client setup window.

No text buffers, clipboard, subprocesses or per-key diagnostics. The dock
selects a browser XID. Verify that same XID again while sending every key.
"""
import contextlib
import ctypes as c
from functools import lru_cache
import os
from pathlib import Path
import re
import stat
import time
from typing import NamedTuple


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
}
_U = c.c_ulong
_PTR = c.c_void_p
_ISO_LEVEL3_SHIFT = 0xfe03
_MOD5 = 1 << 7
_pairing = None
# Only for characters missing from the current layout. A busy client must
# process MappingNotify before the character and the key before restoration.
# Never retry a key (it could duplicate part of a login or pairing code).
_MAPPING_SETTLE = 0.10


def bind_pairing(target):
    """Only the currently verified setup window, never a game class in general."""
    global _pairing
    _pairing = target


class ChiakiDialog(NamedTuple):
    xid: int
    cls: bytes
    pid: int
    inode: int


class SteamTarget(NamedTuple):
    xid: int
    pid: int
    reported: int
    process: tuple
    instance: bytes
    cls: bytes


@lru_cache(maxsize=1)
def _res_api():
    # libX11 and libxcb on both ZOCKO images. XRes reports the client that
    # owns the XID, independent of the window's self-reported guest PID.
    bridge = c.CDLL("libX11-xcb.so.1")
    bridge.XGetXCBConnection.restype = _PTR
    res = c.CDLL("libxcb-res.so.0")
    res.xcb_res_query_client_ids_reply.restype = c.POINTER(c.c_uint32)
    free = c.CDLL(None).free
    free.argtypes, free.restype = [_PTR], None
    return bridge, res, free


def _client_pid(display, xid):
    # Reuse the same display during the X server grab. A second connection
    # would block waiting for the first one to release it.
    bridge, res, free = _res_api()
    conn = _PTR(bridge.XGetXCBConnection(display))
    if not conn:
        return
    spec = (c.c_uint32 * 2)(xid, 2)  # XCB_RES_CLIENT_ID_MASK_LOCAL_CLIENT_PID
    cookie = res.xcb_res_query_client_ids(conn, 1, spec)
    reply = res.xcb_res_query_client_ids_reply(conn, cookie, None)
    if not reply:
        return
    try:
        # 32-byte header, one client/mask/byte-length tuple and one PID.
        if (reply[1] == 4 and reply[2] == 1 and reply[9] == 2 and
                reply[10] == 4 and 1 < reply[11] <= 4194304):
            return reply[11]
    finally:
        free(reply)


def _steam_process(pid, reported, *, proc=Path("/proc")):
    # ARM uses bubblewrap and PC uses Flatpak. Never search all processes
    # for a matching namespace PID. Never read credentials or launch arguments.
    directory = proc / str(pid)
    owner = directory.stat()
    if owner.st_uid != os.geteuid():
        return
    with (directory / "status").open("rb") as status:
        line = re.search(rb"^NSpid:[ \t]+([0-9 \t]+)$", status.read(8192), re.M)
    ids = line[1].split() if line else ()
    if not ids or int(ids[0]) != pid or reported not in (pid, int(ids[-1])):
        return
    home = Path.home()
    arch = os.uname().machine
    if arch == "aarch64":
        roots = (home / ".local/share/Steam",)
        paths = ("steamrtarm64/steam", "steamrtarm64/steamwebhelper")
    elif arch == "x86_64":
        flatpak = home / ".var/app/com.valvesoftware.Steam"
        roots = (flatpak / ".local/share/Steam", flatpak / "data/Steam")
        paths = ("ubuntu12_32/steam", "ubuntu12_64/steamwebhelper")
    else:
        return
    binary = directory / "exe"
    executable = binary.readlink()
    if (executable not in (root / path for root in roots for path in paths)
            or executable.resolve(strict=True) != executable or not binary.samefile(executable)):
        return
    image = binary.stat()
    if image.st_uid != owner.st_uid or not stat.S_ISREG(image.st_mode) or not image.st_mode & 0o111:
        return
    return owner.st_ino, image.st_dev, image.st_ino


def _properties(x, display, window, name, kind):
    prop = _U(x.XInternAtom(display, name, 1))
    if not prop.value:
        return ()
    actual, fmt, count, pending, data = _U(), c.c_int(), _U(), _U(), _PTR()
    try:
        result = x.XGetWindowProperty(display, _U(window), prop, 0, 64, 0, kind,
                                      c.byref(actual), c.byref(fmt), c.byref(count),
                                      c.byref(pending), c.byref(data))
        if not result and not actual.value:
            return ()
        if (not result and data and actual.value == kind and fmt.value == 32 and
                count.value <= 64 and not pending.value):
            return tuple(c.cast(data, c.POINTER(_U))[:count.value])
    finally:
        if data:
            x.XFree(data)


def _property_is(x, display, window, name, kind, value):
    return _properties(x, display, window, name, kind) == (value,)


def _chiaki_window(x, display, target):
    # Both Qt prompts have the stream as their transient parent. Check XRes
    # ownership for both XIDs, never trust the client's reported PID alone.
    xid = target.xid
    kind = _properties(x, display, xid, b"_NET_WM_WINDOW_TYPE", 4)
    dialog = x.XInternAtom(display, b"_NET_WM_WINDOW_TYPE_DIALOG", 1)
    normal = x.XInternAtom(display, b"_NET_WM_WINDOW_TYPE_NORMAL", 1)
    if not dialog or kind not in ((dialog,), (dialog, normal)):
        return False
    parent = _properties(x, display, xid, b"WM_TRANSIENT_FOR", 33)
    if (not parent or len(parent) != 1 or parent[0] in (0, xid) or
            _client_pid(display, xid) != target.pid or _client_pid(display, parent[0]) != target.pid):
        return False
    state = _properties(x, display, xid, b"_NET_WM_STATE", 4)
    if state is None or any(x.XInternAtom(display, name, 1) in state for name in
                            (b"_NET_WM_STATE_FULLSCREEN", b"_NET_WM_STATE_HIDDEN")):
        return False
    directory = Path("/proc") / str(target.pid)
    owner = directory.stat()
    return (owner.st_uid == os.geteuid() and owner.st_ino == target.inode and
            (directory / "exe").samefile("/usr/bin/chiaki"))


def _chiaki_probe(x, xt, display, xid, cls, pid):
    try:
        import remote_ps
    except ImportError:
        return
    directory = Path("/proc") / str(pid)
    owner = directory.stat()
    if (cls.lower() != b"chiaki" or owner.st_uid != os.geteuid() or
            not (directory / "exe").samefile(remote_ps.CHIAKI)):
        return
    with (directory / "cmdline").open("rb") as cmd:
        raw = cmd.read(128)
    if len(raw) >= 128 or not raw.endswith(b"\0"):
        return
    argv = raw[:-1].decode("utf-8").split("\0")
    if len(argv) != 5 or not remote_ps.matches(argv, argv[3], argv[4]):
        return
    target = ChiakiDialog(xid, cls, pid, owner.st_ino)
    with _atomic(x, display):
        if _active(x, display, xid, chiaki=target):
            return target


def chiaki_target(xid, cls, pid):
    return _dispatch(_chiaki_probe, xid, cls, pid)


def _steam_window(x, display, target):
    xid = target.xid
    if (_client_pid(display, xid) != target.pid or
            not _property_is(x, display, xid, b"_NET_WM_PID", 6, target.reported)):
        return False
    # Never translate a game, Big Picture, remote-play video or overlay.
    # Window state can change while focus and XID stay the same.
    for name in (b"STEAM_BIGPICTURE", b"STEAM_OVERLAY",
                 b"STEAM_STREAMING_CLIENT", b"STEAM_STREAMING_CLIENT_VIDEO"):
        if _properties(x, display, xid, name, 6) not in ((), (0,)):
            return False
    kind = _properties(x, display, xid, b"_NET_WM_WINDOW_TYPE", 4)
    dialog = x.XInternAtom(display, b"_NET_WM_WINDOW_TYPE_DIALOG", 1)
    normal = x.XInternAtom(display, b"_NET_WM_WINDOW_TYPE_NORMAL", 1)
    if not kind or len(kind) != 1 or not kind[0] or kind[0] not in (dialog, normal):
        return False
    app = _properties(x, display, xid, b"STEAM_GAME", 6)
    if app not in ((), (0,), (769,)):
        return False
    if app == (769,) and kind[0] != dialog:
        # Steam's own dialogs can share Big Picture's app ID. A normal
        # 769 window must prove it belongs to a separate client dialog.
        parent = _properties(x, display, xid, b"WM_TRANSIENT_FOR", 33)
        if (not parent or len(parent) != 1 or parent[0] in (0, xid)
                or _client_pid(display, parent[0]) != target.pid):
            return False
    state = _properties(x, display, xid, b"_NET_WM_STATE", 4)
    blocked = (b"_NET_WM_STATE_FULLSCREEN", b"_NET_WM_STATE_HIDDEN")
    if state is None or any(x.XInternAtom(display, name, 1) in state for name in blocked):
        return False
    # Reject borderless fullscreen as well, even before Openbox sets the flag.
    root = _U()
    left, top = c.c_int(), c.c_int()
    w, h, border, depth = (c.c_uint() for _ in range(4))
    if not x.XGetGeometry(display, _U(xid), c.byref(root), c.byref(left), c.byref(top),
                          c.byref(w), c.byref(h), c.byref(border), c.byref(depth)):
        return False
    screen = x.XDefaultScreen(display)
    if not (0 < w.value < x.XDisplayWidth(display, screen) and 0 < h.value < x.XDisplayHeight(display, screen)):
        return False
    directory = Path("/proc") / str(target.pid)
    owner, image = directory.stat(), (directory / "exe").stat()
    return (owner.st_uid == os.geteuid() and
            (owner.st_ino, image.st_dev, image.st_ino) == target.process)


def _steam_probe(x, xt, display, xid, instance, cls):
    if instance.lower() not in (b"steam", b"steamwebhelper") or cls.lower() not in (b"steam", b"steamwebhelper"):
        return
    pid = _client_pid(display, xid)
    reported = _properties(x, display, xid, b"_NET_WM_PID", 6)
    if not pid or not reported or len(reported) != 1:
        return
    process = _steam_process(pid, reported[0])
    if process:
        target = SteamTarget(xid, pid, reported[0], process, instance, cls)
        with _atomic(x, display):
            if _active(x, display, xid, steam=target):
                return target


def steam_target(xid, instance, cls):
    """Only on a deliberate shortcut. Refuse missing XRes and unverifiable owners."""
    return _dispatch(_steam_probe, xid, instance, cls)


@contextlib.contextmanager
def _atomic(x, display):
    # Prevent a different X client taking focus between the checks and XTest.
    x.XGrabServer(display)
    try:
        yield
    finally:
        x.XUngrabServer(display)
        x.XSync(display, 0)


def _active(x, display, xid, *, steam=None, chiaki=None, stream=False):
    focus, revert = _U(), c.c_int()
    x.XGetInputFocus(display, c.byref(focus), c.byref(revert))
    if focus.value != xid:
        return False

    # Openbox's foreground client must also agree with the keyboard focus.
    if not _property_is(x, display, x.XDefaultRootWindow(display), b"_NET_ACTIVE_WINDOW", 33, xid):
        return False
    hint = (_PTR * 2)()
    try:
        if not x.XGetClassHint(display, focus, hint) or not hint[1]:
            return False
        cls = c.string_at(hint[1])
        if stream and (_pairing is not None or cls != b"ZockoStream"):
            return False
        if steam is None and isinstance(_pairing, SteamTarget):
            steam = _pairing
        if steam is not None:
            if (not hint[0] or steam.xid != xid or steam.instance != c.string_at(hint[0]) or
                    steam.cls != cls or not _steam_window(x, display, steam)):
                return False
        elif chiaki is not None or _pairing is not None:
            target = chiaki or _pairing
            if (target[:2] != (xid, cls) or
                    not _property_is(x, display, xid, b"_NET_WM_PID", 6, target[2]) or
                    (isinstance(target, ChiakiDialog) and not _chiaki_window(x, display, target))):
                return False
        elif cls not in _CLASSES:
            return False
        # XkbStateRec.mods. Refuse held shortcuts or shifted/locked input.
        # Num Lock (Mod2) does not affect the non-keypad keys used below.
        state = (c.c_ubyte * 32)()
        return x.XkbGetState(display, 0x0100, state) == 0 and not state[6] & ~16
    finally:
        for pointer in hint:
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


def _candidates(x, display, symbol):
    """Try Xlib's first choice, then duplicates outside that key's levels."""
    first = x.XKeysymToKeycode(display, _U(symbol))
    if first:
        yield first
        low, high = c.c_int(), c.c_int()
        x.XDisplayKeycodes(display, c.byref(low), c.byref(high))
        for code in range(max(8, low.value), min(255, high.value) + 1):
            if code != first:
                yield code


def _level3(x, display):
    # The German PC layout uses Mod5. Never approximate AltGr with Ctrl+Alt,
    # plain Alt_R, a group switch, or a modifier that is itself shifted.
    if x.XkbKeysymToModifiers(display, _U(_ISO_LEVEL3_SHIFT)) != _MOD5:
        return 0
    for code in _candidates(x, display, _ISO_LEVEL3_SHIFT):
        if x.XkbKeycodeToKeysym(display, code, 0, 0) == _ISO_LEVEL3_SHIFT:
            return code
    return 0


def _character(x, display, symbol, shortcut):
    altgr = None
    for code in _candidates(x, display, symbol):
        for level in range(2 if shortcut else 4):
            if x.XkbKeycodeToKeysym(display, code, 0, level) != symbol:
                continue
            modifiers = []
            if level >= 2:
                if altgr is None:
                    altgr = _level3(x, display)
                # The key type decides which modifiers select each level.
                # Verify the actual translation before emitting any events.
                used, result = c.c_uint(), _U()
                if (not altgr or not x.XkbLookupKeySym(display, code, _MOD5 | (level & 1),
                                                        c.byref(used), c.byref(result))
                        or result.value != symbol):
                    continue
                modifiers.append(altgr)
            if level & 1:
                modifiers.append(x.XKeysymToKeycode(display, _U(x.XStringToKeysym(b"Shift_L"))))
            return [*modifiers, code]


def _deliver(x, xt, display, xid, key):
    def code_for(name):
        return x.XKeysymToKeycode(display, _U(x.XStringToKeysym(name.encode("ascii"))))

    def key_target():
        if not _active(x, display, xid):
            return False
        if isinstance(_pairing, ChiakiDialog):
            # Chiaki can keep a keyboard grab on its video window while a
            # prompt has focus. In that case allow only the targeted mouse.
            if x.XGrabKeyboard(display, _U(xid), 1, 1, 1, _U(0)) != 0:
                return False
            x.XUngrabKeyboard(display, _U(0))
        return True

    with _atomic(x, display):
        if not key_target():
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
        # XK_EuroSign predates the generic Unicode keysym encoding.
        for candidate in ((0x20ac, symbol) if key == "€" else (symbol,)):
            codes = _character(x, display, candidate, bool(mods))
            if codes:
                return _press(xt, display, [*mods, *codes])

        # An unmapped character (e.g. ü on a US layout) needs a temporary
        # keysym. Never overwrite an assigned key. X clients must process the
        # mapping notification outside the grab before and after the key.
        spare = _spare(x, display)
        if not spare:
            return False
        x.XChangeKeyboardMapping(display, spare, 2, (_U * 2)(symbol, symbol), 1)
    try:
        time.sleep(_MAPPING_SETTLE)
        with _atomic(x, display):
            if not key_target():
                return False
            ok = _press(xt, display, [*mods, spare])
        time.sleep(_MAPPING_SETTLE)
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
        x.XKeysymToKeycode.restype = c.c_ubyte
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
    except (OSError, ValueError, RuntimeError, AttributeError, c.ArgumentError):
        return False


def _stream_role(x, display, xid):
    # Recheck the exact role under the same X server grab as the close.
    # Never consult titles, page contents, URLs or browser arguments.
    prop = _U(x.XInternAtom(display, b"WM_WINDOW_ROLE", 1))
    if not prop.value:
        return
    actual, fmt, count, pending, data = _U(), c.c_int(), _U(), _U(), _PTR()
    try:
        status = x.XGetWindowProperty(display, _U(xid), prop, 0, 4, 0, 31,
                                      c.byref(actual), c.byref(fmt), c.byref(count),
                                      c.byref(pending), c.byref(data))
        if (not status and data and actual.value == 31 and fmt.value == 8
                and 0 < count.value <= 16 and not pending.value):
            return c.string_at(data, count.value)
    finally:
        if data:
            x.XFree(data)


class _ClientMessage(c.Structure):
    _fields_ = [("type", c.c_int), ("serial", _U), ("send_event", c.c_int), ("display", _PTR),
                ("window", _U), ("message_type", _U), ("format", c.c_int), ("data", c.c_long * 5)]


def _close_popup(x, xt, display, xid, bubble=False):
    with _atomic(x, display):
        roles = (b"bubble",) if bubble else (b"popup", b"pop-up")
        if (not _active(x, display, xid, stream=True) or
                _stream_role(x, display, xid) not in roles):
            return False
        # Refuse the last window, native prompts and unrelated profiles.
        # XRes ties the popup and a surviving browser to the same X client
        # process. A transient hint or a self-reported PID alone is not proof.
        clients = _properties(x, display, x.XDefaultRootWindow(display), b"_NET_CLIENT_LIST", 33)
        pid = _client_pid(display, xid)
        if (not pid or not clients or xid not in clients or
                not any(peer != xid and _stream_role(x, display, peer) == b"browser" and
                        _client_pid(display, peer) == pid for peer in clients)):
            return False
        if bubble:
            # Browser UI accepts cancellation only. Never type, click or
            # choose an account/passkey on the user's behalf.
            if x.XGrabKeyboard(display, _U(xid), 1, 1, 1, _U(0)) != 0:
                return False
            x.XUngrabKeyboard(display, _U(0))
            code = x.XKeysymToKeycode(display, _U(x.XStringToKeysym(b"Escape")))
            return _press(xt, display, [code])
        return _request_delete(x, display, xid)


def _request_delete(x, display, xid):
    protocols = x.XInternAtom(display, b"WM_PROTOCOLS", 1)
    delete = x.XInternAtom(display, b"WM_DELETE_WINDOW", 1)
    if not protocols or not delete or delete not in (_properties(x, display, xid, b"WM_PROTOCOLS", 4) or ()):
        return False
    # Request an ordinary close on this XID only. Never send Ctrl+W,
    # terminate a browser process or auto-confirm an unload warning.
    event = (c.c_long * 24)()
    msg = _ClientMessage.from_buffer(event)
    msg.type, msg.window, msg.message_type, msg.format = 33, xid, protocols, 32
    msg.data[0] = delete
    return bool(x.XSendEvent(display, _U(xid), 0, 0, c.byref(event)))


def _orphan_popup(x, xt, display, xid, pid, close):
    # Home has focus. Only a separate, visible popup in this verified
    # stream profile may be offered after its last main window disappeared.
    with _atomic(x, display):
        clients = _properties(x, display, x.XDefaultRootWindow(display), b"_NET_CLIENT_LIST", 33)
        if (not clients or xid not in clients or _client_pid(display, xid) != pid
                or _stream_role(x, display, xid) not in (b"popup", b"pop-up")
                or _properties(x, display, xid, b"_NET_WM_PID", 6) != (pid,)):
            return False
        state = _properties(x, display, xid, b"_NET_WM_STATE", 4)
        if (state is None or any(x.XInternAtom(display, flag, 1) in state
                for flag in (b"_NET_WM_STATE_HIDDEN", b"_NET_WM_STATE_SKIP_TASKBAR"))
                or any(peer != xid and _stream_role(x, display, peer) == b"browser" and
                       _client_pid(display, peer) == pid for peer in clients)):
            return False
        return not close or _request_delete(x, display, xid)


def orphan_stream_popup(xid, pid, *, close=False):
    """Verify on discovery and again at the separate Home confirmation."""
    if type(pid) is not int or not 1 < pid <= 4194304 or type(close) is not bool:
        return False
    return _dispatch(_orphan_popup, xid, pid, close)


def close_stream_popup(xid):
    """Only on a deliberate Back press in an already classified stream popup."""
    return _dispatch(_close_popup, xid)


def dismiss_stream_bubble(xid):
    return _dispatch(_close_popup, xid, True)


def send(xid, key):
    """Send exactly one printable character or one supported browser action."""
    if type(key) is not str or not (key in _COMMANDS or
                                    len(key) == 1 and key.isprintable()):
        return False
    return _dispatch(_deliver, xid, key)


def pointer(xid, dx=0, dy=0, wheel=0, click=False):
    """Move in X11 pixels or send a primary click or wheel steps (positive down)."""
    if (type(click) is not bool or any(type(n) is not int for n in (dx, dy, wheel))
            or abs(wheel) > 8 or click and wheel or not (dx or dy or wheel or click)):
        return False
    return _dispatch(_point, xid, dx, dy, wheel, click)
