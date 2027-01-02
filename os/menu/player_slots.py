"""Shared OS player seats. Read capabilities, never key events or button state."""
from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import threading
import time


SYS = Path("/sys/class/input")
DEV = Path("/dev/input")
FILE = "player-slots.json"
ID = re.compile("[0-9a-f]{32}")
SEATS = 4
HISTORY = 32
WII_KEYS = {103, 105, 106, 108, 257, 258, 304, 305, 316}
# Letter rows, BTN_MOUSE through BTN_TASK and BTN_DIGI through BTN_TOOL_QUADTAP.
# A composite controller can expose these on separate keyboard/touchpad nodes.
_NONPAD_KEYS = sum(1 << k for k in (*range(16, 26), *range(30, 39), *range(44, 51),
                                    *range(272, 280), *range(320, 336)))
_MULTITOUCH = sum(1 << axis for axis in range(47, 62))
_lock = threading.Lock()
_cache = ()
_expires = 0.0
_cache_generation = None


def _text(path):
    try:
        return path.read_text(errors="replace").strip()
    except FileNotFoundError:
        return ""


def _bits(path):
    # Both OS builds are 64-bit. Sysfs prints the highest word first.
    result = 0
    for word in _text(path).split():
        result = (result << 64) | int(word, 16)
    return result


def nonpad(bits, axes):
    return bool(bits & _NONPAD_KEYS or axes & _MULTITOUCH)


def gamepad(bits, axes=0):
    """Include shortcut-only interfaces used by the independent recovery hold."""
    if nonpad(bits, axes):
        return False

    def has(code):
        return bool(bits & (1 << code))

    if any(all(map(has, group)) for group in ((304, 305, 307, 308), range(304, 308), range(288, 292))):
        return True
    legacy = has(288) and has(289)
    if (has(304) or legacy) and (all(map(has, (310, 311, 315))) or any(map(has, (316, 102, 172)))):
        return True
    # A two-button NES pad may have no guide, shoulders or Start. Require
    # an actual directional control in addition to the pair of game buttons.
    if not (legacy or (has(304) and has(305))):
        return False
    return (any(all(map(has, group)) for group in ((103, 108, 105, 106), range(544, 548), range(704, 708)))
            or axes & 3 == 3 or (axes >> 16) & 3 == 3)


def playable(bits, axes=0):
    """The same action pair required by the evdev game readers."""
    return ((bits >> 304 & 3 == 3 or bits >> 288 & 3 == 3) and gamepad(bits, axes))


def _address(serial):
    mac = re.sub("[:-]", "", serial.strip()).upper()
    if re.fullmatch("[0-9A-F]{12}", mac) and mac not in ("0" * 12, "F" * 12):
        return ":".join(mac[i:i+2] for i in range(0, 12, 2))
    return None


def _identity(device, bus, vendor, product, keys, name):
    # A DualShock can expose the same controller address on both transports.
    # Some HID drivers expose it only on the parent, including Wii hardware.
    serial, phys = _text(device / "uniq"), _text(device / "phys")
    hid_serial = ""
    if not serial or bus == 5:
        for line in _text(device / "device/uevent").splitlines():
            if line.startswith("HID_UNIQ="):
                hid_serial = line[9:]
            elif line.startswith("HID_PHYS=") and not phys:
                phys = line[9:]
    # Third-party pads can report a placeholder address from their own
    # firmware. For a Bluetooth link prefer the actual peer known by UHID.
    address = _address(hid_serial) or _address(serial)
    serial = address or serial or hid_serial
    if not serial and bus == 3:
        # Some USB drivers leave input/uniq empty. Only use the immediate
        # device's serial, never that of the hub or the host controller.
        for parent in device.resolve().parents[:4]:
            manufacturer = _text(parent / "idVendor")
            if manufacturer:
                if int(manufacturer, 16) == vendor and int(_text(parent / "idProduct"), 16) == product:
                    serial = _text(parent / "serial")
                break
    serial = serial.strip().lower()
    if re.fullmatch(r"(?:[a-f0-9]{2}[:-]){5}[a-f0-9]{2}", serial):
        serial = re.sub("[:-]", "", serial)
    if serial and serial not in ("unknown", "none") and set(serial) not in ({"0"}, {"f"}):
        token = ("serial", vendor, product, serial)
    else:
        # No serial: prefer a stable USB socket. Do not include eventN,
        # inputN or connection order in a recognizable pad's identity.
        token = ("port", bus, vendor, product, phys, keys, _bits(device / "capabilities/abs"), name)
    return hashlib.blake2s(json.dumps(token).encode(), digest_size=16).hexdigest(), _address(serial)


