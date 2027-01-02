"""Private Pi 5 per-game driver selection. Never load an alternative into the UI."""
from __future__ import annotations
from contextlib import contextmanager, ExitStack
import socket
import statistics
import struct
import fcntl
import hashlib
import json
import os
from pathlib import Path
import secrets
import stat
import re
import threading
import time
import subprocess

HOME = Path('/home/zocko')
STORE = HOME / '.zge-driver'
BUNDLE = Path('/usr/share/zocko/linux/zge-mesa')
RETRO = Path('/opt/zocko-retro/lib')
SYSTEM = Path('/etc/zocko-id')
DT = Path('/proc/device-tree/compatible')
USER = 1000
VERSION = '0.4.3'
# The offscreen Mesa probe and automatic trial identity are unchanged by
# the EGL presenter update. Preserve per-title crash guards across upgrades.
PROFILE_VERSION = '0.4.0'
EGL = Path('/usr/share/zocko/linux/zge-egl')
SDL_EGL = EGL / 'sdl/libzge-egl.so'
GODOT_EGL = EGL / 'glibc/libEGL.so.1'
MODES = ('stock','once','zge','auto')
WRAPPER = '/usr/local/bin/zocko-retro'
# Replaced at staging with the actual manifest digest, never inferred from user data.
DIGEST = 'a844ab6f8f6c6c12539fa85718d6482712676690948b85dc2778f1a7bdc796a3'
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
            if not _safe(f): return False
            # Keep validation on every launch without buffering all of Gallium.
            with f.open('rb') as lib:
                if hashlib.file_digest(lib,'sha256').hexdigest()!=digest: return False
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
    except FileNotFoundError:
        # Older releases wrote no selection until the first explicit choice.
        # Other settings and test results may already exist in this directory.
        # Absence alone opts into the default, never corrupt or unreadable data.
        return {'mode':'zge','defaulted':True}
    except OSError:
        return {}
    with os.fdopen(f,'rb') as src:
        st=os.fstat(f)
        if (not stat.S_ISREG(st.st_mode) or st.st_size>1024 or st.st_uid!=USER
                or st.st_nlink!=1 or st.st_mode&0o022): return {}
        try: d=json.loads(src.read(1025))
        except (ValueError,UnicodeError): return {}
    if not isinstance(d,dict) or d.get('version') not in ('0.3.0',PROFILE_VERSION,'0.4.1','0.4.2',VERSION) or d.get('mode') not in MODES: return {}
    if set(d)!={'mode','reason','pending','version'} or d['reason'] not in ('','fault','missing','default'): return {}
    if not isinstance(d['pending'],str) or not re.fullmatch(r'(?:[0-9a-f]{32})?',d['pending']): return {}
    if d['mode']!='stock' and (d['pending'] or d['reason']): return {}
    if d['reason']=='default':
        if not d['pending']:return {}
    elif d['pending'] and d['reason']:return {}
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
    global _auto_info
    ok=supported()
    result=dict(ok=False,mode='stock',supported=ok,available=False,info='',error='')
    if not ok: return dict(result,error='Nur für GALAXIO auf Raspberry Pi 5 Model B.')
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
                _auto_info=_AUTO_DEFAULT
            if not avail and current.get('mode','stock')!='stock':
                # Reading status must not silently turn a missing package
                # into a user choice on a fresh install.
                current={'mode':'stock'} if current.get('defaulted') else _save(fd,'stock','missing')
            mode=current.get('mode','stock')
            defaulted=current.get('defaulted',False)
            info={'auto':_auto_info,
                  'stock':'Werkstreiber aktiv. Das Systemmenü bleibt beim Werkstreiber.',
                  'once':'Ein Teststart mit ZGE. Danach ist der Werkstreiber wieder ausgewählt.',
                  'zge':'ZGE für kompatible Spiele. Nach einem Absturz gilt wieder der Werkstreiber.'}[mode]
            if not avail: info='Werkstreiber aktiv. Das geprüfte ZGE-Paket ist nicht verfügbar.'
            elif not current: info='Auswahl nicht lesbar. Der Werkstreiber bleibt aktiv.'
            elif defaulted: info='ZGE ist Standard für kompatible Spiele. Menü und andere Spiele nutzen den Werkstreiber.'
            elif current.get('reason')=='fault': info='Das letzte Spiel wurde abgebrochen. Der Werkstreiber ist wieder aktiv.'
            elif current.get('pending'):info='Werkstreiber vorgemerkt. Erst ein sauberer Spielabschluss bestätigt ZGE.'
            import zge_live
            return dict(result,mode=mode,defaulted=defaulted,ok=True,info=info,live=zge_live.summary())
    except (OSError,ValueError,RuntimeError):
        return dict(result,error='Die lokale Treiberauswahl ist gesperrt. Der Werkstreiber bleibt verfügbar.')

