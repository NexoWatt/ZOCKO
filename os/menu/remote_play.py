"""One local, unprivileged Remote Play client. Pairing keys stay with the client."""
import json
import os
from pathlib import Path
import re
import subprocess
import threading
import time

import game_graphics
import ps_pair
import remote_pc
import remote_ps
import stream_session

CLIENTS = {"chiaki": "/usr/bin/chiaki", "moonlight": "/usr/bin/moonlight"}
LOCK = threading.Lock()
HOME = Path.home() / ".config/zocko"
RETRY = "Das Fenster ist noch nicht verfügbar. Warte kurz und versuche es erneut."


def _target(data):
    if data.get("action") == "remote-ps" and set(data) == {"action", "name", "host"}:
        return "chiaki", remote_ps.command(data["name"], data["host"])
    if data.get("action") in ("remote-stream", "remote-pair"):
        return "moonlight", remote_pc.command(data)
    raise ValueError("Prüfe deine Verbindungseinstellungen.")


def _windows(pid):
    # Reject helpers, nested widgets, transients, and other processes. Never
    # read a window title, registration code, screen contents or clipboard.
    ids = stream_session._run("xdotool", "search", "--pid", str(pid), search=True).splitlines()
    # Qt may retain a hidden launcher after SDL has taken over. Follow
    # Openbox's stacking order, including minimized but managed windows.
    candidates = {int(raw) for raw in ids[:32] if re.fullmatch(rb"[1-9][0-9]{0,9}", raw)}
    if not candidates:
        return
    stack = stream_session._run("xprop", "-root", "-notype", "_NET_CLIENT_LIST_STACKING")
    for value in reversed(re.findall(rb"0x[0-9a-fA-F]{1,8}\b", stack)):
        if int(value, 16) not in candidates:
            continue
        xid = str(int(value, 16))
        props = stream_session._run("xprop", "-notype", "-id", xid, "_NET_WM_PID",
                                    "_NET_WM_WINDOW_TYPE", "WM_TRANSIENT_FOR", "_NET_WM_STATE")
        if (b"_NET_WM_PID = " + str(pid).encode() not in props.splitlines()
                or re.search(rb"^WM_TRANSIENT_FOR(?: = |: window id # )", props, re.M)
                or b"_NET_WM_WINDOW_TYPE = _NET_WM_WINDOW_TYPE_NORMAL" not in props.splitlines()):
            continue
        yield xid, b"_NET_WM_STATE_FULLSCREEN" in props


def _window(proc):
    if proc.poll() is not None:
        return None
    target = next(_windows(proc.pid), None)
    if proc.poll() is None:
        return target


def _fit(proc):
    # Also handle clients that restore their old geometry after mapping.
    for delay in (.2, .4, .8, 1.6, 2, 3):
        time.sleep(delay)
        if proc.poll() is not None:
            return
        try:
            target = _window(proc)
            if target:
                if not target[1]:
                    stream_session._fullscreen(target[0])
                return
        except (OSError, subprocess.SubprocessError):
            continue


