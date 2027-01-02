"""One-shot GALAXIO startup. Vector paths and sound come only from the OS image."""
from functools import lru_cache
from math import cos, sin, pi, hypot, radians
from pathlib import Path
import re
import subprocess
import time

BASE = Path(__file__).resolve().parent
DURATION = 3.0
HDMI_LEAD = 2.0
FINAL_HOLD = .65
DARK, GOLD = "#070b13", "#ffca47"


def read_mode(path):
    try:
        # Never interpret a setting as a command, filename or volume.
        if not path.is_symlink() and path.is_file():
            with path.open('rb') as f:
                mode = f.read(8).removesuffix(b'\n')
            if mode in (b'sound', b'silent', b'static'):
                return mode.decode('ascii')
    except OSError:
        return 'static'
    return 'sound'


def artwork(design):
    def inside(path):
        return path.read_text().split('>', 1)[1].split('</svg>')[0]
    return (inside(design/'mark.svg'), inside(design/'type.svg'), inside(BASE/'badge.svg'))


def ease(t, start, end):
    x = max(0., min(1., (t - start) / (end - start)))
    return x*x*(3-2*x)


def sparkle(x, y, radius):
    return (f'<path transform="translate({x:.2f} {y:.2f}) scale({radius:.3f})" '
            'fill="#fff" d="M-1 0Q0 -.06 0 -1Q.06 0 1 0Q0 .06 0 1Q-.06 0 -1 0Z"/>')


@lru_cache(maxsize=1)
def contours(mark):
    """Tessellate the three G segments, the orbit and the star once."""
    rings = []
    path = re.search(r' d="([^"]+)"', mark)[1]
    for op, args in re.findall(r'([A-Z])([^A-Z]*)', path):
        if op == 'Z':
            if points[-1] == points[0]:
                points.pop()
            rings.append(tuple((x-350, y-250) for x, y in points))
        elif op == 'H':
            points.append((float(args), points[-1][1]))
        else:
            numbers = iter(map(float, args.split()))
            controls = list(zip(numbers, numbers))
            if op == 'M':
                points = controls
            elif op == 'L':
                points.extend(controls)
            elif op in ('Q', 'C'):
                # De Casteljau subdivision for short corners and rounded ends.
                start = points[-1]
                steps = 6 if op == 'Q' else 12
                for i in range(1, steps+1):
                    u = i/steps
                    curve = [start, *controls]
                    while len(curve) > 1:
                        curve = [(x+u*(a-x), y+u*(b-y))
                                 for (x, y), (a, b) in zip(curve, curve[1:])]
                    points.append(curve[0])
            else:
                raise ValueError('Unexpected GALAXIO mark contour')
    return tuple(rings)


