"""Privileged OS updater. No client-supplied path, URL or shell command."""
import contextlib
import ctypes
import errno
import fcntl
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import shutil
import ssl
import stat
import struct
import subprocess as sp
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile

import slots
import usb_update

ARCH = os.uname().machine
BOOT = Path("/media/zocko")
STATE = Path("/data/ota")
RUN = Path("/run")
DATA_RESERVE = 128 * slots.MIB
STATE_MIN = 16 * slots.MIB
RAM_RESERVE = 1024 * slots.MIB
KEY = Path(__file__).with_name("update-public.pem")
PREVIOUS = Path(__file__).with_name("previous-system.json")
PROJECTS = ("NexoWatt/GALAXIO", "NexoWatt/ZOCKO")
API = "https://api.github.com/repos/"
CDN = {"release-assets.githubusercontent.com", "objects.githubusercontent.com"}
MIB = slots.MIB
STAGED = ("boost-update.zip", "boost-update.sig")
MAINTENANCE = "boost-update.json"

class Failure(Exception):
    pass

class SpaceFailure(Failure):
    pass

def memory_available():
    # /run is the OS tmpfs. Never substitute /tmp or a writable game folder.
    # MemAvailable also accounts for memory used by games and browsers.
    try:
        with Path("/proc/meminfo").open() as source:
            for line in source:
                if line.startswith("MemAvailable:"):
                    _, amount, unit = line.split()
                    return int(amount)*1024 if unit=="kB" else 0
    except (OSError,ValueError):
        pass
    return 0

def ram_fits(size):
    try:
        with Path("/proc/self/mountinfo").open() as mounts:
            if not any(row.split()[4]==str(RUN) and " - tmpfs " in row for row in mounts):
                return False
        return (shutil.disk_usage(RUN).free > size+128*MIB
                and memory_available() > size+RAM_RESERVE)
    except (OSError,IndexError):
        return False

def staging_area(size,count):
    free=shutil.disk_usage(STATE).free
    required=size-count+DATA_RESERVE
    if free>required:
        return STATE
    # Neither slot is temporary storage. A failed transfer must not cost
    # the previous system. Even on tmpfs we need some durable state space.
    if free>=STATE_MIN and ram_fits(size):
        return RUN
    raise SpaceFailure(f"Datenpartition: {free//MIB} MiB frei, {required//MIB+1} MiB für den Download nötig. "
                       "Speicher erweitern oder Platz schaffen. Beide Systeme bleiben erhalten.")

def check(ok, message="Unpassendes Paket oder Startmedium."):
    if not ok:
        raise Failure(message)

class Redirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        url=urllib.parse.urlsplit(newurl)
        check(url.scheme=="https" and url.netloc in CDN and not url.fragment
              and req is not None and not req.full_url.startswith(API), "Unzulässiges Downloadziel.")
        return super().redirect_request(req,fp,code,msg,headers,newurl)

def remote(url,offset=0):
    headers={"User-Agent":"GALAXIO-OS/"+slots.VERSION,"Accept-Encoding":"identity"}
    if offset: headers["Range"]=f"bytes={offset}-"
    req=urllib.request.Request(url,headers=headers)
    return urllib.request.build_opener(Redirects()).open(req, timeout=30)

def numeric(v):
    return tuple(int(i) for i in v.split("."))

def select(items, beta, arch, project):
    check(type(items) is list and project in PROJECTS)
    prefix=f"https://github.com/{project}/releases/download/"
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
            if (a.get("browser_download_url")!=prefix+tag+"/"+file or
                type(a.get("size")) is not int or not 0<a["size"]<= (4096 if pair else 1153*MIB)):
                break
            pair.append(a)
        if len(pair)==2: choices.append((numeric(v),v,pair))
    return max(choices,key=lambda a:a[0])[1:] if choices else None

# Only the network side is retried. Never treat a write or fsync error on
# the SD card as a dropped connection. Always renew the GitHub redirect.
DELAYS=(1,3,7,15,30)

class Interrupted(Exception):
    pass

@contextlib.contextmanager
def network():
    try:
        yield
    except urllib.error.HTTPError as err:
        err.close()
        if err.code==416:
            raise
        if err.code in (408,425,429) or 500<=err.code<600:
            raise Interrupted from err
        raise Failure(f"Update-Server meldet HTTP {err.code}. Bitte erneut prüfen.") from err
    except (OSError,http.client.HTTPException) as err:
        if isinstance(getattr(err,"reason",err),ssl.SSLCertVerificationError):
            raise Failure("Serverzertifikat nicht bestätigt. Uhrzeit und Netzwerk prüfen.") from err
        raise Interrupted from err

def release_project():
    # The legacy name is valid only before the migration and for this repository.
    for project in PROJECTS:
        try:
            with remote(API+project) as src:
                raw=src.read(128*1024+1)
        except urllib.error.HTTPError as error:
            if project==PROJECTS[0] and error.code==404:
                error.close()
                continue
            raise
        check(len(raw)<=128*1024)
        data=json.loads(raw)
        check(isinstance(data,dict) and data.get("id")==1512853468
              and data.get("full_name")==project and isinstance(data.get("owner"),dict)
              and data["owner"].get("id")==237103456, "Update-Quelle nicht bestätigt.")
        return project
    raise Failure("Update-Quelle nicht gefunden.")

def releases():
    for attempt in range(3):
        try:
            with network():
                project=release_project()
                with remote(API+project+"/releases?per_page=30") as src:
                    raw=src.read(2*MIB+1)
            check(len(raw)<=2*MIB,"Die Versionsliste ist zu groß.")
            return json.loads(raw),project
        except (Interrupted,ValueError,urllib.error.HTTPError):
            if attempt==2:
                raise Failure("Versionsliste nicht erreichbar. Netzwerk prüfen und erneut versuchen.")
            time.sleep(DELAYS[attempt])

