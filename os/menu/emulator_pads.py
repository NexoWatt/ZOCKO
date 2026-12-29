"""Session-local controller mapping for the native ZOCKO OS emulators."""
import contextlib
import fcntl
import functools
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import struct
import tempfile
import time

if __package__:
    from . import player_slots
else:
    import player_slots

PROFILES = Path('/usr/share/libretro/autoconfig')
RUNTIME = Path('/run/user/1000')
SYS = Path('/sys/class/input')
DPAD_SYSTEMS = frozenset('nes fds snes gb gbc gba gamegear sms megadrive 32x segacd sg1000 '
                         'pce pcecd pcfx ngp ngpc ws wsc lynx neogeo pokemonmini'.split())


def _capabilities(fd, request, size):
    bits = int.from_bytes(fcntl.ioctl(fd, request, bytes(size)), 'little')
    return tuple(i for i in range(bits.bit_length()) if bits & (1 << i))


def _read(fd, path):
    keys = _capabilities(fd, 0x80604521, 96)  # EVIOCGBIT(EV_KEY), not EVIOCGKEY
    if not ({304, 305} <= set(keys) or {288, 289} <= set(keys)):
        return None
    axes = _capabilities(fd, 0x80084523, 8)
    if player_slots.nonpad(sum(1 << k for k in keys), sum(1 << a for a in axes)):
        return None
    bus, vendor, product, version = struct.unpack('4H', fcntl.ioctl(fd, 0x80084502, bytes(8)))
    # nintendo.py exposes the Joy-Con pair (or single half) as one virtual pad.
    # Only the main Remote goes to its installed RetroArch profile.
    if vendor == 0x057e and product in (0x0306, 0x0330):
        if not {103,105,106,108,257,258,316} <= set(keys):
            return None
    if vendor == 0x057e and product in (0x2006, 0x2007):
        return None
    name = fcntl.ioctl(fd, 0x81004506, bytes(256)).split(b'\0')[0].decode('utf-8', 'replace')
    if not name or not name.isprintable():
        return None
    ranges = {}
    for axis in axes:
        _, lo, hi, *_ = struct.unpack("6i", fcntl.ioctl(fd, 0x80184540 + axis, bytes(24)))
        if hi > lo:
            ranges[axis] = lo, hi
    # xpad calls the west button BTN_X (alias BTN_NORTH). hid-playstation
    # follows BTN_WEST. Support xpad clones with manufacturer-specific names.
    driver = (SYS / path.name / 'device/device/driver').resolve().name
    xbox = vendor == 0x045e or 'xbox' in name.lower().replace('-', '') or driver in ('xpad', 'xpadneo')
    return dict(name=name, path=str(path), vendor=vendor, product=product,
                bus=bus, version=version, keys=keys, axes=axes, axis_ranges=ranges,
                west=307 if xbox else 308)


def inventory(directory=Path('/dev/input')):
    pads = []
    paths = (p for p in directory.glob('event[0-9]*') if p.name[5:].isascii() and p.name[5:].isdigit())
    for path in sorted(paths, key=lambda p: int(p.name[5:])):
        try:
            if not stat.S_ISCHR(path.lstat().st_mode):
                continue
            fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
            try:
                pad = _read(fd, path)
            finally:
                os.close(fd)
            if pad:
                pads.append(dict(pad, index=len(pads)))
        except (OSError, ValueError, struct.error):
            continue  # unplugged while enumerating, unsupported or inaccessible
    return pads


def _settings(text):
    return dict(re.findall(r'^\s*([\w]+)\s*=\s*"?([^"\r\n#]*?)"?[ \t]*(?:#.*)?$', text, re.M))


def _scan_index(profiles):
    """Use packaged profiles first, including alternate USB/Bluetooth IDs."""
    names, ids = set(), set()
    for path in (profiles / 'udev').glob('*.cfg'):
        config = _settings(path.read_text(errors='replace'))
        for key in config:
            if not re.fullmatch('input_device(_alt[0-9]+)?', key):
                continue
            suffix = key[len('input_device'):]
            names.add(config[key])
            vid = config.get('input_vendor_id' + suffix, '')
            pid = config.get('input_product_id' + suffix, '')
            if vid.isdecimal() and pid.isdecimal():
                ids.add((int(vid), int(pid)))
    return names, ids


def build_index(profiles):
    names, ids = _scan_index(profiles)
    if not ids or not names:
        raise ValueError('Missing RetroArch controller profiles')
    (profiles / 'zocko-index.json').write_text(json.dumps((sorted(names), sorted(ids))))


