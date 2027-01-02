"""Non-interactive Pi game HUD. Start on demand, exit on focus loss or stale data."""
import ctypes as c
import json
import os
from pathlib import Path
import stat
import sys
import time

LIVE = Path('/run/user/1000/zge-live.json')
MISSING = '—'


def live(path, process, now):
    """Match the current boot's volatile status to the exact launching process."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
        with os.fdopen(fd, 'rb') as src:
            info = os.fstat(fd)
            if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid()
                    or info.st_mode & 0o022 or not 0 < info.st_size <= 4096):
                return
            data = json.loads(src.read(4097))
        if not isinstance(data, dict) or data.get('state') not in ('active', 'starting', 'error'):
            return
        pid, start, updated = data['pid'], data['start'], data['updated']
        if (type(pid) is int and type(start) is int and type(updated) in (float, int)
                and -0.5 <= now - updated <= 5 and process(pid) == (pid, start)):
            return data
    except (OSError, ValueError, KeyError, RecursionError, OverflowError):
        return


def foreground(data, owner, process):
    """A child rendering window may share the game's Linux session."""
    if data and owner:
        client = process(owner)
        return bool(client and client[0] == data['pid'] and client[1] >= data['start'])
    return False


def gpu_load(pi, sensors, drm, previous):
    # Prefer the same render-queue measure as the combined test. An explicit
    # busy gauge is a different metric and keeps its own label.
    current = sensors.render_ticks()
    if current is not None:
        return current, pi.render_usage(previous, current), True
    gauge = pi._number(pi._read(drm/'device/gpu_busy_percent'), 0, 100) if drm else None
    return None, gauge, False


def rows(data, sample, cpu, gpu, render=False):
    def number(value, suffix):
        return f'{value:.0f} {suffix}' if value is not None else f'{MISSING} {suffix}'

    driver, api = data.get('driver'), data.get('api')
    if data['state'] == 'error' or data.get('fault'):
        name, tone = 'Grafikfehler', 'warning'
    elif data['state'] == 'starting':
        name, tone = 'Treiber wird geprüft', 'pending'
    elif driver == 'zge':
        name, tone = ('ZGE 0.4.3 · EGL' if data.get('backend') == 'EGL' else 'ZGE 0.4.3'), 'active'
    elif driver == 'base':
        name, tone = 'ZGE · Basis', 'plain'
    elif driver == 'stock':
        name, tone = 'Werkstreiber', 'plain'
    else:
        name, tone = 'Treiber unbestätigt', 'pending'
    # Never carry a previous interval across a failed or pending context.
    measuring = (data['state'] == 'active' and not data.get('fault')
                 and driver in ('zge', 'base') and api in ('GLES', 'OpenGL'))
    fps = data.get('fps') if measuring else None
    fps = fps if type(fps) in (float, int) and 0 <= fps < 100000 else None

    def interval(field):
        ms = data.get(field) if measuring else None
        return (f'{ms:.1f} ms'.replace('.', ',')
                if type(ms) in (float, int) and 0.1 <= ms <= 60000 else f'{MISSING} ms')

    ram, free = sample.get('total_mib'), sample.get('available_mib')
    memory = (f'{(ram-free)/1024:.1f} / {ram/1024:.1f} GiB'.replace('.', ',')
              if ram and free is not None and 0 <= free <= ram else MISSING)
    flags = sample.get('throttled')
    throttle = ('Unbekannt' if type(flags) is not int else 'Unterspannung' if flags & 1
                else 'Aktiv' if flags & 14 else 'Keine')
    arm = sample.get('arm_measured_mhz')
    cpu_label = 'CPU-Soll' if not arm and sample.get('cpu_mhz') else 'CPU'
    return (
        (name, number(fps, 'FPS'), tone),
        ('Bildabstand P95', interval('p95_ms'), 'plain'),
        ('Spitze', interval('peak_ms'), 'plain'),
        ('Grafik-API', api if api in ('GLES', 'Vulkan', 'OpenGL') else MISSING, 'plain'),
        (cpu_label, number(arm or sample.get('cpu_mhz'), 'MHz') + '  ·  ' + number(cpu, '%'), 'plain'),
        ('V3D Render' if render else 'V3D', number(sample.get('v3d_mhz'), 'MHz') + '  ·  ' + number(gpu, '%'), 'plain'),
        ('RAM', memory, 'plain'),
        ('Temperatur', number(sample.get('temp_c'), '°C'), 'plain'),
        ('Lüfter', number(sample.get('fan_rpm'), 'U/min'),
         'warning' if sample.get('fan_rpm') == 0 and (sample.get('temp_c') or 0) >= 60 else 'plain'),
        ('Drosselung', throttle, 'warning' if throttle in ('Unterspannung', 'Aktiv') else 'plain')
    )


