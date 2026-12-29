"""One private, transient retro session per kiosk. The browser only supplies
catalogue IDs and joypad masks. Never hand a file path or core to a guest.
"""
import base64
from contextlib import ExitStack, nullcontext
import os
from pathlib import Path
import re
import secrets
import shutil
import socket
import stat
import struct
import subprocess
import sys
import tempfile
import threading
import time

USER = 1000
WORKER = Path(__file__).with_name("premium_retro_worker.py")
STOCK = Path("/usr/lib/libretro")
BIOS = Path("/media/zocko/BIOS")
SYSTEMS = {
    "snes": (("bsnes", "mednafen_snes"), (".sfc", ".smc", ".fig"), 16 << 20),
    "n64": (("mupen64plus_next",), (".z64", ".v64", ".n64"), 64 << 20),
    "psx": (("pcsx_rearmed", "mednafen_psx"), (".chd", ".pbp", ".exe"), 900 << 20),
}
MAGIC = {"n64": (b"\x80\x37\x12\x40", b"\x37\x80\x40\x12", b"\x40\x12\x37\x80"),
         ".chd": (b"MComprHD",), ".pbp": (b"\0PBP",), ".exe": (b"PS-X EXE",)}
INVALID = "Bitte die Retro-Party erneut starten."
NO_CORE = "Kein geeigneter Spielkern. Prüfe Installation, Firmware und Software-Bildausgabe."
NO_FILE = "Spiel nicht verfügbar oder kein unterstütztes Einzelmodul."
NO_SPACE = "Zu wenig freier Speicher für eine private Spielkopie."
IDLE = 25


class Problem(Exception):
    pass


def _core(platform, ext):
    # Only read-only system cores or immutable verified bundles. Never load a
    # library from a ROM folder, an archive or a user-selected path.
    names = SYSTEMS[platform][0]
    if ext == ".fig":
        names = ("mednafen_snes",)
    for name in names:
        candidate = STOCK / (name + "_libretro.so")
        if candidate.exists():
            st = candidate.lstat()
            if stat.S_ISREG(st.st_mode) and not st.st_uid and not st.st_mode & 0o022:
                return candidate
    if platform in ("n64","psx"):
        import zocko_cores
        name = names[0]
        core = zocko_cores.installed(name)
        if core and core.parent == zocko_cores.BUNDLED:
            return core
    raise Problem(NO_CORE)


def _copy(api, source, target, limit, platform, exact=False):
    with api.directory(source.parent) as fd:
        with os.fdopen(os.open(source.name, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW, dir_fd=fd), "rb") as src:
            info = os.fstat(src.fileno())
            if (not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= limit
                    or exact and info.st_size != limit):
                raise Problem(NO_FILE)
            if shutil.disk_usage(target.parent).free < info.st_size + (64 << 20):
                raise Problem(NO_SPACE)
            header = src.read(16)
            magic = MAGIC.get(platform, MAGIC.get(target.suffix))
            if magic and not header.startswith(magic):
                raise Problem(NO_FILE)
            if platform == "snes" and info.st_size < 8192:
                raise Problem(NO_FILE)
            remaining = info.st_size - len(header)
            with target.open("xb") as dest:
                dest.write(header)
                while remaining:
                    part = src.read(min(remaining, 1 << 20))
                    if not part:
                        raise Problem(NO_FILE)
                    dest.write(part)
                    remaining -= len(part)
            if api.file_stamp(os.fstat(src.fileno())) != api.file_stamp(info):
                raise Problem(NO_FILE)
            target.chmod(0o400)


def _stage(folder, key, server, api):
    root, entry = server.sd.lookup(key)
    if not entry:
        root, entry = server.usb_games.lookup(key)
    if not entry:
        root, entry = api.ROM_HOME, api.scan_games()[0].get(key)
    if not entry or entry.is_absolute() or ".." in entry.parts:
        raise Problem(NO_FILE)
    platform, ext = api.system_key(entry.parts[0]), entry.suffix.lower()
    if platform not in SYSTEMS or ext not in SYSTEMS[platform][1]:
        raise Problem(NO_FILE)
    core = _core(platform, ext)
    game = folder / ("game" + ext)
    with server.usb_games.pin(key) if root == api.usb_games.ROOT else nullcontext():
        _copy(api, root / entry, game, SYSTEMS[platform][2], platform)
    if platform == "psx":
        for name in ("scph5500.bin", "scph5501.bin", "scph5502.bin"):
            try:
                _copy(api, BIOS / name, folder / name, 524288, "bios", True)
            except FileNotFoundError:
                pass
    return core, game, platform


