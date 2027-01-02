"""ZOCKO Web, the native OS browser interface. Never inspect a page, title or browser session."""
import re
import select
import subprocess
import os
import time
import tempfile
import socket
import stat
import sys


class PairWindows:
    """Distinguish local setup from actual streams without reading titles or fields."""
    classes = re.compile(rb'WM_CLASS = "[^"]*", "(chiaki|moonlight|moonlight-qt|com[.]moonlight_stream[.]Moonlight)"', re.I)

    def __init__(self):
        self.main = None
        self.target = None
        self.stream_game = False
        self.game_pid = 0
        self.steam = None

    @staticmethod
    def process(pid, chiaki):
        from pathlib import Path
        directory = Path("/proc") / str(pid)
        binary = "/usr/bin/chiaki" if chiaki else "/usr/bin/moonlight"
        info = directory.stat()
        if info.st_uid != os.geteuid() or not (directory / "exe").samefile(binary):
            return
        with (directory / "cmdline").open("rb") as cmd:
            args = cmd.read(128).split(b"\0")
        if chiaki:
            if args != [binary.encode(), b""]:
                return
        else:
            if len(args) != 4 or args[:2] != [binary.encode(), b"pair"] or args[-1]:
                return
            import ipaddress
            host = ipaddress.IPv4Address(args[2].decode("ascii"))
            if host.packed[-1] in (0, 255) or not any(host in ipaddress.IPv4Network(net)
                    for net in ("192.168.0.0/16", "10.0.0.0/8", "172.16.0.0/12")):
                return
        return pid, info.st_ino

    def accepts(self, xid, wm_class, roles):
        match = self.classes.fullmatch(wm_class)
        if not match:
            return False
        cls = match[1]
        chiaki = cls.lower() == b"chiaki"
        try:
            result = subprocess.run(["xprop", "-notype", "-id", str(xid), "_NET_WM_PID"],
                                    capture_output=True, timeout=1)
            owner = re.fullmatch(rb'_NET_WM_PID = ([1-9][0-9]{0,6})', result.stdout.strip())
            if result.returncode or not owner:
                return False
            pid = int(owner[1])
            identity = self.process(pid, chiaki)
        except (ValueError, OSError, subprocess.TimeoutExpired):
            return False
        dialog = any(line in (b"_NET_WM_WINDOW_TYPE = _NET_WM_WINDOW_TYPE_DIALOG",
                              b"_NET_WM_WINDOW_TYPE = _NET_WM_WINDOW_TYPE_DIALOG, _NET_WM_WINDOW_TYPE_NORMAL")
                     for line in roles)
        if not identity:
            # Direct launches skip setup. The console PIN and disconnect
            # prompts are child dialogs of the stream, never the stream itself.
            if chiaki and dialog:
                from browser_input import chiaki_target
                self.target = chiaki_target(xid, cls, pid)
                return bool(self.target)
            return False
        # A game started inside Chiaki can share the setup process. It gets
        # another top-level window. Only the original main UI and its dialogs
        # may receive translated input.
        if chiaki and not dialog:
            if not any(line.startswith(b"_NET_WM_WINDOW_TYPE = _NET_WM_WINDOW_TYPE_NORMAL")
                       for line in roles):
                return False
            if self.main and self.main[0] == identity and self.main[1] != xid:
                return False
            self.main = identity, xid
        self.target = xid, cls, pid
        return True


def external_window(xid, pairing=None, *, allow_bubble=False):
    """Classify external browsers or selected game windows without reading titles."""
    # A classification-only caller never consumes process metadata.
    properties = ["WM_CLASS", "WM_WINDOW_ROLE", "WM_TRANSIENT_FOR", "_NET_WM_WINDOW_TYPE"]
    if pairing is not None:
        properties.append("_NET_WM_PID")
    try:
        result = subprocess.run(["xprop", "-notype", "-id", str(xid), *properties],
                                capture_output=True, timeout=1)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if result.returncode == 0 and result.stdout:
        wm_class, *roles = result.stdout.splitlines()
        match = re.fullmatch(rb'WM_CLASS = "[^"]*", "(Zocko(?:Browser|Stream|Catalog))"', wm_class)
        if match:
            if match[1] == b"ZockoStream" and b'WM_WINDOW_ROLE = "bubble"' in roles:
                # Browser chrome is never a page or a game. The optional
                # cancellation path rechecks ownership, focus and role.
                return "StreamBubble" if allow_bubble else None
            if match[1] == b"ZockoStream" and any(
                    re.fullmatch(rb'WM_WINDOW_ROLE = "(?:pop-up|popup)"', line)
                    or line.startswith((b"WM_TRANSIENT_FOR = ", b"WM_TRANSIENT_FOR: window id # ",
                                        b"_NET_WM_WINDOW_TYPE = _NET_WM_WINDOW_TYPE_DIALOG"))
                    for line in roles):
                return "StreamPopup"
            return match[1].decode("ascii")
        # Candidate only. Steam keeps its native gamepad by default.
        # A manual shortcut must first prove XRes ownership and client identity.
        steam = re.fullmatch(rb'WM_CLASS = "(steam|steamwebhelper)", "(steam|steamwebhelper)"', wm_class, re.I)
        if pairing and steam and any(line in (
                b"_NET_WM_WINDOW_TYPE = _NET_WM_WINDOW_TYPE_DIALOG",
                b"_NET_WM_WINDOW_TYPE = _NET_WM_WINDOW_TYPE_NORMAL") for line in roles):
            pairing.steam = steam.groups()
            return "SteamClient"
        if pairing and pairing.accepts(xid, wm_class, roles):
            return "PairSetup"
        if re.fullmatch(rb'WM_CLASS = "[^"]*", "(?:retroarch|xemu|app[.]xemu[.]xemu|xenia|dolphin-emu|ppssppqt|mednafen|moonlight|moonlight-qt|com[.]moonlight_stream[.]Moonlight|chiaki|love|supertux2?|supertuxkart|openttd|ZockoKipu|ASCHORBIT|KARDYRON|steam_app_[0-9]{1,10})"', wm_class, re.I):
            if pairing:
                pairing.stream_game = PairWindows.classes.fullmatch(wm_class) is not None
                pairing.game_pid = next((int(m[1]) for line in roles if (
                    m := re.fullmatch(rb'_NET_WM_PID = ([1-9][0-9]{0,6})', line))), 0)
            return "Game"


