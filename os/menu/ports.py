"""Read-only PortMaster index. A catalogue entry can never define a launch command.

Builds optionally ship the factual subset of an independently pinned ports.json.
Only native_games owns executable recipes. The index is usable without a network
after a successful download or when the build contains the bundled subset.
"""
import hashlib
import http.client
import json
import os
from pathlib import Path
import stat
import sys
import tempfile
import threading
import unicodedata
import urllib.request

RELEASE = "2026-12-19_2234"
URL = f"https://github.com/PortsMaster/PortMaster-New/releases/download/{RELEASE}/ports.json"
SIZE = 2665369
SHA256 = "22ee8347c8272a2c62bbc3b00bf7a5d6a87bc1b0817b324b5dd21554e75fa864"
BUNDLE = Path(__file__).with_name("portmaster.json")
CACHE = Path.home() / ".cache/zocko" / f"ports-{RELEASE}.json"
PAGE = 8
MODES = ("all", "supported", "installed", "complete", "data", "arch")
# Repository license at PortsMaster/PortMaster-New, 2026-12-19_2234.
NOTICE = """MIT License

Copyright (c) 2021 christianhaitian

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
"""
_LOCK = threading.Lock()
_catalogue = None
_loading = False
_message = ""
_ERRORS = (ValueError, OSError, http.client.HTTPException, RecursionError)


def _clean(value, limit=120):
    if not isinstance(value, str):
        return ""
    return " ".join("".join(c for c in value[:limit] if c.isprintable()).split())


def _labels(value):
    if isinstance(value, str):
        value = [value]
    if isinstance(value, dict):
        value = list(value)
    if not isinstance(value, list):
        return []
    return [label for item in value[:12] if (label := _clean(item, 40))]


def _facts(raw, bundled=False):
    if not bundled and (len(raw) != SIZE or hashlib.sha256(raw).hexdigest() != SHA256):
        raise ValueError("invalid index checksum")
    doc = json.loads(raw.decode("utf-8"))
    if not isinstance(doc, dict) or (bundled and doc.get("release") != RELEASE):
        raise ValueError("unexpected index version")
    records = doc.get("ports")
    if type(records) is not dict or not 1 <= len(records) <= 8192:
        raise ValueError("unexpected catalogue")
    # Keep one result per source entry, even without an architecture or title.
    # No URLs, descriptions, install text, scripts or images enter the bundle.
    result = {}
    for key, record in records.items():
        if not isinstance(record, dict) or not key or len(key) > 200:
            raise ValueError("unexpected record")
        attr = record.get("attr")
        if not isinstance(attr, dict):
            attr = {}
        source = record.get("source")
        size = source.get("size") if isinstance(source, dict) else None
        result[key] = {
            "attr": {
                "title": _clean(attr.get("title"), 180) or _clean(key.removesuffix(".zip")),
                "genres": _labels(attr.get("genres")), "arch": _labels(attr.get("arch")),
                "reqs": _labels(attr.get("reqs")), "runtime": _labels(attr.get("runtime")),
                "rtr": attr.get("rtr") if type(attr.get("rtr")) is bool else None,
                "exp": attr.get("exp") is True,
            },
            "source": {"size": size if type(size) is int and 0 < size < 2**40 else None},
        }
    return result


def _download():
    with urllib.request.urlopen(URL, timeout=20) as response:
        raw = response.read(SIZE + 1)
    return raw, _facts(raw)


def bundle(folder):
    """Best effort, so a transient PortMaster outage cannot block an OS build."""
    try:
        _, records = _download()
    except _ERRORS:
        print("PortMaster snapshot unavailable, using on-device retrieval.")
        return
    content = {"release": RELEASE, "license": NOTICE, "ports": records}
    blob = json.dumps(content, separators=(",", ":"), ensure_ascii=False).encode()
    if len(blob) > SIZE or _facts(blob, bundled=True) != records:
        raise ValueError("invalid metadata bundle")
    (folder / BUNDLE.name).write_bytes(blob)
    print(f"Bundled {len(records)} PortMaster records, snapshot {RELEASE}.")


def _cached():
    for path in (BUNDLE, CACHE):
        try:
            if path.resolve(strict=True) != path:
                continue
            fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
            with os.fdopen(fd, "rb") as stream:
                info = os.fstat(fd)
                if not stat.S_ISREG(info.st_mode) or info.st_size > SIZE:
                    continue
                return _facts(stream.read(SIZE + 1), bundled=path == BUNDLE)
        except _ERRORS + (RuntimeError,):
            pass
    return {}


def _save(raw):
    if CACHE.parent.resolve() != CACHE.parent:
        raise OSError("invalid cache directory")
    CACHE.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=CACHE.parent, delete=False) as out:
        path = Path(out.name)
        try:
            out.write(raw)
            out.flush()
            path.replace(CACHE)
        finally:
            path.unlink(missing_ok=True)


def _refresh():
    global _catalogue, _loading, _message
    records = None
    notice = "Katalog konnte nicht geladen oder geprüft werden. Der bisherige Stand bleibt verfügbar."
    try:
        raw, records = _download()
        notice = ""
        try:
            _save(raw)
        except (OSError, RuntimeError):
            notice = "Der Katalog ist nur für diese Sitzung verfügbar."
    except _ERRORS:
        pass
    finally:
        with _LOCK:
            if records is not None:
                _catalogue = records
            _loading = False
            _message = notice


