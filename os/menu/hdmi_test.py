"""PC HDMI default and optional Pi 5 and PC trials in the unprivileged X11 launcher.

The launcher and X server share a session lifetime. Never save a mode to disk
or accept an output, mode, frequency or command from the web client.
"""
from dataclasses import dataclass
import hashlib
import math
import os
import re
import secrets
import subprocess as sp
import threading
import time

import boost


_TRIAL_SECONDS = 12  # leave time to inspect and restore within 15 seconds
_PRESETS = {"1080p": (1920, 1080), "720p": (1280, 720)}
_lock = threading.Lock()
_trial = None
_FAILED = (OSError, sp.SubprocessError)
_ERROR = "Bildausgabe konnte nicht sicher umgestellt werden. HDMI-Verbindung prüfen."


@dataclass(frozen=True)
class Screen:
    connector: str
    monitor: bytes
    current: str
    modes: dict


@dataclass
class Trial:
    before: Screen
    target: Screen
    token: str
    deadline: float
    timer: threading.Timer
    kept: bool = False
    prior: "Trial | None" = None


def _parse(text):
    """Match the actual mode XID and timings, including interlace and transforms."""
    parts = re.split(r"(?m)^(?=\S)", text.strip("\n"))
    outputs = [part for part in parts if part and not part.startswith("Screen ")]
    connected = [part for part in outputs if not re.match(r"^\S+ disconnected \(", part)]
    if len(connected) != 1:
        return None
    data = connected[0]
    head = re.fullmatch(
        r"(HDMI-(?:A-)?[1-9]\d?) connected (?:primary )?(\d{3,4})x(\d{3,4})\+0\+0 "
        r"\((0x[0-9a-f]{1,8})\) normal \([^)]*\) \d+mm x \d+mm", data.splitlines()[0])
    if not head or text.count("Screen ") != 1:
        return None
    connector, width, height, current = head.groups()
    if not re.search(rf"^Screen 0: .* current {width} x {height}, maximum ", text):
        return None
    matrix = re.search(r"(?m)^\s*Transform: ([^\n]+\n[^\n]+\n[^\n]+)", data)
    if not matrix or matrix[1].split() != ["1.000000" if i % 4 == 0 else "0.000000" for i in range(9)]:
        return None
    # Compare the same physical monitor on every change, including rollback.
    # No EDID or monitor identifiers are returned to the browser or persisted.
    edid = re.search(r"(?m)^[ \t]+EDID:[ \t]*\n((?:[ \t]+[a-f0-9]{32}\n){8,})", data)
    if not edid:
        return None
    raw = bytes.fromhex(edid[1])
    if not raw.startswith(bytes.fromhex("00ffffffffffff00")) or sum(raw[:128]) % 256:
        return None

    modes = {}
    marked = []
    for mode in re.finditer(
            r"(?m)^  (\d{3,4})x(\d{3,4}) \((0x[0-9a-f]{1,8})\) +[\d.]+MHz([^\n]*)\n"
            r" +h: width +(\d+) [^\n]+\n +v: height +(\d+) [^\n]+ clock +(\d+\.\d{2})Hz$", data):
        w, h, xid, flags, actual_w, actual_h, rate = mode.groups()
        if (w, h) != (actual_w, actual_h) or xid in modes or int(xid, 16) == 0:
            return None
        if "Interlace" in flags or "DoubleScan" in flags:
            continue
        if "*current" in flags:
            marked.append(xid)
        modes[xid] = (int(w), int(h), float(rate))
    if (marked != [current] or data.count("*current") != 1 or
            modes[current][:2] != (int(width), int(height))):
        return None
    return Screen(connector, hashlib.sha256(raw).digest(), current, modes)


def _target(screen, preset="1080p", *, allow_pc_upgrade=False):
    if not screen or preset not in _PRESETS:
        return None
    w, h, hz = screen.modes[screen.current]
    width, height = _PRESETS[preset]
    upgrade = allow_pc_upgrade and preset == "1080p" and (w, h) == (1280, 720)
    if not 23 <= hz <= 60 or (hz >= 59.94 and w <= width and h <= height and not upgrade):
        return None
    # Prefer exactly 60.00. Do not trade a higher refresh rate for a lower one.
    for rate in (60.0, 59.94):
        matches = [xid for xid, mode in screen.modes.items() if mode == (width, height, rate)]
        if len(matches) > 1:
            return None
        if matches and rate >= hz:
            return Screen(screen.connector, screen.monitor, matches[0], screen.modes)
    return None


def _run(*args):
    return sp.run(("/usr/bin/xrandr", *args), check=True, timeout=1,
                  stdin=sp.DEVNULL, stdout=sp.PIPE, stderr=sp.DEVNULL,
                  env=dict(os.environ, LC_ALL="C")).stdout.decode("ascii", "replace")


def _screen():
    return _parse(_run("--query", "--verbose"))


def _mode(screen, *flags):
    # A mode name and --rate may silently select a different refresh rate.
    _run(*flags, "--output", screen.connector, "--mode", screen.current)


def _label(screen):
    w, h, hz = screen.modes[screen.current]
    return f"{w} × {h} · {hz:g} Hz".replace(".", ",")


def _status(screen):
    if not screen:
        return dict(ok=True, state="unavailable")
    current = _trial.target if _trial else screen
    targets = {}
    if not _trial or _trial.kept:
        for preset in _PRESETS:
            # A confirmed 720p trial already has an exact restore path.
            target = _target(current, preset, allow_pc_upgrade=not _trial and os.uname().machine == "x86_64")
            if target:
                targets[preset] = target.modes[target.current][2]
    if not targets and not _trial:
        return dict(ok=True, state="unavailable")
    result = dict(ok=True, previous=_label(_trial.before if _trial else screen),
                  targets=targets, state="available")
    if _trial:
        result.update(id=_trial.token, target=_label(_trial.target), state="kept" if _trial.kept else "testing")
        if not _trial.kept:
            result["seconds"] = max(0, math.ceil(_trial.deadline - time.monotonic()))
    return result


