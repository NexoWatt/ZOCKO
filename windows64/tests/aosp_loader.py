"""Optional ARM64 user-mode loader test. Requires QEMU and an extracted AOSP API 31 userspace."""
import argparse
from pathlib import Path
import tempfile
import subprocess
from zipfile import ZipFile

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('apk', type=Path)
parser.add_argument('--qemu', required=True, type=Path)
parser.add_argument('--aosp', required=True, type=Path, help='Directory containing system/bin/linker64 and system/lib64')
args = parser.parse_args()
aosp = args.aosp.resolve()
with ZipFile(args.apk) as apk, tempfile.TemporaryDirectory() as work:
    root = Path(work)
    libdir = root / 'libs'
    libdir.mkdir()
    box = root / 'libbox64.so'
    box.write_bytes(apk.read('lib/arm64-v8a/libbox64.so'))
    box.chmod(0o500)
    for line in apk.read('assets/win64/libs.txt').decode().splitlines():
        alias, source = line.split('=',1)
        dest = libdir / alias
        if not dest.resolve().is_relative_to(libdir):
            raise ValueError(alias)
        dest.parent.mkdir(parents=True,exist_ok=True)
        dest.write_bytes(apk.read('lib/arm64-v8a/'+source))
    winezip = root / 'wine.zip'
    winezip.write_bytes(apk.read('assets/win64/wine.zip'))
    with ZipFile(winezip) as wine:
        for path in ('bin/wineserver', 'lib/wine/x86_64-unix/wine', 'lib/wine/x86_64-unix/ntdll.so'):
            output = root / path
            output.parent.mkdir(parents=True,exist_ok=True)
            output.write_bytes(wine.read(path))
            output.chmod(0o500)
    (root/'bin/wine').symlink_to('../lib/wine/x86_64-unix/wine')
    env = [str(args.qemu.resolve()), '-L', str(aosp),
           '-E', f'LD_LIBRARY_PATH={libdir}:{aosp}/system/lib64',
           '-E', 'BOX64_DYNAREC=0', '-E', f'HOME={root}', '-E', f'PATH={root}/bin', str(box)]
    for program, expected in (('', 'Box64 arm64 v0.4.2'), ('wine', 'wine-11.0'), ('wineserver', 'Wine 11.0')):
        command = env + ([str(root / 'bin' / program)] if program else []) + ['--version']
        result = subprocess.run(command, cwd=root, env={}, capture_output=True, timeout=30, text=True)
        if result.returncode or expected not in (result.stdout + result.stderr):
            raise RuntimeError(result.stdout + result.stderr)
        print('OK', expected)
    print('Loader versions only. Application startup and the Android display need device testing.')
