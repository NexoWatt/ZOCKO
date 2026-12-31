"""Install the private Pi 5 user-space renderer into an offline image tree."""
import hashlib
from pathlib import Path
import stat
import tarfile

HERE = Path(__file__).resolve().parent
ARCHIVE = HERE / 'pi5-arm64.tar.xz'
SHA = 'b283eebc92bb946e9a8f99584e33a4ba6cfb29a03d52bdca18b70d38ed93c0c0'
LIBS = ('libEGL_mesa.so.0', 'libGLX_mesa.so.0', 'libvulkan_broadcom.so',
        'libgallium-25.0.7.so', 'libxcb-keysyms.so.1', 'dri/v3d_dri.so',
        'dri/vc4_dri.so', 'dri/zink_dri.so')
PROBES = ('bin/glprobe', 'bin/vkprobe')
TOOLS = ('engine/pi.py', 'engine/load_workers.py', 'engine/start.py', 'zge-test')


def check(ok, item):
    if not ok:
        raise ValueError(f'ZGE build check failed for {item}')


def contents():
    paths = {'zge-mesa/' + lib for lib in (*LIBS, 'manifest.json', 'broadcom_icd.json')}
    paths.update('zge-tools/' + app for app in PROBES)
    check(not ARCHIVE.is_symlink() and ARCHIVE.is_file(), ARCHIVE)
    with ARCHIVE.open('rb') as raw:
        check(hashlib.file_digest(raw, 'sha256').hexdigest() == SHA, ARCHIVE)
        raw.seek(0)
        with tarfile.open(fileobj=raw, mode='r:xz') as tar:
            for entry in tar:
                if entry.isdir():
                    continue
                check(entry.isreg() and entry.name in paths, entry.name)
                paths.remove(entry.name)
                data = tar.extractfile(entry).read()
                if not entry.name.endswith('.json'):
                    check(data[:6] == b'\x7fELF\x02\x01' and data[18:20] == b'\xb7\x00', entry.name)
                yield entry.name, data, 0o755 if entry.name.startswith('zge-tools/') else 0o644
    check(not paths, paths)
    for name in TOOLS:
        path = HERE / name
        check(not path.is_symlink(), path)
        yield 'zge-tools/' + name, path.read_bytes(), 0o755 if name == 'zge-test' else 0o644
    for notice in sorted((HERE/'mesa/notices').rglob('*')):
        check(not notice.is_symlink(), notice)
        if notice.is_file():
            yield 'zge-mesa/' + notice.relative_to(HERE/'mesa').as_posix(), notice.read_bytes(), 0o644


def stage(target):
    for sub in ('zge-mesa', 'zge-tools'):
        (target/sub).mkdir(mode=0o755)
    for name, data, mode in contents():
        dest = target / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        with dest.open('xb') as f:
            f.write(data)
        dest.chmod(mode)


def verify(target):
    for name, expected, mode in contents():
        path = target / name
        check(path.resolve(strict=True) == path.absolute() and path.is_file(), name)
        check(stat.S_IMODE(path.stat().st_mode) == mode and path.read_bytes() == expected, name)
