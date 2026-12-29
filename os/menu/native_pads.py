"""ZOCKO OS launch defaults for Mednafen 1.32.1 and PPSSPPQt 1.19.3."""
import fcntl
import os
from pathlib import Path
import struct
import tempfile


def _psp_defaults():
    # SDLJoystick.cpp sends 193/192 for L1/R1, whereas Core/KeyMapDefaults.cpp
    # expects 194/195. Keep SDL discovery/hotplug and add the emitted codes.
    # KeyMap::LoadFromIni clears EVERY mapping omitted from [ControlMapping],
    # so include the full pad and the OS's German keyboard defaults (device 1).
    # Device 10 is SDL pad 0. Axis codes are 4000 + 2 * axis + (direction < 0).
    directory = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    path = directory / "ppsspp/PSP/SYSTEM/controls.ini"
    if path.exists():
        return
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, mode="w") as tmp:
        tmp.write("""[ControlMapping]
Up = 1-19,10-19
Down = 1-20,10-20
Left = 1-21,10-21
Right = 1-22,10-22
Circle = 1-52,10-190
Cross = 1-53,10-189
Square = 1-29,10-191
Triangle = 1-47,10-188
Start = 1-62,10-197
Select = 1-66,10-196
L = 1-45,10-193,10-194
R = 1-51,10-192,10-195
An.Up = 1-37,10-4003
An.Down = 1-39,10-4002
An.Left = 1-38,10-4001
An.Right = 1-40,10-4000
Analog limiter = 1-60
RapidFire = 1-59
Fast-forward = 1-61
Pause = 1-111,10-109,10-104,10-107
SpeedToggle = 1-68
Rewind = 1-67
""")
        tmp.flush()
        # Publish only if the user still has no controls.ini. Never replace
        # an existing file, including a profile created during this launch.
        os.link(tmp.name, path)


# Virtual control -> physical control and Mednafen's default keyboard scancode.
# Keep both MD devices available without switching games into six-button mode.
_MOVE = dict(up=("up", 26), down=("down", 22), left=("left", 4), right=("right", 7))
_THREE = dict(a=("west", 89), b=("south", 90), c=("east", 91), start=("start", 40))
_SIX = dict(_THREE, x=("lb", 92), y=("north", 93), z=("rb", 94))
_NEC = dict(i=("east", 91), ii=("south", 90), iii=("west", 89),
            iv=("lb", 92), v=("north", 93), vi=("rb", 94),
            run=("start", 40), select=("select", 43))
_LAYOUTS = {
    "md": (8, {"gamepad": _THREE, "gamepad6": dict(_SIX, mode=("select", 16))}),
    "ss": (12, {"gamepad": dict(_SIX, ls=("lt", 95), rs=("rt", 97))}),
    "sms": (2, {"gamepad": dict(fire1=("south", 90), fire2=("east", 91), pause=("start", 40))}),
    "gg": (1, {"gamepad": dict(button1=("south", 90), button2=("east", 91), start=("start", 40))}),
    "pce": (5, {"gamepad": dict(_NEC, mode_select=("l3", 16))}),
    "pcfx": (8, {"gamepad": dict(_NEC, mode1=("l3", 96), mode2=("r3", 97))}),
}


def live_ports(pads, count=4):
    """Select only the bridge outputs. A partial set must fall back as a unit."""
    outputs = {}
    for pad in pads:
        if not pad.get("live"):
            continue
        slot = pad.get("slot")
        if (type(slot) is not int or not 1 <= slot <= 4 or slot in outputs
                or pad.get("name") != f"ZOCKO Player {slot}"
                or (pad.get("bus"), pad.get("vendor"), pad.get("product"), pad.get("version"))
                != (3, 0x045e, 0x028e, 0x5a00 + slot)):
            raise ValueError("Invalid live controller")
        outputs[slot] = pad
    expected = range(1, min(4, count) + 1)
    if not all(slot in outputs for slot in expected):
        raise ValueError("Missing live controller")
    return [outputs[slot] for slot in expected]


