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
Version: 0.12.54
Section: games
Priority: optional
Architecture: all
Maintainer: GALAXIO OS Development <dev@zocko.invalid>
Depends: python3 (>= 3.9), chromium | chromium-browser, xdg-utils, openssl, pkexec, ca-certificates
Recommends: zenity | kdialog, openbox, dbus-user-session | dbus-x11, lxpolkit
Description: GALAXIO OS launcher and optional X11 gaming session
 Start local game clients and cloud services from the same
 graphical interface as the Android edition. Use the existing
 desktop or select the Openbox session at an X11 login screen.
''')
    add('usr/share/zocko/web/index.html',src/'web/index.html')
    add('usr/share/zocko/web/starter.zip',src/'web/starter.zip')
    add('usr/share/zocko/linux/catalog.json',src/'linux/catalog.json')
    for module in ('launcher','pcsetup','winegames','heroicgames','secureupdate'):
        add(f'usr/share/zocko/linux/{module}.py',src/f'linux/{module}.py')
    add('usr/share/zocko/linux/update-public.pem',src/'linux/update-public.pem')
    add('usr/lib/zocko/update-deb',src/'linux/secureupdate.py',0o755)
    add('usr/share/icons/hicolor/scalable/apps/zocko.svg',src/'design/mark.svg')
    console=src/'linux/console'
    add('usr/bin/zocko-session',console/'session.py',0o755)
    add('usr/share/xsessions/zocko.desktop',console/'zocko.desktop')
    add('usr/share/zocko/linux/console/openbox.xml',console/'openbox.xml')
    add('usr/share/doc/zocko/console.md',console/'README.md')
    add('usr/bin/zocko','''#!/bin/sh
exec /usr/bin/python3 /usr/share/zocko/linux/launcher.py "$@"
''',0o755)
    add('usr/share/applications/zocko.desktop','''[Desktop Entry]
Type=Application
Name=GALAXIO OS
Exec=zocko
Comment=Spielbibliothek öffnen
Icon=zocko
Terminal=false
Categories=Game;
''')
    add('usr/share/doc/zocko/copyright',(src/'LICENSE').read_text()+'\n'+'\n'.join(p.read_text() for p in sorted((src/'third-party').glob('*.txt'))))
    subprocess.run(['dpkg-deb','--build','--root-owner-group','-Zxz',str(root),str(dst)],check=True)