def _probe(node):
    path = DEV / node.name
    if not _readable(path):
        return
    device = node / "device"
    # eventN can disappear or be recycled during these separate sysfs reads.
    # A half-removed Pro bridge must never look like a new wired master.
    input_node = device.resolve(strict=True)
    bus, vendor, product = (int(_text(device / "id" / key), 16)
                            for key in ("bustype", "vendor", "product"))
    # Guide can appear on a separate node before the actual game controls.
    # Only playable USB nodes may take priority over a working Bluetooth
    # seat or replace its matching address. pad.py still discovers recovery
    # shortcuts independently of the seats.
    bits = _bits(device / "capabilities/key")
    axes = _bits(device / "capabilities/abs")
    if not playable(bits, axes):
        return
    kind = "gamepad"
    if vendor == 0x057e:
        if product == 0x2009 and bus in (3, 5):
            kind = "pro"
        if product in (0x2006, 0x2007):
            return  # nintendo.py owns these halves. Keep its virtual ZOCKO Joy-Con.
        if product in (0x0306, 0x0330):
            if bus not in (3, 5) or not all(bits & (1 << code) for code in WII_KEYS):
                return  # Nunchuk, Classic Controller and other extension nodes
            kind = "wii"
    name = "".join(c for c in _text(device / "name") if c.isprintable()).strip()[:80]
    key, address = _identity(device, bus, vendor, product, bits, name)
    # inputN increases at registration. eventN alone may be reused by a
    # later controller while an older one is still playing.
    index = re.fullmatch(r"input([0-9]+)", input_node.name)
    row = dict(id=key, path=str(path), name=name or "Controller", kind=kind,
               bus=bus, vendor=vendor, product=product, address=address,
               joined=int(index[1]) if index else int(node.name[5:]), event_input=input_node.name)
    if (bus == 5 and address and input_node.parent.name == "input"
            and input_node.parent.parent.name.startswith("0005:")):
        # A Bluetooth HID may publish more than one playable collection.
        # Keep distinct HID instances even if their firmware repeats a MAC.
        group = (input_node.parent.parent, key)
        row["_interface"] = group, (bits.bit_count() + axes.bit_count(), -row["joined"])
    if (bus, vendor, product) == (3, 0x045e, 0x028e):
        if name == "ZOCKO Joy-Con":
            row["wireless"] = True
        # Only a virtual input node can claim a Pro controller. Never take
        # a physical controller's identity or path from a peripheral name.
        if input_node.parent == SYS.parent.parent / "devices/virtual/input":
            # Fixed emulator outputs are never new players. In particular
            # they must not displace a Bluetooth source by reporting BUS_USB.
            if (re.fullmatch(r"ZOCKO Player [1-4]", name)
                    and _text(device / "phys") == "zocko-player/input" + name[-1]):
                return
            match = re.fullmatch(r"ZOCKO Pro Controller ([0-9]+)", name)
            if match and _text(device / "phys") == "zocko-pro/input" + match[1]:
                row["mirrors"] = int(match[1])
    if device.resolve(strict=True) != input_node or not _readable(path):
        return
    return row


def _readable(path):
    return stat.S_ISCHR(path.lstat().st_mode) and os.access(path, os.R_OK)


def same_input(row):
    """Recheck the exposed inputN after opening eventN, before reading state."""
    event = SYS / Path(row["path"]).name / "device"
    return event.resolve(strict=True).name == row["event_input"]


