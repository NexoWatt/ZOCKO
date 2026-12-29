"""Standard Linux uinput gamepads shared by the console and emulator sessions."""
import fcntl
import os
from pathlib import Path
import re
import struct
import time

EVENT = struct.Struct("llHHi")
BUTTONS = (304, 305, 307, 308, 310, 311, 314, 315, 316, 317, 318)
AXES = {0: (-32767, 32767), 1: (-32767, 32767), 3: (-32767, 32767), 4: (-32767, 32767),
        2: (0, 255), 5: (0, 255), 16: (-1, 1), 17: (-1, 1)}


def neutral():
    return set(), dict.fromkeys(AXES, 0)


class Virtual:
    def __init__(self, pro=None, *, slot=None):
        self.fd = os.open("/dev/uinput", os.O_WRONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
        self.previous = neutral()
        try:
            # Constants from linux/uinput.h, identical on x86_64 and aarch64.
            for kind in (1, 3):
                fcntl.ioctl(self.fd, 0x40045564, kind)  # UI_SET_EVBIT
            for key in BUTTONS:
                fcntl.ioctl(self.fd, 0x40045565, key)  # UI_SET_KEYBIT
            for code, (low, high) in AXES.items():
                axis = struct.pack("H2x6i", code, 0, low, high, 0, 0, 0)
                fcntl.ioctl(self.fd, 0x401c5504, axis)  # UI_ABS_SETUP
            label = b"ZOCKO Joy-Con"
            version = 0x0114
            if slot is not None:
                if pro is not None or slot not in range(1, 5):
                    raise ValueError("Invalid player")
                label = f"ZOCKO Player {slot}".encode()
                version = 0x5a00 + slot
                fcntl.ioctl(self.fd, 0x4008556c, f"zocko-player/input{slot}".encode() + b"\0")
            elif pro is not None:
                # UI_SET_PHYS. The generated pair is verified in player_slots.
                fcntl.ioctl(self.fd, 0x4008556c, f"zocko-pro/input{pro}".encode() + b"\0")
                label = f"ZOCKO Pro Controller {pro}".encode()
            setup = struct.pack("HHHH80sI", 3, 0x045e, 0x028e, version, label, 0)
            fcntl.ioctl(self.fd, 0x405c5503, setup)  # UI_DEV_SETUP
            fcntl.ioctl(self.fd, 0x5501)  # UI_DEV_CREATE
            name = fcntl.ioctl(self.fd, 0x8040552c, bytes(64)).split(b"\0")[0]
            if not re.fullmatch(rb"input\d+", name):
                raise OSError("Unexpected virtual input name")
            directory = Path("/sys/class/input") / name.decode()
            self.directory = directory
            for _ in range(40):
                self.path = next(("/dev/input/" + p.name for p in directory.glob("event[0-9]*")
                                  if os.access("/dev/input/" + p.name, os.R_OK)), None)
                if self.path:
                    break
                time.sleep(.025)
            else:
                raise OSError("Virtual controller was not made readable")
        except Exception:
            self.close()
            raise

    def send(self, state):
        old_keys, old_axes = self.previous
        keys, axes = state
        changes = [(1, k, int(k in keys)) for k in sorted(old_keys ^ keys)]
        changes += [(3, k, v) for k, v in axes.items() if old_axes[k] != v]
        if changes:
            changes.append((0, 0, 0))
            data = b"".join(EVENT.pack(0, 0, *event) for event in changes)
            if os.write(self.fd, data) != len(data):
                raise OSError("Short uinput write")
            self.previous = state

    def close(self):
        # Release held buttons and deflected axes in one report. Device
        # removal alone can release buttons before readers see stick reset.
        try:
            self.send(neutral())
        except OSError:
            pass
        finally:
            os.close(self.fd)
