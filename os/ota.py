"""Privileged OS updater. No client-supplied path, URL or shell command."""
import contextlib
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import struct
import subprocess as sp
import tempfile
import threading
import time
import urllib.parse
import urllib.request
import zipfile

import slots

ARCH = os.uname().machine
BOOT = Path("/media/zocko")
STATE = Path("/data/ota")
KEY = Path(__file__).with_name("update-public.pem")
API = "https://api.github.com/repos/NexoWatt/ZOCKO/releases?per_page=30"
RELEASES = "https://github.com/NexoWatt/ZOCKO/releases/download/"
GITHUB = {"github.com","release-assets.githubusercontent.com","objects.githubusercontent.com"}
MIB = slots.MIB

class Failure(Exception):
    pass

def check(ok, message="Unpassendes Paket oder Startmedium."):
    if not ok:
        raise Failure(message)

class Redirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        url=urllib.parse.urlsplit(newurl)
        check(url.scheme=="https" and url.netloc in GITHUB, "Unzulässiges Downloadziel.")
        return super().redirect_request(req,fp,code,msg,headers,newurl)

def remote(url):
    req=urllib.request.Request(url,headers={"User-Agent":"ZOCKO-OS/"+slots.VERSION})
    return urllib.request.build_opener(Redirects()).open(req, timeout=30)

def numeric(v):
    return tuple(int(i) for i in v.split("."))

def select(items, beta, arch):
    check(type(items) is list)
    choices=[]
    for r in items:
        if not isinstance(r,dict) or r.get("draft") is not False or r.get("prerelease") not in ([True,False] if beta else [False]):
            continue
        tag=r.get("tag_name","")
        if not re.fullmatch(r"v?(?:0|[1-9]\d{0,7})(?:\.(?:0|[1-9]\d{0,7})){2}", tag, re.ASCII):
            continue
        v=tag.lstrip("v")
        if numeric(v)<=numeric(slots.VERSION): continue
        name=slots.name(arch,v)
        pair=[]
        for file in (name,name+".sig"):
            rows=[a for a in r.get("assets",[]) if a.get("name")==file and a.get("state")=="uploaded"]
            if len(rows)!=1: break
            a=rows[0]
            if (a.get("browser_download_url")!=RELEASES+tag+"/"+file or
                type(a.get("size")) is not int or not 0<a["size"]<= (4096 if pair else 1153*MIB)):
                break
            pair.append(a)
        if len(pair)==2: choices.append((numeric(v),v,pair))
    return max(choices,key=lambda a:a[0])[1:] if choices else None

