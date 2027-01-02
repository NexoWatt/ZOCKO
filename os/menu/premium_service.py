"""Unprivileged ZOCKO Premium test checkout. Signed test purchases and separate local development sessions.

The kiosk receives a PNG, never a checkout URL, device identifier or receipt.
Only checkout and claim contact the configured test service. The explicit
backup is a portable signed receipt, not a hardware-bound entitlement.
"""
import base64
import contextlib
import fcntl
import hashlib
import http.client
import threading
import json
import os
from pathlib import Path
import re
import secrets
import stat
import subprocess
import tempfile


HOME = Path.home()
CONFIG = Path("/etc/zocko-store.json")
STATE = "premium.json"
BACKUP = "ZOCKO-Premium.json"
QR = "/usr/bin/qrencode"
OPENSSL = "/usr/bin/openssl"
USER = 1000
CONFIG_OWNER = 0
LIMIT = 8192
ACTIONS = ("premium-status", "premium-checkout", "premium-claim",
           "premium-cancel", "premium-restore", "premium-export")


class _Error(Exception):
    """Only fixed local messages are suitable for display."""


def _unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError
    return obj


def _object(raw):
    if len(raw) > LIMIT:
        raise ValueError
    obj = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique)
    if type(obj) is not dict:
        raise ValueError
    return obj


@contextlib.contextmanager
def _folder(*parts, create=False):
    """Pin each directory before descending, including the Downloads path."""
    flags = os.O_DIRECTORY | os.O_RDONLY | os.O_NOFOLLOW
    with contextlib.ExitStack() as stack:
        fd = os.open(HOME, flags)
        stack.callback(os.close, fd)
        for name in parts:
            if create:
                with contextlib.suppress(FileExistsError):
                    os.mkdir(name, 0o700, dir_fd=fd)
            fd = os.open(name, flags, dir_fd=fd)
            stack.callback(os.close, fd)
        yield fd


def _read(name, folder=None):
    fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=folder)
    with os.fdopen(fd, "rb") as src:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise ValueError
        if folder is None:
            if info.st_uid != CONFIG_OWNER or info.st_mode & 0o022:
                raise ValueError
        elif name == STATE and (info.st_uid != USER or info.st_mode & 0o077):
            raise ValueError
        return _object(src.read(LIMIT + 1))


def _write(folder, name, obj):
    raw = json.dumps(obj, separators=(",", ":")).encode("ascii")
    if len(raw) > LIMIT:
        raise ValueError
    temp = ".premium-" + secrets.token_hex(16)
    fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=folder)
    try:
        with os.fdopen(fd, "wb") as out:
            out.write(raw)
            out.flush()
            os.fsync(fd)
        if name == BACKUP:
            # Never replace an unrelated file in the user's Downloads.
            try:
                os.link(temp, name, src_dir_fd=folder, dst_dir_fd=folder)
            except FileExistsError:
                if _read(name, folder) != obj:
                    raise _Error("Bitte die vorhandene ZOCKO-Premium.json zuerst sichern und verschieben.")
        else:
            os.replace(temp, name, src_dir_fd=folder, dst_dir_fd=folder)
    finally:
        with contextlib.suppress(FileNotFoundError):
            os.unlink(temp, dir_fd=folder)
    os.fsync(folder)


def _config():
    config = _read(CONFIG)
    if set(config) != {"origin", "publicKey"}:
        raise ValueError
    origin, key = config["origin"], config["publicKey"]
    # No credentials, paths, redirects or user-provided network targets.
    host = re.fullmatch(r"https://((?:[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?\.)+"
                        r"[a-zA-Z]{2,63}(?::([1-9][0-9]{0,4}))?)/?", origin)
    if not host or len(host[1]) > 259 or int(host[2] or 443) > 65535:
        raise ValueError
    # Ed25519 SubjectPublicKeyInfo contains this DER prefix and a 32-byte key.
    pem = re.fullmatch(r"-----BEGIN PUBLIC KEY-----\r?\n([A-Za-z0-9+/]{59}=)"
                       r"\r?\n-----END PUBLIC KEY-----(?:\r?\n)?", key)
    if not pem:
        raise ValueError
    der = base64.b64decode(pem[1], validate=True)
    if not der.startswith(bytes.fromhex("302a300506032b6570032100")) or base64.b64encode(der).decode() != pem[1]:
        raise ValueError
    return host[1], key.encode("ascii")


