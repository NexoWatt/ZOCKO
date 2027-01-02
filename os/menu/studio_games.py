"""Signed studio games. Mounted USB is a read-only transport, never an execution path."""
from contextlib import contextmanager, ExitStack
from dataclasses import dataclass
import ctypes
import hashlib
import os
from pathlib import Path
import re
import stat

import aschorbit
import kardyron
import downloads
import game_package as fmt
import usb_games
import zocko_games

PUBLIC = Path(__file__).with_name("game-publisher.pub")
RECEIPT = ".zocko-receipt"
LEGACY = {"aschorbit":("premium","godot","ASCHORBIT"), "kipu":("free","script","Spielen.sh")}
SLUG = re.compile(r"zg-[a-z][a-z0-9_-]{1,34}")
MiB = 1024**2
BAD = "Spielpaket oder Signatur ungültig. Bitte das Originalpaket erneut kopieren."
CHANGED = "Spielpaket gewechselt oder entfernt. Bitte neu auswählen."
DENIED = "Für die Testfassung bitte den Entwicklertest aktivieren."
PREMIUM = "Für dieses Spiel ist eine aktive Premium-Freischaltung nötig."
LOCKED = "Bitte das Spiel vor dem Aktualisieren oder Entfernen beenden."


# These immutable files ship in the signed system image for the console architecture. Hard links
# retain per-title PCK lookup without allowing command-line path overrides.
ZGE_DIR = Path("/usr/lib/zocko/zge1")
ZGE_OWNER = 0
ZGE_ABSENT = "GALAXIO Game Engine 1 fehlt oder ist unvollständig. Bitte GALAXIO OS aktualisieren."


def zge_root(game_id):
    import native_games as store
    return store.STORE / store.os.uname().machine / ("zg-" + game_id)


def zge_ready(m):
    """Check OS wiring without following the game link during initial install."""
    if m["runtime"] != "zge1":
        return True
    try:
        title = fmt.ZGE_TITLES[m["id"]]
        import native_games as store
        if (m["arch"] not in fmt.MACHINES or m["arch"] != store.os.uname().machine
                or m["entry"] != title + ".pck"):
            return False
        if ZGE_DIR.resolve(strict=True) != ZGE_DIR:
            return False
        info = ZGE_DIR.stat()
        if info.st_uid != ZGE_OWNER or info.st_mode & 0o022:
            return False
        for file in (ZGE_DIR / title, ZGE_DIR / "core.gd"):
            info = file.lstat()
            if (not stat.S_ISREG(info.st_mode) or info.st_uid != ZGE_OWNER
                    or info.st_mode & 0o022 or not info.st_size):
                return False
        link = ZGE_DIR / m["entry"]
        return (os.access(ZGE_DIR / title, os.X_OK) and link.lstat().st_uid == ZGE_OWNER
                and os.readlink(link) == str(zge_root(m["id"]) / m["entry"]))
    except (OSError, KeyError, RuntimeError):
        return False


def slug(m):
    if m["id"] in LEGACY:
        if LEGACY[m["id"]] != (m["access"],m["runtime"],m["entry"]):
            raise ValueError("Unzulässiger Wechsel der Start- oder Lizenzart.")
        return m["id"]
    return "zg-" + m["id"]


def number(version):
    return tuple(map(int,version.split(".")))


def free_test(m):
    # This exception is deliberately scoped to one OS build. Never take
    # the OS version or channel from the UI, USB path or an unsigned flag.
    if m["channel"] != "dev":
        return False
    import slots
    return slots.VERSION == "0.12.32"


def allowed(m):
    if free_test(m) or (m["channel"] == "release" and m["access"] == "free"):
        return True
    import premium_service
    try:
        access = premium_service.handle({"action":"premium-status"})
        return (access.get("ok") is True and access.get("active") is True
                and (m["channel"] != "dev" or access.get("developer") is True))
    except (OSError,ValueError,TypeError,RuntimeError,AttributeError):
        return False


