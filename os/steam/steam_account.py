"""Link a SteamID through Valve OpenID 2.0. No password, API key or session import."""
from contextlib import contextmanager
from datetime import datetime, timezone
from http.client import HTTPException, HTTPSConnection
from http.server import BaseHTTPRequestHandler, HTTPServer
import os
from pathlib import Path
import re
import secrets
import stat
import threading
import time
from urllib.parse import parse_qsl, urlencode

NS = "http://specs.openid.net/auth/2.0"
SELECT = NS + "/identifier_select"
ENDPOINT = "https://steamcommunity.com/openid/login"
SIGNED = {"op_endpoint", "claimed_id", "identity", "return_to", "response_nonce", "assoc_handle"}
FIELDS = SIGNED | {"ns", "mode", "signed", "sig"}
TTL = 300
FILE = "steam-id"
FAILED = "Steam konnte die Anmeldung nicht bestätigen. Prüfe Verbindung und Uhrzeit."
STORAGE = "Auf die lokale Steam-Verknüpfung kann nicht zugegriffen werden."


def valid_id(value):
    # Public Steam universe, individual account, desktop instance, nonzero account ID.
    return bool(re.fullmatch(r"[0-9]{17}", value)) and 76561197960265728 < int(value) <= 76561202255233023


def assertion(query, expected):
    """Only Valve identities and our exact one-time return URL are accepted."""
    pairs = parse_qsl(query, strict_parsing=True, errors="strict", max_num_fields=len(FIELDS))
    data = dict(pairs)
    if data in ({"openid.mode": "cancel"}, {"openid.ns": NS, "openid.mode": "cancel"}):
        return None
    if (set(data) != {"openid." + k for k in FIELDS}
            or any(not re.fullmatch(r"[!-~]{1,2048}", value) for value in data.values())):
        raise ValueError
    signed = data["openid.signed"].split(",")
    if (data["openid.mode"] != "id_res" or data["openid.ns"] != NS
            or data["openid.op_endpoint"] != ENDPOINT or data["openid.return_to"] != expected
            or len(signed) != len(set(signed)) or not SIGNED <= set(signed) <= FIELDS
            or data["openid.claimed_id"] != data["openid.identity"]):
        raise ValueError
    match = re.fullmatch(r"https://steamcommunity\.com/openid/id/([0-9]{17})", data["openid.identity"])
    if not match or not valid_id(match[1]):
        raise ValueError
    nonce = data["openid.response_nonce"]
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z.{0,235}", nonce):
        raise ValueError
    issued = datetime.strptime(nonce[:20], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    if abs((datetime.now(timezone.utc) - issued).total_seconds()) > TTL:
        raise ValueError
    return data, match[1], nonce


def confirmed(data):
    """Stateless direct verification. Never follow a redirect or a caller-supplied host."""
    body = urlencode({**data, "openid.mode": "check_authentication"})
    conn = HTTPSConnection("steamcommunity.com", timeout=10)
    try:
        conn.request("POST", "/openid/login", body,
                     {"Content-Type": "application/x-www-form-urlencoded", "User-Agent": "ZOCKO-OS"})
        response = conn.getresponse()
        if response.status != 200:
            return False
        raw = response.read(4097)
        if len(raw) > 4096:
            return False
        fields = {}
        for line in raw.decode("ascii").splitlines():
            key, sep, value = line.partition(":")
            if not sep or key in fields:
                return False
            fields[key] = value
        return fields.get("ns") == NS and fields.get("is_valid") == "true"
    finally:
        conn.close()


@contextmanager
def private_dir(directory, create=False):
    if create:
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        info = os.fstat(fd)
        if info.st_uid != os.geteuid() or info.st_mode & 0o022:
            raise PermissionError
        yield fd
    finally:
        os.close(fd)


def load(directory):
    with private_dir(directory) as folder:
        try:
            fd = os.open(FILE, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW, dir_fd=folder)
        except FileNotFoundError:
            return ""
        with os.fdopen(fd, "rb") as source:
            info = os.fstat(fd)
            if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid()
                    or info.st_mode & 0o077 or info.st_nlink != 1):
                raise PermissionError
            value = source.read(18).decode("ascii")
            if not valid_id(value):
                raise ValueError
            return value


def store(directory, identity):
    with private_dir(directory, create=True) as folder:
        if not identity:
            try:
                os.unlink(FILE, dir_fd=folder)
            except FileNotFoundError:
                pass
            return
        temp = ".steam-" + secrets.token_hex(16)
        fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=folder)
        try:
            with os.fdopen(fd, "wb") as target:
                target.write(identity.encode("ascii"))
                target.flush()
                os.fsync(target.fileno())
            os.replace(temp, FILE, src_dir_fd=folder, dst_dir_fd=folder)
        finally:
            try:
                os.unlink(temp, dir_fd=folder)
            except FileNotFoundError:
                pass


