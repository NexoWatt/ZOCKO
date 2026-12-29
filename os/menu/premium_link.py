"""One brief SDP exchange for a pair of consoles on a trusted home LAN.

A room code separates pairings. It is not a user identity or protection
against an untrusted network. No media, inputs or instructions go through
this service. The browser owns DTLS, media and the WebRTC data channel.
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

import premium_lan as lan
import premium_remote_pro as adapters
from remote_pc import LAN

PORT, USER = 46938, 1000
TTL, IDLE = 180, 25
CHUNK, MAX_SDP = 1024, 16384
INVALID = "Bitte die Kopplung erneut starten."
NETWORK = "Keine Antwort. Prüfe Adresse, achtstelligen Code und Verbindung im selben Heimnetz."
BAD_SDP = "Kein passender lokaler WebRTC-Kanal. Prüfe das Heimnetz."
EXPIRED = "Kopplung abgelaufen. Bitte einen neuen Code erstellen."
WAIT = "Bitte zwei Sekunden warten."
MDNS = re.compile(r"[a-fA-F0-9]{8}(?:-[a-fA-F0-9]{4}){3}-[a-fA-F0-9]{12}\.local")
ICE = re.compile(r"a=candidate:[A-Za-z0-9+/]{1,32} 1 (?:udp|UDP) [0-9]{1,10} "
                 r"([a-zA-Z0-9.-]{7,48}) ([1-9][0-9]{3,4}) typ host"
                 r"(?: (?:generation [0-9]{1,9}|network-id [0-9]{1,9}|network-cost [0-9]{1,9}"
                 r"|ufrag [A-Za-z0-9+/]{1,256})){0,4}")
ATTR = frozenset(("group", "extmap-allow-mixed", "msid-semantic", "end-of-candidates",
                  "ice-ufrag", "ice-pwd", "ice-options", "mid", "extmap", "msid", "rtcp-mux",
                  "rtcp-rsize", "rtcp-xr", "rtpmap", "rtcp-fb", "fmtp", "ssrc", "ssrc-group",
                  "sctp-port", "max-message-size"))
MEDIA = re.compile(r"m=(?:(video|audio) [0-9]{1,5} UDP/TLS/RTP/SAVPF(?: [0-9]{1,3}){1,64}"
                   r"|(application) [0-9]{1,5} UDP/DTLS/SCTP webrtc-datachannel)")


def _private(address):
    try:
        ip = IPv4Address(address)
        return str(ip) == address and any(ip in net for net in LAN)
    except ValueError:
        return False


def _check(condition):
    if not condition:
        raise ValueError(BAD_SDP)


def _sdp(value, offer):
    """Allow bundled Chromium game video, optional audio and controller data.

    Reject foreign ICE servers, relay/reflexive addresses, public candidates,
    and alternate session/address encodings before handing SDP to Chromium.
    """
    _check(isinstance(value, str) and 0 < len(value) <= MAX_SDP and value.isascii())
    lines = value.replace("\r\n", "\n").removesuffix("\n").split("\n")
    _check(12 <= len(lines) <= 384 and lines[0] == "v=0" and lines[2:4] == ["s=-", "t=0 0"])
    _check(re.fullmatch(r"o=- [0-9]{1,20} [0-9]{1,20} IN IP4 127\.0\.0\.1", lines[1]))
    candidates, media, directions, fingerprints, setups = 0, set(), set(), set(), set()
    section = None
    for line in lines[4:]:
        _check(2 < len(line) <= 768 and line.isprintable())
        attr = line[2:].partition(":")[0]
        if line.startswith("m="):
            match = MEDIA.fullmatch(line)
            _check(match)
            section = match[1] or match[2]
            _check(section not in media)
            media.add(section)
        elif line.startswith(("c=", "a=rtcp:")):
            addr = re.fullmatch(r"(?:c=|a=rtcp:[0-9]{1,5} )IN IP4 ([0-9.]{7,15})", line)
            _check(addr and (addr[1] == "0.0.0.0" or _private(addr[1])))
        elif line.startswith("a=candidate:"):
            match = ICE.fullmatch(line)
            candidates += 1
            _check(section and match and candidates <= 16 and 1024 <= int(match[2]) <= 65535)
            _check(MDNS.fullmatch(match[1]) or _private(match[1]))
        elif line.startswith("a=fingerprint:"):
            _check(re.fullmatch(r"a=fingerprint:sha-256 (?:[0-9A-Fa-f]{2}:){31}[0-9A-Fa-f]{2}", line))
            fingerprints.add(section)
        elif line.startswith("a=setup:"):
            _check(line == "a=setup:actpass" if offer else line in ("a=setup:active", "a=setup:passive"))
            setups.add(section)
        elif line == ("a=sendonly" if offer else "a=recvonly"):
            _check(section in ("video", "audio"))
            directions.add(section)
        else:
            _check(line.startswith("a=") and attr in ATTR)
    _check(candidates and {"video", "application"} <= media and media == fingerprints == setups
           and directions == media - {"application"})
    return value


# Each datagram fits a conventional Ethernet MTU. Pull offer segments in order,
# then push the answer with acknowledgements. Retries reuse their exact segment.
HEADER = struct.Struct("!4s12scBB")
MAX_PACKET = HEADER.size + CHUNK + 32


def _packet(code, key, kind, i, count, data=b""):
    body = HEADER.pack(b"ZPS1", key, kind, i, count) + data
    return body + hmac.digest(code, body, "sha256")


def _unpack(code, raw):
    if not HEADER.size + 32 <= len(raw) <= MAX_PACKET:
        return None
    body = raw[:-32]
    if not hmac.compare_digest(raw[-32:], hmac.digest(code, body, "sha256")):
        return None
    magic, key, kind, i, count = HEADER.unpack_from(body)
    if magic != b"ZPS1" or not 0 <= i < count <= MAX_SDP // CHUNK:
        return None
    return key, kind, i, count, body[HEADER.size:]


def _parts(text):
    return [text[i:i + CHUNK].encode("ascii") for i in range(0, len(text), CHUNK)]


class Host:
    def __init__(self, offer):
        self.offer = _parts(offer)
        self.code = f"{secrets.randbelow(100000000):08d}".encode("ascii")
        self.answer = self.peer = None
        self.chunks, self.expected = [], None
        self.lock = threading.Lock()
        self.until = time.monotonic() + TTL
        self.pulse = time.monotonic() + IDLE
        self.stop = threading.Event()
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            self.link = lan._adapter(self.sock)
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

    def close(self):
        self.stop.set()
        self.thread.join(timeout=0.4)

    def poll(self):
        with self.lock:
            now = time.monotonic()
            if now >= self.until or (self.answer is None and (self.stop.is_set() or now >= self.pulse)):
                raise ValueError(EXPIRED)
            if self.answer is None:
                self.pulse = now + IDLE
            return dict(answer=self.answer)

    def _respond(self, raw, address):
        msg = _unpack(self.code, raw)
        if not msg:
            return
        key, kind, i, count, data = msg
        if self.peer and self.peer != (address, key):
            return
        if kind == b"G" and not data and not self.answer and i < len(self.offer):
            if not self.peer and i:
                return
            self.peer = (address, key)
            return _packet(self.code, key, b"O", i, len(self.offer), self.offer[i])
        if kind == b"L" and self.peer and not self.answer and not data:
            self.peer = self.expected = None
            self.chunks.clear()
            return
        if (kind != b"A" or not self.peer or not data or i > len(self.chunks)
                or i + 1 != count and len(data) != CHUNK
                or self.expected is not None and count != self.expected):
            return
        if i < len(self.chunks):
            if self.chunks[i] != data:
                return
        else:
            self.expected = count
            self.chunks.append(data)
            if len(self.chunks) == count:
                try:
                    answer = _sdp(b"".join(self.chunks).decode("ascii"), False)
                except ValueError:
                    self.chunks.clear()
                    self.expected = None
                    return
                with self.lock:
                    self.answer = answer
                    # Keep the final acknowledgement available for brief retries.
                    self.pulse = time.monotonic() + 2
        return _packet(self.code, key, b"K", i, count)

    def _serve(self):
        index, local = self.link
        network = local.network
        budget, window = 0, 0
        try:
            with self.sock as sock:
                while not self.stop.is_set() and time.monotonic() < min(self.until, self.pulse):
                    try:
                        data, anc, flags, source = sock.recvmsg(MAX_PACKET+1, socket.CMSG_SPACE(12))
                    except socket.timeout:
                        continue
                    except OSError:
                        break
                    now = time.monotonic()
                    if now >= window:
                        window, budget = now + 1, 64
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
                    reply = self._respond(data, source[0])
                    if reply:
                        try:
                            lan._send(sock, self.link, reply, source)
                        except OSError:
                            continue
        finally:
            self.stop.set()


class Guest:
    def __init__(self, host, code):
        self.host = host
        self.code = code.encode("ascii")
        self.key = secrets.token_bytes(12)
        self.link = None
        self.until = time.monotonic() + TTL
        self.sent = False

    def _exchange(self, sock, kind, i, count, data=b""):
        target = self.host, PORT
        packet = _packet(self.code, self.key, kind, i, count, data)
        for _ in range(3):
            if time.monotonic() >= self.deadline:
                break
            lan._send(sock, self.link, packet, target)
            if kind == b"L":
                return
            try:
                reply, sender = sock.recvfrom(MAX_PACKET+1)
            except socket.timeout:
                continue
            msg = _unpack(self.code, reply) if sender == target else None
            if msg and msg[0] == self.key and msg[2] == i:
                if kind == b"G" and msg[1] == b"O" and msg[4] and (i == 0 or count == msg[3]):
                    return msg[3], msg[4]
                if kind == b"A" and msg[1] == b"K" and msg[3] == count and not msg[4]:
                    return
        raise ValueError(NETWORK)

    def transfer(self, op, text=None):
        if time.monotonic() >= self.until:
            raise ValueError(EXPIRED)
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            if not self.link:
                self.link = adapters._link(sock, self.host)
            sock.bind((str(self.link[1].ip), 0))
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_DONTROUTE, 1)
            sock.settimeout(.22)
            self.deadline = time.monotonic() + 3
            if op == "leave":
                return self._exchange(sock, b"L", 0, 1)
            if op == "join":
                total, first = self._exchange(sock, b"G", 0, 1)
                chunks = [first]
                for i in range(1, total):
                    chunks.append(self._exchange(sock, b"G", i, total)[1])
                return dict(offer=_sdp(b"".join(chunks).decode("ascii"), True))
            parts = _parts(text)
            for i, part in enumerate(parts):
                self._exchange(sock, b"A", i, len(parts), part)
            self.sent = True
            return {}

    def close(self):
        if self.link and not self.sent:
            try:
                self.transfer("leave")
            except (OSError, ValueError):
                pass


class Link:
    def __init__(self):
        self.lock = threading.Lock()
        self.room = self.session = None
        self.next_open = self.next_send = 0

    def close(self):
        if self.room:
            self.room.close()
        self.room = self.session = None

    def handle(self, data, *, active=True):
        if (type(data) is not dict or not all(type(v) is str for v in data.values())
                or os.getuid() != USER or os.geteuid() != USER):
            return dict(ok=False, error=INVALID)
        op = data.get("action")
        with self.lock:
            if not active and (op in ("host", "start") or
                               isinstance(self.room, Host) and op not in ("join", "leave")):
                return dict(ok=False, error="Nur der Gastgeber benötigt Premium.")
            try:
                if op in ("host", "join"):
                    if op == "host":
                        if set(data) != {"action","confirm","offer"} or data["confirm"] != "yes":
                            raise ValueError(INVALID)
                        offer = _sdp(data["offer"], True)
                    elif (set(data) != {"action","confirm","host","code"} or data["confirm"] != "yes"
                          or not _private(data["host"]) or not re.fullmatch("[0-9]{8}", data["code"])):
                        raise ValueError(INVALID)
                    if time.monotonic() < self.next_open:
                        raise ValueError(WAIT)
                    self.next_open = time.monotonic() + 2
                    self.close()
                    if op == "host":
                        self.room = Host(offer)
                        response = dict(host=self.room.host, code=self.room.code.decode("ascii"))
                    else:
                        guest = Guest(data["host"], data["code"])
                        try:
                            response = guest.transfer("join")
                        except (OSError, ValueError):
                            guest.close()
                            raise
                        self.room = guest
                    self.session = secrets.token_hex(16)
                    return dict(ok=True, session=self.session, **response)
                if (not self.room or data.get("session") != self.session
                        or set(data) != ({"action","session","answer"} if op == "answer" else {"action","session"})):
                    raise ValueError(INVALID)
                if op == "leave":
                    self.close()
                    return dict(ok=True)
                if op == "poll" and isinstance(self.room, Host):
                    return dict(ok=True, **self.room.poll())
                if op == "answer" and isinstance(self.room, Guest) and not self.room.sent:
                    if time.monotonic() < self.next_send:
                        raise ValueError(WAIT)
                    self.next_send = time.monotonic() + 2
                    return dict(ok=True, **self.room.transfer("answer", _sdp(data["answer"], False)))
                raise ValueError(INVALID)
            except ValueError as exc:
                return dict(ok=False, error=str(exc) if str(exc) in (WAIT, INVALID, BAD_SDP, EXPIRED) else NETWORK)
            except OSError:
                return dict(ok=False, error=NETWORK)


handle = Link().handle
