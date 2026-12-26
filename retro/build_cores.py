"""Normal builds use verified offline assets. --rebuild is for maintainers only."""
import argparse
import base64
import gzip
import hashlib
from pathlib import Path
import re
import shutil
import subprocess
import tarfile
import tempfile
import urllib.request
from concurrent.futures import ThreadPoolExecutor

HERE = Path(__file__).resolve().parent
SOURCES = {
    'wasi': ('https://github.com/WebAssembly/wasi-sdk/releases/download/wasi-sdk-25/wasi-sdk-25.0-x86_64-linux.tar.gz',
             '52640dde13599bf127a95499e61d6d640256119456d1af8897ab6725bcf3d89c'),
    'origin': ('https://codeload.github.com/mgba-emu/mgba/tar.gz/refs/tags/0.10.5',
               '91d6fbd32abcbdf030d58d3f562de25ebbc9d56040d513ff8e5c19bee9dacf14'),
    'sms': ('https://codeload.github.com/ITotalJustice/TotalSMS/tar.gz/8b51c351bc99677d0262d93c5ea575722071e17b',
            'ed707587ddf735ad38339ce19060697ed67f0e43c8b3b5b8eff20928703bd167'),
}
DIGESTS = {
    'mgba': 'f249c78e8eaefcb7ab11ff8e871d802588643b0c7a1134041198b277726d7e22',
    'sms': '67d2fdabb5c05ae8680afe0d003b630a73f0ae3e06d03791534948544bbe49de',
}


def script():
    """Embed bounded WASM modules as base64, ready for the single-file player."""
    text = (HERE / 'cores.js').read_text(encoding='utf-8')
    for core, digest in DIGESTS.items():
        packed = (HERE / 'vendor' / (core + '.wasm.txt')).read_bytes().strip()
        module = gzip.decompress(base64.b64decode(packed, validate=True))
        if hashlib.sha256(module).hexdigest() != digest:
            raise ValueError(f'Unexpected module digest for {core}')
        text = text.replace(f'__ZOCKO_{core.upper()}_BASE64__', base64.b64encode(module).decode('ascii'))
    return text


def extract(folder, name, archives):
    url, digest = SOURCES[name]
    if archives:
        archive = archives / (name + '.tgz')
    else:
        archive = folder / (name + '.tgz')
        urllib.request.urlretrieve(url, archive)
    if hashlib.sha256(archive.read_bytes()).hexdigest() != digest:
        raise ValueError(f'Unexpected source digest for {name}')
    with tarfile.open(archive, 'r:gz') as package:
        root = package.getmembers()[0].name.split('/')[0]
        package.extractall(folder, filter='data')
    (folder / root).rename(folder / name)


def mgba_sources(folder):
    for part in ('arm', 'core', 'gb', 'gba', 'sm83', 'util'):
        root = Path('origin/src') / part
        cmake = (folder / root / 'CMakeLists.txt').read_text()
        for block in re.findall(r'set\((?:BASE_)?SOURCE_FILES([^)]*)\)', cmake):
            for source in block.split():
                if not source.startswith(('..', '$')):
                    yield str(root / source)
    for source in ('util/memory.c', 'util/vfs/vfs-mem.c', 'util/vfs/vfs-fifo.c',
                   'third-party/blip_buf/blip_buf.c', 'third-party/inih/ini.c'):
        yield 'origin/src/' + source
    yield 'mgba.c'


def compile_cores(folder):
    for core in DIGESTS:
        shutil.copyfile(HERE / (core + '.c'), folder / (core + '.c'))

    def clang(*args):
        subprocess.run(['wasi/bin/clang', *args], cwd=folder, check=True)

    def obj(source):
        output = source.replace('/', '_') + '.o'
        clang('-std=gnu11', '-O3', '-DNDEBUG', '-DMGBA_STANDALONE', '-DM_CORE_GBA', '-DM_CORE_GB',
              '-DMINIMAL_CORE=2', '-DDISABLE_THREADING', '-D_GNU_SOURCE', '-DHAVE_LOCALE',
              '-D_WASI_EMULATED_SIGNAL', '-DHAVE_STRDUP', '-DHAVE_STRNDUP', '-DHAVE_STRLCPY',
              '-DHAVE_LOCALTIME_R', '-Iorigin/include', '-Iorigin/src',
              '-Wno-incompatible-function-pointer-types', '-c', source, '-o', output)
        return output

    link = ['-mexec-model=reactor', '-Wl,--strip-all', '-Wl,-z,stack-size=1048576']
    with ThreadPoolExecutor(6) as pool:
        objects = list(pool.map(obj, mgba_sources(folder)))
    clang(*link, *objects, '-lwasi-emulated-signal', '-Wl,--max-memory=167772160', '-o', 'mgba.wasm')
    sms = ['sms/src/core/sms' + suffix + '.c' for suffix in
           ('', '_bus', '_z80', '_joypad', '_psg', '_vdp', '_rom_database')]
    clang(*link, '-std=gnu11', '-O3', '-DSMS_PIXEL_WIDTH=32', '-DNDEBUG', '-DSMS_DEBUG=0',
          '-Isms/src/core', 'sms.c', *sms, '-Wl,--max-memory=8388608', '-o', 'sms.wasm')
    for core in DIGESTS:
        code = (folder / (core + '.wasm')).read_bytes()
        print(core, hashlib.sha256(code).hexdigest())
        packed = base64.b64encode(gzip.compress(code, compresslevel=9, mtime=0))
        (HERE / 'vendor' / (core + '.wasm.txt')).write_bytes(packed + b'\n')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rebuild', action='store_true', help='Fetch pinned sources and build using WASI SDK on x86-64 Linux')
    parser.add_argument('--archives', type=Path, help='Use local wasi.tgz, origin.tgz and sms.tgz')
    parser.add_argument('--blip', type=Path, help='Use a modified blip_buf.c when relinking')
    args = parser.parse_args()
    if args.rebuild:
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work)
            for name in SOURCES:
                extract(folder, name, args.archives)
            if args.blip:
                shutil.copyfile(args.blip, folder / 'origin/src/third-party/blip_buf/blip_buf.c')
            compile_cores(folder)
    else:
        script()