def _joydev(pad):
    """Resolve the event node's sibling js node. Their numbers need not match."""
    device = Path("/sys/class/input") / Path(pad["path"]).name / "device"
    js = next(node for node in device.glob("js[0-9]*") if node.name[2:].isdigit())
    # linux/joystick.h JSIOCGAXES, JSIOCGBUTTONS, JSIOCGAXMAP, JSIOCGBTNMAP.
    # Query the real tables, including any jscal reordering, without grabbing.
    with (Path("/dev/input") / js.name).open("rb", buffering=0) as fd:
        na = fcntl.ioctl(fd, 0x80016A11, bytes(1))[0]
        nb = fcntl.ioctl(fd, 0x80016A12, bytes(1))[0]
        axes = fcntl.ioctl(fd, 0x80406A32, bytes(64))[:na]
        keys = struct.unpack_from(f"={nb}H", fcntl.ioctl(fd, 0x84006A34, bytes(1024)))
    return int(js.name[2:]), axes, keys


def _controls(pad, axes, keys):
    if 304 in keys and 305 in keys:
        # xpad reports X as BTN_X (alias BTN_NORTH). hid-playstation
        # reports Square as BTN_WEST. Some USB pads use consecutive codes.
        west = 306 if 306 in keys and 308 not in keys else pad["west"]
        codes = dict(south=304, east=305, west=west, north=308 if west == 307 else 307,
                     lb=310, rb=311, lt=312, rt=313, select=314, start=315, l3=317, r3=318)
    elif 288 in keys and 289 in keys:
        # DirectInput. Resolve against joydev's actual order, not evdev's.
        codes = dict(south=288, east=289, west=290, north=291, lb=292, rb=293,
                     lt=294, rt=295, select=314 if 314 in keys else 296,
                     start=315 if 315 in keys else 297, l3=298, r3=299)
    else:
        return {}
    for group in ((544, 545, 546, 547), (706, 707, 704, 705), (103, 108, 105, 106)):
        if all(code in keys for code in group):
            codes.update(zip(("up", "down", "left", "right"), group))
            break
    controls = {name: [f"button_{keys.index(code)}"] for name, code in codes.items() if code in keys}
    for name, axis, sign in (("left", 0, "-"), ("right", 0, "+"), ("up", 1, "-"), ("down", 1, "+")):
        for code in (16 + axis, axis):  # HAT0 and left stick
            if code in axes:
                controls.setdefault(name, []).append(f"abs_{axes.index(code)}{sign}")
    for name, code in (("lt", 2), ("rt", 5)):
        if name not in controls and code in axes:
            controls[name] = [f"abs_{axes.index(code)}-+"]
    return controls


def _devices(pads):
    devices = []
    for pad in pads:
        if pad.get("kind") == "wii":
            continue
        try:
            number, axes, keys = _joydev(pad)
        except (OSError, StopIteration):
            if pad.get("live"):
                raise ValueError("Missing live joydev interface")
            continue  # Disconnected, inaccessible or no joydev interface.
        controls = _controls(pad, axes, keys)
        if pad.get("live"):
            # The uinput revision encodes the player. Unlike a jsN suffix it
            # cannot change when a physical pad with identical VID/PID joins.
            if (any(n == number for n, *_ in devices)
                    or not {"south", "east", "west", "north", "start", "select",
                            "lb", "rb", "lt", "rt", "l3", "r3", *_MOVE} <= controls.keys()):
                raise ValueError("Incomplete live joydev mapping")
        if not controls:
            continue
        # Joystick_Linux.cpp packs the input_id and joydev counts as big
        # endian. Joystick.cpp increments collisions in jsN order, which can
        # differ from the event order used for player assignment.
        base = struct.pack(">6H", pad["bus"], pad["vendor"], pad["product"],
                           pad["version"], len(axes), len(keys)).hex()
        devices.append((number, base, controls, pad.get("slot")))
    for fallback, (number, base, controls, slot) in enumerate(devices, 1):
        # Standby pads still count for Mednafen's duplicate-ID numbering.
        if slot is not None and (type(slot) is not int or not 1 <= slot <= 4):
            continue
        suffix = sum(n < number and b == base for n, b, _, _ in devices)
        yield slot or fallback, f"joystick 0x{base}{suffix:08x}", controls


