"""Resolve one public PSN Online ID on request. No PIN, console address or login."""
import base64
import http.client
import json
import re
import ssl
import subprocess
import sys
from urllib.parse import urlencode


HOST = "psn.flipscreen.games"
AGENT = "ZOCKO/1.0 (+https://github.com/NexoWatt/ZOCKO)"
LIMIT = 4096
NAME = re.compile(r"[A-Za-z][A-Za-z0-9_-]{2,15}")
ERRORS = {
    "missing": "PSN-Profil nicht gefunden. Prüfe deinen Namen und die Sichtbarkeit in der PSN-Suche.",
    "denied": "FlipScreen hat die Anfrage abgelehnt. Versuche es später oder wähle „Manuelle Konto-ID“.",
    "busy": "Zu viele Anfragen an die PSN-Suche. Bitte warte einige Minuten.",
    "unavailable": "PSN-Suche nicht erreichbar. Prüfe dein Internet oder wähle „Manuelle Konto-ID“.",
    "invalid": "Die PSN-Suche hat keine passende Konto-ID geliefert. Bitte versuche es später erneut.",
}


def account_id(value: str) -> str:
    """Validate the canonical Base64 spelling of a nonzero 64-bit account ID."""
    if type(value) is str and len(value) == 12:
        try:
            data = base64.b64decode(value, validate=True)
            if len(data) == 8 and any(data) and base64.b64encode(data).decode("ascii") == value:
                return value
        except ValueError:
            pass
    raise ValueError("Die Konto-ID muss aus 12 Base64-Zeichen mit einem = am Ende bestehen.")


def _request(name):
    # One verified TLS connection. No redirects, retries, cookies or proxy credentials.
    connection = http.client.HTTPSConnection(HOST, timeout=5, context=ssl.create_default_context())
    try:
        connection.request("GET", "/search.php?" + urlencode({"username": name}),
                           headers={"Accept": "application/json", "Cache-Control": "no-store",
                                    "User-Agent": AGENT})
        with connection.getresponse() as response:
            if response.status in (400, 404):
                return "missing"
            if response.status == 403:
                return "denied"
            if response.status == 429:
                return "busy"
            if response.status != 200:
                return "unavailable"
            # PHP can return JSON with a default text MIME type. All responses
            # still have to pass the same strict JSON and account checks below.
            if (response.headers.get_content_type() not in ("application/json", "text/plain", "text/html")
                    or response.getheader("Content-Encoding", "identity").lower() != "identity"):
                return "invalid"
            body = response.read(LIMIT + 1)
            if len(body) > LIMIT:
                return "invalid"
    finally:
        connection.close()

    profile = json.loads(body.decode("utf-8"))
    if not isinstance(profile, dict):
        return "invalid"
    if profile.get("error"):
        return "missing"
    found = profile.get("online_id")
    if type(found) is not str or not found.isascii() or found.lower() != name.lower():
        return "invalid"
    encoded = account_id(profile.get("encoded_id"))
    if "user_id" in profile:
        number = int.from_bytes(base64.b64decode(encoded), "little")
        if str(number) != str(profile["user_id"]):
            return "invalid"
    return encoded


def _worker(raw):
    if not NAME.fullmatch(raw):
        return "invalid"
    try:
        return _request(raw)
    except (OSError, http.client.HTTPException):
        return "unavailable"
    except (ValueError, RecursionError):
        return "invalid"


def lookup(name: str) -> str:
    """Bound even DNS and trickle responses. Keep names out of process arguments."""
    if type(name) is not str or not NAME.fullmatch(name):
        raise ValueError("Prüfe den PSN-Namen. Er beginnt mit einem Buchstaben und hat 3 bis 16 Zeichen.")
    try:
        child = subprocess.run([sys.executable, "-I", "-B", __file__], input=name.encode("ascii"),
                               stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env={"LC_ALL": "C.UTF-8"},
                               timeout=8, check=True)
        result = child.stdout.decode("ascii")
    except (OSError, subprocess.SubprocessError, UnicodeError):
        raise ValueError(ERRORS["unavailable"]) from None
    if result in ERRORS:
        raise ValueError(ERRORS[result])
    return account_id(result)


if __name__ == "__main__":
    sys.stdout.write(_worker(sys.stdin.buffer.read(17).decode("ascii", "replace")))
