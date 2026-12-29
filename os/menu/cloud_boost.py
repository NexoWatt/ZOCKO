"""Scoped Pi 5 cloud policy for the OS daemon. No X11 or browser automation."""
import contextlib
import fcntl
import os
from pathlib import Path
import re
import stat
import struct

import cloud_gpu
import cloud_memory

# The only persisted user choice is a boolean. Recovery records belong to
# root on the boot-local /run tmpfs. Never read a path or a nice value from IPC.
ENABLED = Path("/data/zocko-cloud-boost")
GPU_RECORD = Path("/run/zocko-v3d-delay")
GROUP_RECORD = Path("/run/zocko-stream-group")
DRM = Path("/sys/class/drm")
PROC = Path("/proc")
PROFILES = Path("/home/zocko/.local/share")
USER = 1000
NICE = -3
BROWSER = "/usr/lib/chromium/chromium"


def read(path):
    try:
        return path.read_text().strip()
    except (OSError, UnicodeError):
        return ""


def remember(path, text):
    # Both files live on the root-owned /run tmpfs. Commit the entire record
    # before the kernel write so a service restart never sees a partial ID.
    temporary = path.with_suffix(".new")
    temporary.write_text(text)
    temporary.replace(path)


def v3d_device():
    # Match the bound platform driver, not a guessed card/render number.
    try:
        found = [n for n in DRM.glob("renderD*") if re.fullmatch(r"renderD[0-9]+", n.name)
                 and "DRIVER=v3d" in read(n/"device/uevent").splitlines()]
        if len(found) == 1:
            return found[0]
    except OSError:
        pass


def measured_clock():
    """Read only the measured V3D clock via the Pi firmware, in MHz."""
    import android_boot
    tag = 0x00030047
    query = struct.pack("<8I", 32, 0, tag, 8, 4, 5, 0, 0)
    try:
        fd = os.open(android_boot.VCIO, os.O_RDONLY | os.O_NOFOLLOW)
        try:
            if not stat.S_ISCHR(os.fstat(fd).st_mode):
                return None
            raw = fcntl.ioctl(fd, android_boot.IOCTL_PROPERTY, query)
        finally:
            os.close(fd)
        size, code, ident, length, response, clock, hz, end = struct.unpack("<8I", raw)
        if ((size, code, ident, length, response, clock, end) ==
                (32, 0x80000000, tag, 8, 0x80000008, 5, 0)
                and 1_000_000 <= hz <= 2_000_000_000):
            return round(hz / 1_000_000)
    except (OSError, struct.error):
        pass


def _set_delay(file, delay):
    fd = os.open(file, os.O_WRONLY | os.O_NOFOLLOW | os.O_TRUNC)
    try:
        data = (delay + "\n").encode("ascii")
        if os.write(fd, data) != len(data):
            raise OSError("Short V3D write")
    finally:
        os.close(fd)
    if read(file) != delay:
        raise OSError("V3D delay readback failed")


def gpu_delay(device):
    # The Pi 5 driver requests the active clock on job submission and drops
    # it on autosuspend. Keep runtime PM enabled even while streaming. Give
    # short gaps between jobs a little more time before the clock drops.
    power = device / "device/power"
    delay = power / "autosuspend_delay_ms"
    if (read(power / "control") != "auto" or read(power / "runtime_status") not in
            ("active", "suspended") or read(delay) != "50" or GPU_RECORD.exists()):
        return False
    identity = delay.stat().st_ino
    remember(GPU_RECORD, f"{device.name} {identity}")
    if (delay.stat().st_ino != identity or read(delay) != "50"
            or read(power / "control") != "auto"):
        GPU_RECORD.unlink(missing_ok=True)
        return False
    try:
        _set_delay(delay, "100")
    except OSError:
        gpu_restore()
        return False
    return True


def gpu_restore():
    if not GPU_RECORD.exists():
        return
    saved = re.fullmatch(r"(renderD[0-9]+) ([1-9][0-9]{0,19})", read(GPU_RECORD))
    device = v3d_device()
    if not saved or not device:
        raise OSError("V3D unavailable")
    delay = device / "device/power/autosuspend_delay_ms"
    if device.name == saved[1] and delay.stat().st_ino == int(saved[2]):
        current = read(delay)
        if not re.fullmatch(r"-?[0-9]+", current):
            raise OSError("V3D delay unavailable")
        if current == "100":
            _set_delay(delay, "50")
    GPU_RECORD.unlink(missing_ok=True)


