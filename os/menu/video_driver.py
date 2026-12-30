"""Private Pi 5 per-game driver selection. Never load an alternative into the UI."""
from __future__ import annotations
from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path
import secrets
import stat
import re
import threading
import subprocess

HOME = Path('/home/zocko')
STORE = HOME / '.zge-driver'
BUNDLE = Path('/usr/share/zocko/linux/zge-mesa')
RETRO = Path('/opt/zocko-retro/lib')
SYSTEM = Path('/etc/zocko-id')
DT = Path('/proc/device-tree/compatible')
USER = 1000
VERSION = '0.2.0'
MODES = ('stock','once','zge')
WRAPPER = '/usr/local/bin/zocko-retro'
# Replaced at staging with the actual manifest digest, never inferred from user data.
DIGEST = '46c6b4c9fd81da8efb0c3b766a3ec7d168d7c1c44fe05c76b897d69ada67003d'
def supported():
    try:
        return (os.uname().machine == 'aarch64' and SYSTEM.is_file() and
                b'raspberrypi,5-model-b' in DT.read_bytes().split(b'\0'))
    except OSError:
        return False

def _safe(p):
    info=p.lstat()
    return (stat.S_ISREG(info.st_mode) and info.st_uid == 0 and not info.st_mode & 0o022
            and p.resolve(strict=True)==p)

def available():
    try:
        path=BUNDLE/'manifest.json'
        if not _safe(path): return False
        raw=path.read_bytes()
        if hashlib.sha256(raw).hexdigest()!=DIGEST: return False
        files=json.loads(raw)
        if not {'libvulkan_broadcom.so','dri/v3d_dri.so','dri/vc4_dri.so','dri/zink_dri.so','broadcom_icd.json','libgallium-25.0.7.so'} <= files.keys(): return False
        for name,digest in files.items():
            f=BUNDLE/name
            if not _safe(f) or hashlib.sha256(f.read_bytes()).hexdigest()!=digest: return False
        return all((RETRO/name).is_file() for name in ('ld-linux-aarch64.so.1','libEGL_mesa.so.0','libvulkan.so.1'))
    except (OSError,ValueError,TypeError,RuntimeError,AttributeError):
        return False

@contextmanager
def _lock():
    if os.getuid()!=USER or os.geteuid()!=USER or USER==0: raise PermissionError()
    STORE.mkdir(exist_ok=True,mode=0o700)
    if STORE.resolve(strict=True)!=STORE: raise PermissionError()
    fd=os.open(STORE,os.O_DIRECTORY|os.O_NOFOLLOW|os.O_RDONLY)
    try:
        st=os.fstat(fd)
        if st.st_uid!=USER or st.st_mode&0o077: raise PermissionError()
        fcntl.flock(fd,fcntl.LOCK_EX)
        yield fd
    finally:
        os.close(fd)

def _load(fd):
    try:
        f=os.open('selection',os.O_RDONLY|os.O_NONBLOCK|os.O_NOFOLLOW,dir_fd=fd)
    except OSError:
        return {}
    with os.fdopen(f,'rb') as src:
        st=os.fstat(f)
        if not stat.S_ISREG(st.st_mode) or st.st_size>1024: return {}
        try: d=json.loads(src.read(1025))
        except (ValueError,UnicodeError): return {}
    if not isinstance(d,dict) or d.get('version')!=VERSION or d.get('mode') not in MODES: return {}
    if set(d)!={'mode','reason','pending','version'} or d['reason'] not in ('','fault','missing'): return {}
    if not isinstance(d['pending'],str) or not re.fullmatch(r'(?:[0-9a-f]{32})?',d['pending']): return {}
    if d['mode']!='stock' and (d['pending'] or d['reason']): return {}
    if d['pending'] and d['reason']:return {}
    return d

def _save(fd,mode,reason='',pending=''):
    name='state.'+secrets.token_hex(10)
    data={'mode':mode,'version':VERSION,'reason':reason,'pending':pending}
    with os.fdopen(os.open(name,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600,dir_fd=fd),'w') as stream:
        json.dump(data,stream);stream.flush();os.fsync(stream.fileno())
    os.replace(name,'selection',src_dir_fd=fd,dst_dir_fd=fd)
    os.fsync(fd)
    return data

