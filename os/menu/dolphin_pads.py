"""One-shot setup for the native Dolphin in ZOCKO OS.

Dolphin 2606a reads mappings from GCPadNew/WiimoteNew.ini, independent
of the command-line layer. Use -C only to connect the ports for this run.
The evdev backend counts *all* advertised key codes and ABS codes in order,
and accepts "Button N" aliases even for keys that also have a name.
"""
from collections import Counter
import configparser
import hashlib
from pathlib import Path
import tempfile


def _bindings(pad, wii):
    buttons = {code: f"`Button {i}`" for i, code in enumerate(sorted(set(pad["keys"])))}
    axes = {code: i for i, code in enumerate(sorted(set(pad["axes"]))) if code < 40}
    if len(axes) < 2 and len(buttons) < 8:  # Dolphin evdevDevice::AddNode
        return {}

    def axis(code, sign, full=False):
        if code in axes:
            return f"`{'Full ' if full else ''}Axis {axes[code]}{sign}`"

    def directions(x, y):
        return axis(y, "-"), axis(y, "+"), axis(x, "-"), axis(x, "+")

    def bind(group, values):
        for direction, value in zip(("Up", "Down", "Left", "Right"), values):
            mapping[group + "/" + direction] = value

    key = buttons.get
    if 304 in buttons and 305 in buttons:
        a, b = key(304), key(305)
        # hid-playstation reports BTN_WEST for Square. xpad reports BTN_X
        # (alias of BTN_NORTH) for the corresponding physical button.
        west = pad.get("west", 307 if pad.get("vendor") == 0x045e else 308)
        if 306 in buttons and 308 not in buttons:
            west = 306
        x, y = key(west), key(308 if west == 307 else 307)
        l, r, lt, rt = (key(i) for i in (310, 311, 312, 313))
        select, start, r3 = key(314), key(315), key(318)
    elif 288 in buttons and 289 in buttons:
        # Legacy USB joysticks. There is no standard layout beyond this.
        a, b, x, y, l, r, lt, rt = (key(i) for i in range(288, 296))
        select, start = key(314) or key(296), key(315) or key(297)
        r3 = key(299)
    else:
        return {}

    left = directions(0, 1)
    right = directions(3, 4)
    if not any(right) and 2 in axes and 5 in axes:
        right = directions(2, 5)
    else:
        lt = axis(2, "+", full=True) or lt
        rt = axis(5, "+", full=True) or rt
    dpad = directions(16, 17)
    if not any(dpad):
        for codes in ((544, 545, 546, 547), (706, 707, 704, 705), (103, 108, 105, 106)):
            if all(code in buttons for code in codes):
                dpad = tuple(key(code) for code in codes)
                break
    mapping = {"Buttons/A": a, "Buttons/B": b}
    bind("D-Pad", dpad if any(dpad) else left)
    if wii:
        mapping.update({"Buttons/1": x, "Buttons/2": y, "Buttons/-": select,
                        "Buttons/+": start, "Buttons/Home": r3, "Extension": "Nunchuk",
                        "Nunchuk/Buttons/C": l, "Nunchuk/Buttons/Z": lt,
                        "Nunchuk/Stick/Dead Zone": "12"})
        bind("Nunchuk/Stick", left if any(left) else dpad)
        bind("IR", right)
        for direction in "XYZ":
            mapping["Shake/" + direction] = r or rt
    else:
        mapping.update({"Buttons/X": x, "Buttons/Y": y, "Buttons/Z": r or select,
                        "Buttons/Start": start, "Triggers/L": lt or l, "Triggers/R": rt or r,
                        "Triggers/L-Analog": lt, "Triggers/R-Analog": rt,
                        "Main Stick/Dead Zone": "12", "C-Stick/Dead Zone": "12"})
        bind("Main Stick", left if any(left) else dpad)
        bind("C-Stick", right)
    return {control: expr for control, expr in mapping.items() if expr}


# Dolphin rewrites its INIs and drops comments. Keep the checksum in a
# separate section and use Dolphin's own spacing/newlines. A hand edit
# (including a manual device selection) hands ownership back to the user.
_MARKER = b"[ZOCKO]\nAutoPads = "


def _render(body):
    if not body:
        return b""
    return body + _MARKER + hashlib.sha256(body).hexdigest().encode() + b"\n"


def _previous(path):
    """Distinguish a generated mapping from a user-edited controller profile."""
    if path.is_symlink():
        raise ValueError("Linked profile")
    if path.exists():
        if not path.is_file() or path.stat().st_size > 65536:
            raise ValueError("Unexpected profile")
        previous = path.read_bytes()
        if previous and previous != _render(previous.partition(_MARKER)[0]):
            raise ValueError("User-managed profile")
        return previous
    return None


def _install(path, content):
    previous = _previous(path)
    if previous == content:
        return True
    if previous is None and not content:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    handle = tempfile.NamedTemporaryFile(dir=path.parent, delete=False)
    temp = Path(handle.name)
    try:
        with handle:
            handle.write(content)
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)
    return True