def _scan():
    seen, physical, proxies, interfaces = set(), [], {}, {}
    nodes = (p for p in SYS.glob("event[0-9]*") if re.fullmatch(r"event[0-9]+", p.name))
    for node in sorted(nodes, key=lambda p: int(p.name[5:])):
        try:
            pad = _probe(node)
        except (OSError, ValueError):
            continue  # unplug during discovery
        if not pad:
            continue
        if "mirrors" in pad:
            # A translator restart can leave its previous output visible
            # briefly. The newest inputN may have the lower event number.
            source = pad["mirrors"]
            if source not in proxies or pad["joined"] > proxies[source]["joined"]:
                proxies[source] = pad
        elif "_interface" in pad:
            group, rank = pad.pop("_interface")
            if group not in interfaces or rank > interfaces[group][0]:
                interfaces[group] = rank, pad
        else:
            physical.append(pad)
    physical.extend(pad for _, pad in interfaces.values())
    # Do not let a single pad occupy both a physical and a translated
    # seat. Preserve its identity even when the translator restarts.
    physical.sort(key=lambda p: p["joined"])
    wired = {(p["id"], p["address"]) for p in physical if p["bus"] == 3 and p["address"]}
    for pad in physical:
        if pad["bus"] == 5 and (pad["id"], pad["address"]) in wired:
            continue
        if pad["kind"] == "pro" and pad["joined"] in proxies:
            proxy = proxies[pad["joined"]]
            # Keep joined for physical ordering and LEDs. event_input tracks
            # the proxy actually read by the menu and the running game.
            pad.update(source=pad["path"], proxy=proxy["name"], wireless=pad["bus"] == 5,
                       event_input=proxy["event_input"],
                       path=proxy["path"], bus=proxy["bus"],
                       vendor=proxy["vendor"], product=proxy["product"])
        # Even two clones with no distinct serial or physical address must
        # remain playable. Only their relative discovery order is knowable.
        while pad["id"] in seen:
            pad["id"] = hashlib.blake2s(pad["id"].encode(), digest_size=16).hexdigest()
        seen.add(pad["id"])
        yield pad


def _config():
    base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "zocko"
    if not base.is_absolute() or ".." in base.parts:
        raise OSError("Invalid config directory")
    return base


def generation():
    """Cheap rescan hint only. The reader still verifies every new event fd."""
    # devtmpfs updates the parent on hotplug, including reuse of eventN.
    # Manual slot updates replace the file atomically, even across processes.
    devices = DEV.stat()
    try:
        seats = (_config() / FILE).lstat()
    except FileNotFoundError:
        seats = None
    return (devices.st_dev, devices.st_ino, devices.st_mtime_ns, devices.st_ctime_ns,
            (seats.st_ino, seats.st_mtime_ns) if seats else None)


@contextmanager
def _directory():
    base = _config()
    flags = os.O_DIRECTORY | os.O_RDONLY | os.O_NOFOLLOW
    fd = os.open("/", flags)
    try:
        for part in base.parts[1:]:
            try:
                child = os.open(part, flags, dir_fd=fd)
            except FileNotFoundError:
                try:
                    os.mkdir(part, mode=0o700, dir_fd=fd)
                except FileExistsError:
                    pass
                child = os.open(part, flags, dir_fd=fd)
            os.close(fd)
            fd = child
        # Lock the directory, not the file that the next atomic save replaces.
        # A stuck peer must not freeze the input loop.
        until = time.monotonic() + 0.08
        while True:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() >= until:
                    raise
                time.sleep(.003)
        yield fd
    finally:
        os.close(fd)


def _load(directory):
    empty = ([None] * SEATS, [], False)
    try:
        fd = os.open(FILE, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
    except FileNotFoundError:
        return empty
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_uid != os.getuid():
            raise OSError("Unsafe player settings")
        try:
            data = json.loads(stream.read(4096))
            seats, order = data["seats"], data["order"]
            assigned = [key for key in seats if key is not None]
            if (isinstance(seats, list) and len(seats) == SEATS and
                    isinstance(order, list) and len(order) <= HISTORY and
                    all(isinstance(key, str) and ID.fullmatch(key) for key in order) and
                    len(order) == len(set(order)) and len(assigned) == len(set(assigned))
                    and set(assigned) <= set(order)):
                return seats, order, data.get("manual") is True
        except (ValueError, KeyError, TypeError, RecursionError):
            pass
    return empty


def _save(directory, seats, order, manual):
    name = ".players-" + os.urandom(8).hex()
    fd = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=directory)
    try:
        with os.fdopen(fd, "w") as stream:
            json.dump(dict(seats=seats, order=order, manual=manual), stream)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(name, FILE, src_dir_fd=directory, dst_dir_fd=directory)
        os.fsync(directory)
    finally:
        try:
            os.unlink(name, dir_fd=directory)
        except FileNotFoundError:
            pass


