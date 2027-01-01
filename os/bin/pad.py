"""Non-exclusive evdev shortcuts for the ZOCKO kiosk, running as its user."""
import fcntl
import glob
import os
from pathlib import Path
import selectors
import signal
import stat
import struct
import subprocess
import sys
import threading
import time

EVENT = struct.Struct("llHHi")  # Linux input_event on x86_64 and aarch64
EV_SYN, EV_KEY, EV_REL, EV_ABS, EV_MSC = 0, 1, 2, 3, 4
SYN_REPORT, SYN_DROPPED = 0, 3
CHORD = {310, 311, 315}  # BTN_TL, BTN_TR, BTN_START
STICKS = {317, 318}  # L3 + R3
METER = object()
GUIDE = {316, 102, 172}  # BTN_MODE, KEY_HOME, KEY_HOMEPAGE on gamepads only
SHORT_US = 650_000
RECOVER_US = 2_000_000
# _IOC(_IOC_READ, 'E', nr, KEY_CNT/8) from linux/input.h on both OS targets.
KEY_BYTES = 0x300 // 8
EVIOCGBIT_KEY = 0x80004521 | (KEY_BYTES << 16)
EVIOCGBIT_TYPES = 0x80084520
EVIOCGID = 0x80084502
EVIOCGBIT_ABS = 0x80084523
EVIOCGKEY = 0x80004518 | (KEY_BYTES << 16)
EVIOCSMASK = 0x40104593  # _IOW('E', 0x93, struct input_mask)


def ignore_axes(fd):
    """Keep stick/trigger traffic out of this evdev reader's queue only."""
    try:
        # Empty EV_ABS allowlist. Other clients, including the actual game,
        # still receive every axis. Closing this fd discards its filter.
        fcntl.ioctl(fd, EVIOCSMASK, struct.pack("IIQ", EV_ABS, 0, 0))
    except OSError:
        return False  # Older kernels can still filter in userspace.
    # USB pads may also emit scan codes, timestamps or relative motion.
    # A standalone report of these would still wake both shortcut readers
    # after EV_ABS is filtered. Probe the actual fd once, never per report.
    try:
        if stat.S_ISCHR(os.fstat(fd).st_mode) and struct.unpack("4H", fcntl.ioctl(fd, EVIOCGID, bytes(8)))[0] == 3:
            kinds = int.from_bytes(fcntl.ioctl(fd, EVIOCGBIT_TYPES, bytes(8)), "little")
            for kind in (EV_MSC, EV_REL):
                if kinds & (1 << kind):
                    fcntl.ioctl(fd, EVIOCSMASK, struct.pack("IIQ", kind, 0, 0))
    except OSError:
        pass  # The axis mask is still active. Reopen on return to web mode.
    return True


def bitmap(fd, request):
    return int.from_bytes(fcntl.ioctl(fd, request, bytes(KEY_BYTES)), "little")


def gamepad(bits, axes=0):
    import player_slots
    return player_slots.gamepad(bits, axes)


def controller_fd(fd, bits):
    axes = int.from_bytes(fcntl.ioctl(fd, EVIOCGBIT_ABS, bytes(8)), "little")
    return gamepad(bits, axes)


def identity(info):
    return info.st_dev, info.st_ino, info.st_rdev


def devices():
    # Bluetooth devices do not necessarily have by-id or by-path links.
    for path in glob.glob("/dev/input/event[0-9]*"):
        try:
            info = os.lstat(path)
            if stat.S_ISCHR(info.st_mode):
                yield path, identity(info)
        except OSError:
            continue


def candidate(path):
    # Check capabilities before opening the device. No key state is read here.
    import player_slots
    base = Path("/sys/class/input") / os.path.basename(path) / "device/capabilities"
    return gamepad(player_slots._bits(base / "key"), player_slots._bits(base / "abs"))


def player_table():
    # Each child starts with -I and adds the installed helper directory to
    # sys.path before opening devices. Resolve once per scan, never per key.
    try:
        import player_slots
        return player_slots.snapshot(refresh=True)
    except (ImportError, OSError, ValueError):
        # Don't give every pad menu control on a transient discovery error.
        # The independent recovery hold still works until the next scan.
        return ()