def require_access(m):
    if not allowed(m):
        raise ValueError(DENIED if m["channel"]=="dev" else PREMIUM)


@dataclass(frozen=True)
class Item:
    name: str
    meta: dict
    receipt: bytes

    @property
    def digest(self):
        return hashlib.sha256(self.receipt).hexdigest()


def trusted_key():
    return PUBLIC.is_file() and not PUBLIC.is_symlink() and 0 < PUBLIC.stat().st_size <= 8192


@contextmanager
def directory():
    # Keep the verified mount and directory descriptors alive through the copy.
    with ExitStack() as stack:
        root, _ = stack.enter_context(usb_games._mounted())
        folder = os.open(zocko_games.FOLDER, downloads.DIR, dir_fd=root)
        stack.callback(os.close,folder)
        if os.fstat(root).st_dev != os.fstat(folder).st_dev:
            raise OSError(CHANGED)
        yield folder


@contextmanager
def source(folder, name):
    if not name or Path(name).name != name or not (name.lower().endswith(".zgame") or name in kardyron.PACKAGES):
        raise ValueError(BAD)
    with os.fdopen(os.open(name, downloads.READ, dir_fd=folder), "rb") as stream:
        item=os.fstat(stream.fileno())
        if (not stat.S_ISREG(item.st_mode) or item.st_nlink!=1
                or item.st_dev != os.fstat(folder).st_dev):
            raise ValueError(BAD)
        # No script or manifest from a plain ZIP is trusted. The signed OS
        # pins these exact private test archives. Recheck all bytes on install.
        if name in kardyron.PACKAGES:
            receipt, manifest = kardyron.PACKAGES[name]
            expected = manifest["payload_size"]
        else:
            manifest, receipt=fmt.read_header(stream,PUBLIC)
            expected = len(receipt) + manifest["payload_size"]
        if item.st_size != expected:
            raise ValueError(BAD)
        yield stream,Item(name,manifest,receipt)
        after=os.fstat(stream.fileno())
        if (after.st_size,after.st_mtime_ns,after.st_ctime_ns)!=(item.st_size,item.st_mtime_ns,item.st_ctime_ns):
            raise OSError(CHANGED)


def scan(arch, warn):
    candidates={}
    wrong=set()
    conflicts=set()
    total=count=0
    opened=False
    try:
        with directory() as folder, os.scandir(folder) as listing:
            opened=True
            for index,ent in enumerate(listing):
                if index>=4096:
                    warn("Zu viele Pakete. Bitte weniger Spiele auf diesen Stick legen.")
                    return {}
                if not ent.name.lower().endswith(".zgame") and ent.name not in kardyron.PACKAGES:
                    continue
                count+=1
                if count>128:
                    warn("Zu viele Pakete. Bitte weniger Spiele auf diesen Stick legen.")
                    return {}
                if not trusted_key():
                    warn("Der öffentliche Spieleschlüssel fehlt in dieser GALAXIO-Version.")
                    return {}
                try:
                    with source(folder,ent.name) as (_,item):
                        m=item.meta
                        total+=len(item.receipt)
                        if total>16*MiB:
                            warn("Zu viele Paketinformationen. Bitte Spiele auf mehrere Sticks verteilen.")
                            return {}
                        key=slug(m)
                        if m["arch"]!=arch:
                            wrong.add(key)
                            continue
                        if not zge_ready(m):
                            warn(ZGE_ABSENT)
                            continue
                        versions=candidates.setdefault(key,{})
                        rank=(number(m["version"]),m["channel"]=="release")
                        if rank in versions and versions[rank].digest!=item.digest:
                            conflicts.add((key,rank))
                        versions[rank]=item
                except (ValueError,OSError,RuntimeError):
                    label=ent.name if re.fullmatch(r"[a-zA-Z0-9_. -]{1,100}",ent.name) else "USB-Datei"
                    warn(label+" · "+BAD)
    except (OSError,RuntimeError):
        if opened:
            warn(CHANGED)
        return {}
    if wrong-set(candidates):
        warn("Ein Spiel ist für einen anderen Prozessor bestimmt. Benötigt wird "+("ARM64." if arch=="aarch64" else "x86-64."))
    out={}
    for key,versions in candidates.items():
        rank=max(versions)
        if (key,rank) in conflicts:
            warn("Verschiedene Pakete mit derselben Spielversion. Bitte nur eine Fassung behalten.")
            continue
        out[key]=versions[rank]
    return out