def _resolve(pads, seats, order, choice, manual=False):
    """Use physical connection order within each group, with USB always first.

    Remember manual swaps separately from automatic discovery. An offline
    controller never reserves a place in front of a newly connected one.
    """
    connected = {pad["id"] for pad in pads}
    wired = {pad["id"] for pad in pads if pad.get("bus") == 3 and not pad.get("wireless")}
    for pad in pads:
        key = pad["id"]
        if key not in order:
            order.append(key)
            if not manual and None in seats:
                seats[seats.index(None)] = key

    # A formerly preferred USB pad joining mid-game must not evict an
    # already playing wired pad in automatic mode. _scan orders by inputN.
    online = [pad["id"] for pad in pads if pad["id"] in wired]
    online.extend(pad["id"] for pad in pads if pad["id"] not in wired)
    active = [None] * SEATS

    def allowed(key, index):
        return not wired or wired == connected or (key in wired) == (index < len(wired))

    if manual:
        preferred = [key for key in seats if key in connected]
        if all(key is None or (key in connected and allowed(key, index))
               for index, key in enumerate(seats)):
            active[:] = seats  # Preserve deliberately chosen vacant seats.
        else:
            # Move the radio group together when USB arrives or leaves.
            # Retain saved swaps without reserving holes for offline pads.
            online = sorted(preferred + [key for key in online if key not in preferred],
                            key=lambda key: key not in wired)
    for key in online:
        if None not in active:
            break
        if key not in active:
            active[active.index(None)] = key
    if connected and active[0] is None:
        first = next(key for key in order if key in connected and allowed(key, 0))
        active[active.index(first)] = None
        active[0] = first
    if choice:
        key, index = choice
        if key not in connected:
            raise ValueError("Dieser Controller ist nicht mehr verbunden.")
        if not allowed(key, index):
            raise ValueError("USB-Controller haben Vorrang.")
        if key in active:
            active[active.index(key)] = active[index]
        active[index] = key
        order.remove(key)
        order.insert(0 if index == 0 else len(order), key)
        if active[0] is None and len(connected) > 1:
            first = next(k for k in order if k in connected and allowed(k, 0))
            active[active.index(first)] = None
            active[0] = first
        seats[:] = active
        if active[0] is None:
            # The sole controller temporarily drives the menu. Preserve
            # its chosen seat for when a second controller comes online.
            active[0], active[index] = key, None
    for pad in pads:
        key = pad["id"]
        pad.update(preferred=seats.index(key) + 1 if key in seats else 0,
                   slot=active.index(key) + 1 if key in active else 0,
                   master=key == active[0])
    return sorted(pads, key=lambda pad: pad["slot"] or SEATS + 1)


def _update(choice=None, automatic=False):
    pads = list(_scan())
    if not pads and not choice and not automatic:
        return []
    try:
        with _directory() as directory:
            seats, order, manual = _load(directory)
            before = seats.copy(), order.copy(), manual
            if automatic:
                seats, order, manual = [None] * SEATS, [], False
            result = _resolve(pads, seats, order, choice, manual)
            manual = manual or bool(choice)
            for pad in result:
                pad["manual"] = manual
            # Bound on-disk history, retaining seats ahead of standby pads.
            if len(order) > HISTORY:
                online = {pad["id"] for pad in pads}
                # Evict offline entries first, then the newest surplus pad.
                # Avoid rotating a large stationary inventory on each scan.
                others = [key for key in order if key not in seats and key not in online]
                others += [key for key in reversed(order) if key not in seats and key in online]
                discard = set(others[:len(order) - HISTORY])
                order = [key for key in order if key not in discard]
            if before != (seats, order, manual):
                try:
                    _save(directory, seats, order, manual)
                except OSError:
                    if choice or automatic:
                        raise  # Never report success after a failed manual change.
            return result
    except OSError as exc:
        if choice or automatic:
            raise ValueError("Spielerplätze konnten nicht gespeichert werden.") from exc
        # A temporarily busy or unavailable directory must not transfer
        # master privileges to another controller simply due to event order.
        seats = [None] * SEATS
        for pad in _cache:
            if pad["slot"]:
                seats[pad["slot"] - 1] = pad["id"]
        result = _resolve(pads, seats, [pad["id"] for pad in _cache], None, True)
        for pad in result:
            pad["manual"] = any(old.get("manual") for old in _cache)
        return result