@functools.lru_cache(maxsize=1)
def _known(profiles):
    # Avoid reading all 420 profile files in the launcher on a cold SD card.
    try:
        names, ids = json.loads((profiles / 'zocko-index.json').read_text())
        return set(names), {tuple(pair) for pair in ids}
    except (OSError, ValueError, TypeError):
        # A missing index should not disable all mappings on older images.
        return _scan_index(profiles)


def _stock(pad):
    names, ids = _known(PROFILES)
    vid, pid = pad['vendor'], pad['product']
    # nintendo.py emulates an Xbox pad. Several incompatible profiles
    # (including HandyGCCS) use these IDs. Prefer the exact virtual layout.
    if pad.get('live') or (vid, pid, pad['name']) == (0x045e, 0x028e, 'ZOCKO Joy-Con'):
        return False
    if vid and pid and (vid, pid) in ids:
        return True
    # "USB Gamepad" and "Wireless Controller" occur on unrelated devices.
    # With a different, nonzero VID/PID a generated exact match takes
    # precedence over a name-only match in both RetroArch runtimes.
    return pad['name'] in names and not (vid and pid and generic(pad))


def _options():
    config = Path.home() / '.config/retroarch/retroarch.cfg'
    return _settings(config.read_text(errors='replace')) if config.is_file() else {}


def _managed(options):
    return (options.get('input_joypad_driver', 'udev') == 'udev'
            and options.get('input_autodetect_enable', 'true').lower() not in ('false', '0')
            and options.get('joypad_autoconfig_dir', '') in ('', 'default', str(PROFILES)))


def summary():
    """Only numeric counts for the local diagnostics dialog."""
    sources = {p["source"] for p in player_slots.snapshot() if p.get("source")}
    pads = [p for p in inventory() if p["path"] not in sources
            and not (p["vendor"] == 0x045e and p["product"] == 0x028e
                     and re.fullmatch(r"ZOCKO Player [1-4]", p["name"]))]
    stock = fallback = 0
    if _managed(_options()):
        for pad in pads:
            if _stock(pad):
                stock += 1
            elif generic(pad):
                fallback += 1
    return dict(controllers=len(pads), profiles=stock, generic=fallback)


def generic(pad, system=''):
    """Map evdev positions, or the same DirectInput convention as browser_pad."""
    name, vid, pid = pad['name'], pad['vendor'], pad['product']
    keys = set(pad['keys'])
    # Preserve the exact EVIOCGNAME, even bracketed USB mode names. Never
    # interpolate config syntax, escapes or line breaks from a controller.
    if (not name.strip() or not name.isprintable() or len(name.encode()) > 255
            or any(c in name for c in '"\\#')
            or player_slots.nonpad(sum(1 << k for k in keys),
                                   sum(1 << a for a in pad.get('axes', pad['axis_ranges'])))
            or vid == 0x057e and pid in (0x0306, 0x0330, 0x2006, 0x2007)):
        return ''
    if {304, 305} <= keys:
        west = pad['west']
        if 306 in keys and 308 not in keys:
            west = 306  # BTN_A/B/C/X in consecutive slots
        codes = dict(b=304, a=305, y=west, x=308 if west == 307 else 307,
                     l=310, r=311, select=314, start=315, l3=317, r3=318)
        triggers = (312, 313)
    elif {288, 289} <= keys:
        codes = dict(b=288, a=289, y=290, x=291, l=292, r=293,
                     select=314 if 314 in keys else 296, start=315 if 315 in keys else 297,
                     l3=298, r3=299)
        triggers = (294, 295)
    else:
        return ''
    # Compact four-button NES pads without dedicated Start/Select. Do not
    # bind two RetroPad buttons to the same physical key.
    if system == 'nes':
        for action, spare in (('start', 'x'), ('select', 'y')):
            if codes[action] not in keys and codes[spare] in keys:
                codes[action] = codes.pop(spare)
    # See RetroArch udev_joypad.c. Hats have their own namespace, and
    # KEY_UP through KEY_DOWN sort before the other button numbers.
    buttons = (sorted(k for k in keys if 103 <= k <= 108) +
               sorted(k for k in keys if 256 <= k < 767))[:64]
    if codes['a'] not in buttons or codes['b'] not in buttons:
        return ''
    axes = sorted(a for a in pad['axis_ranges'] if a < 40 and not 16 <= a <= 23)[:32]
    values = dict(driver='udev', device=name, vendor_id=vid, product_id=pid)
    directions = ('up', 'down', 'left', 'right')
    if {16, 17} <= pad['axis_ranges'].keys():
        for key in directions:
            values[key + '_btn'] = 'h0' + key
    else:
        # BTN_DPAD, KEY_UP/DOWN/LEFT/RIGHT and xpad's BTN_TRIGGER_HAPPY.
        for group in ((544, 545, 546, 547), (103, 108, 105, 106), (706, 707, 704, 705)):
            if all(key in buttons for key in group):
                codes.update(zip(directions, group))
                break
        else:
            if not {0, 1} <= set(axes):
                return ''
            for key, code in zip(directions, ('-1', '+1', '-0', '+0')):
                values[key + '_axis'] = code
    for key, axis, button in (('l2', 2, triggers[0]), ('r2', 5, triggers[1])):
        if axis in axes and pad['axis_ranges'][axis][0] >= 0:
            values[key + '_axis'] = '+' + str(axes.index(axis))
        elif button in keys:
            codes[key] = button
    for key, code in codes.items():
        if code in buttons:
            values[key + '_btn'] = buttons.index(code)
    for key, axis in (('l_x', 0), ('l_y', 1), ('r_x', 3), ('r_y', 4)):
        if axis in axes:
            for suffix, sign in (('minus', '-'), ('plus', '+')):
                values[key + '_' + suffix + '_axis'] = sign + str(axes.index(axis))
    return ''.join(f'input_{key} = "{value}"\n' for key, value in values.items())


