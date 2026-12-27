"""Non-exclusive controller discovery at ROM launch. No daemon or key logging."""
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

PROFILES = Path('/usr/share/libretro/autoconfig')
RUNTIME = Path('/run/user/1000')
SYS = Path('/sys/class/input')


def _capabilities(fd, request, size):
    bits = int.from_bytes(fcntl.ioctl(fd, request, bytes(size)), 'little')
    return tuple(i for i in range(bits.bit_length()) if bits & (1 << i))


def _read(fd, path):
    keys = _capabilities(fd, 0x80604521, 96)  # EVIOCGBIT(EV_KEY), not EVIOCGKEY
    if not ({304, 305} <= set(keys) or {288, 289, 290, 291} <= set(keys)):
        return None
    if set(keys).intersection((30, 44, 272, 273)):
        return None
    bus, vendor, product, version = struct.unpack('4H', fcntl.ioctl(fd, 0x80084502, bytes(8)))
    # nintendo.py exposes the Joy-Con pair (or single half) as one virtual pad.
    # A real Wiimote uses its dedicated path, never a generic gamepad slot.
    if vendor == 0x057e and product in (0x2006, 0x2007, 0x0306, 0x0330):
        return None
    name = fcntl.ioctl(fd, 0x81004506, bytes(256)).split(b'\0')[0].decode('utf-8', 'replace')
    if not name or not name.isprintable():
        return None
    axes = _capabilities(fd, 0x80084523, 8)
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


def build_index(profiles):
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
    if not ids or not names:
        raise ValueError('Missing RetroArch controller profiles')
    (profiles / 'zocko-index.json').write_text(json.dumps((sorted(names), sorted(ids))))


@functools.lru_cache(maxsize=1)
def _known(profiles):
    # Avoid reading all 420 profile files in the launcher on a cold SD card.
    names, ids = json.loads((profiles / 'zocko-index.json').read_text())
    return set(names), {tuple(pair) for pair in ids}


def _stock(pad):
    names, ids = _known(PROFILES)
    return pad['name'] in names or (pad['vendor'], pad['product']) in ids


def summary():
    """Only numeric counts for the local diagnostics dialog."""
    pads = inventory()
    stock = fallback = 0
    for pad in pads:
        if _stock(pad):
            stock += 1
        elif generic(pad):
            fallback += 1
    return dict(controllers=len(pads), profiles=stock, generic=fallback)


def generic(pad):
    """Generate a udev RetroPad only when the physical layout is identifiable."""
    name, vid, pid = pad['name'], pad['vendor'], pad['product']
    keys = pad['keys']
    if (not re.fullmatch(r'[\w .():,+/-]{1,120}', name) or not name.strip()
            or not {304, 305, 307, 308} <= set(keys)):
        return ''
    # See RetroArch udev_joypad.c. Hats have their own namespace, and
    # KEY_UP through KEY_DOWN sort before the other button numbers.
    buttons = [k for k in keys if 103 <= k <= 108] + [k for k in keys if 256 <= k < 767]
    axes = [a for a in pad['axis_ranges'] if a < 40 and not 16 <= a <= 23]
    values = dict(driver='udev', device=name, vendor_id=vid, product_id=pid)
    west = pad['west']
    codes = dict(b=304, a=305, y=west, x=308 if west == 307 else 307, l=310, r=311, select=314,
                 start=315, l3=317, r3=318)
    directions = ('up', 'down', 'left', 'right')
    if {16, 17} <= pad['axis_ranges'].keys():
        for key in directions:
            values[key + '_btn'] = 'h0' + key
    elif set(range(544, 548)) <= set(keys):
        codes.update(zip(directions, range(544, 548)))
    elif {0, 1} <= set(axes):
        for key, code in zip(directions, ('-1', '+1', '-0', '+0')):
            values[key + '_axis'] = code
    else:
        return ''
    for key, axis, button in (('l2', 2, 312), ('r2', 5, 313)):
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


def _retroarch(argv, pads):
    config = Path.home() / '.config/retroarch/retroarch.cfg'
    options = _settings(config.read_text(errors='replace')) if config.is_file() else {}
    if (options.get('input_joypad_driver', 'udev') != 'udev'
            or options.get('input_autodetect_enable', 'true').lower() in ('false', '0')
            or options.get('joypad_autoconfig_dir', '') not in ('', 'default', str(PROFILES))
            or '--appendconfig' in argv):
        return argv
    extra = set()
    if pads:
        for pad in pads:
            if not _stock(pad):
                profile = generic(pad)
                if profile:
                    extra.add(profile)
    if not extra and options.get('joypad_autoconfig_dir') == str(PROFILES):
        return argv
    # Previous OTA installations keep their own retroarch.cfg. Append only
    # this directory for the process. A complete directory is published
    # atomically in tmpfs, so concurrent launches never share partial files.
    digest = hashlib.sha256(''.join(sorted(extra)).encode()).hexdigest()[:24]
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
            (temp / 'pads.cfg').write_text(f'joypad_autoconfig_dir = "{directory}"\n')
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
        pads = [] if emulator == 'ppsspp' else inventory()
        if emulator == 'retroarch':
            return _retroarch(argv, pads)
        if emulator in ('mednafen', 'ppsspp'):
            import native_pads
            return native_pads.configure(argv, pads)
        import dolphin_pads
        return [argv[0], *dolphin_pads.configure(system, pads), *argv[1:]]
    except (OSError, ValueError, struct.error):
        return argv  # loss of a controller must not prevent keyboard play
