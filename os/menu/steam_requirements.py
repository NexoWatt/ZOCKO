"""Small opt-in hardware database. Only a numeric app ID is sent to Valve."""
import datetime
import http.client
import json
import os
from pathlib import Path
import re
import stat
import tempfile
import threading
import time
import urllib.request
from html.parser import HTMLParser

# MiB RAM and decimal MB of storage on the Steam pages on 2026-12-28.
MINIMUM = json.loads(Path(__file__).with_name("steam_minimum.json").read_text())
CACHE = Path.home() / ".local/share/zocko/compatibility"
STORE = "https://store.steampowered.com/"
_lock = threading.Lock()
_next = 0.0


def valid(value):
    return isinstance(value, str) and re.fullmatch(r"[1-9][0-9]{0,9}", value) and int(value) < 0xffffffff


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kw):
        return None


def fetch(endpoint):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect)
    request = urllib.request.Request(STORE + endpoint, headers={"User-Agent": "ZOCKO/1.0", "Accept": "application/json"})
    with opener.open(request, timeout=7) as response:
        data = response.read(2_000_001)
        if len(data) > 2_000_000 or response.status != 200:
            raise ValueError
        return json.loads(data)


class Requirements(HTMLParser):
    def __init__(self):
        super().__init__()
        self.lines = []
        self.line = []

    def handle_data(self, data):
        self.line.append(data)

    def start_line(self, tag):
        if tag in ("li", "br", "p", "div", "end"):
            self.lines.append(" ".join(" ".join(self.line).split()))
            self.line.clear()

    def handle_starttag(self, tag, attrs):
        self.start_line(tag)

    def handle_endtag(self, tag):
        self.start_line(tag)

    def minimum(self, raw):
        if not isinstance(raw, str):
            return {}
        self.feed(raw[:16000])
        self.close()
        self.start_line("end")
        fields = {}
        for line in self.lines:
            key, _, value = line.partition(":")
            if not value.strip():
                continue
            key = key.strip().lower()
            value = "".join(c for c in value.strip() if c.isprintable())[:165]
            if key in ("processor", "graphics", "os", "directx"):
                fields[key] = value
            elif key in ("memory", "ram", "storage", "hard drive", "hard disk space"):
                match = re.match(r"(\d{1,6}(?:[.,]\d{1,2})?)\s*(MB|GB|MiB|GiB)\b", value, re.I)
                if not match:
                    continue
                count = float(match[1].replace(",", "."))
                unit = match[2].lower()
                if key in ("memory", "ram"):
                    fields["ramMiB"] = round(count * (1024 if unit.startswith("g") else 1))
                else:
                    size = round(count * {"mb": 10**6, "gb": 10**9, "mib": 2**20, "gib": 2**30}[unit])
                    fields.update(storageMiB=(size + 2**20 - 1) // 2**20, storageMB=(size + 999999) // 10**6)
        return fields


def lookup(key):
    result = fetch("api/appdetails?appids=" + key + "&l=english")[key]
    game = result["data"]
    if result["success"] is not True or game["steam_appid"] != int(key) or game["type"] != "game":
        raise ValueError
    linux = game.get("platforms", {}).get("linux") is True
    minimum = {}
    source = "—"
    for field, name in (("linux_requirements", "Linux"), ("pc_requirements", "Windows")):
        req = game.get(field)
        if (linux or name != "Linux") and isinstance(req, dict):
            minimum = Requirements().minimum(req.get("minimum"))
            if minimum:
                source = name
                break
    deck = None
    try:
        report = fetch("saleaction/ajaxgetdeckappcompatibilityreport?nAppID=" + key)
        details = report["results"]
        cat = details["resolved_category"]
        if (report["success"] == 1 and type(cat) is int and 0 <= cat <= 3
                and str(details.get("appid", key)) == key):
            deck = cat
    except (OSError, http.client.HTTPException, ValueError, KeyError, TypeError, AttributeError, RecursionError):
        pass
    return dict(minimum, id=key, name="".join(c for c in game["name"] if c.isprintable())[:96],
                free=game.get("is_free") is True, linux=linux, source=source, date=datetime.date.today().isoformat(), deck=deck)


def read(key):
    if not valid(key):
        return None
    path = CACHE / (key + ".json")
    try:
        if path.resolve() != path or not stat.S_ISREG(path.lstat().st_mode):
            return None
        with path.open("rb") as file:
            item = json.loads(file.read(8192))
        if (type(item) is dict and item.get("id") == key
                and all(type(v) in (str, bool, int, type(None)) for v in item.values())):
            item["current"]=item.get("date")==datetime.date.today().isoformat()
            return item
    except (OSError, ValueError, RecursionError, RuntimeError):
        pass
    return None


def inventory(keys):
    return {key: info for key in sorted(keys)[:2048] if (info := read(key))}


def store(item):
    if CACHE.resolve() != CACHE or not valid(item["id"]):
        raise ValueError
    CACHE.mkdir(mode=0o700, parents=True, exist_ok=True)
    target = CACHE / (item["id"] + ".json")
    if not target.exists() and sum(1 for _ in CACHE.glob("*.json")) >= 4096:
        raise ValueError
    with tempfile.NamedTemporaryFile(dir=CACHE, delete=False) as file:
        path = Path(file.name)
        try:
            file.write(json.dumps(item, ensure_ascii=False).encode())
            file.flush()
            os.replace(path, target)
        finally:
            path.unlink(missing_ok=True)


def request(data):
    global _next
    key = data.get("id")
    if not valid(key):
        return dict(ok=False, error="Gib die Zahlenfolge aus der Steam-Adresse ein.")
    cached = read(key)
    if data == dict(action="requirements-status", id=key):
        return dict(ok=True, item=cached)
    if data != dict(action="requirements-refresh", id=key, confirm="yes"):
        return dict(ok=False)
    if not _lock.acquire(blocking=False):
        return dict(ok=False, error="Eine Abfrage läuft bereits.")
    try:
        if time.monotonic() < _next:
            return dict(ok=False, error="Bitte warte einen Moment bis zur nächsten Anfrage.")
        _next = time.monotonic() + 2
        item = lookup(key)
        store(item)
        item["current"]=True
        return dict(ok=True, item=item)
    except (OSError, http.client.HTTPException, ValueError, KeyError, TypeError, AttributeError, RuntimeError, EOFError):
        return dict(ok=False, error="Steam liefert gerade keine nutzbaren Daten für dieses Spiel. Prüfe App-ID und Internetzugang.", item=cached)
    finally:
        _lock.release()
