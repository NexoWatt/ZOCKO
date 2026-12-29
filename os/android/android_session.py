"""A private nested Wayland display for Waydroid in the Pi's X11 kiosk.

The launcher owns the long-lived Weston process, not the short-lived app CLI.
Only those child processes see WAYLAND_DISPLAY. The root service never receives
a package name, user path, X11 identifier or command.
"""
import atexit
import base64
import contextlib
import ctypes as c
import fcntl
import os
from pathlib import Path
import re
import secrets
import subprocess as sp
import threading
import time

CLIENT = "/usr/bin/waydroid"
WESTON = "/usr/bin/weston"
RUNTIME = Path("/run/user/1000")
STORE = "com.android.vending"
KEY = "waydroid:home"
BUSY = "Android startet noch. Warte, bis die Sitzung bereit ist."
STOPPED = "Starte zuerst Android unter Apps → Google Play."
COMMANDS = {"droid-status", "droid-start", "droid-show", "droid-store", "droid-stop", "droid-install", "droid-gsf"}
ERRORS = (OSError, ValueError, RuntimeError, sp.SubprocessError)


def window_pid(xid):
    """Weston's X11 backend omits _NET_WM_PID. Ask the local X server via XRes 1.2."""
    if type(xid) is not int or not 0 < xid <= 0xffffffff:
        return None
    x = c.CDLL("libxcb.so.1")
    res = c.CDLL("libxcb-res.so.0")
    x.xcb_connect.restype = res.xcb_res_query_client_ids_reply.restype = c.c_void_p
    ptr = c.c_void_p(x.xcb_connect(None, None))
    if not ptr.value:
        return None
    try:
        if x.xcb_connection_has_error(ptr):
            return None
        # The XRes reply has one 12-byte ClientIdValue followed by its 4-byte PID.
        spec = (c.c_uint32 * 2)(xid, 2)  # XCB_RES_CLIENT_ID_MASK_LOCAL_CLIENT_PID
        cookie = res.xcb_res_query_client_ids(ptr, 1, spec)
        reply = res.xcb_res_query_client_ids_reply(ptr, c.c_uint(cookie), None)
        if not reply:
            return None
        try:
            header = (c.c_uint32 * 8).from_address(reply)
            if header[1] != 4 or header[2] != 1:
                return None
            _, mask, length, pid = (c.c_uint32 * 4).from_address(reply + 32)
            if mask == 2 and length == 4 and 0 < pid <= 0x7fffffff:
                return pid
        finally:
            c.CDLL(None).free(c.c_void_p(reply))
    finally:
        x.xcb_disconnect(ptr)
    return None


def _alive(process):
    return process is not None and process.poll() is None


def _stop(process):
    if _alive(process):
        with contextlib.suppress(OSError, sp.TimeoutExpired):
            process.terminate()
            try:
                process.wait(timeout=5)
            except sp.TimeoutExpired:
                process.kill()
                process.wait(timeout=2)


def _spawn(command, env):
    return sp.Popen(command, env=env, stdin=sp.DEVNULL, stdout=sp.DEVNULL,
                    stderr=sp.DEVNULL, start_new_session=True)


def _run(*command, env=None, timeout=4):
    return sp.run(command, env=env, stdin=sp.DEVNULL, stdout=sp.PIPE, stderr=sp.DEVNULL,
                  timeout=timeout, check=True).stdout


def _find_window(pid):
    import game_sessions
    for xid in _run("xdotool", "search", "--class", "^Weston Compositor$").splitlines()[:16]:
        if xid.isdigit():
            window = game_sessions._window(int(xid))
            if window and window.pid == window.sid == pid and window.app == "Weston Compositor":
                return window.xid


def _ready(env):
    status = _run(CLIENT, "status", env=env)
    return all(re.search(pattern, status, re.M) for pattern in (
        rb"^Session:[ \t]+RUNNING[ \t]*$", rb"^Container:[ \t]+(?:RUNNING|FROZEN)[ \t]*$",
        rb"^Wayland display:[ \t]+" + re.escape(env["WAYLAND_DISPLAY"].encode()) + rb"[ \t]*$"))


