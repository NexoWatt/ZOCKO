"""Short, opt-in measurement of changed stick reports on the main gamepad."""
import ctypes
import fcntl
import os
from pathlib import Path
import re
import select
import stat
import statistics
import struct
import threading
import time

import player_slots


_LOCK = threading.Lock()
_SECONDS = 3
_LEFT = (0, 1)  # ABS_X, ABS_Y
_RIGHT = (3, 4)  # ABS_RX, ABS_RY. Never guess based on ABS_Z/RZ (often triggers).
_EVENT = struct.Struct("llHHi")  # Linux input_event on the two 64-bit OS builds.
_UNCLEAR = "Rechter Stick nicht eindeutig erkannt. Prüfe den Controller-Modus."
_CHANGED = "Controller gewechselt oder getrennt. Bitte erneut messen."


class _Unavailable(Exception):
    pass


def _master():
    return next((p for p in player_slots.snapshot(refresh=True) if p["master"]), None)


def _axis(fd, code):
    # EVIOCGABS reads the current value even if the pad sent no changes
    # after release. Accept centred signed and zero-based unsigned ranges.
    value, low, high, _, _, _ = struct.unpack("6i", fcntl.ioctl(fd, 0x80184540 + code, bytes(24)))
    if (high - low < 63 or not low <= value <= high
            or low != 0 and abs(low + high) > 1):
        raise _Unavailable(_UNCLEAR)
    return value, (low, high)


def _percent(value, limits):
    low, high = limits
    if not low <= value <= high:
        raise _Unavailable(_UNCLEAR)
    return (2 * value - low - high) * 100 / (high - low)


def _prepare(fd, pad, right=False):
    # Check the open descriptor after discovery. Reject keyboard, mouse,
    # touch and sensor nodes even if an event number was recycled.
    bus, vendor, product, _ = struct.unpack("4H", fcntl.ioctl(fd, 0x80084502, bytes(8)))
    keys = int.from_bytes(fcntl.ioctl(fd, 0x80604521, bytes(96)), "little")
    axes = int.from_bytes(fcntl.ioctl(fd, 0x80084523, bytes(8)), "little")
    if (bus, vendor, product) != (pad["bus"], pad["vendor"], pad["product"]) or not player_slots.gamepad(keys, axes):
        raise _Unavailable(_CHANGED)
    if axes & 3 != 3:
        raise _Unavailable("Spieler 1 hat keinen erkannten linken Stick.")
    mask = sum(1 << code for code in (_RIGHT if right else _LEFT))
    limits = {}
    if right:
        if axes & mask != mask:
            raise _Unavailable(_UNCLEAR)
        limits = {code: _axis(fd, code)[1] for code in _RIGHT}
    # EVIOCSCLOCKID and EVIOCSMASK apply to this reader only. No grab.
    fcntl.ioctl(fd, 0x400445a0, struct.pack("i", time.CLOCK_MONOTONIC))
    for kind in (1, 4):  # EV_KEY, EV_MSC
        fcntl.ioctl(fd, 0x40104593, struct.pack("IIQ", kind, 0, 0))
    xy = ctypes.c_uint64(mask)
    fcntl.ioctl(fd, 0x40104593, struct.pack("IIQ", 3, ctypes.sizeof(xy), ctypes.addressof(xy)))
    return limits