def _eligible_egl(path):
    try:
        return _safe(path) and path.stat().st_size>0
    except (OSError,ValueError,RuntimeError):
        return False


def _sdl_game(env,argv):
    # These SDL2 launches use Alpine musl. Do not mix in glibc's driver or loader.
    if any(k in env for k in ('SDL_VIDEO_EGL_DRIVER','SDL_VIDEO_X11_FORCE_EGL','SDL_VIDEO_GL_DRIVER',
                              'SDL_EGL_LIBRARY','SDL_VIDEO_FORCE_EGL','SDL_OPENGL_LIBRARY',
                              'LD_PRELOAD','LD_AUDIT')) or not _eligible_egl(SDL_EGL):
        return None
    if not (argv[0].endswith('/Spielen.sh') or argv[:2]==['/bin/busybox','env']):
        return None
    import native_games as games
    root=games.STORE/'aarch64'
    if (env.get('SDL_APP_ID')=='ZockoKipu' and 'kipu' in games.GAMES
            and argv==games._argv(games.KIPU,root/'kipu')):
        return 'kipu'
    if argv[:2]!=['/bin/busybox','env']:
        return None
    # Only the OS catalogue's pinned LÖVE ports, including a graphics preset.
    for key,game in games.GAMES.items():
        if game.executable!='love' or not game.digest:
            continue
        command=games._argv(game,root/key)
        if argv==command or (argv[2:3] in (['vblank_mode=1'],['vblank_mode=2'],['vblank_mode=3'])
                            and argv[3:]==command[2:]):
            return key
    return None


def _godot_game(env,argv):
    if (env.get('LD_LIBRARY_PATH')!=str(RETRO) or env.get('LIBGL_DRIVERS_PATH')!=str(RETRO/'dri')
            or not env.get('ZOCKO_ORBIT_SESSION')):
        return None
    import aschorbit, native_games
    root=native_games.STORE/'aarch64'
    if argv in (aschorbit.command(root/'aschorbit','aarch64'), aschorbit.command(aschorbit.PORTABLE,'aarch64')):
        return 'aschorbit'
    # Installed signed games use a verified receipt. Only the authenticated
    # Godot command and environment may select the ARM64 glibc runtime.
    if env.get('ZOCKO_GAME_ID'):
        import studio_games
        # Engine 1.0 keeps the executable in the immutable OS and the signed
        # data in the title's installation. Validate the same recipe as launch.
        exe=Path(argv[0])
        central=exe.parent==studio_games.ZGE_DIR
        if not central and not exe.is_relative_to(root):
            return None
        item=studio_games.resolve_command(argv)
        if item:
            path,meta=item
            if (meta['arch']!='aarch64' or meta['id']!=env['ZOCKO_GAME_ID']
                    or meta['version']!=env.get('ZOCKO_GAME_VERSION') or path.parent!=root):
                return None
            if central:
                if (meta['runtime']=='zge1' and env.get('ZOCKO_ENGINE_ABI')=='1'
                        and studio_games.zge_ready(meta)):
                    return path.name
            elif meta['runtime']=='godot':
                return path.name
    return None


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

# The report is user data. It can only help select one of the packaged
# renderers, never supply a command, library path, environment or game ID.
_AUTO_DEFAULT = 'Automatik pro Spiel. Ohne passenden 1080p-Kurztest gilt der Werkstreiber.'
_auto_info = _AUTO_DEFAULT
_VARIANTS = ('stock','base','zge')
_NATIVE_APIS = ('gles','vulkan')
_CORE_APIS = {'mupen64plus_next':('gles',), 'play':('zink',),
              'xemu':('vulkan',), 'xenia_edge':('vulkan',)}