def stream_process(proc, pid):
    """proc is an open procfs directory pinned to one task, including across PID reuse."""
    import stream_session
    if (proc.stat().st_uid != USER or str((proc/"exe").readlink()) != BROWSER or
            os.getsid(pid) != pid or os.getpgid(pid) != pid):
        return False
    with (proc/"cmdline").open("rb") as stream:
        raw = stream.read(65537)
    if len(raw) > 65536 or not raw.endswith(b"\0"):
        return False
    argv = [os.fsdecode(arg) for arg in raw[:-1].split(b"\0")]
    if not argv or argv[0] != BROWSER or "--" not in argv:
        return False
    flags = argv[1:argv.index("--")]
    profiles = [arg for arg in flags if arg.partition("=")[0] == "--user-data-dir"]
    return (len(profiles) == 1 and
            profiles[0] in {"--user-data-dir=" + str(PROFILES / ("zocko-" + provider))
                            for provider in stream_session.PROVIDERS if provider != "luna-compat"}
            and [arg for arg in flags if arg.partition("=")[0] == "--class"] == ["--class=ZockoStream"]
            and [arg for arg in flags if arg.partition("=")[0] == "--ozone-platform"] == ["--ozone-platform=x11"]
            and not any(arg.partition("=")[0] == "--type" for arg in flags))


def group(proc):
    raw = (proc/"autogroup").read_bytes().strip()
    m = re.fullmatch(rb"/autogroup-([0-9]{1,20}) nice (-?[0-9]{1,2})", raw)
    if not m:
        raise OSError("Unreadable autogroup")
    return m[1].decode("ascii"), int(m[2])


def prioritize(proc, pid):
    # The browser is its own session leader. Linux schedules the entire
    # session as one group. No walks through Chromium threads, no RT class.
    if (read(PROC/"sys/kernel/sched_autogroup_enabled") != "1" or
            read(proc/"cgroup") != "0::/"):
        return False
    original = group(proc)
    if original[0] == "0" or original[1] != 0:
        return False
    remember(GROUP_RECORD, f"{pid} {original[0]}")
    (proc/"autogroup").write_text(f"{NICE}\n")
    return group(proc) == (original[0], NICE)


@contextlib.contextmanager
def process(pid):
    fd = os.open(PROC/str(pid), os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY)
    try:
        yield Path("/proc/self/fd") / str(fd)
    finally:
        os.close(fd)


def group_restore():
    if not GROUP_RECORD.exists():
        return
    saved = re.fullmatch(r"([1-9][0-9]{0,8}) ([1-9][0-9]{0,19})", read(GROUP_RECORD))
    if not saved:
        raise OSError("Invalid group record")
    pid, gid = saved.groups()
    # Children can briefly outlive the browser process. Only fall back to
    # other members when the leader exited. Autogroup IDs are boot-local.
    def candidates():
        yield pid
        for item in PROC.iterdir():
            if item.name.isdecimal() and item.name != pid:
                yield item.name
    for candidate in candidates():
        try:
            with process(candidate) as proc:
                if proc.stat().st_uid != USER:
                    continue
                current = group(proc)
                if current[0] != gid:
                    continue
                if current[1] == NICE:
                    (proc/"autogroup").write_text("0\n")
                    if group(proc) != (gid, 0):
                        raise OSError("Priority restore")
                break
        except (FileNotFoundError, ProcessLookupError):
            continue
    GROUP_RECORD.unlink(missing_ok=True)


class Cloud:
    def __init__(self):
        self.pid = None
        self.last = None
        self.next_clock = 0
        self.pending = True
        self.memory = cloud_memory.Memory()
        self.inode = None

    def stop(self):
        self.pid = None
        self.inode = None
        if not self.pending:
            return True
        ok = True
        self.memory.reset()
        for restore in (cloud_gpu.restore, gpu_restore, group_restore):
            try:
                restore()
            except OSError:
                ok = False
        self.pending = not ok
        return ok

    def apply(self, pid, now):
        if pid is None:
            return self.stop()
        if pid == self.pid:
            try:
                if (PROC/str(pid)).stat().st_ino != self.inode:
                    return self.stop()
            except OSError:
                return self.stop()
        if pid != self.pid:
            if not self.stop():
                return False
            try:
                with process(pid) as proc:
                    if not stream_process(proc, pid):
                        return True
                    self.pid = pid
                    self.inode = proc.stat().st_ino
                    self.pending = True
                    self.next_clock = 0
                    self.last = dict(priority=False, gpu=False, mhz=None)
                    with contextlib.suppress(OSError):
                        self.last["priority"] = prioritize(proc, pid)
                    device = v3d_device()
                    if device is not None:
                        with contextlib.suppress(OSError):
                            self.last["gpu"] = gpu_delay(device)
                        interval = cloud_gpu.enable(device)
                        if interval is not None:
                            self.last["gpuPollMs"] = interval
            except OSError:
                return self.stop()
        if now >= self.next_clock:
            self.next_clock = now + 4
            self.last["mhz"] = measured_clock()
            if self.memory.sample(now):
                self.last["memoryHint"] = True
        return True