def installed(path,arch):
    """Authenticate local metadata even with the USB stick removed."""
    marker=path/RECEIPT
    if not marker.exists() and not marker.is_symlink():
        return None
    if path.resolve(strict=True)!=path or not trusted_key():
        raise ValueError(BAD)
    with os.fdopen(os.open(marker,downloads.READ),"rb") as file:
        info=os.fstat(file.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_nlink!=1 or info.st_uid!=os.geteuid()
                or stat.S_IMODE(info.st_mode)!=0o600 or info.st_size>fmt.MAX_RECEIPT):
            raise ValueError(BAD)
        data=file.read(fmt.MAX_RECEIPT+1)
    m = next((meta for receipt,meta in kardyron.PACKAGES.values() if data == receipt), None)
    if m is None:
        m=fmt.read_receipt(data,PUBLIC)
    if slug(m)!=path.name or m["arch"]!=arch:
        raise ValueError(BAD)
    return Item("",m,data)


def running(path):
    # A launcher script can exec a system interpreter and change directory.
    # Check the session leader's creation tick too, so a reused PID won't lock an update.
    import game_sessions
    with game_sessions.LOCK:
        record = game_sessions._started.get("zlocal:native:" + path.name)
        if record and game_sessions._process(record.pid) == (record.pid, record.start):
            return True
    prefix=str(path)+"/"
    for proc in Path("/proc").glob("[0-9]*"):
        for name in ("exe","cwd"):
            try:
                target=os.readlink(proc/name)
                if target==str(path) or target.startswith(prefix):
                    return True
            except OSError:
                continue
    return False


def quick(path,meta):
    try:
        entry=path/meta["entry"]
        info=entry.lstat()
        mode = 0o600 if meta["runtime"] == "zge1" else 0o700
        return (entry.resolve(strict=True)==entry and stat.S_ISREG(info.st_mode)
                and info.st_uid==os.geteuid() and stat.S_IMODE(info.st_mode)==mode and info.st_nlink==1
                and info.st_size==next(f["size"] for f in meta["files"] if f["path"]==meta["entry"]))
    except (OSError,ValueError,RuntimeError,StopIteration):
        return False


def sync_dir(path):
    fd=os.open(path,downloads.DIR)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def sync_files(root,m,check):
    folders={root}
    for path in [root/RECEIPT,*(root/f["path"] for f in m["files"])]:
        check()
        fd=os.open(path,downloads.READ)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
        parent=path.parent
        while parent not in folders:
            folders.add(parent)
            parent=parent.parent
    for folder in sorted(folders,key=lambda p:-len(p.parts)):
        sync_dir(folder)


