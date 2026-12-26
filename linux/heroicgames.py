"""Discover locally installed Heroic games, then launch through Heroic itself.

Formats come from HeroicGamesLauncher/src/backend/storeManagers/{legendary,gog,nile}
and the URL format from src/backend/shortcuts/shortcuts/shortcuts.ts. Only the
selected client's manifests and optional title caches are used. Account files,
executables, extra arguments and third-party launcher commands are never used.
"""
import hashlib
import json
import os
from contextlib import contextmanager
from itertools import islice
from pathlib import Path
import re
import stat


FLATPAK = "com.heroicgameslauncher.hgl"
MAX_BYTES = 8 * 1024 * 1024
MAX_RECORDS = 8192
MAX_GAMES = 2048
STORES = {"legendary": "Epic Games", "gog": "GOG", "nile": "Amazon Games"}


@contextmanager
def _directory(path):
    """Open directories without traversing symlinks, including on removable disks."""
    if path.anchor != "/" or ".." in path.parts or not 1 < len(path.parts) <= 64:
        raise ValueError("Ungültiger Ordner")
    flags = os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY
    fd = os.open("/", flags)
    try:
        for component in path.parts[1:]:
            child = os.open(component, flags, dir_fd=fd)
            os.close(fd)
            fd = child
        yield fd
    finally:
        os.close(fd)


def _read(path):
    try:
        with _directory(path.parent) as folder:
            flags = os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW
            info = os.stat(path.name, dir_fd=folder, follow_symlinks=False)
            if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_BYTES:
                return None
            with os.fdopen(os.open(path.name, flags, dir_fd=folder), "rb") as stream:
                if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                    return None
                data = stream.read(MAX_BYTES + 1)
            if len(data) <= MAX_BYTES:
                return json.loads(data.decode("utf-8-sig"))
    except (OSError, ValueError, RecursionError, OverflowError):
        pass  # Absent, malformed or in the middle of a write.
    return None


def _rows(data):
    if isinstance(data, list):
        yield from (row for row in islice(data, MAX_RECORDS) if isinstance(row, dict))


def _records(root, runner):
    """Only installed.json supplies candidates. Library caches may supply names."""
    if runner == "legendary":
        data = _read(root / "legendaryConfig/legendary/installed.json")
        if isinstance(data, dict):
            for key, row in islice(data.items(), MAX_RECORDS):
                if isinstance(row, dict) and row.get("app_name", key) == key:
                    yield key, row, row.get("install_path"), row.get("title")
    elif runner == "gog":
        data = _read(root / "gog_store/installed.json")
        if not isinstance(data, dict) or not data.get("installed"):
            return
        names = _read(root / "store_cache/gog_library.json")
        rows = names.get("games") if isinstance(names, dict) else None
        titles = {r["app_name"]: r.get("title") for r in _rows(rows)
                  if isinstance(r.get("app_name"), str)}
        for row in _rows(data["installed"]):
            key = row.get("appName")
            if isinstance(key, str) and re.fullmatch(r"[1-9][0-9]{0,19}", key):
                yield key, row, row.get("install_path"), titles.get(key) or row.get("title")
    elif runner == "nile":
        data = _read(root / "nile_config/nile/installed.json")
        if not isinstance(data, list) or not data:
            return
        names = _read(root / "nile_config/nile/library.json")
        titles = {}
        for row in _rows(names):
            product = row.get("product")
            if isinstance(product, dict) and isinstance(product.get("id"), str):
                titles[product["id"]] = product.get("title")
        for row in _rows(data):
            key = row.get("id")
            if isinstance(key, str):
                yield key, row, row.get("path"), titles.get(key) or row.get("title")


def _scan(client):
    if not client or os.uname().machine.lower() not in ("x86_64", "amd64"):
        return
    home = Path.home()
    if client[-1] == FLATPAK:
        root = home / ".var/app" / FLATPAK / "config/heroic"
    else:
        root = Path(os.environ.get("XDG_CONFIG_HOME") or home / ".config") / "heroic"
    seen = set()
    for runner, store in STORES.items():
        for key, row, folder, title in _records(root, runner):
            if (not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", key)
                    or row.get("is_dlc") or row.get("is_installed", True) is not True
                    or not isinstance(folder, str) or not 1 < len(folder) <= 4096
                    or not folder.isprintable()):
                continue
            path = Path(folder)
            if not title:
                title = path.name
            if not isinstance(title, str) or not title.isprintable() or not title.strip():
                continue
            try:
                with _directory(path) as fd:
                    if runner == "gog":
                        try:
                            os.stat(".gogdl-resume", dir_fd=fd, follow_symlinks=False)
                        except FileNotFoundError:
                            pass
                        else:
                            continue  # An unfinished GOG installation.
            except (OSError, ValueError):
                continue
            identifier = hashlib.blake2b(f"{runner}:{key}".encode("ascii"), digest_size=16)
            public = "heroic:" + identifier.hexdigest()
            if public not in seen:
                seen.add(public)
                yield {"id": public, "name": title.strip()[:128], "store": store}, runner, key
                if len(seen) >= MAX_GAMES:
                    return


def games(client):
    return {entry["id"]: entry for entry, _, _ in _scan(client)}


def command(client, game_id):
    """Look up the opaque identifier again. Only Heroic receives the store ID."""
    if not isinstance(game_id, str) or not re.fullmatch(r"heroic:[0-9a-f]{32}", game_id):
        raise ValueError("Ungültige Heroic-Spielkennung.")
    if not client:
        raise FileNotFoundError("Bitte zuerst Heroic einrichten.")
    for entry, runner, key in _scan(client):
        if entry["id"] == game_id:
            return [*client, f"heroic://launch?appName={key}&runner={runner}"]
    raise FileNotFoundError("Spiel in Heroic nicht gefunden. Bitte die Bibliothek neu laden.")
