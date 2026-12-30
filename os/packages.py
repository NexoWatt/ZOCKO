#!/usr/bin/env python3
"""Bootstrap pinned apk-tools, verify Alpine's signatures and unpack with no root privileges."""
import concurrent.futures,hashlib,os,re,subprocess as sp,sys
from pathlib import Path
src=Path(__file__).resolve().parent
cache=Path(sys.argv[1]).absolute()
arch=sys.argv[2]
assert arch in ('x86_64','aarch64')
root=cache/arch
repo=cache/'repo'
url='https://dl-cdn.alpinelinux.org/alpine/v3.25/'
keys=cache/'keys'
keys.mkdir(parents=True,exist_ok=True)
def get(path,rel,digest=None,size=None):
    path.parent.mkdir(parents=True,exist_ok=True)
    def valid(p):
        return p.is_file() and (size is None or p.stat().st_size==size) and (
            not digest or hashlib.sha256(p.read_bytes()).hexdigest()==digest)
    if not valid(path):
        tmp=path.with_suffix('.partial')
        sp.run(['curl','-fsSL','--max-time','360','--retry','3','-o',str(tmp),url+str(rel)],check=True)
        if not valid(tmp):raise ValueError(f'Bad download: {rel}')
        os.replace(tmp,path)
def untar(path,name):
    return sp.check_output(['tar','-xzOf',str(path),name],stderr=sp.DEVNULL)
tool=cache/'apk-tools-static-3.0.15-r0.apk'
get(tool,'main/x86_64/'+tool.name,'c8e69649c92eb79df9c09dc3be25b7ff7b6c6996cd42880319a2d61f56425a67')
apk=cache/'apk.static'
apk.write_bytes(untar(tool,'sbin/apk.static'));apk.chmod(0o755)
for cpu,digest in [('x86_64','7da53029da16114e6879e074b59ef3f5a8aab42c01865b91c35f3715d3fd6afb'),
                   ('aarch64','10cfb313ba016bab63c3f1bbe82562835489c466ff3f72672dbb2ae2c114ef9c')]:
    key=cache/f'keys-{cpu}.apk'
    get(key,f'main/{cpu}/alpine-keys-2.6-r0.apk',digest)
    sp.run(['tar','-xzf',str(key),'--strip-components=3','-C',str(keys),'etc/apk/keys/'],check=True,stderr=sp.DEVNULL)
sources=cache/'repos'
sources.write_text(''.join(f'{repo}/{r}\n' for r in ('main','community')))
for r in ['main','community']:
    index=repo/r/arch/'APKINDEX.tar.gz'
    get(index,index.relative_to(repo))
root.mkdir(exist_ok=True)
cmd=[str(apk),'--root',str(root),'--no-scripts','--usermode','--arch',arch,'--keys-dir',str(keys),
     '--repositories-file',str(sources),'--no-network']
# Create the empty APK database before the read-only simulation.
if not (root/'lib/apk/db/installed').exists():
    sp.run(cmd+['add','--initdb'],check=True)
wanted=(src/'pkgs').read_text().split()+(src/('pkgs.'+arch)).read_text().split()
# Resolve optional Alpine games without installing them. The Pi offline
# installer for Kipu & Taro is verified and staged separately by stage.py.
sys.path.insert(0, str(src / "menu"))
from native_games import GAMES
optional = sorted({pkg for game in GAMES.values() for pkg in game.packages})
sp.run(cmd+['add','--simulate',*optional],check=True,stdout=sp.DEVNULL)
listing=sp.check_output(cmd+['add','--simulate',*wanted],text=True)
available={}
for r in ['main','community']:
    index=repo/r/arch/'APKINDEX.tar.gz'
    for block in untar(index,'APKINDEX').decode().split('\n\n'):
        d={line[:1]:line[2:] for line in block.splitlines() if len(line)>2}
        if 'P' in d:available[d['P'],d['V']]=(r,int(d['S']))
def fetch(pkg):
    name,v=pkg
    if not re.fullmatch(r'[a-zA-Z0-9._+~-]+',name+v):raise ValueError(name)
    r,n=available[pkg]; f=repo/r/arch/f'{name}-{v}.apk'
    get(f,f.relative_to(repo),size=n)
jobs=sorted(re.findall(r'Installing ([^ ]+) \(([^)]+)\)',listing),key=lambda p:-available[p][1])
with concurrent.futures.ThreadPoolExecutor(10) as pool:list(pool.map(fetch,jobs))
sp.run(cmd+['add',*wanted],check=True)

# Compiler headers only. Kept outside of both the APK database and the image.
development = {"musl-dev", "openssl-dev", "libstdc++-dev", "qt5-qtbase-dev"}
inputs = sorted(pair for pair in available if pair[0] in development)
if len(inputs) != len(development):
    raise ValueError("Missing or ambiguous Remote Play development packages")
with concurrent.futures.ThreadPoolExecutor(4) as pool:
    list(pool.map(fetch, inputs))
(cache / ("ps-headers-" + arch)).write_text("".join(
    f"{available[name,version][0]}/{arch}/{name}-{version}.apk\n" for name,version in inputs))
