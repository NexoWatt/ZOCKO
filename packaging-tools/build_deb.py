"""Build the optional Debian/Raspberry Pi OS Desktop package for the shared UI."""
from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess,sys,shutil
src=Path(__file__).resolve().parents[1]
dst=Path(sys.argv[1]).resolve()
dst.parent.mkdir(parents=True,exist_ok=True)
with TemporaryDirectory() as work:
    root=Path(work)/'pkg'
    def add(name,value,mode=0o644):
        p=root/name
        p.parent.mkdir(parents=True,exist_ok=True)
        if isinstance(value,Path):shutil.copyfile(value,p)
        else:p.write_text(value,encoding='utf-8')
        p.chmod(mode)
    add('DEBIAN/control','''Package: zocko
Version: 0.4.0
Section: games
Priority: optional
Architecture: all
Maintainer: ZOCKO Development <dev@zocko.invalid>
Depends: python3 (>= 3.9), chromium | chromium-browser, xdg-utils
Recommends: zenity | kdialog
Description: ZOCKO launcher with offline games and retro emulation
 Start local game clients and cloud services from the same
 graphical interface as the Android edition. A graphical
 desktop session is required.
''')
    add('usr/share/zocko/web/index.html',src/'web/index.html')
    add('usr/share/zocko/web/starter.zip',src/'web/starter.zip')
    add('usr/share/zocko/linux/catalog.json',src/'linux/catalog.json')
    add('usr/share/zocko/linux/launcher.py',src/'linux/launcher.py')
    add('usr/share/icons/hicolor/scalable/apps/zocko.svg',src/'design/mark.svg')
    add('usr/bin/zocko','''#!/bin/sh
exec /usr/bin/python3 /usr/share/zocko/linux/launcher.py "$@"
''',0o755)
    add('usr/share/applications/zocko.desktop','''[Desktop Entry]
Type=Application
Name=ZOCKO
Exec=zocko
Comment=Spielbibliothek öffnen
Icon=zocko
Terminal=false
Categories=Game;
''')
    add('usr/share/doc/zocko/copyright',(src/'LICENSE').read_text()+'\n'+'\n'.join(p.read_text() for p in sorted((src/'third-party').glob('*.txt'))))
    subprocess.run(['dpkg-deb','--build','--root-owner-group','-Zxz',str(root),str(dst)],check=True)