def _player_order(pads):
    # Keep physical device order in index, including standby devices.
    seats = {p['path']: p for p in player_slots.snapshot(refresh=True)}
    if not seats or not pads:
        return pads
    sources = {p["source"] for p in seats.values() if p.get("source")}
    ordered = []
    for pad in pads:
        if pad["path"] in sources:
            continue  # The exclusive Pro bridge already supplies these controls.
        seat = seats.get(pad['path'])
        # A late extra device, or an event path reused during discovery,
        # cannot invalidate other players' choices or take the master's seat.
        if seat and all(seat.get(k, pad[k]) == pad[k] for k in ('bus','vendor','product')):
            ordered.append(dict(pad, slot=seat['slot'], kind=seat['kind']))
        else:
            ordered.append(dict(pad, slot=0, kind='gamepad'))
    return sorted(ordered, key=lambda p:p['slot'] or 5)


def _udev_paths():
    """Enumerate the joystick event nodes in RetroArch's libudev order."""
    import ctypes as c
    udev = c.CDLL('libudev.so.1')
    ptr, text, num = c.c_void_p, c.c_char_p, c.c_int
    def function(name, result, *params):
        f = getattr(udev, 'udev_' + name)
        f.restype, f.argtypes = result, params
        return f
    create = function('new', ptr)
    release = function('unref', ptr, ptr)
    enumerate_new = function('enumerate_new', ptr, ptr)
    enumerate_unref = function('enumerate_unref', ptr, ptr)
    subsystem = function('enumerate_add_match_subsystem', num, ptr, text)
    match = function('enumerate_add_match_property', num, ptr, text, text)
    scan = function('enumerate_scan_devices', num, ptr)
    entries = function('enumerate_get_list_entry', ptr, ptr)
    lookup = function('list_entry_get_name', text, ptr)
    following = function('list_entry_get_next', ptr, ptr)
    context = create()
    if not context:
        return []
    query = None
    try:
        query = enumerate_new(context)
        if (not query or subsystem(query,b'input') < 0 or
                match(query,b'ID_INPUT_JOYSTICK',b'1') < 0 or scan(query) < 0):
            return []
        node = entries(query)
        result = []
        while node:
            name = os.path.basename(lookup(node) or b'')
            if re.fullmatch(rb'event[0-9]+',name):
                path = '/dev/input/' + name.decode()
                if os.access(path, os.R_OK):
                    result.append(path)
            node = following(node)
        return result
    finally:
        if query:
            enumerate_unref(query)
        release(context)


