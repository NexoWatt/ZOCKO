"""Opt-in group signaling client for one trusted HTTPS origin.

The kiosk API never accepts an endpoint or a member token from the renderer.
No provider sessions, game files, payment information or logs are involved.
"""
import base64
import hashlib
import http.client
from ipaddress import IPv4Address
import json
import os
from pathlib import Path
import re
import stat
import threading
import time

from premium_link import ATTR, MEDIA, MAX_SDP

USER = 1000
CONFIG_OWNER = 0
CONFIG = Path("/etc/zocko-party.json")
SIZE = 24576
TTL = 180
INVALID = "Bitte die Online-Kopplung neu starten."
NOT_CONFIGURED = "Für Internet-Partien muss der private Gruppendienst eingerichtet sein."
UNAVAILABLE = "Gruppendienst nicht erreichbar. Prüfe Verbindung und Gerätezeit."
LIMIT = "Zu viele Kopplungsversuche. Bitte später erneut versuchen."
CODE = "Der Einladungscode ist ungültig, abgelaufen oder bereits belegt."
DENIED = "Dieses Gerät ist für diese Aktion nicht freigeschaltet."
PREMIUM = "Gastgeber benötigen eine aktive Premium-Lizenz."
RELAY = "Keine passende TURN-Verbindung. Prüfe den privaten Gruppendienst."
DOMAIN = re.compile(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}")
TOKEN = re.compile(r"[0-9a-f]{64}")
CODE_FORMAT = re.compile(r"[0-9]{12}")
ICE = re.compile(r"a=candidate:[A-Za-z0-9+/]{1,32} 1 (?:udp|UDP) [0-9]{1,10} "
                 r"([0-9.]{7,15}) ([1-9][0-9]{3,4}) typ relay(?: raddr 0\.0\.0\.0 rport 0)?"
                 r"(?: (?:generation [0-9]{1,10}|network-id [0-9]{1,10}|network-cost [0-9]{1,10}"
                 r"|ufrag [A-Za-z0-9+/]{1,256})){0,4}")


class Refused(Exception):
    """Fixed local messages only. Never display raw server responses."""


def _check(test, message=INVALID):
    if not test:
        raise Refused(message)


def _unique(items):
    result = dict(items)
    if len(result) != len(items):
        raise ValueError
    return result


def _object(raw, limit):
    _check(len(raw) <= limit)
    obj = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique)
    _check(type(obj) is dict)
    return obj


def _config():
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    try:
        with os.fdopen(os.open(CONFIG, flags), "rb") as file:
            st = os.fstat(file.fileno())
            _check(stat.S_ISREG(st.st_mode) and st.st_nlink == 1 and st.st_uid == CONFIG_OWNER
                   and not st.st_mode & 0o027, NOT_CONFIGURED)
            cfg = _object(file.read(1025), 1024)
        _check(set(cfg) == {"origin", "token", "turnHost", "turnIPv4"} and
               all(type(v) is str for v in cfg.values()), NOT_CONFIGURED)
        origin, turn, address = cfg["origin"], cfg["turnHost"], IPv4Address(cfg["turnIPv4"])
        _check(origin.startswith("https://") and len(origin) <= 261 and DOMAIN.fullmatch(origin[8:])
               and len(turn) <= 253 and DOMAIN.fullmatch(turn) and not turn.endswith((".local",".localhost"))
               and TOKEN.fullmatch(cfg["token"])
               and address.is_global and not address.is_multicast and not address.is_reserved, NOT_CONFIGURED)
        return cfg
    except (OSError, ValueError, RecursionError, Refused):
        raise Refused(NOT_CONFIGURED) from None


def _post(cfg, data):
    raw = json.dumps(data, separators=(",", ":")).encode("ascii")
    _check(len(raw) <= SIZE)
    # System trust store and certificate hostname verification. No proxy,
    # redirect, alternate path, browser cookies or fallback to plaintext.
    conn = http.client.HTTPSConnection(cfg["origin"][8:], timeout=6)
    try:
        conn.request("POST", "/v1/party", raw,
                     {"Authorization": "Bearer " + cfg["token"], "Content-Type": "application/json",
                      "Accept": "application/json", "Connection": "close"})
        result = conn.getresponse()
        _check(result.status == 200, {403: DENIED, 410: CODE, 429: LIMIT}.get(result.status, UNAVAILABLE))
        _check(result.getheader("Content-Type") == "application/json" and not result.getheader("Content-Encoding"),
               UNAVAILABLE)
        reply = _object(result.read(SIZE + 1), SIZE)
        _check(reply.get("ok") is True, UNAVAILABLE)
        return reply
    finally:
        conn.close()


