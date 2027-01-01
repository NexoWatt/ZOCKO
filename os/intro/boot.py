"""One-shot ZOCKO startup. Vector paths and sound come only from the OS image."""
from math import cos, sin, pi
from pathlib import Path
import subprocess
import time

BASE = Path(__file__).resolve().parent
DURATION = 3.0
HDMI_LEAD = 2.0
FINAL_HOLD = .65
DARK, LIME = "#070b13", "#dfff54"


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
        width, height = 384, 256
    view = f'{640-width//2} {360-height//2} {width} {height}'

    def size(factor):
        return max(1, round(width * factor)), max(1, round(height * factor))

    # 1.5 design pixels per unit = 1920×1080. Scale only for larger TVs.
    return view, size(min(scale, 1.5)), size(scale)


def frame(t, art, width, height, view='0 0 1280 720'):
    """Monotonic seconds, with a final pose matching pc/splash.png (1920×1080)."""
    mark, word, badge = art
    if t < 0:
        # A short, silent lead-in while the TV locks on to the new video mode.
        # The main logo and its sound always start together after this step.
        phase = ease(t, -HDMI_LEAD, 0)
        spread = 12 + 235 * phase
        opacity = .72 * sin(pi * phase)
        return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="{view}">'
                f'<rect width="1280" height="720" fill="{DARK}"/>'
                f'<g opacity="{opacity:.3f}" fill="{LIME}">'
                f'<rect x="{640-spread:.1f}" y="267" width="{spread*2:.1f}" height="2"/>'
                + sparkle(640-spread, 268, 5) + sparkle(640+spread, 268, 5)
                + '</g></svg>').encode()
    z = ease(t, .13, .70)
    pop = ease(t, .12, .46) - ease(t, .46, .84)
    reveal = ease(t, .60, 1.10)
    dock = ease(t, .94, 1.14)
    pulse = ease(t, 1.02, 1.15) - ease(t, 1.15, 1.36)
    halo = .26 * (ease(t, 0, .34) - ease(t, .47, 1.57)) + .11 * pulse
    shine = ease(t, 1.21, 1.94)
    # The outline is clipped in original brand coordinates, so both eyes stay open.
    parts = [f'''<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="{view}">
    <defs>
      <radialGradient id="aura">
        <stop stop-color="#bada47"/><stop offset="1" stop-color="#96d314" stop-opacity="0"/>
      </radialGradient>
      <linearGradient id="beam"><stop stop-color="{LIME}" stop-opacity="0"/>
        <stop offset="1" stop-color="#fff"/></linearGradient>
      <linearGradient id="light"><stop stop-color="#fff" stop-opacity="0"/>
        <stop offset=".55" stop-color="#fff" stop-opacity=".85"/>
        <stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>
      <clipPath id="symbol">{mark.replace('fill-rule','clip-rule')}</clipPath>
      <clipPath id="title"><rect x="85" y="790" width="{1100*reveal:.2f}" height="300"/></clipPath>
    </defs>
    <rect width="1280" height="720" fill="{DARK}"/>
    <ellipse cx="640" cy="336" rx="298" ry="206" fill="url(#aura)" opacity="{halo:.3f}"/>''']
    if t < .55:
        # Two offset streaks meet the leading edge of the Z.
        arrival = ease(t, 0, .23)
        length = 146*sin(pi*ease(t, 0, .54))
        for sign in (-1, 1):
            parts.append(f'<g transform="translate(640 314) scale({sign} {sign})">'
                         f'<rect x="{-250+arrival*248-length:.1f}" y="-46" width="{length:.1f}" '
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
                             f'fill="{LIME}" opacity="{.82*(1-age):.2f}"/>')
    scale = .257 * (.74 + .26*z + .21*pop)
    parts.append(f'<g transform="translate(640 {314+39*(1-reveal):.2f}) scale({scale:.6f}) '
                 'translate(-634.5 -531.5)">')
    if z < 1:
        parts.append(f'<g clip-path="url(#symbol)"><path fill="none" stroke="{LIME}" '
                     f'stroke-width="254" stroke-linejoin="round" stroke-dasharray="{2010*z:.1f} 3000" '
                     'd="M302 352H939L320 708H1040"/></g>')
    else:
        parts.append(mark)
    if 0 < shine < 1:
        parts.append(f'<g clip-path="url(#symbol)"><rect transform="skewX(-19)" x="{100+1250*shine:.2f}" '
                     'y="255" width="216" height="550" fill="url(#light)"/></g>')
    parts.append('</g>')
    if reveal:
        parts.append(f'<g transform="translate(610 {431+12*(1-reveal):.2f}) scale(.227) '
                     'translate(-626.5 -934.5)" clip-path="url(#title)">'+word+'</g>')
    if dock:
        factor = .74 + .26*dock + .10*pulse
        parts.append(f'<g transform="translate({777+34*(1-dock):.2f} 431) scale({factor:.3f}) '
                     f'translate(-777 -431)" opacity="{dock:.3f}">{badge}</g>')
        parts.append(sparkle(808, 411, 19*pulse))
    if 1.53 < t < 2.08:
        parts.append(sparkle(719, 255, 13*sin(pi*ease(t, 1.53, 2.08))))
    return (''.join(parts)+'</svg>').encode()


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
        if started is None:
            lead = time.monotonic() - start_at
            if lead < 0:
                paint(lead)
                return True
            if mode == 'sound':
                try:
                    subprocess.Popen(['timeout', '4', 'paplay', '--stream-name=ZOCKO', str(BASE/'start.wav')],
                                     stdin=subprocess.DEVNULL)
                except OSError:
                    pass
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