def _target(argv,game_id,orbit):
    """Match the immutable Pi wrapper. Never infer an API from a ROM's name."""
    if orbit:
        # Match the verified Pi launch window. Keep separate crash guards
        # for each edition even when they use the same Full HD benchmark.
        height=1080 if orbit in ('aschorbit','zg-aschorbit-free','zg-kardyron') else None
        return 'native:'+str(orbit),('gles',),height
    if argv[0]!=WRAPPER:
        return argv[0],_NATIVE_APIS,None
    if argv[-3]!='-L':
        raise ValueError()
    core=Path(argv[-2]).name.removesuffix('_libretro.so')
    # The validated library key survives temporary extraction of an N64 ROM.
    valid=isinstance(game_id,str) and re.fullmatch(r'rom:[0-9a-f]{32}|pack:[a-z0-9_-]{1,48}',game_id)
    return (core+'\0'+(game_id if valid else argv[-1]), _CORE_APIS.get(core,_NATIVE_APIS),
            720 if core=='mupen64plus_next' else None)


def _boot():
    try:
        # Fixed, read-only request. A stalled status service must not delay play.
        with socket.socket(socket.AF_UNIX,socket.SOCK_SEQPACKET) as channel:
            channel.settimeout(.4)
            channel.connect('/run/zocko-os.sock')
            peer=channel.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,12)
            if struct.unpack('3i',peer)[1]!=0:
                raise PermissionError()
            channel.sendall(b'{"action":"oc-status"}')
            reply=json.loads(channel.recv(8192))
        if reply.get('ok') is True and reply.get('bootProfile') in ('werk','cpu2800-v3d1050','fixed2800-v3d1050'):
            return 'boot_profile',reply['bootProfile']
    except (OSError,ValueError,AttributeError,struct.error):
        pass
    # Without a verified profile only consider tests from this exact boot.
    ident=Path('/proc/sys/kernel/random/boot_id').read_text('ascii').strip()
    if not re.fullmatch(r'[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}',ident):
        raise ValueError()
    return 'boot_id',ident


@contextmanager
def _directory(name,parent=None):
    fd=os.open(name,os.O_DIRECTORY|os.O_NOFOLLOW|os.O_RDONLY,dir_fd=parent)
    try:
        s=os.fstat(fd)
        if s.st_uid!=USER or s.st_mode&0o022:
            raise PermissionError()
        yield fd
    finally:
        os.close(fd)


def _reports(*,include_720):
    field,value=_boot()
    found={}
    with ExitStack() as stack:
        root=stack.enter_context(_directory(HOME))
        for part in ('.local','share','ZOCKO','GraphicsEngine','DriverTests'):
            root=stack.enter_context(_directory(part,root))
        fcntl.flock(root,fcntl.LOCK_SH|fcntl.LOCK_NB)
        entries=[]
        with os.scandir(root) as files:
            for index,item in enumerate(files):
                if index>=4096:
                    raise ValueError()
                if re.fullmatch(r'[0-9]{8}-[0-9]{6}-[a-z0-9_]{8}',item.name):
                    entries.append((item.stat(follow_symlinks=False).st_mtime_ns,item.name))
        for _,name in sorted(entries,reverse=True)[:12]:
            with _directory(name,root) as folder:
                fd=os.open('bericht.json',os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=folder)
                with os.fdopen(fd,'rb') as src:
                    st=os.fstat(fd)
                    limit=1024*1024
                    if (not stat.S_ISREG(st.st_mode) or st.st_uid!=USER or st.st_mode&0o022
                            or st.st_nlink!=1 or not 0<st.st_size<=limit):
                        raise ValueError()
                    raw=src.read(limit+1)
                    if len(raw)!=st.st_size:
                        raise ValueError()
                    report=json.loads(raw)
            if (report.get('version') not in (PROFILE_VERSION,'0.4.1','0.4.2',VERSION) or report.get('manifest')!=DIGEST
                    or report.get(field)!=value):
                continue
            opts=report['settings']
            if opts.get('stress') is not False or opts.get('combined',False) is not False or opts.get('api')!='all':
                continue
            height=opts['height']
            if height not in (720,1080):
                raise ValueError()
            if height==720 and not include_720:
                continue
            found.setdefault(height,report)
            # Newest first. Avoid opening older reports on the SD card when
            # this game only uses the 1080p result.
            if 1080 in found and (not include_720 or 720 in found):
                break
    return found