def _post(host, path, body):
    # HTTPSConnection uses system certificate and hostname verification and
    # never follows redirects. No browser cookies or identifiers are sent.
    conn = http.client.HTTPSConnection(host, timeout=8)
    try:
        conn.request("POST", path, json.dumps(body).encode("ascii"),
                     {"Content-Type": "application/json", "Accept": "application/json"})
        response = conn.getresponse()
        if (response.status == 410 and path == "/v1/claim"
                and _object(response.read(LIMIT + 1)) == {"error": "expired"}):
            return None
        if response.status != 200:
            raise _Error("Der Testshop ist gerade nicht verfügbar. Bitte später erneut versuchen.")
        return _object(response.read(LIMIT + 1))
    except (OSError, http.client.HTTPException):
        raise _Error("Der Testshop ist nicht erreichbar. Bitte die Verbindung prüfen.")
    finally:
        conn.close()


def _checkout_url(pending):
    if type(pending) is not dict or set(pending) != {"url", "session"}:
        raise ValueError
    session, url = pending["session"], pending["url"]
    if not re.fullmatch(r"cs_test_[a-zA-Z0-9]{12,192}", session):
        raise ValueError
    if (not re.fullmatch(r"https://checkout\.stripe\.com/c/pay/" + session + r"(?:[?#][!-~]*)?", url)
            or len(url) > 2048 or "\\" in url):
        raise ValueError
    return url


def _qr(url):
    try:
        png = subprocess.run([QR, "-8", "-t", "PNG", "-s", "5", "-m", "4", "-o", "-"],
                             input=url.encode("ascii"), stdout=subprocess.PIPE,
                             stderr=subprocess.DEVNULL, check=True, timeout=4).stdout
    except (OSError, subprocess.SubprocessError):
        raise _Error("Der QR-Code konnte nicht erstellt werden.")
    if not png.startswith(b"\x89PNG\r\n\x1a\n") or len(png) > 65536:
        raise ValueError
    return base64.b64encode(png).decode("ascii")


def _decode(text):
    if not re.fullmatch(r"[A-Za-z0-9_-]+", text):
        raise ValueError
    raw = base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))
    if base64.urlsafe_b64encode(raw).rstrip(b"=") != text.encode("ascii"):
        raise ValueError
    return raw


def _verify(key, raw, signature):
    if not 0 < len(raw) <= 4096 or len(signature) != 64:
        raise ValueError
    # Ed25519 one-shot verification needs a seekable input of known size.
    # Anonymous temporary files also keep receipt data out of process arguments.
    with contextlib.ExitStack() as stack:
        fds = []
        for content in (key, raw, signature):
            stream = stack.enter_context(tempfile.TemporaryFile(dir="/tmp"))
            stream.write(content)
            stream.seek(0)
            fds.append(stream.fileno())
        pub, payload, sig = (f"/proc/self/fd/{fd}" for fd in fds)
        result = subprocess.run([OPENSSL, "pkeyutl", "-verify", "-pubin", "-rawin",
                                 "-inkey", pub, "-in", payload, "-sigfile", sig],
                                pass_fds=fds, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, timeout=4)
        if result.returncode:
            raise ValueError


def _pack(obj):
    if (type(obj) is not dict or set(obj) != {"version", "themes"}
            or type(obj["version"]) is not int or obj["version"] != 1
            or type(obj["themes"]) is not list or len(obj["themes"]) != 3):
        raise ValueError
    for theme in obj["themes"]:
        if (type(theme) is not dict or set(theme) != {"name", "accent", "glow", "base", "pattern"}
                or not re.fullmatch(r"[A-Za-z0-9 -]{1,28}", theme["name"]) or not theme["name"].strip()
                or theme["pattern"] not in ("orbit", "grid", "wave")
                or not all(re.fullmatch(r"#[a-fA-F0-9]{6}", theme[k]) for k in ("accent", "glow", "base"))):
            raise ValueError
    return obj