def _index(fetch):
    global _catalogue, _loading, _message
    with _LOCK:
        if _catalogue is None:
            _catalogue = _cached()
        if fetch and not _loading:
            _loading = True
            _message = ""
            try:
                threading.Thread(target=_refresh, daemon=True).start()
            except RuntimeError:
                _loading = False
                _message = "Laden konnte nicht gestartet werden."
        return _catalogue, _loading, _message


def _normalized(text):
    return "".join(c for c in unicodedata.normalize("NFKD", text.casefold())
                   if not unicodedata.combining(c))


def _entry(raw, arch, game):
    attr = raw["attr"]
    declared = attr["arch"]
    fits = not declared or arch in declared
    own = attr["rtr"] is False
    if game:
        # Our LÖVE recipes only use portable game data. For titles such as
        # SuperTux we install the native package instead of the upstream port.
        linux = game["source"] == "Alpine Linux"
        route = "Linux-Version" if linux else "LÖVE"
        status = "Installiert" if game["installed"] else route if game["available"] else "Prüfen"
        reason = game["reason"] or (f"Als Linux-Version für {arch} verfügbar." if linux else
                                   f"Spieldaten mit LÖVE für {arch}. Eine Tastatur kann nötig sein.")
        if game["id"] == "luanti":
            reason += " Lade Mineclonia nach dem Start in Luanti unter „Inhalte“."
    else:
        status = "Andere CPU" if not fits else "Eigene Daten" if own else "Kein Startweg"
        reasons = []
        if not fits:
            reasons.append(f"PortMaster führt {arch} nicht als Zielgerät.")
        if own:
            reasons.append("Zusätzliche Spieldaten sind erforderlich.")
        if attr["exp"]:
            reasons.append("Dieser Port ist experimentell.")
        reasons.append("Für diesen Port fehlt eine geprüfte Startmethode in GALAXIO.")
        reason = " ".join(reasons)
    size = raw["source"]["size"]
    return dict(name=attr["title"], status=status, reason=reason,
                genres=attr["genres"], arch=declared, requirements=attr["reqs"],
                runtime=attr["runtime"], complete=attr["rtr"],
                archiveMB=(size + 1048575) // 1048576 if size else None,
                game=game["id"] if game else "", installed=bool(game and game["installed"]))


def _list(index, device, recipes, mode, query, page):
    if not index:
        index = {name + ".zip": {
            "attr": dict(title=g["name"], arch=["aarch64", "x86_64"], genres=[],
                         reqs=[], runtime=["LÖVE"], rtr=True, exp=False),
            "source": {"size": None}} for name, g in recipes.items() if g["source"] == "PortMaster"}
    matches = []
    terms = _normalized(query).split()
    arch = device["arch"]
    supported = 0
    for slug, raw in index.items():
        name = slug.casefold().removesuffix(".zip")
        game = recipes.get("luanti" if name == "minetest" else name)
        if game:
            supported += 1
        attr = raw["attr"]
        if ((mode == "supported" and not game)
                or (mode == "installed" and not (game and game["installed"]))
                or (mode == "complete" and attr["rtr"] is not True)
                or (mode == "data" and attr["rtr"] is not False)
                or (mode == "arch" and arch not in attr["arch"])):
            continue
        title = _normalized(attr["title"])
        if terms:
            text = " ".join((title, _normalized(name), _normalized(" ".join(attr["genres"]))))
            if not all(term in text for term in terms):
                continue
        matches.append((title, raw, game))
    matches.sort(key=lambda x: x[0])
    pages = max(1, (len(matches) + PAGE - 1) // PAGE)
    page = min(page, pages - 1)
    entries = [_entry(raw, arch, game) for _, raw, game in matches[page * PAGE:(page + 1) * PAGE]]
    return dict(total=len(index), supported=supported, count=len(matches), page=page, pages=pages,
                entries=entries, arch=arch, free=device["free"])


def request(data):
    """Only action, page, a local search term and a fixed filter cross the UI boundary."""
    if (type(data) is not dict or os.getuid() != 1000 or os.geteuid() != 1000
            or data.get("action") not in ("ports-list", "ports-fetch")
            or set(data) - {"action", "page", "query", "mode"}):
        return {"ok": False}
    mode, page, query = data.get("mode", "all"), data.get("page", 0), data.get("query", "")
    if (mode not in MODES or type(page) is not int or not 0 <= page <= 8192
            or type(query) is not str or len(query) > 64 or not query.isprintable()):
        return {"ok": False}
    import native_games
    device = native_games.request({"action": "native-status"})
    if not device.get("ok"):
        return device
    recipes = {native_games.GAMES[g["id"]].archive or g["id"]: g for g in device["games"]}
    index, loading, message = _index(data["action"] == "ports-fetch")
    rows = _list(index, device, recipes, mode, query, page)
    return dict(rows, ok=True, complete=bool(index), release=RELEASE[:10],
                loading=loading, message=message)


if __name__ == "__main__" and len(sys.argv) == 3 and sys.argv[1] == "--bundle":
    bundle(Path(sys.argv[2]))