def _scores(report,api):
    """Recheck paired rounds from raw frame times, ignoring UI labels."""
    settings=report['settings']
    count,n=settings['rounds'],settings['frames']
    summary=report['summary'][api]
    if (count not in (3,6) or n not in (60,120) or report['rounds_completed']!=count
            or summary.get('ok') is not True or summary.get('monitoring_complete') is not True
            or (api=='zink' and report.get('zink_route')!='kopper')):
        raise ValueError()
    times={m:{} for m in _VARIANTS}
    total={m:0 for m in _VARIANTS}
    checksums=set()
    for row in report['runs']:
        if row['api']!=api:
            continue
        mode,cycle=row['mode'],row['cycle']
        frame=row['measurement']
        samples=frame['samples_us']
        if ('error' in row or frame.get('heavy') is not False or not row['sensors']
                or any(not 0<s['temp_c']<75 or type(s['throttled'])!=int or s['throttled']&0xffff
                       or type(s.get('available_mib'))!=int or s['available_mib']<256
                       for s in row['sensors'])
                or frame['height']!=settings['height'] or frame['width']!=settings['height']*16//9
                or frame['api']!=('gles' if api=='zink' else api)
                or not isinstance(frame['checksum'],str) or not frame['checksum']
                or type(cycle)!=int or not 1<=cycle<=count or cycle in times[mode]
                or not isinstance(samples,list) or len(samples)!=n
                or any(type(t)!=int or not 0<t<=90_000_000 for t in samples)):
            raise ValueError()
        checksums.add(frame['checksum'])
        times[mode][cycle]=sorted(samples)[n*95//100-1]/1000
        if row['statistics']['p95_ms']!=times[mode][cycle]:
            raise ValueError()
        total[mode]+=sum(samples)
    if len(checksums)!=1 or any(len(values)!=count for values in times.values()):
        raise ValueError()
    medians={m:statistics.median(times[m].values()) for m in _VARIANTS}
    fps={m:round(1e6*count*n/t,1) for m,t in total.items()}
    if fps!=summary['render_fps'] or {m:round(v,2) for m,v in medians.items()}!=summary['median_p95_ms']:
        raise ValueError()
    # Ignore noise, one lucky run or materially worse average throughput.
    return {m:medians[m]/medians['stock'] for m in ('base','zge')
            if medians[m]<=.97*medians['stock'] and total[m]*97<=total['stock']*100
            and sum(v<times['stock'][c] for c,v in times[m].items())*3>=2*count}


def _automatic(fd,argv,game_id,orbit):
    global _auto_info
    _auto_info='Automatik · Werkstreiber. Bitte den 1080p-Kurztest ausführen.'
    try:
        key,apis,height=_target(argv,game_id,orbit)
        reports=_reports(include_720=height==720)
        # Always validate Full HD for the active driver, profile and API.
        # An optional 720p run can refine the choice for known 720p targets.
        # Other games must not depend on a second resolution.
        scores=[_scores(reports[1080],api) for api in apis]
        if height==720 and 720 in reports:
            try:
                scores=[_scores(reports[720],api) for api in apis]
            except (ValueError,KeyError,AttributeError,TypeError,OverflowError):
                pass  # An incomplete optional run does not replace valid Full HD data.
        # Unknown renderers must improve both GLES and Vulkan.
        candidates=[m for m in ('base','zge') if all(m in s for s in scores)]
        if not candidates:
            _auto_info='Automatik · Zuletzt Werkstreiber. Kein eindeutiger Vorteil im 3D-Test.'
            return None
        choice=min(candidates,key=lambda m:max(s[m] for s in scores))
        title=hashlib.sha256(os.fsencode(PROFILE_VERSION+'\0'+DIGEST+'\0'+key)).hexdigest()
        token=secrets.token_hex(16)
        # Write BEFORE spawn. Power loss, a launch exception or a crash leaves
        # this title on stock. Never block another title or change its selection.
        _auto_info='Automatik · Dieses Spiel bleibt nach einem Abbruch beim Werkstreiber.'
        f=os.open('trial.'+title,os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_WRONLY,0o600,dir_fd=fd)
        with os.fdopen(f,'wb') as stream:
            stream.write(token.encode('ascii'))
            stream.flush()
            os.fsync(stream.fileno())
        os.fsync(fd)
        _auto_info='Automatik · Zuletzt '+('ZGE-Basis.' if choice=='base' else 'ZGE mit Optimierungen.')
        return choice,'auto.'+title+'.'+token
    except (OSError,ValueError,RuntimeError,KeyError,AttributeError,TypeError,OverflowError):
        return None


def _finish_auto(fd,match,code):
    global _auto_info
    name='trial.'+match[1]
    f=os.open(name,os.O_NOFOLLOW|os.O_RDONLY|os.O_NONBLOCK,dir_fd=fd)
    with os.fdopen(f,'rb') as stream:
        if not stat.S_ISREG(os.fstat(f).st_mode) or stream.read(33)!=match[2].encode('ascii'):
            return
    if code==0:
        os.unlink(name,dir_fd=fd)
        os.fsync(fd)
    else:
        _auto_info='Automatik · Das abgebrochene Spiel startet künftig mit dem Werkstreiber.'


def prepare(env,argv,game_id=None):
    """Only tags eligible child launches. Never insert glibc paths into musl."""
    if not supported() or not argv: return False
    if not isinstance(env,dict) or not isinstance(argv,(list,tuple)):return False
    if not all(isinstance(s,(str,bytes,Path)) for s in argv):return False
    argv=list(map(os.fsdecode,argv))
    if any(not x or '\0' in x for x in argv):return False
    game=argv[0]
    if game==WRAPPER and (not argv[-1].startswith('/') or argv.count('-L')!=1 or argv.index('-L')+2>=len(argv) or
        not re.fullmatch(r'/opt/zocko-retro/cores/[a-zA-Z0-9_+-]{1,48}_libretro[.]so',argv[argv.index('-L')+1])):return False
    try:
        godot=_godot_game(env,argv)
        sdl=_sdl_game(env,argv)
    except (OSError,ValueError,RuntimeError,ImportError,AttributeError,KeyError):
        return False
    if game.endswith('/ASCHORBIT') and not godot:
        return False
    compatible=godot or sdl or _native(argv) or (game==WRAPPER and '-L' in argv)
    if any(k in env for k in ('LIBGL_ALWAYS_SOFTWARE','MESA_LOADER_DRIVER_OVERRIDE','ZGE_DRIVER','ZGE_SESSION','ZGE_OPT','ZGE_BO_PROBES','ZGE_BO_STATS','VK_DRIVER_FILES','VK_ICD_FILENAMES')):return False
    try:
        with _lock() as fd:
            state=_load(fd)
            mode=state.get('mode','stock')
            if mode=='stock':return False
            defaulted=state.get('defaulted',False)
            if defaulted and not compatible:return False
            if not available():
                if not defaulted:_save(fd,'stock','missing')
                return False
            if not compatible: return mode=='zge'  # cache only, never consume a one-off
            if mode=='auto':
                # The offscreen Mesa test does not benchmark SDL's presentation
                # layer. Do not award an SDL win based on unrelated measurements.
                if sdl:
                    global _auto_info
                    _auto_info='Automatik · Werkstreiber. Für ZGE EGL bitte Einmal oder Dauerhaft wählen.'
                    return False
                decision=_automatic(fd,argv,game_id,godot)
                if decision is None:return False
                choice,nonce=decision
            else:
                choice='zge'
                nonce=secrets.token_hex(16) if mode=='zge' else ''
                # Record the implicit choice only in the pending guard. A
                # crash or a power loss must leave a durable stock fallback.
                _save(fd,'stock',reason='default' if defaulted else '',pending=nonce)
            env.update(ZGE_DRIVER=VERSION,ZGE_OPT='1' if choice=='zge' else '0',
                       ZGE_BO_PROBES='3' if choice=='zge' else '1',ZGE_BO_STATS='1')
            if sdl:
                env.update(SDL_VIDEO_EGL_DRIVER=str(SDL_EGL),SDL_VIDEO_X11_FORCE_EGL='1',
                           SDL_EGL_LIBRARY=str(SDL_EGL),SDL_VIDEO_FORCE_EGL='1')
            if godot:
                prefix=str(GODOT_EGL.parent)+':' if _eligible_egl(GODOT_EGL) else ''
                env.update(LD_LIBRARY_PATH=f'{prefix}{BUNDLE}:{RETRO}',
                           LIBGL_DRIVERS_PATH=str(BUNDLE / 'dri'))
            if nonce:env['ZGE_SESSION']=nonce
            return True
    except (OSError,ValueError,RuntimeError):return False

def _ended(token,code):
    if not token:return
    try:
        with _lock() as fd:
            trial=re.fullmatch(r'auto[.]([0-9a-f]{64})[.]([0-9a-f]{32})',token)
            if trial:
                _finish_auto(fd,trial,code)
            else:
                state=_load(fd)
                if state.get('pending')!=token:return
                if code or not available():
                    _save(fd,'stock','fault' if code else 'missing')
                elif state.get('reason')=='default':
                    # The exact guard is still ours. Restore the implicit
                    # default without creating a permanent manual selection.
                    os.unlink('selection',dir_fd=fd)
                    os.fsync(fd)
                else:
                    _save(fd,'zge')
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
_RETURN='benchmark-once'
_expected_clock_test=None

def expect_clock_test(height):
    """Only a consumed start plan from the verified Pi boot can arm a recap."""
    global _expected_clock_test
    with _probe_guard:
        _expected_clock_test=height if height in ('720','1080') else None

def _remember_comparison(height,lines):
    # Store only the short display summary. This is separate from auto reports,
    # pending launch tokens and the privileged service's boot state.
    if not lines or not lines[0].startswith('P95 in ms'):return
    tmp=_RETURN+'.'+secrets.token_hex(10)
    with _lock() as fd:
        try:
            with os.fdopen(os.open(tmp,os.O_CREAT|os.O_EXCL|os.O_WRONLY|os.O_NOFOLLOW,
                                   0o600,dir_fd=fd),'w',encoding='utf-8') as stream:
                json.dump(dict(driver=DIGEST,height=height,lines=lines),stream,ensure_ascii=False)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(tmp,_RETURN,src_dir_fd=fd,dst_dir_fd=fd)
            os.fsync(fd)
        finally:
            try:os.unlink(tmp,dir_fd=fd)
            except FileNotFoundError:pass

def restore_comparison(system):
    """Consume once on a confirmed stock boot. Never execute saved actions."""
    global _probe_info
    try:
        if not (STORE/_RETURN).is_file():return
        profile=system({'action':'oc-status'})
        if (profile.get('ok') is not True or profile.get('bootProfile')!='werk'
                or profile.get('active') is not False):return
        with _probe_guard:
            if _probe_job is not None or _probe_info.get('lines'):return
            with _lock() as fd:
                with os.fdopen(os.open(_RETURN,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=fd),'rb') as src:
                    s=os.fstat(src.fileno())
                    os.unlink(_RETURN,dir_fd=fd)
                    os.fsync(fd)
                    if (not stat.S_ISREG(s.st_mode) or s.st_nlink!=1 or s.st_uid!=USER
                            or s.st_mode&0o077 or not 0<s.st_size<=8192):return
                    saved=json.loads(src.read(8193))
            if (not isinstance(saved,dict) or set(saved)!={'driver','height','lines'}
                    or saved['driver']!=DIGEST or saved['height'] not in ('720','1080')):return
            lines=saved['lines']
            if (not isinstance(lines,list) or not 6<=len(lines)<=9
                    or not all(isinstance(s,str) and 0<len(s)<=140 and s.isprintable() for s in lines)
                    or not lines[0].startswith('P95 in ms')):return
            _probe_info=dict(ok=True,running=False,restored=True,stress=False,
                             height=saved['height'],lines=lines)
            return dict(_probe_info)
    except (OSError,ValueError,TypeError,AttributeError,RuntimeError,RecursionError):
        return None

def _progress(pending):
    """communicate() reports cumulative, potentially incomplete stderr bytes."""
    if not pending:return {}
    if isinstance(pending,bytes):pending=pending.decode('utf-8','replace')
    markers=re.findall(r'^ZGE_PROGRESS ([1-9][0-9]{0,5}) (gles|vulkan|zink) (stock|base|zge)\n',
                       pending,re.MULTILINE)
    if not markers:return {}
    cycle,api,mode=markers[-1]
    graphics={'gles':'OpenGL ES','vulkan':'Vulkan','zink':'GLES über Zink'}
    driver={'stock':'Werkstreiber','base':'ZGE Basis','zge':'ZGE aktiv'}
    return dict(step=len(markers),phase=f'Runde {cycle} · {graphics[api]} · {driver[mode]}')

def _probe_output(child):
    # Keep draining both pipes. Only publish complete, validated progress
    # markers, never the driver's stderr or the path to the saved report.
    deadline=time.monotonic()+900
    while True:
        try:return child.communicate(timeout=0.75)
        except subprocess.TimeoutExpired as pending:
            progress=_progress(pending.stderr)
            with _probe_guard:
                if _probe_job is child:
                    _probe_info.update(progress)
                    if _probe_info.get('stopping'):
                        deadline=min(deadline,_probe_info['stopAt']+5)
        if time.monotonic()>=deadline:
            child.terminate()
            try:child.communicate(timeout=3)
            except subprocess.TimeoutExpired:
                child.kill()
                child.communicate()
            return None

def _probe_done(child, guard, remember=False):
    global _probe_job,_probe_info
    try:
        output=_probe_output(child)
        if output is None:
            result=['Zeitlimit des Grafiktests erreicht.']
        else:
            out,err=output
            result=[line[:140] for line in out.splitlines()[:9]]
            if child.returncode not in (0,2) or not result:
                last=err.strip().splitlines()[-1] if err.strip() else ''
                if child.returncode<0 or last.startswith(('ZGE_PROGRESS ','Bericht ·')):
                    last=''
                result=[last[:140] or 'Grafiktest ohne Ergebnis beendet.']
    except (OSError,ValueError):
        result=['Grafiktest konnte nicht ausgewertet werden.']
    finally:
        guard.close()
    with _probe_guard:
        if _probe_job is child:
            if _probe_info.get('stopping'):result=['Abgebrochen']
            elif remember and child.returncode in (0,2):
                try:_remember_comparison(_probe_info['height'],result)
                except (OSError,ValueError,RuntimeError):pass  # Never block the return to stock.
            _probe_info=dict(ok=True,running=False,lines=result,height=_probe_info['height'],
                             stress=_probe_info['stress'],combined=_probe_info.get('combined',False))
            _probe_job=None

def bench_request(data):
    global _probe_job,_probe_info,_expected_clock_test
    if (os.getuid()!=USER or os.geteuid()!=USER or not supported() or
        set(data)!={'action','task'} or data.get('action')!='video-driver-benchmark' or
        data.get('task') not in ('720','1080','stress720','stress1080','combo1080','status','stop')):
        return dict(ok=False,error='Ungültiger Test.')
    task=data['task']
    with _probe_guard:
        if task=='status':
            info=dict(_probe_info)
            if info['running']:
                info['elapsed']=max(0,int(time.monotonic()-info['started']))
            return info
        if task=='stop':
            if _probe_job is not None and not _probe_info.get('stopping'):
                _probe_info.update(stopping=True,stopAt=time.monotonic())
                _probe_job.terminate()
            return dict(_probe_info)
        if _probe_job is not None:return dict(ok=False,error='Ein Grafiktest läuft bereits.')
        remember=task==_expected_clock_test
        _expected_clock_test=None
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
            combined=task=='combo1080'
            stress=combined or task.startswith('stress')
            height='1080' if combined else task.removeprefix('stress')
            args=['/usr/bin/python3','-IBS',str(PROBE),'--height',height,
                  '--frames','120' if stress else '60','--rounds','3']
            if stress:args.append('--stress')
            if combined:args.append('--combined')
            proc=subprocess.Popen(args,
                    start_new_session=True,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                    text=True,encoding='utf-8',errors='replace')
        except (OSError,ImportError,ValueError):
            if guard is not None:guard.close()
            return dict(ok=False,error='Grafiktest konnte nicht gestartet werden.')
        _probe_info=dict(ok=True,running=True,lines=[],height=height,stress=stress,combined=combined,started=time.monotonic())
        _probe_job=proc
        try:threading.Thread(target=_probe_done,args=(proc,guard,remember),daemon=True,name='ZGE-benchmark').start()
        except RuntimeError:
            proc.terminate()
            guard.close()
            _probe_job=None
            _probe_info=dict(ok=True,running=False,lines=[])
            return dict(ok=False,error='Test konnte nicht überwacht werden.')
        return dict(_probe_info)
