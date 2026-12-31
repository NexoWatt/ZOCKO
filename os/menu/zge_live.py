"""Per-launch graphics telemetry. Never store game output, paths or ROM names."""
import contextlib
import json
import os
from pathlib import Path
import re
import select
import tempfile
import threading
import time

LIVE = Path('/run/user/1000/zge-live.json')
LIB = '/usr/share/zocko/linux/'
_LOCK = threading.Lock()
_current = None
_last = ''
_MESA = re.compile(rb'ZGE 0\.3\.0 (v3d|v3dv) opt=([01])')
_EGL = re.compile(rb'ZGE-EGL active opt=([01])')
_FPS = re.compile(rb'ZGE-EGL fps=([0-9]{1,5}\.[0-9])')
_LOST = re.compile(rb'\b(?:VK_ERROR_DEVICE_LOST|EGL_CONTEXT_LOST|GL_CONTEXT_LOST|VK_ERROR_INITIALIZATION_FAILED)\b')


def summary():
    with _LOCK:
        return _last


def _libraries(pid):
    # Read only filenames of mapped libraries from the game we just launched.
    with open(f'/proc/{pid}/maps', 'rb') as src:
        result=set()
        for i,line in enumerate(src):
            if i>=16384:
                break
            parts=line.split(maxsplit=5)
            if len(parts)==6 and parts[5].startswith((b'/usr/lib/', b'/opt/zocko-retro/lib/', LIB.encode())):
                result.add(os.fsdecode(parts[5].rstrip()))
        return result


def _publish(record):
    path=LIVE
    if path.parent.resolve(strict=True)!=path.parent or path.parent.stat().st_uid!=os.geteuid():
        return
    with tempfile.NamedTemporaryFile('w',dir=path.parent,delete=False) as f:
        try:
            json.dump(record,f,allow_nan=False)
            f.close()
            os.replace(f.name,path)
        finally:
            Path(f.name).unlink(missing_ok=True)


