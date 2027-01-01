"""Resume an OS streaming window without inspecting page titles or sending browser keys."""
import ctypes as c
import os
from pathlib import Path
import re
import subprocess


PROFILES = Path.home() / ".local/share"
PROVIDERS = {"luna", "luna-compat", "geforcenow", "xbox", "boosteroid", "shadow", "antstream"}
PROC = Path("/proc")
INBOX = Path.home() / "ZOCKO/Downloads"
ERROR = "Das offene Streaming-Fenster konnte nicht sicher aktiviert werden. Bitte erneut versuchen."


def _profile(argv, *, require_class=False):
    # Both the launcher and the main Chromium process use a single absolute
    # --user-data-dir. Never match a URL, a renderer, a prefix or a second flag.
    if not argv or Path(argv[0]).name not in ("chromium", "chromium-browser", "chrome"):
        return None
    flags = argv[1:argv.index("--")] if "--" in argv else argv[1:]
    classes = [arg for arg in flags if arg.partition("=")[0] == "--class"]
    if (require_class or classes) and classes != ["--class=ZockoStream"]:
        return None
    if any(arg.partition("=")[0] == "--type" for arg in flags):
        return None
    paths = [arg for arg in flags if arg.partition("=")[0] == "--user-data-dir"]
    if len(paths) != 1:
        return None
    for name in PROVIDERS:
        path = PROFILES / ("zocko-" + name)
        if paths[0] == "--user-data-dir=" + str(path):
            return path
    return None


def _arguments(pid):
    process = PROC / str(pid)
    try:
        if process.stat().st_uid != os.getuid():
            return None
        with (process / "cmdline").open("rb") as stream:
            raw = stream.read(65537)
        if len(raw) > 65536 or not raw.endswith(b"\0"):
            return None
        return [os.fsdecode(arg) for arg in raw[:-1].split(b"\0")]
    except OSError:
        return None


def _owner(pid):
    return _profile(_arguments(pid))


def exclusive_owner(pid, game):
    """Revalidate the dedicated browser. Never authorize from a lock alone."""
    argv = _arguments(pid)
    profile = _profile(argv, require_class=True)
    if not profile or game != "screen:" + profile.name.removeprefix("zocko-"):
        return False
    flags = argv[1:argv.index("--")] if "--" in argv else argv[1:]
    if ("--disable-background-mode" not in flags
            or [s for s in flags if s.partition("=")[0] == "--profile-directory"] != ["--profile-directory=Default"]):
        return False
    try:
        if (profile.resolve(strict=True) != profile or profile.stat().st_uid != os.geteuid()
                or (profile / "SingletonLock").readlink().name.rsplit("-", 1)[-1] != str(pid)):
            return False
        # A browser can be between creating a transfer and mapping its
        # minimized keeper window. Don't read the history, URLs or content.
        with os.scandir(INBOX) as entries:
            for n, entry in enumerate(entries):
                if n >= 4096 or entry.name.lower().endswith(".crdownload"):
                    return False
        return True
    except (OSError, RuntimeError):
        return False


def _running(profile, *, allow_background=False):
    # A browser may still be starting or X11 may not publish its PID. A
    # SingletonLock can veto opening another window, never authorize focus.
    try:
        pid = (profile / "SingletonLock").readlink().name.rsplit("-", 1)[-1]
        if not re.fullmatch(r"[1-9][0-9]{0,8}", pid) or not PROC.is_dir():
            return True
        (PROC / pid).stat()
        owner = _owner(pid)
        # Chromium may remain alive to complete a download. A verified
        # background owner with no candidate windows can accept a new URL.
        return owner is None or (owner == profile and not allow_background)
    except FileNotFoundError:
        return False
    except OSError:
        return True


def _run(*args, search=False):
    result = subprocess.run(list(args), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL, timeout=1)
    if result.returncode and not (search and result.returncode == 1 and not result.stdout):
        raise OSError(ERROR)
    return result.stdout.strip()


def _window(xid):
    props = _run("xprop", "-notype", "-id", xid, "WM_CLASS", "_NET_WM_PID",
                 "_NET_WM_WINDOW_TYPE", "WM_TRANSIENT_FOR", "_NET_WM_STATE", "WM_WINDOW_ROLE")
    if not re.search(rb'^WM_CLASS = "[^"\n]*", "ZockoStream"$', props, re.M):
        return None
    pid = re.search(rb"^_NET_WM_PID = ([1-9][0-9]{0,8})$", props, re.M)
    if not pid:
        return None
    owner = _owner(int(pid[1]))
    if owner and re.search(rb'^WM_WINDOW_ROLE = "(?:pop-up|popup|bubble)"$', props, re.M):
        return "helper"
    kind = re.search(rb"^_NET_WM_WINDOW_TYPE = (.*)$", props, re.M)
    transient = re.search(rb"^WM_TRANSIENT_FOR(?: = |: window id # )", props, re.M)
    if not owner or transient or (kind and kind[1] != b"_NET_WM_WINDOW_TYPE_NORMAL"):
        return None
    state = re.search(rb"^_NET_WM_STATE = (.*)$", props, re.M)
    return owner, int(pid[1]), set(state[1].replace(b",", b" ").split()) if state else set()


