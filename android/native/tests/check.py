"""Optional Linux x86_64 integration test. Never ships desktop libraries in the APK."""
import argparse
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import urllib.request
import zipfile

NATIVE = Path(__file__).resolve().parents[1]
ROOT = NATIVE.parents[1]
sys.path.insert(0, str(ROOT))
from nativecores.probe_n64 import cartridge
from retro import psxgame, psxmaze, ps2game, ps2ziel

DIGEST = {
    'pcsx_rearmed': 'db527fc1b2ce41ff5f822c2001406d81dca025b9e649f25e887347241a247e43',
    'play': '4c20ea049de69e6cefd4f645ca42697a8868b74284a0f1df93981d0fdd62e7ee',
    'parallel_n64': '6c75b88617536e66b1c2e374fa2e40f9c30ae1b09f2ac85825f0708695727562',
}


def library(name, cache, work, fetch):
    path = cache / (name + '.zip')
    member = name + '_libretro.so'
    if fetch and not path.exists():
        url = 'https://buildbot.libretro.com/nightly/linux/x86_64/latest/' + member + '.zip'
        with urllib.request.urlopen(url, timeout=60) as stream:
            raw = stream.read(24 << 20)
        if hashlib.sha256(raw).hexdigest() != DIGEST[name]:
            raise RuntimeError(f'{name} has changed upstream. Use the verified desktop test archive.')
        cache.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)
    if hashlib.sha256(path.read_bytes()).hexdigest() != DIGEST[name]:
        raise RuntimeError(f'Unexpected SHA-256 for {path}')
    out = work / member
    with zipfile.ZipFile(path) as archive:
        out.write_bytes(archive.read(member))
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache', type=Path, default=Path.home() / '.cache/zocko/desktop-cores')
    parser.add_argument('--fetch', action='store_true', help='Fetch missing archives and pin-check before use')
    parser.add_argument('--output', type=Path, help='Keep local PPM captures')
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        system = work / 'system'
        system.mkdir()
        binary = work / 'check'
        subprocess.run(['cc', '-std=gnu11', '-O2', '-Wall', '-Wextra', '-I', NATIVE,
                        NATIVE / 'tests/smoke.c', NATIVE / 'player.c', NATIVE / 'video.c',
                        '-o', binary, '-l:libEGL.so.1', '-l:libGLESv2.so.2', '-ldl', '-lpthread', '-lm'], check=True)
        cores = [library(name, args.cache, work, args.fetch) for name in DIGEST]
        games = [(i // 2, next(iter(mod.game()['files'].items())))
                 for i, mod in enumerate((psxgame, psxmaze, ps2game, ps2ziel))]
        games.append((2, ('probe.z64', cartridge())))
        env = dict(os.environ, EGL_PLATFORM='surfaceless', LIBGL_ALWAYS_SOFTWARE='1', HOME=tmp)
        for platform, (filename, raw) in games:
            game = work / filename
            game.write_bytes(raw)
            save = work / (filename + '-save')
            save.mkdir()
            subprocess.run([binary, str(platform), cores[platform], game, system, save],
                           env=env, cwd=save, timeout=90, check=True, stdout=subprocess.DEVNULL)
            assert (save / 'checkpoint.bin').stat().st_size > 0
            if platform != 1:
                assert (save / 'cartridge.srm').stat().st_size > 0
            if args.output:
                args.output.mkdir(parents=True, exist_ok=True)
                for frame in ('title', 'game'):
                    (args.output / f'{game.stem}-{frame}.ppm').write_bytes((save / f'{frame}.ppm').read_bytes())


if __name__ == '__main__':
    main()
