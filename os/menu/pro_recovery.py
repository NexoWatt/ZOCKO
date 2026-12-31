"""Retry one failed Switch Pro or DS4 driver probe without detaching devices.

Runs inside the existing OS service. The UI cannot submit identifiers or
paths. Only the kernel's own Bluetooth HID entries are considered.
"""
from pathlib import Path
import re
import time

BUS = Path('/sys/bus/hid')
PAD = re.compile(r'0005:(057E:2009|054C:05C4|054C:09CC)\.[0-9A-F]{4,8}')
ADDRESS = re.compile(r'(?:[a-fA-F0-9]{2}:){5}[a-fA-F0-9]{2}')


def _duplicate(node, peer):
    # A DS4 can expose its Bluetooth address over USB too. Leave a
    # duplicate peer alone, including during a cable handover.
    address = peer.replace(':', '')
    for other in node.parent.iterdir():
        if other == node or not other.name.startswith(('0003:', '0005:')):
            continue
        for line in (other / 'uevent').read_text(errors='replace').splitlines():
            if line.startswith('HID_UNIQ='):
                other_id = line[9:].strip().upper().replace(':', '').replace('-', '')
                if other_id == address:
                    return True
    return False


def _candidate(node):
    match = PAD.fullmatch(node.name)
    if not match:
        return None
    try:
        # A driver symlink (even dangling) or any partial interface can
        # mean the kernel is still probing. Avoid races with that work.
        if any(p.name in ('driver', 'input', 'hidraw', 'leds', 'power_supply')
               for p in node.iterdir()):
            return None
        vendor, product = match[1].split(':')
        events = (node / 'uevent').read_text(errors='replace').splitlines()
        ids = [line for line in events if line.startswith('HID_ID=')]
        peers = [line[9:].upper() for line in events if line.startswith('HID_UNIQ=')]
        if (ids != [f'HID_ID=0005:0000{vendor}:0000{product}']
                or any(line.startswith('DRIVER=') for line in events)
                or len(peers) != 1 or not ADDRESS.fullmatch(peers[0])
                or peers[0] in ('00:00:00:00:00:00', 'FF:FF:FF:FF:FF:FF')):
            return None
        if vendor == '054C' and _duplicate(node, peers[0]):
            return None
        return node.stat().st_ino, peers[0]
    except OSError:
        return None


def stalled(node):
    return _candidate(node) is not None


def tick(seen, now):
    nodes = {p for p in (BUS / 'devices').iterdir() if PAD.fullmatch(p.name)}
    for node in set(seen) - nodes:
        del seen[node]
    for node in nodes:
        if node in seen and seen[node] is None:
            continue
        candidate = _candidate(node)
        if candidate is None:
            seen.pop(node, None)
            continue
        if node not in seen or seen[node][0] != candidate:
            seen[node] = candidate, now + 10
        _, due = seen[node]
        if now < due:
            continue
        seen[node] = None  # one attempt per attachment, including on failure
        # drivers_probe only attaches unbound devices. A racing successful
        # probe remains untouched. Never write bind, unbind or driver_override.
        try:
            if _candidate(node) == candidate:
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