class Buttons:
    def __init__(self, fd, recover=None, caps=0):
        self.fd = fd
        self.recover = recover
        # Match the legacy USB stick mapping in browser_pad.py. Some modern
        # pads expose extra controls on the two legacy button codes.
        self.sticks = STICKS if caps & (1 << 304 | 1 << 317 | 1 << 318) else {298, 299}
        self.sync()

    def sync(self):
        bits = bitmap(self.fd, EVIOCGKEY)
        self.held = {key for key in range(bits.bit_length()) if bits & (1 << key)}
        self.meter_at = None
        self.armed = not self.held
        self.guide = None
        self.dropped = False

    def event(self, seconds, micros, kind, key, value):
        if self.dropped:
            if kind == EV_SYN and key == SYN_REPORT:
                self.sync()
            return False
        if kind == EV_SYN and key == SYN_DROPPED:
            self.dropped = True
            return False
        if kind != EV_KEY or value not in (0, 1):  # Ignore auto-repeat.
            return False
        stamp = seconds * 1_000_000 + micros
        # Both sticks must be freshly pressed on this pad. No hold timer,
        # grabs, repeat or synthetic input. Toggle once on first release.
        if not self.held:
            self.armed = True
        if key not in self.sticks:
            self.armed = False
        if self.meter_at is not None and (not value or key not in self.held):
            elapsed = stamp - self.meter_at
            self.meter_at = None
            if not value and key in self.held and 1_000_000 <= elapsed <= 10_000_000:
                self.held.remove(key)
                return METER
        if key in GUIDE:
            if value:
                if self.held.isdisjoint(CHORD | GUIDE) and self.guide is None:
                    self.guide = key, stamp, not self.held
                elif key not in self.held:
                    self.guide = None
                self.held.add(key)
            else:
                self.held.discard(key)
            if not value and self.guide and self.guide[0] == key:
                _, start, isolated = self.guide
                self.guide = None
                # Only a deliberate, isolated hold and release can restart
                # the browser controls. Never trigger on wake or key repeat.
                if isolated and self.recover and RECOVER_US <= stamp - start <= 10_000_000:
                    self.recover()
                return 0 <= stamp - start <= SHORT_US
            return False
        if value:
            self.guide = None  # Do not consume Guide + another button as a tap.
        if not value:
            self.held.discard(key)
        elif key not in self.held:
            self.held.add(key)
            if self.armed and self.held == self.sticks:
                self.meter_at = stamp
                self.armed = False
            return key in CHORD and CHORD.issubset(self.held)
        return False


class Monitor:
    def __init__(self, selector, go_home, recover=None):
        self.selector = selector
        self.go_home = go_home
        self.recover = recover
        self.pads = {}
        self.players = {}
        self.master = None

    def remove(self, path):
        _, pad = self.pads.pop(path)
        self.selector.unregister(pad.fd)
        os.close(pad.fd)

    def probe(self, path):
        return candidate(path)

    def attach(self, fd, kind):
        caps = bitmap(fd, EVIOCGBIT_KEY)
        if controller_fd(fd, caps):
            ignore_axes(fd)
            return Buttons(fd, self.recover, caps)

    def discover(self):
        found = dict(devices())
        return found, player_table() if found else ()

    def scan(self, *, master_only=False):
        found, rows = self.discover()
        previous = self.players
        self.players = {p["path"]: p for p in rows if p["path"] in found}
        master = next((path for path, player in self.players.items() if player["master"]), None)
        if master_only:
            found = {master: found[master]} if master else {}
        for path, (node, _) in list(self.pads.items()):
            # A reconnected pad or restarted proxy can reuse eventN and its
            # device number. Drop the old evdev queue and any held shortcuts.
            old, new = previous.get(path, {}), self.players.get(path)
            replaced = new and any(new.get(k) != old.get(k) for k in ("id", "event_input"))
            if found.get(path) != node or replaced or (path == master and master != self.master):
                self.remove(path)
        self.master = master
        for path, node in found.items():
            if path in self.pads:
                continue
            fd = None
            try:
                kind = self.probe(path)
                if not kind:
                    continue
                fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
                # Revalidate the actual open node in case of a hotplug race.
                if identity(os.fstat(fd)) != node:
                    continue
                player = self.players.get(path, {})
                if "event_input" in player:
                    import player_slots
                    if not player_slots.same_input(player):
                        continue
                pad = self.attach(fd, kind)
                if pad is None:
                    continue
                self.selector.register(fd, selectors.EVENT_READ, path)
                self.pads[path] = node, pad
                fd = None  # Owned by self.pads.
            except (OSError, ValueError):
                pass  # Removed, sleeping, or still waiting for udev permissions. Retry.
            finally:
                if fd is not None:
                    os.close(fd)

    def trigger(self, path):
        # The deliberate long Guide hold is processed inside Buttons, for
        # every pad. Only a short Home or the shoulder chord is restricted.
        if path == self.master:
            self.go_home()

    def read(self, path):
        _, pad = self.pads[path]
        try:
            data = os.read(pad.fd, EVENT.size * 128)
            if not data or len(data) % EVENT.size:
                self.remove(path)
                return
            for event in EVENT.iter_unpack(data):
                action = pad.event(*event)
                if action is METER:
                    if path == self.master and isinstance(self, HomeMonitor):
                        self.toggle_meter()
                elif action:
                    self.trigger(path)
        except BlockingIOError:
            pass
        except OSError:
            self.remove(path)

    def close(self):
        for path in list(self.pads):
            self.remove(path)

    def run(self):
        deadline = 0
        # BOOTTIME and MONOTONIC advance together during slow hotplug scans.
        # Only BOOTTIME advances during suspend. Reopening on a slow scan
        # would unplug every mapped controller when another one joins.
        suspended = time.clock_gettime(time.CLOCK_BOOTTIME) - time.monotonic()
        while True:
            if time.monotonic() >= deadline:
                self.scan()
                deadline = time.monotonic() + 1
            ready = self.selector.select(max(0, deadline - time.monotonic()))
            elapsed = time.clock_gettime(time.CLOCK_BOOTTIME) - time.monotonic()
            if elapsed > suspended + 1:
                # Discard stale events and held buttons after resume.
                suspended = elapsed
                self.close()
                deadline = 0
                continue
            for key, _ in ready:
                if key.data in self.pads:
                    self.read(key.data)


