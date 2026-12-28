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
import time

EVENT = struct.Struct("llHHi")  # Linux input_event on x86_64 and aarch64
EV_SYN, EV_KEY, EV_ABS = 0, 1, 3
SYN_REPORT, SYN_DROPPED = 0, 3
CHORD = {310, 311, 315}  # BTN_TL, BTN_TR, BTN_START
GUIDE = {316, 102, 172}  # BTN_MODE, KEY_HOME, KEY_HOMEPAGE on gamepads only
SHORT_US = 650_000
RECOVER_US = 2_000_000
# _IOC(_IOC_READ, 'E', nr, KEY_CNT/8) from linux/input.h on both OS targets.
KEY_BYTES = 0x300 // 8
EVIOCGBIT_KEY = 0x80004521 | (KEY_BYTES << 16)
EVIOCGBIT_ABS = 0x80084523
EVIOCGKEY = 0x80004518 | (KEY_BYTES << 16)
EVIOCSMASK = 0x40104593  # _IOW('E', 0x93, struct input_mask)


def ignore_axes(fd):
    """Keep stick/trigger traffic out of this evdev reader's queue only."""
    try:
        # Empty EV_ABS allowlist. Other clients, including the actual game,
        # still receive every axis. Closing this fd discards its filter.
        fcntl.ioctl(fd, EVIOCSMASK, struct.pack("IIQ", EV_ABS, 0, 0))
        return True
    except OSError:
        return False  # Older kernels can still filter in userspace.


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
    def __init__(self, fd, recover=None):
        self.fd = fd
        self.recover = recover
        self.sync()

    def sync(self):
        bits = bitmap(self.fd, EVIOCGKEY)
        self.held = {key for key in range(bits.bit_length()) if bits & (1 << key)}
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
        if key in GUIDE:
            stamp = seconds * 1_000_000 + micros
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
        if controller_fd(fd, bitmap(fd, EVIOCGBIT_KEY)):
            ignore_axes(fd)
            return Buttons(fd, self.recover)

    def discover(self):
        found = dict(devices())
        return found, player_table() if found else ()

    def scan(self, *, master_only=False):
        found, rows = self.discover()
        self.players = {p["path"]: p for p in rows if p["path"] in found}
        master = next((path for path, player in self.players.items() if player["master"]), None)
        if master_only:
            found = {master: found[master]} if master else {}
        for path, (node, _) in list(self.pads.items()):
            # A promoted pad gets a new evdev queue. Never replay a previous
            # player's input or interpret an old release as a menu command.
            if found.get(path) != node or (path == master and master != self.master):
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
                if pad.event(*event):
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
        while True:
            # BOOTTIME includes suspend. Discard old events and held buttons
            # after resume instead of treating a wake-up as a shortcut.
            now = time.clock_gettime(time.CLOCK_BOOTTIME)
            if now >= deadline:
                self.scan()
                deadline = now + 1
            ready = self.selector.select(max(0, deadline - now))
            if time.clock_gettime(time.CLOCK_BOOTTIME) > deadline + 1:
                self.close()
                continue
            for key, _ in ready:
                if key.data in self.pads:
                    self.read(key.data)


def listen(recover=None):
    from browser_bar import go_home

    with selectors.DefaultSelector() as selector:
        monitor = Monitor(selector, go_home, recover)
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
