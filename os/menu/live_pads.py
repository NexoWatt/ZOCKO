"""Session-local Linux joypads. Keep ports stable while physical devices change.

Run as the kiosk user. No grabs, keyboard hooks, raw HID access or saved events.
Discovery and controller I/O have separate threads so sysfs scans and the
player file lock cannot delay the next stick or button report.
"""
import contextlib
import fcntl
import os
from pathlib import Path
import selectors
import socket
import stat
import struct
import threading
import time

import emulator_pads as ep
import player_slots
from pad_translation import Translator
from virtual_pad import EVENT, Virtual, neutral

ERRORS = (OSError, ValueError, struct.error)
_LOCK = threading.Lock()


def _identity(st):
    if not stat.S_ISCHR(st.st_mode):
        raise ValueError("Not a controller")
    return st.st_dev, st.st_ino, st.st_rdev


class Reader:
    def __init__(self, row, identity, system, output):
        self.identity = identity
        self.output = output
        path = Path(row['path'])
        self.fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
        try:
            if (_identity(os.fstat(self.fd)) != identity[-1]
                    or ('event_input' in row and not player_slots.same_input(row))):
                raise ValueError("Controller reconnected")
            # Validate the opened fd independently. Never read EVIOCGKEY on
            # a keyboard (even when an event number was reused mid-scan).
            pad = ep._read(self.fd, path)
            if (not pad or any(pad[k] != row[k] for k in ('bus','vendor','product'))
                    or not player_slots.gamepad(sum(1 << k for k in pad['keys']),
                                                sum(1 << a for a in pad['axes']))):
                raise ValueError("Not a gamepad")
            self.mapper = Translator(pad, system)
            self.sync()
        except BaseException:
            os.close(self.fd)
            raise

    def sync(self):
        bits = int.from_bytes(fcntl.ioctl(self.fd, 0x80604518, bytes(96)), 'little')
        self.down = {k for k in self.mapper.keys if bits & 1 << k}
        self.values = {a: struct.unpack_from('i', fcntl.ioctl(self.fd, 0x80184540+a, bytes(24)))[0]
                       for a in self.mapper.axes}
        self.dropped = False
        self.dirty = False
        self.output.send(self.mapper.frame(self.down, self.values))

    def read(self):
        try:
            data = os.read(self.fd, EVENT.size * 64)
        except BlockingIOError:
            return
        if not data:
            raise OSError("Disconnected")
        for _, _, kind, key, value in EVENT.iter_unpack(data):
            if kind == 0:
                if key == 3:  # SYN_DROPPED. Resync at the next complete report.
                    self.dropped = True
                    self.output.send(neutral())
                elif key == 0:
                    if self.dropped:
                        self.sync()
                    elif self.dirty:
                        self.output.send(self.mapper.frame(self.down, self.values))
                        self.dirty = False
            elif not self.dropped:
                if kind == 1 and key in self.mapper.keys and value != 2:
                    if value:
                        self.down.add(key)
                    else:
                        self.down.discard(key)
                    self.dirty = True
                elif kind == 3 and key in self.mapper.axes:
                    self.values[key] = value
                    self.dirty = True

    def close(self):
        os.close(self.fd)
        with contextlib.suppress(OSError):
            self.output.send(neutral())


