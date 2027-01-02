"""Fixed offscreen GLES 2 route for the isolated PC benchmark worker.

One path is repeated with three workloads. Compile, upload and pixel checks
are outside the sample interval. The HDMI output and X11 mode stay untouched.
"""
from array import array
from contextlib import ExitStack
import ctypes as c
from math import cos, sin, sqrt
from random import Random
import time


_VERTEX = b"""
attribute vec3 position;
attribute vec3 normal;
attribute vec2 texcoord;
attribute vec4 paint;
uniform vec4 eye;         // world position and yaw
uniform vec3 move;        // convoy translation
varying vec3 n;
varying vec3 relative;
varying vec2 uv;
varying vec4 material;
void main() {
    relative = position + move - eye.xyz;
    float s = sin(eye.w), k = cos(eye.w);
    vec3 p = vec3(k*relative.x-s*relative.z, relative.y, s*relative.x+k*relative.z);
    // 16:9, near .25, far 180. Slight downward view along the bridge.
    gl_Position = vec4(p.x*.9, p.y*1.6+p.z*.17, p.z*1.00278-.50070, p.z);
    uv = texcoord;
    material = paint;
    n = normal;
}
"""

_FRAGMENT = b"""
precision mediump float;
uniform sampler2D tile;
uniform vec4 sky;         // RGB and phase
uniform vec4 beacon;      // position relative to camera and time
varying vec3 n;
varying vec3 relative;
varying vec2 uv;
varying vec4 material;

float highlight(vec3 light, vec3 view) {
    return pow(max(dot(reflect(-light,n),view),0.),16.);
}

void main() {
    vec3 view = normalize(-relative);
    vec3 sun = normalize(vec3(-.6,.7,-.4));
    vec4 texel = texture2D(tile, uv);
    vec3 base = material.rgb * texel.rgb;
    float night = step(1.5,sky.w);
    float diffuse = max(dot(n,sun),0.);
    vec3 color = base*(vec3(.29,.34,.43)+vec3(1.,.83,.6)*diffuse);
    color += vec3(.38,.28,.18)*highlight(sun,view)*texel.a;
    color *= 1.-.77*night;
    if (sky.w > .5) {
        // A moving work light, metal highlights and a fine second UV layer.
        vec3 delta = beacon.xyz-relative;
        float falloff = 1./(1.+.045*dot(delta,delta));
        vec3 light = normalize(delta);
        color += vec3(.4,.8,1.)*falloff*
            (base*max(dot(light,n),0.)*2.+highlight(light,view)*texel.a);
        color *= .7+.38*texture2D(tile,uv.yx*3.4).r;
    }
    if (sky.w > 1.5) {
        // Paired lines of amber harbour lights along the carriageway.
        vec3 d = vec3(sign(relative.x)*5.-relative.x, 3.-relative.y,
                      mod(beacon.w*8.+relative.z+5.,10.)-5.);
        float halo = 1./(1.+.14*dot(d,d));
        vec3 lamp = normalize(d);
        color += vec3(1.,.34,.08)*halo*(base*max(dot(n,lamp),0.)*2.+
                                       highlight(lamp,view)*texel.a);
    }
    color += material.a*material.rgb*(.55+night);
    float fog = smoothstep(25.,150., length(relative));
    gl_FragColor = vec4(mix(color,sky.rgb,fog),1.);
}
"""

# RGB with emissive strength in the last component.
_ROAD = (.26, .30, .37, 0)
_STEEL = (.35, .43, .52, 0)
_OCHRE = (.96, .48, .12, 0)
_WHITE = (.9, .92, .88, .08)
_AMBER = (1., .42, .08, .95)
_CYAN = (.14, .86, 1., .95)
_STRIDE = 12


def _texture():
    """Seamless, repeatable 128 px panel material. Alpha controls gloss."""
    rng = Random(254)
    pixels = bytearray()
    for y in range(128):
        for x in range(128):
            a, b = x % 64, y % 32
            value = rng.randrange(193, 244)
            if a == 0 or b == 0:
                value //= 2
            elif a == 1 or b == 1:
                value = 250
            elif a in (4, 60) and b in (4, 28):
                value = 90
            pixels.extend((value, value, value, 255 if b < 20 else 100))
    return bytes(pixels)


