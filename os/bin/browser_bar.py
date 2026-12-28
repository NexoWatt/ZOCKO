"""ZOCKO Web, the native OS browser interface. Never inspect a page, title or browser session."""
import re
import subprocess
import os
import time
import tempfile
import socket


def external_window(xid):
    """Classify external browsers or selected game windows without reading titles."""
    try:
        result = subprocess.run(["xprop", "-notype", "-id", str(xid), "WM_CLASS"],
                                capture_output=True, timeout=1)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if result.returncode == 0:
        match = re.fullmatch(rb'WM_CLASS = "[^"]*", "(Zocko(?:Browser|Stream|Catalog))"', result.stdout.strip())
        if match:
            return match[1].decode("ascii")
        if re.fullmatch(rb'WM_CLASS = "[^"]*", "(?:retroarch|xemu|app[.]xemu[.]xemu|xenia|dolphin-emu|ppssppqt|mednafen|moonlight|moonlight-qt|com[.]moonlight_stream[.]Moonlight|chiaki|love|supertux2?|supertuxkart|openttd|steam_app_[0-9]{1,10})"', result.stdout.strip(), re.I):
            return "Game"


def game_pulse():
    # Fixed, nonblocking request. A stalled or closed session loses its lease.
    try:
        if os.path.isfile("/data/zocko-game-boost"):
            with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as channel:
                channel.setblocking(False)
                channel.connect("/run/zocko-os.sock")
                channel.send(b'{"action":"boost-play"}')
    except OSError:
        pass