def game_ready(provider, keyboard, *, remote_setup=False):
    """Notify the controller helper once, only for this provider in the foreground."""
    if provider not in ("luna", "xbox") or (remote_setup and provider != "xbox"):
        return False
    try:
        xid = keyboard._active_window()
        if not xid:
            return False
        info = _window(str(xid))
        if (not info or info == "helper" or info[0] != PROFILES / ("zocko-" + provider)
                or b"_NET_WM_STATE_HIDDEN" in info[2] or keyboard._active_window() != xid):
            return False
        return keyboard._post(b"r" if remote_setup else b"g", xid)
    except (OSError, subprocess.SubprocessError, ValueError):
        return False  # No change to focus, game or session on X11 failures.


class _Message(c.Structure):
    # XClientMessageEvent. Xlib uses native long even for format-32 data.
    _fields_ = [("type", c.c_int), ("serial", c.c_ulong), ("synthetic", c.c_int),
                ("display", c.c_void_p), ("window", c.c_ulong), ("message", c.c_ulong),
                ("format", c.c_int), ("data", c.c_long * 5)]


def _fullscreen(xid):
    _window_request(xid)


def _window_request(xid, *, close=False):
    # The dock requests the same state on focus changes. ADD is idempotent
    # even if it runs first or the window was already the active one.
    x = c.CDLL("libX11.so.6")
    x.XOpenDisplay.restype = c.c_void_p
    x.XDefaultRootWindow.restype = x.XInternAtom.restype = c.c_ulong
    display = c.c_void_p(x.XOpenDisplay(None))
    if not display:
        raise OSError(ERROR)
    try:
        root = c.c_ulong(x.XDefaultRootWindow(display))
        state = x.XInternAtom(display, b"_NET_CLOSE_WINDOW" if close else b"_NET_WM_STATE", 0)
        full = x.XInternAtom(display, b"_NET_WM_STATE_FULLSCREEN", 0)
        # Allocate the full XEvent union, not only its client-message member.
        storage = (c.c_long * 24)()
        event = _Message.from_buffer(storage)
        event.type, event.synthetic, event.display = 33, 1, display.value
        event.window, event.message, event.format = int(xid), state, 32
        event.data[:] = (0, 2, 0, 0, 0) if close else (1, full, 0, 2, 0)
        if not x.XSendEvent(display, root, 0, (1 << 19) | (1 << 20), c.byref(event)):
            raise OSError(ERROR)
    finally:
        x.XCloseDisplay(display)


def resume(argv):
    """False allows a first launch. A failed restore must not spawn a duplicate."""
    profile = _profile(argv, require_class=True)
    if not profile:
        return False
    try:
        if profile.resolve() != profile:
            raise OSError(ERROR)
        ids = _run("xdotool", "search", "--class", "^ZockoStream$", search=True).splitlines()
        if len(ids) > 32:
            raise OSError(ERROR)
        target = None
        background = True
        for raw in reversed(ids):
            if not re.fullmatch(rb"[1-9][0-9]{0,9}", raw) or int(raw) > 0xffffffff:
                background = False
                continue
            xid = raw.decode("ascii")
            info = _window(xid)
            if info == "helper":
                continue
            if not info:
                background = False
                continue
            if info[0] == profile:
                if b"_NET_WM_STATE_HIDDEN" not in info[2]:
                    target = xid, info[1]
                    break
                if target is None:
                    target = xid, info[1]
        if target is None:
            if _running(profile, allow_background=background):
                raise OSError(ERROR)
            return False
        xid, pid = target
        _run("xdotool", "windowactivate", "--sync", xid)
        current = _window(xid)
        if not current or current == "helper" or current[:2] != (profile, pid) or _run("xdotool", "getactivewindow") != xid.encode():
            raise OSError(ERROR)
        if b"_NET_WM_STATE_FULLSCREEN" not in current[2]:
            _fullscreen(xid)
        return True
    except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
        raise OSError(ERROR) from exc