def game_scope(pid, runtime="/run/user/1000"):
    """Only restrict a normal opt-in lease for this specific launch and its children."""
    if type(pid) is not int or pid <= 1:
        return "system"
    try:
        sid = os.getsid(pid)
        with open(f"/proc/{sid}/stat", "rb") as process:
            if os.fstat(process.fileno()).st_uid != os.getuid():
                return "system"
            fields = process.read(4096).rsplit(b") ", 1)[1].split()
        if int(fields[3]) != sid:
            return "system"
        marker = os.path.join(runtime, f"zocko-lease-{sid}-{int(fields[19])}")
        with os.fdopen(os.open(marker, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW), "rb") as file:
            info = os.fstat(file.fileno())
            if stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid():
                return {b"cpu":"cpu", b"off":"off"}.get(file.read(8), "system")
    except (OSError, ValueError, IndexError):
        pass
    return "system"


def game_pulse(pid=0, *, stop=False, cpu_only=False):
    # Never wait for the OS daemon. Even a lost stop message has a lease.
    try:
        if os.path.isfile("/data/zocko-game-boost"):
            with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as channel:
                channel.setblocking(False)
                channel.connect("/run/zocko-os.sock")
                if stop:
                    channel.send(b'{"action":"boost-stop"}')
                elif type(pid) is int and 1 < pid <= 4194304:
                    channel.send(('{"action":"boost-stream","pid":"%d","at":"%d"}' %
                                  (pid, time.monotonic_ns())).encode("ascii"))
                elif cpu_only:
                    # An unverified stream, popup or remote client is not a local game.
                    channel.send(b'{"action":"boost-play","scope":"cpu"}')
                else:
                    channel.send(b'{"action":"boost-play"}')
    except OSError:
        pass


class GameLease:
    """Request the existing opt-in profile immediately on entry, then renew it."""
    def __init__(self):
        self.renew_at = 0
        self.pid = None
        self.cpu_only = False

    def update(self, playing, now, pid=0, *, cpu_only=False):
        if not playing:
            if self.pid is not None:
                game_pulse(stop=True)
            self.pid = None
            self.renew_at = 0
        elif now >= self.renew_at or pid != self.pid or cpu_only != self.cpu_only:
            self.pid = pid
            self.cpu_only = cpu_only
            if cpu_only:
                game_pulse(pid, cpu_only=True)
            else:
                game_pulse(pid)
            self.renew_at = now + 3


