#!/usr/bin/python3 -I
"""One-shot navigation. Only a fixed menu action or a numeric Steam game ID."""
from contextlib import contextmanager, suppress
import fcntl
import os
import re
import sys
import stat
import struct
import subprocess
import time

USER = 1000
RUNTIME = "/run/user/1000"
FILE = "zocko-web-action"
ACTIONS = {"address": 1, "downloads": 2, "play-openttd": 4}
MESSAGE = struct.Struct("=BdI")
TTL = 5


@contextmanager
def _directory():
    if os.getuid() != USER or os.geteuid() != USER:
        raise PermissionError
    fd = os.open(RUNTIME, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        info = os.fstat(fd)
        if info.st_uid != USER or info.st_mode & 0o077:
            raise PermissionError
        # Serialize just publication and consumption, never hold across X11.
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield fd
    finally:
        os.close(fd)


def _publish(action, app):
    with _directory() as directory:
        name = ".web-action-" + os.urandom(8).hex()
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
        fd = os.open(name, flags, 0o600, dir_fd=directory)
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(MESSAGE.pack(3 if app else ACTIONS[action], time.monotonic(), app))
                inode = os.fstat(fd).st_ino
            os.replace(name, FILE, src_dir_fd=directory, dst_dir_fd=directory)
            return inode
        finally:
            with suppress(FileNotFoundError):
                os.unlink(name, dir_fd=directory)


def return_to(command, app=0):
    """Publish before changing focus so the console can consume on activation."""
    if type(command) is not str or type(app) is not int:
        return False
    if not (command in ACTIONS and app==0 or command=="steam" and 0<app<0xffffffff):
        return False
    try:
        inode = _publish(command, app)
    except OSError:
        return False
    try:
        result = subprocess.run(["xdotool", "search", "--onlyvisible", "--class",
                                 "^ZockoConsole$", "windowactivate"], timeout=2)
        if result.returncode:
            result = subprocess.run(["xdotool", "key", "--clearmodifiers", "super+z"], timeout=2)
        if result.returncode == 0:
            return True
    except (OSError, subprocess.SubprocessError):
        pass
    with suppress(OSError):
        with _directory() as directory:
            if os.stat(FILE, dir_fd=directory, follow_symlinks=False).st_ino == inode:
                os.unlink(FILE, dir_fd=directory)
    return False


def take():
    """Only the first reader of a complete, recent message gets an action."""
    try:
        with _directory() as directory:
            flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
            with os.fdopen(os.open(FILE, flags, dir_fd=directory), "rb") as stream:
                info = os.fstat(stream.fileno())
                if (not stat.S_ISREG(info.st_mode) or info.st_uid != USER or
                        info.st_nlink != 1 or stat.S_IMODE(info.st_mode) != 0o600):
                    return ""
                os.unlink(FILE, dir_fd=directory)
                if info.st_size != MESSAGE.size:
                    return ""
                code, stamp, app = MESSAGE.unpack(stream.read(MESSAGE.size + 1))
                if 0 <= time.monotonic() - stamp < TTL:
                    if code==3 and 0<app<0xffffffff:
                        return "steam:"+str(app)
                    if app:
                        return ""
                    return next((name for name, value in ACTIONS.items() if value == code), "")
    except (OSError, struct.error):
        pass
    return ""


ORIGIN = "chrome-extension://lfflcljcnbmpeeofpagipgdbndkadcak/"


def steam_page(origin, stream):
    """A trusted gesture on a store page can open a review dialog, never install or start a game."""
    header = stream.read(4)
    if origin!=ORIGIN or len(header)!=4:
        return False
    length, = struct.unpack("=I",header)
    if not 13<=length<=22:
        return False
    data = stream.read(length)
    if len(data) == length and data == b'{"play":"openttd"}':
        return return_to('play-openttd')
    match = re.fullmatch(rb'{"steam":"([1-9][0-9]{0,9})"}',data)
    return bool(len(data)==length and match and return_to("steam",int(match[1])))


if __name__=="__main__":
    ok = len(sys.argv)>=2 and steam_page(sys.argv[1],sys.stdin.buffer)
    reply = b"true" if ok else b"false"
    sys.stdout.buffer.write(struct.pack("=I",len(reply))+reply)
