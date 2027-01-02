"""Private per-device history of confirmed play and public discovery links."""
import contextlib
import fcntl
import json
from pathlib import Path
import tempfile
import threading
import time
from urllib.parse import urlsplit

import stream_bridge as bridge

STORE = Path.home() / ".config/zocko/stream-recent.json"
LOCK = threading.Lock()
MAX_AGE = 21 * 86400 * 1000


def _load():
    try:
        if STORE.stat().st_size > 65536:
            return []
        rows = json.loads(STORE.read_text())
        if not isinstance(rows, list):
            return []
    except (OSError, ValueError, RecursionError):
        return []
    result = []
    for row in rows[:64]:
        if not isinstance(row, dict) or row.get("provider") not in ("luna", "xbox"):
            continue
        item = bridge.title(row["provider"], row.get("url"))
        if item:
            for field in ("played", "added"):
                stamp = row.get(field)
                if type(stamp) is int and 0 < stamp <= int(time.time()*1000)+60000:
                    item[field] = stamp
            if "added" in item or "played" in item:
                result.append(item)
    return result


def _save(rows):
    if not rows:
        STORE.unlink(missing_ok=True)
        return
    STORE.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=STORE.parent, delete=False) as out:
        temp = Path(out.name)
        try:
            json.dump([{k: row[k] for k in ("provider","url","played","added") if k in row}
                       for row in rows], out)
            out.close()
            temp.replace(STORE)
        finally:
            temp.unlink(missing_ok=True)


@contextlib.contextmanager
def _exclusive():
    # Keep two provider processes from replacing each other's latest start.
    STORE.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    with STORE.with_suffix(".lock").open("a") as f:
        fcntl.flock(f,fcntl.LOCK_EX)
        yield


def record(game):
    with _exclusive():
        rows = _load()
        prior = next((r for r in rows if r["id"] == game["id"]), {})
        _save([{**prior,**game}]+[r for r in rows if r["id"] != game["id"]][:45])


def lookup(ident):
    with LOCK:
        return next((row for row in _load() if row["id"] == ident and
                    ("played" in row or row.get("added", 0) > time.time()*1000-MAX_AGE)), None)


def public(row):
    # Links stay inside the launcher. Match public art by an exact edition ID,
    # never by a title string or a provider-supplied image URL in the history.
    item = {key: row[key] for key in ("id", "provider", "name", "played", "added") if key in row}
    provider, url = row.get("provider"), row.get("url")
    if provider in bridge.SITES and bridge.title(provider, url):
        path = urlsplit(url).path
        if provider == "luna":
            # /game/<slug> is valid too but has no unambiguous product ID.
            if path.count("/") == 3:
                item["productId"] = path.rsplit("/", 1)[1]
        elif match := bridge.PRODUCT.fullmatch(path):
            item["productId"] = match[1].upper()
        elif match := bridge.XBOX.fullmatch(path):
            item["productId"] = match[2].upper()
    return item


def request(data):
    with LOCK:
        if data == {"action":"stream-clear"}:
            reply = bridge.request(data)
            try:
                with _exclusive():
                    _save([])
            except OSError:
                reply["ok"] = False
            return reply
        if data != {"action":"stream-library"}:
            return {"ok":False}
        stats = {}
        live = bridge.inventory(stats)
        hint = stats.pop("lunaHint", False)
        # A current stream belongs only to this snapshot, never to the saved
        # history, recommendations or statistics for the next library request.
        playing = stats.pop("playing", {})
        metrics = {key: stats.pop(key) for key in bridge.MEASUREMENTS if key in stats}
        now = int(time.time()*1000)
        try:
            with _exclusive():
                result = merged(hint, live, stats, now)
        except OSError:
            result = dict(ok=True, games=list(map(public,live)), video={k:v for k,v in stats.items() if k in bridge.SITES},
                          lunaHint=hint, played=[public(row) for row in live if "played" in row],
                          fresh=[], storageError=True)
        result["playing"] = playing
        result.update(metrics)
        return result


def merged(hint,live,stats,now):
    old = _load()
    seen = {row["id"]: dict(row) for row in old}
    for item in live:
        if "played" in item:
            row = seen.setdefault(item["id"], dict(item))
            row["played"] = max(row.get("played", 0), item["played"])
    for entry in stats.pop("fresh", []):
        row = seen.setdefault(entry["id"], dict(entry))
        row["added"] = row.get("added", now)
    fresh = []
    for provider in bridge.SITES:
        by_age = sorted((g for g in seen.values() if g["provider"] == provider and
                         g.get("added", 0) > now-MAX_AGE), key=lambda g: -g["added"])
        fresh.extend(by_age[:8])
    played = sorted((g for g in seen.values() if "played" in g),
                    key=lambda g: -g["played"])[:30]
    saved = list({g["id"]:g for g in played+fresh}.values())
    result = dict(ok=True, games=list(map(public,live)), video=stats, lunaHint=hint,
                  played=list(map(public,played)), fresh=list(map(public,fresh)))
    if saved != old:
        try:
            _save(saved)
        except OSError:
            result["storageError"] = True
    return result
