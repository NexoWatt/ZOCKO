"""Resume the first local game once per Pi 5 gaming session. The kiosk stores only catalogue IDs.

The system service keeps the digest and controls the boot flag. After reboot
the menu must resolve the plan against the live catalogue and use the normal
launch path, including the entitlement, Family, USB and session checks.
"""
import contextlib
import hashlib
import json
import os
import re
import secrets
import stat
import threading
import time

import video_driver


_FILE = "clock-once"
_LIMIT = 512
_BAD = "Spielstart mit Spieltakt nicht bestätigt."
_MODES = ("auto", "video", "cpu", "smooth", "quality")
_EMULATORS = ("ppsspp", "dolphin", "duckstation", "pcsx2", "flycast", "melonds",
              "mgba", "mame", "scummvm", "mednafen", "xemu", "xenia")
_LOCK = threading.Lock()
_staged = False
_waiting = None
_attached = False


def _valid(plan):
    if type(plan) is not dict or not all(type(v) is str for v in plan.values()):
        return False
    kind, key = plan.get("kind"), plan.get("id", "")
    if kind == "native":
        return set(plan) == {"kind", "id"} and bool(re.fullmatch("[a-z0-9_-]{1,48}", key))
    if kind == "benchmark":
        return set(plan) == {"kind", "id"} and key in ("720", "1080")
    if (kind != "rom" or set(plan) != {"kind", "id", "key", "n64"}
            or not re.fullmatch(r"rom:[0-9a-f]{32}|pack:(sternwache|schaltwerk|funkfeuer|blitzlicht)", key)):
        return False
    em = plan["key"]
    if em == "retroarch@mupen64plus_next":
        return key.startswith("rom:") and plan["n64"] in _MODES
    return (plan["n64"] == "auto" and
            (em in _EMULATORS or bool(re.fullmatch(r"retroarch@[a-zA-Z0-9_+-]{1,48}", em))))


def _installed(key):
    import native_games
    catalogue = native_games.request({"action":"native-status"})
    if catalogue.get("ok") is not True or catalogue.get("busy"):
        return False
    for game in catalogue["games"]:
        if game["id"] == key:
            if game.get("premiumRequired") or game.get("developerRequired"):
                if game.get("entitled") is not True:
                    return False
            return game.get("installed") is True or (key == "aschorbit" and game.get("usbPlayable") is True)
    return False


def _discard(fd):
    with contextlib.suppress(FileNotFoundError):
        os.unlink(_FILE, dir_fd=fd)
        os.fsync(fd)


def _stage(plan, system):
    global _staged, _waiting
    if not _valid(plan) or (plan["kind"] == "native" and not _installed(plan["id"])):
        return {"ok":False, "error":"Spiel oder Spielmodus nicht verfügbar."}
    raw = json.dumps({"salt":secrets.token_hex(32), "plan":plan},
                     sort_keys=True, separators=(",", ":")).encode("ascii")
    token = hashlib.sha256(raw).hexdigest()
    with _LOCK, video_driver._lock() as fd:
        # A lost acknowledgement must not block all later launches.
        if _waiting and time.monotonic() > _waiting[1]:
            _waiting = None
        if _staged or _waiting or _attached:
            return {"ok":False, "error":"Spielstart bereits angefordert."}
        tmp = _FILE + "." + secrets.token_hex(12)
        with os.fdopen(os.open(tmp, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW,
                               0o600, dir_fd=fd), "wb") as stream:
            try:
                stream.write(raw)
                stream.flush()
                os.fsync(stream.fileno())
                os.replace(tmp, _FILE, src_dir_fd=fd, dst_dir_fd=fd)
                os.fsync(fd)
            finally:
                with contextlib.suppress(FileNotFoundError):
                    os.unlink(tmp, dir_fd=fd)
        try:
            reply = system({"action":"oc-game", "token":token, "confirm":"yes"})
            _staged = reply.get("ok") is True and reply.get("reboot") is True
            return reply
        finally:
            if not _staged:
                _discard(fd)


