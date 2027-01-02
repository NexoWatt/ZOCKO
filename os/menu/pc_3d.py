"""PC render probes and optional in-game metrics. Only the worker loads EGL/GLES."""
import json
import os
from pathlib import Path
import subprocess as sp
import sys
import threading
import time

SIZES = {"1080p": (1920, 1080), "720p": (1280, 720)}
DURATION = 3.0
TIMEOUT = 12
_lock = threading.Lock()
_child = None
_status = dict(ok=True, state="idle", running=False)

# 19 x 11 depth-tested cubes in perspective. Transform and light their faces
# in the shader. Every frame uses the same scene at both target resolutions.
_VERTEX = b"""
attribute vec3 corner;
attribute vec3 center;
attribute vec3 normal;
uniform float angle;
varying vec3 color;
void main(){
    float spin=angle+center.x*.23+center.y*.42;
    float c=cos(spin),s=sin(spin),t=cos(angle*.7),u=sin(angle*.7);
    mat3 rot=mat3(c,0.,s, 0.,1.,0., -s,0.,c)*mat3(1.,0.,0., 0.,t,u, 0.,-u,t);
    vec3 p=rot*corner+center;
    vec3 n=rot*normal;
    float light=.25+.75*max(0.,dot(n,normalize(vec3(-.25,.4,-1.))));
    color=light*(.65+.35*cos(vec3(0.,2.,4.)+spin));
    gl_Position=vec4(p.x*1.125,p.y*2.,p.z*(21./19.)-40./19.,p.z);
}
"""
_FRAGMENT = b"""
precision mediump float;
varying vec3 color;
void main(){gl_FragColor=vec4(color,1.);}
"""


def _mesh():
    from array import array
    vertices = array("f")
    for x in range(-9, 10):
        for y in range(-5, 6):
            center = (x*.9, y*.9, 10.+((x+y) % 3)*.3)
            for axis in range(3):
                for sign in (-1, 1):
                    normal = [0, 0, 0]
                    normal[axis] = sign
                    for a, b in ((-1,-1), (-1,1), (1,1), (1,1), (1,-1), (-1,-1)):
                        corner = list(normal)
                        corner[(axis+1) % 3] = a
                        corner[(axis+2) % 3] = b
                        vertices.extend(v*.34 for v in corner)
                        vertices.extend(center)
                        vertices.extend(normal)
    return vertices