def _digital_stick(pad, prefix, options):
    """Use a digital-only pad as the left stick for an N64 core."""
    directions = ('left', 'right', 'up', 'down')
    controls = ('l_x_minus', 'l_x_plus', 'l_y_minus', 'l_y_plus')
    if any(key.startswith(prefix + name + '_') for key in options for name in controls + directions):
        return []  # Keep a complete manual mapping, including inverted directions.
    if (pad['vendor'], pad['product']) in ((0x057e, 0x0306), (0x057e, 0x0330)):
        # A horizontal Wii Remote uses a rotated D-pad. Get the actual button
        # numbers from the OS profile instead of treating it as an upright pad.
        filename = 'Nintendo_Wii_Remote_TR.cfg' if pad['product'] == 0x0330 else 'Nintendo_Wii_Remote.cfg'
        try:
            profile = _settings((PROFILES / 'udev' / filename).read_text(errors='replace'))
        except OSError:
            return []
        if (profile.get('input_vendor_id') != str(pad['vendor'])
                or profile.get('input_product_id') != str(pad['product'])
                or not player_slots.WII_KEYS.issubset(pad['keys'])):
            return []
    else:
        profile = _settings(generic(pad))
    values = [profile.get('input_' + direction + '_btn', '') for direction in directions]
    if len(set(values)) != 4 or not all(re.fullmatch(r'(?:[0-9]|[1-5][0-9]|6[0-3]|h0(?:up|down|left|right))', v)
                                         for v in values):
        return []
    lines = [f'{prefix}{control}_btn = "{value}"\n' for control, value in zip(controls, values)]
    if prefix + 'analog_dpad_mode' not in options:
        lines.append(f'{prefix}analog_dpad_mode = "0"\n')
    return lines


def _ports(pads, options, system=''):
    if (not pads or any('slot' not in p for p in pads)
            or any(re.fullmatch(r'input_player[1-4]_(joypad_index|reserved_device)',k) for k in options)):
        return ''
    try:
        devices = _udev_paths()
    except (OSError, AttributeError):
        devices = []
    if not devices:
        devices = [p['path'] for p in sorted(pads,key=lambda p:p['index'])]
    ports = {p['slot']:devices.index(p['path']) for p in pads
             if 1 <= p['slot'] <= 4 and p['path'] in devices}
    if any(p.get('live') for p in pads) and (len(ports) != 4 or len(set(ports.values())) != 4 or max(ports.values()) >= 16):
        raise ValueError('Missing fixed controller ports')
    if not ports:
        return ''
    # Sparse layouts need a different unoccupied index for every empty port.
    # Never point two players at the same physical controller.
    free = iter(range(len(devices), 16))
    lines = []
    for player in range(1,5):
        number = ports.get(player)
        if number is None:
            number = next(free, None)
        if number is None or number >= 16:
            return ''
        lines.append(f'input_player{player}_joypad_index = "{number}"\n')
    if 'input_max_users' not in options:
        lines.append('input_max_users = "4"\n')
    for pad in pads:
        if pad['slot'] not in ports:
            continue
        prefix = f'input_player{pad["slot"]}_'
        key = prefix + 'analog_dpad_mode'
        # A Wii Remote itself has no stick. Adapters sometimes advertise
        # unused X/Y axes on the remote in addition to the extension node.
        stick = pad.get('kind') != 'wii' and {0, 1} <= pad['axis_ranges'].keys()
        # PCSX ReARMed starts with the digital PS1 pad. Allow the left stick
        # to drive its D-pad, unless a different device is explicitly selected.
        digital_psx = system == 'psx' and options.get(f'input_libretro_device_p{pad["slot"]}', '1') in ('1', '257')
        if (system in DPAD_SYSTEMS or digital_psx) and key not in options and stick:
            lines.append(f'{key} = "1"\n')
        elif system == 'n64' and not stick:
            lines.extend(_digital_stick(pad, prefix, options))
    # RetroArch's successful "Port N" notice refers to detection order.
    # A newly joined source is never a fifth player. Both OS runtimes
    # still report failures. Never disable notification_show_autoconfig_fails.
    if ('notification_show_autoconfig' not in options
            and (any(p.get('live') for p in pads)
                 or any(number != player - 1 for player, number in ports.items()))):
        lines.append('notification_show_autoconfig = "false"\n')
    return ''.join(lines)


