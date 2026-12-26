"""Pack only project sources and checked release artifacts. Never include a key."""
from pathlib import Path
import tempfile,hashlib,subprocess,sys
from zipfile import ZipFile,ZIP_DEFLATED
root=Path(__file__).resolve().parents[1]
dist=Path(sys.argv[1]).resolve()
apk='ZOCKO-0.4.1.apk'
deb='zocko_0.4.1_all.deb'
sd='ZOCKO-SD-0.4.1.zip'
out=dist/'ZOCKO-0.4.1.zip'
ui=(root/'web/index.html').read_bytes()
with ZipFile(dist/apk) as az:
    assert az.testzip() is None and az.read('assets/index.html')==ui
    assert az.read('assets/starter.zip')==(dist/sd).read_bytes()
    assert az.read('assets/catalog.json')==(root/'linux/catalog.json').read_bytes()
with tempfile.TemporaryDirectory() as td:
    subprocess.run(['dpkg-deb','-x',str(dist/deb),td],check=True)
    assert (Path(td)/'usr/share/zocko/linux/catalog.json').read_bytes()==(root/'linux/catalog.json').read_bytes()
    assert (Path(td)/'usr/share/zocko/web/starter.zip').read_bytes()==(root/'web/starter.zip').read_bytes()==(dist/sd).read_bytes()
    assert (Path(td)/'usr/share/zocko/web/index.html').read_bytes()==ui
    assert (Path(td)/'usr/share/zocko/linux/launcher.py').read_bytes()==(root/'linux/launcher.py').read_bytes()
allowed={'.c','.h','.json','.js','.svg','.png','.woff2','.txt','.html','.java','.xml','.css','.py','.sh','.md'}
sources=['web/starter.zip','SPIELE.md','build.py','game.js','main.js','updates.js','LICENSE','README.md','LIESMICH.txt','CONTRIBUTING.md','Makefile']
for folder in ('retro','fonts','design','android','linux','web','packaging-tools','tests','third-party'):
    for path in sorted((root/folder).rglob('*')):
        if path.is_file() and not path.is_symlink() and path.suffix in allowed and not {'build','__pycache__','.idea','.gradle'}.intersection(path.parts):
            sources.append(str(path.relative_to(root)))
with ZipFile(out,'w',compression=ZIP_DEFLATED,compresslevel=9) as z:
    for binary in [apk,deb,sd]:z.write(dist/binary,binary)
    z.write(root/'packaging-tools/zip_start.py','__main__.py')
    for s in sources:z.write(root/s,s)
    z.writestr('SHA256SUMS',''.join(hashlib.sha256(z.read(n)).hexdigest()+'  '+n+'\n' for n in z.namelist()))
with ZipFile(out) as z:
    assert z.testzip() is None
print(out, out.stat().st_size, 'bytes. Shared UI SHA-256:',hashlib.sha256(ui).hexdigest())
