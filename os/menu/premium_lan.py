"""Ephemeral readiness lobby on one directly attached home network.

Only game IDs, per-room random identifiers and readiness counts cross the LAN.
The six-digit code filters unrelated rooms, not a substitute for a trusted LAN.
Neither the network handler nor this module can start software or exchange files.
"""
import hmac
from ipaddress import IPv4Address
import os
import re
import secrets
import socket
import struct
import threading
import time

import link_speed
import premium_remote_pro as adapters
from remote_pc import LAN

PORT = 46937
USER = 1000
TTL, IDLE, MISSING, GRACE = 600, 20, 12, 60
MAX_PLAYERS = 8
INVALID = "Bitte den Raum erneut öffnen."
NETWORK = "Prüfe Heimnetz, Adresse und Raumcode. Beide Geräte müssen im selben Netz sein."
WAIT = "Bitte zwei Sekunden warten."
EXPIRED = "Raum beendet. Öffne bei Bedarf einen neuen Raum."
GAME = re.compile(r"(?:zlocal:native:(?:supertuxkart|openttd|wesnoth|luanti)|steam:[1-9][0-9]{0,9})")
REQUEST = re.compile(rb"ZL1 ([a-f0-9]{24}) ([1-9][0-9]{0,5}) (join|poll|on|off|leave)")
REPLY = re.compile(rb"ZR1 ([a-f0-9]{24}) ([1-9][0-9]{0,5}) ([a-z0-9:]{1,48}) ([1-8]) ([0-8]) ([01]) ([01]) ([0-9]{1,3})")


def _adapter(channel):
    choices = []
    for path, wireless in link_speed._adapters(time.monotonic() + 0.4):
        try:
            local = adapters._interface(channel, path.name)
            net = local.network
            if (net.prefixlen <= 30 and local.ip not in (net.network_address, net.broadcast_address)
                    and any(net.subnet_of(private) for private in LAN)):
                choices.append((wireless, path.name, local))
        except (ValueError, OSError):
            continue
    if not choices:
        raise ValueError(NETWORK)
    _, name, local = min(choices)
    return socket.if_nametoindex(name), local


def _send(sock, interface, data, target):
    index, local = interface
    info = struct.pack("=I4s4s", index, local.ip.packed, bytes(4))
    sock.sendmsg([data], [(socket.IPPROTO_IP, adapters.PKTINFO, info)], 0, target)


def _signed(code, message):
    body = message.encode("ascii")
    return body + hmac.digest(code.encode("ascii"), body, "sha256")


def _verify(code, raw, pattern):
    if not 32 < len(raw) <= 180:
        return None
    body, signature = raw[:-32], raw[-32:]
    match = pattern.fullmatch(body)
    if match and hmac.compare_digest(signature, hmac.digest(code.encode("ascii"), body, "sha256")):
        return tuple(v.decode("ascii") for v in match.groups())
    return None


class Host:
    def __init__(self, game):
        self.game = game
        self.code = f"{secrets.randbelow(1000000):06d}"
        self.lock = threading.Lock()
        self.me = False
        self.guests = {}
        self.until = time.monotonic() + TTL
        self.pulse = time.monotonic() + IDLE
        self.released = False
        self.stop = threading.Event()
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            self.link = _adapter(self.sock)
            self.host = str(self.link[1].ip)
            self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_DONTROUTE, 1)
            self.sock.setsockopt(socket.IPPROTO_IP, adapters.PKTINFO, 1)
            self.sock.bind((self.host, PORT))
            self.sock.settimeout(0.15)
            self.thread = threading.Thread(target=self._serve, daemon=True)
            self.thread.start()
        except BaseException:
            self.sock.close()
            raise

    def _active(self, now):
        return not self.stop.is_set() and now < self.until and (self.released or now < self.pulse)

    def close(self):
        self.stop.set()
        self.thread.join(timeout=0.4)

    def _prune(self, now):
        if not self.released:
            self.guests = {k: v for k, v in self.guests.items() if now - v[0] < MISSING}

    def _counts(self):
        return 1 + len(self.guests), int(self.me) + sum(v[1] for v in self.guests.values())

    def call(self, op):
        with self.lock:
            now = time.monotonic()
            if not self._active(now):
                raise ValueError(EXPIRED)
            self.pulse = now + IDLE
            self._prune(now)
            if not self.released and op in ("on", "off"):
                self.me = op == "on"
            count, ready = self._counts()
            if op == "start" and not self.released and count == ready and count > 1:
                # The host can leave for the game. Peers still have time to
                # collect the final status and must launch locally themselves.
                self.released = True
                self.until = now + GRACE
            return dict(game=self.game, host=self.host, code=self.code, count=count, ready=ready,
                        mine=self.me, started=self.released, seconds=int(self.until - now))

    def _respond(self, raw, sender, now):
        request = _verify(self.code, raw, REQUEST)
        if not request:
            return
        peer, seq, op = request
        with self.lock:
            if not self._active(now):
                return
            self._prune(now)
            record = self.guests.get(sender)
            if not record:
                if op != "join" or self.released or len(self.guests) >= MAX_PLAYERS - 1:
                    return
            elif record[2] != peer or int(seq) <= record[3]:
                return
            if op == "leave":
                if not self.released:
                    self.guests.pop(sender, None)
                return
            mine = bool(record and record[1])
            if not self.released and op in ("on", "off"):
                mine = op == "on"
            self.guests[sender] = (now, mine, peer, int(seq))
            count, ready = self._counts()
            return _signed(self.code, f"ZR1 {peer} {seq} {self.game} {count} {ready} "
                           f"{int(mine)} {int(self.released)} {int(self.until - now)}")

    def _serve(self):
        index, local = self.link
        network = local.network
        budget, window = 0, 0
        try:
            with self.sock as sock:
                while self._active(time.monotonic()):
                    try:
                        data, anc, flags, source = sock.recvmsg(181, socket.CMSG_SPACE(12))
                    except socket.timeout:
                        continue
                    except OSError:
                        break
                    now = time.monotonic()
                    if now >= window:
                        window, budget = now + 1, 48
                    if not budget:
                        self.stop.wait(0.025)
                        continue
                    budget -= 1
                    address = IPv4Address(source[0])
                    if (flags or source[1] < 1024 or address not in network
                            or address in (local.ip, network.network_address, network.broadcast_address)
                            or not any(level == socket.IPPROTO_IP and kind == adapters.PKTINFO
                                       and len(info) >= 12 and struct.unpack_from("=I", info)[0] == index
                                       for level, kind, info in anc)):
                        continue
                    reply = self._respond(data, source[0], now)
                    if reply:
                        try:
                            _send(sock, self.link, reply, source)
                        except OSError:
                            continue
        finally:
            self.stop.set()


