"""One ZIP distribution: Android installer plus user-level Linux setup."""
import argparse
import hashlib
from io import BytesIO
from pathlib import Path
import os
import subprocess
import sys
import tempfile
from zipfile import ZipFile

APK = 'ZOCKO-0.12.55.apk'

def install():
    parser = argparse.ArgumentParser(description='GALAXIO OS 0.12.55 für den Linux-Desktop.'+(' Unter Android entpacken und die APK öffnen.' if APK else ''))
    mode = parser.add_mutually_exclusive_group()
    for flag, text in [('autostart','Für den Benutzer installieren und beim Anmelden starten'),
                       ('no-autostart','Installieren und automatischen Start ausschalten'),
                       ('uninstall','Menüeintrag und Anwendung entfernen, Profil behalten'),
                       ('verify','Enthaltene Dateien und gemeinsamen Programmcode prüfen')]:
        mode.add_argument('--'+flag, help=text,action='store_true')
    args=parser.parse_args()
    if sys.version_info<(3,9):sys.exit('Python 3.9 oder neuer erforderlich.')
    path=Path(sys.argv[0]).resolve()
    if path.name=='__main__.py':path=path.parent
    def read(name):
        if path.is_dir():return (path/name).read_bytes()
        with ZipFile(path) as archive:return archive.read(name)
    files={name:read(name) for name in ('linux/secureupdate.py','linux/update-public.pem','linux/catalog.json','linux/launcher.py','linux/pcsetup.py','linux/winegames.py','linux/heroicgames.py','linux/install.py','linux/mark.svg','web/index.html','web/starter.zip')}
    if APK:
        files[APK]=read(APK)
        with ZipFile(BytesIO(files[APK])) as apk:
            if (apk.read('assets/starter.zip')!=files['web/starter.zip'] or
                apk.read('assets/index.html')!=files['web/index.html'] or
                apk.read('assets/catalog.json')!=files['linux/catalog.json']):
                sys.exit('Unterschiedliche Versionen im Paket. Installation abgebrochen.')
    if args.verify:
        manifest=read('SHA256SUMS').decode('utf-8').splitlines()
        checked=set()
        for row in manifest:
            expected,separator,name=row.partition('  ')
            if (not separator or not name or Path(name).is_absolute() or '..' in Path(name).parts
                    or name in checked or name=='SHA256SUMS'):
                sys.exit('Ungültiger Eintrag in SHA256SUMS.')
            if path.is_dir() and not (path/name).resolve().is_relative_to(path.resolve()):
                sys.exit('Datei liegt außerhalb des Pakets.')
            if hashlib.sha256(read(name)).hexdigest()!=expected:
                sys.exit('Prüfsumme stimmt nicht für '+name)
            checked.add(name)
        if not (set(files)|{'__main__.py'}).issubset(checked):
            sys.exit('Unvollständige Prüfsummenliste.')
        if not path.is_dir():
            with ZipFile(path) as archive:
                names=archive.namelist()
                if len(names)!=len(set(names)) or set(names)!=checked|{'SHA256SUMS'}:
                    sys.exit('Inhalt stimmt nicht mit dem Verzeichnis überein.')
        print('GALAXIO OS ·',len(checked),'Dateien geprüft.', 'Android und Linux enthalten dieselbe Oberfläche.' if APK else 'Linux-Benutzerinstallation.')
        return
    if not sys.platform.startswith('linux') or hasattr(sys,'getandroidapilevel'):
        sys.exit('Dieses Hilfsprogramm ist für Linux bestimmt.')
    if os.getuid()==0:sys.exit('Bitte ohne sudo im eigenen Benutzerkonto starten.')
    with tempfile.TemporaryDirectory(prefix='zocko-') as tmp:
        base=Path(tmp)
        for name,value in files.items():
            if name==APK:continue
            target=base/name
            target.parent.mkdir(exist_ok=True)
            target.write_bytes(value)
        cmd=[sys.executable,str(base/'linux/install.py')]+sys.argv[1:]
        status=subprocess.run(cmd).returncode
        if status:sys.exit(status)
    if not args.uninstall:
        print('Öffne GALAXIO OS im Anwendungsmenü unter Spiele.')
        if not any((Path(d)/exe).is_file() for d in ('/usr/bin','/usr/local/bin',Path.home()/'.local/bin') for exe in ('chromium','chromium-browser')):
            print('Hinweis: Vor dem ersten Start bitte Chromium über die Paketverwaltung installieren.')

if __name__=='__main__':install()