def _consume(token):
    with video_driver._lock() as fd:
        try:
            if type(token) is not str or not re.fullmatch("[0-9a-f]{64}", token):
                return None
            handle = os.open(_FILE, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW, dir_fd=fd)
            with os.fdopen(handle, "rb") as src:
                st = os.fstat(handle)
                if (not stat.S_ISREG(st.st_mode) or st.st_uid != video_driver.USER
                        or st.st_mode & 0o077 or st.st_nlink != 1 or not 0 < st.st_size <= _LIMIT):
                    return None
                raw = src.read(_LIMIT+1)
            if len(raw) != st.st_size or not secrets.compare_digest(hashlib.sha256(raw).hexdigest(), token):
                return None
            saved = json.loads(raw)
            if (type(saved) is dict and set(saved) == {"salt","plan"}
                    and type(saved["salt"]) is str and re.fullmatch("[0-9a-f]{64}", saved["salt"])
                    and _valid(saved["plan"])):
                return saved["plan"]
        finally:
            _discard(fd)
    return None


def _startup(system):
    global _waiting
    with _LOCK:
        reply = system({"action":"oc-resume"})
        if reply.get("ok") is not True or type(reply.get("active")) is not bool:
            return {"ok":False, "active":False, "plan":None, "error":_BAD}
        out = {"ok":True, "active":reply["active"], "plan":None}
        if not out["active"]:
            result = video_driver.restore_comparison(system)
            if result:
                out["result"] = result
            return out
        # A reloaded menu must never replay a consumed launch. It may keep
        # using an already verified session with no new firmware transition.
        if reply.get("token") == "":
            state = system({"action":"oc-status"})
            if (all(state.get(k) is True for k in ("ok", "supported", "gameOnly", "active",
                                                   "enabled", "verified", "canDisable"))
                    and state.get("canEnable") is False
                    and ((state.get("bootProfile") == "cpu2800-v3d1050" and state.get("fixed", False) is False)
                         or (state.get("bootProfile") == "fixed2800-v3d1050"
                             and state.get("fixed") is True and state.get("continuous") is True))):
                out["session"] = True
            return out
        if _waiting or _attached:
            return out
        try:
            plan = _consume(reply.get("token"))
        except (OSError, ValueError, RuntimeError):
            return out
        if plan and plan["kind"] == "benchmark":
            video_driver.expect_clock_test(plan["id"])
        elif plan:
            key = "zlocal:native:"+plan["id"] if plan["kind"] == "native" else plan["id"]
            _waiting = (key, time.monotonic()+180)
        out["plan"] = plan
        return out


def _kiosk():
    return (os.getuid() == os.geteuid() == video_driver.USER != 0 and video_driver.supported())


def request(data, system):
    global _waiting, _attached
    if type(data) is not dict or not _kiosk():
        return {"ok":False, "error":_BAD}
    try:
        if data == {"action":"oc-startup"}:
            return _startup(system)
        if data == {"action":"oc-attached"}:
            with _LOCK:
                # The UI asks after the real launch request. A failed launch
                # must not attach to a later manual retry of the same game.
                _waiting = None
                attached, _attached = _attached, False
                return {"ok":True, "attached":attached}
        if data.get("action") == "oc-stage" and data.get("confirm") == "yes":
            return _stage({k:v for k,v in data.items() if k not in ("action","confirm")}, system)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RuntimeError, ImportError):
        pass
    return {"ok":False, "error":_BAD}


def observe(key, proc):
    """Acknowledge the first real launch. Game exit never requests a reboot."""
    global _attached, _waiting
    with _LOCK:
        if not _waiting or _attached or key != _waiting[0]:
            return
        expires = _waiting[1]
        _waiting = None
        # Consume even a failed attempt. A later manual retry is a new game.
        if proc is not None and time.monotonic() <= expires and _kiosk():
            _attached = True
