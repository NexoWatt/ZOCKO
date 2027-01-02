#!/usr/bin/python3 -I
"""Deliver one already validated launcher address to its own Chromium process.

The extension can acknowledge a navigation. It cannot issue commands to the
launcher, read another profile, or supply an address to the OS.
"""
import os
from pathlib import Path
import re
import select
import socket
import stat
import sys
import time
from urllib.parse import urlsplit

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
from stream_bridge import send, receive

ORIGIN = "chrome-extension://lfflcljcnbmpeeofpagipgdbndkadcak/"
PROFILES = {"web": ("ZockoBrowser", "zocko-web"), "catalog": ("ZockoCatalog", "zocko-browser")}
ROOT = Path("/home/zocko/.local/share")
PROC = Path("/proc")
RUNTIME = Path("/run/user/1000")
WAIT = "GALAXIO Web ist noch beschäftigt. Wähle „Weiter surfen“ oder versuche es erneut."


def valid(url):
    if (type(url) is not str or len(url)>2048 or not url.startswith("https://")
            or not url.isascii() or not url.isprintable() or " " in url or "\\" in url
            or re.search(r"%(?![0-9a-f]{2})|%(?:[01][0-9a-f]|7f)",url,re.I)):
        return False
    try:
        u = urlsplit(url)
        return bool(u.hostname and u.username is None and u.password is None and u.port != 0)
    except ValueError:
        return False


def endpoint(scope):
    if scope not in PROFILES or os.getuid()!=1000 or os.geteuid()!=1000:
        raise ValueError
    s = RUNTIME.lstat()
    if s.st_uid!=1000 or not stat.S_ISDIR(s.st_mode) or s.st_mode & 0o077:
        raise ValueError
    return str(RUNTIME / ("zocko-page-" + scope + ".sock"))


def profile(pid):
    proc = PROC / str(pid)
    if proc.stat().st_uid != 1000:
        return None
    with (proc / "cmdline").open("rb") as f:
        line = f.read(65537)
    if len(line)>65536 or not line.endswith(b"\0"):
        return None
    args = [os.fsdecode(arg) for arg in line[:-1].split(b"\0")]
    if Path(args[0]).name not in ("chrome","chromium","chromium-browser"):
        return None
    flags = args[1:args.index("--")] if "--" in args else args[1:]
    identity = sorted(f for f in flags if f.partition("=")[0] in ("--class","--user-data-dir","--type"))
    for scope, (name, folder) in PROFILES.items():
        if identity == ["--class="+name,"--user-data-dir="+str(ROOT/folder)]:
            return scope
    return None


def running(scope):
    try:
        lock = (ROOT / PROFILES[scope][1] / "SingletonLock").readlink()
        pid = lock.name.rsplit("-",1)[-1]
        return not re.fullmatch(r"[1-9][0-9]{0,8}",pid) or profile(pid)==scope
    except FileNotFoundError:
        return False
    except OSError:
        return True


def navigate(scope, url):
    """False permits a first launch. Never retry a URL after handing it off."""
    if scope not in PROFILES or not valid(url):
        raise ValueError("Prüfe die Webadresse.")
    if not running(scope):
        return False
    try:
        with socket.socket(socket.AF_UNIX) as link:
            link.settimeout(2)
            # A slow browser may hold SingletonLock before its native host
            # has bound the socket. Retry only connection, never delivery.
            path = endpoint(scope)
            until = time.monotonic() + 1.5
            while True:
                try:
                    link.connect(path)
                    break
                except (FileNotFoundError, ConnectionRefusedError):
                    if time.monotonic() >= until:
                        raise
                    time.sleep(.075)
            link.sendall(url.encode("ascii"))
            link.shutdown(socket.SHUT_WR)
            if link.recv(2)==b"1":
                return True
    except (OSError,ValueError):
        pass
    raise ValueError(WAIT)


def serve(scope):
    path = endpoint(scope)
    with socket.socket(socket.AF_UNIX) as server:
        if os.path.lexists(path):
            if not stat.S_ISSOCK(os.lstat(path).st_mode):
                return
            try:
                with socket.socket(socket.AF_UNIX) as check:
                    check.settimeout(.2)
                    check.connect(path)
                return
            except ConnectionRefusedError:
                os.unlink(path)
        server.bind(path)
        try:
            os.chmod(path,0o600)
            server.listen(2)
            send({"ready":True})
            seq = 0
            while True:
                ready = select.select([server,sys.stdin],[],[])[0]
                if sys.stdin in ready:
                    receive()  # EOF or a late acknowledgment. Never accept commands here.
                    continue
                client,_ = server.accept()
                with client:
                    try:
                        client.settimeout(.35)
                        with client.makefile("rb") as reader:
                            url = reader.read(2049).decode("ascii")
                    except (OSError,UnicodeError):
                        continue
                    if not valid(url):
                        continue
                    seq += 1
                    send({"seq":seq,"url":url})
                    deadline = time.monotonic()+1.5
                    ok = False
                    while select.select([sys.stdin],[],[],max(0,deadline-time.monotonic()))[0]:
                        reply = receive()
                        if type(reply.get("seq")) is int and reply["seq"]==seq:
                            ok = set(reply)=={"seq","ok"} and reply["ok"] is True
                            break
                    try:
                        client.sendall(b"1" if ok else b"0")
                    except OSError:
                        pass
        finally:
            os.unlink(path)


if __name__ == "__main__":
    try:
        if len(sys.argv)==3 and sys.argv[1]=="--catalog":
            sys.exit(0 if navigate("catalog",sys.argv[2]) else 3)
        if len(sys.argv)>=2 and sys.argv[1]==ORIGIN:
            scope = profile(os.getppid())
            if scope:
                serve(scope)
    except (ValueError,OSError,EOFError,TypeError):
        sys.exit(1)
