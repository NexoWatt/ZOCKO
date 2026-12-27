"""OS-only X11 return button. Never inspect a page, title or browser session."""
import re
import subprocess


def external_window(xid):
    """Only our external Chromium windows have these WM_CLASS values."""
    try:
        result = subprocess.run(["xprop", "-notype", "-id", str(xid), "WM_CLASS"],
                                capture_output=True, timeout=1)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return result.returncode == 0 and bool(re.fullmatch(
        rb'WM_CLASS = "[^"]*", "Zocko(?:Browser|Stream|Catalog)"', result.stdout.strip()))


def go_home(*_):
    """Activate the shell through Openbox. Do not close active games or downloads."""
    try:
        activated = subprocess.run(["xdotool", "search", "--onlyvisible", "--class", "^ZockoConsole$",
                                    "windowactivate"], timeout=3)
        if activated.returncode:
            subprocess.run(["xdotool", "key", "--clearmodifiers", "super+z"], timeout=3)
    except (OSError, subprocess.TimeoutExpired):
        pass


# The same grid is used for touch and controller input. A position and a
# shift flag are the entire editing state. The browser owns all form data.
ROWS = ("1234567890@.", "qwertzuiopü+", "asdfghjklöä#", "yxcvbnmß-_,/",
        ("shift", "symbols", "BackSpace", " ", "Tab", "Shift+Tab", "Return", "close"))
SYMBOLS = ("!@#$%^&*()[]", "{}<>|~^°€£¥§", "?=+*/-_:;,.@", "'\"\\`²³´µ©®«»", ROWS[-1])
LABELS = {'shift': 'ABC', 'symbols': '#+=', 'BackSpace': 'Löschen', ' ': 'Leer',
          'Tab': 'Tab →', 'Shift+Tab': '← Tab', 'Return': 'Enter', 'close': 'Fertig'}


class Keyboard:
    def __init__(self):
        self.row, self.column = 1, 0
        self.upper = self.symbols = False

    def rows(self):
        return SYMBOLS if self.symbols else ROWS

    def value(self, row, column):
        key = self.rows()[row][column]
        if len(key) == 1 and self.upper and not self.symbols and key.isalpha():
            return 'ẞ' if key == 'ß' else key.upper()
        return key

    def label(self, row, column):
        key = self.value(row, column)
        if key == 'shift' and self.upper:
            return 'abc'
        if key == 'symbols' and self.symbols:
            return 'A–Z'
        return LABELS.get(key, key)

    def action(self, what):
        rows = self.rows()
        length = len(rows[self.row])
        if what in ('up', 'down'):
            self.row = (self.row + (1 if what == 'down' else -1)) % len(rows)
            self.column = int((self.column + .5) * len(rows[self.row]) / length)
        elif what in ('left', 'right'):
            self.column = (self.column + (1 if what == 'right' else -1)) % length
        else:
            key = self.value(self.row, self.column) if what == 'ok' else {
                'delete': 'BackSpace', 'enter': 'Return', 'shift': 'shift',
                'next': 'Tab', 'prev': 'Shift+Tab', 'close': 'close'}.get(what)
            if key == 'shift':
                self.upper = not self.upper
                self.symbols = False
            elif key == 'symbols':
                self.symbols = not self.symbols
                self.upper = False
            elif key:
                if len(key) == 1:
                    self.upper = False
                return key


def safe_area(width, height):
    # Round up so even a display cropping the outer 5% keeps the full buttons.
    return (width * 55 + 999) // 1000, (height * 55 + 999) // 1000