class StreamState:
    """Observe the active browser’s fullscreen state without polling X11 in a subprocess per frame."""
    def __init__(self, xid):
        self.process = None
        self.pid = 0
        self.fullscreen = False
        self.pending = b""
        try:
            self.process = subprocess.Popen(
                ["xprop", "-notype", "-id", str(xid), "-spy", "_NET_WM_STATE", "_NET_WM_PID"],
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            os.set_blocking(self.process.stdout.fileno(), False)
        except OSError:
            self.close()

    def close(self):
        self.pid = 0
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
            if line.startswith(b"_NET_WM_PID"):
                pid = re.fullmatch(rb"_NET_WM_PID = ([1-9][0-9]{0,6})", line)
                self.pid = int(pid[1]) if pid else 0
            if line.startswith(b"_NET_WM_STATE"):
                fullscreen = b"_NET_WM_STATE_FULLSCREEN" in line.replace(b",", b" ").split()
                if self.fullscreen != fullscreen:
                    changed = self.fullscreen = fullscreen
        return changed


def go_home(*_):
    """Raise the launcher first. Session sorting must never delay Home."""
    from pad import activate_console
    source = activate_console()
    if not source:
        return
    try:
        folder = "/usr/share/zocko/linux"
        if folder not in sys.path:
            sys.path.insert(0, folder)
        import game_sessions
        game_sessions.remember(source)
    except (ImportError, OSError, subprocess.SubprocessError):
        pass


# A rectangular grid keeps vertical travel reversible even on the last row.
# The keyboard keeps only UI state. All text stays in the focused application.
ROWS = ("1234567890@.", "qwertzuiopü+", "asdfghjklöä#", "yxcvbnmß-_,/",
        ("shift", "symbols", "caps", "BackSpace", " ", "Left", "Right", "Shift+Tab", "Tab", "dock", "Return", "close"))
SYMBOLS = ("!@#$%^&*()[]", "{}<>|~^°€£¥§", "?=+*/-_:;,.@", "'\"\\`²³´µ©®«»", ROWS[-1])
LABELS = {'shift': '⇧', 'caps': 'ABC', 'symbols': '#+=', 'BackSpace': 'Löschen', ' ': 'Leer',
          'Left': '←', 'Right': '→', 'Tab': 'Feld →', 'Shift+Tab': '← Feld',
          'dock': '↑ Oben', 'Return': 'Enter', 'close': 'Fertig'}


class Keyboard:
    def __init__(self):
        self.row, self.column = 1, 0
        self.upper = self.symbols = self.caps = self.top = False

    def rows(self):
        return SYMBOLS if self.symbols else ROWS

    def value(self, row, column):
        key = self.rows()[row][column]
        if len(key) == 1 and self.upper != self.caps and not self.symbols and key.isalpha():
            return 'ẞ' if key == 'ß' else key.upper()
        return key

    def label(self, row, column):
        key = self.value(row, column)
        if key == 'caps' and self.caps:
            return 'abc'
        if key == 'dock' and self.top:
            return '↓ Unten'
        if key == 'symbols' and self.symbols:
            return 'A–Z'
        return LABELS.get(key, key)

    def action(self, what):
        rows = self.rows()
        length = len(rows[self.row])
        if what in ('up', 'down'):
            self.row = (self.row + (1 if what == 'down' else -1)) % len(rows)
        elif what in ('left', 'right'):
            self.column = (self.column + (1 if what == 'right' else -1)) % length
        else:
            key = self.value(self.row, self.column) if what == 'ok' else {
                'delete': 'BackSpace', 'enter': 'Return', 'shift': 'shift',
                'at': '@', 'symbols': 'symbols', 'mode': 'dock',
                'next': 'Tab', 'prev': 'Shift+Tab', 'close': 'close'}.get(what)
            if key == 'dock':
                self.top = not self.top
            elif key == 'caps':
                self.caps = not self.caps
                self.upper = self.symbols = False
            elif key == 'shift':
                self.upper = not self.upper
                self.symbols = False
            elif key == 'symbols':
                self.symbols = not self.symbols
                self.upper = False
            elif key:
                if key in ('Tab', 'Shift+Tab', 'Return'):
                    self.upper = self.caps = self.symbols = False
                elif len(key) == 1:
                    self.upper = False
                return key


class Overlay:
    """Open once per visit to the top edge. A parked pointer cannot pin the menu."""
    def __init__(self):
        self.last = None
        self.edge_since = None
        self.until = 0

    def show(self, now):
        self.until = now + 8

    def hide(self):
        self.until = 0
        self.edge_since = None

    def update(self, now, position, bottom, *, dialog=False):
        old = self.last
        self.last = position
        if dialog:
            # A Microsoft cookie banner may be right at the top. Keep the
            # hint off its buttons as soon as the user moves the pointer.
            if old is not None and position is not None and old != position:
                self.hide()
        elif position is not None:
            y = position[1]
            if self.until and old != position and y < bottom:
                self.show(now)
            if y > 2:
                self.edge_since = None
            elif old is not None and old[1] > 2 and not self.until:
                self.edge_since = now
            if self.edge_since is not None and now - self.edge_since >= .25:
                self.edge_since = None
                self.show(now)
        if now >= self.until:
            self.until = 0


class Navigation:
    """Controller routing outside the keyboard. Never inspect a web page."""

    def __init__(self, *, main_stream=False, popup=False, pairing=False, steam=None):
        self.steam = steam
        self.pairing = pairing or bool(steam)
        self.remote_seen = self.manual = False
        self.main_stream = main_stream
        self.popup = popup
        self.dialog = self.resume_game = False
        self.mail = self.mail_done = False
        self.game = False
        self.virtual = False
        self.tools = None
        self.index = None
        self.link = False
        self.automatic = False
        self.direct = False
        self.pending_mode = None

    def defer_mode(self, target, mode, stamp):
        if not (self.main_stream and self.automatic and not self.direct and not self.manual):
            return False
        self.pending_mode = target, mode, stamp
        return True

    def after_auto_hide(self, target, now):
        pending, self.pending_mode = self.pending_mode, None
        if (pending and self.main_stream and self.automatic and not self.direct and not self.manual
                and target == pending[0] and 0 <= now - pending[2] < 1):
            return pending[1]

    def delivered(self, key):
        # L1/R1 can move focus while the panel is open. After B, confirm
        # the focused control instead of clicking at the old pointer position.
        if key in ("Tab", "Shift+Tab"):
            self.mail = self.mail_done = False
            self.link = True

    def login(self):
        # A redirect can keep the stream's XID while changing to an
        # account chooser. Keep manual mode and any keyboard intact.
        if self.main_stream:
            self.pending_mode = None
            self.resume_game = False
            if not self.manual:
                self.game = False

    def modal(self, opened):
        # A same-document Xbox dialog has no browser history. Let B cancel
        # it with Escape, and restore only the mode we interrupted.
        if not self.main_stream or self.manual and self.game or self.dialog == opened:
            return False
        self.dialog = opened
        self.pending_mode = None
        self.link = False
        self.index = self.tools = None
        if opened:
            self.resume_game, self.game = self.game, False
        elif self.resume_game and not self.manual:
            self.resume_game, self.game = False, True
        return True

    def setup(self, request, visible):
        if request == "remote-setup" and self.main_stream and not visible and not self.remote_seen:
            self.remote_seen = True
            return self.game and not self.manual
        return False

    def handoff(self, request, visible):
        # A same-window login never changed the XID. Disable only ZOCKO's
        # mouse/key translation. No click, synthetic key or forced DOM focus.
        if request == "playing" and self.main_stream:
            self.remote_seen = False
        if (request == "playing" and self.main_stream and not self.game and not self.dialog
                and not visible and self.tools is None and self.index is None):
            self.manual = False
            return True
        return False

    def can_switch(self, visible):
        # A View + Menu chord must not hand the pad back to the game while
        # the grid owns input. Keep B / the keyboard shortcut for closing.
        return not (visible or self.pairing or self.popup or self.dialog)

    def field(self, request, visible):
        if request in ('google-mail', 'keyboard', 'hide'):
            self.mail_done = False
            self.mail = request == 'google-mail' and not self.pairing
            if self.mail:
                # The verified Google email field needs the pointer after
                # the keyboard closes, even if a game was active earlier.
                self.game = self.manual = self.link = False
                self.pending_mode = None
                request = 'keyboard'
        # Manual keyboards are controlled exclusively by the user. Repeated
        # clicks must not toggle them off or steal ownership from the user.
        if request == 'keyboard' and not visible:
            self.automatic = True
            return 'open'
        if request == 'hide' and visible and self.automatic:
            return 'close'

    def finish_mail(self, key):
        # Enter on a browser passkey suggestion can select a credential.
        # Dismiss the suggestion and leave Next to a fresh user action.
        if self.mail and key in ('Return', 'close'):
            self.mail = self.link = False
            self.mail_done = True
            return True
        return False

    def locked(self, visible):
        # A confirmed field or deliberate two-button hold can open the panel.
        # No web navigation, pointer, or mode change is needed for either.
        return self.game and not (visible and (self.automatic or self.direct))

    def idle_game(self, actions, visible, requests):
        # Chromium consumes the actual pad. This helper needs X11 only for
        # a deliberate shortcut, an active keyboard or a native request.
        return (self.locked(visible) and not actions and
                (requests is None or not select.select([requests], [], [], 0)[0]))

    def route(self, action, items):
        if self.pairing:
            if self.game or (self.steam and action == 'shift'):
                return
            if action in ('prev', 'next', 'up', 'down', 'left', 'right'):
                self.link = True
                return {'prev': 'Shift+Tab', 'next': 'Tab'}.get(action, action.title())
            return {'ok': 'Return' if self.link else 'click', 'shift': 'double-click',
                    'toggle': 'keyboard', 'close': 'Escape', 'enter': 'Return',
                    'delete': 'BackSpace'}.get(action)
        if action == 'close' and not self.game and self.tools is None and self.index is None:
            if self.popup:
                return 'close-popup'
            if self.dialog:
                return 'Escape'
        if action == 'hold-pair':
            return 'switch'
        if self.game:
            return  # A single game button can never re-enable browser controls.
        if self.tools is not None:
            selection, command = self.tools.route(action)
            if not selection:
                self.tools = None
            return command
        if action in ('hold-start', 'mode'):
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
            self.index = 0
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
    """Page and ZOCKO actions only. No browser tabs or internal pages."""
    items = (
        ('Adresse', 'address'), ('Downloads', 'downloads'), ('D-Pad als Maus', 'virtual'), ('Schließen', 'dismiss'),
        ('Zoom −', 'Ctrl+minus'), ('Zoom zurück', 'Ctrl+0'), ('Zoom +', 'Ctrl+plus'), ('Vorwärts', 'Alt+Right'),
    )

    def __init__(self):
        self.cursor = 0

    def route(self, action):
        if action in ('ok', 'enter'):
            return False, self.items[self.cursor][1]
        if action in ('close', 'shift', 'toggle', 'mode', 'hold-start'):
            return False, 'dismiss'
        row, col = divmod(self.cursor, 4)
        row += (action == 'down') - (action == 'up')
        col += (action in ('right', 'next')) - (action in ('left', 'prev'))
        self.cursor = (row % (len(self.items) // 4)) * 4 + col % 4
        return True, None


def toolbar(width):
    items = [('‹  GALAXIO', 'home'), ('←', 'Alt+Left')]
    if width >= 800:
        items.append(('→', 'Alt+Right'))
    items.append(('Neu laden' if width >= 1024 else '↻', 'Ctrl+r'))
    if width >= 640:
        items.append(('Adresse', 'address'))
    if width >= 800:
        items.extend([('−', 'Ctrl+minus'), ('+', 'Ctrl+plus')])
    items.extend([('Mehr  ▾', 'tools'), ('Tastatur', 'keyboard'), ('Spielmodus', 'switch')])
    return items


def help_text(width, keyboard=False, switch=False):
    if keyboard:
        if width < 700:
            return 'A  Wählen    X  Löschen    Y  Groß    B  Fertig\nL2  @    R2  #+=    Start  Enter'
        return ('A / ×  Wählen     X / □  Löschen     Y / △  Umschalten     B / ○  Fertig\n'
                'L2  @     R2  #+=     L1 / R1  Feld     R3  Position     Start  Enter')
    if switch:
        return ('Zurück zum Webmodus  ·  Select + Start 1,2 s halten' if width >= 700
                else 'Zurück  ·  Select + Start 1,2 s halten')
    if width < 700:
        return 'Web  ·  ← →  Wählen    A  Öffnen    B  Schließen'
    return 'Webmodus     L1 / R1  Feld      A / ×  Öffnen      Select  Tastatur      R3  Spielmodus'


def dimensions(width, height):
    # GTK coordinates already account for GDK_SCALE. Keep the same angular
    # text size and keyboard coverage on a 720p, Full HD or UHD television.
    unit = min(width / 1280, height / 720)
    return (max(11, round(21 * unit)), max(24, round(48 * unit)),
            max(18, round(40 * unit)), max(2, round(6 * unit)))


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
    from gi.repository import GdkX11, GLib, Gtk
    # In isolated mode only add the immutable directory of the OS helpers.
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    sys.path.append("/usr/share/zocko/linux")  # Reuse the launcher's exact Remote Play validation.
    import web_keyboard
    from browser_pad import BrowserPads, InputWatch
    from browser_input import bind_pairing, close_stream_popup, dismiss_stream_bubble, pointer, send
    pairing = PairWindows()

    def dock(title):
        # A non-focusable popup overlays the fullscreen window without
        # resizing the page, changing the display work area or stealing input.
        window = Gtk.Window(type=Gtk.WindowType.POPUP, title=title)
        window.set_decorated(False)
        window.set_accept_focus(False)
        window.set_focus_on_map(False)
        window.set_keep_above(True)
        window.set_skip_taskbar_hint(True)
        window.set_skip_pager_hint(True)
        window.set_resizable(False)
        return window

    bar = dock("Zurück zu GALAXIO OS")
    panel = dock("GALAXIO OS · Bildschirmtastatur")
    screen = bar.get_screen()
    style = Gtk.CssProvider()
    Gtk.StyleContext.add_provider_for_screen(screen, style, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
    pads = BrowserPads()
    keyboard = Keyboard()
    requests = web_keyboard.listen()
    focused_since = time.monotonic()
    active = None
    target = None
    bubble = None
    watcher = None
    stream = False
    game = False
    buttons = []
    controls = {}
    tool_buttons = []
    grid = None
    nav = Navigation()
    overlay = Overlay()
    hint = guide = None

    def paint():
        if not controls:
            return
        panel_up = panel.get_visible()
        tools = nav.tools
        pads.set_game(nav.locked(panel_up))
        pads.set_keyboard(panel_up)
        watch.update(bool(target or bubble))
        pads.set_virtual_pointer(nav.virtual)
        pads.set_pointer(bool(target) and not nav.game and nav.index is None and not panel_up and not tools)
        grid.set_visible(tools is not None)
        if tools:
            for i, button in enumerate(tool_buttons):
                label, cmd = Tools.items[i]
                if cmd == 'virtual' and nav.virtual:
                    label = 'D-Pad als Tasten'
                button.set_label(label)
                style = button.get_style_context()
                if i == tools.cursor:
                    style.add_class('selected')
                else:
                    style.remove_class('selected')
        for i, (command, widget) in enumerate(controls.items()):
            context = widget.get_style_context()
            if i == nav.index or (tools and command == 'tools'):
                context.add_class('selected')
            else:
                context.remove_class('selected')
        if guide:
            guide.set_text("E-Mail   ·   Start oder B  Fertig   ·   Danach mit dem Stick auf Weiter" if nav.mail
                           else help_text(screen.get_width(), keyboard=True))
        if nav.mail_done and nav.index is None and not tools:
            hint.set_text("Linker Stick  ·  A auf „Weiter“    L1 / R1  Feld wählen")
        elif nav.dialog and nav.index is None and not tools:
            hint.set_text("Linker Stick  Zeiger    A  Klicken    L1 / R1  Wählen    B  Zurück")
        elif nav.popup and nav.index is None and not tools:
            hint.set_text("L1 / R1  Wählen    A  Bestätigen    B  Fenster schließen")
        else:
            hint.set_text(help_text(screen.get_width(), switch=nav.index == list(controls).index('switch')))
        bar.set_visible(bool(target and not nav.game and not panel_up and overlay.until))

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
            if row == len(ROWS) - 1 and ((ROWS[row][col] == 'shift' and keyboard.upper) or
                                        (ROWS[row][col] == 'caps' and keyboard.caps) or
                                        (ROWS[row][col] == 'symbols' and keyboard.symbols)):
                context.add_class("enabled")
            else:
                context.remove_class("enabled")
            if (row, col) == (keyboard.row, keyboard.column):
                context.add_class("selected")
            else:
                context.remove_class("selected")

    def position_keyboard():
        height = panel.get_preferred_height().natural_height
        panel.move(0, 0 if keyboard.top else max(0, screen.get_height() - height))

    def hide():
        nonlocal keyboard
        panel.hide()
        if nav.steam and nav.direct and not nav.game:
            # A direct keyboard request must not leave the pointer enabled
            # after dismissal. A keyboard opened from mouse mode stays there.
            pairing.target = None
            bind_pairing(None)
            pads.set_game(True)
            nav.game, nav.link = True, False
            pads.refocus()
        nav.automatic = nav.direct = False
        nav.mail = False
        nav.pending_mode = None
        keyboard = Keyboard()
        nav.index = nav.tools = None
        overlay.hide()
        paint()

    def set_mode(game, *, announce=False):
        # The input lock is independent of page fullscreen, focus changes or
        # browser keyboard requests. Never send a fullscreen toggle to a game.
        pads.set_game(game)
        nav.game = game
        nav.link = False
        hide()
        if announce and not game:
            overlay.show(time.monotonic())
            paint()

    def toggle(*, direct=False):
        if panel.get_visible():
            hide()
        elif target and target == xid_for(screen.get_active_window()) and (not nav.game or nav.automatic or direct):
            nav.direct = direct
            nav.tools = nav.index = None
            overlay.hide()
            redraw()
            panel.show()
            position_keyboard()
            paint()

    def deliver(key):
        if not target or target != xid_for(screen.get_active_window()) or not send(target, key):
            hide()
            return False
        nav.delivered(key)
        return True

    def perform(command):
        if not target or target != xid_for(screen.get_active_window()):
            return
        nav.index = nav.tools = None
        overlay.hide()
        if command not in ('keyboard', 'Tab', 'Shift+Tab', 'Return', 'Up', 'Down', 'Left', 'Right'):
            nav.link = False
        if command == 'home':
            go_home()
        elif command == 'keyboard':
            toggle()
        elif command == 'tools':
            overlay.show(time.monotonic())
            nav.tools = Tools()
        elif command == 'virtual':
            nav.virtual = not nav.virtual
        elif command == 'dismiss':
            pass
        elif command in ('address', 'downloads'):
            import web_actions
            if not web_actions.return_to(command):
                overlay.show(time.monotonic())
                paint()
                hint.set_text("GALAXIO OS nicht erreichbar. Bitte erneut versuchen.")
                return
        elif command == 'switch':
            if not nav.can_switch(panel.get_visible()):
                return
            nav.manual = True
            return set_mode(not nav.game, announce=True)
        elif command == 'close-popup':
            if nav.popup and not close_stream_popup(target):
                deliver('Escape')  # No proof of a separate, closable popup.
        elif command == 'double-click' and nav.pairing:
            if pointer(target, click=True):
                pointer(target, click=True)
        elif command == 'click':
            pointer(target, click=True)
        elif command:
            sent = deliver(command)
            if sent and command in ('Ctrl+minus', 'Ctrl+plus'):
                # Keep the selected zoom step available for another press.
                overlay.show(time.monotonic())
                if command in controls:
                    nav.index = list(controls).index(command)
                else:
                    nav.tools = Tools()
                    nav.tools.cursor = next(i for i, (_, key) in enumerate(Tools.items) if key == command)
        paint()

    def act(what):
        if not panel.get_visible():
            if (overlay.until and nav.index is None and not nav.tools and what == 'close'
                    and not (nav.popup or nav.main_stream)):
                return hide()
            command = nav.route(what, list(controls))
            if command:
                perform(command)
            elif nav.tools or nav.index is not None:
                overlay.show(time.monotonic())
                paint()
            elif overlay.until:
                hide()
        elif what == 'toggle':
            hide()
        else:
            was_top = keyboard.top
            key = keyboard.action(what)
            if nav.finish_mail(key):
                # No Enter, synthetic click, form submit or delayed action.
                # Refocus consumes held buttons before enabling the pointer.
                deliver('Escape')
                hide()
                pads.refocus()
                overlay.show(time.monotonic())
                paint()
            elif key == 'close':
                hide()
            elif key:
                if deliver(key) and key == "Return":
                    hide()
            if panel.get_visible():
                redraw()
                if was_top != keyboard.top:
                    position_keyboard()

    def click(_, row, col):
        keyboard.row, keyboard.column = row, col
        act('ok')

    def select_tool(_, index):
        if nav.tools:
            nav.tools.cursor = index
            act('ok')

    def layout(*_):
        nonlocal hint, grid, guide
        guide = None
        tool_buttons.clear()
        controls.clear()
        nav.tools = None
        nav.index = None
        buttons.clear()
        for window in (bar, panel):
            if window.get_child():
                window.get_child().destroy()
        w, h = screen.get_width(), screen.get_height()
        font, size, key_size, gap = dimensions(w, h)
        margin = max(gap, w // 50)
        style.load_from_data(f"""
            window {{ background: #0c1020; color: #f7f9ff; }}
            button {{ background: #20283a; color: #f7f9ff; border: 1px solid #53607a;
              border-radius: {gap*2}px; padding: 0 {gap*2}px; min-height: {size}px;
              min-width: {size//2}px; font: bold {font}px sans-serif; box-shadow: none; text-shadow: none; }}
            button:hover {{background: #384967; border-color: #e4ff37;}}
            button.tool {{padding: 0; font-size: {min(font,max(10,w//83))}px;}}
            button.brand {{color: #e4ff37; border-color: #849149; background: #17212b;}}
            button.key {{padding: 0; min-height: {key_size}px;}}
            button.key.function {{font-size: {max(10,round(font*.84))}px;}}
            button.enabled {{background: #314771; border-color: #8eb6ff; color: #ffffff;}}
            button.selected {{background: #e4ff37; border-color: #e4ff37; color: #090f17;}}
            button.selected:hover, button:active {{background: #f5ffa6; color: #070b13;}}
            .hint {{font: bold {max(10,round(font*.90))}px sans-serif; color: #d7dded;}}
        """.encode())
        bar.move(0, 0)
        box = Gtk.Box(spacing=gap)
        box.set_margin_start(margin)
        box.set_margin_end(margin)
        box.set_margin_top(gap*2)
        box.set_margin_bottom(gap)
        column = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=gap)
        row = Gtk.Box(spacing=gap)
        for label, command in toolbar(w):
            widget = button(label, lambda _, cmd: perform(cmd), command)
            controls[command] = widget
            if command == 'home':
                widget.get_style_context().add_class('brand')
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
        margin = max(margin, (w - key_size * 30) // 2)
        keys.set_margin_start(margin)
        keys.set_margin_end(margin)
        keys.set_margin_bottom(gap)
        keys.set_margin_top(gap)
        for row, items in enumerate(ROWS):
            line = Gtk.Box(spacing=gap, homogeneous=True)
            for col in range(len(items)):
                widget = button(keyboard.label(row, col), click, row, col)
                widget.get_style_context().add_class("key")
                if row == len(ROWS) - 1:
                    widget.get_style_context().add_class("function")
                line.pack_start(widget, True, True, 0)
                buttons.append((row, col, widget))
            keys.pack_start(line, False, False, 0)
        guide = Gtk.Label(label=help_text(w, keyboard=True))
        guide.get_style_context().add_class('hint')
        keys.pack_start(guide, False, False, 0)
        panel.add(keys)
        for window in (bar, panel):
            window.set_size_request(w, -1)
            window.get_child().show_all()
            window.realize()
        redraw()
        position_keyboard()

    lease = GameLease()
    next_pulse = 0
    scope, scope_at, scope_window = "system", 0, None

    def report():
        nonlocal next_pulse, scope, scope_at, scope_window
        now = time.monotonic()
        playing = game or (target and not nav.steam and nav.game and not panel.get_visible())
        if not game or pairing.stream_game:
            scope, scope_window = "system", None
        elif active != scope_window or now >= scope_at:
            scope = game_scope(pairing.game_pid)
            scope_window, scope_at = active, now + 3
        lease.update(playing and scope != "off", now, watcher.pid if watcher and nav.main_stream else 0,
                     cpu_only=not game or pairing.stream_game or scope == "cpu")
        if now >= next_pulse:
            if not target:
                # Keep the controller count current in System diagnostics.
                # The separate Home shortcut monitor stays active throughout.
                pads.scan()
            if heartbeat is not None:
                heartbeat()
            pulse(len(pads.players), now)
            next_pulse = now + 3

    def steam_proof():
        from browser_input import steam_target
        return steam_target(target, *nav.steam)

    def steam_lock(proof=None):
        pairing.target = proof
        bind_pairing(proof)
        set_mode(not proof)
        pads.refocus()

    def refresh():
        nonlocal active, target, nav, focused_since, stream, game, watcher, overlay, bubble
        focused = screen.get_active_window()
        xid = xid_for(focused)
        # When its last client closes, Openbox may briefly retain the old
        # active-window ID. An XID can be reused by an unrelated new browser.
        # Only check the stack at handover or while a keyboard covers the page.
        if xid and (xid != active or panel.get_visible()):
            stack = screen.get_window_stack()
            if isinstance(stack, (list, tuple)) and not any(xid_for(win) == xid for win in stack):
                xid = None
        if active != xid:
            pads.set_pointer(False)
            overlay = Overlay()
            active = xid
            focused_since = time.monotonic()
            pairing.target = pairing.steam = None
            kind = external_window(xid, pairing, allow_bubble=True) if xid else None
            bind_pairing(pairing.target)
            nav = Navigation(main_stream=kind == "ZockoStream", popup=kind == "StreamPopup",
                             pairing=kind == "PairSetup",
                             steam=pairing.steam if kind == "SteamClient" else None)
            game = kind == "Game"
            bubble = xid if kind == "StreamBubble" else None
            target = xid if kind and not game and not bubble else None
            if watcher:
                watcher.close()
            stream = kind in ("ZockoStream", "StreamPopup")
            watcher = StreamState(xid) if target and not nav.pairing else None
            if target or bubble:
                pads.refocus()
            # A second launch may reuse an existing provider profile and
            # Chromium can ignore startup flags then. Request fullscreen once.
            # A sign-in popup needs a pointer and field navigation. The
            # provider window regains its game lock when it comes forward.
            set_mode(kind in ("ZockoStream", "SteamClient"), announce=kind == "StreamPopup")
            if target and not nav.pairing:
                focused.fullscreen()
        elif nav.steam and not nav.game and steam_proof() != pairing.target:
            # Steam can switch to Big Picture without changing the XID.
            steam_lock()
        if target and watcher and watcher.changed() is False:
            focused.fullscreen()
        report()
        if target and not nav.pairing and not nav.game and not panel.get_visible():
            mouse = bar.get_display().get_default_seat().get_pointer()
            position = mouse.get_position()[1:] if mouse else None
            visible = bool(overlay.until)
            overlay.update(time.monotonic(), position, bar.get_allocated_height(),
                           dialog=nav.dialog and nav.index is None and not nav.tools)
            if visible != bool(overlay.until):
                nav.index = nav.tools = None
                paint()
        watch.update(bool(target or bubble))
        return True

    def stream_mode(request):
        if nav.setup(request, panel.get_visible()):
            set_mode(False, announce=True)
        elif nav.handoff(request, panel.get_visible()):
            set_mode(True)
        else:
            return False
        report()
        return True

    def poll():
        try:
            actions = pads.poll()
            report()
            if bubble:
                if actions == ('close',) and bubble == xid_for(screen.get_active_window()):
                    dismiss_stream_bubble(bubble)
                    pads.refocus()
                return True
            if not target:
                return True
            if nav.idle_game(actions, panel.get_visible(), requests):
                return True
            if target != xid_for(screen.get_active_window()):
                return True
            # Do not drain a new popup's request before refresh sees its XID.
            login_started = False
            def on_login():
                nonlocal login_started
                if stream:
                    login_started = True
                    nav.login()
            dialog_changed = False
            def on_dialog(opened):
                nonlocal dialog_changed
                dialog_changed = nav.modal(opened)
            was_game = nav.game
            request = web_keyboard.requested(requests, focused_since, target=target,
                                             on_login=on_login,
                                             on_dialog=on_dialog,
                                             defer_mode=nav.defer_mode if nav.automatic and panel.get_visible() else None)
            if login_started or dialog_changed:
                # Discard the click that opened the provider. Held buttons
                # must be released before they can select an account.
                actions = ()
                if not nav.game:
                    nav.index = nav.tools = None
                    nav.link = False
                    if (was_game or nav.dialog) and not panel.get_visible():
                        overlay.show(time.monotonic())
                    paint()
                elif dialog_changed:
                    overlay.hide()
                    paint()
                pads.refocus()
                if request == "login":
                    return True
            if nav.pairing:
                request = None
            # Pads without a View/Menu pair use a long Start to enter mouse
            # mode. The same gesture is called hold-start once unlocked.
            if nav.steam and not nav.game and "hold-start" in actions:
                steam_lock()
                return True
            if nav.steam and ("hold-pair" in actions or "hold-keyboard" in actions):
                # View + Menu toggles mouse/keys. View + Y can open the same
                # keyboard directly. Neither shortcut forwards a game action.
                was_locked = nav.game
                if was_locked:
                    proof = steam_proof()
                    if not proof:
                        return True
                    steam_lock(proof)
                elif "hold-pair" in actions:
                    steam_lock()
                    return True
                if "hold-keyboard" in actions:
                    toggle(direct=was_locked)
                    if was_locked and not panel.get_visible():
                        steam_lock()
                return True
            if "hold-pair" in actions:
                perform("switch")
                return True
            if "hold-keyboard" in actions:
                toggle(direct=True)
                return True
            if stream_mode(request):
                # Drop the pending batch, including any scroll/navigation
                # generated just as the first live frames became visible.
                return True
            event = nav.field(request, panel.get_visible())
            if request == 'google-mail' and panel.get_visible():
                paint()
                pads.refocus()
                return True
            if event:
                # The click that selected the field and old stick events are
                # never characters. Discard the batch across a panel transition.
                if event == 'open':
                    perform("keyboard")
                else:
                    pending = nav.after_auto_hide(target, time.monotonic())
                    hide()
                    if pending and target == xid_for(screen.get_active_window()) and stream_mode(pending):
                        return True
                if not nav.game:
                    pads.refocus()
                return True
            if nav.locked(panel.get_visible()):
                return True
            if request == "menu" and not nav.game:
                if panel.get_visible():
                    hide()
                if overlay.until:
                    hide()
                else:
                    act("up")
                return True
            for action in actions:
                was_open = panel.get_visible()
                if action == "mode" and (was_open or stream):
                    # A stick click while typing only moves the keyboard.
                    # Discard any queued confirmation from the same press.
                    if was_open:
                        act("mode")
                    else:
                        perform("switch")
                    return True
                act(action)
                if panel.get_visible() != was_open or nav.locked(panel.get_visible()):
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
    watch = InputWatch(GLib, pads, requests, supervise(poll))
    layout()
    screen.connect("size-changed", layout)
    GLib.timeout_add(180, supervise(refresh))
    try:
        Gtk.main()
    finally:
        lease.update(False, time.monotonic())
        watch.close()
        if watcher:
            watcher.close()
        if requests is not None:
            os.close(requests)
        pads.close()


if __name__ == "__main__":
    main()
