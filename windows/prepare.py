#!/usr/bin/env python3
"""Stage pinned offline Windows assets. Uses Python 3's standard library only."""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile

HERE = Path(__file__).resolve().parent
RELEASE = 'https://github.com/danoon2/Boxedwine/releases/download/26.1.1/'
WEB = 'Boxedwine-26R2-Web.zip'
DISK = 'TinyCore15Wine11.0-web.zip'
DISK_SIZE = 96729347
DISK_SHA = '68190b470ffc5147927166bb1caa061cfda7b3207d1aa4e94bef0a7401fc1415'
# Only the ST-JIT player, copyright notices and ZIP central directory are
# needed. Do not fetch the demo game or unpack arbitrary upstream paths.
RANGES = (
    (161943, 2484619, '8f768a30f09d08fb3cd9cf8dcd5d319911f443be932da5e999a22cafd081b9c3'),
    (117516168, 117544324, 'ccd215de7b51f445b27e2a878bab4de8ec29657d46d13e7da1de4020ab60020b'),
)
PREFIX = 'Boxedwine-26R2-Web-build28/'
PLAYER = ('boxedwine.js', 'boxedwine.wasm', 'boxedwine.css', 'boxedwine-shell.js', 'fsfs.js')
NOTICES = ('AsmJit', 'Boxedwine', 'Emscripten', 'SDL', 'SIMDe', 'SoftFloat', 'libudfread', 'zlib')


def verify(path, size, digest):
    if not path.is_file() or path.stat().st_size != size:
        return False
    sha = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            sha.update(chunk)
    return sha.hexdigest() == digest


def obtain(cache, name, size, digest, start=None):
    key = name if start is None else f'part-{start}-{start + size - 1}'
    path = cache / key
    if path.exists():
        if not verify(path, size, digest):
            raise SystemExit(f'Corrupt download in {path}. Remove that file and retry.')
        return path
    headers = {'Accept-Encoding': 'identity'}
    if start is not None:
        headers['Range'] = f'bytes={start}-{start + size - 1}'
    request = urllib.request.Request(RELEASE + name, headers=headers)
    print(f'Fetching {key} from {RELEASE + name}', flush=True)
    with tempfile.TemporaryDirectory(dir=cache) as temp:
        dest = Path(temp) / key
        with urllib.request.urlopen(request, timeout=180) as response, dest.open('wb') as out:
            if start is not None and response.status != 206:
                raise SystemExit(f'Byte range unavailable for {key}')
            remaining = size + 1
            while remaining:
                data = response.read(min(remaining, 1024 * 1024))
                if not data:
                    break
                out.write(data)
                remaining -= len(data)
        if not verify(dest, size, digest):
            raise SystemExit(f'SHA-256 or length mismatch for {key}')
        dest.replace(path)
    return path


def upstream(target, cache):
    disk = obtain(cache, DISK, DISK_SIZE, DISK_SHA)
    with tempfile.TemporaryFile() as web:
        for start, end, sha in RANGES:
            web.seek(start)
            with obtain(cache, WEB, end - start + 1, sha, start).open('rb') as part:
                shutil.copyfileobj(part, web)
        licenses = target / 'licenses'
        licenses.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(web) as archive:
            for name in PLAYER:
                data = archive.read(PREFIX + 'www/st-jit/' + name)
                (target / name).write_bytes(data)
            for name in NOTICES:
                name += '.txt'
                (licenses / name).write_bytes(archive.read(PREFIX + 'licenses/' + name))
    shutil.copyfile(disk, target / 'wine.zip')


def prepare(target, cache):
    target = target.resolve()
    cache = cache.resolve()
    if target == HERE or cache == target or target in cache.parents:
        raise SystemExit('Use a dedicated staging directory separate from source and cache.')
    cache.mkdir(parents=True, exist_ok=True)
    if snapshot := os.environ.get('ZOCKO_CI_RUNTIME_DIR'):
        subprocess.run([sys.executable, '-B', HERE.parent / 'packaging-tools/ci-build-inputs.py',
                        'runtime32', snapshot, target], check=True)
        if not verify(target / 'wine.zip', DISK_SIZE, DISK_SHA):
            raise SystemExit('Win32 snapshot does not match the pinned Wine disk')
    else:
        upstream(target, cache)
    licenses = target / 'licenses'
    for name in ('TinyCore.txt', 'Wine-LICENSE.txt', 'SOURCES.txt'):
        shutil.copyfile(HERE / name, licenses / name)
    shutil.copyfile(HERE / 'boot.js', target / 'boot.js')
    shutil.copyfile(HERE / 'index.html', target / 'index.html')
    print(f'Boxedwine 26R2 ST-JIT + Wine 11 web ready in {target}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('--cache', type=Path, default=Path.home() / '.cache/zocko/boxedwine-26r2')
    args = parser.parse_args()
    prepare(args.output, args.cache)