class Guest:
    def __init__(self, host, code):
        self.host = host
        self.code = code
        self.peer = secrets.token_hex(12)
        self.seq = 0
        self.game = None
        self.until = time.monotonic() + TTL
        self.link = None

    def close(self):
        if self.game:
            try:
                self.call("leave")
            except (OSError, ValueError):
                pass

    def call(self, op):
        if op == "start":
            raise ValueError(INVALID)
        if self.until <= time.monotonic():
            raise ValueError(EXPIRED)
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            if not self.link:
                self.link = adapters._link(sock, self.host)
            sock.bind((str(self.link[1].ip), 0))
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_DONTROUTE, 1)
            self.seq += 1
            query = _signed(self.code, f"ZL1 {self.peer} {self.seq} {op}")
            target = self.host, PORT
            _send(sock, self.link, query, target)
            if op == "leave":
                return
            end = time.monotonic() + 0.55
            for _ in range(8):
                sock.settimeout(max(0.01, end - time.monotonic()))
                data, source = sock.recvfrom(181)
                if source != target:
                    continue
                reply = _verify(self.code, data, REPLY)
                if not reply:
                    continue
                peer, seq, game, count, ready, mine, started, seconds = reply
                if (peer != self.peer or int(seq) != self.seq or not GAME.fullmatch(game)
                        or self.game and self.game != game or int(ready) > int(count)
                        or started == "1" and (ready != count or mine != "1")):
                    continue
                self.game = game
                if started == "1":
                    self.until = time.monotonic() + min(GRACE, int(seconds))
                return dict(game=game, host=self.host, count=int(count), ready=int(ready),
                            mine=mine == "1", started=started == "1", seconds=int(seconds))
        raise ValueError(NETWORK)


class Lobby:
    """One local controller panel at a time. Never persist a room or its key."""
    def __init__(self):
        self.lock = threading.Lock()
        self.room = self.session = None
        self.next_open = self.next_send = 0

    def handle(self, data, *, active=True):
        if (type(data) is not dict or not all(type(v) is str and len(v) <= 64 for v in data.values())
                or os.getuid() != USER or os.geteuid() != USER):
            return dict(ok=False, error=INVALID)
        op = data.get("action")
        with self.lock:
            if not active and (op in ("host", "start") or
                               isinstance(self.room, Host) and op not in ("join", "leave")):
                return dict(ok=False, error="Nur der Gastgeber benötigt Premium.")
            try:
                if op in ("host", "join"):
                    if data.get("confirm") != "yes":
                        raise ValueError(INVALID)
                    if op == "host":
                        if set(data) != {"action", "confirm", "game"} or not GAME.fullmatch(data["game"]):
                            raise ValueError(INVALID)
                    elif (set(data) != {"action", "confirm", "host", "code"}
                          or not re.fullmatch(r"[0-9]{6}", data["code"])
                          or not re.fullmatch(r"[0-9.]{7,15}", data["host"])
                          or not any(IPv4Address(data["host"]) in net for net in LAN)):
                        raise ValueError(INVALID)
                    if time.monotonic() < self.next_open:
                        raise ValueError(WAIT)
                    self.next_open = time.monotonic() + 2
                    if self.room:
                        self.room.close()
                    self.room = self.session = None
                    room = Host(data["game"]) if op == "host" else Guest(data["host"], data["code"])
                    result = room.call(op)
                    self.room, self.session = room, secrets.token_hex(16)
                else:
                    if (set(data) != {"action", "session"} or not self.room
                            or data["session"] != self.session or op not in ("poll", "on", "off", "start", "leave")):
                        raise ValueError(INVALID)
                    if op == "leave":
                        self.room.close()
                        self.room = self.session = None
                        return dict(ok=True)
                    if time.monotonic() < self.next_send:
                        return dict(ok=False, retry=True)
                    self.next_send = time.monotonic() + 0.12
                    result = self.room.call(op)
                return dict(ok=True, session=self.session, **result)
            except ValueError as exc:
                return dict(ok=False, error=str(exc) if str(exc) in (INVALID, WAIT, EXPIRED) else NETWORK)
            except OSError:
                return dict(ok=False, error=NETWORK)


handle = Lobby().handle