def panel(Gtk, rect, values):
    # Override-redirect, pass-through input region. Keep X11 focus and the full
    # display resolution with the game even when it runs in exclusive fullscreen.
    hud = Gtk.Window(type=Gtk.WindowType.POPUP, title='GALAXIO OS · Leistung')
    hud.set_accept_focus(False)
    hud.set_focus_on_map(False)
    hud.set_keep_above(True)
    hud.set_resizable(False)
    hud.set_name('zge')
    hud.realize()
    hud.get_window().set_pass_through(True)
    unit = max(10, round(16 * min(rect.width / 1280, rect.height / 720)))
    hud.move(rect.x + unit, rect.y + unit)
    css = Gtk.CssProvider()
    css.load_from_data(f"""
        #zge {{ background: #101935; border: 1px solid #53658b; }}
        #zge label {{ font: {unit}px sans-serif; color: #b7c8e8; }}
        #zge .value {{ font-weight: bold; color: #f3f6ff; }}
        #zge .active {{ color: #8cf7aa; }}
        #zge .warning {{ color: #ffb16d; }}
        #zge .pending {{ color: #ffec83; }}
        #zge .hint {{ font-size: {round(unit * .83)}px; color: #a4b7df; }}
    """.encode('ascii'))
    Gtk.StyleContext.add_provider_for_screen(hud.get_screen(), css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
    grid = Gtk.Grid(column_spacing=unit, row_spacing=unit // 4, margin=unit)
    hud.add(grid)
    cells = []
    for line, (key, value, tone) in enumerate(values):
        pair = Gtk.Label(label=key, xalign=0), Gtk.Label(label=value, xalign=1)
        for column, cell in enumerate(pair):
            cell.get_style_context().add_class(tone)
            if column:
                cell.set_size_request(unit * 10, -1)  # Keep the panel stable as metrics fluctuate.
            if line == 0 or column:
                cell.get_style_context().add_class('value')
            grid.attach(cell, column, line, 1, 1)
        cells.append(pair)
    hint = Gtk.Label(label='L3 + R3  ·  1 s halten, loslassen', xalign=0, margin_top=unit // 3)
    hint.get_style_context().add_class('hint')
    grid.attach(hint, 0, len(cells), 2, 1)
    hud.show_all()

    def paint(updated):
        # Compare plain Python values before crossing the GTK boundary.
        nonlocal values
        for pair, old, new in zip(cells, values, updated):
            if old == new:
                continue
            for column, cell in enumerate(pair):
                if old[2] != new[2]:
                    context = cell.get_style_context()
                    context.remove_class(old[2])
                    context.add_class(new[2])
                if old[column] != new[column]:
                    cell.set_text(new[column])
        values = updated
    return paint


def run(parent, pi, process):
    import gi
    gi.require_version('Gtk', '3.0')
    gi.require_version('GdkX11', '3.0')
    from gi.repository import Gdk, GdkX11, GLib, Gtk
    from browser_input import _client_pid

    first = live(LIVE, process, time.monotonic())
    if not first or os.getppid() != parent:
        return
    x = c.CDLL('libX11.so.6')
    x.XOpenDisplay.restype = c.c_void_p
    connection = c.c_void_p(x.XOpenDisplay(None))
    if not connection:
        return
    paint, previous, render_ticks = None, None, None
    sensors = pi.Pi()
    drm = pi._v3d(sensors.sysclass)
    screen = Gdk.Screen.get_default()

    def update():
        nonlocal paint, previous, render_ticks
        data = live(LIVE, process, time.monotonic())
        win = screen.get_active_window()
        if (os.getppid() != parent or not data or not win
                or (data['pid'], data['start']) != (first['pid'], first['start'])
                or not foreground(data, _client_pid(connection, GdkX11.X11Window.get_xid(win)), process)):
            return False
        current = pi.cpu_ticks()
        render_ticks, gpu, render = gpu_load(pi, sensors, drm, render_ticks)
        values = rows(data, sensors.sample(), pi.cpu_usage(previous, current), gpu, render)
        if not paint:
            paint = panel(Gtk, win.get_display().get_monitor_at_window(win).get_geometry(), values)
        else:
            paint(values)
        previous = current
        return True

    def tick():
        try:
            if update():
                return True
        except (OSError, ValueError, RuntimeError, AttributeError):
            pass
        Gtk.main_quit()
        return False

    try:
        if update():
            GLib.timeout_add(1000, tick)
            Gtk.main()
    finally:
        x.XCloseDisplay(connection)


if __name__ == '__main__':
    sys.path[:0] = ['/usr/lib/zocko', '/usr/share/zocko/linux', '/usr/share/zocko/linux/zge-tools/engine']
    from game_sessions import _process
    import pi
    run(int(sys.argv[1]), pi, _process)