class StreamState:
    """Observe F11 and provider fullscreen changes without polling X11 in a subprocess per frame."""
    def __init__(self, xid):
        self.process = None
        self.fullscreen = False
        self.pending = b""
        try:
            self.process = subprocess.Popen(
                ["xprop", "-notype", "-id", str(xid), "-spy", "_NET_WM_STATE"],
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            os.set_blocking(self.process.stdout.fileno(), False)
        except OSError:
            self.close()

    def close(self):
        if self.process:
            self.process.stdout.close()
            self.process.kill()
            self.process.wait()
            self.process = None

    def changed(self):
        if self.process is None:
            return None
        try:
            data = os.read(self.process.stdout.fileno(), 4096)
        except BlockingIOError:
            return None
        except OSError:
            data = b""
        if not data:
            self.close()
            return None
        *lines, self.pending = (self.pending + data).split(b"\n")
        self.pending = self.pending[:4096]
        changed = None
        for line in lines:
            if line.startswith(b"_NET_WM_STATE"):
                fullscreen = b"_NET_WM_STATE_FULLSCREEN" in line.replace(b",", b" ").split()
                if self.fullscreen != fullscreen:
                    changed = self.fullscreen = fullscreen
        return changed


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


class Navigation:
    """Controller routing outside the keyboard. Never inspect a web page."""

    def __init__(self):
        self.game = False
        self.virtual = False
        self.tools = None
        self.index = None
        self.link = False

    def route(self, action, items):
        if action == 'hold-pair':
            return 'switch'
        if self.game:
            return  # A single game button can never re-enable browser controls.
        if self.tools is not None:
            selection, command = self.tools.route(action)
            if not selection:
                self.tools = None
            return command
        if action == 'hold-start' or (action == 'mode' and not self.game):
            return 'switch'
        if action == 'toggle':
            return 'keyboard'
        if self.index is not None:
            if action in ('prev', 'left', 'next', 'right'):
                step = -1 if action in ('prev', 'left') else 1
                self.index = (self.index + step) % len(items)
            elif action in ('ok', 'enter'):
                command = items[self.index]
                self.index = None
                return command
            elif action in ('close', 'down', 'shift', 'up'):
                self.index = None
            return
        if action in ('up', 'shift'):
            self.index = items.index('Ctrl+r') if 'Ctrl+r' in items else 0
        elif action in ('prev', 'left', 'next', 'right'):
            self.link = True
            return 'Shift+Tab' if action in ('prev', 'left') else 'Tab'
        elif action == 'ok':
            return 'Return' if self.link else 'click'
        elif action == 'enter':
            return 'Return'
        else:
            self.link = False
            return {'close': 'Alt+Left', 'down': 'Page_Down', 'delete': 'Ctrl+r'}.get(action)


class Tools:
    """One native action grid for all screen sizes. Never read or duplicate an URL."""
    items = (
        ('Neuer Tab', 'Ctrl+t'), ('Tab zurück', 'Ctrl+Page_Up'), ('Tab weiter', 'Ctrl+Page_Down'), ('Tab schließen', 'Ctrl+w'),
        ('Wieder öffnen', 'Ctrl+Shift+t'), ('Adresse', 'address'), ('Auf Seite suchen', 'find'), ('Verlauf', 'Ctrl+h'),
        ('Verkleinern', 'Ctrl+minus'), ('Originalgröße', 'Ctrl+0'), ('Vergrößern', 'Ctrl+plus'), ('Downloads', 'Ctrl+j'),
        ('Zurück', 'Alt+Left'), ('Vorwärts', 'Alt+Right'), ('D-Pad als Maus', 'virtual'), ('Zur Webseite', 'dismiss'),
    )

    def __init__(self):
        self.cursor = 0
        self.confirm = False

    def route(self, action):
        if action in ('ok', 'enter'):
            cmd = self.items[self.cursor][1]
            if cmd == 'Ctrl+w' and not self.confirm:
                self.confirm = True
                return True, None
            return False, cmd
        self.confirm = False
        if action in ('close', 'shift', 'toggle', 'mode', 'hold-start'):
            return False, 'dismiss'
        row, col = divmod(self.cursor, 4)
        row += (action == 'down') - (action == 'up')
        col += (action in ('right', 'next')) - (action in ('left', 'prev'))
        self.cursor = (row % 4) * 4 + col % 4
        return True, None


def toolbar(width):
    items = [('←  ZOCKO', 'home')]
    for label, key, threshold in [('←', 'Alt+Left', 620), ('→', 'Alt+Right', 880),
                                  ('Neu laden' if width >= 980 else '↻', 'Ctrl+r', 0),
                                  ('Adresse', 'address', 630), ('−', 'Ctrl+minus', 1040),
                                  ('+', 'Ctrl+plus', 1040), ('Downloads', 'Ctrl+j', 1240)]:
        if width >= threshold:
            items.append((label, key))
    items.extend([('Tabs & mehr' if width >= 630 else 'Menü', 'tools'),
                  ('Tastatur', 'keyboard'), ('Web', 'switch')])
    return items


def help_text(width, game, keyboard, menu):
    if keyboard:
        return 'L1 / R1  ·  Feld wechseln      Start  ·  Enter      Kreis / B  ·  Fertig' if width >= 700 else 'Start  ·  Enter     B  ·  Fertig'
    if menu:
        return '←  →  Auswählen       × / A  Bestätigen       ↓  Zur Webseite' if width >= 620 else '← →  Wählen    A  OK    ↓  Zurück'
    if game:
        return 'Spielmodus · Share + Options oder View + Menü 1,2 s halten für Web' if width >= 750 else 'Select + Start · 1,2 s für Web'
    if width < 700:
        return 'Stick  Maus    ↑  Menü    Share  Tastatur'
    if width < 1024:
        return 'Stick  Maus   ·   × / A  Klick   ·   ↑  Leiste   ·   Share  Tastatur   ·   R3  Spiel'
    return 'Linker Stick  Maus     × / A  Klick     Rechter Stick  Scrollen     ↑  Leiste     Share  Tastatur     R3  Spiel     PS  ZOCKO'


def pulse(count, now):
    """Only monotonic time and the number of pad nodes in volatile user RAM."""
    base = '/run/user/1000'
    try:
        with tempfile.NamedTemporaryFile(mode='w', dir=base, delete=False) as f:
            f.write(f"{int(now)} {count}")
        os.replace(f.name, base + '/zocko-pad-status')
    except OSError:
        pass  # Diagnostics must never interfere with input.


def main(heartbeat=None):
    import sys
    from pathlib import Path
    import gi
    gi.require_version("Gtk", "3.0")
    gi.require_version("Gdk", "3.0")
    gi.require_version("GdkX11", "3.0")
    from gi.repository import Gdk, GdkX11, GLib, Gtk
    # In isolated mode only add the immutable directory of the OS helpers.
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import web_keyboard
    from browser_pad import BrowserPads
    from browser_input import pointer, send, toggle_stream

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
    requests = web_keyboard.listen()
    focused_since = time.monotonic()
    active = None
    target = None
    stream = None
    game = False
    buttons = []
    controls = {}
    tool_buttons = []
    grid = None
    nav = Navigation()
    hint = None

    def paint():
        if not controls:
            return
        panel_up = panel.get_visible()
        tools = nav.tools
        pads.set_game(nav.game)
        pads.set_virtual_pointer(nav.virtual)
        pads.set_pointer(bool(target) and not nav.game and nav.index is None and not panel_up and not tools)
        grid.set_visible(tools is not None)
        if tools:
            for i, button in enumerate(tool_buttons):
                label, cmd = Tools.items[i]
                if cmd == 'virtual' and nav.virtual:
                    label = 'D-Pad als Tasten'
                elif cmd == 'Ctrl+w' and tools.confirm:
                    label = 'Jetzt schließen?'
                button.set_label(label)
                style = button.get_style_context()
                if i == tools.cursor:
                    style.add_class('selected')
                else:
                    style.remove_class('selected')
        for i, (command, widget) in enumerate(controls.items()):
            context = widget.get_style_context()
            if i == nav.index or (nav.index is None and command == ('keyboard' if panel_up else 'switch')):
                context.add_class('selected')
            else:
                context.remove_class('selected')
        controls['keyboard'].set_label('Fertig' if panel_up else 'Tastatur')
        controls['switch'].set_label('Spiel' if nav.game else 'Web')
        width = screen.get_width()
        if tools:
            message = 'Tab wirklich schließen?   × / A  Ja    Kreis / B  Abbrechen' if tools.confirm else 'Steuerkreuz  Auswählen     × / A  Öffnen     Kreis / B  Zur Webseite'
        elif nav.virtual and not nav.game and not panel_up and nav.index is None:
            message = 'Steuerkreuz  Maus    □ / X + ↑ ↓  Scrollen    △ / Y  Menü' if width >= 570 else 'Kreuz  Maus    Y  Menü'
        else:
            message = help_text(width, nav.game, panel_up, nav.index is not None)
        if width < 560 and len(message)>50:
            message = 'A  Bestätigen    B  Abbrechen'
        hint.set_text(message)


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
        if nav.tools is not None:
            # The tools temporarily overlay the page without resizing it.
            top -= grid.get_preferred_height().natural_height + grid.get_row_spacing()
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
        paint()
        reserve()

    def show_dock():
        # Hiding the strut owner releases all four desktop margins. Keep the
        # pad listener alive so a controller can bring up login and the keyboard.
        visible = bool(target) and not (stream and nav.game)
        for edge in edges:
            edge.set_visible(visible)
        bar.set_visible(visible)

    def set_mode(game, *, request=False):
        # Cut input at the evdev reader and again at the dispatch boundary.
        # Neither the provider nor a transient loss of fullscreen unlocks it.
        pads.set_game(game)
        nav.game = game
        nav.index = nav.tools = None
        nav.link = False
        if panel.get_visible():
            hide()
        show_dock()
        if stream and request:
            focused = screen.get_active_window()
            if target == xid_for(focused):
                if game:
                    focused.fullscreen()
                else:
                    focused.unfullscreen()
        paint()

    def toggle():
        nav.index = None
        if panel.get_visible():
            hide()
        elif target and target == xid_for(screen.get_active_window()):
            nav.game = False
            redraw()
            panel.show()
            paint()
            reserve()

    def deliver(key):
        if not target or target != xid_for(screen.get_active_window()) or not send(target, key):
            hide()
            return False
        return True

    def perform(command):
        if not target or target != xid_for(screen.get_active_window()):
            return
        nav.index = None
        nav.tools = None
        if command not in ('Tab', 'Shift+Tab', 'Return'):
            nav.link = False
        if command == 'home':
            go_home()
        elif command == 'keyboard':
            toggle()
        elif command == 'tools':
            nav.game = False
            if panel.get_visible():
                hide()
            nav.tools = Tools()
        elif command == 'virtual':
            nav.virtual = not nav.virtual
        elif command == 'dismiss':
            pass
        elif command in ('address', 'find', 'Ctrl+t'):
            key = {'address': 'Ctrl+l', 'find': 'Ctrl+f', 'Ctrl+t': 'Ctrl+t'}[command]
            if deliver(key) and not panel.get_visible():
                toggle()
        elif command == 'switch':
            # Use Chromium's own fullscreen shortcut only for a deliberate
            # mode change in a confirmed stream, never as a startup toggle.
            sent = stream and stream.fullscreen == nav.game and toggle_stream(target)
            return set_mode(not nav.game, request=not sent)
        elif command == 'click':
            pointer(target, click=True)
        elif command:
            deliver(command)
        paint()

    def act(what):
        if not panel.get_visible():
            previous = nav.index
            command = nav.route(what, list(controls))
            if command:
                perform(command)
            elif nav.tools or nav.index != previous:
                paint()
        elif what == 'toggle':
            hide()
        else:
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

    def select_tool(_, index):
        if nav.tools:
            if nav.tools.cursor != index:
                nav.tools.confirm = False
            nav.tools.cursor = index
            act('ok')

    def layout(*_):
        nonlocal hint, grid
        tool_buttons.clear()
        controls.clear()
        nav.tools = None
        nav.index = None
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
              border-radius: {gap+3}px; padding: 0 {gap}px; min-height: {size}px;
              min-width: 0; font: bold {font}px sans-serif; box-shadow: none; text-shadow: none; }}
            button:hover {{background: #384967;}}
            button.tool {{padding: 0; font-size: {min(font,max(9,w//95))}px;}}
            button.brand {{color: #82e1ed; border-color: #3a6470; background: #10313e;}}
            button.key {{padding: 0; min-height: {max(20, size-5)}px;}}
            button.selected {{background: #e4ff52; border-color: #e4ff52; color: #090f17;}}
            button.selected:hover, button:active {{background: #f5ffa6; color: #070b13;}}
            .hint {{font-size: {max(10,round(font*.85))}px; color: #b7c1d9;}}
        """.encode())
        bar.move(0, 0)
        box = Gtk.Box(spacing=gap)
        box.set_margin_start(x)
        box.set_margin_end(x)
        box.set_margin_top(y)
        box.set_margin_bottom(gap)
        column = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=gap)
        row = Gtk.Box(spacing=gap)
        for label, command in toolbar(w):
            widget = button(label, lambda _, cmd: perform(cmd), command)
            controls[command] = widget
            if command == 'home':
                widget.get_style_context().add_class('brand')
            if command == 'tools':
                widget.set_label('ZOCKO Web  ▾' if w >= 800 else label)
            if command == 'keyboard':
                row.pack_start(Gtk.Box(), True, True, 0)
            row.pack_start(widget, False, False, 0)
        column.pack_start(row, False, False, 0)
        hint = Gtk.Label()
        hint.get_style_context().add_class('hint')
        column.pack_start(hint, False, False, 0)
        grid = Gtk.Grid(column_homogeneous=True, column_spacing=gap, row_spacing=gap)
        grid.set_no_show_all(True)
        for i, (label, _) in enumerate(Tools.items):
            item = button(label, select_tool, i)
            item.get_style_context().add_class('tool')
            item.show()
            grid.attach(item, i % 4, i // 4, 1, 1)
            tool_buttons.append(item)
        column.pack_start(grid, False, False, 0)
        box.pack_start(column, True, True, 0)
        bar.add(box)
        paint()
        keys = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=gap)
        margin = max(x, (w - round(size * 30)) // 2)
        keys.set_margin_start(margin)
        keys.set_margin_end(margin)
        keys.set_margin_bottom(y)
        keys.set_margin_top(gap)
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

    next_pulse = 0
    input_timer = None

    def report():
        nonlocal next_pulse
        now = time.monotonic()
        if now >= next_pulse:
            if not target:
                # Keep the controller count current in System diagnostics.
                # The separate Home shortcut monitor stays active throughout.
                pads.scan()
            if heartbeat is not None:
                heartbeat()
            pulse(len(pads.players), now)
            if game or (stream and nav.game):
                game_pulse()
            next_pulse = now + 3

    def refresh():
        nonlocal active, target, nav, input_timer, focused_since, stream, game
        focused = screen.get_active_window()
        xid = xid_for(focused)
        if active != xid:
            pads.set_pointer(False)
            nav = Navigation()
            active = xid
            focused_since = time.monotonic()
            kind = external_window(xid) if xid else None
            game = kind == "Game"
            target = xid if kind and not game else None
            if stream:
                stream.close()
            stream = StreamState(xid) if kind == "ZockoStream" else None
            if target:
                pads.refocus()
                if input_timer is None:
                    input_timer = GLib.timeout_add(30, supervise(poll))
            elif input_timer is not None:
                GLib.source_remove(input_timer)
                input_timer = None
            # A second launch may reuse an existing provider profile and
            # Chromium can ignore startup flags then. Request fullscreen once.
            set_mode(bool(stream), request=True)
        if not target:
            report()
        elif stream:
            changed = stream.changed()
            if changed and not nav.game:
                set_mode(True)
        elif focused.get_root_origin()[1] == 0:
            focused.unfullscreen()
        return True

    def poll():
        try:
            actions = pads.poll()
            report()
            if not target or target != xid_for(screen.get_active_window()):
                return True
            if nav.game:
                # Read and discard stale text-field requests without sending
                # any clicks, scrolls, shortcuts or typing to the game.
                web_keyboard.requested(requests, focused_since)
                if "hold-pair" in actions:
                    perform("switch")
                return True
            if (web_keyboard.requested(requests, focused_since)
                    and nav.index is None and not nav.tools and not panel.get_visible()):
                perform("keyboard")
            for action in actions:
                if action == "hold-pair" or (stream and action == "mode"):
                    perform("switch")
                    return True
                act(action)
                if nav.game:
                    return True
            dx, dy, wheel = pads.motion()
            if (dx or dy or wheel) and not nav.game and nav.index is None and not nav.tools and not panel.get_visible():
                nav.link = False
                scale = max(1, screen.get_height() * bar.get_scale_factor() / 1080)
                pointer(target, dx=round(dx * scale), dy=round(dy * scale), wheel=wheel)
        except (OSError, ValueError, RuntimeError):
            # A device or X11 window may disappear during a tick. GTK removes
            # the timeout if an exception escapes it, silently losing all pads.
            pads.set_pointer(False)
            paint()
        return True

    layout()
    screen.connect("size-changed", layout)
    def supervise(callback):
        def tick():
            try:
                return callback()
            except Exception:
                # A failed GTK timer is otherwise silently removed while
                # leaving the window on screen. Restart this helper only.
                Gtk.main_quit()
                return False
        return tick
    GLib.timeout_add(180, supervise(refresh))
    try:
        Gtk.main()
    finally:
        if stream:
            stream.close()
        if requests is not None:
            os.close(requests)
        pads.close()


if __name__ == "__main__":
    main()