class Callback(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass  # The query string must never be logged.

    def setup(self):
        super().setup()
        self.connection.settimeout(3)

    def do_GET(self):
        path, _, query = self.path.partition("?")
        if (len(query) > 8192 or self.headers.get_all("Host") != [self.server.host]
                or path != self.server.path or self.headers.get("Sec-Fetch-Mode", "navigate") != "navigate"
                or self.headers.get("Sec-Fetch-Dest", "document") != "document"):
            return self.send_error(404)
        ok = self.server.account.finish(self.server, query)
        title = "Steam verknüpft" if ok else "Anmeldung nicht abgeschlossen"
        detail = "Die Steam-ID ist auf diesem Gerät gespeichert." if ok else "Versuche es bei Bedarf erneut."
        # Remove the one-time assertion from the visible URL and the current history entry.
        nonce = secrets.token_urlsafe(20)
        page = f"""<!doctype html><html lang="de"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>GALAXIO OS · Steam</title>
<script nonce="{nonce}">history.replaceState(null, "", "/steam")</script>
<style>body{{margin:12vh 9vw;background:#091322;color:#eef6ff;font:clamp(18px,2.1vw,38px) system-ui}}
b,strong{{color:#4cfada}}h1{{font-size:1.75em}}</style>
<body><b>GALAXIO OS · STEAM</b><h1>{title}</h1><p>{detail}</p>
<p>Wähle jetzt <strong>„Zurück zu GALAXIO OS“</strong>.</p></body></html>""".encode()
        self.send_response(200 if ok else 400)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", f"default-src 'none'; script-src 'nonce-{nonce}'; "
                         "style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'")
        self.send_header("Content-Length", str(len(page)))
        self.end_headers()
        self.wfile.write(page)


class SteamAccount:
    """A local display preference, never an authorization token or proof of ownership."""
    def __init__(self, directory, launch):
        self.directory = Path(directory)
        self.launch = launch
        self.lock = threading.Lock()
        self.pending = None
        self.nonces = {}
        self.next_start = 0
        self.identity = self.error = ""
        try:
            self.identity = load(self.directory)
        except FileNotFoundError:
            pass
        except (OSError, ValueError):
            self.error = STORAGE

    def close(self):
        with self.lock:
            self.pending = None

    def expire(self):
        if self.pending and time.monotonic() >= self.pending.deadline:
            self.pending = None
            self.error = "Zeit abgelaufen. Starte die Steam-Anmeldung erneut."

    def status(self, error=""):
        error = error or self.error
        if error:
            return {"ok": False, "state": "error", "steamId": self.identity, "error": error}
        state = "waiting" if self.pending else "linked" if self.identity else "unlinked"
        return {"ok": True, "state": state, "steamId": self.identity}

    def request(self, data):
        with self.lock:
            self.expire()
            if (not isinstance(data, dict) or set(data) != {"action"}
                    or data["action"] not in ("status", "begin", "unlink", "cancel")):
                return self.status("Unbekannte Kontoaktion.")
            if data["action"] in ("unlink", "cancel"):
                self.pending = None
                self.error = ""
                if data["action"] == "unlink":
                    try:
                        store(self.directory, "")
                        self.identity = ""
                    except OSError:
                        self.error = STORAGE
            elif data["action"] == "begin" and not self.pending and not self.identity:
                if time.monotonic() < self.next_start:
                    return self.status("Bitte kurz warten.")
                self.next_start = time.monotonic() + 1
                self.error = ""
                try:
                    self.begin()
                except (OSError, RuntimeError, ValueError):
                    self.pending = None
                    self.error = "Das Steam-Fenster konnte nicht geöffnet werden."
            return self.status()

    def begin(self):
        # The main launcher's privileged URL is never shared with an external site.
        server = HTTPServer(("127.0.0.1", 0), Callback)
        try:
            server.account = self
            server.timeout = 0.25
            server.deadline = time.monotonic() + TTL
            server.host = f"127.0.0.1:{server.server_port}"
            server.path = "/steam/" + secrets.token_urlsafe(32)
            realm = "http://" + server.host + "/"
            server.url = "http://" + server.host + server.path
            params = {"openid.ns": NS, "openid.mode": "checkid_setup", "openid.realm": realm,
                      "openid.return_to": server.url, "openid.claimed_id": SELECT, "openid.identity": SELECT}
            self.pending = server
            self.launch(ENDPOINT + "?" + urlencode(params))
            threading.Thread(target=self.listen, args=(server,), daemon=True).start()
        except Exception:
            server.server_close()
            raise

    def listen(self, server):
        # One request at a time. Only one submission can reach Valve for this attempt.
        with server:
            while True:
                with self.lock:
                    self.expire()
                    if self.pending is not server:
                        return
                server.handle_request()

    def finish(self, server, query):
        with self.lock:
            self.expire()
            if self.pending is not server:
                return False
            try:
                # Steam can refuse or cancel without issuing a positive assertion.
                result = assertion(query, server.url)
                if result is None:
                    self.pending = None
                    self.error = "Du hast die Anmeldung bei Steam abgebrochen."
                    return False
                data, identity, nonce = result
                if nonce in self.nonces:
                    raise ValueError
            except ValueError:
                self.pending = None
                self.error = FAILED
                return False
        try:
            verified = confirmed(data)
        except (OSError, HTTPException, ValueError):
            verified = False
        # A concurrent cancel/unlink/timeout must win even if Valve replies late.
        with self.lock:
            self.expire()
            if self.pending is not server:
                return False
            self.pending = None
            if not verified:
                self.error = FAILED
                return False
            now = time.monotonic()
            self.nonces = {key: expiry for key, expiry in self.nonces.items() if expiry > now}
            self.nonces[nonce] = now + TTL * 2
            try:
                store(self.directory, identity)
            except OSError:
                self.error = STORAGE
                return False
            self.identity = identity
            return True
