"""Offline checks for pinned cores, optionally running the APK adapter on Android ARM64 Bionic."""
import argparse
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

import prepare
from probe_n64 import cartridge

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'packaging-tools'))
import sd_pack


def stage(cache, output):
    subprocess.run([sys.executable, '-B', str(prepare.HERE / 'prepare.py'),
                    str(output), '--cache', str(cache), '--offline'], check=True)
    for name in prepare.CORES:
        assert (output / f'lib{name}.so').exists()
    # An untrusted update must fail even when the expected filename is unchanged.
    damaged = output / 'play.zip'
    damaged.write_bytes(b'Not the pinned archive')
    try:
        prepare.obtain(output, damaged.name, '', prepare.CORES['play']['archive_sha256'], True)
    except ValueError:
        pass
    else:
        raise AssertionError('Modified cache accepted')


def run_arm64(args, work):
    native = ROOT / 'android/native'
    cc = args.ndk / 'toolchains/llvm/prebuilt/linux-x86_64/bin/aarch64-linux-android26-clang'
    executable = work / 'check'
    subprocess.run([str(cc), '-O2', '-std=gnu11', '-I', str(native),
                    str(prepare.HERE / 'arm64.c'), str(native / 'player.c'),
                    '-ldl', '-llog', '-lm', '-o', str(executable)], check=True)
    cores = {'psx': (0, 'pcsx_rearmed'), 'ps2': (1, 'play'), 'n64': (2, 'parallel_n64')}
    tests = [(platform, name, card['files'][name]) for platform, card, name, _ in sd_pack.programs()]
    tests.append(('n64', 'bars.z64', cartridge()))
    for platform, filename, data in tests:
        index, core = cores[platform]
        rom = work / filename
        rom.write_bytes(data)
        save = work / (filename + '-save')
        save.mkdir()
        print(filename, flush=True)
        subprocess.run([args.qemu, '-L', str(args.bionic), '-E',
                        f'LD_LIBRARY_PATH={args.bionic}/system/lib64', str(executable), str(index),
                        str(work / f'lib{core}.so'), str(rom), str(save)], timeout=120, check=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache', type=Path, default=prepare.DEFAULT_CACHE)
    parser.add_argument('--bionic', type=Path, help='Android ARM64 test root with system/bin/linker64 and system/lib64')
    parser.add_argument('--qemu', default='qemu-aarch64')
    parser.add_argument('--ndk', type=Path, default=os.getenv('ANDROID_NDK_HOME'))
    options = parser.parse_args()
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        stage(options.cache, folder)
        if options.bionic:
            options.bionic = options.bionic.resolve()
            if not options.ndk:
                parser.error('Set ANDROID_NDK_HOME or --ndk')
            run_arm64(options, folder)