class Router:
    def __init__(self, system, outputs):
        self.system = system
        self.outputs = outputs
        self.readers = {}
        self.stop = threading.Event()
        self.retry = threading.Event()
        self.pending = {}
        self.threads = []

    def scan(self):
        rows = {}
        for row in player_slots.snapshot(refresh=True):
            slot = row['slot']
            if slot not in self.outputs or row['path'] in self.paths:
                continue
            try:
                identity = (row['id'], row['path'], row.get('event_input'), _identity(os.lstat(row['path'])))
            except ERRORS:
                continue
            rows[slot] = (identity, row)
        return rows

    def remove(self, slot):
        reader = self.readers.pop(slot)
        self.selector.unregister(reader.fd)
        reader.close()

    def update(self, rows):
        for slot, reader in list(self.readers.items()):
            if slot not in rows or rows[slot][0] != reader.identity:
                self.remove(slot)
        for slot, (identity, row) in rows.items():
            if slot in self.readers:
                continue
            reader = None
            try:
                reader = Reader(row, identity, self.system, self.outputs[slot])
                self.selector.register(reader.fd, selectors.EVENT_READ, slot)
                self.readers[slot] = reader
            except ERRORS:
                self.retry.set()
                if reader:
                    reader.close()

    def listen(self):
        while not self.stop.is_set():
            for event, _ in self.selector.select(.5):
                slot = event.data
                if slot is None:
                    self.receiver.recv(4096)
                    self.update(self.pending)
                    break  # Other keys may refer to a removed device.
                try:
                    self.readers[slot].read()
                except ERRORS:
                    self.remove(slot)
                    self.retry.set()

    def signal(self):
        with contextlib.suppress(BlockingIOError):
            self.sender.send(b'!')

    def discover(self):
        previous = None
        verify_at = 0
        settling = False
        while not self.stop.wait(.35):
            now = time.monotonic()
            try:
                current = player_slots.generation()
            except ERRORS:
                current = None
            changed = previous != current
            # Retain the hotplug interval. Avoid walking every input device,
            # taking the seat lock and waking the I/O thread for a quiet bus.
            if (current is not None and not changed and not settling
                    and not self.retry.is_set() and now < verify_at):
                continue
            self.retry.clear()
            try:
                self.pending = self.scan()
                self.signal()
            except ERRORS:
                self.retry.set()
                continue
            # udev access may arrive one tick after the event node. Also
            # recheck periodically for missed changes or delayed permissions.
            settling = changed
            previous = current
            verify_at = now + 3

    def start(self):
        self.paths = {out.path for out in self.outputs.values()}
        # A transient failure enumerating physical pads at login must not
        # discard the four working virtual ports for the entire game.
        with contextlib.suppress(*ERRORS):
            self.pending = self.scan()
        self.update(self.pending)
        for task in (self.listen, self.discover):
            thread = threading.Thread(target=task, name="zocko-pad-"+task.__name__, daemon=True)
            thread.start()
            self.threads.append(thread)

    def close(self):
        self.stop.set()
        self.signal()
        for thread in self.threads:
            thread.join()
        for slot in list(self.readers):
            self.remove(slot)


def connect(stack, system):
    """Acquire one set of four ports until the launcher's ExitStack closes."""
    if not _LOCK.acquire(blocking=False):
        raise OSError("Emulator controllers already active")
    stack.callback(_LOCK.release)
    outputs = {}
    for slot in range(1, 5):
        out = Virtual(slot=slot)
        stack.callback(out.close)
        outputs[slot] = out
    # Wait for the udev database, not just devtmpfs, before deriving indices.
    deadline = time.monotonic() + 1.5
    while True:
        paths = ep._udev_paths()
        if all(out.path in paths for out in outputs.values()):
            break
        if time.monotonic() >= deadline:
            raise OSError("Controller registration timed out")
        time.sleep(.025)
    pads = []
    for slot, out in outputs.items():
        path = Path(out.path)
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
        try:
            pad = ep._read(fd, path)
        finally:
            os.close(fd)
        if (not pad or pad['name'] != f'ZOCKO Player {slot}'
                or pad['version'] != 0x5a00 + slot or paths.index(out.path) >= 16):
            raise ValueError("Missing player port")
        pads.append(dict(pad, slot=slot, index=paths.index(out.path), kind='gamepad', live=True))
    router = Router(system, outputs)
    router.selector = stack.enter_context(selectors.DefaultSelector())
    router.sender, router.receiver = [stack.enter_context(sock) for sock in socket.socketpair()]
    router.sender.setblocking(False)
    router.selector.register(router.receiver, selectors.EVENT_READ, None)
    stack.callback(router.close)
    router.start()
    return pads