def _stamp():
    try:
        return generation()
    except OSError:
        return None  # Keep the ordinary rescan timeout if metadata is unavailable.


def _refresh(choice=None, automatic=False):
    global _cache, _expires, _cache_generation
    before = _stamp()
    _cache = _update(choice, automatic)
    _cache_generation = _stamp()
    # A radio controller can remove an event node and reconnect on a new
    # one *during* discovery. Never tag that old inventory with the new
    # generation. Ignore our own atomic history writes. Re-read exactly
    # once without reapplying a manual assignment or a reset.
    if before and _cache_generation and before[:-1] != _cache_generation[:-1]:
        _cache = _update()
        # Leave the pre-retry stamp intact. A further hotplug during the
        # second scan must invalidate the cache at the very next read.
    _expires = time.monotonic() + .3


def snapshot(refresh=False):
    """Return connected players in seat order, then standby devices (slot 0)."""
    with _lock:
        # A quick radio reconnect can reuse eventN inside the cache window.
        # Also notice an assignment saved by a different input process.
        if refresh or time.monotonic() >= _expires or _stamp() != _cache_generation:
            _refresh()
        return [pad.copy() for pad in _cache]


def assign(id, slot):
    """Reorder attached controllers. Moving to slot 1 selects the master."""
    if type(slot) is not int or not 1 <= slot <= SEATS or type(id) is not str or not ID.fullmatch(id):
        raise ValueError("Ungültiger Controller oder Spielerplatz.")
    with _lock:
        _refresh((id, slot - 1))
        return [pad.copy() for pad in _cache]


def automatic():
    """Clear only the player order. Preserve pairings and controller profiles."""
    with _lock:
        _refresh(automatic=True)
        return [pad.copy() for pad in _cache]


def by_path():
    return {pad["path"]: pad["slot"] for pad in snapshot()}


def browser_order(pads):
    """Best-effort rank for Chromium pads sharing the same vendor/product.

    Linux Chromium discovers joysticks via jsN. A keyboard disconnect can
    free a lower eventN without freeing a browser slot. Use the actual
    joystick sibling of the exposed input (including Pro proxies), never
    the hidden source. This does not change player assignment itself.
    """
    paths = sorted((p["path"] for p in pads), key=lambda path: int(Path(path).name[5:]))
    if len(paths) < 2:
        return paths
    joysticks = {}
    for pad in pads:
        path = pad["path"]
        event = SYS / Path(path).name / "device"
        try:
            device = event.resolve(strict=True)
            if "event_input" in pad and device.name != pad["event_input"]:
                continue
            if pad.get("proxy"):
                if _text(device / "name") != pad["proxy"]:
                    continue
            elif device.name != f"input{pad['joined']}":
                continue  # Unplugged or replaced since the player snapshot.
            node, = (p for p in device.iterdir() if re.fullmatch(r"js[0-9]+", p.name))
            if _readable(DEV / node.name) and event.samefile(device):
                joysticks[path] = int(node.name[2:])
        except (OSError, ValueError):
            continue
    # Keep the existing fallback position for evdev-only devices. Never
    # let an unrelated Wii remote prevent two identical pads from sorting.
    if len(set(joysticks.values())) != len(joysticks):
        return paths  # A js node was recycled mid-scan.
    ranked = iter(sorted(joysticks, key=joysticks.get))
    return [next(ranked) if path in joysticks else path for path in paths]


def master_path():
    return next((pad["path"] for pad in snapshot() if pad["master"]), None)