def _read(sock, size):
    buf = bytearray(size)
    view = memoryview(buf)
    while view:
        count = sock.recv_into(view)
        if not count:
            raise Problem(NO_CORE)
        view = view[count:]
    return buf


def _terminate(proc):
    try:
        proc.wait(timeout=.35)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait(timeout=2)


class Runner:
    def __init__(self, stack, core, game, system):
        self.stack = stack
        self.id = secrets.token_hex(16)
        self.count = 4 if system == "n64" else 2
        parent, child = socket.socketpair()
        self.sock = parent
        with child:
            try:
                proc = subprocess.Popen(
                    [sys.executable, "-I", "-B", str(WORKER.resolve()), str(core), str(game), str(child.fileno())],
                    pass_fds=(child.fileno(),), cwd=game.parent,
                    stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    env={"HOME": str(game.parent), "LANG": "C", "TMPDIR": str(game.parent)})
            except BaseException:
                parent.close()
                raise
        stack.callback(_terminate, proc)
        stack.callback(parent.close)
        parent.settimeout(12)
        if _read(parent,4) != b"ZS01":
            raise Problem(NO_CORE)
        parent.settimeout(4)
        self.last = time.monotonic()

    def frame(self, pads, steps):
        sound = bytearray()
        for _ in range(steps):
            self.sock.sendall(struct.pack("<4H", *pads))
            w,h,fmt,fps,rate,n = struct.unpack("<6I", _read(self.sock,24))
            if (not 0 < w <= 1024 or not 0 < h <= 768 or fmt not in (0,1,2)
                    or not 10000 <= fps <= 120000 or n > 4096 or n and not 8000 <= rate <= 192000):
                raise Problem(NO_CORE)
            pixels = _read(self.sock, w*h*(4 if fmt == 1 else 2))
            sound.extend(_read(self.sock, n*4))
        return dict(ok=True, w=w,h=h,fmt=fmt,fps=fps,rate=rate,
                    pixels=base64.b64encode(pixels).decode("ascii"),
                    audio=base64.b64encode(sound).decode("ascii"))


class Session:
    def __init__(self):
        self.lock = threading.Lock()
        self.running = None

    def close(self):
        old, self.running = self.running, None
        if old:
            old.stack.close()

    def reap(self, worker):
        while True:
            time.sleep(IDLE/2)
            with self.lock:
                if worker is not self.running:
                    return
                if time.monotonic() - worker.last > IDLE:
                    self.close()
                    return

    def handle(self, data, server, api):
        if type(data) is not dict or os.getuid() != USER or os.geteuid() != USER:
            return dict(ok=False,error=INVALID)
        op = data.get("action")
        with self.lock:
            try:
                if op == "open":
                    if (set(data) != {"action","id","confirm"} or data["confirm"]!="yes"
                            or not isinstance(data["id"],str) or not re.fullmatch("rom:[a-f0-9]{32}",data["id"])
                            or self.running):
                        raise Problem(INVALID)
                    with ExitStack() as stack:
                        folder = Path(stack.enter_context(tempfile.TemporaryDirectory(prefix="zocko-party-")))
                        core,game,system = _stage(folder,data["id"],server,api)
                        worker = Runner(stack,core,game,system)
                        first = worker.frame([0]*4,1)
                        worker.stack = stack.pop_all()
                    self.running = worker
                    threading.Thread(target=self.reap,args=(worker,),daemon=True).start()
                    return dict(first,session=worker.id,system=system)
                r = self.running
                if not r or data.get("session") != r.id:
                    raise Problem(INVALID)
                if op in ("hold","stop") and set(data)=={"action","session"}:
                    if op == "stop":
                        self.close()
                    else:
                        r.last = time.monotonic()
                    return dict(ok=True)
                if (op != "frame" or set(data)!={"action","session","pads","steps"}
                        or type(data["steps"]) is not int or data["steps"] not in (1,2,3)
                        or type(data["pads"]) is not list or len(data["pads"])!=4
                        or any(type(n) is not int or not 0<=n<=16383 for n in data["pads"])
                        or any(data["pads"][r.count:])):
                    raise Problem(INVALID)
                try:
                    result = r.frame(data["pads"], data["steps"])
                    r.last = time.monotonic()
                    return result
                except (OSError,Problem,ValueError):
                    self.close()
                    raise
            except Problem as exc:
                return dict(ok=False,error=str(exc))
            except (OSError,ValueError,RuntimeError,subprocess.SubprocessError,ImportError):
                return dict(ok=False,error=NO_CORE)


handle = Session().handle
