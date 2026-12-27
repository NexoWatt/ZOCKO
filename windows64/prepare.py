#!/usr/bin/env python3
"""Stage trusted ARM64 Box64 + x86-64 Proton and compile Winlator's embedded X server."""
import argparse
import concurrent.futures
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.request
import zipfile

from server import build

HERE = Path(__file__).resolve().parent
WINLATOR = 'https://raw.githubusercontent.com/brunodev85/winlator-app/94a5a4ee02a775705d421fa45f05110baf4bcf0d/'
ASSETS = {
    'boxb.tzst': ('https://raw.githubusercontent.com/utkarshdalal/GameNative/bc02ebd0c445cce8c9f1563de0880629c1f074af/app/src/main/assets/box86_64/box64-0.4.2-bionic.tzst',
                  'fcd10730ff899bad829a5e91780d8aae6350a7e152069ff2c90e93922ecad192'),
    'proton.wcp': ('https://github.com/GameNative/proton-wine/releases/download/proton-11.0-3-20261226/proton-11.0-3-x86_64.wcp',
                   '74c5fce93573c59da2a4f8c0a3fea3dcc5167973f346b5a87bdba94975486883'),
    'imagefs_bionic.txz': ('https://pub-9fcd5294bd0d4b85a9d73615bf98f3b5.r2.dev/imagefs_bionic.txz',
                           '368db62bfc58b72c97e5169bda9aa64d4246f07964c447e27c79a065e7e9c48b'),
}


def verify(path, expected):
    digest = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            digest.update(chunk)
    if digest.hexdigest() != expected:
        raise SystemExit(f'SHA-256 mismatch for {path.name}. Check upstream/cache before rebuilding.')


def obtain(job):
    path, url, expected = job
    if path.exists():
        verify(path, expected)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    for attempt in range(3):
        try:
            with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
                dest = Path(tmp) / path.name
                with urllib.request.urlopen(url, timeout=180) as src, dest.open('wb') as out:
                    shutil.copyfileobj(src, out, length=1024 * 1024)
                verify(dest, expected)
                dest.replace(path)
            return
        except OSError:
            if attempt == 2:
                raise
            time.sleep(2**attempt)


def prepare_sources(cache, out):
    sources = json.loads((HERE / 'sources.json').read_text())
    jobs = [] if os.environ.get('ZOCKO_CI_RUNTIME_DIR') else [(cache / name, url, sha) for name, (url, sha) in ASSETS.items()]
    jobs += [(cache / 'winlator' / name, WINLATOR + name, sha) for name, sha in sources.items()]
    with concurrent.futures.ThreadPoolExecutor(12) as pool:
        list(pool.map(obtain, jobs))
    # Do not let unverified .java or .c files in a developer cache enter the APK.
    with tempfile.TemporaryDirectory() as work:
        for name in sources:
            dest = Path(work) / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(cache / 'winlator' / name, dest)
        build(Path(work), out)


def native(cache, assets, libs):
    box = subprocess.check_output(['zstd', '-qdc', str(cache / 'boxb.tzst')])
    with tarfile.open(fileobj=io.BytesIO(box)) as archive:
        data = archive.extractfile('./usr/bin/box64').read()
        if data[:6] != b'\x7fELF\x02\x01' or data[18:20] != b'\xb7\x00':
            raise SystemExit('Box64 is not ARM64')
        (libs / 'libbox64.so').write_bytes(data)
    # Native ARM code lives exclusively in the signed APK's lib/arm64-v8a.
    # Preserve the loader aliases without exporting a shared filesystem tree.
    names = json.loads((HERE / 'libmap.json').read_text())
    needed = {file: f'libzwin{i:03}.so' for i, file in enumerate(sorted(set(names.values())))}
    found = set()
    with tarfile.open(cache / 'imagefs_bionic.txz', 'r|xz') as archive:
        for item in archive:
            if not item.isfile():
                continue
            if item.name.startswith('usr/lib/') and item.name[8:] in needed:
                file = item.name[8:]
                data = archive.extractfile(item).read()
                if data[:6] != b'\x7fELF\x02\x01' or data[18:20] != b'\xb7\x00':
                    raise SystemExit(f'Expected ARM64 library {file}')
                (libs / needed[file]).write_bytes(data)
                found.add(file)
            elif item.name == 'usr/etc/alsa/conf.d/android_aserver.conf':
                (assets / 'alsa.conf').write_bytes(archive.extractfile(item).read())
    if found != set(needed):
        raise SystemExit('Missing native dependency: ' + str(set(needed)-found))
    aliases = {key: needed[file] for key, file in names.items()}
    (assets / 'libs.txt').write_text(''.join(f'{name}={src}\n' for name, src in aliases.items()))


