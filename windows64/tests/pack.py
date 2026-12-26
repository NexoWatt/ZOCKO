"""Generate the optional offline setup check with MinGW-w64 or Clang and GNU binutils."""
from pathlib import Path
import tempfile
import subprocess
from zipfile import ZipFile, ZIP_DEFLATED
import argparse

parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('output',type=Path)
parser.add_argument('--mingw-lib',type=Path)
args=parser.parse_args()
source=Path(__file__).with_name('x64check.c')
with tempfile.TemporaryDirectory() as raw, ZipFile(args.output,'w',ZIP_DEFLATED) as z:
    for name in ('Setup64','Test64'):
        temp=Path(raw)
        exe=temp/(name+'.exe')
        flags=['-ffreestanding','-Os','-mno-red-zone','-fno-pie','-fno-stack-protector','-fno-asynchronous-unwind-tables','-fno-ident']
        if name=='Setup64':
            flags.append('-DSETUP')
        if args.mingw_lib:
            subprocess.run(['clang','--target=x86_64-w64-windows-gnu',*flags,'-c',source,'-o',temp/'probe.obj'],check=True)
            subprocess.run(['ld','-mi386pep','--subsystem','windows','--no-insert-timestamp','-s','-e','entry',
                '-o',exe,temp/'probe.obj','-L'+str(args.mingw_lib),'-luser32','-lkernel32'],check=True)
        else:
            subprocess.run(['x86_64-w64-mingw32-gcc',*flags,'-mwindows','-nostdlib',
                 '-Wl,-e,entry,--no-insert-timestamp','-s',source,'-o',exe,'-luser32','-lkernel32'],check=True)
        z.write(exe,exe.name)
    z.write(source,source.name)
    z.writestr('LIESMICH.txt',"""ZOCKO 0.10.0 · Optionaler 64-Bit-Funktionstest

Importiere die komplette ZIP in ZOCKO unter Apps → PC-Spiele.
Starte Setup64.exe. Das Testprogramm kopiert Test64.exe nach C:\\ZockoTest64
im virtuellen Windows und meldet das Ergebnis. Bestätige die Meldung,
kehre zu ZOCKO zurück und öffne im selben Eintrag die installierte Test64.exe
unter „Spielen“. Eine zweite Meldung bestätigt den 64-Bit-Start.
Über „Spiel entfernen“ löschst du das Testpaket samt virtuellem Laufwerk.

Dieses Paket enthält zwei eigene Windows-Programme und den zugehörigen Quellcode.
Es sind weder ein Konto noch ein Spiel erforderlich. Nur für den Import in ZOCKO.
""".encode())
