#!/usr/bin/env python3
"""Stage specific libretro Android builds, optionally bundling the matching source snapshots."""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import struct
import tempfile
from urllib.request import urlopen
import zipfile

HERE = Path(__file__).resolve().parent
DEFAULT_CACHE = Path(os.environ.get('ZOCKO_CORE_CACHE', Path.home() / '.cache/zocko/libretro'))
CORES = json.loads((HERE / 'cores.json').read_text(encoding='utf-8'))
SERVER = 'https://buildbot.libretro.com/nightly/android/latest/arm64-v8a/'
LIMIT = 16 * 1024 * 1024


def checked(data, expected, name):
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError(f'{name}: SHA-256 mismatch. Restore the exact ZOCKO-Android-Kerne.zip for this version.')
    return data


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        staging = Path(tmp) / path.name
        staging.write_bytes(data)
        staging.replace(path)


def obtain(cache, name, url, expected, offline):
    path = cache / name
    if path.exists():
        with path.open('rb') as src:
            return checked(src.read(LIMIT), expected, name)
    if offline:
        raise FileNotFoundError(path)
    with urlopen(url, timeout=60) as response:
        if response.status != 200 or not response.geturl().startswith('https://'):
            raise ValueError(f'{name}: unexpected response')
        data = checked(response.read(LIMIT), expected, name)
    write(path, data)
    return data


def unpack(archive, member, spec):
    with zipfile.ZipFile(io.BytesIO(archive)) as source:
        if source.namelist() != [member] or source.getinfo(member).file_size >= LIMIT:
            raise ValueError(f'Unexpected library archive: {member}')
        so = checked(source.read(member), spec['so_sha256'], member)
    # ELF64 little-endian ET_DYN, EM_AARCH64. All loadable segments must support 16 KiB pages.
    if so[:6] != b'\x7fELF\x02\x01' or struct.unpack_from('<HH', so, 16) != (3, 183):
        raise ValueError(f'Not an arm64-v8a shared object: {member}')
    offset, = struct.unpack_from('<Q', so, 32)
    size, count = struct.unpack_from('<HH', so, 54)
    loads = [struct.unpack_from('<IIQQQQQQ', so, offset + i*size) for i in range(count)]
    loads = [p for p in loads if p[0] == 1]
    if not loads or any(p[7] < 16384 or (p[2] - p[3]) % 16384 for p in loads):
        raise ValueError(f'Unsupported segment alignment: {member}')
    for symbol in ('retro_api_version', 'retro_init', 'retro_set_environment', 'retro_load_game',
                   'retro_run', 'retro_unload_game', 'retro_deinit'):
        if (symbol + '\0').encode() not in so:
            raise ValueError(f'{member}: missing {symbol}')
    if spec['commit'][:7].encode() not in so:
        raise ValueError(f'{member}: source revision mismatch')
    if member == 'play_libretro_android.so':
        # The PS2 worker attaches to the JVM at retro_init using this API.
        if b'_ZN9Framework7CJavaVM9SetJavaVMEP7_JavaVM\0' not in so:
            raise ValueError('Play! is missing the required JNI entry point')
    return so


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path, help='APK staging directory lib/arm64-v8a')
    parser.add_argument('--cache', type=Path, default=DEFAULT_CACHE)
    parser.add_argument('--offline', action='store_true', help='Use only the extracted matching core bundle')
    parser.add_argument('--bundle', type=Path, help='Also create a redistributable cache with upstream sources')
    args = parser.parse_args()
    outputs, entries = {}, {}
    for key, spec in CORES.items():
        member = key + '_libretro_android.so'
        binary = obtain(args.cache, key+'.zip', SERVER+member+'.zip', spec['archive_sha256'], args.offline)
        entries[key+'.zip'] = binary
        outputs['lib'+key+'.so'] = unpack(binary, member, spec)
        if args.bundle:
            url = spec['repository'].replace('github.com', 'codeload.github.com') + '/tar.gz/' + spec['commit']
            entries[spec['source']] = obtain(args.cache, spec['source'], url, spec['source_sha256'], args.offline)
    if args.bundle:
        for path in [HERE / 'README.md', HERE / 'cores.json', HERE / 'prepare.py',
                     *sorted((HERE.parent / 'third-party').glob('libretro-*.txt'))]:
            entries[path.name] = path.read_bytes()
        archive = io.BytesIO()
        with zipfile.ZipFile(archive, 'w') as bundle:
            for name, data in entries.items():
                bundle.writestr(zipfile.ZipInfo(name), data)
        write(args.bundle, archive.getvalue())
    for name, data in outputs.items():
        write(args.output / name, data)
        print(f'{name}  {len(data)} bytes  arm64-v8a')


if __name__ == '__main__':
    main()