def solid_mark(t, mark):
    """Rotate the planet G in camera space and paint its visible walls back to front."""
    yaw = radians(-72 + 92*ease(t, .08, 1.07) - 24*ease(t, 1.07, 1.65) + 4*ease(t, 1.65, 1.94))
    pitch = radians(22 - 33*ease(t, .56, 1.25) + 11*ease(t, 1.25, 1.94))
    roll = radians(-18 + 23*ease(t, .12, .92) - 5*ease(t, .92, 1.82))
    cy, sy, cp, sp, cr, sr = cos(yaw), sin(yaw), cos(pitch), sin(pitch), cos(roll), sin(roll)
    amount = 1 - ease(t, 1.40, 1.94)
    depth = 76*amount
    lens = 1700

    def rotate(x, y, z):
        x, z = cy*x+sy*z, cy*z-sy*x
        y, z = cp*y-sp*z, cp*z+sp*y
        return cr*x-sr*y, sr*x+cr*y, z

    def project(x, y, z):
        x, y, z = rotate(x, y, z)
        k = lens/(lens-z)
        return 350+x*k, 250+y*k, z

    def vertex(x, y, z):
        x, y, z = project(x, y, z)
        return f'{x:.2f},{y:.2f}', z

    walls, front = [], []
    for index, ring in enumerate(contours(mark)):
        top = [vertex(x, y, 0) for x, y in ring]
        base = [vertex(x, y, -depth) for x, y in ring]
        front.append('M' + ' '.join(point for point, _ in top) + 'Z')
        for i, (x, y) in enumerate(ring):
            a, b = ring[i-1]
            nx, ny = y-b, a-x
            u, v, w = rotate(nx, ny, 0)
            if lens*w <= nx*x + ny*y:  # Normal faces away from the camera.
                continue
            light = max(0., (.46*u - .75*v + .47*w)/hypot(nx, ny))
            # The orbit and the star catch more light than the body.
            rgb = (255, 196, 60) if index >= 3 else (205, 124, 26)
            shade = .39 + .61*light
            color = '#%02x%02x%02x' % tuple(round(c*shade) for c in rgb)
            quad = (top[i-1], base[i-1], base[i], top[i])
            d = ' '.join(point for point, _ in quad)
            walls.append((sum(z for _, z in quad),
                          f'<path fill="{color}" stroke="{color}" d="M{d}Z"/>'))

    def gradient(name, colors):
        stops = []
        for offset, base_rgb, rgb in colors:
            tint = tuple(round(a+(b-a)*amount) for a, b in zip(base_rgb, rgb))
            stops.append(f'<stop offset="{offset}" stop-color="#%02x%02x%02x"/>' % tint)
        return (f'<linearGradient id="{name}" x2="0" y2="1">'
                + ''.join(stops) + '</linearGradient>')

    # At rest use the exact gold stops from the vector mark.
    face = gradient('face', [(0, (255, 241, 162), (255, 255, 219)),
                             (.45, (255, 202, 71), (255, 215, 91)),
                             (1, (239, 146, 30), (239, 135, 14))])
    rim = gradient('rim', [(0, (255, 255, 255), (255, 255, 255)),
                           (1, (255, 210, 80), (255, 210, 80))])
    profile = f'<path fill-rule="evenodd" d="{"".join(front)}"/>'
    # A thin shared stroke closes antialiasing seams between adjoining walls.
    body = (f'<defs>{face}{rim}</defs><g stroke-width="1.5" stroke-linejoin="round">'
            + ''.join(path for _, path in sorted(walls)) + '</g>'
            + f'<g fill="url(#face)" stroke="url(#rim)" stroke-linejoin="round" '
              f'stroke-width="{8*amount:.2f}">{profile}</g>')
    if .42 < t < .72:
        x, y, _ = project(222, -163, 0)
        body += sparkle(x, y, 42*sin(pi*ease(t, .42, .72)))
    return body, profile


def tile_geometry(t, scale):
    """Centred SVG crop, raster size and GTK size in the 1280×720 design grid."""
    # Keep the effective resolution of the *whole* scene, not a fixed-size
    # intermediate texture. Only the glow needs the full moving area. The
    # lead-in and the final logo are smaller, especially helpful on the Pi.
    if t < 0:
        width, height = 512, 208
    elif t < 1.66:
        width, height = 608, 464
    else:
        width, height = 384, 320
    view = f'{640-width//2} {360-height//2} {width} {height}'

    def size(factor):
        return max(1, round(width * factor)), max(1, round(height * factor))

    # 1.5 design pixels per unit = 1920×1080. Scale only for larger TVs.
    return view, size(min(scale, 1.5)), size(scale)


