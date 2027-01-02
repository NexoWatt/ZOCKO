"""Receive games from a browser on the same trusted private network.

System → Spiele übertragen → Vom PC im Heimnetz → Empfang starten. Open the HTTP
address on the PC and enter the one-time code. The receiver writes directly
to the ext4 game library, never the small FAT partition. No file browser,
downloads, archive extraction, program execution, deletes or replacements.
HTTP is unencrypted. Pair only on a trusted LAN and stop after the transfer.
"""
import contextlib
import fcntl
import hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import ipaddress
import json
import os
from pathlib import Path
import re
import secrets
import socket
import socketserver
import subprocess
import threading
import time
from urllib.parse import unquote

import downloads
import xbox_disc
import zocko_os

LIBRARY = Path.home() / "ZOCKO/ROMs"
CATALOG = Path(__file__).with_name("catalog.json")
MIB = 1024**2
RESERVE = 1536 * MIB
MAX_FILE = 12 * 1024 * MIB
MAX_TOTAL = 64 * 1024 * MIB
MAX_FILES = 128
PAIR_TIME, IDLE, LIFETIME = 300, 600, 7200
NETWORKS = tuple(ipaddress.IPv4Network(cidr) for cidr in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"))
# Deliberately exclude archives, playlists, scripts and ambiguous raw .bin files.
# Single-file disc containers are copied verbatim, never mounted or unpacked.
FORMATS = {
    "nes": "nes unif unf", "gb": "gb", "gbc": "gbc", "gba": "gba", "snes": "sfc smc fig swc",
    "n64": "n64 v64 z64", "nds": "nds", "fds": "fds", "gc": "gcm iso rvz", "wii": "iso rvz wbfs",
    "xbox": "iso", "xbox360": "iso",
    "psx": "iso chd", "ps2": "iso cso chd", "psp": "iso cso chd",
    "megadrive": "md gen", "sms": "sms", "gamegear": "gg", "segacd": "chd",
    "saturn": "chd", "dreamcast": "chd", "pcecd": "chd", "pcfx": "chd",
    "3do": "chd", "a7800": "a78", "lynx": "lnx", "c64": "crt",
}
_LOCK = threading.Lock()
_current = None


class Refused(Exception):
    """Fixed public messages only. Never return exception text, paths or filenames."""


def _network():
    # Bind one connected Ethernet or Wi-Fi address, never all interfaces or VPNs.
    rows = zocko_os.nm("-t", "-f", "TYPE,STATE,DEVICE", "device", "status", wait=3)
    for row in rows.splitlines():
        device = re.fullmatch(r"(?:ethernet|wifi):connected:([a-zA-Z0-9][\w.-]{0,14})", row)
        if not device:
            continue
        text = zocko_os.nm("-t", "-e", "no", "-f", "IP4.ADDRESS", "device", "show", device[1], wait=3)
        for line in text.splitlines():
            if line.startswith("IP4.ADDRESS"):
                try:
                    address = ipaddress.IPv4Interface(line.partition(":")[2].strip())
                    if address.network.prefixlen <= 30 and any(address.network.subnet_of(n) for n in NETWORKS):
                        return address
                except ValueError:
                    pass
    raise Refused("Verbinde GALAXIO und deinen PC mit demselben privaten IPv4-Heimnetz.")


def _available():
    # The console home is a bind mount of /data/home on the ext4 partition.
    try:
        usage = os.statvfs(Path.home())
        return max(0, usage.f_bavail * usage.f_frsize - RESERVE)
    except OSError:
        return None


def _formats():
    systems = {}
    for entry in json.loads(CATALOG.read_text())["systems"]:
        key = entry["id"]
        extensions = [e for e in FORMATS.get(key, "").split() if e in entry["ext"]]
        if extensions:
            systems[key] = dict(name=entry["name"], ext=extensions)
    return systems


def _header(data, system, ext, size):
    """Check a bounded prefix. This cannot prove completeness or playability."""
    try:
        downloads.check_header(io.BytesIO(data), ext, size)
    except ValueError:
        return False
    if ext in ("nes", "gba", "n64", "v64", "z64", "md", "crt"):
        return True
    if ext in ("gb", "gbc"):
        return size >= 32768 and (sum(data[0x134:0x14e]) + 25) & 255 == 0
    if ext in ("sfc", "smc", "swc", "fig"):
        for base in (0x7fc0, 0xffc0):
            pos = base + (512 if size % 1024 == 512 else 0)
            if (size >= pos + 64 and data[pos+61] & 128 and
                    int.from_bytes(data[pos+28:pos+30], "little") ^ int.from_bytes(data[pos+30:pos+32], "little") == 65535):
                return True
        return False
    if ext == "nds":
        return len(data) >= 512 and all(
            512 <= (start := int.from_bytes(data[i:i+4], "little")) <
            start + int.from_bytes(data[i+12:i+16], "little") <= size for i in (0x20, 0x30))
    if ext in ("sms", "gg"):
        return any(data[i:i+8] == b"TMR SEGA" for i in (0x1ff0, 0x3ff0, 0x7ff0))
    if ext in ("iso", "gcm"):
        if system in ("xbox", "xbox360"):
            # Fast path for the first Xbox. Xbox 360 is checked after streaming.
            return size >= 34 * 2048 and size % 2048 == 0 and data[65536:65556] == b"MICROSOFT*XBOX*MEDIA"
        if system == "gc":
            return size >= 32768 and data[28:32] == b"\xc2\x33\x9f\x3d"
        if system == "wii":
            return size >= 32768 and data[24:28] == b"\x5d\x1c\x9e\xa3"
        return (data[32768:32775] == b"\x01CD001\x01" and
                data[32776:32808].strip().startswith(b"PSP" if system == "psp" else b"PLAYSTATION"))
    if ext == "chd":
        return size >= 124 and data.startswith(b"MComprHD") and int.from_bytes(data[12:16], "big") in (3, 4, 5)
    if ext == "a78":
        return size > 128 and data[1:10] == b"ATARI7800"
    magic = {"unif": b"UNIF", "unf": b"UNIF", "gen": b"SEGA", "fds": b"FDS\x1a",
             "lnx": b"LYNX", "rvz": b"RVZ\x01", "wbfs": b"WBFS", "cso": b"CISO"}
    return ext in magic and size >= 512 and data.startswith(magic[ext], 256 if ext == "gen" else 0)


def _store(server, stream, system, name, size):
    # All names have passed the catalogue and basename gates. Never open the
    # final name for writing. The temporary file has no directory entry.
    with zocko_os.OS_ID.open("rb") as marker:
        try:
            fcntl.flock(marker, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise Refused("Beende laufende Spiele und warte auf andere Übertragungen oder Updates.")
        with downloads.directory(LIBRARY / system) as dest:
            try:
                os.stat(name, dir_fd=dest, follow_symlinks=False)
            except FileNotFoundError:
                pass
            else:
                raise FileExistsError
            if downloads.space(dest)[0] < RESERVE + size:
                raise Refused("Nicht genug freier Platz. 1,5 GiB bleiben für GALAXIO frei.")
            tmp = os.open(".", os.O_TMPFILE | os.O_RDWR, mode=0o600, dir_fd=dest)
            with os.fdopen(tmp, "w+b") as file:
                total = 0
                while total < size:
                    length = min(size - total, MIB if total else 128 * 1024)
                    chunk = stream.read(length)
                    if len(chunk) != length:
                        raise Refused("Übertragung abgebrochen. Die Datei wurde verworfen.")
                    # Some Xbox 360 disc volumes start after a video partition.
                    # Validate their tree before publishing the temporary inode.
                    if not total and system == "xbox360" and (size < 34*2048 or size % 2048):
                        raise Refused("Ungültige Xbox-360-Abbildgröße.")
                    if not total and system != "xbox360" and not _header(chunk, system, name.rsplit(".", 1)[1].lower(), size):
                        raise Refused("Der Dateikopf passt nicht zum Spielformat.")
                    file.write(chunk)
                    total += len(chunk)
                    server.progress(total)
                    if downloads.space(dest)[0] < RESERVE + size - total:
                        raise Refused("Nicht mehr genug freier Platz auf dem Datenträger.")
                file.flush()
                if system in ("xbox", "xbox360"):
                    try:
                        xbox_disc.validate(system, file, size)
                    except ValueError as exc:
                        raise Refused(str(exc)) from None
                os.fsync(file.fileno())
                with server.lock:
                    server.check()
                    with downloads.directory(LIBRARY / system) as current:
                        if not os.path.samestat(os.fstat(dest), os.fstat(current)):
                            raise Refused("Der Zielordner wurde geändert.")
                    os.link("/proc/self/fd/" + str(file.fileno()), name, dst_dir_fd=dest, follow_symlinks=True)
                    server.count += 1
                    server.saved += size
                os.fsync(dest)


class Receiver(ThreadingHTTPServer):
    """One user-initiated LAN endpoint, one browser session and one writer."""
    allow_reuse_address = False
    timeout = .25
    request_queue_size = 6

    def __init__(self, address):
        self.network = address.network
        self.formats = _formats()
        self.lock = threading.RLock()
        self.sockets = {}
        self.code = f"{secrets.randbelow(10**8):08d}"
        self.token = self.peer = ""
        self.stopped = threading.Event()
        self.active = None
        self.saved = self.count = self.failures = self.received = self.size = 0
        self.message = ""
        now = time.monotonic()
        self.deadline, self.expires = now + LIFETIME, now + PAIR_TIME
        super().__init__((str(address.ip), 0), Handler)
        self.host = "%s:%d" % self.server_address
        self.origin = "http://" + self.host
        self.worker = threading.Thread(target=self.run, name="ZOCKO ROMs", daemon=True)

    def server_bind(self):
        socketserver.TCPServer.server_bind(self)  # Do not do reverse DNS lookups.

    def verify_request(self, sock, addr):
        client = ipaddress.IPv4Address(addr[0])
        return (client in self.network and client not in (self.network.network_address, self.network.broadcast_address)
                and (not self.peer or self.peer == addr[0]) and not self.stopped.is_set())

    def process_request(self, sock, address):
        with self.lock:
            if len(self.sockets) >= 6:
                self.shutdown_request(sock)
                return
            self.sockets[sock] = time.monotonic() + 12
        sock.settimeout(12)
        try:
            super().process_request(sock, address)
        except Exception:
            self.shutdown_request(sock)
            raise

    def shutdown_request(self, sock):
        with self.lock:
            self.sockets.pop(sock, None)
        super().shutdown_request(sock)

    def handle_error(self, request, client_address):
        pass  # No host paths, error tracebacks or client addresses in kiosk logs.

    def run(self):
        try:
            while not self.stopped.is_set():
                self.handle_request()
                with self.lock:
                    now = time.monotonic()
                    if now >= min(self.expires, self.deadline):
                        self.stop("Empfang automatisch beendet.")
                    for sock, expires in self.sockets.items():
                        if now >= expires:
                            with contextlib.suppress(OSError):
                                sock.shutdown(socket.SHUT_RDWR)
        finally:
            self.stop(self.message or "Empfang beendet.")
            self.server_close()

    def stop(self, message="Empfang beendet."):
        with self.lock:
            self.stopped.set()
            self.code = self.token = ""
            self.message = message
            for sock in self.sockets:
                with contextlib.suppress(OSError):
                    sock.shutdown(socket.SHUT_RDWR)

    def check(self):
        if self.stopped.is_set() or time.monotonic() >= min(self.expires, self.deadline):
            raise Refused("Empfang beendet.")

    def pair(self, ip, code):
        with self.lock:
            self.check()
            if self.peer:
                raise Refused("Bereits verbunden. Starte den Empfang in GALAXIO neu.")
            if not hmac.compare_digest(code, self.code.encode()):
                self.failures += 1
                if self.failures >= 5:
                    self.stop("Zu viele Fehlversuche. Bitte starte den Empfang neu.")
                raise Refused("Falscher Code.")
            self.peer, self.code = ip, ""
            self.token = secrets.token_urlsafe(32)
            self.expires = time.monotonic() + IDLE
            return dict(ok=True, token=self.token, systems=self.formats, maxFile=MAX_FILE,
                        maxFiles=MAX_FILES, available=_available())

    def authorized(self, ip, token):
        with self.lock:
            self.check()
            return self.peer == ip and self.token and hmac.compare_digest(
                ("Bearer " + self.token).encode(), token.encode())

    def progress(self, received):
        with self.lock:
            self.check()
            now = time.monotonic()
            if now - self.started > 60 and received < 65536 * (now - self.started):
                raise Refused("Verbindung zu langsam. Übertragung abgebrochen.")
            self.received = received
            self.sockets[self.active] = now + 30
            self.expires = now + IDLE

    def accept_file(self, sock, stream, system, name, size):
        if (system not in self.formats or not downloads.safe(name)
                or Path(name).suffix[1:].lower() not in self.formats[system]["ext"]):
            raise Refused("Bitte wähle das passende System und eine unterstützte Spieldatei.")
        with self.lock:
            self.check()
            if self.active is not None:
                raise Refused("Eine andere Datei wird gerade übertragen.")
            if not 0 < size <= MAX_FILE or self.saved + size > MAX_TOTAL or self.count >= MAX_FILES:
                raise Refused("Maximal 12 GiB pro Datei, 128 Dateien und 64 GiB pro Empfang.")
            self.active, self.size, self.received = sock, size, 0
            self.started = time.monotonic()
            self.message = name
            self.progress(0)
        try:
            _store(self, stream, system, name, size)
        finally:
            with self.lock:
                self.active = None
                if not self.stopped.is_set():
                    self.message = ""

    def snapshot(self):
        with self.lock:
            enabled = not self.stopped.is_set()
            return dict(ok=True, active=enabled, paired=enabled and bool(self.peer), available=_available(),
                        url=self.origin if enabled else "", code=self.code, count=self.count,
                        message=self.message, busy=enabled and self.active is not None,
                        size=self.size, received=self.received,
                        seconds=max(0, int(min(self.expires, self.deadline) - time.monotonic())))


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send_error(self, code, *args, **kwargs):
        self.reply(code, dict(ok=False, error="Anfrage nicht erlaubt."))

    def reply(self, status, data, nonce=""):
        body = data.encode() if nonce else json.dumps(data).encode()
        self.send_response_only(status)
        self.send_header("Content-Type", ("text/html" if nonce else "application/json") + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Content-Security-Policy", "default-src 'none'; base-uri 'none'; frame-ancestors 'none'; "
                         "form-action 'none'; connect-src 'self'; " +
                         (f"style-src 'nonce-{nonce}'; script-src 'nonce-{nonce}'" if nonce else ""))
        self.send_header("Connection", "close")
        self.end_headers()
        self.close_connection = True
        self.wfile.write(body)

    def one(self, field):
        values = self.headers.get_all(field, [])
        return values[0] if len(values) == 1 else ""

    def do_GET(self):
        if self.path != "/" or self.one("Host") != self.server.host:
            return self.send_error(404)
        nonce = secrets.token_urlsafe(24)
        self.reply(200, PAGE.replace("NONCE", nonce), nonce)

    def do_POST(self):
        if (self.one("Host") != self.server.host or self.one("Origin") != self.server.origin
                or self.one("X-Zocko") != "1" or "Transfer-Encoding" in self.headers
                or "Content-Encoding" in self.headers or "Expect" in self.headers
                or not re.fullmatch("[0-9]{1,11}", self.one("Content-Length"))):
            return self.send_error(403)
        length = int(self.one("Content-Length"))
        ip = self.client_address[0]
        try:
            if self.path == "/pair" and length == 8:
                return self.reply(200, self.server.pair(ip, self.rfile.read(8)))
            if not self.server.authorized(ip, self.one("Authorization")):
                return self.send_error(403)
            if self.path == "/finish" and not length:
                self.reply(200, {"ok": True})
                self.server.stop("Empfang am PC beendet.")
                return
            if self.path != "/upload" or self.one("Content-Type") != "application/octet-stream":
                return self.send_error(400)
            encoded = self.one("X-Name")
            if len(encoded) > 765 or not encoded.isascii() or re.search(r"%(?![0-9a-fA-F]{2})", encoded):
                return self.send_error(400)
            name = unquote(encoded, errors="strict")
            self.server.accept_file(self.connection, self.rfile, self.one("X-System"), name, length)
            self.reply(201, {"ok": True, "available": _available()})
        except FileExistsError:
            self.reply(409, dict(ok=False, error="Datei schon vorhanden. Es wurde nichts überschrieben."))
        except Refused as exc:
            self.reply(400, dict(ok=False, error=str(exc)))
        except (ValueError, OSError):
            self.reply(400, dict(ok=False, error="Übertragung fehlgeschlagen. Prüfe Verbindung und Speicher."))


def close():
    with _LOCK:
        if _current:
            _current.stop()
            _current.worker.join(1)


def request(data):
    global _current
    if type(data) is not dict or os.getuid() != 1000 or os.geteuid() != 1000:
        return {"ok": False}
    if data == {"action": "share-stop"}:
        close()
    elif data == {"action": "share-start", "confirm": "yes"}:
        with _LOCK:
            if not _current or _current.stopped.is_set():
                try:
                    server = Receiver(_network())
                    try:
                        server.worker.start()
                    except RuntimeError:
                        server.server_close()
                        raise
                    _current = server
                except Refused as exc:
                    return dict(ok=False, error=str(exc))
                except (OSError, RuntimeError, ValueError, subprocess.SubprocessError):
                    return dict(ok=False, error="Empfang nicht verfügbar. Prüfe die Netzwerkverbindung.")
    elif data != {"action": "share-status"}:
        return {"ok": False}
    with _LOCK:
        return _current.snapshot() if _current else dict(ok=True, active=False, count=0, message="")


# This is a separate, static origin. It contains neither kiosk code nor a
# pre-filled password, and holds the paired token in JS memory only.
PAGE = r"""<!doctype html>
<html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>GALAXIO · Spiele übertragen</title>
<style nonce="NONCE">
:root{color-scheme:dark;font:16px/1.5 system-ui,sans-serif;background:#08121f;color:#f5fbff}
*{box-sizing:border-box}body{margin:0;padding:4vh 5vw}main{max-width:640px;margin:auto}
header{display:flex;justify-content:space-between;align-items:center;margin-bottom:32px}
header b{font-size:24px;letter-spacing:3px;font-weight:900}header b::before{content:"";display:inline-block;width:14px;height:14px;border:4px solid #73e5d1;border-radius:6px;transform:rotate(12deg);margin-right:12px}
header span,small{font-size:14px;color:#acc4db}section{border:1px solid #2e435a;border-radius:22px;background:#112235;padding:clamp(18px,5vw,36px)}
h1{font-size:clamp(24px,5vw,34px);line-height:1.15;margin:0 0 12px}p{color:#c1d3e6;margin:0 0 18px}
label{display:block;font-weight:650;margin:20px 0 6px}input,button,select{font:inherit;max-width:100%;width:100%;padding:13px;border-radius:12px}
input,select{border:1px solid #57728d;background:#0b1928}
input[type=text]{font:700 26px monospace;letter-spacing:.22em;text-align:center}
button{color:#082930;background:#73e5d1;border:none;font-weight:750;margin-top:16px;cursor:pointer}
button:hover{filter:brightness(1.1)}button:disabled{opacity:.5;cursor:default}
button.alt{background:transparent;color:#c5d7e8;border:1px solid #587088}
:focus-visible{outline:3px solid #c9fcff;outline-offset:3px}
#drop{border:2px dashed #476785;border-radius:12px;padding:20px;text-align:center;cursor:pointer}
#drop.on{border-color:#73e5d1;background:#173940}#drop input{margin-top:12px;padding:6px}
progress{accent-color:#73e5d1;width:100%;margin-top:18px}#state,li{overflow-wrap:anywhere}
#state{font-weight:600;margin:12px 0 0;color:#9beadd}#state.bad,li.bad{color:#ffb7a5}
ul{padding:0;list-style:none}li{padding:8px 0;border-bottom:1px solid #344757}
footer{padding:16px 3px;color:#aabed2;font-size:14px}
</style></head>
<body><main><header><b>GALAXIO</b><span>Heimnetz</span></header>
<section><h1>Spiele übertragen</h1>
<form id="pair">
<p>Öffne in GALAXIO den Empfang und gib den Code vom Bildschirm ein.</p>
<label for="code">Einmalcode</label>
<input id="code" type="text" inputmode="numeric" pattern="[0-9]{8}" maxlength="8" autocomplete="off" placeholder="00000000" required autofocus>
<button id="connect" type="submit">Verbinden</button></form>
<div id="send" hidden>
<p>Die Spiele landen direkt auf der Datenpartition. Vorhandene Dateien bleiben erhalten.</p>
<strong id="space"></strong>
<label id="drop">Dateien hier ablegen oder auswählen
<input id="files" type="file" multiple></label>
<label for="system">Spielsystem</label><select id="system"><option value="">Bitte auswählen</option></select>
<small id="formats">Wähle Dateien für ein System. Keine ZIP-Archive oder Programme.</small>
<button id="upload" disabled>Übertragen</button>
<progress id="progress" max="100" value="0" hidden></progress>
<button id="cancel" class="alt" hidden>Übertragung abbrechen</button>
<button id="finish" class="alt">Empfang beenden</button></div>
<p role="status" id="state"></p><ul id="results" hidden></ul></section>
<footer>Nur für dein vertrautes Heimnetz. Code und Dateien werden über HTTP unverschlüsselt übertragen. Nur eigene Spielkopien verwenden. Maximal 12 GiB pro Datei, 128 Dateien und 64 GiB pro Sitzung. Lass dieses Fenster bis zum Ende geöffnet.</footer>
</main><script nonce="NONCE">
'use strict';
const el=id=>document.getElementById(id);
let token='',systems={},selected=[],maxFile=0,maxFiles=0,current=null,busy=false,cancelled=false;
function space(bytes){
 el('space').textContent=Number.isFinite(bytes)?(bytes/1073741824).toLocaleString('de-DE',{maximumFractionDigits:2})+' GiB für Spiele verfügbar · 1,5 GiB Reserve':'';
}
function status(text,bad=false){el('state').textContent=text;el('state').classList.toggle('bad',bad)}
async function post(path,body){
 const headers={'X-Zocko':'1'};
 if(token)headers.Authorization='Bearer '+token;
 const response=await fetch(path,{method:'POST',headers,body,redirect:'error',cache:'no-store',credentials:'omit'});
 return response.json();
}
el('pair').onsubmit=async event=>{
 event.preventDefault();el('connect').disabled=true;
 try{
  const result=await post('/pair',el('code').value);
  if(!result.ok){status(result.error,true);return}
  space(result.available);token=result.token;systems=result.systems;maxFile=result.maxFile;maxFiles=result.maxFiles;
  for(const [key,s] of Object.entries(systems))el('system').add(new Option(s.name,key));
  el('pair').hidden=true;el('send').hidden=false;status('Verbunden. Wähle deine Spieldateien.');
 }catch{status('Verbindung fehlgeschlagen. Prüfe den Empfang in GALAXIO.',true)}
 finally{el('code').value='';el('connect').disabled=false}
};
function supported(system){
 return selected.every(file=>system.ext.includes(file.name.split('.').pop().toLowerCase()));
}
function options(){
 const system=systems[el('system').value];
 el('formats').textContent=system?'Formate · '+system.ext.map(e=>'.'+e).join(', '):'Wähle das passende Spielsystem.';
 el('upload').disabled=busy||!selected.length||!system||!supported(system);
 if(!selected.length)return;
 if(system&&!supported(system)){status('Eine Datei passt nicht zu diesem System.',true);return}
 status(selected.length+' Datei(en) · '+(selected.reduce((sum,f)=>sum+f.size,0)/1048576).toLocaleString('de-DE',{maximumFractionDigits:1})+' MiB');
}
function choose(files){
 if(busy)return;
 el('results').replaceChildren();el('results').hidden=true;
 selected=Array.from(files);
 if(!selected.length||selected.length>maxFiles||selected.some(f=>!f.size||f.size>maxFile)){
  selected=[];options();status('Wähle 1 bis 128 Dateien mit jeweils höchstens 12 GiB.',true);return
 }
 const choices=Object.keys(systems).filter(key=>supported(systems[key]));
 if(choices.length===1)el('system').value=choices[0];
 else el('system').value='';
 options();
 if(!choices.length)status('Keine passenden Formate. Wähle nur Dateien für ein gemeinsames Spielsystem.',true);
}
el('files').onchange=()=>choose(el('files').files);el('system').onchange=options;
for(const name of ['dragenter','dragover','dragleave','drop'])el('drop').addEventListener(name,event=>{
 event.preventDefault();el('drop').classList.toggle('on',name==='dragover');
 if(name==='drop'&&!busy){el('files').files=event.dataTransfer.files;choose(event.dataTransfer.files)}
});
function upload(file,number){
 return new Promise(resolve=>{
  const xhr=current=new XMLHttpRequest();
  xhr.open('POST','/upload');
  xhr.setRequestHeader('Content-Type','application/octet-stream');
  xhr.setRequestHeader('X-Zocko','1');xhr.setRequestHeader('Authorization','Bearer '+token);
  xhr.setRequestHeader('X-System',el('system').value);xhr.setRequestHeader('X-Name',encodeURIComponent(file.name));
  xhr.responseType='json';
  xhr.upload.onprogress=e=>{
   const percent=Math.min(99,Math.floor(e.loaded*100/file.size));
   el('progress').value=percent;status(number+' / '+selected.length+' · '+file.name+' · '+percent+' %')
  };
  xhr.onload=()=>resolve(xhr.response||{error:'Keine Bestätigung erhalten.'});
  xhr.onabort=()=>resolve({error:'Abgebrochen.'});
  xhr.onerror=()=>resolve({error:'Keine Bestätigung. Prüfe Empfang, Dateiformat und freien Speicher.'});
  xhr.send(file)
 });
}
el('upload').onclick=async()=>{
 if(busy||el('upload').disabled)return;
 busy=true;cancelled=false;
 for(const id of ['system','files','finish','upload'])el(id).disabled=true;
 for(const id of ['cancel','progress','results'])el(id).hidden=false;
 el('results').replaceChildren();let saved=0;
 try{
  for(const [i,file] of selected.entries()){
   if(cancelled)break;
   el('progress').value=0;
   const result=await upload(file,i+1);
   const item=document.createElement('li');item.classList.toggle('bad',!result.ok);
   item.textContent=file.name+' · '+(result.ok?'Gespeichert':result.error);
   el('results').append(item);if(result.ok){saved++;space(result.available)}
  }
  status(saved+' von '+selected.length+' gespeichert. Lade die Bibliothek in GALAXIO neu.',saved!==selected.length)
 }catch{status('Datei konnte nicht gesendet werden.',true)}
 finally{
  current=null;busy=false;selected=[];el('files').value='';
  for(const id of ['system','files','finish'])el(id).disabled=false;
  el('cancel').hidden=el('progress').hidden=true;
 }
};
el('cancel').onclick=()=>{cancelled=true;current?.abort()};
el('finish').onclick=async()=>{
 if(busy)return;
 try{const result=await post('/finish','');if(!result.ok)throw Error();
  el('send').hidden=true;status('Empfang beendet. Du kannst das Fenster schließen.')}
 catch{status('Prüfe in GALAXIO, ob der Empfang beendet wurde.',true)}
 finally{token='';el('send').hidden=true}
};
</script></body></html>"""