def request(data):
    ok=supported()
    result=dict(ok=False,mode='stock',supported=ok,available=False,info='',error='')
    if not ok: return dict(result,error='Nur für ZOCKO auf Raspberry Pi 5 Model B.')
    if not isinstance(data,dict):return dict(result,error='Ungültige Anfrage.')
    if data.get('action')=='video-driver-benchmark':
        return bench_request(data)
    setting=data.get('action')=='video-driver-select'
    if ((setting and (set(data)!={'action','mode'} or data.get('mode') not in MODES))
        or (not setting and data!={'action':'video-driver-status'})):
        return dict(result,error='Ungültige Treiberauswahl.')
    try:
        with _lock() as fd:
            avail=result['available']=available()
            current=_load(fd)
            if setting:
                if data['mode']!='stock' and not avail:
                    return dict(result,error='Testtreiber fehlt oder die Prüfung ist fehlgeschlagen.')
                current=_save(fd,data['mode'])
            if not avail and current.get('mode','stock')!='stock':
                current=_save(fd,'stock','missing')
            mode=current.get('mode','stock')
            info={'stock':'Werkstreiber aktiv. Das Systemmenü bleibt beim Werkstreiber.',
                  'once':'Ein Teststart mit ZGE. Danach ist der Werkstreiber wieder ausgewählt.',
                  'zge':'ZGE für kompatible Spiele. Nach einem Absturz gilt wieder der Werkstreiber.'}[mode]
            if not avail: info='Werkstreiber aktiv. Das geprüfte ZGE-Paket ist nicht verfügbar.'
            elif current.get('reason')=='fault': info='Der letzte Test ist abgebrochen. Der Werkstreiber ist wieder aktiv.'
            elif current.get('pending'):info='Werkstreiber vorgemerkt. Ein sauberer Spielabschluss bestätigt die Dauerwahl.'
            return dict(result,mode=mode,ok=True,info=info)
    except (OSError,ValueError,RuntimeError):
        return dict(result,error='Die lokale Treiberauswahl ist gesperrt. Der Werkstreiber bleibt verfügbar.')

def _native(argv):
    # Only the immutable system catalogue may declare a compatible launcher.
    if len(argv)!=1 or not argv[0].endswith('/Spielen.sh'):return False
    try:
        import native_games
        for key,title in native_games.GAMES.items():
            provider=title.distribution
            if getattr(provider,'ZGE_ABI',None)!='glibc-arm64-v1':continue
            base=native_games.STORE/'aarch64'/key
            if native_games._argv(title,base)==argv:return True
    except (ImportError,AttributeError,OSError,ValueError):pass
    return False

def prepare(env,argv):
    """Only tags eligible child launches. Never insert glibc paths into musl."""
    if not supported() or not argv: return False
    if not isinstance(env,dict) or not isinstance(argv,(list,tuple)):return False
    if not all(isinstance(s,(str,bytes,Path)) for s in argv):return False
    argv=list(map(os.fsdecode,argv))
    if any(not x or '\0' in x for x in argv):return False
    game=argv[0]
    if game==WRAPPER and (not argv[-1].startswith('/') or argv.count('-L')!=1 or argv.index('-L')+2>=len(argv) or
        not re.fullmatch(r'/opt/zocko-retro/cores/[a-zA-Z0-9_+-]{1,48}_libretro[.]so',argv[argv.index('-L')+1])):return False
    # Accept only the two exact Godot recipes after the OS session check.
    # An unrecognised invocation must not consume a one-off driver selection.
    orbit = game.endswith('/ASCHORBIT')
    if orbit:
        import aschorbit
        import native_games
        root = native_games.STORE / 'aarch64/aschorbit'
        if (env.get('LD_LIBRARY_PATH') != str(RETRO)
                or env.get('LIBGL_DRIVERS_PATH') != str(RETRO / "dri")
                or not env.get('ZOCKO_ORBIT_SESSION')
                or argv not in (aschorbit.command(root, 'aarch64'),
                                aschorbit.command(aschorbit.PORTABLE, 'aarch64'))):
            return False
    compatible=orbit or _native(argv) or (game==WRAPPER and '-L' in argv)
    if any(k in env for k in ('LIBGL_ALWAYS_SOFTWARE','MESA_LOADER_DRIVER_OVERRIDE','ZGE_DRIVER','ZGE_SESSION','ZGE_OPT','ZGE_BO_PROBES','ZGE_BO_STATS','VK_DRIVER_FILES','VK_ICD_FILENAMES')):return False
    try:
        with _lock() as fd:
            state=_load(fd)
            mode=state.get('mode','stock')
            if mode=='stock':return False
            if not available():
                _save(fd,'stock','missing')
                return False
            if not compatible: return mode=='zge'  # cache only, never consume a one-off
            nonce=secrets.token_hex(16) if mode=='zge' else ''
            _save(fd,'stock',pending=nonce)  # safe even after power loss
            env.update(ZGE_DRIVER=VERSION,ZGE_OPT='1',ZGE_BO_PROBES='3',ZGE_BO_STATS='1')
            if orbit:
                env.update(LD_LIBRARY_PATH=f'{BUNDLE}:{RETRO}',
                           LIBGL_DRIVERS_PATH=str(BUNDLE / 'dri'))
            if nonce:env['ZGE_SESSION']=nonce
            return True
    except (OSError,ValueError,RuntimeError):return False

