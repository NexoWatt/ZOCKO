"""Manage live ZOCKO games in Openbox without titles, URLs or simulated input.

This module runs only in the unprivileged user session. A launcher-owned Linux
session or a verified dedicated app window establishes identity. An XID is
never accepted from the menu, and the Home hint can only change sort order.
"""
from dataclasses import dataclass
from functools import lru_cache
import importlib.util
import math
import os
from pathlib import Path
import re
import secrets
import signal
import stat
import subprocess
import tempfile
import threading
import time

import stream_session

USER = 1000
PROC = Path('/proc')
RUNTIME = Path('/run/user/1000')
HINT = 'zocko-last-game'
RETRY = 'Das Spiel läuft bereits. Warte kurz auf das Spielfenster und wähle „Weiterspielen“.'
GONE = 'Diese Sitzung ist beendet oder gerade nicht verfügbar.'
LOCK = threading.RLock()
_started = {}
_tokens = {}
_targets = {}
_closing = set()
_native = {}
_browsers = {}
_STOPPABLE_GAMES = frozenset(('zlocal:native:kipu', 'zlocal:native:aschorbit',
                              'zlocal:native:zg-aschorbit-free', 'zlocal:native:zg-kardyron'))
_stop_after = {}
_pending = {}
# A dedicated Chromium process can outlive every game window (downloads,
# extensions). Only reserve the gap between Popen and its first window.
_STREAM_GRACE = 15
_stream_deadlines = {}
_closing_windows = {}
_arm_steam = None
OTHER = 'Beende zuerst das laufende Spiel über Home.'
CONFIRM = 'Das Spiel wird beendet. Falls eine Rückfrage erscheint, bestätige sie im Spiel.'
UNCONFIRMED = 'Das Schließen konnte noch nicht bestätigt werden. Bitte erneut prüfen.'


@dataclass(frozen=True)
class Identity:
    kind: str
    game: str
    pid: int
    start: int


@dataclass(frozen=True)
class Window:
    xid: int
    pid: int
    start: int
    sid: int
    app: str
    fullscreen: bool
    hidden: bool
    popup: bool = False


