"""Pack only project sources and checked release artifacts. Never include a key."""
from pathlib import Path
import tempfile,hashlib,subprocess,sys
from zipfile import ZipFile,ZIP_DEFLATED
root=Path(__file__).resolve().parents[1]
dist=Path(sys.argv[1]).resolve()
apk='ZOCKO-0.11.10.apk'
deb='zocko_0.11.10_all.deb'
sd='ZOCKO-SD-0.11.10.zip'
out=dist/'ZOCKO-0.11.10.zip'
subprocess.run([sys.executable,'-B',str(root/'windows64/tests/check_assets.py'),str(dist/apk)],check=True)
ui=(root/'web/index.html').read_bytes()
with ZipFile(dist/apk) as az:
    assert not any(n.lower().endswith(('.apk','.xapk','.apks','.aab')) for n in az.namelist()), 'Zusatzpaket in der APK'
    assert az.testzip() is None and az.read('assets/index.html')==ui
    for key in ('pcsx_rearmed','parallel_n64','play','zockoretro','box64','winlator'):
        data=az.read(f'lib/arm64-v8a/lib{key}.so')
        assert data[:5]==b'\x7fELF\x02' and data[18:20]==b'\xb7\x00',key
    assert any(n.startswith('assets/win64/') for n in az.namelist())
    for file in ['index.html','boot.js']:
        assert az.read('assets/windows/'+file)==(root/'windows'/file).read_bytes()
    assert az.getinfo('assets/windows/boxedwine.wasm').file_size > 1000000
    assert hashlib.sha256(az.read('assets/windows/wine.zip')).hexdigest()=='68190b470ffc5147927166bb1caa061cfda7b3207d1aa4e94bef0a7401fc1415'
    assert az.read('assets/starter.zip')==(dist/sd).read_bytes()
    assert az.read('assets/catalog.json')==(root/'linux/catalog.json').read_bytes()
with tempfile.TemporaryDirectory() as td:
    subprocess.run(['dpkg-deb','-x',str(dist/deb),td],check=True)
    assert (Path(td)/'usr/share/zocko/linux/catalog.json').read_bytes()==(root/'linux/catalog.json').read_bytes()
    assert (Path(td)/'usr/share/zocko/web/starter.zip').read_bytes()==(root/'web/starter.zip').read_bytes()==(dist/sd).read_bytes()
    assert (Path(td)/'usr/share/zocko/web/index.html').read_bytes()==ui
    for module in ('launcher','pcsetup','winegames','heroicgames','secureupdate'):
        name=f'linux/{module}.py'
        assert (Path(td)/'usr/share/zocko'/name).read_bytes()==(root/name).read_bytes()
    assert (Path(td)/'usr/share/zocko/linux/update-public.pem').read_bytes()==(root/'linux/update-public.pem').read_bytes()
    assert (Path(td)/'usr/lib/zocko/update-deb').read_bytes()==(root/'linux/secureupdate.py').read_bytes()
    console={'usr/bin/zocko-session':'session.py', 'usr/share/xsessions/zocko.desktop':'zocko.desktop',
             'usr/share/zocko/linux/console/openbox.xml':'openbox.xml','usr/share/doc/zocko/console.md':'README.md'}
    for installed, source in console.items():
        assert (Path(td)/installed).read_bytes()==(root/'linux/console'/source).read_bytes()
    assert (Path(td)/'usr/bin/zocko-session').stat().st_mode & 0o111 == 0o111
allowed={'.c','.h','.json','.js','.svg','.png','.woff2','.txt','.html','.java','.xml','.css','.py','.sh','.md','.desktop'}
sources=['linux/update-public.pem','web/starter.zip','SPIELE.md','SYSTEM.md','build.py','game.js','main.js','updates.js','LICENSE','README.md','LIESMICH.txt','CONTRIBUTING.md','Makefile']
for folder in ('retro','fonts','design','android','linux','web','packaging-tools','tests','third-party','windows','windows64','nativecores'):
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
    for source in console.values():
        name='linux/console/'+source
        assert z.read(name)==(root/name).read_bytes()
print(out, out.stat().st_size, 'bytes. Shared UI SHA-256:',hashlib.sha256(ui).hexdigest())
