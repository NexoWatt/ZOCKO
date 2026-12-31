"""Read fixed Pi diagnostics when a binary property is unavailable.

The mailbox layout follows raspberrypi/utils, vcgencmd/vcgencmd.c.
Only for diagnostics and display. No shell, caller-supplied commands,
device writes, frequency changes or acknowledgement of historical warnings.
"""
import fcntl
import os
import re
import stat
import struct


_TAG = 0x30080  # GET_GENCMD_RESULT
_IOCTL = 0xC0086400  # _IOWR(100, 0, char *) on AArch64
_TEXT = 4096
_REQUESTS = {
    name: struct.pack("<6I", _TEXT + 28, 0, _TAG, _TEXT + 4, 0, 0) + cmd.ljust(_TEXT + 4, b"\0")
    for name, cmd in (("flags", b"get_throttled"), ("arm", b"measure_clock arm"),
                      ("v3d", b"measure_clock v3d"))
}


def _query(name: str) -> bytes | None:
    request = _REQUESTS[name]
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    try:
        try:
            fd = os.open("/dev/vcio_gencmd", flags)
        except FileNotFoundError:
            # Older Pi kernels only provide the general property device.
            fd = os.open("/dev/vcio", flags)
        try:
            if not stat.S_ISCHR(os.fstat(fd).st_mode):
                return None
            packet = bytearray(request)
            if fcntl.ioctl(fd, _IOCTL, packet, True) != 0:
                return None
        finally:
            os.close(fd)
    except OSError:
        return None
    if len(packet) != len(request):
        return None
    size, code, tag, capacity, reply, status = struct.unpack_from("<6I", packet)
    if ((size, code, tag, capacity) != (len(request), 0x80000000, _TAG, _TEXT + 4)
            or status or packet[-4:] != bytes(4) or not reply & 0x80000000):
        return None
    length = reply & 0x7fffffff
    value, end, tail = packet[24:-4].partition(b"\0")
    if not end or any(tail) or not len(value) + 4 <= length <= capacity:
        return None
    return value


def read() -> int | None:
    """Return all current and historical flags, or None for any uncertain reply."""
    match = re.fullmatch(rb"throttled=0x([0-9a-fA-F]{1,8})\r?\n?", _query("flags") or b"")
    return int(match[1], 16) if match else None


def _mhz(name: str, maximum: int) -> float | None:
    # Pi 5 firmware can print frequency(0) for both clocks. Identity comes
    # from the single fixed request, not the counter ID in parentheses.
    match = re.fullmatch(rb"frequency\([0-9]{1,3}\)=([1-9][0-9]{6,9})(?:\r?\n)?", _query(name) or b"")
    if match and int(match[1]) <= maximum:
        return round(int(match[1]) / 1e6, 1)
    return None


def arm_mhz() -> float | None:
    return _mhz("arm", 4_000_000_000)


def v3d_mhz() -> float | None:
    return _mhz("v3d", 2_000_000_000)