@lru_cache(maxsize=1)
def _popup_helper():
    # Keep the dock's XRes checks in one place. Load only from the OS image.
    spec = importlib.util.spec_from_file_location('browser_input', '/usr/lib/zocko/browser_input.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.orphan_stream_popup


def _user():
    return os.getuid() == USER and os.geteuid() == USER


def _process(pid):
    """Read only the Linux session ID and creation tick, not the command."""
    if type(pid) is not int or not 1 <= pid <= 0x7fffffff:
        return
    process = PROC / str(pid)
    try:
        if process.stat().st_uid != USER:
            return
        with (process / 'stat').open('rb') as handle:
            fields = handle.read(4096).rsplit(b') ', 1)[1].split()
        if fields[0] not in (b'Z', b'X'):
            return int(fields[3]), int(fields[19])
    except (OSError, ValueError, IndexError):
        return


def remember_steam(proc):
    """Keep the live ARM sandbox handle without marking the client as a game."""
    global _arm_steam
    if os.uname().machine == 'aarch64' and proc is not None:
        _arm_steam = proc


def steam_running():
    return _arm_steam is not None and _arm_steam.poll() is None


def _steam_host_pid(guest):
    """Steam reports a PID from bubblewrap's private namespace in X11.

    Only resolve it inside our own live Linux session. A same-numbered
    desktop PID, or two nested namespaces with a matching ID, is unsafe.
    """
    if not steam_running():
        return
    leader = _arm_steam.pid
    found = None
    with os.scandir(PROC) as processes:
        for index, entry in enumerate(processes):
            if index >= 8192:
                return
            if not entry.name.isdecimal():
                continue
            pid = int(entry.name)
            owner = _process(pid)
            if not owner or owner[0] != leader or pid == leader:
                continue
            try:
                with (PROC / entry.name / 'status').open('rb') as handle:
                    line = re.search(rb'^NSpid:[ \t]+([0-9 \t]+)$', handle.read(8192), re.M)
                ids = line[1].split() if line else ()
                if len(ids) >= 2 and int(ids[0]) == pid and int(ids[-1]) == guest:
                    if found is not None:
                        return
                    found = pid
            except (OSError, ValueError):
                continue
    if steam_running() and _arm_steam.pid == leader:
        return found


def register(proc, kind, game):
    """Called after Popen(start_new_session=True), never with client data."""
    if (not _user() or kind not in ('local', 'remote', 'stream') or type(game) is not str
            or game in ('app_steam', 'app_heroic', 'browser', 'catalog')
            or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._:+-]{0,159}', game)):
        return
    with LOCK:
        # Steam's CLI forwards the request to the client and exits. Its
        # lifetime is unrelated to that of the actual game.
        if game.startswith('steam:'):
            pending(game)
            return
        owner = _process(proc.pid)
        if not owner or owner[0] != proc.pid:
            return
        record = Identity(kind, game, proc.pid, owner[1])
        _started[game] = record
        if (kind == 'local' and game.startswith(('rom:', 'pack:', 'zlocal:native:'))
                and type(proc) is subprocess.Popen):
            _native[record] = proc
            try:
                import game_graphics
                if _private():
                    game_graphics.restrict_boost(record, RUNTIME)
            except (ImportError, OSError, RuntimeError, TypeError, ValueError):
                pass  # Profile errors must not lose control of an already launched game.
        if kind == 'stream' and game.startswith('screen:'):
            _stream_deadlines[game] = time.monotonic() + _STREAM_GRACE
            if (type(proc) is subprocess.Popen and isinstance(proc.args, (list, tuple)) and proc.args
                    and proc.args[0] in ('/usr/bin/chromium', '/usr/bin/chromium-browser')
                    and stream_key(proc.args) == game):
                _browsers[record] = proc


def pending(game):
    if _user() and os.environ.get('DISPLAY'):
        with LOCK:
            _pending[game] = time.monotonic() + 30


def stream_key(argv):
    profile = stream_session._profile(argv, require_class=True)
    if profile:
        return 'screen:' + profile.name.removeprefix('zocko-')


def _active():
    raw = stream_session._run('xdotool', 'getactivewindow')
    if not re.fullmatch(rb'[1-9][0-9]{0,9}', raw) or int(raw) > 0xffffffff:
        raise OSError(GONE)
    return int(raw)


def _window(xid):
    props = stream_session._run('xprop', '-notype', '-id', str(xid), 'WM_CLASS', '_NET_WM_PID',
                                '_NET_WM_WINDOW_TYPE', 'WM_TRANSIENT_FOR', '_NET_WM_STATE', 'WM_WINDOW_ROLE')
    app = re.search(rb'^WM_CLASS = "[^"\n]*", "([^"\n]{1,160})"$', props, re.M)
    pid = re.search(rb'^_NET_WM_PID = ([1-9][0-9]{0,9})$', props, re.M)
    mode = re.search(rb'^_NET_WM_WINDOW_TYPE = (.*)$', props, re.M)
    popup = bool(re.search(rb'^WM_WINDOW_ROLE = "(?:pop-up|popup)"$', props, re.M))
    if (not app or not pid or app[1] == b'ZockoConsole'
            or mode and mode[1] != b'_NET_WM_WINDOW_TYPE_NORMAL'
            or not popup and re.search(rb'^WM_TRANSIENT_FOR(?: = |: window id # )', props, re.M)
            or popup and app[1] != b'ZockoStream'
            or re.search(rb'^WM_WINDOW_ROLE = "bubble"$', props, re.M)):
        return
    host_pid = int(pid[1])
    isolated = _arm_steam is not None and re.fullmatch(rb'steam_app_[1-9][0-9]{0,9}', app[1], re.I)
    if isolated:
        host_pid = _steam_host_pid(host_pid)
        if host_pid is None:
            return
    owner = _process(host_pid)
    if isolated and (not owner or owner[0] != _arm_steam.pid):
        return
    if owner:
        state = re.search(rb'^_NET_WM_STATE = (.*)$', props, re.M)
        flags = state[1].replace(b',', b' ').split() if state else ()
        # A minimized provider window can be omitted from the taskbar. Only a
        # normal browser window of the dedicated stream profile qualifies.
        # Some X11 backends report the generic Chromium resource class.
        skipped = b'_NET_WM_STATE_SKIP_TASKBAR' in flags
        chromium = app[1].lower() in (b'chromium', b'chromium-browser', b'zockostream')
        if skipped or (chromium and app[1] != b'ZockoStream'):
            if (popup or not chromium or not mode or
                    not re.search(rb'^WM_WINDOW_ROLE = "browser"$', props, re.M)
                    or not stream_session._profile(stream_session._arguments(host_pid), require_class=True)):
                return
        if popup and (b'_NET_WM_STATE_HIDDEN' in flags or not mode or
                      not stream_session._profile(stream_session._arguments(host_pid), require_class=True)
                      or not _popup_helper()(xid, host_pid)):
            return
        return Window(xid, host_pid, owner[1], owner[0], os.fsdecode(app[1]),
                      b'_NET_WM_STATE_FULLSCREEN' in flags, b'_NET_WM_STATE_HIDDEN' in flags, popup)


def _private():
    info = RUNTIME.lstat()
    return info.st_uid == USER and stat.S_ISDIR(info.st_mode) and not info.st_mode & 0o077


def _save(window):
    if not _private():
        return
    with tempfile.NamedTemporaryFile(dir=RUNTIME, prefix='.last-', delete=False) as tmp:
        try:
            tmp.write(f'{window.xid} {window.pid} {window.start}'.encode('ascii'))
            tmp.flush()
            os.replace(tmp.name, RUNTIME / HINT)
        finally:
            Path(tmp.name).unlink(missing_ok=True)


def remember(xid=None):
    """Best-effort Home hint. Never prevent the controller from returning."""
    if not _user():
        return
    try:
        if xid is None:
            xid = _active()
        if type(xid) is not int or not 1 <= xid <= 0xffffffff:
            return
        current = _window(xid)
        if current:
            _save(current)
    except (OSError, subprocess.SubprocessError):
        pass


def _hint():
    try:
        if _private():
            fd = os.open(RUNTIME / HINT, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
            with os.fdopen(fd, 'rb') as file:
                info = os.fstat(fd)
                if (stat.S_ISREG(info.st_mode) and info.st_uid == USER and info.st_nlink == 1
                        and not info.st_mode & 0o077 and info.st_size <= 64):
                    return tuple(map(int, file.read(65).split()))
    except (OSError, ValueError):
        pass
    return ()


def _identity(window):
    # Browsers can already be running when the launcher starts. Validate the
    # actual main process and isolated profile, never a renderer or a title.
    if window.app.lower() in ('zockostream', 'chromium', 'chromium-browser'):
        profile = stream_session._profile(stream_session._arguments(window.pid),
                                          require_class=window.app != 'ZockoStream')
        if profile and profile.resolve() == profile:
            return Identity('stream', 'screen:' + profile.name.removeprefix('zocko-'), window.pid, window.start)
        return
    if window.app in ('ZockoBrowser', 'ZockoCatalog'):
        import web_navigation
        scope = web_navigation.profile(window.pid)
        if scope and web_navigation.PROFILES[scope][0] == window.app:
            return Identity('web', 'browser' if scope == 'web' else 'catalog', window.pid, window.start)
        return
    # A running Steam client can launch a game independently of the short-
    # lived client command. The per-game class is distinct from Steam's UI.
    steam = re.fullmatch(r'steam_app_([1-9][0-9]{0,9})', window.app, re.I)
    if steam and int(steam[1]) < 4294967295:
        return Identity('local', 'steam:' + steam[1], window.pid, window.start)
    for record in _started.values():
        if record.kind == 'stream' and record.game.startswith('screen:'):
            continue  # A browser child or helper must never inherit the stream.
        if window.sid == record.pid and window.start >= record.start:
            leader = _process(record.pid)
            if leader == (record.pid, record.start) or (leader is None and window.pid != record.pid):
                return record


def _client_ids():
    # Openbox may update the stacking order and the list of mapped clients
    # separately during Home, fullscreen and minimize. Query both at once.
    raw = stream_session._run('xprop', '-root', '-notype', '_NET_CLIENT_LIST_STACKING', '_NET_CLIENT_LIST')
    lists = {}
    for line in raw.splitlines():
        match = re.fullmatch(rb'(_NET_CLIENT_LIST(?:_STACKING)?)(?:\(WINDOW\))?: window id #\s*(.*)', line)
        if not match:
            continue
        ids = match[2].split(b',') if match[2] else []
        if len(ids) > 128 or any(not re.fullmatch(rb'0x[0-9a-fA-F]{1,8}', item.strip()) for item in ids):
            raise OSError(UNCONFIRMED)
        lists[match[1]] = [int(item.strip(), 16) for item in ids]
    if not lists:
        raise OSError(GONE)
    # Retain the stacking order for duplicates. Window IDs alone never
    # authorize an action. _window and _identity verify each candidate.
    ids = list(dict.fromkeys([*reversed(lists.get(b'_NET_CLIENT_LIST_STACKING', ())),
                              *reversed(lists.get(b'_NET_CLIENT_LIST', ()))]))
    if len(ids) > 128:
        raise OSError(GONE)
    return ids


def _windows():
    result = []
    for xid in _client_ids():
        try:
            win = _window(xid)
            identity = win and _identity(win)
        except (OSError, RuntimeError):
            identity = None
        if identity:
            result.append((identity, win))
        elif any(target == xid and key in _closing and _process(key.pid) == (key.pid, key.start)
                 for key, target in _closing_windows.items()):
            # A failed property read is not proof that the game window closed.
            raise OSError(UNCONFIRMED)
    hint = _hint()
    # Openbox's stacking list also contains minimized clients. Prefer an
    # explicit Home hint, then a visible window, then the stacking order.
    result.sort(key=lambda pair: (pair[1].popup, (pair[1].xid, pair[1].pid, pair[1].start) != hint, pair[1].hidden))
    return result


def _process_pending(key):
    """Keep waiting after the last window. A process handle outranks procfs."""
    proc = _browsers.get(key) or _native.get(key)
    if proc is not None and proc.poll() is None:
        return True
    owner = _process(key.pid)
    if owner:
        return owner[1] == key.start
    if proc is None:
        return False
    # Only for a known private Linux session, only after its leader exits.
    # A surviving child keeps the status open but is never a signal target.
    return session_busy(key.pid, key.start)


def session_busy(sid, start=0):
    """Check the launcher's private Linux session for survivors, without signals."""
    try:
        with os.scandir(PROC) as entries:
            for n, entry in enumerate(entries):
                if n >= 8192:
                    return True
                if entry.name.isdecimal():
                    member = _process(int(entry.name))
                    if member and member[0] == sid and member[1] >= start:
                        return True
    except OSError:
        return True
    return False


def _snapshot():
    current = {}
    seen = set()
    windows = _windows()
    for identity, win in windows:
        if identity not in seen:
            seen.add(identity)
            current[identity] = win
    # Cover the interval between spawning a game and its first mapped
    # window. Never attach an old entry to a recycled process ID.
    games = {key.game for key in current}
    for game, record in list(_started.items()):
        if game in _stream_deadlines:
            # From the first mapped window onwards, trust X11 + the verified
            # provider profile, even if a wrapper handed off to another PID.
            if (game in games or time.monotonic() >= _stream_deadlines[game]
                    or _process(record.pid) != (record.pid, record.start)):
                del _started[game]
                del _stream_deadlines[game]
            else:
                current[record] = None
            continue
        if record not in seen and _process(record.pid) != (record.pid, record.start):
            del _started[game]
        elif game not in games:
            current[record] = None
    for game, expires in list(_pending.items()):
        if game in games or time.monotonic() >= expires:
            del _pending[game]
        else:
            current[Identity('local', game, 0, 0)] = None
    for key in _closing:
        if (key not in current and (key in _native or key.kind == 'stream' and key.game.startswith('screen:'))
                and _process_pending(key)):
            current[key] = None
    # A provider may replace or restack its main windows while a confirmation
    # is open. Never redirect a previous confirmation to a different window.
    targets = {key: (w.xid, w.pid, w.start, w.app, w.popup) for key, w in current.items() if w}
    tokens = {}
    for key in current:
        if key in _targets and targets.get(key) != _targets[key]:
            _tokens.pop(key, None)
            if key in targets:
                _closing.discard(key)
        if key not in targets and key in _targets:
            targets[key] = None  # Closing without a window. A remap also needs a fresh token.
        tokens[key] = _tokens.get(key) or secrets.token_hex(16)
    _targets.clear()
    _targets.update(targets)
    _tokens.clear()
    _tokens.update(tokens)
    _closing.intersection_update(current)
    for identity, xid in list(_closing_windows.items()):
        if identity not in _closing or not any(key == identity and win.xid == xid for key, win in windows):
            _closing_windows.pop(identity)
            provider = identity.kind == 'stream' and identity.game.startswith('screen:')
            if current.get(identity):
                _closing.discard(identity)
            if provider and identity.game not in games:
                import stream_router
                stream_router.closed(identity.game)
    for key in set(_native) | set(_browsers):
        if key not in current:
            if _native.pop(key, None) is not None:
                try:
                    if _private():
                        (RUNTIME / f"zocko-lease-{key.pid}-{key.start}").unlink(missing_ok=True)
                except OSError:
                    pass
            _browsers.pop(key, None)
        if key not in _closing:
            _stop_after.pop(key, None)
    return {tokens[key]:(key, win) for key, win in current.items()}


def _focus(identity, win):
    def checked():
        current = _window(win.xid)
        if (not current or current.pid != win.pid or current.start != win.start or
                current.app != win.app or current.popup != win.popup or _identity(current) != identity):
            raise OSError(GONE)
        return current

    checked()
    stream_session._run('xdotool', 'windowactivate', '--sync', str(win.xid))
    current = checked()
    if _active() != win.xid:
        raise OSError(GONE)
    if not current.fullscreen and not current.popup:
        stream_session._fullscreen(str(current.xid))
    try:
        _save(current)
    except OSError:
        pass


def resume_web():
    """Only the main Web profile, never a store, download keeper or stream."""
    if not _user():
        return False
    with LOCK:
        try:
            for key, win in _snapshot().values():
                if key.kind == 'web' and key.game == 'browser' and win:
                    _focus(key, win)
                    return True
        except (OSError, RuntimeError, subprocess.SubprocessError):
            pass
    return False


def guard(game):
    """True after resume, False when the launcher may start the requested game."""
    if not game or not _user() or not os.environ.get('DISPLAY'):
        return False
    with LOCK:
        try:
            active = [(key, win) for key, win in _snapshot().values()
                      if key.kind != 'web' and not (key.kind == 'stream' and not win and key in _closing)]
            for identity, window in active:
                if identity.game == game:
                    if not window:
                        raise ValueError(RETRY)
                    _focus(identity, window)
                    _closing.discard(identity)
                    return True
            if active:
                raise ValueError(OTHER)
            return False
        except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
            raise ValueError('Die laufende Sitzung konnte nicht geprüft werden. Versuche es erneut.') from exc


def _can_stop(identity, win):
    """Only the verified original child after a normal close has stalled."""
    proc = _native.get(identity) or _browsers.get(identity)
    if (win or proc is None or identity not in _closing or identity not in _stop_after
            or time.monotonic() < _stop_after[identity]
            or not hasattr(os, 'pidfd_open') or not hasattr(signal, 'pidfd_send_signal')
            or proc.pid != identity.pid or proc.poll() is not None
            or _process(proc.pid) != (identity.pid, identity.start)):
        return False
    if identity in _browsers:
        if identity.game in _started or not stream_session.exclusive_owner(identity.pid, identity.game):
            return False
    elif identity.game not in _STOPPABLE_GAMES or _started.get(identity.game) != identity:
        return False
    try:
        return not stream_session._run('xdotool', 'search', '--pid', str(identity.pid), search=True)
    except (OSError, subprocess.SubprocessError):
        return False


def _stop_owner(identity, win):
    if not _can_stop(identity, win):
        return {'ok': False, 'error': GONE}
    # Pin before the last check. Never signal a process group, shared browser,
    # helper or PID supplied by the UI. Leave even hidden windows alone.
    proc = _native.get(identity) or _browsers.get(identity)
    fd = os.pidfd_open(identity.pid)
    try:
        if not _can_stop(identity, win):
            return {'ok': False, 'error': UNCONFIRMED}
        signal.pidfd_send_signal(fd, signal.SIGTERM)
    finally:
        os.close(fd)
    _stop_after.pop(identity, None)
    try:
        proc.wait(timeout=1)
    except subprocess.TimeoutExpired:
        return {'ok': False, 'closing': True, 'error': UNCONFIRMED}
    if any(key.game == identity.game for key, _ in _snapshot().values()):
        return {'ok': False, 'closing': True, 'error': UNCONFIRMED}
    return {'ok': True}


def _end(identity, win):
    if not win and identity.kind == 'stream' and identity.game in _stream_deadlines:
        # The request just took a locked snapshot. There is no verified
        # window to close. Release only this reservation, never signal a PID.
        if _started.get(identity.game) != identity:
            return {'ok': False, 'error': GONE}
        del _started[identity.game]
        del _stream_deadlines[identity.game]
        import stream_router
        stream_router.closed(identity.game)
        return {'ok': True, 'released': True}
    if not win:
        return {'ok':False, 'error':RETRY if identity not in _closing else CONFIRM,
                'closing':identity in _closing}
    if identity in _closing:
        # The user may have visited Home again while a save prompt is open.
        # Reactivate the owner but do not send a second close request.
        try:
            _focus(identity, win)
        except (OSError, subprocess.SubprocessError):
            return {'ok':False, 'closing':True, 'error':CONFIRM}
    else:
        # A normal close only uses WM_DELETE_WINDOW. No fallback to a
        # signal, synthetic shortcut or unconditional XKillClient.
        protocols = stream_session._run('xprop', '-notype', '-id', str(win.xid), 'WM_PROTOCOLS')
        if not re.search(rb'\bWM_DELETE_WINDOW\b', protocols):
            _focus(identity, win)
            return {'ok': False, 'error':'Bitte beende das Spiel in seinem eigenen Menü.'}
        # Openbox can close a minimized cloud window directly. Activating
        # it first steals focus and can fail during Chromium fullscreen changes.
        if identity.kind != 'stream':
            _focus(identity, win)
        current = _window(win.xid)
        if (not current or current.pid != win.pid or current.start != win.start or
                current.app != win.app or current.popup != win.popup or _identity(current) != identity):
            raise OSError(GONE)
        _closing.add(identity)
        try:
            if win.popup:
                if not _popup_helper()(win.xid, win.pid, close=True):
                    raise OSError(UNCONFIRMED)
            else:
                stream_session._window_request(str(win.xid), close=True)
            _closing_windows[identity] = win.xid
            if (identity in _native or identity in _browsers) and win.pid == identity.pid:
                _stop_after[identity] = time.monotonic() + 15
        except OSError:
            _closing.discard(identity)
            raise
    deadline = time.monotonic() + 1
    while True:
        time.sleep(.09)
        # _snapshot keeps a registered game while its original session leader
        # lives. Avoid spawning xprop for every window on every save tick.
        # Recheck the whole desktop on exit (a child can survive) or timeout.
        waiting = (identity.kind == 'local' and _started.get(identity.game) == identity
                   and _process(identity.pid) == (identity.pid, identity.start))
        if waiting and time.monotonic() < deadline:
            continue
        remaining = [w for key, w in _snapshot().values() if key.game == identity.game]
        if not remaining:
            return {'ok': True}
        if any(remaining) and not any(w and w.xid == win.xid for w in remaining):
            return {'ok': False, 'error': 'Es ist noch ein Fenster offen. Bitte einzeln bestätigen.'}
        if not any(remaining):
            return {'ok': False, 'closing': True}
        if waiting or time.monotonic() >= deadline:
            return {'ok': False, 'closing':True, 'error':CONFIRM}


def request(data):
    if type(data) is not dict or not _user():
        return {'ok': False}
    listing = data == {'action':'sessions'}
    ending = data.get('action') == 'session-end' and data.get('confirm') in ('yes', 'stop-local', 'stop-stream', 'close-popup')
    if not listing and (set(data) != ({'action','id','confirm'} if ending else {'action','id'})
                        or not ending and data['action'] != 'session-resume'
                        or type(data['id']) is not str or not re.fullmatch('[a-f0-9]{32}', data['id'])):
        return {'ok': False}
    with LOCK:
        try:
            current = _snapshot()
            if listing:
                rows = []
                for token, (key, win) in current.items():
                    row = {'id':token, 'kind':key.kind, 'game':key.game}
                    # Linux /proc starttime uses clock ticks since boot. Only
                    # report elapsed time for an actual local game process.
                    if key.kind == 'local' and key.start > 0 and key.game.startswith('zlocal:native:'):
                        try:
                            elapsed = time.clock_gettime(time.CLOCK_BOOTTIME) - key.start / os.sysconf('SC_CLK_TCK')
                            if elapsed >= 0:
                                row['minutes'] = int(elapsed // 60)
                        except (AttributeError, OSError, ValueError, ZeroDivisionError):
                            pass
                    if key in _closing:
                        row['closing'] = True
                        if not win:
                            row['windowMissing'] = True
                            if key.kind == 'stream':
                                row['background'] = True
                            if _can_stop(key, win):
                                row['canStop'] = True
                    elif not win:
                        row['starting'] = True
                        deadline = _stream_deadlines.get(key.game)
                        if deadline is not None:
                            row['remaining'] = max(0, math.ceil(deadline - time.monotonic()))
                    if key.kind == 'stream' and win:
                        import stream_router
                        if win.popup:
                            row['popup'] = True
                        mode = stream_router.launch_mode(win.pid, key.game)
                        if mode:
                            row['streamMode'] = mode
                    rows.append(row)
                return {'ok':True, 'sessions':rows}
            if data['id'] in current:
                key, win = current[data['id']]
                if ending:
                    if key.kind == 'web':
                        return {'ok': False, 'error': GONE}
                    if data['confirm'] in ('stop-local', 'stop-stream'):
                        if data['confirm'] != 'stop-' + key.kind:
                            return {'ok': False, 'error': GONE}
                        return _stop_owner(key, win)
                    if bool(win and win.popup) != (data['confirm'] == 'close-popup'):
                        return {'ok': False, 'error': UNCONFIRMED}
                    return _end(key, win)
                if not win:
                    return {'ok':False, 'error':RETRY}
                _focus(key, win)
                _closing.discard(key)
                return {'ok': True}
        except (OSError, RuntimeError, subprocess.SubprocessError):
            pass
    return {'ok': False, 'error': GONE}
