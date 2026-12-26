"""Append unmodified, verified upstream installers only to the local, opt-in build."""
import hashlib
from pathlib import Path
import sys
import zipfile

PINNED = {
    'gamenative': (575330553, 'f23baa74239ece5ff8cc728655ea7ef4167950f679986287b426f88da6d959c8'),
    'winlator': (157728899, '5593adf02d807874fed7a734bdc90b9bbbdd85aae1f4403c38369f17799630dc'),
}


def embed(base, source, mode="full"):
    if mode not in ("full","handheld"):
        raise ValueError("Unbekannte APK-Variante")
    source = Path(source)
    java = (Path(__file__).parent / 'src/org/zocko/launcher/PcInstaller.java').read_text('utf-8')
    with zipfile.ZipFile(base, 'a', compression=zipfile.ZIP_STORED) as out:
        for name, (size, digest) in PINNED.items():
            if mode == "handheld" and name != "winlator":
                continue
            entry = 'assets/pc/' + name + '.apk'
            if entry in out.namelist() or digest not in java or str(size) not in java:
                raise ValueError('Prüfdaten der PC-Komponenten sind inkonsistent.')
            path = source / (name + '.apk')
            if not path.is_file() or path.stat().st_size != size:
                raise ValueError('Unerwartete Größe von ' + path.name)
            total = 0
            hasher = hashlib.sha256()
            with path.open('rb') as src, out.open(entry, 'w') as dst:
                for block in iter(lambda: src.read(1024 * 1024), b''):
                    total += len(block)
                    if total > size:
                        raise ValueError(path.name)
                    hasher.update(block)
                    dst.write(block)
            if total != size or digest != hasher.hexdigest():
                raise ValueError('Falsche Prüfsumme von ' + path.name)
            print('Geprüft und eingebettet', path.name, size)


if __name__ == '__main__':
    embed(*sys.argv[1:])