def clean_staging():
    # Called only by the single update service at startup. Never scan game
    # folders, removable media or the two system slots for files to delete.
    resumable=[]
    # A download alone never authorises installation. Keep a private copy
    # across a reboot only after the user requested the maintenance boot.
    if not os.path.lexists(STATE/MAINTENANCE):
        clear_boost_files()
    for path in STATE.iterdir():
        with contextlib.suppress(OSError):
            info=path.lstat()
            if info.st_uid!=os.geteuid():
                continue
            if stat.S_ISDIR(info.st_mode) and path.name.startswith("download-"):
                shutil.rmtree(path)
            elif stat.S_ISREG(info.st_mode) and info.st_nlink==1:
                if re.fullmatch(r"resume-[a-f0-9]{64}",path.name):
                    resumable.append((info.st_mtime_ns,path))
                elif re.fullmatch(r"\.system-[a-z0-9_]{8}",path.name):
                    path.unlink()
    # At most one unfinished download may survive. A staged update supersedes
    # every partial file, including one left by a previous release.
    keep=0 if (STATE/"ready").exists() or (STATE/"trial").exists() else 1
    for _,path in sorted(resumable,reverse=True)[keep:]:
        with contextlib.suppress(OSError):
            path.unlink()
    # After an unexpected service restart, release any private tmpfs copies.
    for path in RUN.glob("zocko-ota-*"):
        with contextlib.suppress(OSError):
            info=path.lstat()
            if (re.fullmatch(r"zocko-ota-[a-z0-9_]{8}",path.name) and
                    stat.S_ISDIR(info.st_mode) and info.st_uid==os.geteuid() and not info.st_mode&0o077):
                shutil.rmtree(path)

def clear_boost_files():
    for name in STAGED:
        with contextlib.suppress(OSError):
            (STATE/name).unlink(missing_ok=True)

def resume_path(asset):
    # Identity from the allowlisted release, never from a browser or local
    # filename. A changed package at the same URL gets its own identity.
    identity=[asset["browser_download_url"],asset["size"],asset.get("digest")]
    return STATE/("resume-"+hashlib.sha256(json.dumps(identity).encode()).hexdigest())

def saved(path,expected):
    try:
        info=path.lstat()
    except FileNotFoundError:
        return 0
    check(stat.S_ISREG(info.st_mode) and info.st_uid==os.geteuid() and info.st_nlink==1,
          "Ungültiger Update-Zwischenspeicher.")
    if info.st_size>expected:
        path.unlink()
        return 0
    return info.st_size

def transfer(asset,out,progress):
    expected=asset["size"]
    offset=out.tell()
    url=asset["browser_download_url"]
    with network():
        src=remote(url,offset) if offset else remote(url)
    with src:
        status=getattr(src,"status",200)
        headers=getattr(src,"headers",{})
        if status==206:
            check(headers.get("Content-Range")==f"bytes {offset}-{expected-1}/{expected}",
                  "Unpassender Download-Abschnitt. Update erneut prüfen.")
        elif status==200:
            # Some proxies ignore Range. Never append a full response.
            offset=0
        else:
            raise Failure("Unerwartete Antwort des Update-Servers.")
        length=headers.get("Content-Length")
        check((length is None or length==str(expected-offset)) and
              headers.get("Content-Encoding","identity")=="identity",
              "Downloadgröße stimmt nicht mit der Veröffentlichung überein.")
        if out.tell()!=offset:
            out.seek(0)
            out.truncate()
            progress(0)
        read=getattr(src,"read1",src.read)
        percent=-1
        while out.tell()<expected:
            with network():
                block=read(min(MIB,expected-out.tell()))
            if not block: raise Interrupted
            check(out.tell()+len(block)<=expected,"Download größer als erwartet.")
            check(out.write(block)==len(block),"Schreibfehler beim Update.")
            n=100*out.tell()//expected
            if n!=percent:
                progress(n)
                percent=n
        if length is None:
            with network():
                check(not src.read(1),"Download größer als erwartet.")