def frame(t, art, width, height, view='0 0 1280 720'):
    """Monotonic seconds, ending on the same pose as pc/splash.png (1920×1080)."""
    mark, word, badge = art
    if t < 0:
        # A short, silent lead-in while the TV locks on to the new video mode.
        # The main logo and its sound always start together after this step.
        phase = ease(t, -HDMI_LEAD, 0)
        spread = 12 + 235 * phase
        opacity = .72 * sin(pi * phase)
        return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="{view}">'
                f'<rect width="1280" height="720" fill="{DARK}"/>'
                f'<g opacity="{opacity:.3f}" fill="{GOLD}">'
                f'<rect x="{640-spread:.1f}" y="267" width="{spread*2:.1f}" height="2"/>'
                + sparkle(640-spread, 268, 5) + sparkle(640+spread, 268, 5)
                + '</g></svg>').encode()
    reveal = ease(t, .88, 1.42)
    dock = ease(t, 1.22, 1.60)
    pulse = ease(t, 1.30, 1.46) - ease(t, 1.46, 1.63)
    halo = .26 * (ease(t, 0, .34) - ease(t, .47, 1.57)) + .11 * pulse
    shine = ease(t, 1.21, 1.94)
    # Keep the exact original Béziers once the 3D mark has settled.
    scale = (.380 + .202*(1-ease(t, .53, .98))) * ease(t, .085, .38)
    body, profile = solid_mark(t, mark) if scale and shine < 1 else (mark, mark)
    clip = profile.replace('fill-rule','clip-rule') if 0 < shine < 1 else ''
    parts = [f'''<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="{view}">
    <defs>
      <radialGradient id="aura">
        <stop stop-color="#ffc553"/><stop offset="1" stop-color="#ec8e1c" stop-opacity="0"/>
      </radialGradient>
      <linearGradient id="beam"><stop stop-color="{GOLD}" stop-opacity="0"/>
        <stop offset="1" stop-color="#fff"/></linearGradient>
      <linearGradient id="light"><stop stop-color="#fff" stop-opacity="0"/>
        <stop offset=".55" stop-color="#fff" stop-opacity=".85"/>
        <stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>
      <clipPath id="symbol">{clip}</clipPath>
      <clipPath id="title"><rect x="0" y="0" width="{840*reveal:.2f}" height="108"/></clipPath>
    </defs>
    <rect width="1280" height="720" fill="{DARK}"/>
    <ellipse cx="640" cy="336" rx="298" ry="206" fill="url(#aura)" opacity="{halo:.3f}"/>''']
    if t < .55:
        # Two streaks converge along the angle of the orbit.
        arrival = ease(t, 0, .23)
        length = 146*sin(pi*ease(t, 0, .54))
        for sign in (-1, 1):
            parts.append(f'<g transform="translate(640 337) rotate(-17) scale({sign} {sign})">'
                         f'<rect x="{-250+arrival*248-length:.1f}" y="0" width="{length:.1f}" '
                         'height="2.4" fill="url(#beam)"/></g>')
    if .17 < t < 1.66:
        for i in range(24):
            age = ease(t, .17 + i%5*.028, .91 + i%7*.115)
            angle = i*pi/12 + .04
            distance = 46 + (126 + i*23%89)*age
            x, y = 640+distance*cos(angle), 329+distance*sin(angle)*.64
            size = (1.7 + i%4) * sin(age*pi)
            if i%7 == 0:
                parts.append(sparkle(x, y, size*2.7))
            else:
                parts.append(f'<rect x="{x:.2f}" y="{y:.2f}" width="{size:.2f}" height="{size:.2f}" '
                             f'fill="{GOLD}" opacity="{.82*(1-age):.2f}"/>')
    if scale:
        y = 309 + 44*(1-ease(t, .55, .98))
        parts.append(f'<g transform="translate(640 {y:.2f}) scale({scale:.6f}) '
                     'translate(-350 -250)">' + body)
        if 0 < shine < 1:
            parts.append(f'<g clip-path="url(#symbol)"><rect transform="skewX(-19)" x="{-164+1070*shine:.2f}" '
                         'y="-20" width="126" height="540" fill="url(#light)"/></g>')
        parts.append('</g>')
    if reveal:
        parts.append(f'<g transform="translate(640 {428+12*(1-reveal):.2f}) scale(.390) '
                     'translate(-420 -54)" clip-path="url(#title)">'+word+'</g>')
    if dock:
        factor = .74 + .26*dock + .06*pulse
        parts.append(f'<g transform="translate(640 {479+8*(1-dock):.2f}) scale({factor:.3f})" '
                     f'opacity="{dock:.3f}">{badge}</g>')
    if 1.53 < t < 2.08:
        parts.append(sparkle(724.36, 247.06, 26*sin(pi*ease(t, 1.53, 2.08))))
    return (''.join(parts)+'</svg>').encode()


