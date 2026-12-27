#!/usr/bin/python3 -I
"""One-shot unprivileged bridge from Chromium to the existing GTK keyboard."""
import os
import stat
import struct
import sys
import time

PIPE = "/run/user/1000/zocko-keyboard"
ORIGIN = "chrome-extension://lfflcljcnbmpeeofpagipgdbndkadcak/"
# Chromium's native messaging API serializes a JSON object with a native-endian
# size prefix. The only allowed message has no variable fields or user data.
SHOW = b'{"show":true}'
STAMP = struct.Struct("=d")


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
        return False
    try:
        data = os.read(fd, 4096)
    except OSError:
        return False
    if now is None:
        now = time.monotonic()
    # Ignore stale signals after changing windows or a delayed GTK tick.
    return len(data) % STAMP.size == 0 and any(
        since <= stamp <= now and now - stamp < 1 for stamp, in STAMP.iter_unpack(data))


def notify(origin, stream, path=PIPE):
    if (origin != ORIGIN or stream.read(4) != struct.pack("=I", len(SHOW))
            or stream.read(len(SHOW)) != SHOW):
        return False
    try:
        fd = _open(path, os.O_WRONLY)
        try:
            return os.write(fd, STAMP.pack(time.monotonic())) == STAMP.size
        finally:
            os.close(fd)
    except OSError:
        return False


if __name__ == "__main__":
    result = b"true" if notify(sys.argv[1] if len(sys.argv)>1 else "", sys.stdin.buffer) else b"false"
    sys.stdout.buffer.write(struct.pack("=I", len(result)) + result)