class HomeMonitor(Monitor):
    """Own Switch Pro lights independently of browser, Wii and Joy-Con readers."""
    def __init__(self, selector, go_home, recover=None):
        super().__init__(selector, go_home, recover)
        self.lights = {}
        self.worker = None
        self.meter = None

    def toggle_meter(self):
        # GTK and the Pi service are isolated from the Home event loop.
        try:
            if self.meter and self.meter.poll() is None:
                self.meter.terminate()
            elif os.uname().machine == 'aarch64' and Path('/run/user/1000/zge-live.json').is_file():
                self.meter = subprocess.Popen([sys.executable, "-I", "-B",
                    "/usr/lib/zocko/zge_overlay.py", str(os.getpid())])
        except OSError:
            pass

    def discover(self):
        found, rows = super().discover()
        # A Pro controller translated to XInput reports Home through its
        # virtual gamepad. Keep only the real node's identity for the LEDs.
        self.sources = {}
        for row in rows:
            path, source = row["path"], row.get("source")
            if row.get("kind") == "pro" and path in found and source != path and source in found:
                self.sources[source] = found.pop(source)
        return found, rows

    @staticmethod
    def _apply(lights):
        # A slow HID command must never delay Home. Keep at most one worker,
        # retry delayed udev permissions on subsequent scans, then stop.
        for key, retries in lights.items():
            if not retries:
                continue
            lights[key] -= 1
            path, node, slot, wireless, joined = key
            try:
                import wiiled
                if wiiled.set_player(path, slot, node=node, joined=joined):
                    # The LED class can queue a write before the Bluetooth
                    # link has settled. Repeat once on the next scan, within
                    # the original attempt budget and only for the same seat.
                    lights[key] = 1 if wireless and slot and retries > 1 else 0
            except (ImportError, OSError, ValueError):
                pass

    def scan(self):
        super().scan()
        if self.meter and self.meter.poll() is not None:
            self.meter = None
        if self.worker and self.worker.is_alive():
            return
        # Only the main input thread rebuilds the table, and only after
        # the previous worker has finished with the old one.
        lights = {}
        for path, (node, _) in self.pads.items():
            player = self.players.get(path, {})
            if player.get("kind") != "pro" or player.get("slot") not in range(5):
                continue
            source = player.get("source", path)
            if source != path and source not in self.sources:
                continue
            # A Pro proxy itself reports USB, regardless of its source.
            wireless = player.get("wireless", player.get("bus") == 5)
            # inputN changes even if the kernel immediately reuses eventN.
            key = source, self.sources.get(source, node), player["slot"], wireless, player.get("joined")
            lights[key] = self.lights.get(key, 5)
        self.lights = lights
        if any(lights.values()):
            self.worker = threading.Thread(target=self._apply, args=(lights,), daemon=True)
            try:
                self.worker.start()
            except RuntimeError:
                self.worker = None  # Resource pressure must not stop Home.

    def close(self):
        # On resume the hardware may have reset without changing eventN.
        self.lights = {}
        super().close()


