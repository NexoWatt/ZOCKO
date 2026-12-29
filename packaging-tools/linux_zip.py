"""Build the signed-update compatible Linux-only ZIP independently of Android."""
import hashlib
from pathlib import Path
import subprocess
import sys
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
VERSION = '0.12.16'
FILES = ('linux/launcher.py', 'linux/install.py', 'linux/pcsetup.py', 'linux/winegames.py',
         'linux/heroicgames.py', 'linux/secureupdate.py', 'linux/update-public.pem',
         'linux/catalog.json', 'linux/mark.svg', 'linux/README.md', 'linux/RETRO.md',
         'web/index.html', 'web/starter.zip', 'LICENSE', 'SPIELE.md')


def build(folder):
    folder.mkdir(exist_ok=True, parents=True)
    target = folder/f'ZOCKO-{VERSION}.zip'
    starter = (ROOT/'packaging-tools/zip_start.py').read_text()
    marker = f"APK = 'ZOCKO-{VERSION}.apk'"
    if starter.count(marker) != 1 or f'VERSION = "{VERSION}"' not in (ROOT/'linux/launcher.py').read_text():
        raise ValueError('Abweichende Versionsnummern')
    with ZipFile(target, 'x', compression=ZIP_DEFLATED, compresslevel=9) as archive:
        archive.writestr('__main__.py', starter.replace(marker, 'APK = None'))
        for name in FILES:
            archive.write(ROOT/name, name)
        for notice in sorted((ROOT/'third-party').glob('*.txt')):
            archive.write(notice, 'third-party/'+notice.name)
        archive.writestr('SHA256SUMS', ''.join(hashlib.sha256(archive.read(name)).hexdigest()+'  '+name+'\n'
                                               for name in archive.namelist()))
    subprocess.run([sys.executable,'-I',str(target),'--verify'], check=True)
    return target


if __name__ == '__main__':
    print(build(Path(sys.argv[1]) if len(sys.argv)>1 else ROOT/'dist'))
