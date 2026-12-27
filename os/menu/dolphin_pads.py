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
        x, y = key(west) or key(306), key(308 if west == 307 else 307)
        l, r, lt, rt = (key(i) for i in (310, 311, 312, 313))
        select, start, r3 = key(314), key(315), key(318)
    elif 288 in buttons and 289 in buttons:
        # Legacy USB joysticks. There is no standard layout beyond this.
        a, b, x, y, l, r, lt, rt, select, start = (key(i) for i in range(288, 298))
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


def _install(path, content):
    if path.is_symlink():
        return False
    if path.exists():
        if not path.is_file() or path.stat().st_size > 65536:
            return False
        previous = path.read_bytes()
        if previous == content:
            return True
        if previous and previous != _render(previous.partition(_MARKER)[0]):
            return False
    elif not content:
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


def configure(system, pads, *, home=None):
    """Set up at most four ports. A manual profile or failed write wins."""
    if system not in ("gc", "gamecube", "wii"):
        return []
    home = Path(home) if home is not None else Path.home()
    base = home / ".config"
    config = base / "dolphin-emu"
    wii = system == "wii"
    if wii and (base / "zocko/real-wii-remote").is_file():
        return []
    if base.is_symlink() or config.is_symlink() or (home / ".dolphin-emu").exists():
        return []
    group = "Wiimote" if wii else "GCPad"
    lines, flags = [], []
    names = Counter()
    port = 0
    for pad in pads:
        name = pad["name"].strip(" \t")
        # Never put raw device data in command options, paths or expressions.
        if not name or not name.isprintable() or any(c in name for c in '[]=#;`"'):
            continue
        bindings = _bindings(pad, wii)
        if not bindings:
            continue
        port += 1
        lines.extend([f"[{group}{port}]", f"Device = evdev/{names[name]}/{name}"])
        names[name] += 1
        lines.extend(f"{control} = {expr}" for control, expr in bindings.items())
        flags.extend(["-C", f"Wiimote.Wiimote{port}.Source=1" if wii
                      else f"Dolphin.Core.SIDevice{port - 1}=6"])
        if port == 4:
            break

    content = _render("".join(line + "\n" for line in lines).encode())
    try:
        if _manual_device(config / "Dolphin.ini", wii):
            return []
        if _install(config / (group + "New.ini"), content):
            return flags
    except (OSError, configparser.Error, ValueError):
        # A full/read-only card must not prevent the original launch.
        pass
    return []
