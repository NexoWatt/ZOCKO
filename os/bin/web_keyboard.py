#!/usr/bin/python3 -I
"""One-shot unprivileged bridge from Chromium to the GTK keyboard and toolbar."""
import os
import stat
import struct
import sys
import time

PIPE = "/run/user/1000/zocko-keyboard"
ORIGIN = "chrome-extension://lfflcljcnbmpeeofpagipgdbndkadcak/"
# Fixed, equal-length messages. No variable fields or user content.
SHOW = b'{"show":true}'
MENU = b'{"menu":true}'
HIDE = b'{"hide":true}'
AUTH = b'{"auth":true}'
MAIL = b'{"mail":true}'
DIALOG = b'{"dlog":true}'
DISMISSED = b'{"done":true}'
STAMP = struct.Struct("=cdI")  # action, monotonic timestamp, X11 window


def _active_window():
    """Snapshot only Openbox's foreground XID, never a title or URL."""
    import ctypes as c
    try:
        x = c.CDLL("libX11.so.6")
        x.XOpenDisplay.restype = c.c_void_p
        x.XDefaultRootWindow.restype = x.XInternAtom.restype = c.c_ulong
        display = c.c_void_p(x.XOpenDisplay(None))
    except (AttributeError, OSError):
        return None
    if not display:
        return None
    data = c.c_void_p()
    try:
        atom = c.c_ulong(x.XInternAtom(display, b"_NET_ACTIVE_WINDOW", 1))
        if not atom:
            return None
        root = c.c_ulong(x.XDefaultRootWindow(display))
        actual, fmt, count, pending = c.c_ulong(), c.c_int(), c.c_ulong(), c.c_ulong()
        # XA_WINDOW is 33. Xlib returns each format-32 item in a native long.
        result = x.XGetWindowProperty(display, root, atom, 0, 1, 0, 33,
                                      c.byref(actual), c.byref(fmt), c.byref(count),
                                      c.byref(pending), c.byref(data))
        if result or actual.value != 33 or fmt.value != 32 or count.value != 1 or pending.value or not data:
            return None
        xid = c.cast(data, c.POINTER(c.c_ulong))[0]
        return xid if 0 < xid <= 0xffffffff else None
    finally:
        if data:
            x.XFree(data)
        x.XCloseDisplay(display)


def _open(path, flags):
    fd = os.open(path, flags | os.O_NONBLOCK | os.O_NOFOLLOW)
    info = os.fstat(fd)
    if stat.S_ISFIFO(info.st_mode) and info.st_uid == os.getuid() and not info.st_mode & 0o077:
        return fd
    os.close(fd)
    raise OSError("Unusable keyboard pipe")


def listen(path=PIPE):
    try:
        try:
            os.mkfifo(path, 0o600)
        except FileExistsError:
            pass
        return _open(path, os.O_RDWR)
    except OSError:
        return None  # Manual keyboard must still work.


def requested(fd, since, now=None, *, target=None, defer_mode=None, on_login=None, on_dialog=None):
    if fd is None:
        return None
    try:
        data = os.read(fd, 256 * STAMP.size)
    except OSError:
        return None
    if now is None:
        now = time.monotonic()
    # The dock discovers a newly focused window on a 180 ms timer. Only an
    # exact, nonzero XID match may bridge that one tick of scheduling delay.
    if target is not None:
        if type(target) is not int or not 0 < target <= 0xffffffff:
            return None
        since -= 0.180
    request = None
    mode = None
    dialog = None
    if len(data) % STAMP.size == 0:
        for kind, stamp, xid in STAMP.iter_unpack(data):
            if target is not None and xid != target:
                continue
            if since <= stamp <= now and now - stamp < 1:
                # A stream hint must never supersede a keyboard/menu request.
                if kind in (b"g", b"r", b"a"):
                    if target is not None:
                        mode = {b"g": "playing", b"r": "remote-setup", b"a": "login"}[kind]
                        mode_stamp = stamp
                elif kind in (b"d", b"e") and target is not None:
                    dialog = kind == b"d"
                elif kind in (b"k", b"m", b"h", b"u"):
                    request = {b"k": "keyboard", b"m": "menu", b"h": "hide", b"u": "google-mail"}[kind]
    # A chooser and an autofocused field can arrive in the same tick.
    # Process both, without dismissing an already visible keyboard.
    if dialog is not None and on_dialog:
        on_dialog(dialog)
    if mode == "login" or request == "google-mail":
        if on_login:
            on_login()
        return request or mode
    # A same-window automatic keyboard can still be closing when live
    # playback starts. Keep the original timestamp even in a batch with hide.
    if mode and defer_mode and request in (None, "keyboard", "hide"):
        if defer_mode(target, mode, mode_stamp):
            return request
    return request or mode


def notify(origin, stream, path=PIPE, *, target=0):
    stamp = time.monotonic()
    if origin != ORIGIN or stream.read(4) != struct.pack("=I", len(SHOW)):
        return False
    kind = {SHOW: b"k", MENU: b"m", HIDE: b"h", AUTH: b"a",
            DIALOG: b"d", DISMISSED: b"e", MAIL: b"u"}.get(stream.read(len(SHOW)))
    return bool(kind and _post(kind, target, path, stamp=stamp))


def _post(kind, target, path=PIPE, *, stamp=None):
    """Local only. The keyboard's native messaging protocol cannot post game hints."""
    if stamp is None:
        stamp = time.monotonic()
    try:
        fd = _open(path, os.O_WRONLY)
        try:
            return os.write(fd, STAMP.pack(kind, stamp, target)) == STAMP.size
        finally:
            os.close(fd)
    except OSError:
        return False


def _native(origin, stream, path=PIPE):
    # Capture the window before waiting for a possible delayed message.
    if origin != ORIGIN:
        return False
    xid = _active_window()
    return bool(xid and notify(origin, stream, path, target=xid))


if __name__ == "__main__":
    result = b"true" if _native(sys.argv[1] if len(sys.argv)>1 else "", sys.stdin.buffer) else b"false"
    sys.stdout.buffer.write(struct.pack("=I", len(result)) + result)