class Product:
    """Snapshot for a single transaction. No mutable global catalogue."""
    def __init__(self,key,path,arch,current,offer,legacy,legacy_version):
        self.key,self.path,self.arch=key,path,arch
        self.current,self.offer,self.legacy=current,offer,legacy
        self.old=current.meta["version"] if current else legacy_version
        self.meta=(offer or current).meta
        self.VERSION=self.meta["version"]
        self.budget=(self.meta["size"]+len(self.meta["files"])*8192+MiB-1)//MiB+32
        self.token=""
        if offer:
            if offer.name in kardyron.PACKAGES:
                self.budget += (self.meta["payload_size"] + MiB - 1) // MiB
            previous=current.digest if current else "legacy:"+self.old
            self.token=hashlib.sha256((offer.digest+"/"+previous).encode()).hexdigest()

    def status(self,home,root,arch):
        m=self.meta
        trial=free_test(m)
        dev=m["channel"]=="dev" and not trial
        entitled=allowed(m)
        update=bool(self.offer and self.old and number(self.VERSION)>number(self.old))
        fields=dict(source="ZOCKO",sourceMode="package",usbGame=True,channel=m["channel"],
                    developerRequired=dev,entitled=entitled,premiumRequired=m["access"]=="premium" and not trial,
                    freeTest=trial,freeGame=trial or m["access"]=="free",version=self.VERSION,installedVersion=self.old,
                    packageAvailable=bool(self.offer),updateAvailable=update,
                    packageName=self.offer.name if self.offer else "",packageToken=self.token)
        if m.get("cover") and entitled:
            fields["gameCover"]=m["cover"]
        if self.key=="aschorbit":
            fields["lastArena"]=aschorbit._arena(home,arch)
        return fields,"" if entitled else (DENIED if dev else PREMIUM)

    def valid(self,root,arch,machine):
        if root==self.path:
            if self.current:
                return quick(root,self.current.meta)
            return bool(self.old) and self.legacy.valid(root,arch,machine)
        return bool(self.offer and fmt.verify_tree(root,self.meta,full=True,with_receipt=True))

    def argv(self,root):
        if self.current:
            return command(root,self.current.meta)
        if self.key=="aschorbit":
            return aschorbit.command(root,self.arch)
        if self.key=="kipu":
            return [str(root/"Spielen.sh")]
        raise ValueError(BAD)

    def install(self,home,stage,arch,check,progress,*,download=False):
        if not self.offer or download:
            raise zocko_games.InvalidPackage(CHANGED)
        try:
            require_access(self.meta)
            if not zge_ready(self.meta):
                raise zocko_games.InvalidPackage(ZGE_ABSENT)
            with directory() as folder, source(folder,self.offer.name) as (stream,item):
                if item.receipt!=self.offer.receipt or item.meta["arch"]!=arch or slug(item.meta)!=self.key:
                    raise ValueError(CHANGED)
                def report(p):
                    progress(1+p*94//100,"Spielpaket wird geprüft …" if p<36 else "Spiel wird installiert …")
                if item.name in kardyron.PACKAGES:
                    kardyron.extract(stream, stage, check, report, item.meta)
                else:
                    fmt.extract(stream,item.meta,stage,check,report)
            check()
            with (stage/RECEIPT).open("xb") as file:
                os.fchmod(file.fileno(),0o600)
                file.write(self.offer.receipt)
            progress(96,"Installation wird gesichert …")
            sync_files(stage,self.meta,check)
        except (OSError,ValueError,RuntimeError) as exc:
            raise zocko_games.InvalidPackage("Installation abgebrochen. Spielpaket, Freischaltung und freien Speicher prüfen.") from exc

    def publish(self,stage,target,arch):
        # Both trees are on one filesystem. A failed exchange leaves the old
        # directory in place. The worker drops only the abandoned staging tree.
        try:
            require_access(self.meta)
            if (not self.offer or target!=self.path or target.is_symlink()
                    or (stage/RECEIPT).read_bytes()!=self.offer.receipt):
                raise ValueError(CHANGED)
            if running(target) or (self.key=="aschorbit" and aschorbit.running(aschorbit.PORTABLE)):
                raise zocko_games.InvalidPackage(LOCKED)
            if self.old:
                if number(self.VERSION)<=number(self.old):
                    raise ValueError(CHANGED)
                if self.current:
                    if installed(target,arch)!=self.current:
                        raise ValueError(CHANGED)
                elif not self.legacy.valid(target,arch,fmt.MACHINES[arch]):
                    raise ValueError(CHANGED)
                mode=2  # RENAME_EXCHANGE
            elif os.path.lexists(target):
                raise ValueError(CHANGED)
            else:
                mode=1  # RENAME_NOREPLACE
            move=getattr(ctypes.CDLL(None,use_errno=True),"renameat2",None)
            if move is None or move(-100,bytes(stage),-100,bytes(target),mode)!=0:
                raise ValueError(CHANGED)
            try:
                sync_dir(target.parent)
            except OSError as exc:
                raise zocko_games.InvalidPackage("Spiel übernommen. Speicherprüfung fehlgeschlagen. Bitte die Bibliothek prüfen.") from exc
        except (OSError,ValueError,RuntimeError) as exc:
            raise zocko_games.InvalidPackage("Kein Wechsel der Spielversion. Bitte das Paket erneut prüfen.") from exc


def catalogue(base,arch,fixed,game_class):
    errors=[]
    def warn(note):
        if len(errors)<6 and note not in errors:
            errors.append(note)
    offers=scan(arch,warn)
    keys=set(offers)
    if base.is_dir():
        with os.scandir(base) as paths:
            for entry in paths:
                if SLUG.fullmatch(entry.name) or entry.name in LEGACY:
                    keys.add(entry.name)
    result=dict(fixed)
    for key in sorted(keys):
        path=base/key
        offer=offers.get(key)
        damaged=False
        try:
            current=installed(path,arch)
        except (ValueError,OSError,RuntimeError):
            warn("Ungültiger Installationsnachweis für "+key+". Bitte das Originalpaket erneut anschließen.")
            # A trusted offer can expose a remove-only tile for a broken tree.
            # Never run it, overwrite it, or reuse its version information.
            damaged=True
            current=None
            if not offer:
                continue
        if not current and not offer:
            continue
        legacy=fixed[key].distribution if key in LEGACY and key in fixed else None
        old=""
        if not current and legacy and not damaged:
            try:
                if legacy.valid(path,arch,fmt.MACHINES[arch]):
                    old=aschorbit._version(path) if key=="aschorbit" else zocko_games._release(path,arch)[0]
            except (OSError,ValueError,RuntimeError):
                warn("Unvollständige Installation für "+key+". Bitte vor der Installation entfernen.")
        if current:
            old=current.meta["version"]
        if offer and old:
            m=offer.meta
            if number(m["version"])<number(old):
                warn(m["name"]+" · Eine ältere Version wird nicht installiert.")
                offer=None
            elif number(m["version"])==number(old):
                if current and current.digest!=offer.digest:
                    warn(m["name"]+" · Geänderter Inhalt braucht eine höhere Versionsnummer.")
                    offer=None
                elif not current:
                    offer=None
            elif not allowed(m) and (not current or allowed(current.meta)):
                warn(m["name"]+" · Für das Update fehlt die Freischaltung.")
                offer=None
        if not current and not offer:
            continue
        product=Product(key,path,arch,current,offer,legacy,old)
        m=product.meta
        kind="Kostenlose Testfassung" if free_test(m) else ("Testfassung" if m["channel"]=="dev" else "GALAXIO-Spiel")
        detail=kind+" · "+("ARM64" if arch=="aarch64" else "x86-64")
        result[key]=game_class(m["name"],detail,product.budget,(),m["entry"],"",
                               distribution=product,premium_required=m["access"]=="premium")
    return result,errors


def command(root,m):
    if m["runtime"] == "zge1":
        title = fmt.ZGE_TITLES.get(m["id"])
        if not title or m["entry"] != title + ".pck" or m["arch"] not in fmt.MACHINES:
            raise ValueError(BAD)
        args = aschorbit.command(root, m["arch"], full_hd=True)[1:]
        if m["arch"] == "x86_64":
            args = ["--resolution", "1920x1080", *args]
        return [str(ZGE_DIR / title), *args]
    exe=str(root/m["entry"])
    if m["runtime"]!="godot":
        return [exe]
    if any(m == meta for _,meta in kardyron.PACKAGES.values()):
        # Keep the game's own Pi settings and explicit game pack. Its shell
        # wrapper is not installed and its loader cannot override our driver.
        return [exe, "--resolution", "1920x1080", "--display-driver", "x11", "--fullscreen", "--rendering-method",
                "gl_compatibility", "--rendering-driver", "opengl3_es", "--", "--pi"]
    # Match the signed game ID and entry, never a display name or filename alone.
    full_hd = (m["id"], m["entry"]) in (("aschorbit", "ASCHORBIT"),
                                       ("aschorbit-free", "ASCHORBIT"),
                                       ("kardyron", "KARDYRON"))
    return [exe,*aschorbit.command(root,m["arch"],full_hd=full_hd)[1:]]


def resolve_command(argv):
    """Recognise only commands re-derived from the authenticated local receipt."""
    import native_games as store
    if not argv:
        return None
    arch=store.os.uname().machine
    base=store.STORE/arch
    exe = Path(os.fsdecode(argv[0]))
    central = exe.is_relative_to(ZGE_DIR)
    if central:
        game_id = next((name for name, title in fmt.ZGE_TITLES.items()
                        if exe == ZGE_DIR / title), None)
        if not game_id or arch not in fmt.MACHINES:
            raise ValueError(BAD)
        key = "zg-" + game_id
    else:
        try:
            key=exe.relative_to(base).parts[0]
        except (ValueError,IndexError):
            return None
    if not (SLUG.fullmatch(key) or key in LEGACY):
        return None
    root=base/key
    local=installed(root,arch)
    if not local:
        if SLUG.fullmatch(key):
            raise ValueError(BAD)
        return None
    if central != (local.meta["runtime"] == "zge1") or list(argv)!=command(root,local.meta):
        raise ValueError(BAD)
    return root,local.meta


def launch(argv,session):
    import native_games as store
    found=resolve_command(argv)
    if not found:
        return None
    root,m=found
    require_access(m)
    if not zge_ready(m):
        raise ValueError(ZGE_ABSENT)
    if not fmt.verify_tree(root,m,full=True,with_receipt=True):
        raise ValueError("Spielprüfung fehlgeschlagen. Bitte das Spiel neu installieren.")
    if store.os.getuid()!=1000 or store.os.geteuid()!=1000:
        raise ValueError(BAD)
    env={k:v for k,v in os.environ.items() if not k.startswith(("LD_","ZGE_","ZOCKO_ORBIT_"))}
    save=store.HOME/".local/share/ZOCKO/Saves"/m["id"]
    if save.resolve()!=save:
        raise ValueError("Ungültiger Spielstandordner.")
    save.mkdir(parents=True,mode=0o700,exist_ok=True)
    env.update(XDG_DATA_HOME=str(store.HOME/".local/share"),ZOCKO_SAVE_DIR=str(save),
               ZOCKO_GAME_ID=m["id"],ZOCKO_GAME_VERSION=m["version"])
    if m["id"]=="kipu":
        env.update(SDL_APP_ID="ZockoKipu",SDL_VIDEO_X11_WMCLASS="ZockoKipu")
    if m["runtime"] in ("godot", "zge1"):
        env.update(aschorbit.godot_environment(session,m["arch"],store.HOME))
    env.pop("ZOCKO_PC_PROFILE", None)  # Test fixture only. Games query their active renderer.
    env.pop("ZOCKO_ENGINE_ABI", None)
    if m["runtime"] == "zge1":
        # No user path overrides. The PCK comes from the authenticated tree.
        if (ZGE_DIR / m["entry"]).resolve(strict=True) != root / m["entry"]:
            raise ValueError(BAD)
        env["ZOCKO_ENGINE_ABI"] = "1"
    # The Godot environment copies desktop variables. Set the optional
    # graphics hint last, only from this launch's verified local status.
    env.pop("ZOCKO_KARDYRON_QUALITY", None)
    if (m["id"] == "kardyron" and (m["runtime"], m["entry"]) in
            (("godot", "KARDYRON"), ("zge1", "KARDYRON.pck"))
            and m["access"] == "free" and m["channel"] == "release"
            and number(m["version"]) >= (1, 0, 1)):
        try:
            active = store._premium_access()
        except Exception:
            # Even a broken optional service must not interrupt free gameplay.
            active = False
        if active is True:
            env["ZOCKO_KARDYRON_QUALITY"] = "1"
    return root,env