def _sdp(value, offer, relay):
    _check(type(value) is str and len(value) <= MAX_SDP and value.endswith("\r\n") and value.isascii(), RELAY)
    lines = value[:-2].split("\r\n")
    _check(12 <= len(lines) <= 384 and lines[0] == "v=0" and lines[2:4] == ["s=-", "t=0 0"] and
           re.fullmatch(r"o=- [0-9]{1,20} [0-9]{1,20} IN IP4 127\.0\.0\.1", lines[1]), RELAY)
    candidates, media, directions, fingerprints, setups = 0, [], set(), set(), set()
    section = None
    for line in lines[4:]:
        _check(2 < len(line) <= 768 and line.isprintable(), RELAY)
        if line.startswith("m="):
            match = MEDIA.fullmatch(line)
            _check(match, RELAY)
            section = match[1] or match[2]
            media.append(section)
        elif line.startswith("a=candidate:"):
            match = ICE.fullmatch(line)
            candidates += 1
            _check(match and section and candidates <= 16 and match[1] == relay
                   and 49152 <= int(match[2]) <= 65535, RELAY)
        elif line.startswith("a=fingerprint:"):
            _check(re.fullmatch(r"a=fingerprint:sha-256 (?:[0-9A-Fa-f]{2}:){31}[0-9A-Fa-f]{2}", line), RELAY)
            fingerprints.add(section)
        elif line.startswith("a=setup:"):
            _check(line == "a=setup:actpass" if offer else line in ("a=setup:active", "a=setup:passive"), RELAY)
            setups.add(section)
        elif line == ("a=sendonly" if offer else "a=recvonly"):
            _check(section in ("video", "audio") and section not in directions, RELAY)
            directions.add(section)
        else:
            _check(line in ("c=IN IP4 0.0.0.0", "a=rtcp:9 IN IP4 0.0.0.0")
                   or line.startswith("a=") and line[2:].partition(":")[0] in ATTR, RELAY)
    _check(candidates and media in (["video", "application"], ["video", "audio", "application"])
           and set(media) == fingerprints == setups and directions == set(media) - {"application"}, RELAY)


def _ice(servers, host):
    _check(type(servers) is list and len(servers) == 1 and type(servers[0]) is dict, RELAY)
    entry = servers[0]
    _check(set(entry) == {"urls","username","credential"} and all(type(v) is str for v in entry.values()), RELAY)
    user = re.fullmatch(r"([0-9]{10}):[0-9a-f]{24}", entry["username"])
    _check(entry["urls"] == "turns:" + host + ":5349?transport=tcp" and user
           and time.time() < int(user[1]) <= time.time()+7320
           and re.fullmatch(r"[a-zA-Z0-9+/]{27}=", entry["credential"])
           and len(base64.b64decode(entry["credential"], validate=True)) == 20, RELAY)


class Online:
    def __init__(self):
        self.lock = threading.Lock()
        self.pending = {}

    def _invoke(self, data, active, cfg):
        action = data.get("action")
        member = hashlib.sha256(cfg["token"].encode("ascii")).digest()
        identity = (member, cfg["origin"], cfg["turnHost"], cfg["turnIPv4"])
        now = time.monotonic()
        self.pending = {sid: value for sid, value in self.pending.items()
                        if now < value[0] and identity == value[1]}
        if action == "prepare":
            host = data.get("role") == "host"
            keys = {"action","role","confirm"}
            _check(data.get("confirm") == "yes" and
                   (host and set(data) == keys or data.get("role") == "guest"
                    and set(data) == keys | {"code"} and CODE_FORMAT.fullmatch(data["code"])))
            _check(not host or active is True, PREMIUM)
            _check(len(self.pending) < 4, LIMIT)
            reply = _post(cfg, data)
            property_name = "code" if host else "offer"
            _check(set(reply) == {"ok","session","iceServers",property_name} and
                   type(reply["session"]) is str and TOKEN.fullmatch(reply["session"])
                   and reply["session"] not in self.pending)
            _ice(reply["iceServers"], cfg["turnHost"])
            if host:
                _check(type(reply["code"]) is str and CODE_FORMAT.fullmatch(reply["code"]))
            else:
                _sdp(reply["offer"], True, cfg["turnIPv4"])
            self.pending[reply["session"]] = now + TTL, identity, host
            return reply
        sid = data.get("session")
        _check(sid in self.pending, CODE)
        _, _, host = self.pending[sid]
        _check(not host or active is True or action == "leave", PREMIUM)
        if action == "leave" or action == "poll" and host:
            _check(set(data) == {"action","session"})
        elif (action == "offer" and host or action == "answer" and not host):
            _check(set(data) == {"action","session",action})
            _sdp(data[action], host, cfg["turnIPv4"])
        else:
            raise Refused(INVALID)
        if action == "leave":
            self.pending.pop(sid)
        reply = _post(cfg,data)
        if action == "poll":
            _check(set(reply) == {"ok","answer"})
            if reply["answer"] is not None:
                _sdp(reply["answer"], False, cfg["turnIPv4"])
        else:
            _check(set(reply) == {"ok"})
        return reply

    def handle(self, data, active):
        if (type(data) is not dict or not all(type(v) is str for v in data.values())
                or os.getuid() != USER or os.geteuid() != USER):
            return {"ok":False,"error":INVALID}
        try:
            if data == {"action":"status"}:
                try:
                    _config()
                except Refused:
                    return {"ok":True,"enabled":False}
                return {"ok":True,"enabled":True}
            cfg = _config()
            with self.lock:
                return self._invoke(data, active, cfg)
        except Refused as exc:
            return {"ok":False,"error":str(exc)}
        except (OSError, http.client.HTTPException, ValueError, RecursionError):
            return {"ok":False,"error":UNAVAILABLE}


handle = Online().handle