class HomeWindows:
    """One private XCB connection per Home request, shared with no GTK clients.

    Openbox advertises managed clients, including minimized windows. XCB
    reports a vanished client to that request only, without an Xlib error
    handler, a server grab or a new process per window.
    """
    def __init__(self):
        import ctypes as c
        self.x = x = c.CDLL("libxcb.so.1")
        self.free = c.CDLL(None).free
        self.free.argtypes = [c.c_void_p]
        self.free.restype = None
        x.xcb_connect.restype = x.xcb_get_setup.restype = c.c_void_p
        x.xcb_disconnect.restype = x.xcb_screen_next.restype = None
        x.xcb_intern_atom_reply.restype = x.xcb_get_property_reply.restype = c.c_void_p

        class Screens(c.Structure):
            _fields_ = [("data", c.POINTER(c.c_uint32)), ("remaining", c.c_int), ("index", c.c_int)]

        x.xcb_setup_roots_iterator.restype = Screens
        index = c.c_int()
        self.conn = c.c_void_p(x.xcb_connect(None, c.byref(index)))
        if not self.conn:
            raise OSError("No X11 connection")
        try:
            if x.xcb_connection_has_error(self.conn):
                raise OSError("No X11 display")
            setup = c.c_void_p(x.xcb_get_setup(self.conn))
            if not setup:
                raise OSError("No X11 setup")
            screens = x.xcb_setup_roots_iterator(setup)
            if not 0 <= index.value < screens.remaining:
                raise OSError("No X11 screen")
            for _ in range(index.value):
                x.xcb_screen_next(c.byref(screens))
            self.root = screens.data[0]
            names = (b"_NET_ACTIVE_WINDOW", b"_NET_CLIENT_LIST", b"WM_WINDOW_ROLE",
                     b"_NET_WM_WINDOW_TYPE", b"_NET_WM_WINDOW_TYPE_NORMAL",
                     b"_NET_WM_STATE", b"_NET_WM_STATE_FULLSCREEN")
            (self.active_atom, self.list_atom, self.role, self.kind, self.normal,
             self.state, self.fullscreen) = self.atoms(names)
        except BaseException:
            self.close()
            raise

    def atoms(self, names):
        import ctypes as c
        x = self.x
        queries = [x.xcb_intern_atom(self.conn, 0, len(name), name) for name in names]
        atoms = []
        for query in queries:
            reply = x.xcb_intern_atom_reply(self.conn, query, None)
            if not reply:
                raise OSError("No X11 atom")
            try:
                atoms.append(c.c_uint32.from_address(reply + 8).value)
            finally:
                self.free(reply)
        return atoms

    def close(self):
        self.x.xcb_disconnect(self.conn)

    def query(self, xid, atom):
        return self.x.xcb_get_property(self.conn, 0, xid, atom, 0, 0, 1024)

    def value(self, query, kind, width):
        import ctypes as c
        reply = self.x.xcb_get_property_reply(self.conn, query, None)
        if not reply:
            return None
        try:
            # XCB property replies have a 32-byte header, followed by
            # packed wire data even on a 64-bit machine.
            _, fmt, _, length, actual, tail, items = struct.unpack("=BBHIIII", c.string_at(reply, 20))
            if not actual:
                return b""
            size = items * (width // 8)
            if actual != kind or fmt != width or tail or size > 4096 or size > length * 4:
                return None
            return c.string_at(reply + 32, size)
        finally:
            self.free(reply)

    def active(self):
        data = self.value(self.query(self.root, self.active_atom), 33, 32)  # WINDOW
        return int.from_bytes(data, "little") if data and len(data) == 4 else 0

    def console(self):
        data = self.value(self.query(self.root, self.list_atom), 33, 32)
        if not data:
            return
        # Pipeline WM_CLASS queries. Never inspect a window title or URL.
        queries = [(xid, self.query(xid, 67)) for xid, in struct.iter_unpack("=I", data)]
        matches = []
        for xid, query in queries:
            wm_class = self.value(query, 31, 8)  # STRING
            if not wm_class or wm_class.removesuffix(b"\0").split(b"\0")[1:] != [b"ZockoConsole"]:
                continue
            if self.value(self.query(xid, 68), 33, 32) != b"":  # WM_TRANSIENT_FOR
                continue
            role = self.value(self.query(xid, self.role), 31, 8)
            kind = self.value(self.query(xid, self.kind), 4, 32)  # ATOM
            if role is None or kind not in (b"", struct.pack("=I", self.normal)):
                continue
            role = role.rstrip(b"\0")
            if role == b"bubble":
                continue
            if role in (b"pop-up", b"popup"):
                # The launcher is a Chromium --app --kiosk window. Accept
                # a popup role only on a full-screen, normal top-level app.
                state = self.value(self.query(xid, self.state), 4, 32)
                if not kind or not state or (self.fullscreen,) not in struct.iter_unpack("=I", state):
                    continue
            matches.append(xid)
        if len(matches) == 1:
            return matches[0]

    def activate(self, xid):
        # EWMH pager request. Let Openbox raise and unminimize the client.
        message = struct.pack("=BBH7I", 33, 32, 0, xid, self.active_atom, 2, 0, 0, 0, 0)
        self.x.xcb_send_event(self.conn, 0, self.root, (1 << 19) | (1 << 20), message)
        self.x.xcb_flush(self.conn)


def activate_console():
    """Return the previous foreground XID only for a successful external switch."""
    try:
        deadline = time.clock_gettime(time.CLOCK_BOOTTIME) + 1
        display = HomeWindows()
        try:
            source = display.active()
            target = display.console()
            if (not target or display.active() != source or
                    time.clock_gettime(time.CLOCK_BOOTTIME) > deadline):
                return
            if source == target:
                # A built-in game runs inside the launcher. Only this branch
                # may send a key, explicitly addressed to the verified XID.
                subprocess.run(["xdotool", "key", "--window", str(target), "F9"], timeout=.6)
                return
            display.activate(target)
            # Openbox can briefly clear the active XID when unminimizing.
            # Allow the WM to finish before retrying. Never steal the focus
            # back from a different game or a newly opened sign-in window.
            for _ in range(5):
                time.sleep(.025)
                active = display.active()
                if active == target:
                    return source
                if active and active != source:
                    return
            if source and display.console() == target:
                active = display.active()
                if active == source and time.clock_gettime(time.CLOCK_BOOTTIME) <= deadline:
                    subprocess.run(["xdotool", "windowactivate", "--sync", str(target)],
                                   timeout=1.5, stderr=subprocess.DEVNULL)
                    active = display.active()
                if active == target:
                    return source
        finally:
            display.close()
    except (AttributeError, OSError, subprocess.SubprocessError):
        return


class HomeRequest:
    """Keep reading evdev, including the independent recovery hold, if X11 stalls."""
    def __init__(self, home):
        self.home = home
        self.worker = None

    def __call__(self):
        # The monitor is the only producer. Never queue another tap that
        # would become an F9 press after the launcher gained focus.
        if self.worker is None or not self.worker.is_alive():
            self.worker = threading.Thread(target=self.home, daemon=True)
            self.worker.start()


def listen(recover=None):
    from browser_bar import go_home

    with selectors.DefaultSelector() as selector:
        monitor = HomeMonitor(selector, HomeRequest(go_home), recover)
        try:
            monitor.run()
        finally:
            monitor.close()


HELPERS = ("pad.py", "nintendo.py", "browser_bar.py")


def child(parent, name, outgoing):
    # Linux: if our watchdog itself disappears, never leave orphaned
    # readers, virtual controllers or docks in the next X11 session.
    import ctypes
    import runpy
    if name not in HELPERS:
        raise ValueError("Invalid helper")
    if ctypes.CDLL(None).prctl(1, signal.SIGKILL, 0, 0, 0) != 0 or os.getppid() != parent:
        return
    here = Path(__file__).resolve().parent
    sys.path.insert(0, str(here))
    if outgoing >= 0:
        os.set_inheritable(outgoing, False)
    if name == "pad.py":
        listen(lambda: os.write(outgoing, b"R"))
    elif name == "browser_bar.py":
        from browser_bar import main
        def beat():
            try:
                os.write(outgoing, b".")
            except BlockingIOError:
                pass  # A delayed reader already has a pulse queued.
        main(heartbeat=beat)
    else:
        runpy.run_path(str(here / name), run_name="__main__")


def stop(proc):
    if proc.poll() is not None:
        return
    proc.terminate()
    try:
        proc.wait(timeout=.35)
    except subprocess.TimeoutExpired:
        proc.kill()
        try:
            proc.wait(timeout=.35)
        except subprocess.TimeoutExpired:
            pass  # Keep tracking this child until it has actually exited.


def recover_console(children):
    # A stopped GTK process can hold an X server grab. Releasing just
    # that child also removes stale edge windows and a stuck keyboard.
    bar = children.get("browser_bar.py")
    if bar is not None:
        stop(bar)
    # Include minimized console windows. No Alt+F4, browser termination,
    # or unverified keystrokes to the frontmost site. Limit a stuck WM.
    try:
        subprocess.run(["xdotool", "search", "--class", "^ZockoConsole$",
                        "windowactivate", "--sync"], timeout=1.5)
    except (OSError, subprocess.TimeoutExpired):
        pass


class DockWatch:
    """Supervise GTK's 3-second tick, independently of the diagnostic file."""
    TIMEOUT = 15

    def __init__(self):
        self.fd = None
        self.rearming = False

    def close(self):
        if self.fd is not None:
            os.close(self.fd)
            self.fd = None

    def open(self):
        # A fresh pipe per child. A stale heartbeat, PID reuse or a writable
        # status file can never implicate an unrelated process.
        self.close()
        self.previous = self.last = self.first = None
        self.fd, writer = os.pipe2(os.O_NONBLOCK | os.O_CLOEXEC)
        return writer

    def stalled(self, now):
        boot = time.clock_gettime(time.CLOCK_BOOTTIME)
        if self.previous is not None:
            mono_before, boot_before = self.previous
            # Grant a full new grace period after suspend or if the supervisor
            # was itself delayed. Never use wall time (NTP may set it at boot).
            if not (0 <= now - mono_before <= 2 and 0 <= boot - boot_before <= 2):
                if self.last is not None:
                    self.last = now
                self.first = None
        self.previous = now, boot
        try:
            if os.read(self.fd, 4096):
                if self.first is None or now - self.last > 6:
                    self.first = now
                if now - self.first >= 5:
                    self.rearming = False
                self.last = now
        except BlockingIOError:
            pass
        # Never kill a slow starter or a replacement stuck on its first
        # pulse. After a stall, require sustained activity before rearming.
        if not self.rearming and self.last is not None and now - self.last >= self.TIMEOUT:
            self.rearming = True
            return True
        return False


def supervise(owner):
    # kiosk execs session.py without changing PID. Tie helper lifetimes
    # to this exact parent even if a failed X display is respawned.
    incoming, outgoing = os.pipe2(os.O_NONBLOCK | os.O_CLOEXEC)
    children, retry = {}, {}
    watch = DockWatch()
    try:
        while owner > 1 and os.getppid() == owner:
            now = time.monotonic()
            for name in HELPERS:
                proc = children.get(name)
                if proc is not None and proc.poll() is None:
                    if name == "browser_bar.py" and watch.stalled(now):
                        # No console activation here. Keep the current site,
                        # games, downloads and all other helpers untouched.
                        stop(proc)
                    continue
                if 0 < retry.get(name, now) - now <= 2:
                    continue
                retry[name] = now + 2
                fd = outgoing if name == "pad.py" else -1
                try:
                    if name == "browser_bar.py":
                        fd = watch.open()
                    children[name] = subprocess.Popen(
                        [sys.executable, "-I", "-B", str(Path(__file__).resolve()),
                         "--child", str(os.getpid()), name, str(fd)],
                        pass_fds=(fd,) if fd >= 0 else ())
                except OSError:
                    continue
                finally:
                    if name == "browser_bar.py" and fd >= 0:
                        os.close(fd)
            try:
                if os.read(incoming, 4096):
                    recover_console(children)
            except BlockingIOError:
                pass
            time.sleep(.25)
    finally:
        watch.close()
        os.close(incoming)
        os.close(outgoing)
        for proc in children.values():
            stop(proc)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--supervise":
        supervise(int(sys.argv[2]))
    elif len(sys.argv) == 5 and sys.argv[1] == "--child":
        child(int(sys.argv[2]), sys.argv[3], int(sys.argv[4]))
    else:
        listen()
