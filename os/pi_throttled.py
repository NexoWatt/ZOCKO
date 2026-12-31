"""Read a single fixed Pi firmware status when the binary property is unavailable.

The mailbox layout follows raspberrypi/utils, vcgencmd/vcgencmd.c. Only the
benchmark sensor service calls this fallback. No shell, request parameters,
device writes, frequency changes or acknowledgement of historical warnings.
"""
import fcntl
import os
import re
import stat
import struct


_TAG = 0x30080  # GET_GENCMD_RESULT
_IOCTL = 0xC0086400  # _IOWR(100, 0, char *) on AArch64
_COMMAND = b"get_throttled"
_TEXT = 4096
_REQUEST = struct.pack("<6I", _TEXT + 28, 0, _TAG, _TEXT + 4, 0, 0) + _COMMAND.ljust(_TEXT + 4, b"\0")


def read() -> int | None:
    """Return all current and historical flags, or None for any uncertain reply."""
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
            packet = bytearray(_REQUEST)
            if fcntl.ioctl(fd, _IOCTL, packet, True) != 0:
                return None
        finally:
            os.close(fd)
    except OSError:
        return None
    if len(packet) != len(_REQUEST):
        return None
    size, code, tag, capacity, reply, status = struct.unpack_from("<6I", packet)
    if ((size, code, tag, capacity) != (len(_REQUEST), 0x80000000, _TAG, _TEXT + 4)
            or status or packet[-4:] != bytes(4) or not reply & 0x80000000):
        return None
    length = reply & 0x7fffffff
    value, end, tail = packet[24:-4].partition(b"\0")
    if not end or any(tail) or not len(value) + 4 <= length <= capacity:
        return None
    match = re.fullmatch(rb"throttled=0x([0-9a-fA-F]{1,8})\r?\n?", value)
    return int(match[1], 16) if match else None