def _ended(token,code):
    if not token:return
    try:
        with _lock() as fd:
            if _load(fd).get('pending')==token:
                _save(fd,'zge' if code==0 and available() else 'stock','fault' if code else '')
    except (OSError,ValueError,RuntimeError): pass

def observe(env,proc):
    token=(env or {}).get('ZGE_SESSION')
    if not token:return
    def watch():
        _ended(token,proc.wait())
    threading.Thread(target=watch,daemon=True,name='ZGE-exit').start()

_probe_guard=threading.Lock()
_probe_job=None
_probe_info={'ok':True,'running':False,'lines':[]}
PROBE=BUNDLE.parent/'zge-tools/zge-test'

def _probe_done(child, guard):
    global _probe_job,_probe_info
    try:
        try:out,err=child.communicate(timeout=900)
        except subprocess.TimeoutExpired:
            child.terminate()
            try:out,err=child.communicate(timeout=5)
            except subprocess.TimeoutExpired:
                child.kill()
                out,err=child.communicate()
        # The child has no game or network inputs. Only the formatted summary is displayed.
        rows=out.splitlines()[:7]
        if child.returncode not in (0,2):
            rows=[err.strip().splitlines()[-1] if err.strip() else 'Grafiktest beendet.']
        result=[line[:140] for line in rows]
    except (OSError,ValueError):
        result=['Grafiktest konnte nicht ausgewertet werden.']
    finally:
        guard.close()
    with _probe_guard:
        if _probe_job is child:
            _probe_info=dict(ok=True,running=False,lines=result,height=_probe_info['height'])
            _probe_job=None

def bench_request(data):
    global _probe_job,_probe_info
    if (os.getuid()!=USER or os.geteuid()!=USER or not supported() or
        set(data)!={'action','task'} or data.get('action')!='video-driver-benchmark' or
        data.get('task') not in ('720','1080','status','stop')):
        return dict(ok=False,error='Ungültiger Test.')
    task=data['task']
    with _probe_guard:
        if task=='status':return dict(_probe_info)
        if task=='stop':
            if _probe_job is not None:_probe_job.terminate()
            return dict(_probe_info)
        if _probe_job is not None:return dict(ok=False,error='Ein Grafiktest läuft bereits.')
        try:ready=available() and _safe(PROBE)
        except (OSError,ValueError,RuntimeError):ready=False
        if not ready:return dict(ok=False,error='Prüfprogramm oder Treiber fehlt.')
        guard=None
        try:
            import game_sessions
            live=game_sessions.request({'action':'sessions'})
            if not live.get('ok') or any(s['kind']!='web' for s in live.get('sessions',[])):
                return dict(ok=False,error='Beende zuerst das laufende Spiel.')
            guard=SYSTEM.open('rb')
            fcntl.flock(guard,fcntl.LOCK_SH|fcntl.LOCK_NB)
            proc=subprocess.Popen(['/usr/bin/python3','-IBS',str(PROBE),'--height',task,'--frames','60'],
                    start_new_session=True,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                    text=True,encoding='utf-8',errors='replace')
        except (OSError,ImportError,ValueError):
            if guard is not None:guard.close()
            return dict(ok=False,error='Grafiktest konnte nicht gestartet werden.')
        _probe_info=dict(ok=True,running=True,lines=[],height=task)
        _probe_job=proc
        try:threading.Thread(target=_probe_done,args=(proc,guard),daemon=True,name='ZGE-benchmark').start()
        except RuntimeError:
            proc.terminate()
            guard.close()
            _probe_job=None
            _probe_info=dict(ok=True,running=False,lines=[])
            return dict(ok=False,error='Test konnte nicht überwacht werden.')
        return dict(_probe_info)