def main():
    import sys
    from pathlib import Path
    import gi
    gi.require_version("Gtk", "3.0")
    gi.require_version("Gdk", "3.0")
    gi.require_version("GdkX11", "3.0")
    from gi.repository import Gdk, GdkX11, GLib, Gtk
    # In isolated mode only add the immutable directory of the OS helpers.
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from browser_pad import BrowserPads
    from browser_input import send

    def dock(title):
        window = Gtk.Window(title=title)
        window.set_type_hint(Gdk.WindowTypeHint.DOCK)
        window.set_decorated(False)
        window.set_accept_focus(False)
        window.set_focus_on_map(False)
        window.set_keep_above(True)
        window.set_skip_taskbar_hint(True)
        window.set_skip_pager_hint(True)
        window.set_resizable(False)
        return window

    bar = dock("Zurück zu ZOCKO")
    panel = dock("ZOCKO · Bildschirmtastatur")
    # Hide unrelated launcher contents behind the TV margins. The edges
    # never cover the workarea reserved for the browser.
    edges = [dock('ZOCKO') for _ in range(3)]
    screen = bar.get_screen()
    style = Gtk.CssProvider()
    Gtk.StyleContext.add_provider_for_screen(screen, style, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
    pads = BrowserPads()
    keyboard = Keyboard()
    active = None
    target = None
    buttons = []

    def xid_for(window):
        return GdkX11.X11Window.get_xid(window) if window else None

    def button(label, callback, *args):
        widget = Gtk.Button(label=label)
        widget.set_can_focus(False)
        widget.connect('clicked', callback, *args)
        return widget

    def redraw():
        for row, col, widget in buttons:
            label = keyboard.label(row, col)
            if widget.get_label() != label:
                widget.set_label(label)
            context = widget.get_style_context()
            if (row, col) == (keyboard.row, keyboard.column):
                context.add_class("selected")
            else:
                context.remove_class("selected")

    def reserve():
        # A single dock owns all four margins. Unmapping it restores the
        # original desktop, including fullscreen games and the launcher.
        w, h = screen.get_width(), screen.get_height()
        x, y = safe_area(w, h)
        bottom = panel.get_preferred_height().natural_height if panel.get_visible() else y
        top = bar.get_preferred_height().natural_height
        scale = bar.get_scale_factor()
        strut = ', '.join(str(v * scale) for v in (x, x, top, bottom))
        panel.move(0, h - bottom)
        for edge, (px, py, width, height) in zip(edges, (
                (0, top, x, h-top-bottom), (w-x, top, x, h-top-bottom),
                (0, h-y, w, y))):
            edge.set_size_request(max(1,width), max(1,height))
            edge.move(px, py)
        bar.get_display().sync()
        try:
            subprocess.run(['xprop', '-id', str(xid_for(bar.get_window())), '-f',
                            '_NET_WM_STRUT', '32c', '-set', '_NET_WM_STRUT', strut],
                           check=True, timeout=2)
        except (OSError, subprocess.SubprocessError):
            pass  # The padded return button must stay available even without a strut.

    def hide():
        nonlocal keyboard
        panel.hide()
        keyboard = Keyboard()
        toggle_button.set_label(toggle_text())
        reserve()

    def toggle_text():
        return 'Tastatur' if screen.get_width() < 920 else 'Tastatur  ·  Share'

    def toggle(*_):
        if panel.get_visible():
            hide()
        elif target and target == xid_for(screen.get_active_window()):
            redraw()
            panel.show()
            toggle_button.set_label('Fertig')
            reserve()

    def deliver(key):
        if not target or target != xid_for(screen.get_active_window()) or not send(target, key):
            hide()
            return False
        return True

    def act(what):
        if what == 'toggle':
            toggle()
        elif panel.get_visible():
            key = keyboard.action(what)
            if key == 'close':
                hide()
            elif key:
                if deliver(key) and key == "Return":
                    hide()
            if panel.get_visible():
                redraw()

    def click(_, row, col):
        keyboard.row, keyboard.column = row, col
        act('ok')

    def layout(*_):
        buttons.clear()
        for window in (bar, panel):
            if window.get_child():
                window.get_child().destroy()
        w, h = screen.get_width(), screen.get_height()
        x, y = safe_area(w, h)
        unit = min(w / 1280, h / 720)
        font = max(11, min(32, round(16 * unit)))
        size = max(25, min(82, round(40 * unit)))
        gap = max(3, round(size * .14))
        style.load_from_data(f"""
            window {{ background: #0a0e18; color: #ccd4e5; font: bold {font}px sans-serif; }}
            button {{ background: #20283a; color: #f7f9ff; border: 1px solid #354059;
              border-radius: {gap+3}px; padding: 0 {gap*2}px; min-height: {size}px;
              min-width: 0; font: bold {font}px sans-serif; box-shadow: none; text-shadow: none; }}
            button:hover {{background: #384967;}}
            button.key {{padding: 0; min-height: {max(20, size-5)}px;}}
            button.home, button.selected {{background: #e4ff52; border-color: #e4ff52; color: #090f17;}}
            button.home:hover, button:active {{background: #f5ffa6; color: #070b13;}}
            .hint {{font-size: {max(10,round(font*.85))}px; color: #b7c1d9;}}
        """.encode())
        bar.move(0, 0)
        box = Gtk.Box(spacing=gap)
        box.set_margin_start(x)
        box.set_margin_end(x)
        box.set_margin_top(y)
        box.set_margin_bottom(gap)
        home = button("←  Zurück zu ZOCKO" if w >= 510 else "← ZOCKO", go_home)
        home.get_style_context().add_class('home')
        box.pack_start(home, False, False, 0)
        for label, key, threshold in [('←', 'Alt+Left', 510), ('→', 'Alt+Right', 650),
                                      ('Neu laden', 'Ctrl+r', 980), ('−', 'Ctrl+minus', 690),
                                      ('Zoom +', 'Ctrl+plus', 690), ('100 %', 'Ctrl+0', 1080),
                                      ('Downloads', 'Ctrl+j', 920)]:
            if w >= threshold:
                box.pack_start(button(label, lambda _, k: deliver(k), key), False, False, 0)
        nonlocal toggle_button
        toggle_button = button('Fertig' if panel.get_visible() else toggle_text(), toggle)
        box.pack_end(toggle_button, False, False, 0)
        if w >= 860:
            hint = Gtk.Label(label='PS / Home  ·  Zurück')
            hint.get_style_context().add_class('hint')
            box.pack_end(hint, False, False, gap)
        bar.add(box)
        keys = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=gap)
        margin = max(x, (w - round(size * 30)) // 2)
        keys.set_margin_start(margin)
        keys.set_margin_end(margin)
        keys.set_margin_bottom(y)
        keys.set_margin_top(gap)
        if w >= 710 and h >= 550:
            hint = Gtk.Label(label='Steuerkreuz  ·  Auswählen       L1 / R1  ·  Feld wechseln       Start  ·  Enter       B / Kreis  ·  Fertig')
            hint.get_style_context().add_class('hint')
            keys.pack_start(hint, False, False, gap)
        for row, items in enumerate(ROWS):
            line = Gtk.Box(spacing=gap, homogeneous=True)
            for col in range(len(items)):
                widget = button(keyboard.label(row, col), click, row, col)
                widget.get_style_context().add_class("key")
                line.pack_start(widget, True, True, 0)
                buttons.append((row, col, widget))
            keys.pack_start(line, False, False, 0)
        panel.add(keys)
        for window in (bar, panel):
            window.set_size_request(w, -1)
            window.get_child().show_all()
            window.realize()
        redraw()
        reserve()

    def refresh():
        nonlocal active, target
        focused = screen.get_active_window()
        xid = xid_for(focused)
        if active != xid:
            active = xid
            target = xid if xid and external_window(xid) else None
            if panel.get_visible():
                hide()
            for edge in edges:
                edge.set_visible(bool(target))
            bar.set_visible(bool(target))
        if target and focused.get_root_origin()[1] == 0:
            focused.unfullscreen()
        return True

    def poll():
        for action in pads.poll():
            if target:
                act(action)
        return True

    toggle_button = None
    layout()
    screen.connect("size-changed", layout)
    GLib.timeout_add(180, refresh)
    GLib.timeout_add(30, poll)
    try:
        Gtk.main()
    finally:
        pads.close()


if __name__ == "__main__":
    main()
