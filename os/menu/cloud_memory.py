"""One bounded page-cache hint during a verified Pi 5 cloud session."""
import errno
import os
from pathlib import Path
import re
import stat


PROC = Path("/proc")
BASE = Path("/usr/share/zocko")
# Once Chromium has loaded the self-contained launcher, normal Home/resume
# does not reread it. Neither the boot cue nor starter archive is streamed.
ASSETS = ("web/index.html", "intro/start.wav", "web/starter.zip")


def _direct_reclaim():
    # CONFIG_PSI_DEFAULT_DISABLED can leave /proc/pressure absent. Track
    # each zone separately so a reset can't hide behind another zone's rise.
    counters = {}
    with (PROC/"vmstat").open("rb") as stream:
        for line in stream:
            if not line.startswith((b"allocstall_", b"pgscan_direct ")):
                continue
            match = re.fullmatch(rb"(allocstall_(?:dma|dma32|normal|high|movable|device)|pgscan_direct) (\d{1,20})",
                                 line.rstrip())
            if not match or match[1] in counters or int(match[2]) >= 1 << 64:
                return None
            counters[match[1]] = int(match[2])
    if b"allocstall_normal" in counters and b"pgscan_direct" in counters:
        return counters


def _pressure():
    fields = dict(re.findall(r"^(MemAvailable|MemTotal):\s+(\d{1,15}) kB$",
                             (PROC/"meminfo").read_text(), re.M))
    available, total = int(fields["MemAvailable"]), int(fields["MemTotal"])
    if not total or available > min(total // 8, 384 * 1024):
        return None
    try:
        with (PROC/"pressure/memory").open("rb") as stream:
            row = stream.readline(512).strip()
    except OSError as exc:
        if exc.errno in (errno.ENOENT, errno.EOPNOTSUPP):
            return _direct_reclaim()
        return None
    match = re.fullmatch(rb"some avg10=\d+\.\d+ avg60=\d+\.\d+ avg300=\d+\.\d+ total=(\d{1,20})", row)
    if match and int(match[1]) < 1 << 64:
        return {b"psi": int(match[1])}


def _busy(before, after, seconds):
    if not 2 <= seconds <= 10 or before.keys() != after.keys():
        return False
    delta = {key: value - before[key] for key, value in after.items()}
    if min(delta.values()) < 0:
        return False
    if b"psi" in delta:
        # At least 2% of this interval spent stalled, in microseconds.
        return 20_000 * seconds <= delta[b"psi"] <= 1_000_000 * seconds
    # Without PSI require both a new allocation stall and sustained direct
    # scanning (256 pages/s). Ignore kswapd and historical boot totals.
    scanned = delta.pop(b"pgscan_direct")
    return scanned >= 256 * seconds and any(delta.values())


def _hint():
    # Check the booted SquashFS device, not a path on the writable data
    # partition. A nested mount or symlink must not target a user file.
    device = os.stat("/").st_dev
    number = f"{os.major(device)}:{os.minor(device)}"
    with (PROC/"self/mountinfo").open() as mounts:
        if not any(row.split()[2:5] == [number, "/", "/"] and " - squashfs " in row for row in mounts):
            return False
    sent = False
    for asset in ASSETS:
        try:
            fd = os.open(BASE/asset, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
            try:
                info = os.fstat(fd)
                if (info.st_uid == 0 and info.st_dev == device and stat.S_ISREG(info.st_mode)
                        and 0 < info.st_size <= 16 * 1024**2 and os.fstatvfs(fd).f_flag & os.ST_RDONLY):
                    os.posix_fadvise(fd, 0, info.st_size, os.POSIX_FADV_DONTNEED)
                    sent = True
            finally:
                os.close(fd)
        except OSError:
            continue
    return sent


class Memory:
    """Caller owns the boost lease. A true result means a hint, not a byte count."""

    def __init__(self):
        self.reset()

    def reset(self):
        self.previous = None
        self.done = self.sent = False

    def sample(self, now):
        if self.done:
            return self.sent
        try:
            before, self.previous = self.previous, None
            counters = _pressure()
            if counters is not None:
                self.previous = now, counters
                if before and _busy(before[1], counters, now - before[0]):
                    self.done = True
                    self.sent = _hint()
        except (AttributeError, KeyError, OSError, ValueError):
            pass  # Absent PSI, incomplete readings or unsupported advice.
        return self.sent