def valid(name):
    parts = PurePosixPath(name)
    return not parts.is_absolute() and '..' not in parts.parts and '\\' not in name


def wine(cache, assets):
    # The only retained Wine emulated executables are from the upstream package.
    # Discard SDK archives, unused demos and Steam bridges. Never unpack links.
    prefix = None
    with subprocess.Popen(['zstd', '-qdc', str(cache / 'proton.wcp')], stdout=subprocess.PIPE) as zstd:
        with tarfile.open(fileobj=zstd.stdout, mode='r|') as archive, \
                zipfile.ZipFile(assets / 'wine.zip', 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=5) as out:
            for item in archive:
                if not item.isfile() or not valid(item.name):
                    continue
                if item.name == 'prefixPack.txz':
                    prefix = archive.extractfile(item).read()
                if item.name.startswith(('lib/wine/', 'share/wine/')) or item.name == 'bin/wineserver':
                    if item.name.endswith(('.a','.mid','.wav','/winemine.exe','/lsteamclient.dll','/lsteamclient.so','/steam.exe')):
                        continue
                    out.writestr(item.name, archive.extractfile(item).read())
            for key in ('lib/wine/x86_64-unix/wine', 'lib/wine/x86_64-unix/ntdll.so',
                        'lib/wine/x86_64-windows/ntdll.dll','lib/wine/i386-windows/ntdll.dll','bin/wineserver'):
                out.getinfo(key)
        zstd.stdout.read()
        if zstd.wait() or not prefix:
            raise SystemExit('Wine import failed')
    with tarfile.open(fileobj=io.BytesIO(prefix), mode='r:xz') as archive, \
            zipfile.ZipFile(assets / 'prefix.zip', 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=4) as out:
        for item in archive:
            if not item.name.startswith('.wine/') or not valid(item.name):
                continue
            name = item.name[len('.wine/'):]
            if not name or name.startswith('dosdevices'):
                continue
            if item.isdir():
                out.writestr(name.rstrip('/')+'/', b'')
            elif item.isfile():
                out.writestr(name, archive.extractfile(item).read())
        out.getinfo('system.reg')


def stage(target, cache):
    target = target.resolve()
    assets = target / 'assets/win64'
    libs = target / 'lib/arm64-v8a'
    assets.mkdir(parents=True, exist_ok=True)
    libs.mkdir(parents=True, exist_ok=True)
    prepare_sources(cache, target)
    if snapshot := os.environ.get('ZOCKO_CI_RUNTIME_DIR'):
        subprocess.run([sys.executable, '-B', HERE.parent / 'packaging-tools/ci-build-inputs.py',
                        'runtime64', snapshot, target], check=True)
    else:
        native(cache, assets, libs)
        wine(cache, assets)
    dest = target / 'java/org/zocko/launcher'
    dest.mkdir(parents=True, exist_ok=True)
    for src in HERE.glob('*.java'):
        shutil.copyfile(src, dest / src.name)
    shutil.copyfile(cache / 'winlator/LICENSE', assets / 'Winlator-LGPL.txt')
    for src in HERE.glob('*.txt'):
        shutil.copyfile(src, assets / src.name)
    print(f'ARM64 Box64 and Proton 11 x86-64 staged in {target}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('--cache', type=Path, default=Path.home()/'.cache/zocko/win64')
    args = parser.parse_args()
    stage(args.output, args.cache)
