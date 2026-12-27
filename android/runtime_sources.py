"""Bundle the verified Winlator subset, ZOCKO adapters and runtime notices from a built APK."""
import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import tempfile
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
GUIDE = """# ZOCKO · Android · Quellen der Windows-Integration

Dieses Begleitarchiv enthält die von ZOCKO ausgewählten Winlator-Quellen mit
Lizenztext, die Anpassungen und Build-Skripte, den eigenen Android-Adapter
und die Lizenzhinweise der ausgelieferten APK. Die Integritätsliste der
Dateien im APK-Archiv steht in APK-INHALT.sha256. Die Prüfsumme der gesamten
signierten APK steht in APK.sha256.

## Nachbauen

1. Verwende den zum Release gehörenden Tag aus https://github.com/NexoWatt/ZOCKO.
2. Setze ZOCKO_WIN64_CACHE auf den absoluten Pfad zu diesem entpackten
   Begleitarchiv. Der Ordner winlator/ enthält die unveränderten Quelldateien.
   windows64/sources.json bindet jede Datei an ihren SHA-256-Wert.
   windows64/server.py erzeugt daraus die in der APK kompilierten Varianten.
3. Das separate ZOCKO-Android-Kerne.zip enthält die Libretro-Kerne mit ihren
   jeweiligen Quellständen. Entpacke es und setze ZOCKO_CORE_CACHE auf den
   absoluten Pfad zu diesem zweiten Verzeichnis.
4. Befolge android/UPDATES.md im Projekt. Für einen privaten Test genügt
   make android mit Android SDK, NDK, JDK, Python, zip und zstd. Der erste
   Build benötigt für weitere Komponenten einen Internetzugang.

## Externe Laufzeiten

Die Bezugsquellen der Binärpakete und die erwarteten Prüfsummen stehen in
windows/prepare.py und windows64/prepare.py. windows/SOURCES.txt enthält
die Revisionen für Boxedwine und Wine sowie die Rezepte für den Aufbau
des Tiny-Core-Dateisystems. windows64/SOURCES.txt führt Box64, Proton Wine,
Winlator und die Bionic-Abhängigkeiten auf. windows64/libmap.json ordnet
die Bionic-Bibliotheken ihren Originaldateien zu.

Dieses Archiv enthält keine vollständigen Quellarchive der externen Wine-,
Tiny-Core- und Bionic-Distributionen. Vor einer öffentlichen Weitergabe
müssen die genauen Quellen und Lizenztexte der mitgelieferten Komponenten
geprüft und nach Bedarf gesondert bereitgestellt werden.
"""


def checksum(stream):
    digest = hashlib.sha256()
    for part in iter(lambda: stream.read(1024 * 1024), b''):
        digest.update(part)
    return digest.hexdigest()


def build(cache, apk, output):
    entries = {'LIESMICH.md': GUIDE.encode()}
    pins = json.loads((ROOT / 'windows64/sources.json').read_text())
    for name, digest in pins.items():
        path = PurePosixPath(name)
        if path.is_absolute() or '..' in path.parts or '\\' in name:
            raise ValueError(name)
        data = (cache / 'winlator' / path).read_bytes()
        if hashlib.sha256(data).hexdigest() != digest:
            raise ValueError(f'Abweichende Winlator-Quelle {name}')
        entries['winlator/' + name] = data
    for name in ('LICENSE', 'android/AndroidManifest.xml', 'android/build.sh', 'android/ci-build.sh',
                 'android/runtime_sources.py', 'android/UPDATES.md', 'android/WINDOWS.md',
                 'android/native/build.sh', 'windows64/libmap.json', 'windows64/sources.json'):
        entries[name] = (ROOT / name).read_bytes()
    for directory, patterns in [('windows', ('*.txt', '*.py', '*.js', '*.html', '*.md')),
                                ('windows64', ('*.txt', '*.py', '*.java', '*.md')),
                                ('android/native', ('*.h', '*.c')),
                                ('android/src/org/zocko/launcher', ('*.java',))]:
        for pattern in patterns:
            for path in (ROOT / directory).glob(pattern):
                entries[path.relative_to(ROOT).as_posix()] = path.read_bytes()
    with apk.open('rb') as binary:
        entries['APK.sha256'] = f'{checksum(binary)}  {apk.name}\n'.encode()
    with ZipFile(apk) as package:
        members = [item.filename for item in package.infolist() if not item.is_dir()]
        if len(set(members)) != len(members):
            raise ValueError('Doppelter APK-Eintrag')
        files = []
        for name in sorted(members):
            with package.open(name) as part:
                files.append(f'{checksum(part)}  {name}\n')
            if name.startswith(('assets/windows/licenses/', 'assets/win64/', 'assets/licenses/')) and (
                    name.endswith('.txt') or name == 'assets/licenses/LICENSE'):
                if '..' in name.split('/') or '\\' in name:
                    raise ValueError(name)
                entries[name] = package.read(name)
        entries['APK-INHALT.sha256'] = ''.join(files).encode()
        for src, dst in [('windows64/SOURCES.txt','assets/win64/SOURCES.txt'),
                         ('windows/SOURCES.txt','assets/windows/licenses/SOURCES.txt'),
                         ('winlator/LICENSE','assets/win64/Winlator-LGPL.txt')]:
            if entries[src] != entries[dst]:
                raise ValueError(f'Veraltete Lizenzdatei {dst}')
    entries['SHA256SUMS'] = ''.join(
        f'{hashlib.sha256(data).hexdigest()}  {name}\n' for name, data in sorted(entries.items())
    ).encode()
    with tempfile.TemporaryDirectory(dir=output.parent) as temp:
        dest = Path(temp) / 'archive.zip'
        with ZipFile(dest, 'w') as archive:
            for name, data in sorted(entries.items()):
                archive.writestr(ZipInfo(name), data, compress_type=ZIP_DEFLATED)
        dest.replace(output)
    print(output, len(entries), 'Dateien')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('apk', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--cache', type=Path, default=os.getenv('ZOCKO_WIN64_CACHE', Path.home()/'.cache/zocko/win64'))
    args = parser.parse_args()
    if args.apk.suffix != '.apk' or args.output.suffix != '.zip':
        parser.error('Erwarte Eingabe.apk und Ausgabe.zip')
    build(args.cache, args.apk, args.output)