def _render(preset):
    import ctypes as c
    width, height = SIZES[preset]
    ptr, integer, uint, string = c.c_void_p, c.c_int, c.c_uint, c.c_char_p
    egl, gl = c.CDLL("libEGL.so.1"), c.CDLL("libGLESv2.so.2")

    def bind(lib, name, result, *args):
        fun = getattr(lib, name)
        fun.argtypes, fun.restype = args, result
        return fun

    def check(value):
        if not value:
            raise RuntimeError("3D probe failed")

    def attrs(*items):
        return (integer*(len(items)+1))(*items, 0x3038)  # EGL_NONE

    display = bind(egl, "eglGetDisplay", ptr, ptr)(None)
    check(display)
    check(bind(egl, "eglInitialize", uint, ptr, ptr, ptr)(display, None, None))
    check(bind(egl, "eglBindAPI", uint, uint)(0x30A0))  # EGL_OPENGL_ES_API
    config, count = ptr(), integer()
    # EGL_PBUFFER_BIT, EGL_OPENGL_ES2_BIT, RGB888 and a depth buffer.
    options = attrs(0x3033, 1, 0x3040, 4, 0x3024, 8, 0x3023, 8, 0x3022, 8, 0x3025, 16)
    choose = bind(egl, "eglChooseConfig", uint, ptr, ptr, ptr, integer, ptr)
    check(choose(display, options, c.byref(config), 1, c.byref(count)) and count.value == 1)
    surface = bind(egl, "eglCreatePbufferSurface", ptr, ptr, ptr, ptr)(
        display, config, attrs(0x3057, width, 0x3056, height))
    check(surface)
    context = bind(egl, "eglCreateContext", ptr, ptr, ptr, ptr, ptr)(
        display, config, None, attrs(0x3098, 2))
    check(context)
    current = bind(egl, "eglMakeCurrent", uint, ptr, ptr, ptr, ptr)
    check(current(display, surface, surface, context))
    version = bind(gl, "glGetString", string, uint)
    renderer = version(0x1F01)
    check(renderer)
    program = bind(gl, "glCreateProgram", uint)()
    for kind, source in ((0x8B31, _VERTEX), (0x8B30, _FRAGMENT)):
        shader = bind(gl, "glCreateShader", uint, uint)(kind)
        bind(gl, "glShaderSource", None, uint, integer, ptr, ptr)(shader, 1, c.byref(string(source)), None)
        bind(gl, "glCompileShader", None, uint)(shader)
        compiled = integer()
        bind(gl, "glGetShaderiv", None, uint, uint, ptr)(shader, 0x8B81, c.byref(compiled))
        check(compiled.value)
        bind(gl, "glAttachShader", None, uint, uint)(program, shader)
        bind(gl, "glDeleteShader", None, uint)(shader)
    vertices = _mesh()
    address, length = vertices.buffer_info()
    for index, name in enumerate((b"corner", b"center", b"normal")):
        bind(gl, "glBindAttribLocation", None, uint, uint, string)(program, index, name)
        bind(gl, "glEnableVertexAttribArray", None, uint)(index)
        bind(gl, "glVertexAttribPointer", None, uint, integer, uint, c.c_ubyte, integer, ptr)(
            index, 3, 0x1406, 0, 36, address+index*12)
    bind(gl, "glLinkProgram", None, uint)(program)
    linked = integer()
    bind(gl, "glGetProgramiv", None, uint, uint, ptr)(program, 0x8B82, c.byref(linked))
    check(linked.value)
    bind(gl, "glUseProgram", None, uint)(program)
    angle = bind(gl, "glGetUniformLocation", integer, uint, string)(program, b"angle")
    check(angle >= 0)
    bind(gl, "glEnable", None, uint)(0x0B71)  # GL_DEPTH_TEST
    bind(gl, "glViewport", None, integer, integer, integer, integer)(0, 0, width, height)
    clear = bind(gl, "glClear", None, uint)
    uniform = bind(gl, "glUniform1f", None, integer, c.c_float)
    draw = bind(gl, "glDrawArrays", None, uint, integer, integer)
    finish = bind(gl, "glFinish", None)
    error = bind(gl, "glGetError", uint)
    pixels = bind(gl, "glReadPixels", None, integer, integer, integer, integer, uint, uint, ptr)

    def frame(rotation):
        clear(0x4100)  # color + depth
        uniform(angle, rotation)
        draw(4, 0, length//9)  # triangles
        finish()  # Count only completed frames, not queued draws.
        check(error() == 0)

    def sample():
        color = (c.c_ubyte * 4)()
        pixels(width//2, height//2, 1, 1, 0x1908, 0x1401, color)
        check(error() == 0 and any(color[:3]))
        return bytes(color)

    frame(0.)
    before = sample()
    frame(1.)
    check(sample() != before)
    frames = 0
    start = time.monotonic()
    while time.monotonic()-start < DURATION:
        frame(frames*.025)
        frames += 1
    seconds = time.monotonic()-start
    sample()
    current(display, None, None, None)
    bind(egl, "eglDestroySurface", uint, ptr, ptr)(display, surface)
    bind(egl, "eglDestroyContext", uint, ptr, ptr)(display, context)
    bind(egl, "eglTerminate", uint, ptr)(display)
    return dict(renderer=renderer.decode("ascii", "replace")[:120], frames=frames, seconds=seconds)


def _result(raw):
    data = json.loads(raw)
    if type(data) is not dict:
        raise ValueError
    frames, seconds, name = data["frames"], data["seconds"], data["renderer"]
    if (type(frames) is not int or not 1 <= frames < 1_000_000 or
            type(seconds) is not float or not DURATION <= seconds <= TIMEOUT or
            type(name) is not str or not 1 <= len(name) <= 120 or not name.isprintable()):
        raise ValueError
    accelerated = _acceleration(name)
    return dict(state="done", renderer=name, accelerated=accelerated, frames=frames,
                seconds=round(seconds, 3), fps=round(frames/seconds, 1))


def _acceleration(name):
    import hardware
    # EGL may choose a different device from GLX on a hybrid laptop.
    if hardware.SOFTWARE.search(name):
        accelerated = False
    else:
        device, direct = hardware._gl(hardware._probe("/usr/bin/glxinfo", "-B"))
        accelerated = direct if device == name else None
    return accelerated


# The short cube probe stays comparable with older releases. The heavier
# test uses a fixed local scene, no scripts, arguments or shaders from IPC.
HEAVY = {"high1080": (1920,1080), "high720": (1280,720), "high1440": (2560,1440), "high2160": (3840,2160)}
SCENE_SECONDS = 30
SCENE_TIMEOUT = 43
METER = Path.home() / ".config/zocko/pc-game-meter"


def _meter(enabled=None):
    import game_graphics
    try:
        if enabled is not None:
            game_graphics._write(METER, b"1" if enabled else b"0")
        return dict(ok=True, enabled=game_graphics._read(METER, 1) == b"1")
    except FileNotFoundError:
        if enabled is None:
            return dict(ok=True, enabled=False)
    except (ValueError, RuntimeError, OSError):
        pass
    return dict(ok=False, error="Die Einstellung für die FPS-Anzeige ist nicht verfügbar.")


def game_meter(env):
    """Verified local game only. Never load a plugin or accept HUD commands from the UI."""
    child = {k:v for k,v in env.items() if not k.startswith("GALLIUM_HUD")}
    if _meter().get("enabled"):
        child.update(GALLIUM_HUD="simple,fps,frametime,cpu", GALLIUM_HUD_PERIOD="0.5")
    return child


def _scene(preset):
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import pc_scene
    batch = []
    sent = 0

    def send(elapsed, frame_seconds):
        nonlocal sent
        batch.append(frame_seconds)
        if elapsed - sent >= .45 or len(batch) >= 1024:
            print(json.dumps(batch, separators=(",",":")), flush=True)
            sent = elapsed
            batch.clear()

    renderer = pc_scene.render(*HEAVY[preset], SCENE_SECONDS, send)
    if batch:
        print(json.dumps(batch, separators=(",",":")), flush=True)
    print(json.dumps({"renderer":renderer}), flush=True)


class Measurements:
    def __init__(self):
        self.times = []
        self.elapsed = 0.
        self.phases = [[0,0.] for _ in range(3)]
        self.history = []
        self.count = 0
        self.slow30 = self.slow60 = 0

    def add(self, batch):
        if type(batch) is not list or not 1 <= len(batch) <= 1024 or len(self.times)+len(batch)>250000:
            raise ValueError
        for dt in batch:
            if type(dt) not in (int,float) or not 0 < dt <= SCENE_TIMEOUT:
                raise ValueError
            phase = min(2, int(self.elapsed * 3 / SCENE_SECONDS))
            self.phases[phase][0] += 1
            self.phases[phase][1] += dt
            self.elapsed += dt
            if self.elapsed > SCENE_TIMEOUT:
                raise ValueError
            self.times.append(dt)
            # Allow for timer granularity at the exact 30 and 60 Hz boundaries.
            self.slow30 += dt > 1/30 + .5e-9
            self.slow60 += dt > 1/60 + .5e-9
            # Count completions in fixed one-second bins. Crossing a boundary
            # late must not shift subsequent bins or conceal an entire stall.
            while len(self.history) < SCENE_SECONDS and self.elapsed > len(self.history)+1+1e-8:
                self.history.append(self.count)
                self.count = 0
            self.count += 1
            if len(self.history) < SCENE_SECONDS and self.elapsed >= len(self.history)+1-1e-8:
                self.history.append(self.count)
                self.count = 0

    def status(self):
        ordered = sorted(self.times)
        n = len(ordered)
        if not n:
            raise ValueError
        # 1% low is the reciprocal of the mean duration of the slowest
        # one percent. The p99 figure is a distinct nearest-rank percentile.
        worst = (n+99)//100
        low = round(worst / sum(ordered[-worst:]),1) if n >= 100 else None
        p99 = round(1000*ordered[(99*n+99)//100-1],2) if n >= 100 else None
        span = 0.
        for recent, dt in enumerate(reversed(self.times), 1):
            span += dt
            if span >= 1:
                break
        live = round(recent/span,1)
        return dict(frames=n, seconds=round(self.elapsed,3), fps=round(n/self.elapsed,1),
                    liveFps=live, lowFps=low, p99Ms=p99, avgMs=round(1000*self.elapsed/n,2),
                    slow30=self.slow30, slow60=self.slow60, history=self.history.copy(),
                    phase=min(3, 1+int(self.elapsed*3/SCENE_SECONDS)),
                    phaseFps=[round(n/t,1) if t else None for n,t in self.phases])


def _resources():
    import hardware
    temp = hardware._temperature()
    _, ram = hardware._memory()
    metrics = dict(cpuTemp=temp, ramAvailable=ram, cpuLoad=hardware._load())
    if temp is None or temp <= 0:
        return metrics, "CPU-Temperatur nicht lesbar. Spielelast bleibt aus."
    if temp >= 75:
        return metrics, "Temperaturgrenze erreicht. PC abkühlen lassen und Kühlung prüfen."
    if ram is None or ram < 768:
        return metrics, "Zu wenig freier Arbeitsspeicher für den 3D-Lasttest."
    return metrics, ""


def _watch_scene(child):
    """Monitor even when the dialog is hidden or the GPU stops responding."""
    import select
    deadline = time.monotonic() + SCENE_TIMEOUT
    sample_at, peak = 0., 0
    frames = Measurements()
    renderer = None
    data = b""
    fd = child.stdout.fileno()
    while True:
        now = time.monotonic()
        if now >= deadline:
            raise sp.TimeoutExpired("3D",SCENE_TIMEOUT)
        if now >= sample_at:
            metrics, reason = _resources()
            peak = max(peak,metrics["cpuTemp"] or 0)
            with _lock:
                if child is not _child or not _status["running"]:
                    return dict(state="stopped")
                _status.update(metrics,peakTemp=peak or None)
            if reason:
                return dict(state="failed",error=reason)
            sample_at = now+.4
        if not select.select([fd],[],[],.2)[0]:
            continue
        chunk = os.read(fd,32768)
        if not chunk:
            break
        data += chunk
        while b"\n" in data:
            row, data = data.split(b"\n",1)
            if len(row)>24576 or renderer is not None:
                raise ValueError
            event = json.loads(row)
            if type(event) is dict:
                if set(event)!={"renderer"}:
                    raise ValueError
                renderer=event["renderer"]
                if not isinstance(renderer,str) or not 1<=len(renderer)<=120 or not renderer.isprintable():
                    raise ValueError
            else:
                frames.add(event)
                update = frames.status()
                with _lock:
                    if child is not _child or not _status["running"]:
                        return dict(state="stopped")
                    _status.update(update)
        if len(data)>24576:
            raise ValueError
    child.wait(timeout=max(.1,deadline-time.monotonic()))
    import signal
    if child.returncode == -signal.SIGALRM:
        raise sp.TimeoutExpired("3D", SCENE_TIMEOUT)
    if (data or child.returncode or not renderer or frames.elapsed+.001 < SCENE_SECONDS
            or not all(n for n, _ in frames.phases)):
        raise ValueError
    metrics, reason = _resources()
    if reason:
        return dict(metrics, state="failed",error=reason,peakTemp=max(peak,metrics.get("cpuTemp") or 0))
    return dict(frames.status(),**metrics,peakTemp=max(peak,metrics["cpuTemp"]),state="done",
                renderer=renderer,accelerated=_acceleration(renderer))


def _collect(child, guard, intensive=False):
    global _child
    try:
        if intensive:
            report = _watch_scene(child)
        else:
            raw, _ = child.communicate(timeout=TIMEOUT)
            if child.returncode:
                raise ValueError
            report = _result(raw)
    except sp.TimeoutExpired:
        if not intensive:
            child.kill()
            child.communicate()
        report = dict(state="failed", error="Das Zeitlimit des 3D-Tests wurde erreicht.")
    except (OSError, ValueError, KeyError, TypeError, RecursionError, OverflowError, sp.SubprocessError):
        report = dict(state="failed", error="Kein gültiges 3D-Ergebnis. Prüfe die Grafikbeschleunigung.")
    finally:
        if intensive:
            if child.poll() is None:
                child.kill()
            child.wait()
            child.stdout.close()
        guard.close()
    with _lock:
        if _child is child:
            if _status["running"]:
                _status.update(report, running=False)
            _child = None


def request(data):
    global _child, _status
    # Never accept a display, shader, driver, command, timeout or PID via IPC.
    if (type(data) is not dict or data.get("action") != "pc-3d" or
            os.getuid() != 1000 or os.geteuid() != 1000 or os.uname().machine != "x86_64" or
            os.getenv("XDG_SESSION_TYPE") != "x11" or os.getenv("DISPLAY") != ":0"):
        return dict(ok=False, error="Nur in der lokalen PC-Sitzung verfügbar.")
    with _lock:
        if data.get("task") == "meter":
            if data == {"action":"pc-3d", "task":"meter"}:
                return _meter()
            if set(data) == {"action","task","enabled"} and type(data["enabled"]) is bool:
                return _meter(data["enabled"])
            return dict(ok=False,error="Ungültige FPS-Einstellung.")
        if data == {"action":"pc-3d", "task":"status"}:
            return dict(_status)
        if data == {"action":"pc-3d", "task":"stop"}:
            if _child is not None and _status["running"]:
                _child.kill()
                _status.update(running=False, state="stopped")
            return dict(_status)
        if (set(data) != {"action","task","preset"} or data["task"] != "start" or
                type(data["preset"]) is not str or data["preset"] not in (*SIZES, *HEAVY)):
            return dict(ok=False, error="Ungültiger 3D-Test.")
        if _child is not None:
            return dict(ok=False, error="Ein 3D-Test läuft bereits.")
        import game_sessions
        import fcntl
        live = game_sessions.request({"action":"sessions"})
        if not live.get("ok") or any(s["kind"] != "web" for s in live.get("sessions", [])):
            return dict(ok=False, error="Beende zuerst das laufende Spiel.")
        intensive = data["preset"] in HEAVY
        if intensive:
            _, reason = _resources()
            if reason:
                return dict(ok=False,error=reason)
        guard = None
        try:
            guard = Path("/etc/zocko-id").open("rb")
            fcntl.flock(guard, fcntl.LOCK_SH | fcntl.LOCK_NB)
            child = sp.Popen(["/usr/bin/python3", "-IBS", str(Path(__file__).resolve()), data["preset"]],
                             stdin=sp.DEVNULL, stdout=sp.PIPE, stderr=sp.DEVNULL,
                             env=dict(DISPLAY=":0", XAUTHORITY="/run/user/1000/Xauthority",
                                      XDG_RUNTIME_DIR="/run/user/1000", HOME="/home/zocko",
                                      LC_ALL="C", EGL_PLATFORM="x11", LP_NUM_THREADS="2"))
        except OSError:
            if guard:
                guard.close()
            return dict(ok=False, error="Der 3D-Test konnte nicht gestartet werden.")
        _child = child
        _status = dict(ok=True, state="running", running=True, preset=data["preset"])
        try:
            threading.Thread(target=_collect, args=(child, guard, intensive), daemon=True, name="PC-3D").start()
        except RuntimeError:
            child.kill()
            child.communicate()
            guard.close()
            _child = None
            _status.update(state="failed", running=False, error="Der 3D-Test konnte nicht überwacht werden.")
        return dict(_status)


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in (*SIZES, *HEAVY) or os.getuid() != 1000 or os.geteuid() != 1000:
        raise SystemExit(2)
    import signal
    if sys.argv[1] in HEAVY:
        signal.alarm(SCENE_TIMEOUT)
        _scene(sys.argv[1])
    else:
        signal.alarm(TIMEOUT)
        print(json.dumps(_render(sys.argv[1])))