def fetch(asset,path,progress):
    expected=asset["size"]
    count=0
    digest=hashlib.sha256()
    with remote(asset["browser_download_url"]) as src, path.open("xb") as f:
        while chunk:=src.read(MIB):
            count+=len(chunk)
            check(count<=expected)
            f.write(chunk)
            digest.update(chunk)
            progress(100*count//expected)
    check(count==expected, "Download unvollständig.")
    if asset.get("digest"):
        check(asset["digest"]=="sha256:"+digest.hexdigest(),"Prüfsumme falsch.")

def verify(path,sig,key=KEY):
    result=sp.run(["openssl","dgst","-sha256","-verify",str(key),"-signature",str(sig),str(path)],
                  stdin=sp.DEVNULL,stdout=sp.DEVNULL,stderr=sp.DEVNULL,timeout=240)
    check(result.returncode==0,"Update-Signatur ungültig. Installation abgebrochen.")

def layout(mbr,sectors,tag,arch):
    check(mbr[510:]==b"\x55\xaa" and tag==slots.marker(arch).encode())
    for i,(start,size,typ) in enumerate(slots.PARTS):
        kind,offset,length=struct.unpack_from("<B3xII",mbr,450+16*i)
        check(kind==typ and offset==start*2048 and length+offset<=sectors)
        check(length>=size*2048 if i==3 else length==size*2048)
    return length, min(sectors,2**32-2048)//2048*2048-offset

def devices():
    disk=Path("/run/disk").read_text().strip()
    check(re.fullmatch(r"(?:[sv]d[a-z]+|xvd[a-z]+|mmcblk\d+|nvme\d+n\d+)",disk))
    raw=Path("/dev")/disk
    prefix=str(raw)+("p" if disk[-1].isdigit() else "")
    check(prefix==Path("/run/medium").read_text().strip() and stat.S_ISBLK(raw.lstat().st_mode))
    sector=Path("/sys/block")/disk
    check((sector/"queue/logical_block_size").read_text().strip()=="512")
    with raw.open("rb") as f:
        mbr=f.read(512)
        f.seek(2047*512)
        current,maximum=layout(mbr,int((sector/"size").read_text()),f.read(32),ARCH)
    active=Path("/run/slot").read_text().strip()
    check(active in slots.SLOTS)
    parts={i:Path(prefix+str(i)) for i in range(1,5)}
    for i,p in parts.items():
        check(stat.S_ISBLK(p.lstat().st_mode))
        sysdev=sector/p.name
        check(int((sysdev/"start").read_text())==slots.PARTS[i-1][0]*2048)
        check(int((sysdev/"size").read_text())==(current if i==4 else slots.PARTS[i-1][1]*2048))
    for mount,i in [(BOOT,1),(Path("/"),slots.SLOTS[active]),(Path("/data"),4)]:
        check(mount.stat().st_dev==parts[i].stat().st_rdev)
    return raw,parts,active,current,maximum

def grow():
    raw,parts,active,current,maximum=devices()
    check(maximum>=current)
    if maximum>current:
        # Change only the length of partition 4, never its offset or the boot code.
        with raw.open("r+b",buffering=0) as f:
            f.seek(446+16*3+12)
            check(f.read(4)==struct.pack("<I",current))
            f.seek(-4,1)
            check(f.write(struct.pack("<I",maximum))==4)
            os.fsync(f.fileno())
        sp.run(["/usr/sbin/partx","-u","--nr","4",str(raw)],check=True,timeout=30)
        devices()
    sp.run(["/usr/sbin/resize2fs",str(parts[4])],check=True,timeout=300)
    os.sync()

@contextlib.contextmanager
def writable():
    def remount(mode):
        sp.run(["mount","-o","remount,"+mode+",noexec,nodev,nosuid",str(BOOT)],check=True,timeout=30)
    remount("rw")
    try:
        yield
    finally:
        os.sync()
        remount("ro")

def write(path,data,overwrite=False):
    with path.open("r+b" if overwrite else "wb") as f:
        if overwrite: check(os.fstat(f.fileno()).st_size==len(data))
        check(f.write(data)==len(data))
        f.flush()
        os.fsync(f.fileno())
    check(path.read_bytes()==data)

def copy_system(source,target,total):
    digest=hashlib.sha256()
    with target.open("r+b") as f:
        while buf:=source.read(MIB):
            check(f.write(buf)==len(buf))
            digest.update(buf)
        check(f.tell()==total)
        f.flush()
        os.fsync(f.fileno())
        f.seek(0)
        readback=hashlib.sha256()
        while total:
            chunk=f.read(min(MIB,total))
            check(chunk)
            total-=len(chunk)
            readback.update(chunk)
    check(readback.digest()==digest.digest(),"Schreibprüfung des Systems fehlgeschlagen.")

def install(path,version):
    raw,parts,active,_,_=devices()
    target="B" if active=="A" else "A"
    check(numeric(version)>numeric(slots.VERSION))
    with zipfile.ZipFile(path) as z:
        names=slots.validate(z,ARCH,version)
        check(shutil.disk_usage(BOOT).free > sum(z.getinfo(n).file_size for n in names)+16*MIB,
              "Zu wenig Platz auf der Startpartition. Verschiebe einige ROMs.")
        with z.open("rootfs") as src:
            copy_system(src,parts[slots.SLOTS[target]],z.getinfo("rootfs").file_size)
        with writable():
            dest=BOOT/target
            if dest.exists(): shutil.rmtree(dest)
            dest.mkdir()
            for item in names:
                file=dest/item[5:]
                file.parent.mkdir(exist_ok=True)
                write(file,z.read(item))
            if ARCH=="aarch64":
                write(dest/"cmdline.txt",slots.cmdline(target))
                write(BOOT/"tryboot.txt",slots.config(target),True)
    # Arm the one-shot boot only upon explicit restart, never on power loss.
    write(STATE/"ready",target.encode())
    os.sync()

def arm():
    _,_,active,_,_=devices()
    target=(STATE/"ready").read_text()
    check(target in slots.SLOTS and target!=active)
    os.replace(STATE/"ready",STATE/"trial")
    os.sync()
    if ARCH=="aarch64":
        check((BOOT/"tryboot.txt").read_bytes()==slots.config(target))
        Path("/run/tryboot").touch()
    else:
        with writable():
            write(BOOT/"grubenv",slots.env(active,target),True)
    os.sync()

def confirm():
    _,_,active,_,_=devices()
    if not (STATE/"trial").exists(): return ""
    target=(STATE/"trial").read_text()
    check(target in slots.SLOTS)
    if active==target:
        with writable():
            if ARCH=="aarch64":
                write(BOOT/"config.txt",slots.config(active),True)
            else:
                write(BOOT/"grubenv",slots.env(active),True)
        msg="Teststart bestätigt. Neues System aktiv."
    else:
        msg="Teststart fehlgeschlagen. Vorheriges System wieder aktiv."
    (STATE/"trial").unlink()
    os.sync()
    return msg

class Updater:
    def __init__(self):
        STATE.mkdir(mode=0o700,exist_ok=True)
        self.settings={"auto":True,"beta":False}
        try:
            values=json.loads((STATE/"preferences").read_text())
            self.settings.update({k:v for k,v in values.items() if k in self.settings and type(v)is bool})
        except (OSError,ValueError,AttributeError): pass
        self.message="Noch nicht geprüft."
        self.offer=None
        self.busy=False
        self.ok=False
        self.last=-100000
        # Recover space after a power failure during a download.
        for f in STATE.glob("download-*"):
            if f.is_dir() and not f.is_symlink(): shutil.rmtree(f)

    def start(self,job):
        self.busy=True
        def worker():
            try:
                job()
            except Failure as err:
                self.message=str(err)
            except Exception:
                self.message="Vorgang fehlgeschlagen. Verbindung, Speicher und Uhrzeit prüfen."
            finally:
                self.busy=False
        threading.Thread(target=worker,daemon=True).start()

    def search(self):
        self.message="Suche nach Systemupdates …"
        self.last=time.monotonic()
        self.offer=None
        with remote(API) as f:
            raw=f.read(2*MIB+1)
        check(len(raw)<=2*MIB)
        self.offer=select(json.loads(raw),self.settings["beta"],ARCH)
        self.message="Update verfügbar." if self.offer else "Kein neueres passendes Paket veröffentlicht."

    def install(self):
        v,(asset,sig)=self.offer
        check(shutil.disk_usage(STATE).free>asset["size"]+128*MIB,"Zu wenig Speicher für das Update.")
        def progress(n): self.message=f"Download {n} %"
        with tempfile.TemporaryDirectory(dir=STATE,prefix="download-") as d:
            package=Path(d)/"system.zip"
            signature=Path(d)/"signature"
            fetch(sig,signature,lambda n:None)
            fetch(asset,package,progress)
            self.message="Signatur wird geprüft …"
            verify(package,signature)
            self.message="Zweites System wird geschrieben und geprüft. Nicht ausschalten."
            install(package,v)
        self.offer=None
        self.message="Update bereit. Neustart für den Teststart wählen."

    def storage(self):
        _,_,_,current,maximum=devices()
        usage=shutil.disk_usage(STATE)
        return dict(ok=True,free=round(usage.free/1024**3,1),total=round(usage.total/1024**3,1),
                    max=round(maximum/2097152,1),expand=maximum>current or usage.total<0.92*maximum*512)

    def handle(self,req):
        action=req["action"]
        ready=(STATE/"ready").exists()
        if action=="ota-install":
            check(set(req)=={"action","version","confirm"} and req["confirm"]=="yes" and
                  self.offer and req["version"]==self.offer[0] and not ready and not self.busy and self.ok)
            self.start(self.install)
        elif action in ("ota-apply","ota-grow"):
            check(req==dict(action=action,confirm="yes") and not self.busy and self.ok)
            if action=="ota-apply":
                check(ready)
                arm()
                sp.run(["/sbin/reboot"],check=True,timeout=10)
                return {"ok":True}
            check(not ready)
            try:
                grow()
            except (OSError,sp.SubprocessError):
                raise Failure("Erweiterung nicht abgeschlossen. Neu starten und erneut erweitern.")
            return self.storage()
        else:
            check(set(req)=={"action"})
            if action=="ota-healthy":
                if not self.ok:
                    msg=confirm()
                    if msg: self.message=msg
                    self.ok=True
                    Path("/run/healthy").touch()
                return {"ok":True}
            if action=="ota-storage":return self.storage()
            if action in ("ota-auto","ota-beta"):
                check(not self.busy and not ready)
                k=action[4:]
                self.settings[k]=not self.settings[k]
                write(STATE/"preferences",json.dumps(self.settings).encode())
                if k=="beta":
                    self.offer=None
                    self.message="Kanal gewechselt. Jetzt prüfen."
            elif action in ("ota-check","ota-poll"):
                if not ready and self.ok and not self.busy and (action=="ota-check" or
                        (self.settings["auto"] and time.monotonic()-self.last>=21600)):
                    self.start(self.search)
            else: check(action=="ota-status")
        return dict(ok=True,current=slots.VERSION,slot=Path("/run/slot").read_text().strip(),
                    version=self.offer[0] if self.offer else "",busy=self.busy,
                    ready=(STATE/"ready").exists(),message=self.message,**self.settings)