def _bindings(module, pads, saved):
    count, layouts = _LAYOUTS[module]
    for player, device, controls in _devices(pads):
        if player > count:
            continue
        port = "builtin" if module == "gg" else f"port{player}"
        for layout, actions in layouts.items():
            prefix = f"{module}.input.{port}.{layout}."
            for action, (control, scan) in {**_MOVE, **actions}.items():
                # Four-button pads without Start can still pause SMS or
                # start a Game Gear or three-button Mega Drive game.
                if (control == "start" and control not in controls
                        and not any(source == "north" for source, _ in actions.values())):
                    control = "north"
                setting = prefix + action
                default = f"keyboard 0x0 {scan}" if player == 1 else ""
                if control not in controls or saved.get(setting, default) != default:
                    continue  # Respect custom bindings and explicitly unbound keys.
                sources = [default] if default else []
                sources.extend(f"{device} {button}" for button in controls[control])
                yield setting + " " + " || ".join(sources) + "\n"


def _module(args):
    if (not args or Path(args[0]).name != "mednafen" or
            "-force_module" not in args[:-2] or "-ovconfig" in args):
        return None
    module = args[args.index("-force_module") + 1]
    if module not in _LAYOUTS or any(arg.startswith(f"-{module}.input.") for arg in args):
        return None
    return module


def _settings(module):
    home = Path(os.environ.get("MEDNAFEN_HOME") or Path.home() / ".mednafen")
    saved = {}
    try:
        with (home / "mednafen.cfg").open(encoding="utf-8-sig") as cfg:
            for line in cfg:
                if line.startswith((module + ".input.", "sound.driver ", "sound.device ")):
                    key, _, value = line.strip().partition(" ")
                    saved[key] = value.strip()
    except FileNotFoundError:
        pass
    return saved


def _managed(module, saved):
    # Keep manual joystick bindings on the original device. Keyboard and
    # explicitly unbound actions remain protected by _bindings as before.
    count, layouts = _LAYOUTS[module]
    for slot in range(1, min(4, count) + 1):
        name = "builtin" if module == "gg" else f"port{slot}"
        port = f"{module}.input.{name}"
        if port in saved and saved[port] not in layouts:
            return False
        if any(key.startswith(port + ".") and "joystick" in value.lower().split()
               for key, value in saved.items()):
            return False
    return True


def live_supported(argv, system):
    """Only native Mednafen has local multiplayer. Leave PPSSPP on SDL."""
    module = _module(argv)
    try:
        return bool(module and _managed(module, _settings(module)))
    except (OSError, ValueError):
        return False


def configure(argv, pads):
    """A missing live port asks the launcher to retry with direct controllers."""
    args = list(argv)
    if args and Path(args[0]).name == "PPSSPPQt":
        try:
            _psp_defaults()
        except OSError:
            pass  # Read-only or unsupported filesystem. Fall back to the app.
        return args
    pads = list(pads)
    live = any(p.get("live") for p in pads)
    module = _module(args)
    if not module:
        if live:
            raise ValueError("Unsupported live Mednafen launch")
        return args
    try:
        saved = _settings(module)
        if live:
            if not _managed(module, saved):
                raise ValueError("Manual Mednafen controller profile")
            pads = live_ports(pads, _LAYOUTS[module][0])
        data = "".join(_bindings(module, pads, saved))
        # Mednafen's default ALSA device means hw:0, bypassing PulseAudio and
        # the user's HDMI selection. SDL uses the session's default output.
        # Limit the override to unmodified settings, even with no gamepad.
        if all(saved.get(key, "default") == "default" and "-" + key not in args
               for key in ("sound.driver", "sound.device")):
            data += "sound.driver sdl\n"
        if not data:
            return args
        # Per-module and per-game configs still take precedence over -ovconfig.
        # Publish one complete file in the user's private tmpfs runtime dir.
        runtime = Path(os.environ.get("XDG_RUNTIME_DIR") or Path.home() / ".cache")
        runtime.mkdir(mode=0o700, parents=True, exist_ok=True)
        path = runtime / f"zocko-pad-{module}.cfg"
        tmp = tempfile.NamedTemporaryFile(dir=runtime, mode="w", delete=False)
        try:
            with tmp:
                tmp.write(data)
            os.replace(tmp.name, path)
        finally:
            Path(tmp.name).unlink(missing_ok=True)
        return args[:-1] + ["-ovconfig", str(path), args[-1]]
    except (OSError, ValueError, struct.error) as error:
        if live:
            raise ValueError("Live Mednafen configuration unavailable") from error
        return args