def _restore():
    """Only restore the exact trial mode on the same display and mode list."""
    global _trial
    t = _trial
    now = _screen()
    if now == t.target:
        _mode(t.before)
        now = _screen()
    if now == t.target:
        raise OSError("Mode unchanged")
    t.timer.cancel()
    _trial = None
    if now != t.before:
        return dict(ok=False, error="Bildausgabe hat sich geändert. HDMI-Verbindung prüfen.")
    if t.prior:
        # A follow-up 720p test can return to a confirmed 1080p output.
        # Keep the original display recoverable, invalidating stale buttons.
        _trial = t.prior
        _trial.token = secrets.token_hex(12)
    return _status(now)


def _expire(token):
    with _lock:
        if _trial and _trial.token == token and not _trial.kept:
            # One retry on a transient X error. Never retry a topology change.
            for _ in range(2):
                try:
                    _restore()
                    return
                except _FAILED:
                    pass


def _start(before, target):
    global _trial
    _mode(target, "--dryrun")
    if _screen() != before:
        return dict(ok=False, error=_ERROR)
    token = secrets.token_hex(12)
    timer = threading.Timer(_TRIAL_SECONDS, _expire, (token,))
    timer.daemon = True
    timer.start()  # do not change modes if the watchdog cannot start
    _trial = Trial(before, target, token, time.monotonic() + _TRIAL_SECONDS, timer, prior=_trial)
    try:
        _mode(target)
        if _screen() == target:
            return _status(before)
    except _FAILED:
        pass
    # A failed command may still have changed the output. Check immediately,
    # leaving the timer armed if X11 is temporarily unresponsive.
    _restore()
    return dict(ok=False, error=_ERROR)


def _linked_screen():
    raw = _run("--query", "--verbose")
    screen = _parse(raw)
    if screen:
        output = next((part for part in re.split(r"(?m)^(?=\S)", raw)
                       if part.startswith(screen.connector + " connected ")), "")
        if re.search(r"(?m)^[ \t]*link-status: Good[ \t]*$", output):
            return screen
    return None


def pc_default():
    """Prefer Full HD on one verified PC TV before starting the browser.

    Never force a modeline, downclock a high-refresh display or stretch an
    ultrawide panel. The existing HDMI menu can restore the original mode.
    """
    if (os.uname().machine != "x86_64" or os.getuid() != 1000 or os.geteuid() != 1000
            or os.getenv("XDG_SESSION_TYPE") != "x11" or os.getenv("DISPLAY") != ":0"):
        return False
    try:
        with _lock:
            if _trial:
                return False
            before = _linked_screen()
            if not before:
                return False
            w, h, hz = before.modes[before.current]
            if (w, h) == (1920, 1080) and hz in (60.0, 59.94):
                return True
            if (w, h) not in ((1280, 720), (1920, 1080), (2560, 1440),
                              (3200, 1800), (3840, 2160), (7680, 4320)):
                return False
            target = _target(before, allow_pc_upgrade=True)
            if not target or not _start(before, target).get("ok"):
                return False
            # Check the active connector after the modeset. Keep the watchdog
            # armed for command failures, hotplug and failed link training.
            if _linked_screen() != target or time.monotonic() >= _trial.deadline:
                _restore()
                return False
            _trial.kept = True
            _trial.timer.cancel()
            return True
    except (*_FAILED, RuntimeError):
        return False


def request(data):
    global _trial
    invalid = dict(ok=False, error="Kein passender HDMI-Test aktiv.")
    if type(data) is not dict:
        return invalid
    status = data == {"action": "hdmi-status"}
    low = data == {"action": "hdmi-test", "confirm": "yes", "preset": "720p"}
    start = low or data == {"action": "hdmi-test", "confirm": "yes"}
    event = data.get("action")
    if not (status or start or (event in ("hdmi-keep", "hdmi-restore") and set(data) == {"action", "id"})):
        return invalid
    arch = os.uname().machine
    if (os.getuid() != 1000 or os.geteuid() != 1000 or
            os.getenv("XDG_SESSION_TYPE") != "x11" or os.getenv("DISPLAY") != ":0" or
            not (arch == "x86_64" or (arch == "aarch64" and boost.pi5()))):
        return _status(None) if status else invalid
    try:
        with _lock:
            if _trial and not (low and _trial.kept):
                if not _trial.kept and time.monotonic() >= _trial.deadline:
                    result = _restore()
                    return result if status else invalid
                if status:
                    # A different TV or an externally changed mode invalidates
                    # the old restore action. Do not write to the new display.
                    if _trial.kept and _screen() != _trial.target:
                        _trial = None
                        return _status(None)
                    return _status(_trial.before)
                if start or data.get("id") != _trial.token:
                    return invalid
                if event == "hdmi-restore":
                    return _restore()
                if _trial.kept or _screen() != _trial.target or time.monotonic() >= _trial.deadline:
                    return invalid
                _trial.kept = True
                _trial.timer.cancel()
                return _status(_trial.before)
            if not (status or start):
                return invalid
            before = _screen()
            if status:
                return _status(before)
            if _trial and before != _trial.target:
                _trial = None
                return invalid
            target = _target(before, "720p" if low else "1080p", allow_pc_upgrade=arch == "x86_64")
            return _start(before, target) if target else dict(ok=False, error=_ERROR)
    except (*_FAILED, RuntimeError):
        return dict(ok=False, error=_ERROR)