def _geometry():
    """Build the static terrain, port and vehicles once. All draws use a VBO."""
    rng = Random(3455)
    buf = array("f")
    parts = []
    first = 0

    def group():
        nonlocal first
        end = len(buf) // _STRIDE
        parts.append((first, end - first))
        first = end

    def face(a, b, d, e, n, color, w, h):
        for point, u, v in ((a,0,0), (b,w,0), (d,w,h), (d,w,h), (e,0,h), (a,0,0)):
            buf.extend((*point, *n, u, v, *color))

    def block(x, y, z, w, h, depth, color):
        x0, x1 = x-w*.5, x+w*.5
        y0, y1 = y-h*.5, y+h*.5
        z0, z1 = z-depth*.5, z+depth*.5
        a, b, d, e = (x0,y0,z0), (x1,y0,z0), (x1,y1,z0), (x0,y1,z0)
        f, g, j, k = (x0,y0,z1), (x1,y0,z1), (x1,y1,z1), (x0,y1,z1)
        face(a,b,d,e,(0,0,-1),color,w*.25,h*.25)
        face(f,g,j,k,(0,0,1),color,w*.25,h*.25)
        face(a,f,k,e,(-1,0,0),color,depth*.25,h*.25)
        face(b,g,j,d,(1,0,0),color,depth*.25,h*.25)
        face(e,d,j,k,(0,1,0),color,w*.25,depth*.25)
        face(a,b,g,f,(0,-1,0),color,w*.25,depth*.25)

    def rock(a,b,d):
        u,v,w = (b[i]-a[i] for i in range(3))
        p,q,r = (d[i]-a[i] for i in range(3))
        nx,ny,nz = v*r-w*q,w*p-u*r,u*q-v*p
        scale = (1 if ny >= 0 else -1)/sqrt(nx*nx+ny*ny+nz*nz)
        shade = rng.uniform(.72, 1.)
        for x,y,z in (a,b,d):
            buf.extend((x,y,z,nx*scale,ny*scale,nz*scale,x*.16+y*.12,z*.16,
                        .73*shade,.44*shade,.34*shade,0))

    # Layered cliffs with shared patch edges. Water below the bridge.
    block(0,-3.3,124,120,.2,250,(.10,.44,.60,0))
    for sign in (-1, 1):
        previous = None
        for row in range(121):
            z = 2*row
            line = []
            for i in range(22):
                x = 14+i*2+2*sin(.08*z+sign)
                y = -4+min(i,9)*2.1+min(i,4)*(sin(.06*z+sign)+rng.uniform(-.6,.6))
                line.append((sign*x,y,z))
                if i and previous:
                    rock(previous[i-1],previous[i],line[i])
                    rock(line[i],line[i-1],previous[i-1])
            previous = line
    group()

    block(0,-.3,118,10,.6,236,_ROAD)
    for z in range(0,236,5):
        block(0,.02,z,.11,.025,2.4,_WHITE)
        for side in (-1,1):
            block(side*4.85,.45,z,.34,.9,4.98,_STEEL)
            block(side*4.85,.92,z,.20,.06,4.7,_CYAN)
            block(side*4.1,.02,z,.11,.02,5.,_OCHRE)
            if z % 10 == 0:
                block(side*4.95,2.,z,.14,4.,.14,_STEEL)
                block(side*4.95,4.,z,.36,.25,.36,_AMBER)
    group()

    # Working harbour, stacked containers, overhead trusses and gantries.
    for side in (-1,1):
        block(side*11,-1.,116,10,1.,232,_STEEL)
        for z in range(0,228,7):
            for lane in range(3):
                x = side*(8+2.7*lane)
                for level in range(rng.randrange(1,5)):
                    y = level*2.3+.64
                    block(x,y,z,2.48,2.25,6.35,rng.choice((_OCHRE,_STEEL,_WHITE,_ROAD)))
                    for offset in (-.96, .96):
                        block(x+offset,y,z-3.20,.1,2.12,.08,_STEEL)
            if z % 21 == 0:
                block(side*6,5.5,z,.68,12.,.82,_OCHRE)
                block(side*6,12,z,1.5,1.0,1.6,_STEEL)
                block(side*6,13,z,.44,1.,.44,_AMBER)
                if side == 1:
                    block(0,11.3,z,14,.62,.7,_OCHRE)
                    for i in range(-5,6):
                        block(i,10.95,z,.7,.14,.5,_CYAN if i % 2 else _STEEL)
    group()

    # Extra overhead service ducts and lamps for the night pass.
    for z in range(6,232,4):
        for side in (-1,1):
            block(side*5.25,6.,z,.24,7.,.25,_STEEL)
            for i in range(5):
                block(side*(5.2-.34*i),9.-.25*i,z,.42,.33,4.,_STEEL)
            block(side*3.9,7.7,z,.46,.12,3.,_AMBER)
    group()

    # A single detailed freight shuttle, reused with independent transforms.
    block(0,.86,0,1.8,.48,4.2,_STEEL)
    block(0,1.38,.22,1.63,.65,2.68,_OCHRE)
    block(0,1.9,.2,1.38,.5,1.64,(.10,.30,.39,0))
    for side in (-1,1):
        block(.68*side,.93,-2.14,.36,.13,.09,_AMBER)
        for z in (-1.36,1.36):
            block(.90*side,.58,z,.38,.76,.82,_ROAD)
            block(.90*side,.33,z,.4,.12,.87,_CYAN)
    group()
    return buf, parts