def fetch(asset,path,progress,retry=lambda n,seconds:None):
    expected=asset["size"]
    count=saved(path,expected)
    with path.open("r+b" if count else "w+b") as out:
        out.seek(count)
        progress(100*count//expected)
        for attempt in range(len(DELAYS)+1):
            try:
                if count<expected:
                    transfer(asset,out,progress)
                out.flush()
                os.fsync(out.fileno())
                # Hash the complete file, including any prefix from an earlier
                # session. A power cut may have left damaged blocks on disk.
                if asset.get("digest"):
                    out.seek(0)
                    digest=hashlib.sha256()
                    while chunk:=out.read(MIB):
                        digest.update(chunk)
                    if asset["digest"]!="sha256:"+digest.hexdigest():
                        if not count:
                            path.unlink()
                            raise Failure("Prüfsumme falsch. Update bitte erneut laden.")
                        out.seek(0)
                        out.truncate()
                        raise Interrupted
                return
            except (Interrupted,urllib.error.HTTPError) as err:
                if isinstance(err,urllib.error.HTTPError):  # server rejected Range (416)
                    if not count: raise Failure("Paket nicht abrufbar. Update erneut prüfen.") from err
                    out.seek(0)
                    out.truncate()
                out.flush()
                os.fsync(out.fileno())
                count=out.tell()
                if attempt==len(DELAYS):
                    raise Interrupted from err
                retry(100*count//expected,DELAYS[attempt])
                time.sleep(DELAYS[attempt])

def verify(path,sig,key=KEY):
    result=sp.run(["openssl","dgst","-sha256","-verify",str(key),"-signature",str(sig),str(path)],
                  stdin=sp.DEVNULL,stdout=sp.DEVNULL,stderr=sp.DEVNULL,timeout=240)
    check(result.returncode==0,"Update-Signatur ungültig. Installation abgebrochen.")

def _checked_parts(mbr,sectors,tag,arch):
    check(mbr[510:]==b"\x55\xaa" and tag==slots.marker(arch).encode())
    fat_sectors, = struct.unpack_from("<I", mbr, 458)
    slot_sectors, = struct.unpack_from("<I", mbr, 474)
    check(fat_sectors % 2048 == 0 and slot_sectors % 2048 == 0)
    try:
        table = slots.card_parts(fat_sectors // 2048, arch, slot_sectors // 2048)
    except ValueError as exc:
        raise Failure("Unbekannte Aufteilung der Startkarte.") from exc
    for i,(start,size,typ) in enumerate(table):
        kind,offset,length=struct.unpack_from("<B3xII",mbr,450+16*i)
        check(kind==typ and offset==start*2048 and length+offset<=sectors)
        check(length>=size*2048 if i==3 else length==size*2048)
    return table, length, min(sectors,2**32-2048)//2048*2048-offset


def layout(mbr,sectors,tag,arch):
    return _checked_parts(mbr,sectors,tag,arch)[1:]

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
        table,current,maximum=_checked_parts(mbr,int((sector/"size").read_text()),f.read(32),ARCH)
    active=Path("/run/slot").read_text().strip()
    check(active in slots.SLOTS)
    parts={i:Path(prefix+str(i)) for i in range(1,5)}
    for i,p in parts.items():
        check(stat.S_ISBLK(p.lstat().st_mode))
        sysdev=sector/p.name
        check(int((sysdev/"start").read_text())==table[i-1][0]*2048)
        check(int((sysdev/"size").read_text())==(current if i==4 else table[i-1][1]*2048))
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
    fd=os.open(BOOT,os.O_RDONLY|os.O_DIRECTORY)
    try:
        remount("rw")
        try:
            yield
            sync_boot(fd)
        finally:
            remount("ro")
    finally:
        os.close(fd)

def sync_boot(fd):
    # Linux syncfs reports writeback errors on this mount, unlike os.sync().
    # Keep the descriptor open from before the writes through the barrier.
    syncfs=ctypes.CDLL(None,use_errno=True).syncfs
    check(syncfs(fd)==0,"Startpartition konnte nicht gesichert werden.")

def write(path,data,overwrite=False):
    with path.open("r+b" if overwrite else "wb") as f:
        if overwrite: check(os.fstat(f.fileno()).st_size==len(data))
        check(f.write(data)==len(data))
        f.flush()
        os.fsync(f.fileno())
    check(path.read_bytes()==data)

def copy_system(source,target,total,progress=lambda message:None):
    digest=hashlib.sha256()
    with target.open("r+b") as f:
        progress("System schreiben 0 %")
        while buf:=source.read(MIB):
            check(f.write(buf)==len(buf))
            digest.update(buf)
            progress(f"System schreiben {min(99,100*f.tell()//total)} %")
        check(f.tell()==total)
        f.flush()
        os.fsync(f.fileno())
        progress("System schreiben 100 %")
        f.seek(0)
        readback=hashlib.sha256()
        done=0
        progress("System prüfen 0 %")
        while done<total:
            chunk=f.read(min(MIB,total-done))
            check(chunk)
            done+=len(chunk)
            readback.update(chunk)
            progress(f"System prüfen {min(99,100*done//total)} %")
    check(readback.digest()==digest.digest(),"Schreibprüfung des Systems fehlgeschlagen.")
    progress("System prüfen 100 %")

PI_TREES=("bcm2712-rpi-5-b.dtb","bcm2712-d-rpi-5-b.dtb","bcm2712d0-rpi-5-b.dtb")
PI_FILES=PI_TREES+("kernel_2712.img","initramfs","overlays/README","overlays/overlay_map.dtb",
                   "overlays/vc4-kms-v3d.dtbo","overlays/vc4-kms-v3d-pi5.dtbo")

def pi_file(name,data):
    ok=bool(data)
    if name.endswith((".dtb",".dtbo")):
        ok=len(data)>=40 and struct.unpack_from(">II",data)==(0xd00dfeed,len(data))
        if name in PI_TREES:
            ok=ok and b"raspberrypi,5-model-b" in data
    elif name=="kernel_2712.img":
        ok=data[56:60]==b"ARM\x64"
    elif name=="initramfs":
        ok=data.startswith(b"\x1f\x8b")
    check(ok,f"Pi-Startdatei ungültig: {name}. Kein Teststart.")
    return hashlib.sha256(data).hexdigest()

def pi_expected(z):
    names=set(z.namelist())
    values={}
    for name in PI_FILES:
        check("boot/"+name in names,f"Pi-Startdatei fehlt im Paket: {name}.")
        values[name]=pi_file(name,z.read("boot/"+name))
    return values

def pi_read(path,limit):
    with path.open("rb") as source:
        check(0<os.fstat(source.fileno()).st_size<=limit,"Unpassende Größe der Pi-Startdatei.")
        if hasattr(os,"posix_fadvise") and hasattr(os,"POSIX_FADV_DONTNEED"):
            with contextlib.suppress(OSError):
                os.posix_fadvise(source.fileno(),0,0,os.POSIX_FADV_DONTNEED)
        return source.read(limit+1)

def pi_check(target,expected):
    # Re-open by the exact firmware paths after the FAT has returned to
    # read-only mode. Repeat immediately before requesting a trial boot.
    for name in PI_FILES:
        try:
            actual=pi_file(name,pi_read(BOOT/target/name,128*MIB))
        except OSError as exc:
            raise Failure(f"{target}/{name} fehlt oder ist nicht lesbar. Kein Teststart.") from exc
        check(actual==expected.get(name),f"{target}/{name} stimmt nicht mit dem Update überein.")
    check(pi_read(BOOT/target/"cmdline.txt",512)==slots.cmdline(target),"Falscher Pi-Startbereich.")
    check(pi_read(BOOT/"tryboot.txt",512)==slots.config(target),"Teststart-Datei passt nicht zum Update.")

def prepare_pi_directory(dest):
    # Keep existing DTB entries in place. In particular retain the long
    # filenames and short aliases created by mtools on factory media.
    dest.mkdir(exist_ok=True)
    for item in dest.iterdir():
        if item.name in PI_TREES and item.is_file():continue
        if item.is_dir():shutil.rmtree(item)
        else:item.unlink()

def write_firmware(z,names,dest,progress):
    # Hundreds of tiny Pi overlays used to incur one SD flush per file.
    # Batch only the inactive slot. Keep exact byte comparison after each
    # barrier and cap queued data at 4 MiB plus one validated archive entry.
    fd=os.open(BOOT,os.O_RDONLY|os.O_DIRECTORY)
    try:
        pending=[]
        directories={dest}
        size=0
        progress("Startdateien 0 %")
        for i,item in enumerate(names,1):
            file=dest/item[5:]
            if file.parent not in directories:
                file.parent.mkdir()
                directories.add(file.parent)
            data=z.read(item)
            if not (item[5:] in PI_TREES and file.is_file() and
                    file.stat().st_size==len(data) and file.read_bytes()==data):
                check(file.write_bytes(data)==len(data))
            pending.append((file,data))
            size+=len(data)
            if size>=4*MIB or i==len(names):
                sync_boot(fd)
                for path,expected in pending:
                    check(path.read_bytes()==expected,"Schreibprüfung der Startdateien fehlgeschlagen.")
                pending.clear()
                size=0
                progress(f"Startdateien {100*i//len(names)} %")
    finally:
        os.close(fd)

def publish_ready(target):
    # Publish only a fully written marker. Sync its directory, not every
    # filesystem or the browser's unrelated downloads and game saves.
    pending=STATE/"pending"
    ready=STATE/"ready"
    write(pending,target.encode())
    fd=os.open(STATE,os.O_RDONLY|os.O_DIRECTORY)
    try:
        os.replace(pending,ready)
        try:
            os.fsync(fd)
        except OSError:
            ready.unlink()
            raise
    finally:
        os.close(fd)


# Only the root service writes either record. A retained system comes from the
# mounted, confirmed OS, never from a USB package or an inactive slot scan.
# Only a successful trial may promote it to a rollback option.
RECOVERY_ERRORS=(OSError,ValueError,TypeError,KeyError,Failure,RecursionError)

def forget_record(name):
    path=STATE/name
    try:
        path.unlink()
    except FileNotFoundError:
        return
    sync_state()

def sync_state():
    fd=os.open(STATE,os.O_RDONLY|os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)

def save_record(name,record):
    fd,tmp=tempfile.mkstemp(dir=STATE,prefix=".system-")
    try:
        with os.fdopen(fd,"wb") as stream:
            stream.write(json.dumps(record,sort_keys=True).encode())
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp,STATE/name)
        sync_state()
    finally:
        Path(tmp).unlink(missing_ok=True)

def validate_record(record,active):
    check(record["owner"]==slots.VERSION and record["arch"]==ARCH)
    check(active in slots.SLOTS and record["slot"] in slots.SLOTS and record["slot"]!=active)
    version=record["version"]
    check(re.fullmatch(r"(?:0|[1-9]\d{0,7})(?:\.(?:0|[1-9]\d{0,7})){2}",version,re.ASCII)
          and numeric(version)<numeric(slots.VERSION))
    check(type(record["size"]) is int and 96<record["size"]<slots.image_parts(ARCH)[1][1]*MIB)
    boot=record["boot"]
    required=PI_FILES if ARCH=="aarch64" else ("vmlinuz","initramfs")
    check(type(boot) is dict and len(boot)<=2000 and set(required)<=boot.keys())
    for name in boot:
        check(re.fullmatch(r"(?:vmlinuz|initramfs|kernel_2712\.img|bcm2712[\w.-]*\.dtb|overlays/[\w.+-]+)",name)
              and ".." not in name)
    check(all(re.fullmatch("[a-f0-9]{64}",value) for value in (record["sha256"],*boot.values())))
    return record

def read_record(name,active):
    try:
        path=STATE/name
        s=path.lstat()
        check(stat.S_ISREG(s.st_mode) and s.st_uid==os.geteuid() and not s.st_mode&0o077 and s.st_size<=MIB)
        record=validate_record(json.loads(path.read_bytes()),active)
        if numeric(record["version"])<(0,11,8):
            # Earlier versions never wrote retention records. Do not let the
            # writable cache override the identity embedded in this release.
            approved=json.loads(PREVIOUS.read_bytes())[ARCH]
            check(record==dict(approved,arch=ARCH,owner=slots.VERSION,slot=record["slot"]))
        return record
    except RECOVERY_ERRORS:
        return None

def system_size(part):
    # SquashFS bytes_used excludes mksquashfs's final 4 KiB alignment padding.
    with part.open("rb") as f:
        header=f.read(96)
        capacity=f.seek(0,os.SEEK_END)
    check(len(header)==96 and header[:4]==b"hsqs")
    used=struct.unpack_from("<Q",header,40)[0]
    aligned=(used+4095)//4096*4096
    check(96<used and aligned<=capacity and aligned<slots.image_parts(ARCH)[1][1]*MIB)
    return aligned

def check_slot_fit(part,size):
    # devices() already verified at least the original 1 GiB on both slots.
    # For larger images check this actual destination before invalidating any
    # rollback record or writing any system or boot file.
    if size>=slots.PARTS[1][1]*MIB:
        with part.open("rb") as f:
            capacity=f.seek(0,os.SEEK_END)
        check(size<capacity and capacity==slots.image_parts(ARCH)[1][1]*MIB,
              "Update ist zu groß für die vorhandene Systempartition.")

def system_hash(part,size):
    digest=hashlib.sha256()
    with part.open("rb") as f:
        while size:
            data=f.read(min(size,MIB))
            check(data)
            digest.update(data)
            size-=len(data)
    return digest.hexdigest()

def boot_hashes(slot,names):
    if ARCH=="aarch64":
        check(pi_read(BOOT/slot/"cmdline.txt",512)==slots.cmdline(slot))
    values={}
    remaining=128*MIB
    for name in names:
        path=BOOT/slot/name
        check(stat.S_ISREG(path.lstat().st_mode))
        data=pi_read(path,remaining)
        remaining-=len(data)
        values[name]=pi_file(name,data) if ARCH=="aarch64" else hashlib.sha256(data).hexdigest()
    return values

def retain_active(parts,active,version,progress):
    forget_record("previous.json")
    forget_record("retained.json")
    try:
        part=parts[slots.SLOTS[active]]
        size=system_size(part)
        progress("Bisheriges System prüfen …")
        # All files actually referenced by the fixed boot configuration.
        names=PI_FILES if ARCH=="aarch64" else ("vmlinuz","initramfs")
        record=dict(arch=ARCH,owner=version,slot=active,version=slots.VERSION,
                    size=size,boot=boot_hashes(active,names),sha256=system_hash(part,size))
    except RECOVERY_ERRORS:
        # A damaged old installation must still be repairable by signed OTA.
        return
    save_record("retained.json",record)

def promote_previous(parts,active):
    record=read_record("retained.json",active)
    if not record:
        # 0.11.7 had no retention metadata. The only approved legacy identity
        # is pinned inside this OS (never read a manifest from the FAT).
        old=json.loads(PREVIOUS.read_bytes())[ARCH]
        slot="B" if active=="A" else "A"
        record=validate_record(dict(old,arch=ARCH,owner=slots.VERSION,slot=slot),active)
    slot=record["slot"]
    check(system_size(parts[slots.SLOTS[slot]])==record["size"])
    # Keep the health watchdog fast. The full root and all listed boot files
    # are always re-read before arming a rollback, even with cached metadata.
    names=PI_FILES if ARCH=="aarch64" else ("vmlinuz","initramfs")
    check(boot_hashes(slot,names)=={n:record["boot"][n] for n in names})
    save_record("previous.json",record)

def install(path,version,progress=lambda message:None):
    raw,parts,active,_,_=devices()
    target="B" if active=="A" else "A"
    check(numeric(version)>numeric(slots.VERSION))
    with zipfile.ZipFile(path) as z:
        names=slots.validate(z,ARCH,version)
        check_slot_fit(parts[slots.SLOTS[target]],z.getinfo("rootfs").file_size)
        if ARCH=="aarch64":
            expected=pi_expected(z)
        free=shutil.disk_usage(BOOT).free
        need=sum(z.getinfo(n).file_size for n in names)+16*MIB
        if free<=need:
            raise SpaceFailure(f"Startpartition: {free//MIB} MiB frei, {need//MIB+1} MiB nötig. "
                               "Eigene ROMs von der Startpartition sichern und verschieben.")
        retain_active(parts,active,version,progress)
        with z.open("rootfs") as src:
            copy_system(src,parts[slots.SLOTS[target]],z.getinfo("rootfs").file_size,progress)
        with writable():
            dest=BOOT/target
            if ARCH=="aarch64":
                prepare_pi_directory(dest)
            else:
                if dest.exists(): shutil.rmtree(dest)
                dest.mkdir()
            write_firmware(z,names,dest,progress)
            if ARCH=="aarch64":
                write(dest/"cmdline.txt",slots.cmdline(target))
                write(BOOT/"tryboot.txt",slots.config(target),True)
        if ARCH=="aarch64":
            pi_check(target,expected)
            write(STATE/"pi-boot.json",json.dumps(expected,sort_keys=True).encode())
    # Arm the one-shot boot only upon explicit restart, never on power loss.
    publish_ready(target)

def arm():
    _,_,active,_,_=devices()
    target=(STATE/"ready").read_text()
    check(target in slots.SLOTS and target!=active)
    if ARCH=="aarch64":
        try:
            expected=json.loads((STATE/"pi-boot.json").read_bytes())
            check(type(expected) is dict,"Startdateiliste fehlt.")
            pi_check(target,expected)
        except (OSError,ValueError,Failure) as exc:
            # Do not get stuck in the ready state or touch the working slot.
            (STATE/"ready").unlink(missing_ok=True)
            detail=str(exc) if isinstance(exc,Failure) else "Startdateien nicht lesbar."
            raise Failure(detail+" Bitte Update erneut laden.") from exc
    arm_trial(active,target,"ready")

def arm_trial(active,target,marker):
    os.replace(STATE/marker,STATE/"trial")
    os.sync()
    if ARCH=="aarch64":
        Path("/run/tryboot").touch()
    else:
        with writable():
            write(BOOT/"grubenv",slots.env(active,target),True)
    os.sync()

def rollback():
    check(not (STATE/"ready").exists() and not (STATE/"trial").exists())
    _,parts,active,_,_=devices()
    record=read_record("previous.json",active)
    check(record,"Keine bestätigte Vorgängerversion verfügbar.")
    target=record["slot"]
    try:
        part=parts[slots.SLOTS[target]]
        check(system_size(part)==record["size"])
        check(system_hash(part,record["size"])==record["sha256"])
        check(boot_hashes(target,record["boot"])==record["boot"])
    except OSError as exc:
        raise Failure("Die Vorgängerversion ist nicht lesbar. Bitte Karte prüfen.") from exc
    except RECOVERY_ERRORS as exc:
        forget_record("previous.json")
        raise Failure("Die Vorgängerversion ist unvollständig oder verändert. Kein Neustart.") from exc
    if ARCH=="aarch64":
        check(pi_read(BOOT/"config.txt",512)==slots.config(active))
        with writable():
            write(BOOT/"tryboot.txt",slots.config(target),True)
        pi_check(target,record["boot"])
    else:
        check((BOOT/"grubenv").read_bytes()==slots.env(active))
    # Keep the one-byte trial file understood by the previous OS. Never
    # update the permanent slot here. Only a healthy kiosk may confirm it.
    forget_record("retained.json")
    write(STATE/"pending",target.encode())
    forget_record("previous.json")
    prior_boost = None
    try:
        if ARCH=="aarch64" and numeric(record.get("version","0.0.0")) < (0,12,35):
            import oc_testboot
            prior_boost = oc_testboot.pause_for_previous_version()
        arm_trial(active,target,"pending")
        sp.run(["/sbin/reboot"],check=True,timeout=10)
    except (OSError,sp.SubprocessError,Failure) as exc:
        # A failed reboot request must not unexpectedly arm a later shutdown.
        if ARCH=="aarch64":
            Path("/run/tryboot").unlink(missing_ok=True)
        else:
            with writable():
                write(BOOT/"grubenv",slots.env(active),True)
        forget_record("trial")
        forget_record("pending")
        save_record("previous.json",record)
        if prior_boost:
            save_record(oc_testboot.BOOST, prior_boost)
        raise Failure("Teststart nicht möglich. Das aktuelle System bleibt aktiv.") from exc

def confirm():
    _,parts,active,_,_=devices()
    if not (STATE/"trial").exists(): return ""
    target=(STATE/"trial").read_text()
    check(target in slots.SLOTS)
    forget_record("previous.json")
    if active==target:
        with writable():
            if ARCH=="aarch64":
                write(BOOT/"config.txt",slots.config(active),True)
            else:
                write(BOOT/"grubenv",slots.env(active),True)
        msg="Teststart bestätigt. Neues System aktiv."
        with contextlib.suppress(*RECOVERY_ERRORS):
            promote_previous(parts,active)
    else:
        if ARCH=="aarch64":
            # A failed test needs no further attempts until a new full
            # package is installed. Keep the known-good config unchanged.
            with writable():
                write(BOOT/"tryboot.txt",slots.config(active),True)
        msg="Teststart fehlgeschlagen. Vorheriges System wieder aktiv."
    forget_record("retained.json")
    (STATE/"trial").unlink()
    os.sync()
    return msg

class Updater:
    prepared = ""
    resuming = False

    def __init__(self, session_marker=None):
        self.session_marker = session_marker
        STATE.mkdir(mode=0o700,exist_ok=True)
        self.settings={"auto":True,"beta":False}
        try:
            values=json.loads((STATE/"preferences").read_text())
            self.settings.update({k:v for k,v in values.items() if k in self.settings and type(v)is bool})
        except (OSError,ValueError,AttributeError): pass
        self.message="Noch nicht geprüft."
        self.storage_help=False
        self.offer=None
        self.usb_offer=None
        self.busy=False
        self.install_job=False
        self.ok=False
        self.last=-100000
        clean_staging()

    @contextlib.contextmanager
    def transfer_guard(self, *, exclusive=False):
        # Shared with running games. An ongoing ROM transfer takes an exclusive lock.
        if self.session_marker is None:
            yield
            return
        with self.session_marker.open("rb") as handle:
            try:
                fcntl.flock(handle, (fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH) | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                if exclusive:
                    raise Failure("Beende zuerst Spiele, Apps und Übertragungen.") from exc
                raise Failure("Beende zuerst die Spieleübertragung.") from exc
            yield

    def start(self,job):
        self.install_job=job in (self.install, self.stage_boost, self.install_staged)
        self.storage_help=False
        self.busy=True
        def worker():
            try:
                # On Linux nice affects only this worker thread. Give games
                # preference when CPU is contested, with no transfer throttle.
                if self.install_job and threading.current_thread()!=threading.main_thread():
                    with contextlib.suppress(OSError):
                        os.nice(4)
                with self.transfer_guard(exclusive=job==self.install_staged):
                    job()
            except SpaceFailure as err:
                self.storage_help=True
                self.message=str(err)
            except (Failure,usb_update.Error) as err:
                self.message=str(err)
            except OSError as err:
                self.storage_help=err.errno==errno.ENOSPC
                self.message=("Speicher voll. Unter System → Speicherplatz prüfen." if err.errno==errno.ENOSPC
                              else "Datenträgerfehler. Speicherkarte oder USB-Stick prüfen.")
            except Exception:
                self.message="Vorgang fehlgeschlagen. Verbindung, Speicher und Uhrzeit prüfen."
            finally:
                if job==self.install_staged:
                    clear_boost_files()
                    self.resuming=False
                self.busy=False
        try:
            threading.Thread(target=worker,daemon=True).start()
        except RuntimeError as err:
            self.busy=False
            raise Failure("Update-Dienst konnte den Vorgang nicht starten.") from err

    def search(self):
        self.message="Suche nach Systemupdates …"
        self.last=time.monotonic()
        self.offer=None
        items,project=releases()
        self.offer=select(items,self.settings["beta"],ARCH,project)
        self.message="Update verfügbar." if self.offer else "Kein neueres passendes Paket veröffentlicht."

    def scan_usb(self):
        # A scan is local, never fetch a replacement package from the network.
        self.message="USB-Stick wird geprüft …"
        offer=usb_update.find(ARCH,slots.VERSION)
        self.usb_offer=offer
        self.message=(f"USB · {slots.MODELS[ARCH]} · {offer.version} · "
                      f"{(offer.size+999999)//1000000} MB. Signaturprüfung vor der Installation.")

    def stage_boost(self):
        self.install(stage_only=True)

    def install(self, *, stage_only=False):
        usb=self.usb_offer
        if usb:
            v,size=usb.version,usb.size
        else:
            v,(asset,sig)=self.offer
            size=asset["size"]
        partial=None if usb else resume_path(asset)
        for old in STATE.glob("resume-*"):
            if old!=partial and re.fullmatch(r"resume-[a-f0-9]{64}",old.name):
                old.unlink()
        count=0 if usb else saved(partial,size)
        stage=staging_area(size,count)
        ram=stage==RUN
        if stage_only and ram:
            raise SpaceFailure("Zu wenig Platz für den Neustart. Speicher erweitern oder mit Werkstakt aus dem RAM aktualisieren.")
        self.usb_offer=self.offer=None
        last_check=-5
        def check_memory():
            if ram and memory_available()<RAM_RESERVE//2:
                raise SpaceFailure("Zu wenig Arbeitsspeicher. Spiele und Browser schließen oder Datenpartition erweitern.")
        def progress(n):
            nonlocal last_check
            if ram and (n<last_check or n>=last_check+5):
                last_check=n
                check_memory()
            self.message=("RAM · " if ram else "")+(f"USB · Kopieren {n} %. Stick eingesteckt lassen." if usb else f"Download {n} %")
        def writing(phase):
            self.message=phase+" · Nicht ausschalten."
        with tempfile.TemporaryDirectory(dir=stage,prefix="zocko-ota-" if ram else "download-") as d:
            package=Path(d)/"system.zip"
            signature=Path(d)/"signature"
            progress(100*count//size)
            if usb:
                usb_update.copy(usb,package,signature,progress)
            else:
                def retry(n,seconds):
                    self.message=f"Download {n} % · Erneuter Versuch in {seconds} s …"
                transfer_path=Path(d)/"partial" if ram else partial
                if ram and count:
                    # Preserve a good prefix on the card until the new copy is verified.
                    with partial.open("rb") as src, transfer_path.open("xb") as dst:
                        while block:=src.read(MIB):
                            if dst.tell()%(16*MIB)==0:
                                check_memory()
                            check(dst.tell()+len(block)<=count and dst.write(block)==len(block))
                        check(dst.tell()==count)
                try:
                    fetch(sig,signature,lambda n:None,lambda n,seconds:retry(100*count//size,seconds))
                    fetch(asset,transfer_path,progress,retry)
                except Interrupted as err:
                    self.offer=v,[asset,sig]
                    if ram:
                        raise Failure("Download unterbrochen. RAM freigegeben. Verbindung prüfen und erneut versuchen.") from err
                    n=100*saved(partial,size)//size
                    raise Failure(f"Download unterbrochen · {n} % gespeichert. Netzwerk prüfen und fortsetzen.") from err
                os.replace(transfer_path,package)
            # Only use the private copy after transfer. Never reopen the
            # removable volume or inspect an archive before verification.
            check_memory()
            self.message="Signatur wird geprüft …"
            verify(package,signature)
            check_memory()
            if ram and partial and count:
                partial.unlink(missing_ok=True)
            if shutil.disk_usage(STATE).free<STATE_MIN:
                raise SpaceFailure("Weniger als 16 MiB auf der Datenpartition frei. Speicher erweitern oder Platz schaffen.")
            if stage_only:
                # Do not touch the inactive system, rollback metadata or
                # tryboot.txt while the firmware is using the boost profile.
                try:
                    try:
                        with zipfile.ZipFile(package) as z:
                            slots.validate(z,ARCH,v)
                    except (ValueError, KeyError, zipfile.BadZipFile) as exc:
                        raise Failure("Paket beschädigt oder für eine andere Version oder Hardware bestimmt.") from exc
                    for source,name in zip((package,signature), STAGED):
                        source.chmod(0o600)
                        with source.open("rb") as stream:
                            os.fsync(stream.fileno())
                        os.replace(source,STATE/name)
                    sync_state()
                except BaseException:
                    clear_boost_files()
                    raise
                self.prepared=v
                self.message="Update geprüft. "+("USB-Stick kann entfernt werden. " if usb else "")+"Bereit für den Neustart."
                return
            self.message="Zweites System wird geschrieben und geprüft. Nicht ausschalten."
            try:
                install(package,v,writing)
            except (ValueError, KeyError, zipfile.BadZipFile) as exc:
                raise Failure("Paket beschädigt oder für eine andere Version oder Hardware bestimmt.") from exc
        self.message=("Update bereit. USB-Stick abziehen und Teststart wählen." if usb else
                      "Update bereit. Neustart für den Teststart wählen.")

    def install_staged(self):
        import oc_testboot
        version=self.resuming
        oc_testboot.check_stock_update(self)
        package,signature=(STATE/n for n in STAGED)
        for path,limit in ((package,1153*MIB),(signature,4096)):
            info=path.lstat()
            check(stat.S_ISREG(info.st_mode) and info.st_uid==os.geteuid() and info.st_nlink==1
                  and not info.st_mode&0o077 and 0<info.st_size<=limit,"Update-Datei nicht sicher lesbar.")
        self.message="Werkstakt · Signatur wird erneut geprüft …"
        verify(package,signature)
        oc_testboot.check_stock_update(self)
        check(shutil.disk_usage(STATE).free>=STATE_MIN,"Zu wenig Speicherplatz für die Installation.")
        def progress(phase):
            self.message=phase+" · Nicht ausschalten."
        try:
            install(package,version,progress)
        except (ValueError, KeyError, zipfile.BadZipFile) as exc:
            raise Failure("Update passt nicht zum bestätigten System.") from exc
        self.message="Update bereit. Automatischer Teststart …"
        self.apply_ready()

    def apply_ready(self):
        check((STATE/"ready").exists() and not (STATE/"trial").exists())
        try:
            arm()
            sp.run(["/sbin/reboot"],check=True,timeout=10)
        except (Failure,OSError,sp.SubprocessError) as err:
            if (STATE/"trial").exists():
                if ARCH=="aarch64":
                    Path("/run/tryboot").unlink(missing_ok=True)
                else:
                    _,_,active,_,_=devices()
                    with writable():
                        write(BOOT/"grubenv",slots.env(active),True)
                os.replace(STATE/"trial",STATE/"ready")
                sync_state()
            self.message=str(err) if isinstance(err,Failure) else "Neustart fehlgeschlagen. Teststart erneut wählen."
            raise Failure(self.message) from err
        return {"ok":True}

    def interrupted(self, token=None):
        """Inspect one known, incomplete online transfer. No client file names.

        The system socket processes requests serially. A background transfer
        holds the session lock and sets busy until its last file is closed.
        Lock exclusively and recheck the complete snapshot on confirmation.
        """
        changed="Der Download hat sich geändert. Öffne Speicherplatz erneut."
        check(self.ok and not self.busy and self.offer and not self.usb_offer,changed)
        asset=self.offer[1][0]
        name=resume_path(asset).name
        with contextlib.ExitStack() as stack:
            if self.session_marker is not None:
                marker=stack.enter_context(self.session_marker.open("rb"))
                try:
                    fcntl.flock(marker,fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError as exc:
                    raise Failure("Beende zuerst laufende Spiele und Übertragungen.") from exc
            fd=os.open(STATE,os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
            stack.callback(os.close,fd)
            directory=os.fstat(fd)
            check(directory.st_uid==os.geteuid() and not directory.st_mode&0o022 and
                  directory.st_dev==STATE.parent.stat().st_dev,changed)
            # Even a dangling marker means the transaction is not known safe.
            def snapshot():
                check(not self.busy and self.ok and not self.usb_offer and self.offer and
                      self.offer[1][0]==asset,changed)
                for marker in ("ready","pending","trial"):
                    try:
                        os.stat(marker,dir_fd=fd,follow_symlinks=False)
                    except FileNotFoundError:
                        continue
                    raise Failure("Ein Systemupdate ist bereits vorbereitet.")
                info=os.stat(name,dir_fd=fd,follow_symlinks=False)
                check(stat.S_ISREG(info.st_mode) and info.st_uid==os.geteuid() and
                      info.st_nlink==1 and not info.st_mode&0o022 and info.st_dev==directory.st_dev
                      and 0<info.st_size<asset["size"] and info.st_blocks>0,changed)
                # st_size may include sparse holes. Report allocated blocks.
                identity=(name,info.st_dev,info.st_ino,info.st_ctime_ns,info.st_mtime_ns,
                          info.st_size,info.st_blocks)
                return info.st_blocks*512,hashlib.sha256(json.dumps(identity).encode()).hexdigest()

            size,identity=snapshot()
            if token is not None:
                check(token==identity,changed)
                os.unlink(name,dir_fd=fd)
                os.fsync(fd)
            return size,identity

    def storage(self):
        _,_,active,current,maximum=devices()
        usage=shutil.disk_usage(STATE)
        boot=shutil.disk_usage(BOOT)
        reclaim,token=0,""
        with contextlib.suppress(Failure,OSError):
            reclaim,token=self.interrupted()
        return dict(ok=True,bootTotalMiB=boot.total//MIB,free=round(usage.free/1024**3,1),total=round(usage.total/1024**3,1),
                    slot=active,freeMiB=usage.free//MIB,bootFreeMiB=boot.free//MIB,
                    freeBytes=usage.free,totalBytes=usage.total,bootFreeBytes=boot.free,bootTotalBytes=boot.total,
                    expandableBytes=max(0,maximum-current)*512,cleanupBytes=reclaim,cleanupToken=token,
                    max=round(maximum/2097152,1),expand=maximum>current or usage.total<0.92*maximum*512)

    def handle(self,req):
        action=req["action"]
        ready=(STATE/"ready").exists()
        if action in ("ota-boost-apply","ota-boost-cancel"):
            check(self.prepared and self.ok and not self.busy and not ready
                  and req==dict(action=action,confirm="yes",version=self.prepared),
                  "Update bitte erneut prüfen.")
            if action=="ota-boost-apply":
                import oc_testboot
                return oc_testboot.restart_update(self)
            self.prepared=""
            clear_boost_files()
            self.message="Vorbereitung aufgehoben. Dein System bleibt unverändert."
            return self.handle({"action":"ota-status"})
        elif self.prepared and action not in ("ota-status","ota-healthy","ota-poll","ota-usb-status","ota-storage"):
            raise Failure("Ein Update ist vorbereitet. Jetzt installieren oder Vorbereitung aufheben.")
        if action=="ota-clean":
            token=req.get("token")
            check(isinstance(token,str) and re.fullmatch(r"[a-f0-9]{64}",token) and
                  req==dict(action=action,confirm="yes",token=token),
                  "Bitte den unterbrochenen Download zuerst bestätigen.")
            try:
                devices()  # Confirm the real data mount before changing files.
                removed,_=self.interrupted(token)
            except OSError as exc:
                raise Failure("Download nicht verfügbar. Öffne Speicherplatz erneut.") from exc
            self.message="Teil-Download entfernt. Das Update kann neu geladen werden."
            return dict(self.storage(),removedBytes=removed)
        if action=="ota-rollback":
            check(req==dict(action=action,confirm="yes") and self.ok and not self.busy and not ready
                  and not (STATE/"trial").exists(),"Rückkehr zur Vorgängerversion derzeit nicht möglich.")
            self.busy=True
            try:
                rollback()
            except Failure as err:
                self.message=str(err)
                raise
            finally:
                self.busy=False
            return {"ok":True}
        if action=="ota-usb-status":
            # Cheap hotplug detection only. No mounts and no controller/keyboard events.
            check(set(req)=={"action"})
            if self.busy or ready or self.prepared or not self.ok:
                return {"ok":True}
            attached=usb_update.devices()
            if self.usb_offer and self.usb_offer.identity not in attached:
                self.usb_offer=None
                self.message="USB-Stick entfernt. Zum Fortfahren erneut prüfen."
            return {"ok":True,"usbPresent":bool(attached)}
        if action=="ota-usb":
            check(set(req)=={"action"} and not ready and not self.busy and self.ok,
                  "Die Systemprüfung läuft noch. Bitte kurz warten.")
            self.offer=self.usb_offer=None
            self.start(self.scan_usb)
        elif action in ("ota-install","ota-usb-install","ota-boost-stage","ota-boost-usb-stage"):
            check(not ready and not self.busy and self.ok and not (STATE/"trial").exists())
            selected=self.usb_offer.version if self.usb_offer else self.offer[0] if self.offer else None
            check(bool(selected) and (action in ("ota-usb-install","ota-boost-usb-stage"))==bool(self.usb_offer)
                  and req==dict(action=action,version=selected,confirm="yes"),
                  "Bitte das Update erneut prüfen und bestätigen.")
            if action.startswith("ota-boost-"):
                import oc_testboot
                try:
                    oc_testboot.check_boost_update(self)
                except (ValueError,OSError) as exc:
                    raise Failure("Spieltakt oder Update-Speicher nicht prüfbar.") from exc
                self.start(self.stage_boost)
            else:
                self.start(self.install)
        elif action in ("ota-apply","ota-grow"):
            check(req==dict(action=action,confirm="yes") and not self.busy and self.ok)
            if action=="ota-apply":
                return self.apply_ready()
            check(not ready)
            try:
                grow()
                self.storage_help=False
                self.message="Speicher erweitert. Update erneut prüfen."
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
                    self.offer=self.usb_offer=None
                    self.message="Kanal gewechselt. Jetzt prüfen."
            elif action in ("ota-check","ota-poll"):
                if not ready and not self.prepared and self.ok and not self.busy and (action=="ota-check" or
                        (self.settings["auto"] and not self.usb_offer and time.monotonic()-self.last>=21600)):
                    self.usb_offer=None
                    self.start(self.search)
            else: check(action=="ota-status")
        # The worker may finish while serialising a status response. Snapshot
        # the source and version together so the UI only offers the right action.
        busy=self.busy
        usb,online=self.usb_offer,self.offer
        active=Path("/run/slot").read_text().strip()
        ready=not busy and (STATE/"ready").exists()
        previous=None
        if self.ok and not busy and not ready and not (STATE/"trial").exists():
            previous=read_record("previous.json",active)
        resume=False
        if not busy and not ready and online and not usb:
            with contextlib.suppress(OSError,Failure):
                resume=bool(saved(resume_path(online[1][0]),online[1][0]["size"]))
        return dict(ok=True,current=slots.VERSION,slot=active,resume=resume,storageHelp=self.storage_help,
                    previous=previous["version"] if previous else "",previousSlot=previous["slot"] if previous else "",
                    version="" if busy else usb.version if usb else online[0] if online else "",
                    source="usb" if usb else "online" if online else "",busy=busy,
                    installing=busy and self.install_job,ready=ready,prepared=self.prepared if not busy else "",
                    message=self.message,**self.settings)