def _retroarch(argv, pads, system=''):
    options = _options()
    if not _managed(options) or '--appendconfig' in argv:
        return argv
    extra = set()
    if pads:
        for pad in pads:
            if not _stock(pad):
                profile = generic(pad, system)
                if profile:
                    extra.add(profile)
    ports = _ports(pads, options, system)
    if not ports and not extra and options.get('joypad_autoconfig_dir') == str(PROFILES):
        return argv
    # Previous OTA installations keep their own retroarch.cfg. Append only
    # this directory for the process. A complete directory is published
    # atomically in tmpfs, so concurrent launches never share partial files.
    digest = hashlib.sha256((ports + ''.join(sorted(extra))).encode()).hexdigest()[:24]
    dest = RUNTIME / ('zocko-ra-' + digest)
    if not (dest / 'pads.cfg').is_file():
        temp = Path(tempfile.mkdtemp(dir=RUNTIME))
        try:
            directory = PROFILES
            if extra:
                directory = dest
                (temp / 'udev').mkdir()
                for path in (PROFILES / 'udev').glob('*.cfg'):
                    (temp / 'udev' / path.name).symlink_to(path)
                for i, profile in enumerate(sorted(extra)):
                    (temp / 'udev' / f'zocko-{i}.cfg').write_text(profile)
            (temp / 'pads.cfg').write_text(f'joypad_autoconfig_dir = "{directory}"\n' + ports)
            try:
                temp.rename(dest)
            except OSError:
                if not (dest / 'pads.cfg').is_file():
                    raise
        finally:
            if temp.exists():
                shutil.rmtree(temp)
    return [argv[0], '--appendconfig', str(dest / 'pads.cfg'), *argv[1:]]


def configure(argv, system, emulator):
    """Native OS executables only. PPSSPPQt uses its own SDL controller DB."""
    if emulator not in ('retroarch', 'mednafen', 'ppsspp', 'dolphin') or Path(argv[0]).name == 'flatpak':
        return argv
    try:
        pads = [] if emulator == 'ppsspp' else _player_order(inventory())
        if emulator == 'retroarch':
            return _retroarch(argv, pads, system)
        if emulator in ('mednafen', 'ppsspp'):
            import native_pads
            return native_pads.configure(argv, pads)
        import dolphin_pads
        return [argv[0], *dolphin_pads.configure(system, pads), *argv[1:]]
    except (OSError, ValueError, struct.error):
        return argv  # loss of a controller must not prevent keyboard play


def _supported(argv, system, emulator):
    if not argv or Path(argv[0]).name == 'flatpak':
        return False
    if emulator == 'retroarch':
        options = _options()
        return (Path(argv[0]).name in ('retroarch', 'zocko-retro') and '-L' in argv
                and not any(arg == '--appendconfig' or str(arg).startswith('--appendconfig=') for arg in argv)
                and _managed(options) and options.get('input_max_users', '4').isdigit()
                and int(options.get('input_max_users', '4')) >= 4
                and not any(re.fullmatch(r'input_player[1-4]_(joypad_index|reserved_device)', k)
                            for k in options))
    if emulator == 'mednafen':
        import native_pads
        return native_pads.live_supported(argv, system)
    if emulator == 'dolphin':
        import dolphin_pads
        return dolphin_pads.live_supported(argv, system)
    return False


def start_session(argv, system, emulator, resources):
    """Prepare controllers only after the game guard, and release on any exit."""
    try:
        if _supported(argv, system, emulator):
            import live_pads
            with contextlib.ExitStack() as pending:
                pads = live_pads.connect(pending, system)
                if emulator == 'retroarch':
                    args = _retroarch(argv, pads, system)
                elif emulator == 'dolphin':
                    import dolphin_pads
                    args = [argv[0], *dolphin_pads.configure(system, pads), *argv[1:]]
                else:
                    import native_pads
                    for attempt in range(10):
                        try:
                            args = native_pads.configure(argv, pads)
                            break
                        except ValueError:
                            if attempt == 9:
                                raise
                            time.sleep(.025)  # jsN can become readable after eventN.
                if args == argv:
                    raise ValueError('No controller configuration')
                resources.enter_context(pending.pop_all())
                return args
    except (OSError, ValueError, RuntimeError, struct.error):
        pass  # The entry path also works if the kernel lacks uinput.
    return configure(argv, system, emulator)


class Launch(list):
    """Trusted native ROM command with delayed, per-process setup."""
    def __init__(self, argv, system, emulator, extra):
        super().__init__(argv)
        self.system, self.emulator, self.extra = system, emulator, extra

    def prepare(self, resources):
        args = start_session(list(self), self.system, self.emulator, resources)
        return _extra(args, self.extra)


def _extra(argv, config):
    if not config:
        return argv
    if argv[1] == '--appendconfig':
        return [argv[0], argv[1], argv[2] + '|' + config, *argv[3:]]
    return [argv[0], '--appendconfig', config, *argv[1:]]


def plan(argv, system, emulator, *, extra=None):
    if isinstance(argv, Launch):
        return argv  # ARM Xbox routes already selected the libretro frontend.
    if (emulator in ('retroarch', 'dolphin', 'mednafen') and Path(argv[0]).name != 'flatpak'
            and os.access('/dev/uinput', os.W_OK)):
        return Launch(argv, system, emulator, extra)
    return _extra(configure(argv, system, emulator), extra)