def _has_store(env):
    listing = _run(CLIENT, "app", "list", env=env, timeout=6)
    if len(listing) > 1024 * 1024:
        return False
    for record in re.split(rb"^Name:", listing, flags=re.M)[1:]:
        packages = re.findall(rb"^packageName:(.*)$", record, re.M)
        if (len(packages) == 1 and packages[0].strip() == STORE.encode()
                and b"android.intent.category.LAUNCHER" in record.partition(b"\ncategories:")[2].split()):
            return True
    return False


class Session:
    def __init__(self):
        self.lock = threading.RLock()
        self.thread = self.display = self.guest = self.env = None
        self.stop = threading.Event()
        self.started = self.store = False
        self.error = ""

    def active(self):
        return bool(self.thread and self.thread.is_alive())

    def client(self):
        with self.lock:
            if self.started and _alive(self.display) and _alive(self.guest) and not self.stop.is_set():
                return CLIENT

    def close(self):
        self.stop.set()
        if self.active():
            self.thread.join(timeout=10)

    def start(self, system):
        import game_sessions
        with game_sessions.LOCK, self.lock:
            if self.active():
                return {"ok": False, "error": BUSY}
            if game_sessions.guard(KEY):
                return {"ok": True}
            state = system({"action": "droid-start"})
            if not state.get("ok"):
                return state
            self.stop.clear()
            self.error = ""
            self.thread = threading.Thread(target=self._worker, args=(system,), daemon=True, name="zocko-android")
            self.thread.start()
            return dict(state, state="starting", session=False, store=False, message=BUSY)

    def _worker(self, system):
        from zocko_os import OS_ID
        try:
            # Keep system rollback out of the entire session, including startup.
            with OS_ID.open("rb") as lease:
                fcntl.flock(lease, fcntl.LOCK_SH | fcntl.LOCK_NB)
                try:
                    self._serve(system)
                finally:
                    with self.lock:
                        self.started = self.store = False
                    _stop(self.guest)
                    _stop(self.display)
                    self.guest = self.display = self.env = None
        except ERRORS:
            self.error = "Android konnte nicht starten. Beende Android und versuche es erneut."

    def _serve(self, system):
        end = time.monotonic() + 100
        while not self.stop.is_set():
            state = system({"action": "droid-status"})
            if state.get("state") == "running":
                break
            if (not state.get("ok") or state.get("state") == "error" or time.monotonic() >= end):
                self.error = state.get("error") or state.get("message") or "Android-Dienst nicht bereit."
                return
            self.stop.wait(.5)
        if self.stop.is_set():
            return
        socket = "zocko-android-" + secrets.token_hex(8)
        self.env = dict(os.environ, WAYLAND_DISPLAY=socket)
        self.display = _spawn([WESTON, "--backend=x11", "--shell=kiosk", "--fullscreen",
                               "--idle-time=0", "--no-config", "--socket=" + socket], os.environ.copy())
        end = time.monotonic() + 15
        while _alive(self.display) and time.monotonic() < end and not self.stop.wait(.15):
            if (RUNTIME / socket).is_socket():
                with contextlib.suppress(*ERRORS):
                    xid = _find_window(self.display.pid)
                    if xid:
                        _run("xdotool", "windowminimize", "--sync", str(xid))
                        break
        else:
            if not self.stop.is_set():
                self.error = "Das Android-Fenster konnte nicht geöffnet werden. Prüfe den Grafiktreiber."
            return
        self.guest = _spawn([CLIENT, "session", "start"], self.env)
        end = time.monotonic() + 150
        while _alive(self.display) and _alive(self.guest) and not self.stop.wait(.8):
            with contextlib.suppress(*ERRORS):
                if _ready(self.env):
                    booted = _run(CLIENT, "prop", "get", "sys.boot_completed", env=self.env).strip()
                    if booted == b"1" or _has_store(self.env):
                        self.started = True
                        break
            if time.monotonic() > end:
                break
        if not self.started:
            if not self.stop.is_set():
                self.error = "Android reagiert nicht. Prüfe den Speicherplatz und starte Android erneut."
            return
        # Show Android even without a launcher entry (e.g. first-run setup).
        # Only expose the store button after the package is actually launchable.
        next_check = 0
        while _alive(self.display) and _alive(self.guest) and not self.stop.is_set():
            if not self.store and time.monotonic() >= next_check:
                with contextlib.suppress(*ERRORS):
                    self.store = _has_store(self.env)
                next_check = time.monotonic() + 10
            if self.stop.wait(1):
                return
        if not self.stop.is_set() and _alive(self.display):
            self.error = "Die Android-Sitzung wurde beendet. Bitte starte Android neu."

    def show(self, package=None):
        """Package must come from the launcher's fresh allowlist, never an OS action."""
        import game_sessions
        if package is not None and (not isinstance(package, str) or len(package) > 255 or
                not re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_]*(?:\.[a-zA-Z][a-zA-Z0-9_]*)+", package)):
            raise ValueError("Unbekannte Android-App.")
        with game_sessions.LOCK, self.lock:
            if not self.client():
                raise ValueError(BUSY if self.active() else STOPPED)
            if package == STORE and not _has_store(self.env):
                self.store = False
                raise ValueError("Der Play Store ist noch nicht verfügbar. Öffne zuerst Android.")
            resumed = game_sessions.guard(KEY)
            if not _ready(self.env):
                raise ValueError(STOPPED)
            command = ["app", "launch", package] if package else ["show-full-ui"]
            _run(CLIENT, *command, env=self.env, timeout=9)
            if not resumed:
                game_sessions.register(self.display, "local", KEY)
                if not game_sessions.guard(KEY):
                    raise ValueError("Öffne das Android-Fenster erneut.")

    def handle(self, request, system):
        action = request.get("action")
        expected = {"action": action}
        if action in ("droid-install", "droid-stop", "droid-gsf"):
            expected["confirm"] = "yes"
        if (action not in COMMANDS or request != expected or os.getuid() != 1000 or os.geteuid() != 1000
                or not Path("/etc/pi5").is_file() or os.environ.get("XDG_RUNTIME_DIR") != str(RUNTIME)
                or not os.environ.get("DISPLAY") or not os.environ.get("DBUS_SESSION_BUS_ADDRESS")):
            return {"ok": False, "error": "Nur in der lokalen Pi-5-Sitzung verfügbar."}
        try:
            if action == "droid-start":
                return self.start(system)
            if action in ("droid-show", "droid-store"):
                self.show(STORE if action == "droid-store" else None)
                return {"ok": True}
            if action == "droid-gsf":
                if not self.client():
                    raise ValueError(STOPPED)
                result = system(request)
                if result.get("ok"):
                    # Encode the public URL only, never the ID or account data.
                    with contextlib.suppress(*ERRORS):
                        png = _run("/usr/bin/qrencode", "-8", "-t", "PNG", "-s", "5", "-m", "4", "-o", "-",
                                   "https://www.google.com/android/uncertified")
                        if png.startswith(b"\x89PNG\r\n\x1a\n") and len(png) <= 65536:
                            result["qr"] = base64.b64encode(png).decode("ascii")
                return result
            if action == "droid-stop":
                self.close()
                self.error = ""
            state = system(request)
            if not state.get("ok") or action != "droid-status":
                return state
            with self.lock:
                live = bool(self.client())
                state.update(session=live, store=live and self.store)
                if self.error and state.get("state") in ("running", "ready"):
                    state.update(state="error", message=self.error)
                elif self.active() and not live:
                    state.update(state="stopping" if self.stop.is_set() else "starting", message=BUSY)
                elif not live and state.get("state") == "running":
                    state.update(state="ready", message="Android ist installiert. Starte die Sitzung.")
            return state
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
        except ERRORS:
            return {"ok": False, "error": "Android ist nicht erreichbar. Bitte versuche es erneut."}


current = Session()
atexit.register(current.close)