def start_sound(mode, start_at):
    if mode != 'sound':
        return
    command = ['timeout', '10', '/usr/bin/python3', '-I', '-B',
               str(BASE.parent/'linux/audio_output.py'), '--intro', str(start_at)]
    try:
        subprocess.Popen(command, stdin=subprocess.DEVNULL)
    except OSError:
        pass


def run():
    mode = read_mode(Path.home()/'.config/zocko/intro-mode')
    if mode == 'static':
        return False  # The kiosk will install the still background directly.
    import gi
    gi.require_version('GdkPixbuf', '2.0')
    gi.require_version('Gtk', '3.0')
    gi.require_version('Rsvg', '2.0')
    from gi.repository import GdkPixbuf, GLib, Gtk, Rsvg

    art = artwork(BASE)
    window = Gtk.Window(type=Gtk.WindowType.POPUP)
    window.set_accept_focus(False)
    window.set_focus_on_map(False)
    display = window.get_display()
    monitor = display.get_primary_monitor() or display.get_monitor(0)
    box = monitor.get_geometry()
    window.move(box.x, box.y)
    window.set_default_size(box.width, box.height)
    style = Gtk.CssProvider()
    style.load_from_data(b'window { background: #070b13; }')
    window.get_style_context().add_provider(style, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
    image = Gtk.Image()
    window.add(image)
    # Only the central artwork changes. The surrounding background stays solid.
    scale = min(box.width/1280, box.height/720)

    def paint(t):
        view, raster, target = tile_geometry(t, scale)
        svg = Rsvg.Handle.new_from_data(frame(t, art, *raster, view))
        pixels = svg.get_pixbuf()
        if target != raster:
            pixels = pixels.scale_simple(*target, GdkPixbuf.InterpType.BILINEAR)
        image.set_from_pixbuf(pixels)

    paint(-HDMI_LEAD)
    window.show_all()
    # Put the exact final still underneath us until the launcher is ready.
    try:
        background = subprocess.Popen(['timeout', '-s', 'KILL', '5', 'feh', '--no-fehbg',
                                       '--image-bg', DARK, '--bg-max', str(BASE.parent/'splash.png')],
                                      stdin=subprocess.DEVNULL)
    except OSError:
        background = None

    start_at = started = None

    def animate():
        nonlocal start_at, started
        # Don't spend the animation budget on opening GTK or mapping X11.
        if start_at is None:
            if not window.get_mapped() or not image.is_drawable():
                return True
            display.sync()
            start_at = time.monotonic() + HDMI_LEAD
            # On both platforms allow the same stream to carry HDMI
            # warm-up silence followed by the unmodified three-second cue.
            start_sound(mode, start_at)
        if started is None:
            lead = time.monotonic() - start_at
            if lead < 0:
                paint(lead)
                return True
            started = time.monotonic()
        elapsed = time.monotonic() - started
        if elapsed >= 2.10:
            paint(2.10)
            # Even a slow final render gets its full on-screen hold.
            GLib.timeout_add(round(1000*(max(0., DURATION-elapsed)+FINAL_HOLD)), Gtk.main_quit)
            return False
        paint(elapsed)
        return True

    # Rendering a large 4K pixbuf can take longer than a timer interval.
    # Always give GTK's layout and redraw events priority over the next
    # frame, otherwise the display can remain blank until the final logo.
    GLib.timeout_add(32 if scale > 1.5 else 16, animate, priority=GLib.PRIORITY_DEFAULT_IDLE)
    Gtk.main()
    return background is not None and background.poll() == 0


if __name__ == '__main__':
    raise SystemExit(0 if run() else 1)