def render(width, height, duration, on_sample):
    """Report one completed frame at a time, using steady-clock seconds."""
    if (width, height) not in ((1280,720), (1920,1080), (2560,1440), (3840,2160)):
        raise ValueError("Unsupported resolution")
    if not 0 < duration <= 60:
        raise ValueError("Invalid benchmark duration")
    egl, gl = c.CDLL("libEGL.so.1"), c.CDLL("libGLESv2.so.2")
    ptr, integer, uint, string, real = c.c_void_p, c.c_int, c.c_uint, c.c_char_p, c.c_float

    def bind(lib, name, result, *args):
        fun = getattr(lib, name)
        fun.argtypes, fun.restype = args, result
        return fun

    def check(value):
        if not value:
            raise RuntimeError("PC scene rendering failed")

    def attrs(*items):
        return (integer*(len(items)+1))(*items, 0x3038)  # EGL_NONE

    with ExitStack() as cleanup:
        display = bind(egl, "eglGetDisplay", ptr, ptr)(None)
        check(display)
        check(bind(egl, "eglInitialize", uint, ptr, ptr, ptr)(display, None, None))
        cleanup.callback(bind(egl, "eglTerminate", uint, ptr), display)
        check(bind(egl, "eglBindAPI", uint, uint)(0x30A0))  # EGL_OPENGL_ES_API
        config, count = ptr(), integer()
        options = attrs(0x3033, 1, 0x3040, 4, 0x3024, 8, 0x3023, 8, 0x3022, 8, 0x3025, 16)
        choose = bind(egl, "eglChooseConfig", uint, ptr, ptr, ptr, integer, ptr)
        check(choose(display, options, c.byref(config), 1, c.byref(count)) and count.value == 1)
        surface = bind(egl, "eglCreatePbufferSurface", ptr, ptr, ptr, ptr)(
            display, config, attrs(0x3057, width, 0x3056, height))
        check(surface)
        cleanup.callback(bind(egl, "eglDestroySurface", uint, ptr, ptr), display, surface)
        query = bind(egl, "eglQuerySurface", uint, ptr, ptr, integer, ptr)
        for key, size in ((0x3057,width), (0x3056,height)):
            actual = integer()
            check(query(display, surface, key, c.byref(actual)) and actual.value == size)
        context = bind(egl, "eglCreateContext", ptr, ptr, ptr, ptr, ptr)(
            display, config, None, attrs(0x3098, 2))
        check(context)
        cleanup.callback(bind(egl, "eglDestroyContext", uint, ptr, ptr), display, context)
        current = bind(egl, "eglMakeCurrent", uint, ptr, ptr, ptr, ptr)
        check(current(display, surface, surface, context))
        cleanup.callback(current, display, None, None, None)
        renderer = bind(gl, "glGetString", string, uint)(0x1F01)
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
        attributes = ((b"position",3), (b"normal",3), (b"texcoord",2), (b"paint",4))
        for index, (name, _) in enumerate(attributes):
            bind(gl, "glBindAttribLocation", None, uint, uint, string)(program, index, name)
        bind(gl, "glLinkProgram", None, uint)(program)
        linked = integer()
        bind(gl, "glGetProgramiv", None, uint, uint, ptr)(program, 0x8B82, c.byref(linked))
        check(linked.value)
        bind(gl, "glUseProgram", None, uint)(program)
        get = bind(gl, "glGetUniformLocation", integer, uint, string)
        eye, move, sky, beacon, tile = (get(program,key) for key in (b"eye",b"move",b"sky",b"beacon",b"tile"))
        check(min(eye, move, sky, beacon, tile) >= 0)
        vertices, parts = _geometry()
        buf = uint()
        bind(gl, "glGenBuffers", None, integer, ptr)(1, c.byref(buf))
        bind(gl, "glBindBuffer", None, uint, uint)(0x8892, buf)
        bind(gl, "glBufferData", None, uint, c.c_ssize_t, ptr, uint)(
            0x8892, len(vertices)*vertices.itemsize, vertices.buffer_info()[0], 0x88E4)
        offset = 0
        for index, (_, size) in enumerate(attributes):
            bind(gl, "glEnableVertexAttribArray", None, uint)(index)
            bind(gl, "glVertexAttribPointer", None, uint, integer, uint, c.c_ubyte, integer, ptr)(
                index, size, 0x1406, 0, _STRIDE*4, offset)
            offset += size*4

        texture = uint()
        bind(gl, "glGenTextures", None, integer, ptr)(1, c.byref(texture))
        bind(gl, "glBindTexture", None, uint, uint)(0x0DE1, texture)
        bind(gl, "glTexImage2D", None, uint, integer, integer, integer, integer, integer, uint, uint, ptr)(
            0x0DE1, 0, 0x1908, 128, 128, 0, 0x1908, 0x1401, _texture())
        bind(gl, "glTexParameteri", None, uint, uint, integer)(0x0DE1, 0x2801, 0x2703)
        bind(gl, "glGenerateMipmap", None, uint)(0x0DE1)
        bind(gl, "glUniform1i", None, integer, integer)(tile, 0)
        bind(gl, "glEnable", None, uint)(0x0B71)  # GL_DEPTH_TEST
        bind(gl, "glViewport", None, integer, integer, integer, integer)(0, 0, width, height)
        clear = bind(gl, "glClear", None, uint)
        background = bind(gl, "glClearColor", None, real, real, real, real)
        uniform4 = bind(gl, "glUniform4f", None, integer, real, real, real, real)
        uniform3 = bind(gl, "glUniform3f", None, integer, real, real, real)
        draw = bind(gl, "glDrawArrays", None, uint, integer, integer)
        finish = bind(gl, "glFinish", None)
        error = bind(gl, "glGetError", uint)
        pixels = bind(gl, "glReadPixels", None, integer, integer, integer, integer, uint, uint, ptr)
        check(error() == 0)

        def frame(phase, t):
            # Repeat the same ten-second path using elapsed time, not FPS.
            x = 1.32*sin(t*.9)
            y = 2.5+.32*cos(t*1.65)
            z = 8.+7.8*t
            tint = ((.63,.8,.93), (.92,.67,.48), (.032,.068,.15))[phase]
            background(*tint, 1.)
            clear(0x4100)  # color + depth
            uniform4(eye, x,y,z,.095*cos(t*.9))
            uniform4(sky, *tint,phase)
            uniform4(beacon, 3.*cos(t*1.8)-x,5.-y,7.+4.*sin(t*1.2),t)
            uniform3(move, 0,0,0)
            for i in range(phase+2):
                draw(4, *parts[i])
            for i in range((2,12,24)[phase]):
                lane = -2.35 if i%2 else 2.35
                advance = (i//2)*11.+8.+(2.4*sin(t+i) if i%2 else 3.*cos(.7*t+i))
                uniform3(move, lane,.18*sin(2*t+i),z+advance)
                draw(4, *parts[4])
            finish()
            check(error() == 0)

        def readback():
            # The lower centre is carriageway in all three phases. Checking
            # multiple texels avoids brittle equality tests on one pixel.
            patch = (c.c_ubyte * (16*16*4))()
            pixels(width//2, height//4, 16, 16, 0x1908, 0x1401, patch)
            check(error() == 0 and any(patch[0::4]))
            return bytes(patch)

        frame(0,0.)
        before = readback()
        frame(0,2.)
        check(readback() != before)
        for phase in (1,2):
            frame(phase,0.)
            readback()
        start = previous = time.monotonic()
        while previous-start < duration:
            position = (previous-start)*3./duration
            phase = min(2, int(position))
            frame(phase, (position-phase)*10.)
            now = time.monotonic()
            on_sample(now-start, now-previous)
            previous = now
        return renderer.decode("ascii", "replace")[:120]
