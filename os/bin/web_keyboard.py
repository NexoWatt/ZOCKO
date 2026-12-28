#!/usr/bin/python3 -I
"""One-shot unprivileged bridge from Chromium to the GTK keyboard and toolbar."""
import os
import stat
import struct
import sys
import time

PIPE = "/run/user/1000/zocko-keyboard"
ORIGIN = "chrome-extension://lfflcljcnbmpeeofpagipgdbndkadcak/"
# Two fixed, equal-length messages. No variable fields or user content.
SHOW = b'{"show":true}'
MENU = b'{"menu":true}'
STAMP = struct.Struct("=cd")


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


def requested(fd, since, now=None):
    if fd is None:
        return None
    try:
        data = os.read(fd, 256 * STAMP.size)
    except OSError:
        return None
    if now is None:
        now = time.monotonic()
    # Ignore stale signals after changing windows or a delayed GTK tick.
    request = None
    if len(data) % STAMP.size == 0:
        for kind, stamp in STAMP.iter_unpack(data):
            if since <= stamp <= now and now - stamp < 1:
                request = {b"k": "keyboard", b"m": "menu"}.get(kind)
    return request


def notify(origin, stream, path=PIPE):
    if origin != ORIGIN or stream.read(4) != struct.pack("=I", len(SHOW)):
        return False
    kind = {SHOW: b"k", MENU: b"m"}.get(stream.read(len(SHOW)))
    if not kind:
        return False
    try:
        fd = _open(path, os.O_WRONLY)
        try:
            return os.write(fd, STAMP.pack(kind, time.monotonic())) == STAMP.size
        finally:
            os.close(fd)
    except OSError:
        return False


if __name__ == "__main__":
    result = b"true" if notify(sys.argv[1] if len(sys.argv)>1 else "", sys.stdin.buffer) else b"false"
    sys.stdout.buffer.write(struct.pack("=I", len(result)) + result)