def _receipt(receipt, key, expected=None):
    if type(receipt) is not dict or set(receipt) != {"payload", "signature"}:
        raise ValueError
    raw = _decode(receipt["payload"])
    _verify(key, raw, _decode(receipt["signature"]))
    data = _object(raw)
    if (set(data) != {"sku", "amount", "currency", "device", "mode", "pack"}
            or data["sku"] != "zocko-premium-v1" or data["mode"] != "test"
            or type(data["amount"]) is not int or data["amount"] != 1999 or data["currency"] != "eur"
            or not re.fullmatch(r"[a-f0-9]{64}", data["device"])
            or expected is not None and data["device"] != expected):
        raise ValueError
    return data["device"], _pack(data["pack"])


def _request(action, folder, host, key):
    reply = dict(ok=True, enabled=True, active=False, pending=False)
    try:
        state = _read(STATE, folder)
    except FileNotFoundError:
        state = {}
    else:
        if (set(state) not in ({"device"}, {"device", "receipt"}, {"device", "pending"})
                or not re.fullmatch(r"[a-f0-9]{64}", state["device"])):
            raise ValueError
    device = state.get("device")
    if "receipt" in state:
        _, pack = _receipt(state["receipt"], key, device)
        if action == "premium-export":
            with _folder("ZOCKO", "Downloads", create=True) as downloads:
                _write(downloads, BACKUP, state["receipt"])
        return {**reply, "active": True, "pack": pack}
    if action == "premium-export":
        raise _Error("Es gibt noch keinen Premium-Beleg zum Sichern.")
    if action == "premium-restore":
        if "pending" in state:
            raise _Error("Bitte den offenen Testkauf zuerst abschließen oder abbrechen.")
        try:
            with _folder("ZOCKO", "Downloads") as downloads:
                receipt = _read(BACKUP, downloads)
        except FileNotFoundError:
            raise _Error("ZOCKO-Premium.json fehlt im Ordner ZOCKO/Downloads.")
        device, pack = _receipt(receipt, key)
        _write(folder, STATE, dict(device=device, receipt=receipt))
        return {**reply, "active": True, "pack": pack}
    if action == "premium-cancel":
        if "pending" in state:
            _write(folder, STATE, dict(device=device))
        return reply
    if "pending" not in state:
        if action != "premium-checkout":
            return reply
        if not device:
            device = secrets.token_hex(32)
            _write(folder, STATE, dict(device=device))
        pending = _post(host, "/v1/checkout", dict(device=device))
        url = _checkout_url(pending)
        _write(folder, STATE, dict(device=device, pending=pending))
    else:
        pending = state["pending"]
        url = _checkout_url(pending)
        if action == "premium-claim":
            receipt = _post(host, "/v1/claim", dict(device=device, session=pending["session"]))
            if receipt is None:
                _write(folder, STATE, dict(device=device))
                return {**reply, "expired": True}
            if set(receipt) != {"pending"} or receipt["pending"] is not True:
                _, pack = _receipt(receipt, key, device)
                _write(folder, STATE, dict(device=device, receipt=receipt))
                return {**reply, "active": True, "pack": pack}
    return {**reply, "pending": True, "qr": _qr(url)}


# Only for unconfigured preview builds. No master key or purchase receipt.
# The token never goes to the store. A launcher restart drops the grant.
DEV_CHECK = "e8c921d5ecfe6900ff7b1997bb1bafd35d94327f4a4826a3dfd053feff649719"
DEV_LOCK = threading.Lock()
_developer = False


