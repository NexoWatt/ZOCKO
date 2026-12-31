"""Three low-priority CPU workers for an explicitly selected Pi 5 combined test."""
import math
import os
import select
import signal
import subprocess
import sys
import time


LIMIT = 360  # seconds, including startup and the last GPU rotation
HEARTBEAT = 10  # abort if sensor checks stop


class LoadError(RuntimeError):
    pass


def _worker(parent):
    # No inherited benchmark locks. A closed input pipe or a reparented
    # process also ends the load if the supervisor dies without cleanup.
    signal.signal(signal.SIGALRM, signal.SIG_DFL)
    signal.alarm(LIMIT)
    os.nice(10)
    if os.read(0, 1) != b"+" or os.getppid() != parent:
        return 1
    os.write(1, b"+")
    expires = time.monotonic() + HEARTBEAT
    while os.getppid() == parent:
        if time.monotonic() >= expires:
            return 2
        if select.select([0], [], [], 0)[0]:
            if not os.read(0, 4096):
                break
            expires = time.monotonic() + HEARTBEAT
        # Small bounded blocks, no disk traffic or large memory allocations.
        for n in range(1, 8193):
            math.sqrt(n)
    return 0


class LoadWorkers:
    def __init__(self):
        self._children = []

    def __enter__(self):
        if self._children:
            raise LoadError("CPU-Last läuft bereits.")
        self._deadline = time.monotonic() + LIMIT
        try:
            for _ in range(3):
                proc = subprocess.Popen([sys.executable, "-IBS", __file__, str(os.getpid())],
                                        stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                        stderr=subprocess.DEVNULL, bufsize=0)
                self._children.append(proc)
                proc.stdin.write(b"+")
                if not select.select([proc.stdout], [], [], 3)[0] or proc.stdout.read(1) != b"+":
                    raise LoadError("CPU-Last konnte nicht gestartet werden.")
                os.set_blocking(proc.stdin.fileno(), False)
            self.check()
            return self
        except BaseException as exc:
            self._stop()
            if isinstance(exc, OSError):
                raise LoadError("CPU-Last konnte nicht gestartet werden.") from exc
            raise

    def check(self):
        """Call on each sensor pass, at least once every HEARTBEAT seconds."""
        if self._children and time.monotonic() >= self._deadline:
            raise LoadError("Zeitlimit der CPU-Last erreicht.")
        if len(self._children) != 3 or any(p.poll() is not None for p in self._children):
            raise LoadError("CPU-Last unerwartet beendet.")
        try:
            for proc in self._children:
                if proc.stdin.write(b"+") != 1:
                    raise LoadError("CPU-Last antwortet nicht.")
        except OSError as exc:
            raise LoadError("CPU-Last unerwartet beendet.") from exc

    def _stop(self):
        for proc in self._children:
            proc.stdin.close()
        for proc in self._children:
            with proc:
                try:
                    proc.wait(timeout=0.5)
                except subprocess.TimeoutExpired:
                    proc.kill()
        self._children.clear()

    def __exit__(self, *exc):
        self._stop()


if __name__ == "__main__":
    parent = os.getppid()
    if len(sys.argv) != 2 or sys.argv[1] != str(parent):
        sys.exit(1)
    sys.exit(_worker(parent))