class Session:
    def __init__(self,title,env):
        self.title=title
        self.requested=bool(env.get('ZGE_DRIVER'))
        self.sdl=bool(env.get('SDL_VIDEO_EGL_DRIVER'))
        self.wanted=env.get('ZGE_OPT')=='1'
        self.token=env.get('ZGE_SESSION')
        self.created=time.monotonic()
        self.api=''
        self.mesa=self.egl=None
        self.fps=None
        self.sample=0.
        self.fault=False
        self.driver='unknown'
        self.backend=''
        self.tail=b''
        self.skip=False

    def feed(self,data):
        # Never accumulate arbitrary game logs. Parse only complete, bounded lines.
        lines=(self.tail+data).split(b'\n')
        self.tail=lines.pop()
        for line in lines:
            if not self.skip and len(line)<4096:
                self.line(line.rstrip(b'\r'))
            self.skip=False
        if len(self.tail)>4096 or self.skip:
            self.skip=True
            self.tail=b''

    def line(self,line):
        match=_MESA.fullmatch(line)
        if match:
            self.mesa=match[2]==b'1'
            self.api='Vulkan' if match[1]==b'v3dv' else 'GLES'
        elif (match:=_EGL.fullmatch(line)):
            self.egl=match[1]==b'1'
            if not self.api:
                self.api='GLES'
        elif (match:=_FPS.fullmatch(line)):
            self.fps=float(match[1])
            self.sample=time.monotonic()
        elif line==b'ZGE-EGL api=GLES':
            self.api='GLES'
        elif line==b'ZGE-EGL api=OpenGL':
            self.api='OpenGL'
        elif line==b'ZGE-EGL fault' or _LOST.search(line):
            self.fault=True

    def confirm(self,libs):
        """A launch flag alone is never evidence of a working renderer."""
        if self.sdl and self.egl is not None and LIB+'zge-egl/sdl/libzge-egl.so' in libs:
            self.backend='EGL'
            self.driver='zge' if self.egl else 'base'
        elif self.requested and self.mesa is not None:
            filename='libvulkan_broadcom.so' if self.api=='Vulkan' else 'libgallium-25.0.7.so'
            if LIB+'zge-mesa/'+filename in libs:
                self.backend='Mesa'
                self.driver='zge' if self.mesa else 'base'
        elif not self.requested and any(
            x.startswith(('/usr/lib/','/opt/zocko-retro/lib/')) and
            Path(x).name.startswith(('libgallium-','libvulkan_broadcom.so','v3d_dri.so')) for x in libs):
            self.driver='stock'
        if self.driver=='base' and self.wanted and not self.sdl:
            self.fault=True

    def report(self,pid,start,now,ended=False):
        global _last
        state='ended' if ended else 'error' if self.fault else 'active'
        if not ended and not self.fault and self.driver=='unknown' and now-self.created<8:
            state='starting'
        name={'zge':'ZGE 0.4.0','base':'ZGE Basis','stock':'Werkstreiber','unknown':'Treiber unbestätigt'}[self.driver]
        if self.backend=='EGL':
            name+=' · EGL'
        if self.fault and self.requested:
            name='Grafikstart oder Spiel abgebrochen · Rückfall auf Werkstreiber'
        with _LOCK:
            if _current is not self:
                return
            _last=('Zuletzt' if ended else 'Aktuell')+' · '+self.title+' · '+name
            with contextlib.suppress(OSError,ValueError,RuntimeError):
                _publish(dict(pid=pid,start=start,updated=now,title=self.title,state=state,
                              driver=self.driver,api=self.api,backend=self.backend,fault=self.fault,
                              fps=self.fps if now-self.sample<2.5 and self.egl is not None else None))

    def watch(self,proc):
        from game_sessions import _process
        from video_driver import _ended
        identity=_process(proc.pid)
        start=identity[1] if identity and identity[0]==proc.pid else 0
        stream=proc.stderr
        deadline=0.
        try:
            while proc.poll() is None:
                now=time.monotonic()
                if now>=deadline:
                    if start and _process(proc.pid)==identity:
                        if self.driver=='unknown' or self.api=='Vulkan' and self.backend!='Mesa':
                            with contextlib.suppress(OSError,ValueError):
                                self.confirm(_libraries(proc.pid))
                        self.report(proc.pid,start,now)
                    deadline=now+1
                timeout=max(0.,deadline-time.monotonic())
                if stream is None:
                    time.sleep(timeout)
                elif select.select([stream],[],[],timeout)[0]:
                    data=os.read(stream.fileno(),65536)
                    if data:
                        ready=self.mesa is not None or self.egl is not None
                        self.feed(data)
                        if not ready and (self.mesa is not None or self.egl is not None):
                            deadline=0.
                    else:
                        stream.close()
                        stream=None
            if stream is not None:
                # A child may retain its parent's stderr. Never wait for its EOF.
                os.set_blocking(stream.fileno(),False)
                for _ in range(8):
                    try:
                        data=os.read(stream.fileno(),65536)
                    except BlockingIOError:
                        break
                    if not data:
                        break
                    self.feed(data)
        except (OSError,ValueError,RuntimeError):
            self.fault=True
        finally:
            if stream is not None:
                stream.close()
            code=proc.wait()
            # Fail closed even after exit(0) if a requested launch never
            # reached the actual driver. Never kill or replay a running game.
            if self.requested and (code or self.driver=='unknown'):
                self.fault=True
            _ended(self.token,code or int(self.fault))
            self.report(proc.pid,start,time.monotonic(),ended=True)

    def start(self,proc):
        global _current, _last
        with _LOCK:
            _current=self
            _last=''
        threading.Thread(target=self.watch,args=(proc,),daemon=True,name='ZGE-live').start()


def create(argv,env,game_id):
    import video_driver as driver
    if not driver.supported() or os.getuid()!=1000 or os.geteuid()!=1000:
        return
    if not env or env.get('ZOCKO_SESSION')!='1':
        return
    if argv[0]==driver.WRAPPER:
        title='RetroArch'
        if '-L' in argv and argv.index('-L')+1<len(argv):
            core=Path(argv[argv.index('-L')+1]).name.removesuffix('_libretro.so')
            if re.fullmatch(r'[A-Za-z0-9_-]{1,48}',core):
                title+=' · '+core
    else:
        import game_graphics, native_games
        key,_=game_graphics._identify(list(argv),game_id)
        if not key or not key.startswith('native:'):
            return
        slug=key[7:]
        if slug=='zg-kardyron':
            title='KARDYRON'
        else:
            title=getattr(native_games.GAMES.get(slug),'name','Lokales Spiel')
    return Session(title,env)