def _usb_preview():
    """Only on explicit request. The signed, version-scoped invitation stays on USB."""
    import slots
    import studio_games
    # Neither a game package nor the menu supplies the path, key or requested rights.
    try:
        with studio_games.directory() as folder:
            name = "ZOCKO-Entwicklertest.zpass"
            try:
                fd = os.open(name, studio_games.downloads.READ, dir_fd=folder)
            except FileNotFoundError as error:
                raise _Error("Testpass fehlt. Lege ZOCKO-Entwicklertest.zpass in ROMs/ZOCKO-Spiele ab.") from error
            with os.fdopen(fd, "rb") as file:
                info = os.fstat(file.fileno())
                if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                        or info.st_dev != os.fstat(folder).st_dev or info.st_size not in (416, 544)):
                    raise ValueError
                raw = file.read(545)
                if len(raw) != info.st_size:
                    raise ValueError
    except (OSError, RuntimeError) as error:
        raise _Error("Spielestick oder Spieleordner nicht lesbar. Unter USB-Spielespeicher den Stick verbinden und ROMs/ZOCKO-Spiele prüfen.") from error
    except ValueError as error:
        raise _Error("Testpass unvollständig oder ungültig. Bitte die Originaldatei erneut kopieren.") from error
    try:
        if not studio_games.trusted_key():
            raise _Error("Der öffentliche Spieleschlüssel fehlt in dieser GALAXIO-Version.")
        # Distinct signed domain and fresh random serial for each test invitation.
        message = b"ZOCKO development preview v1\x00" + slots.VERSION.encode("ascii") + b"\x00" + raw[:32]
        with tempfile.TemporaryDirectory() as work:
            signature = Path(work) / "preview.sig"
            signature.write_bytes(raw[32:])
            result = subprocess.run([OPENSSL, "dgst", "-sha256", "-verify", str(studio_games.PUBLIC),
                                     "-signature", str(signature)], input=message, capture_output=True, timeout=8)
        if result.returncode:
            raise _Error("Testpass gefunden. Die Signatur passt nicht zu GALAXIO " + slots.VERSION + ".")
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
        raise _Error("Testpass gefunden. Die Signaturprüfung konnte nicht abgeschlossen werden.") from error


def _preview(data):
    global _developer
    action = data["action"]
    with DEV_LOCK:
        if action == "premium-developer":
            raw = data["code"]
            if (not isinstance(raw, str) or not re.fullmatch("[0-9]{24}", raw)
                    or not secrets.compare_digest(
                        hashlib.sha256(("zocko-sandbox-v1/" + raw).encode("ascii")).hexdigest(), DEV_CHECK)):
                raise _Error("Dieser Testcode ist ungültig.")
            _developer = True
        elif action == "premium-usb-test":
            _usb_preview()
            _developer = True
        elif action == "premium-stop-test":
            _developer = False
        elif action != "premium-status":
            raise _Error("Der Premium-Test ist auf diesem Gerät nicht eingerichtet.")
        result = dict(ok=True, enabled=False, active=_developer, pending=False)
        if _developer:
            result.update(developer=True, pack=_pack({"version": 1, "themes": [
                dict(name="Polarlicht", pattern="orbit", base="#111435", glow="#6851ce", accent="#95f2ff"),
                dict(name="Nachtfahrt", pattern="grid", base="#051d28", glow="#008f93", accent="#78ffcf"),
                dict(name="Abendrot", pattern="wave", base="#27132d", glow="#c44a6b", accent="#ffcf91")
            ]}))
        return result


def handle(data):
    if (os.getuid() != USER or os.geteuid() != USER or type(data) is not dict
            or not ((set(data) == {"action"} and data["action"] in (*ACTIONS, "premium-stop-test", "premium-usb-test"))
                    or (set(data) == {"action","code"} and data["action"] == "premium-developer"))):
        return {"ok": False, "error": "Ungültige Premium-Anfrage."}
    try:
        try:
            host, key = _config()
        except FileNotFoundError:
            return _preview(data)
        if data["action"] not in ACTIONS:
            raise _Error("Der Entwicklertest ist im eingerichteten Store deaktiviert.")
        with _folder(".config", "zocko", create=True) as folder:
            fcntl.flock(folder, fcntl.LOCK_EX)
            return _request(data["action"], folder, host, key)
    except _Error as exc:
        return {"ok": False, "error": str(exc)}
    except (ValueError, TypeError, RecursionError, OSError, subprocess.SubprocessError):
        return {"ok": False, "error": "Premium-Daten konnten nicht geprüft oder gespeichert werden."}


def player_pass(data):
    """Render a fixed-format, non-authenticating profile postcard offline."""
    if (type(data) is not dict or set(data) != {"code"} or not isinstance(data["code"], str)
            or not re.fullmatch(r"[A-Z0-9 ]{1,14}-1[0-9]{9}", data["code"])):
        return {"ok": False}
    try:
        return {"ok": True, "qr": _qr(data["code"])}
    except (_Error, ValueError):
        return {"ok": False}