class Session:
    def __init__(self):
        self.proc = None
        self.client = ""
        self.mode = ""
        self.last = ""
        self.started = -10
        self.last_pair = -10

    def _running(self):
        if self.proc is not None:
            result = self.proc.poll()
            if result is None:
                return True
            if result:
                self.last = self.client
            self.proc = None
        return False

    def request(self, data, launch):
        if (not isinstance(data, dict) or not isinstance(data.get("action"), str)
                or os.getuid() != 1000 or os.geteuid() != 1000):
            return {"ok": False}
        with LOCK:
            try:
                return self._request(data, launch)
            except ValueError as exc:
                return {"ok": False, "error": str(exc)}
            except (OSError, RuntimeError, subprocess.SubprocessError):
                return {"ok": False, "error": "Verbindung nicht verfügbar. Prüfe Gerät und Kopplung."}

    def _request(self, data, launch):
        op = data["action"]
        client = data.get("client")
        active = self._running()
        if op in ("remote-status", "remote-forget", "remote-resume", "remote-close"):
            if set(data) != {"action", "client"} or client not in tuple(CLIENTS):
                return {"ok": False}
            path = HOME / ("remote-" + client + ".json")
            if op == "remote-forget":
                if path.parent.resolve() != path.parent:
                    return {"ok": False}
                path.unlink(missing_ok=True)
                return {"ok": True}
            if op == "remote-status":
                try:
                    profile = json.loads(game_graphics._read(path, 2048))
                except (ValueError, OSError):
                    profile = {}
                keys = ("host", "name") if client == "chiaki" else ("host", "app", "profile")
                if not isinstance(profile, dict) or not all(
                        type(profile.get(k)) is str and len(profile[k]) <= 96 for k in keys):
                    profile = {}
                names = remote_ps.devices() if client == "chiaki" and not active else []
                return {"ok": True, "devices": names, "active": self.client if active else "",
                        "mode": self.mode if active else "", "failed": self.last == client,
                        "profile": {k: profile[k] for k in keys if k in profile}}
            if not active or self.client != client:
                raise ValueError("Die Sitzung ist bereits beendet.")
            target = _window(self.proc)
            if not target:
                raise ValueError(RETRY)
            xid, full = target
            if op == "remote-close":
                stream_session._window_request(xid, close=True)
            else:
                stream_session._run("xdotool", "windowactivate", "--sync", xid)
                if self.proc.poll() is None and not full:
                    stream_session._fullscreen(xid)
            return {"ok": True}
        if active:
            # A repeated start can only refocus the exact running client.
            # Avoid launching "chiaki list" while that client is streaming.
            same = False
            if op == self.mode == "remote-ps" and set(data) == {"action", "name", "host"}:
                same = self.client == "chiaki" and remote_ps.matches(self.proc.args, data["name"], data["host"])
            elif op == self.mode == "remote-stream":
                same = self.client == "moonlight" and self.proc.args == remote_pc.command(data)
            if same:
                import game_sessions
                if game_sessions.guard(self.client):
                    return {"ok": True, "resumed": True}
            raise ValueError("Beende zuerst die laufende Verbindung über Home.")
        if op == "remote-ps-discover" and set(data) == {"action", "generation"}:
            return {"ok": True, "devices": ps_pair.discover(data["generation"])}
        if op == "remote-ps-pair":
            now = time.monotonic()
            if now - self.last_pair < 3:
                raise ValueError("Bitte warte kurz vor der nächsten Kopplung.")
            self.last_pair = now
            name = ps_pair.register(data)
            saved = {"name": name, "host": data["host"]}
            game_graphics._write(HOME / "remote-chiaki.json", json.dumps(saved).encode())
            self.last = ""
            return {"ok": True, **saved}
        if time.monotonic() - self.started < 1:
            raise ValueError("Bitte warte einen Moment vor dem nächsten Start.")
        if op == "remote-save" and set(data) == {"action", "target"}:
            fields = data["target"]
            if not isinstance(fields, dict) or fields.get("action") not in ("remote-ps", "remote-stream"):
                return {"ok": False}
            client, _ = _target(fields)
            saved = {k: v for k, v in fields.items() if k != "action"}
            game_graphics._write(HOME / ("remote-" + client + ".json"), json.dumps(saved).encode())
            return {"ok": True}
        client, argv = _target(data)
        if not argv or argv[0] != CLIENTS[client]:
            return {"ok": False}
        if op in ("remote-stream", "remote-ps"):
            import game_sessions
            with game_sessions.LOCK:
                if game_sessions.guard(client):
                    return {"ok":True, "resumed":True}
                self.proc = launch(argv, quiet=True)
                game_sessions.register(self.proc, "remote", client)
        else:
            self.proc = launch(argv, quiet=True)
        self.client, self.mode, self.last = client, op, ""
        self.started = time.monotonic()
        threading.Thread(target=_fit, args=(self.proc,), daemon=True).start()
        return {"ok": True}


current = Session()