def _manual_device(path, wii):
    """Keep hardware adapters and special peripherals selected in Dolphin."""
    if not path.exists():
        return False
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 262144:
        return True
    ini = configparser.ConfigParser(interpolation=None, delimiters=("=",), strict=False)
    with path.open(encoding="utf-8-sig") as file:
        ini.read_file(file)
    if wii:
        return ini.getboolean("BluetoothPassthrough", "Enabled", fallback=False)
    return any(ini.getint("Core", f"SIDevice{i}", fallback=0) not in (0, 6)
               for i in range(4))


def _ports(pads, wii):
    """Keep emulated port numbers independent of Dolphin's physical device IDs."""
    assigned = {}
    names = Counter()
    reserved = {p["slot"] for p in pads if type(p.get("slot")) is int}
    available = iter(i for i in range(1, 5) if i not in reserved)
    # The inventory is in player order. Dolphin counts identical names in
    # device order, including controllers waiting for a free seat.
    for _, pad in sorted(enumerate(pads), key=lambda item: item[1].get("index", item[0])):
        if pad.get("kind") == "wii":
            continue
        name = pad["name"].strip(" \t")
        # Never put raw device data in command options, paths or expressions.
        # An INI section must begin a line. Brackets in the value (e.g.
        # "USB [XInput] Gamepad") are part of Dolphin's exact device name.
        if not name or not name.isprintable() or any(c in name for c in '=#;`"'):
            continue
        device = f"evdev/{names[name]}/{name}"
        names[name] += 1
        if "slot" in pad:
            port = pad["slot"]
            if type(port) is not int or not 1 <= port <= 4 or port in assigned:
                continue
        else:
            port = None
        bindings = _bindings(pad, wii)
        if not bindings:
            continue
        if port is None:
            port = next(available, None)
        if port is not None:
            assigned[port] = device, bindings
    return assigned


def _profile(system, home):
    if system not in ("gc", "gamecube", "wii"):
        return None
    home = Path(home) if home is not None else Path.home()
    base = home / ".config"
    config = base / "dolphin-emu"
    wii = system == "wii"
    if wii and (base / "zocko/real-wii-remote").is_file():
        return None
    if base.is_symlink() or config.is_symlink() or (home / ".dolphin-emu").exists():
        return None
    if _manual_device(config / "Dolphin.ini", wii):
        return None
    group = "Wiimote" if wii else "GCPad"
    return config / (group + "New.ini")


def live_supported(argv, system):
    """Inspect the active profile before creating any virtual player ports."""
    if not argv or Path(argv[0]).name != "dolphin-emu":
        return False
    if any(arg.removeprefix("--config=").startswith(
            ("Dolphin.Core.SIDevice", "Wiimote.Wiimote", "Dolphin.BluetoothPassthrough."))
           for arg in argv[1:]):
        return False
    try:
        profile = _profile(system, None)
        if profile is None:
            return False
        _previous(profile)
        return True
    except (OSError, configparser.Error, ValueError):
        return False


def configure(system, pads, *, home=None):
    """Manual profiles take precedence. Never publish only some live ports."""
    pads = list(pads)
    live = any(p.get("live") for p in pads)
    try:
        profile = _profile(system, home)
        if profile is not None:
            if live:
                # The physical pad can be present at the same time as its
                # mirror. Dolphin selects by evdev name, not by player ID.
                from native_pads import live_ports
                outputs = live_ports(pads)
                names = {p["name"] for p in outputs}
                if any(not p.get("live") and p["name"].strip() in names for p in pads):
                    raise ValueError("Ambiguous live controller")
                pads = outputs
            flags = _configure(profile, pads, system == "wii", live)
            if flags or not live:
                return flags
    except (OSError, configparser.Error, ValueError) as error:
        if live:
            raise ValueError("Live Dolphin configuration unavailable") from error
    if live:
        raise ValueError("No managed Dolphin controller profile")
    return []


def _configure(profile, pads, wii, live):
    group = "Wiimote" if wii else "GCPad"
    lines, flags = [], []
    ports = _ports(pads, wii)
    if live and len(ports) != 4:
        raise ValueError("Incomplete live Dolphin mapping")
    # Dolphin defaults to an enabled first port. Disable holes only for an
    # explicit layout with actual assignments, after verifying file ownership.
    explicit = ports and any("slot" in pad for pad in pads)
    for port in range(1, 5):
        if port in ports:
            device, bindings = ports[port]
            lines.extend([f"[{group}{port}]", f"Device = {device}"])
            lines.extend(f"{control} = {expr}" for control, expr in bindings.items())
        elif not explicit:
            continue
        setting = f"Wiimote.Wiimote{port}.Source" if wii else f"Dolphin.Core.SIDevice{port - 1}"
        value = (1 if wii else 6) if port in ports else 0
        flags.extend(["-C", f"{setting}={value}"])

    content = _render("".join(line + "\n" for line in lines).encode())
    return flags if _install(profile, content) else []