def _sample(fd, limits=None):
    poll = select.poll()
    poll.register(fd, select.POLLIN)
    start = time.monotonic_ns() // 1000
    end = start + _SECONDS * 1_000_000
    active = _SECONDS - 1 if limits else _SECONDS
    move_end = start + active * 1_000_000
    axes = _RIGHT if limits else _LEFT
    directions = set()
    reports = []
    moved = False
    while (left := end - time.monotonic_ns() // 1000) > 0:
        ready = poll.poll((left + 999) // 1000)
        if not ready:
            break
        if ready[0][1] != select.POLLIN:
            raise _Unavailable(_CHANGED)
        try:
            data = os.read(fd, _EVENT.size * 128)
        except BlockingIOError:
            continue
        if not data or len(data) % _EVENT.size:
            raise _Unavailable(_CHANGED)
        for seconds, us, kind, code, value in _EVENT.iter_unpack(data):
            stamp = seconds * 1_000_000 + us
            if kind == 3 and code in axes:
                if limits and start <= stamp < move_end:
                    pct = _percent(value, limits[code])
                    if abs(pct) >= 25:
                        directions.add((code, pct > 0))
                moved = True
            elif kind == 0 and code == 3:  # SYN_DROPPED
                # Changing the reader's clock can discard pre-test input.
                moved = False
                if stamp >= start:
                    raise _Unavailable("Der Messpuffer war voll. Bitte erneut messen.")
            elif kind == 0 and code == 0:  # One SYN_REPORT for both axes.
                if moved and start <= stamp < move_end:
                    if len(reports) >= 30_000 or (reports and stamp < reports[-1]):
                        raise _Unavailable("Die Messung ist unvollständig. Bitte erneut messen.")
                    reports.append(stamp)
                moved = False
    rest = {}
    too_short = len(reports) < 15 or reports[-1] - reports[0] < 1_000_000
    if limits:
        if len(directions) != 4 or too_short:
            raise _Unavailable("Zu wenig Bewegung. Kreise nur den rechten Stick zwei Sekunden lang weit in alle Richtungen.")
        for code, key in zip(_RIGHT, ("restX", "restY")):
            value, current = _axis(fd, code)
            if current != limits[code]:
                raise _Unavailable(_UNCLEAR)
            rest[key] = round(_percent(value, current), 1) or 0  # Avoid displaying −0 %.
    elif too_short:
        raise _Unavailable("Zu wenig Bewegung. Kreise den linken Stick von Spieler 1 drei Sekunden lang.")
    gaps = [b - a for a, b in zip(reports, reports[1:])]
    return dict(rate=round(len(reports) / active), medianMs=round(statistics.median(gaps) / 1000, 2),
                maxMs=round(max(gaps) / 1000, 2), **rest)


def _usb_interval(source, pad):
    """Linux reports the interrupt endpoint interval in ms or us, not the
    raw bInterval code (whose interpretation varies with USB speed).
    Never use a hub, sibling interface or a different device as a proxy.
    """
    if pad["bus"] != 3:
        return
    try:
        interface = next((p for p in source.parents if re.fullmatch(r"[0-9]+-[0-9.]+:[0-9]+\.[0-9]+", p.name)), None)
        if interface is None or interface.parent.name != interface.name.split(":")[0]:
            return
        device = interface.parent
        if (int((device / "idVendor").read_text(), 16) != pad["vendor"] or
                int((device / "idProduct").read_text(), 16) != pad["product"]):
            return
        endpoints = [p for p in interface.glob("ep_8[1-9a-fA-F]")
                     if (p / "type").read_text().strip() == "Interrupt"]
        if len(endpoints) != 1:
            return
        value = (endpoints[0] / "interval").read_text().strip()
        match = re.fullmatch(r"([1-9][0-9]{0,6})(ms|us)", value)
        if match:
            ms = int(match[1]) / (1000 if match[2] == "us" else 1)
            if 0.125 <= ms <= 4096:
                return ms
    except (OSError, ValueError):
        pass  # Optional USB descriptor, independent from measured events.


def measure(right=False):
    """Run inside the existing request thread. No reader survives the test."""
    if not _LOCK.acquire(blocking=False):
        return dict(ok=False, error="Eine Stickmessung läuft bereits.")
    try:
        pad = _master()
        if not pad:
            raise _Unavailable("Verbinde zuerst einen Controller für Spieler 1.")
        if not re.fullmatch(r"/dev/input/event[0-9]+", pad["path"]):
            raise _Unavailable(_CHANGED)
        path = Path(pad["path"])
        node = path.lstat()
        if not stat.S_ISCHR(node.st_mode):
            raise _Unavailable(_CHANGED)
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
        try:
            if not os.path.samestat(node, os.fstat(fd)):
                raise _Unavailable(_CHANGED)
            limits = _prepare(fd, pad, right)
            source = (player_slots.SYS / path.name).resolve(strict=True)
            result = _sample(fd, limits)
            if not os.path.samestat(node, path.lstat()) or _master() != pad:
                raise _Unavailable(_CHANGED)
        finally:
            os.close(fd)
        # A uinput pad can claim BUS_USB. Bluetooth HID devices can sit
        # under virtual/misc/uhid, so don't exclude all virtual nodes.
        virtual = source.is_relative_to(Path("/sys/devices/virtual/input"))
        link = "Virtuell" if virtual else {3: "USB", 5: "Bluetooth"}.get(pad["bus"], "Linux")
        if link == "USB" and (interval := _usb_interval(source, pad)) is not None:
            result["usbIntervalMs"] = interval
        return dict(ok=True, link=link, **result)
    except _Unavailable as exc:
        return dict(ok=False, error=str(exc))
    except (OSError, ValueError, RuntimeError, struct.error):
        return dict(ok=False, error="Stickmessung nicht verfügbar. Prüfe den Controller und versuche es erneut.")
    finally:
        _LOCK.release()
