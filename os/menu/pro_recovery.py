"""Retry one failed Switch Pro driver probe, never detach a bound device.

Runs inside the existing OS service. The UI cannot submit identifiers or
paths. Only the kernel's own Bluetooth HID entries are considered.
"""
import os
from pathlib import Path
import re
import time

BUS = Path('/sys/bus/hid')
PRO = re.compile(r'0005:057E:2009\.[0-9A-F]{4,8}')


def stalled(node):
    if not PRO.fullmatch(node.name):
        return False
    try:
        # A device may be enumerated before its first probe has completed.
        # Leave active evdev, hidraw, and any already claimed interfaces alone.
        if (os.path.lexists(node / 'driver') or any(node.glob('input/input*'))
                or any(node.glob('hidraw/hidraw*'))):
            return False
        events = (node / 'uevent').read_text(errors='replace').splitlines()
        return ('HID_ID=0005:0000057E:00002009' in events
                and any(re.fullmatch(r'HID_UNIQ=(?:[a-fA-F0-9]{2}:){5}[a-fA-F0-9]{2}', line)
                        for line in events))
    except OSError:
        return False


def tick(seen, now):
    nodes = set((BUS / 'devices').glob('0005:057E:2009.*'))
    for node in set(seen) - nodes:
        del seen[node]
    for node in nodes:
        if node in seen and seen[node] is None:
            continue
        if not stalled(node):
            seen.pop(node, None)
            continue
        due = seen.setdefault(node, now + 10)
        if now < due:
            continue
        seen[node] = None  # one attempt per attachment, including on failure
        # drivers_probe only attaches unbound devices. A racing successful
        # probe remains untouched. Never write bind, unbind or driver_override.
        try:
            if stalled(node):
                (BUS / 'drivers_probe').write_text(node.name)
        except OSError:
            pass


def watch():
    seen = {}
    while True:
        time.sleep(2)
        try:
            tick(seen, time.monotonic())
        except OSError:
            continue
