"""One bounded page-cache hint during a verified Pi 5 cloud session."""
import os
from pathlib import Path
import re
import stat


PROC = Path("/proc")
BASE = Path("/usr/share/zocko")
# Once Chromium has loaded the self-contained launcher, normal Home/resume
# does not reread it. Neither the boot cue nor starter archive is streamed.
ASSETS = ("web/index.html", "intro/start.wav", "web/starter.zip")


def _pressure():
    fields = dict(re.findall(r"^(MemAvailable|MemTotal):\s+(\d{1,15}) kB$",
                             (PROC/"meminfo").read_text(), re.M))
    available, total = int(fields["MemAvailable"]), int(fields["MemTotal"])
    if not total or available > min(total // 8, 384 * 1024):
        return None
    with (PROC/"pressure/memory").open("rb") as stream:
        row = stream.readline(512).strip()
    match = re.fullmatch(rb"some avg10=\d+\.\d+ avg60=\d+\.\d+ avg300=\d+\.\d+ total=(\d{1,20})", row)
    if match and int(match[1]) < 1 << 64:
        return int(match[1])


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
            stalls = _pressure()
            if stalls is not None:
                self.previous = now, stalls
                if before:
                    # Two consecutive low-memory samples, with at least 2%
                    # fresh reclaim stalls. Ignore stale or reset PSI counters.
                    interval = (now - before[0]) * 1_000_000
                    delta = stalls - before[1]
                    if 2_000_000 <= interval <= 10_000_000 and interval / 50 <= delta <= interval:
                        self.done = True
                        self.sent = _hint()
        except (AttributeError, KeyError, OSError, ValueError):
            pass  # Absent PSI, incomplete readings or unsupported advice.
        return self.sent
