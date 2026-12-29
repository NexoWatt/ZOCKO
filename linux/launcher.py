#!/usr/bin/env python3
"""ZOCKO desktop launcher. No external Python dependencies."""
import argparse
import base64
from contextlib import contextmanager
import hashlib
from http.client import HTTPSConnection, HTTPException
import json
import os
from pathlib import Path
import re
import secrets
import signal
import stat
import subprocess
import sys
import sysconfig
import threading
import time
import unicodedata
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote
import zipfile
import zlib

import heroicgames
from pcsetup import PCSetup
from winegames import WineGames

VERSION = "0.12.19"
RELEASE_LIMIT = 256 * 1024
UPDATE_TTL = 600
WEB = Path(__file__).resolve().parents[1] / "web"
PROFILE = Path.home() / ".local/share/zocko-profile"
STARTER_CACHE = Path.home().resolve() / ".cache/zocko/starter"
STARTERS = {
    "pack:sternwache": Path("psx/sternwache.exe"),
    "pack:schaltwerk": Path("psx/schaltwerk.exe"),
    "pack:funkfeuer": Path("ps2/funkfeuer.elf"),
    "pack:blitzlicht": Path("ps2/blitzlicht.elf"),
}
PORT = 38764  # Keep the origin stable so Chromium retains localStorage.
CATALOG = json.loads(Path(__file__).with_name("catalog.json").read_text(encoding="utf-8"))
SYSTEMS = {item["id"]: item for item in CATALOG["systems"]}
APPS = {app["id"]: app for app in CATALOG["apps"]}
LOCAL = {key: app["linux"] for key, app in APPS.items() if app.get("linux")}
CLOUD = {key: (app["name"], app["url"]) for key, app in APPS.items() if app.get("url")}
WEB_URLS = {"web:" + key: url for key, (_, url) in CLOUD.items() if url.startswith("https://")}
SETUPS = {"setup:" + key: LOCAL.get(key, {}).get("setup") or app.get("setup")
          for key, app in APPS.items()}
BOARD_MODEL = Path("/proc/device-tree/model")
ROM_HOME = Path.home().resolve() / "ZOCKO" / "ROMs"
DIR_FLAGS = os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY
SD_CONFIG = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "zocko/sd.json"
GAME_LIMIT, ENTRY_LIMIT, MAX_DEPTH = 2048, 8192, 4
CART_LIMIT = 4 * 1024 * 1024
COVER_LIMIT = 2 * 1024 * 1024
ROM_FLAGS = {"ppsspp": [], "dolphin": ["-b", "-e"], "duckstation": ["-batch", "--"],
             "pcsx2": ["-batch", "--"], "flycast": [], "melonds": [], "mgba": []}
MEDNAFEN_MODULES = {"megadrive": "md", "sms": "sms", "gamegear": "gg", "saturn": "ss",
                    "pce": "pce", "pcecd": "pce", "pcfx": "pcfx"}
ROM_APPS = set(ROM_FLAGS) | {"retroarch", "mame", "scummvm", "mednafen"}
TYPES = {".html": "text/html; charset=utf-8", ".css": "text/css", ".js": "text/javascript",
         ".mjs": "text/javascript", ".json": "application/json", ".svg": "image/svg+xml",
         ".webmanifest": "application/manifest+json", ".png": "image/png", ".jpg": "image/jpeg",
         ".webp": "image/webp", ".woff2": "font/woff2", ".ico": "image/x-icon"}
CSP = ("default-src 'self'; script-src 'self' 'unsafe-inline' 'wasm-unsafe-eval'; style-src 'self' 'unsafe-inline'; "
       "img-src 'self' data: blob: https://shared.fastly.steamstatic.com https://store-images.s-microsoft.com; font-src 'self' data:; "
       "connect-src 'self' https://raw.githubusercontent.com/libretro-thumbnails/ https://www.xbox.com/; object-src 'none'; "
       "frame-ancestors 'none'; frame-src 'none'; base-uri 'none'; form-action 'none'; worker-src 'none'")


def executable(*names):
    for name in names:
        if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.+-]*", name):
            continue
        for folder in (Path.home() / ".local/bin", Path("/usr/local/bin"), Path("/usr/local/games"),
                       Path("/usr/bin"), Path("/usr/games"), Path("/bin")):
            path = folder / name
            if path.is_file() and os.access(path, os.X_OK):
                return str(path)
    return None


def native_command(app):
    spec = LOCAL.get(app, {})
    native = executable(*spec["commands"]) if spec.get("commands") else None
    if native:
        return [native]
    if not spec.get("flatpak"):
        return None
    ids = [spec["flatpak"]]
    if app == "chiaki":
        ids += ["io.github.streetpea.Chiaki4deck", "io.github.streetpea.chiaki-ng"]
    flatpak = executable("flatpak")
    for package in dict.fromkeys(ids):
        if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]+", package):
            continue
        if flatpak and any((base / "app" / package / "current/active").is_dir()
                           for base in (Path.home() / ".local/share/flatpak", Path("/var/lib/flatpak"))):
            return [flatpak, "run", package]
    return None


def hardware_info():
    """Expose only broad hardware classes to the local UI."""
    machine = os.uname().machine.lower()
    if machine in ("aarch64", "arm64"):
        arch = "arm64"
    elif machine.startswith("arm"):
        arch = "arm"
    elif machine in ("x86_64", "amd64"):
        arch = "x86_64"
    elif re.fullmatch(r"x86|i[3-6]86", machine):
        arch = "x86"
    else:
        arch = "other"

    model = "Linux-PC" if arch in ("x86_64", "x86") else "Linux-Gerät"
    try:
        with BOARD_MODEL.open("rb") as board:
            name = board.read(80).split(b"\0", 1)[0].split()
        if name[:2] == [b"Raspberry", b"Pi"]:
            model = "Raspberry Pi"
            if len(name) > 2 and name[2] in (b"4", b"5"):
                model += " " + name[2].decode("ascii")
    except OSError:
        pass
    try:
        pages = os.sysconf("SC_PHYS_PAGES")
        page_size = os.sysconf("SC_PAGE_SIZE")
        ram = pages * page_size // (1024 * 1024) if pages > 0 and page_size > 0 else 0
    except (ValueError, OSError):
        ram = 0
    return {"arch": arch, "model": model, "ramMiB": ram}


def app_inventory():
    """Check each client once per refresh. Web access does not imply installation."""
    opener = executable("xdg-open")
    apps, steam, heroic = [], None, None
    for key, item in APPS.items():
        client = native_command(key) if key in LOCAL else None
        if key == "app_steam":
            steam = client
        elif key == "app_heroic":
            heroic = client
        native = bool(client)
        web = bool(opener and "web:" + key in WEB_URLS)
        apps.append({"id": key, "name": item["name"], "kind": item["kind"],
                     "available": native or web, "native": native})
        if key == "retroarch" and client:
            paths = core_paths(client[2] if len(client) == 3 else None)
            names = dict.fromkeys(name for system in SYSTEMS.values() for name in system["cores"])
            apps[-1]["cores"] = [name for name in names if installed_core(name, paths)]
    return apps, steam, heroic


def console_session():
    return os.environ.get("ZOCKO_SESSION") == "1"


def chromium_window(browser, profile, wm_class, url):
    """Use reversible browser fullscreen only for the isolated streaming profile."""
    window_mode = "--start-fullscreen" if wm_class == "ZockoStream" else "--start-maximized"
    args = [browser, "--user-data-dir=" + str(profile), "--profile-directory=Default",
            "--no-first-run", "--no-default-browser-check", "--class=" + wm_class,
            window_mode, "--new-window"]
    if console_session():
        args.extend(["--ozone-platform=x11", "--force-dark-mode", "--disable-features=Translate"])
    return args + ["--", url]


def stream_window(token):
    """Use a separate browser profile. Xbox never shares the local shell's session."""
    app = APPS.get(token, {})
    provider=app.get("kind")=="Cloud"
    if token not in ("xboxremote", "xbox", "xbox_all") and app.get("kind") != "Stream" and not provider:
        raise ValueError("Unbekanntes Streaming-Ziel.")
    url = app.get("url", "")
    if not (provider and url.startswith("https://")) and not url.startswith(("https://play.xbox.com/", "https://www.xbox.com/")):
        raise ValueError("Unbekanntes Streaming-Ziel.")
    browser, profile = chromium_profile()
    if not browser:
        raise ValueError("Chromium fehlt. Wähle den Standardbrowser im Systemmenü.")
    scope = token if provider else "xbox"
    return chromium_window(browser, profile.with_name("zocko-" + scope), "ZockoStream", url)


def browser_window(url):
    """Open a normal Chromium window, isolated from ZOCKO, streaming and catalog apps."""
    # Accept a serialized HTTPS URL. Check the original spelling before handing
    # it to Chromium, which otherwise normalizes e.g. controls and backslashes.
    invalid = "Bitte eine gültige öffentliche HTTPS-Adresse eingeben."
    if (len(url) > 2048 or re.search(r"\\|%(?![0-9a-f]{2})|%(?:[01][0-9a-f]|7f)", url, re.I)):
        raise ValueError(invalid)
    match = re.fullmatch(r"https://([a-zA-Z0-9.-]{1,253})(?::([0-9]{1,5}))?(?:[/?#][!-~]*)?", url)
    if not match or not 1 <= int(match[2] or 443) <= 65535:
        raise ValueError(invalid)
    host = match[1].lower()
    labels = host.split(".")
    # A DNS suffix also excludes Chromium's numeric, octal and hex IPv4 forms.
    if (len(labels) < 2 or host.endswith((".localhost", ".local", ".lan", ".internal", ".home"))
            or host == "home.arpa" or host.endswith(".home.arpa")
            or not re.fullmatch(r"[a-z]{2,63}|xn--[a-z0-9-]+", labels[-1])
            or any(not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label)
                   for label in labels)):
        raise ValueError(invalid)
    browser, profile = chromium_profile()
    if not browser:
        raise FileNotFoundError("Chromium fehlt.")
    web_profile = profile.with_name("zocko-web")
    try:
        browser_downloads(web_profile)
    except (OSError, ValueError, RecursionError) as exc:
        raise ValueError("Speicherdialog nicht verfügbar. Schließe den Webbrowser und prüfe das Profil.") from exc
    return chromium_window(browser, web_profile, "ZockoBrowser", url)


def command(app):
    """No executable, option or URL is supplied by the browser."""
    if app == "mednafen":
        # Mednafen requires a game argument. Its separate GUI configures controllers.
        gui = executable("mednaffe")
        return [gui] if gui else None
    if app in LOCAL:
        installed = native_command(app)
        if installed:
            return installed
    url = CLOUD[app][1] if app in CLOUD else WEB_URLS.get(app) or SETUPS.get(app)
    if url and url.startswith("https://"):
        opener = executable("xdg-open")
        if opener:
            return [opener, url]
    return None


def system_key(name):
    key = name.strip().lower()
    return {"ps1": "psx", "playstation": "psx", "playstation 2": "ps2", "nintendo 64": "n64",
            "chip-8": "chip8", "super-chip": "schip"}.get(key, key)


@contextmanager
def directory(path, create=False):
    """Walk every component by descriptor. Never follow links on removable media."""
    if not path.is_absolute() or ".." in path.parts:
        raise ValueError("Bitte einen absoluten Ordnerpfad wählen.")
    fd = os.open("/", DIR_FLAGS)
    try:
        for part in path.parts[1:]:
            if create:
                try:
                    os.mkdir(part, mode=0o700, dir_fd=fd)
                except FileExistsError:
                    pass
            child = os.open(part, DIR_FLAGS, dir_fd=fd)
            os.close(fd)
            fd = child
        yield fd
    finally:
        os.close(fd)


def save_private_json(fd, name, data):
    """Replace one private JSON document using its already verified parent."""
    temp = ".zocko-" + secrets.token_hex(8)
    out = os.open(temp, os.O_CREAT | os.O_EXCL | os.O_WRONLY, mode=0o600, dir_fd=fd)
    try:
        with os.fdopen(out, "w", encoding="utf-8") as file:
            json.dump(data, file, allow_nan=False)
        os.replace(temp, name, src_dir_fd=fd, dst_dir_fd=fd)
    except (OSError, ValueError, RecursionError):
        os.unlink(temp, dir_fd=fd)
        raise


def browser_downloads(profile):
    """Prepare Chromium's native Save As dialog in the dedicated browser profile."""
    # On the OS this is the writable data partition of the boot medium. Leave
    # the read-only FAT partition and any user-linked SD directory untouched.
    with directory(ROM_HOME, create=True) as root:
        for key in SYSTEMS:
            if re.fullmatch(r"[a-z0-9_-]+", key):
                try:
                    os.mkdir(key, mode=0o700, dir_fd=root)
                except FileExistsError:
                    pass
    with directory(profile / "Default", create=True) as fd:
        try:
            source = os.open("Preferences", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
        except FileNotFoundError:
            prefs = {}
        else:
            with os.fdopen(source, "rb") as file:
                details = os.fstat(source)
                if not stat.S_ISREG(details.st_mode) or details.st_size > 16 << 20:
                    raise ValueError("Ungültiges Chromium-Profil")
                prefs = json.load(file)
        if not isinstance(prefs, dict) or not isinstance(prefs.setdefault("download", {}), dict):
            raise ValueError("Ungültige Chromium-Einstellungen")
        downloads = prefs["download"]
        if downloads.get("prompt_for_download") is True:
            return
        # Never rewrite a live Chromium profile. SingletonLock is a symlink.
        with directory(profile) as parent:
            try:
                os.stat("SingletonLock", dir_fd=parent, follow_symlinks=False)
            except FileNotFoundError:
                pass
            else:
                raise ValueError("Profil in Benutzung")
        downloads["prompt_for_download"] = True
        downloads.setdefault("default_directory", str(ROM_HOME))
        save_private_json(fd, "Preferences", prefs)


def steam_id(value):
    return (isinstance(value, str) and re.fullmatch(r"[1-9][0-9]{0,9}", value) is not None
            and int(value) < 0xffffffff)


def steam_vdf(fd, name, section):
    """Read Valve's quoted KeyValues subset. No includes, unbounded files or special files."""
    limit = 1024 * 1024
    try:
        info = os.stat(name, dir_fd=fd, follow_symlinks=False)
        if not stat.S_ISREG(info.st_mode) or info.st_size > limit:
            return {}
        handle = os.open(name, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW, dir_fd=fd)
        with os.fdopen(handle, "rb") as f:
            if not stat.S_ISREG(os.fstat(handle).st_mode):
                return {}
            raw = f.read(limit + 1)
            if len(raw) > limit:
                return {}
        source = raw.decode("utf-8-sig")
    except (OSError, ValueError):
        return {}
    stack, key = [{}], None
    for token in re.finditer(r'\s+|//[^\n]*|"(?:[^"\\]|\\.)*"|.', source):
        item = token[0]
        if item.isspace() or item.startswith("//"):
            continue
        if item == "{":
            if key is None or len(stack) >= 16:
                return {}
            child = {}
            stack[-1][key] = child
            stack.append(child)
            key = None
        elif item == "}":
            if key is not None or len(stack) == 1:
                return {}
            stack.pop()
        elif item.startswith('"') and len(item) >= 2:
            value = re.sub(r'\\(["\\])', r'\1', item[1:-1])
            if key is None:
                key = value.lower()
                if key in stack[-1]:
                    return {}
            else:
                stack[-1][key] = value
                key = None
        else:
            return {}
    result = stack[0].get(section)
    return result if len(stack) == 1 and key is None and isinstance(result, dict) else {}


def steam_libraries(client):
    """Only inspect the chosen client's own manifests and libraries registered with it."""
    home = Path.home().resolve()
    if client[-1] == "com.valvesoftware.Steam":
        home = home / ".var/app/com.valvesoftware.Steam"
    roots = [home / ".local/share/Steam", home / ".steam/debian-installation"]
    if client[-1] == "com.valvesoftware.Steam":
        roots.append(home / "data/Steam")
    # Steam installs these aliases as symlinks. Do not follow links in external libraries.
    for alias in (home / ".steam/root", home / ".steam/steam"):
        try:
            target = alias.resolve(strict=True)
            if target.is_relative_to(home):
                roots.append(target)
        except (OSError, RuntimeError):
            pass
    libraries = dict.fromkeys(roots)
    for root in tuple(libraries):
        for folder in ("steamapps", "config"):
            try:
                with directory(root / folder) as fd:
                    entries = steam_vdf(fd, "libraryfolders.vdf", "libraryfolders")
            except (OSError, ValueError):
                continue
            for key, spec in entries.items():
                value = spec.get("path") if isinstance(spec, dict) else spec
                if key.isdecimal() and isinstance(value, str) and value.startswith("/") and value.isprintable():
                    libraries[Path(value)] = None
                    if len(libraries) >= 64:
                        return libraries
            if entries:
                break
    return libraries


def steam_games(client, requested=None):
    """Return display names and numeric IDs only. Never use LaunchOptions, executables or account IDs."""
    games = {}
    checked = 0
    for root in steam_libraries(client):
        apps = root / "steamapps"
        try:
            with directory(apps) as fd, directory(apps / "common") as common, os.scandir(fd) as entries:
                for entry in entries:
                    checked += 1
                    if checked > ENTRY_LIMIT or len(games) >= GAME_LIMIT:
                        return games
                    if requested and entry.name != f"appmanifest_{requested}.acf":
                        continue
                    match = re.fullmatch(r"appmanifest_([0-9]+)\.acf", entry.name)
                    if not match or not steam_id(match[1]):
                        continue
                    spec = steam_vdf(fd, entry.name, "appstate")
                    title, folder = spec.get("name"), spec.get("installdir")
                    if (spec.get("appid") != match[1] or spec.get("stateflags") != "4"
                            or not isinstance(title, str) or not title.strip() or not title.isprintable()
                            or not isinstance(folder, str) or not folder or not folder.isprintable()
                            or "/" in folder or folder in (".", "..") or "\\" in folder
                            or folder.startswith(("SteamLinuxRuntime", "Steamworks Shared", "Proton "))):
                        continue
                    try:
                        info = os.stat(folder, dir_fd=common, follow_symlinks=False)
                    except (OSError, ValueError):
                        continue
                    if stat.S_ISDIR(info.st_mode):
                        key = "steam:" + match[1]
                        games[key] = {"id": key, "name": title.strip()[:128], "kind": "Steam",
                                      "available": True, "native": True}
                        if requested:
                            return games
        except (OSError, ValueError):
            continue
    return games


def steam_command(action):
    installing = action.startswith("install:")
    token = action.partition(":")[2]
    app_id = APPS.get(token, {}).get("steamId") if installing else token
    if not steam_id(app_id):
        raise ValueError("Unbekannte Steam-Spielkennung.")
    if hardware_info()["arch"] != "x86_64":
        raise ValueError("Lokale Steam-Spiele benötigen hier einen Linux-PC mit x86-64.")
    client = native_command("app_steam")
    if not client:
        raise FileNotFoundError("Steam fehlt. Richte den Desktop-Client unter Apps ein.")
    if installing:
        return client + ["steam://install/" + app_id]
    if action not in steam_games(client, app_id):
        raise FileNotFoundError("Spiel nicht installiert. Bitte die Bibliothek aktualisieren.")
    return client + ["-applaunch", app_id]


ANDROID_PACKAGE = re.compile(r"[a-zA-Z][a-zA-Z0-9_]*(?:\.[a-zA-Z][a-zA-Z0-9_]*)+")


def waydroid_catalog():
    """Keep local game and app routes separate, using only the shipped catalog."""
    catalog = {"com.android.vending": ("androidClients", "Google Play")}
    for app in APPS.values():
        for key, group in (("playId", "androidGames"), ("mediaPackage", "androidClients")):
            package = app.get(key, "")
            if ANDROID_PACKAGE.fullmatch(package):
                catalog.setdefault(package, (group, app["name"]))
    return catalog


def waydroid_client():
    return executable("waydroid") if os.environ.get("WAYLAND_DISPLAY") else None


def waydroid_launchable(client, *, labels=False):
    """Inspect an existing session without ever starting Waydroid on demand."""
    if not client:
        return None

    def output(*args):
        result = subprocess.run([client, *args], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL, timeout=1.5, check=True)
        if len(result.stdout) > 1024 * 1024:
            return ""
        return result.stdout.decode("utf-8", "replace")

    try:
        status = output("status")
        if not all(re.search(rf"^{field}:[ \t]+RUNNING[ \t]*$", status, re.M)
                   for field in ("Session", "Container")):
            return None
        listing = output("app", "list")
    except (OSError, subprocess.SubprocessError):
        return None
    # Waydroid prints one category per indented line or after "categories:".
    # Accept a single package name only. Never use a label to construct a command.
    launchable = {}
    for record in re.split(r"^Name:", listing, flags=re.M)[1:]:
        packages = re.findall(r"^packageName:(.*)$", record, re.M)
        categories = re.search(r"^categories:(.*)", record, re.M | re.S)
        if len(packages) != 1 or not categories or "android.intent.category.LAUNCHER" not in categories[1].split():
            continue
        package = packages[0].strip(" \t\r")
        if len(package) > 255 or not ANDROID_PACKAGE.fullmatch(package):
            continue
        launchable.setdefault(package, record.partition("\n")[0] if labels else "")
    return launchable or None


def waydroid_inventory(client):
    # One shared scan for both lists. Never send unrelated packages or CLI labels.
    launchable = waydroid_launchable(client)
    inventory = {"androidGames": [], "androidClients": [], "androidRuntime": launchable is not None}
    if launchable:
        for package, (group, name) in waydroid_catalog().items():
            if package in launchable:
                inventory[group].append({"id": "waydroid:" + package, "name": name})
    return inventory


def waydroid_user_apps(previous):
    """Rebuild the local, session-only ID map after explicit consent."""
    entries = waydroid_launchable(waydroid_client(), labels=True)
    if entries is None:
        return None, []
    known = waydroid_catalog()
    services = {a["mediaPackage"]: a["id"] for a in APPS.values() if a.get("mediaPackage")}
    existing = {pkg: key for key, pkg in previous.items()}
    ids, apps = {}, []
    for package, label in entries.items():
        # Exclude setup, system tools, installers, launchers and the store itself.
        if (package.startswith(("com.android.", "org.lineageos.", "id.waydro.", "org.waydroid."))
                or package in {"org.zocko.launcher", "com.google.android.gms", "com.google.android.gsf",
                               "com.google.android.setupwizard", "com.google.android.packageinstaller",
                               "com.google.android.permissioncontroller", "com.google.android.apps.nexuslauncher"}):
            continue
        key = existing.get(package) or str(uuid.uuid4())
        ids[key] = package
        name = "".join(" " if unicodedata.category(c).startswith("C") else c for c in label)
        name = " ".join(name.split())[:120]
        if not name or package in name:
            name = "Android-App"
        group, title = known.get(package, ("", name))
        app = {"id": key, "name": title, "game": group == "androidGames", "stream": package in services}
        if package in services:
            app["service"] = services[package]
        apps.append(app)
    return ids, sorted(apps, key=lambda a: a["name"].casefold())


def cover_dimensions(width, height):
    return 0 < width <= 4096 and 0 < height <= 4096 and width * height <= 8_000_000


def cover_image(data, kind):
    """Validate static image containers and frame bounds without inflating pixel data."""
    def number(pos, size, order="big"):
        return int.from_bytes(data[pos:pos + size], order)

    # Cap work even for files made entirely of empty chunks or marker padding.
    budget = 4096
    if kind == "png":
        if len(data) < 33 or not data.startswith(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"):
            return False
        if not cover_dimensions(number(16, 4), number(20, 4)) or data[26:29] not in (b"\0\0\0", b"\0\0\1"):
            return False
        pos, image = 8, False
        while budget and pos + 12 <= len(data):
            budget -= 1
            end = pos + 8 + number(pos, 4)
            chunk = data[pos + 4:pos + 8]
            if end + 4 > len(data) or chunk in (b"acTL", b"fcTL", b"fdAT"):
                return False
            if zlib.crc32(memoryview(data)[pos + 4:end]) != number(end, 4):
                return False
            if chunk == b"IHDR" and pos != 8:
                return False
            if chunk == b"IDAT" and end > pos + 8:
                image = True
            if chunk == b"IEND":
                return image and end == pos + 8 and end + 4 == len(data)
            pos = end + 4
    elif kind == "jpeg":
        if not data.startswith(b"\xff\xd8") or not data.endswith(b"\xff\xd9"):
            return False
        pos, frame = 2, False
        while budget and pos + 4 < len(data) and data[pos] == 255:
            budget -= 1
            if data[pos + 1] == 255:  # Marker padding
                pos += 1
                continue
            marker, size = data[pos + 1], number(pos + 2, 2)
            if size < 2 or pos + 2 + size >= len(data) - 2:
                return False
            if marker in (0xc0, 0xc1, 0xc2):
                if (frame or size < 11 or size != 8 + 3 * data[pos + 9]
                        or not cover_dimensions(number(pos + 7, 2), number(pos + 5, 2))):
                    return False
                frame = True
            elif marker == 0xda:  # Start of scan
                return frame and size >= 8 and size == 6 + 2 * data[pos + 4]
            elif marker not in (0xc4, 0xdb, 0xdd, 0xfe) and not 0xe0 <= marker <= 0xef:
                return False
            pos += 2 + size
    elif kind == "webp":
        if data[:4] != b"RIFF" or data[8:12] != b"WEBP" or number(4, 4, "little") + 8 != len(data):
            return False
        pos, canvas, image = 12, None, False
        while budget and pos + 8 <= len(data):
            budget -= 1
            chunk, size = data[pos:pos + 4], number(pos + 4, 4, "little")
            start = pos + 8
            if start + size > len(data) or chunk in (b"ANIM", b"ANMF"):
                return False
            if chunk == b"VP8X":
                if pos != 12 or size != 10 or data[start] & 2:
                    return False
                canvas = (1 + number(start + 4, 3, "little"), 1 + number(start + 7, 3, "little"))
            if chunk in (b"VP8L", b"VP8 "):
                if chunk == b"VP8L" and size > 5 and data[start] == 0x2f and not data[start + 4] & 0xe0:
                    bits = number(start + 1, 4, "little")
                    dims = (1 + (bits & 16383), 1 + ((bits >> 14) & 16383))
                elif (chunk == b"VP8 " and size > 10 and not data[start] & 1
                      and data[start + 3:start + 6] == b"\x9d\x01\x2a"):
                    dims = tuple(number(start + offset, 2, "little") & 16383 for offset in (6, 8))
                else:
                    return False
                if image or (canvas and dims != canvas) or not cover_dimensions(*dims):
                    return False
                image = True
            pos = start + size + size % 2
        return image and pos == len(data)
    return False


def file_stamp(info):
    return info.st_dev, info.st_ino, info.st_mode, info.st_nlink, info.st_size, info.st_ctime_ns, info.st_mtime_ns


def read_cover(fd, entry):
    """Probe a fixed set of sibling names. Never enumerate the library per tile."""
    remaining = COVER_LIMIT
    device = os.fstat(fd).st_dev
    for folder in (".", "covers", "images", "Named_Boxarts", "Named_Snaps"):
        try:
            parent = os.open(folder, DIR_FLAGS, dir_fd=fd)
        except OSError:
            continue
        try:
            folder_info = os.fstat(parent)
            if folder_info.st_dev != device:
                continue
            for title in (entry.stem, entry.name, entry.stem + "-image"):
                for ext in ("png", "jpg", "jpeg", "webp", "PNG", "JPG", "JPEG", "WEBP"):
                    name = title + "." + ext
                    try:
                        info = os.stat(name, dir_fd=parent, follow_symlinks=False)
                    except OSError:
                        continue
                    if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                            or info.st_dev != device or not 0 < info.st_size <= remaining):
                        continue
                    remaining -= info.st_size
                    source = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
                    with os.fdopen(source, "rb") as file:
                        if file_stamp(os.fstat(source)) != file_stamp(info):
                            return ""
                        data = file.read(info.st_size + 1)
                        if len(data) != info.st_size or file_stamp(os.fstat(source)) != file_stamp(info):
                            return ""
                    kind = "jpeg" if ext.lower() == "jpg" else ext.lower()
                    if cover_image(data, kind):
                        if (not os.path.samestat(folder_info, os.stat(folder, dir_fd=fd, follow_symlinks=False))
                                or file_stamp(info) != file_stamp(os.stat(name, dir_fd=parent, follow_symlinks=False))):
                            return ""
                        return "data:image/" + kind + ";base64," + base64.b64encode(data).decode("ascii")
        finally:
            os.close(parent)
    return ""


class GameIndex(dict):
    """One bounded scan. Keep identities, never the contents of ROMs or artwork."""
    def __init__(self, root):
        super().__init__()
        self.root = root
        self.stamps = {}
        self.parents = {}

    def cover(self, key):
        entry = self[key]

        def unchanged(fd):
            with directory(self.root) as root:
                if not os.path.samestat(self.parents[Path()], os.fstat(root)):
                    return False
            info = os.stat(entry.name, dir_fd=fd, follow_symlinks=False)
            return (os.path.samestat(self.parents[entry.parent], os.fstat(fd))
                    and stat.S_ISREG(info.st_mode) and self.stamps[key] == file_stamp(info))

        try:
            with directory(self.root / entry.parent) as fd:
                if not unchanged(fd):
                    return ""
                image = read_cover(fd, entry)
            if image:
                with directory(self.root / entry.parent) as fd:
                    return image if unchanged(fd) else ""
        except (OSError, ValueError):
            pass
        return ""


def scan_games(folder=None):
    """Enumerate local or selected games without reading file contents."""
    root = ROM_HOME if folder is None else folder
    prefix = b"" if folder is None else b"sd\x00" + os.fsencode(root) + b"\x00"
    games = GameIndex(root)
    remaining = ENTRY_LIMIT

    def visit(fd, path, extensions, depth):
        nonlocal remaining
        parent = os.fstat(fd)
        if depth == -1:
            games.parents[path] = parent
        with os.scandir(fd) as entries:
            for entry in entries:
                if remaining <= 0 or len(games) >= GAME_LIMIT:
                    return True
                remaining -= 1
                if entry.name.startswith(".") or not entry.name.isprintable():
                    continue
                child = path / entry.name
                allowed = extensions
                if depth == -1:
                    spec = SYSTEMS.get(system_key(entry.name))
                    if not spec:
                        continue
                    allowed = set(spec["ext"])
                try:
                    if depth < MAX_DEPTH and entry.is_dir(follow_symlinks=False):
                        sub = os.open(entry.name, DIR_FLAGS, dir_fd=fd)
                        try:
                            if visit(sub, child, allowed, depth + 1):
                                return True
                        finally:
                            os.close(sub)
                    elif depth >= 0 and entry.is_file(follow_symlinks=False) and child.suffix[1:].lower() in allowed:
                        key = "rom:" + hashlib.sha256(prefix + os.fsencode(child)).hexdigest()[:32]
                        games.stamps[key] = file_stamp(entry.stat(follow_symlinks=False))
                        games.parents[path] = parent
                        games[key] = child
                except OSError:
                    continue
        return False

    try:
        with directory(root) as fd:
            truncated = visit(fd, Path(), None, -1)
    except OSError:
        if folder is not None:
            raise
        return {}, False
    return games, truncated


INTERNAL_CARTS = {
    "nes": (".nes", CART_LIMIT), "gb": (".gb", CART_LIMIT),
    "chip8": (".ch8", 3584), "schip": (".sc8", 3584),
    "gbc": (".gbc", 8 << 20), "gba": (".gba", 32 << 20),
    "sms": (".sms", 1 << 20), "gamegear": (".gg", 1 << 20),
    "sg1000": (".sg", 64 << 10),
}


def internal_cart(entry):
    key = system_key(entry.parts[0])
    return key in INTERNAL_CARTS and entry.suffix.lower() == INTERNAL_CARTS[key][0]


def supported_cart(system, data):
    """Only allow bounded bytecode. The built-in CHIP player also checks opcodes."""
    if system not in INTERNAL_CARTS or len(data) > INTERNAL_CARTS[system][1]:
        return False
    if system in ("chip8", "schip"):
        return 2 <= len(data) <= 3584
    if system == "gbc":
        return (len(data) >= 32768 and bool(data[0x143] & 128) and data[0x148] <= 8
                and len(data) == 32768 << data[0x148]
                and data[0x14d] == (-25 - sum(data[0x134:0x14d])) & 255)
    if system == "gba":
        return (len(data) >= 192 and data[3] == 0xea and data[0xb2] == 0x96
                and data[0xbd] == (-25 - sum(data[0xa0:0xbd])) & 255)
    if system in ("sms", "gamegear", "sg1000"):
        if len(data) < 8192 or len(data) % 1024 or data.count(data[0]) == len(data):
            return False
        if system != "sg1000":
            for offset in (0x7ff0, 0x3ff0, 0x1ff0):
                if data[offset:offset+8] == b"TMR SEGA":
                    region = data[offset+15] >> 4
                    return region in ((3, 4) if system == "sms" else (5, 6, 7))
        # TotalSMS has a database of older, headerless cartridges.
        return True
    if system == "nes":
        if len(data) < 16 or not data.startswith(b"NES\x1a"):
            return False
        prg, chr_banks = data[4:6]
        size = 16 + (512 if data[6] & 4 else 0) + 16384 * prg + 8192 * chr_banks
        return (0 < prg <= 128 and chr_banks <= 64 and size <= len(data)
                and not (data[7] & 12 == 8 and data[9]))
    if system == "gb" and len(data) >= 32768:
        return (data[0x143] != 0xc0 and data[0x147] in (0, 1, 2, 3, 15, 16, 17, 18, 19)
                and data[0x148] <= 6 and len(data) == 32768 << data[0x148] and data[0x149] <= 3
                and data[0x14d] == (-25 - sum(data[0x134:0x14d])) & 255)
    return False


def read_cart(root, entry):
    if not internal_cart(entry):
        raise ValueError("Kein interner Spieler für diese Dateiendung.")
    limit = INTERNAL_CARTS[system_key(entry.parts[0])][1]
    game = root / entry
    with directory(game.parent) as fd:
        before = os.stat(game.name, dir_fd=fd, follow_symlinks=False)
        if not stat.S_ISREG(before.st_mode):
            raise ValueError("Keine reguläre Spieldatei.")
        source = os.open(game.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
        with os.fdopen(source, "rb") as file:
            current = os.fstat(source)
            if not stat.S_ISREG(current.st_mode) or not os.path.samestat(before, current):
                raise ValueError("Die Spieldatei hat sich geändert.")
            if not 0 < current.st_size <= limit:
                raise ValueError("Die Spieldatei ist leer oder zu groß für dieses System.")
            data = file.read(limit + 1)
    if len(data) != current.st_size or not supported_cart(system_key(entry.parts[0]), data):
        raise ValueError("Ungültige oder nicht unterstützte Spieldatei.")
    return base64.b64encode(data).decode("ascii")


def check_folder(path):
    if (not path.is_absolute() or len(path.parts) < 2 or ".." in path.parts or
            not str(path).isprintable() or path == ROM_HOME):
        raise ValueError("Wähle einen separaten Spieleordner auf der SD-Karte.")
    return path


def save_folder(config, path):
    """Only store the link in a private local config. Never modify the SD card."""
    with directory(config.parent, create=True) as fd:
        if path is None:
            try:
                os.unlink(config.name, dir_fd=fd)
            except FileNotFoundError:
                pass
            return
        save_private_json(fd, config.name, {"folder": str(path)})


def load_folder(config):
    try:
        with directory(config.parent) as fd:
            source = os.open(config.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
            with os.fdopen(source, "r", encoding="utf-8") as file:
                return check_folder(Path(json.loads(file.read(32768))["folder"]))
    except (OSError, ValueError, TypeError, KeyError, RecursionError):
        return None


def chooser_command():
    title = "ZOCKO – Spieleordner mit den Systemordnern der SD-Karte wählen"
    app = executable("zenity")
    if app:
        return [app, "--file-selection", "--directory", "--title=" + title]
    app = executable("kdialog")
    if app:
        return [app, "--title", title, "--getexistingdirectory", str(Path.home())]
    raise ValueError("Installiere Zenity oder KDialog oder nutze zocko --sd-folder /Pfad/zu/ROMs.")


class SDLibrary:
    """One user-picked folder. Keep slow removable-media scans off the UI request path."""
    def __init__(self, config):
        self.config = config
        self.lock = threading.Lock()
        self.root = load_folder(config)
        self.games = {}
        self.truncated = False
        self.busy = False
        self.error = ""
        self.chooser = None
        self.closed = False
        if self.root is not None:
            self.action("rescan")

    def snapshot(self):
        with self.lock:
            status = {"connected": self.root is not None, "busy": self.busy,
                      "count": len(self.games), "error": self.error}
            return status, self.games, self.truncated

    def lookup(self, key):
        with self.lock:
            return self.root, self.games.get(key)

    def close(self):
        with self.lock:
            self.closed = True
            if self.chooser:
                self.chooser.terminate()

    def action(self, action):
        with self.lock:
            if self.busy or self.closed:
                raise ValueError("Warte, bis die aktuelle Auswahl oder Suche beendet ist.")
            if action == "disconnect":
                save_folder(self.config, None)
                self.root, self.games, self.truncated, self.error = None, {}, False, ""
                return
            if action == "pick":
                self.chooser = subprocess.Popen(chooser_command(), stdin=subprocess.DEVNULL,
                                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            elif action != "rescan" or self.root is None:
                raise ValueError("Wähle zuerst einen Spieleordner auf der SD-Karte.")
            self.busy = True
            self.error = ""
            threading.Thread(target=self._scan, args=(self.chooser, self.root), daemon=True).start()

    def _scan(self, chooser, root):
        error = ""
        try:
            if chooser:
                try:
                    output = chooser.communicate(timeout=300)[0]
                except subprocess.TimeoutExpired:
                    chooser.kill()
                    chooser.communicate()
                    raise ValueError("Zeit für die Ordnerauswahl abgelaufen.")
                if chooser.returncode == 1:  # Cancel keeps the previous link and all games.
                    return
                if chooser.returncode != 0:
                    raise ValueError("Die Ordnerauswahl ist fehlgeschlagen.")
                root = check_folder(Path(os.fsdecode(output).removesuffix("\n")))
            found, truncated = scan_games(root)
            with self.lock:
                if self.closed:
                    return
                if chooser:
                    save_folder(self.config, root)
                self.root, self.games, self.truncated = root, found, truncated
        except ValueError as exc:
            error = str(exc)
        except OSError:
            error = "Spieleordner nicht verfügbar. Prüfe Karte, Zugriffsrechte und Verknüpfungen."
            if not chooser:
                with self.lock:
                    self.games, self.truncated = {}, False
        finally:
            with self.lock:
                self.busy, self.error, self.chooser = False, error, None


def core_paths(flatpak):
    if flatpak:
        return [Path.home() / ".var/app" / flatpak / "config/retroarch/cores"]
    config = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    arch = sysconfig.get_config_var("MULTIARCH")
    paths = [config / "retroarch/cores", Path("/usr/local/lib/libretro"),
             Path("/usr/lib/libretro"), Path("/usr/lib64/libretro")]
    if arch:
        paths.append(Path("/usr/lib") / arch / "libretro")
    return [p for p in paths if p.is_absolute()]


def installed_core(name, paths):
    """Use only the configured RetroArch directories, never a path from the UI."""
    if re.fullmatch(r"[a-zA-Z0-9_+-]+", name):
        for folder in paths:
            candidate = folder / (name + "_libretro.so")
            try:
                if candidate.is_file():
                    return candidate
            except OSError:
                continue
    return None


def check_console_program(game, key, emulator):
    """Only allow PS-X EXE and 32-bit MIPS ELF as data for compatible emulators."""
    suffix = game.suffix.lower()
    if suffix not in (".exe", ".elf"):
        return
    with directory(game.parent) as fd:
        stream = os.open(game.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
        with os.fdopen(stream, "rb") as src:
            if not stat.S_ISREG(os.fstat(stream).st_mode):
                raise ValueError("Keine reguläre Datei.")
            header = src.read(52)
    if suffix == ".exe":
        if key != "psx" or not header.startswith(b"PS-X EXE"):
            raise ValueError("Keine PS-X EXE. Windows-Programme werden nicht unterstützt.")
    elif (key != "ps2" or emulator != "pcsx2" or len(header) < 52
          or not header.startswith(b"\x7fELF\x01\x01") or header[18:20] != b"\x08\x00"):
        raise ValueError("Prüfe das Dateiformat und die Einrichtung von PlayStation 2.")


def starter_game(web, key):
    """Materialize one allowlisted member. Never extract paths from the ZIP."""
    entry = STARTERS[key]
    member = "ZOCKO/ROMs/" + entry.as_posix()
    try:
        with directory(web) as fd:
            src = os.open("starter.zip", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
            with os.fdopen(src, "rb") as stream:
                info = os.fstat(src)
                if not stat.S_ISREG(info.st_mode) or info.st_size > 8 * CART_LIMIT:
                    raise ValueError
                with zipfile.ZipFile(stream) as archive:
                    if archive.namelist().count(member) != 1:
                        raise ValueError
                    item = archive.getinfo(member)
                    if (not 0 < item.file_size <= CART_LIMIT or
                            item.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)):
                        raise ValueError
                    data = archive.read(item)
                    if len(data) != item.file_size:
                        raise ValueError
    except (OSError, EOFError, ValueError, RuntimeError, zipfile.BadZipFile, zlib.error) as exc:
        raise ValueError("Das Startpaket fehlt oder ist beschädigt. Installiere ZOCKO erneut.") from exc

    # Keep versions separate so an emulator can reopen its game after ZOCKO exits.
    root = STARTER_CACHE / hashlib.sha256(data).hexdigest()[:16]
    with directory(root / entry.parent, create=True) as fd:
        info = os.fstat(fd)
        if info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise ValueError("Der Spielecache ist nicht privat.")
        name = ".game-" + secrets.token_hex(8)
        out = os.open(name, os.O_CREAT | os.O_EXCL | os.O_WRONLY, mode=0o600, dir_fd=fd)
        try:
            with os.fdopen(out, "wb") as stream:
                stream.write(data)
            os.replace(name, entry.name, src_dir_fd=fd, dst_dir_fd=fd)
        except OSError:
            os.unlink(name, dir_fd=fd)
            raise
    return root, entry


def rom_command(entry, emulator, root=None, selected_core=None):
    key = system_key(entry.parts[0])
    system = SYSTEMS[key]
    if selected_core is not None and (emulator != "retroarch" or selected_core not in system.get("cores", [])):
        raise ValueError("Dieser Core ist für das ausgewählte System nicht zugelassen.")
    if emulator not in ROM_APPS or emulator not in system["emulators"]:
        raise ValueError("Dieser Emulator ist für das gewählte System nicht eingerichtet.")
    argv = native_command(emulator)
    if not argv:
        raise ValueError("Richte zuerst " + system["name"] + " ein.")
    game = (root or ROM_HOME) / entry
    check_console_program(game, key, emulator)
    flatpak = argv[2] if len(argv) == 3 else None
    if flatpak:
        if ":" in str(game.parent) or "\\" in str(game.parent):
            raise ValueError("Verschiebe das Spiel in einen Ordner ohne Doppelpunkt oder Backslash.")
        argv = [*argv[:2], "--filesystem=" + str(game.parent) + ":ro", flatpak]
    if emulator == "retroarch":
        names = [selected_core] if selected_core else system.get("cores", [])
        paths = core_paths(flatpak)
        for name in names:
            core = installed_core(name, paths)
            if core:
                return argv + ["-L", str(core), str(game)]
        raise ValueError("Die Einrichtung für " + system["name"] + " ist unvollständig.")
    if emulator == "mame":
        if (game.suffix.lower() not in {".zip", ".7z"} or ";" in str(game.parent)
                or not re.fullmatch(r"[a-zA-Z0-9_]{1,48}", game.stem)):
            raise ValueError("MAME braucht ein ZIP- oder 7z-Archiv mit dem Originalkurznamen.")
        return argv + ["-rompath", str(game.parent), game.stem]
    if emulator == "scummvm":
        return argv + ["-p", str(game.parent), "--auto-detect"]
    if emulator == "mednafen":
        if key not in MEDNAFEN_MODULES:
            raise ValueError("Für dieses System ist kein Mednafen-Modul eingerichtet.")
        if game.suffix.lower() == ".chd":
            raise ValueError("Mednafen braucht eine CUE-Datei mit den zugehörigen Tracks oder eine M3U-Liste.")
        # Select the module explicitly. Several consoles use the same CD or BIN suffix.
        options = ["-force_module", MEDNAFEN_MODULES[key]]
        if Path("/etc/zocko-id").is_file():
            options += ["-video.fs", "1", "-filesys.path_firmware", "/media/zocko/BIOS"]
        return argv + options + [str(game)]
    if (emulator == "dolphin" and key == "wii" and Path("/etc/zocko-id").is_file()
            and (Path.home() / ".config/zocko/real-wii-remote").is_file()):
        # Dolphin's command-line config layer applies to this process only.
        # WiimoteSource::Real = 2. Other profiles and Dolphin INIs stay intact.
        argv = argv + ["-C", "Wiimote.Wiimote1.Source=2",
                 "-C", "Dolphin.Core.WiimoteContinuousScanning=True",
                 "-C", "Dolphin.BluetoothPassthrough.Enabled=False"]
    return argv + ROM_FLAGS[emulator] + [str(game)]


def launch(argv):
    proc = subprocess.Popen(argv, stdin=subprocess.DEVNULL, start_new_session=True)
    threading.Thread(target=proc.wait, daemon=True).start()


class ReleaseRateLimit(HTTPException):
    """GitHub refused additional requests for this client."""


def installation_format(root):
    """Keep package-manager and per-user installations on separate tracks."""
    if root == Path("/usr/share/zocko"):
        return "DEB"
    if (root / ".zocko-managed").is_file():
        return "ZIP"
    return "SOURCE"


def release_version(release, beta):
    if (not isinstance(release, dict) or release.get("draft") is not False
            or not isinstance(release.get("prerelease"), bool)
            or (release["prerelease"] and not beta)):
        raise ValueError
    tag = release.get("tag_name")
    if not isinstance(tag, str):
        raise ValueError
    parts = tag.removeprefix("v").split(".")
    if len(parts) != 3 or not all(re.fullmatch(r"0|[1-9][0-9]{0,8}", part) for part in parts):
        raise ValueError
    return tuple(map(int, parts))


def release_asset(release, channel, beta=False):
    """Select the package for this installation, with one detached signature."""
    newer = release_version(release, beta) > tuple(map(int, VERSION.split(".")))
    tag = release["tag_name"]
    version = tag.removeprefix("v")
    assets = release.get("assets")
    if not isinstance(assets, list):
        raise ValueError
    if not newer or channel == "SOURCE":
        return ("available" if newer else "current", version, channel, None)
    name = {"DEB": f"zocko_{version}_all.deb", "ZIP": f"ZOCKO-{version}.zip"}[channel]
    base = f"https://github.com/NexoWatt/ZOCKO/releases/download/{tag}/"
    for filename in (name, name+".sig"):
        matches = [a for a in assets if isinstance(a, dict) and a.get("name") == filename]
        if (len(matches) != 1 or matches[0].get("state") != "uploaded"
                or matches[0].get("browser_download_url") != base+filename):
            raise ValueError
    return "available", version, channel, base+name


def latest_release(channel, beta=False):
    """Anonymous metadata check. Only the download stage permits GitHub's CDN."""
    connection = HTTPSConnection("api.github.com", timeout=5)
    try:
        path = "/repos/NexoWatt/ZOCKO/releases"+("?per_page=20" if beta else "/latest")
        connection.request("GET", path, headers={
            "User-Agent": "ZOCKO", "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        })
        with connection.getresponse() as response:
            if response.status == 404:
                return "none", "", "", None
            if response.status in (403, 429):
                raise ReleaseRateLimit
            if response.status != 200:
                raise HTTPException
            limit = RELEASE_LIMIT*(20 if beta else 1)
            raw = response.read(limit + 1)
            if len(raw) > limit:
                raise ValueError
            record = json.loads(raw.decode("utf-8"))
            if beta:
                if not isinstance(record, list) or len(record) > 20:
                    raise ValueError
                candidates = {}
                for item in record:
                    try:
                        candidates[release_version(item, True)] = item
                    except ValueError:
                        continue
                if not candidates:
                    return "none", "", "", None
                record = candidates[max(candidates)]
            return release_asset(record, channel, beta)
    finally:
        connection.close()


class ReleaseCheck:
    """Cache per channel. Installation always requires a fresh, matching offer."""
    def __init__(self, root):
        self.channel = installation_format(root)
        self.beta = False
        self.lock = threading.RLock()
        self.expires = 0.0
        self.url = None
        self.result = {}
        self.job = {}

    def check(self, beta=False):
        with self.lock:
            if self.job.get("state") in ("loading", "installed"):
                return self.job
            if self.beta == beta and time.monotonic() < self.expires:
                return self.result
            self.beta = beta
            ttl = UPDATE_TTL
            self.url = None
            try:
                state, version, kind, self.url = latest_release(self.channel, beta)
                self.result = {"ok": True, "state": state, "version": version, "format": kind}
            except (OSError, HTTPException, ValueError, RecursionError) as exc:
                if isinstance(exc, ReleaseRateLimit):
                    ttl = 3600
                    error = "GitHub hat die Abfrage begrenzt. Bitte in einer Stunde erneut prüfen."
                elif isinstance(exc, (ValueError, RecursionError)):
                    error = "Ungültige GitHub-Paketdaten oder fehlende Signatur."
                else:
                    ttl = 90
                    error = "GitHub ist nicht erreichbar. Bitte später erneut prüfen."
                self.result = {"ok": False, "state": "error", "version": "", "format": "", "error": error}
            self.expires = time.monotonic() + ttl
            return self.result

    def start(self, version, beta):
        with self.lock:
            if self.job.get("state") in ("loading", "installed"):
                return 409, {"ok": False, "error": "Das Update wurde bereits gestartet."}
            offered = self.url
            if (not offered or beta != self.beta or self.result.get("version") != version
                    or self.check(beta).get("state") != "available" or self.url != offered):
                return 400, {"ok": False, "error": "Bitte zuerst erneut nach einer Aktualisierung suchen."}
            self.job = {"ok": True, "state": "loading", "message": "Paket wird vorbereitet …"}
            # Keep the process alive through the package manager transaction.
            threading.Thread(target=self._install, args=(version, offered), daemon=False).start()
            return 202, self.job

    def _install(self, version, url):
        def progress(message):
            with self.lock:
                self.job = {"ok": True, "state": "loading", "message": message}

        try:
            import secureupdate
            try:
                secureupdate.install(self.channel, version, url, progress)
                result = {"ok": True, "state": "installed", "version": version,
                          "message": f"ZOCKO {version} ist installiert. Starte die App neu."}
            except secureupdate.UpdateError as error:
                result = {"ok": False, "state": "error", "error": str(error)}
        except (OSError, HTTPException, ValueError, ImportError, subprocess.SubprocessError, RuntimeError):
            result = {"ok": False, "state": "error",
                      "error": "Update fehlgeschlagen. Prüfe Verbindung, Speicher und Paketverwaltung."}
        with self.lock:
            self.job = result
            self.url = None
            self.expires = 0


class Server(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, web=WEB, port=PORT, config=SD_CONFIG):
        self.web = web.resolve()
        self.stop_requested = threading.Event()
        self.next_launch = 0.0
        self.lock = threading.Lock()
        self.android_ids = None  # Disabled unless explicitly granted for this launcher session.
        self.update = ReleaseCheck(self.web.parent)
        self.session = "/" + secrets.token_urlsafe(32) + "/"
        super().__init__(("127.0.0.1", port), Handler)
        self.host = f"127.0.0.1:{self.server_port}"
        self.origin = "http://" + self.host
        self.sd = SDLibrary(config)
        self.cover_indexes = ({}, {})
        self.cover_slots = threading.BoundedSemaphore(2)
        self.pc = PCSetup(sys.modules[__name__])
        self.wine = WineGames(sys.modules[__name__])

    def android_inventory(self):
        previous = self.android_ids
        inventory = waydroid_inventory(waydroid_client())
        if previous is not None and not inventory["androidRuntime"]:
            with self.lock:
                if self.android_ids is previous:
                    self.android_ids = None
        inventory["androidAppsEnabled"] = self.android_ids is not None
        return inventory

    def android_apps(self, enabled):
        with self.lock:
            if enabled is False:
                self.android_ids = None
            if enabled is not True and self.android_ids is None:
                return 200, {"ok": True, "enabled": False, "apps": []}
            self.android_ids, apps = waydroid_user_apps(self.android_ids or {})
            if self.android_ids is None:
                return 503, {"ok": False, "enabled": False, "apps": [], "error": "Waydroid ist nicht bereit."}
            return 200, {"ok": True, "enabled": True, "apps": apps}

    def rom_cover(self, key):
        local, card = self.cover_indexes
        if key in local and local.root == ROM_HOME:
            return local.cover(key)
        if key in card and card is self.sd.snapshot()[1]:
            image = card.cover(key)
            if card is self.sd.snapshot()[1]:
                return image
        return ""

    def server_close(self):
        if hasattr(self, "sd"):
            self.sd.close()
        super().server_close()


def single_field(pairs, field):
    # JSON's default last-key-wins behaviour would silently accept two URLs or IDs.
    if len(pairs) != 1 or pairs[0][0] != field:
        raise ValueError("Ungültige Anfrage")
    return dict(pairs)


class Handler(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(4)

    def log_message(self, *args):
        # A session URL must not be copied to logs.
        pass

    def reply(self, status, payload, mime=None):
        if mime is None:
            payload = json.dumps(payload).encode()
            mime = "application/json"
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", CSP)
        self.end_headers()
        self.wfile.write(payload)

    def error(self, code, message):
        self.reply(code, {"ok": False, "error": message})

    def authorized(self):
        origins = self.headers.get_all("Origin", [])
        return (self.headers.get_all("Host") == [self.server.host]
                and (origins == [self.server.origin] or (self.command == "GET" and not origins))
                and self.headers.get("Sec-Fetch-Site") in (None, "none", "same-origin")
                and self.path.startswith(self.server.session))

    def do_GET(self):
        if not self.authorized():
            return self.error(403, "Zugriff verweigert")
        route = self.path[len(self.server.session):].partition("?")[0]
        if route in ("api/update", "api/update-beta"):
            return self.reply(200, self.server.update.check(route == "api/update-beta"))
        if route == "api/update-status":
            return self.reply(200, self.server.update.job)
        if route == "api/sd":
            return self.reply(200, {"ok": True, "sd": self.server.sd.snapshot()[0]})
        if route in ("api/pc", "api/wine"):
            service = self.server.pc if route == "api/pc" else self.server.wine
            return self.reply(200, {"ok": True, **service.status()})
        if route == "api/apps":
            apps, client, heroic_client = app_inventory()
            device = hardware_info()
            steam = steam_games(client) if client and device["arch"] == "x86_64" else {}
            heroic, wine = {}, []
            if device["arch"] == "x86_64":
                heroic = heroicgames.games(heroic_client)
                if self.server.wine.games:
                    wine = [g for g in self.server.wine.status()["games"] if g["ready"]]
            found, truncated = scan_games()
            sd, card, partial = self.server.sd.snapshot()
            self.server.cover_indexes = found, card
            games = [{"id": key, "system": system_key(path.parts[0]), "name": path.stem[:128],
                      "source": kind, "ext": path.suffix[1:].lower(), "internal": internal_cart(path)}
                     for kind, library in (("local", found), ("sd", card)) for key, path in library.items()]
            games.sort(key=lambda game: game["name"].casefold())
            return self.reply(200, {"ok": True, "platform": "linux", "apps": apps, "hardware": device,
                                    "consoleSession": console_session(),
                                    "steamGames": sorted(steam.values(), key=lambda row: row["name"].casefold()),
                                    "heroicGames": sorted(heroic.values(), key=lambda row: row["name"].casefold()),
                                    **self.server.android_inventory(),
                                    "wineGames": wine,
                                    "sd": sd, "games": games, "gamesTruncated": truncated or partial})
        try:
            path = (self.server.web / unquote(route or "index.html")).resolve()
            mime = TYPES.get(path.suffix.lower())
            if path.is_relative_to(self.server.web) and mime and path.is_file():
                return self.reply(200, path.read_bytes(), mime)
        except (ValueError, RuntimeError, OSError):
            pass
        self.error(404, "Datei nicht gefunden")

    def do_POST(self):
        if not self.authorized():
            return self.error(403, "Zugriff verweigert")
        if self.headers.get_content_type() != "application/json" or "Transfer-Encoding" in self.headers:
            return self.error(415, "JSON erforderlich")
        route = self.path[len(self.server.session):]
        limit = 4096 if route == "api/browser" else 512
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= limit or len(self.headers.get_all("Content-Length")) != 1:
                return self.error(400, "Ungültige Länge")
            field = {"api/browser": "url", "api/rom-cover": "id", "api/launch": "id",
                     "api/android-apps": "enabled"}.get(route)
            data = json.loads(self.rfile.read(size).decode("utf-8"),
                              object_pairs_hook=(lambda pairs: {} if not pairs and field == "enabled"
                                                 else single_field(pairs, field)) if field else None)
        except (ValueError, OSError, RecursionError):
            return self.error(400, "Ungültiges JSON")
        if route == "api/android-apps":
            if not isinstance(data, dict) or ("enabled" in data and not isinstance(data["enabled"], bool)):
                return self.error(400, "Ungültige Freigabe")
            return self.reply(*self.server.android_apps(data.get("enabled")))
        if route == "api/exit" and data == {}:
            self.reply(200, {"ok": True})
            self.server.stop_requested.set()
            return
        if not isinstance(data, dict) or not all(isinstance(s, str) for s in data.values()):
            return self.error(400, "Ungültige Aktion")
        if route == "api/rom-cover":
            if set(data) != {"id"} or not re.fullmatch(r"rom:[0-9a-f]{32}", data["id"]):
                return self.error(400, "Ungültige Spielkennung")
            with self.server.cover_slots:
                return self.reply(200, {"ok": True, "image": self.server.rom_cover(data["id"])})
        if route in ("api/pc", "api/wine") and set(data) == {"action"}:
            service = self.server.pc if route == "api/pc" else self.server.wine
            try:
                status = service.start(data["action"])
            except ValueError as exc:
                return self.error(400, str(exc))
            except (OSError, RuntimeError):
                return self.error(503, "Der Desktop konnte den Vorgang nicht starten.")
            return self.reply(200, {"ok": True, **status})
        if route == "api/sd" and set(data) == {"action"}:
            try:
                self.server.sd.action(data["action"])
            except ValueError as exc:
                return self.error(400, str(exc))
            except OSError:
                return self.error(503, "Ordnerauswahl oder Speichern der Verknüpfung fehlgeschlagen.")
            return self.reply(200, {"ok": True, "sd": self.server.sd.snapshot()[0]})
        if route == "api/update-open" and set(data) in ({"version"}, {"version", "channel"}):
            channel = data.get("channel", "stable")
            if channel not in ("stable", "beta"):
                return self.error(400, "Ungültiger Updatekanal")
            code, result = self.server.update.start(data["version"], channel == "beta")
            return self.reply(code, result)
        with self.server.lock:
            if route != "api/cart" and time.monotonic() < self.server.next_launch:
                return self.error(429, "Bitte kurz warten")
            if route == "api/browser" and set(data) == {"url"}:
                try:
                    argv = browser_window(data["url"])
                except ValueError as exc:
                    return self.error(400, str(exc))
                except FileNotFoundError as exc:
                    return self.error(404, str(exc))
            elif route == "api/launch" and set(data) == {"id"}:
                app = data["id"]
                if app.startswith("screen:"):
                    try:
                        argv = stream_window(app.partition(":")[2])
                    except ValueError as exc:
                        return self.error(400, str(exc))
                elif app.startswith("protondb:"):
                    game = APPS.get(app.partition(":")[2], {})
                    number = game.get("steamId")
                    if not steam_id(number) or hardware_info()["arch"] != "x86_64":
                        return self.error(400, "Unbekanntes PC-Spiel.")
                    opener = executable("xdg-open")
                    argv = [opener, "https://www.protondb.com/app/" + number] if opener else None
                elif app.startswith(("waydroid:", "wayapp:")):
                    provider, _, key = app.partition(":")
                    if provider == "wayapp":
                        package = (self.server.android_ids or {}).get(key)
                        if package is None:
                            return self.error(404, "Die Android-App ist nicht mehr freigegeben.")
                    elif key in waydroid_catalog():
                        package = key
                    else:
                        return self.error(400, "Unbekannte Android-App.")
                    client = waydroid_client()
                    available = waydroid_launchable(client)
                    if not available or package not in available:
                        if not available:
                            self.server.android_ids = None
                        elif provider == "wayapp":
                            self.server.android_ids.pop(key, None)
                        return self.error(404, "Prüfe die Waydroid-Sitzung und die Installation der App.")
                    argv = [client, "app", "launch", package]
                elif app.startswith("heroic:"):
                    if hardware_info()["arch"] != "x86_64":
                        return self.error(400, "Heroic benötigt hier einen Linux-PC mit x86-64.")
                    try:
                        argv = heroicgames.command(native_command("app_heroic"), app)
                    except ValueError as exc:
                        return self.error(400, str(exc))
                    except FileNotFoundError as exc:
                        return self.error(404, str(exc))
                elif app.startswith(("steam:", "install:")):
                    try:
                        argv = steam_command(app)
                    except ValueError as exc:
                        return self.error(400, str(exc))
                    except FileNotFoundError as exc:
                        return self.error(404, str(exc))
                else:
                    if app not in APPS and app not in WEB_URLS and not SETUPS.get(app):
                        return self.error(400, "Unbekannte App")
                    argv = command(app)
                    if app == "mednafen" and not argv:
                        return self.error(404, "Wähle ein Spiel in der Bibliothek oder installiere Mednaffe für die Einstellungen.")
                if not argv:
                    return self.error(404, "App oder Browserstarter fehlt")
            elif route == "api/folder" and set(data) == {"system"} and data["system"] in SYSTEMS:
                opener = executable("xdg-open")
                if not opener:
                    return self.error(404, "Zum Öffnen von Ordnern fehlt xdg-open.")
                try:
                    with directory(ROM_HOME / data["system"], create=True):
                        argv = [opener, str(ROM_HOME / data["system"])]
                except (ValueError, OSError):
                    return self.error(400, "Ordner nicht zugänglich. Prüfe Rechte und Verknüpfungen.")
            elif ((route == "api/rom" and set(data) in ({"id", "emulator"}, {"id", "emulator", "core"}))
                  or (route == "api/cart" and set(data) == {"id"})):
                try:
                    if route == "api/rom" and data["id"] in STARTERS:
                        root, entry = starter_game(self.server.web, data["id"])
                    elif re.fullmatch(r"rom:[0-9a-f]{32}", data["id"]):
                        root, entry = self.server.sd.lookup(data["id"])
                        if not entry:
                            root, entry = ROM_HOME, scan_games()[0].get(data["id"])
                        if not entry:
                            return self.error(404, "Spiel nicht gefunden. Bitte die Bibliothek neu laden.")
                    else:
                        return self.error(400, "Ungültige Spielkennung")
                    if route == "api/cart":
                        return self.reply(200, {"ok": True, "data": read_cart(root, entry)})
                    game = root / entry
                    with directory(game.parent) as fd:
                        info = os.stat(game.name, dir_fd=fd, follow_symlinks=False)
                        if not stat.S_ISREG(info.st_mode):
                            return self.error(404, "Spiel nicht mehr verfügbar.")
                    argv = rom_command(entry, data["emulator"], root, data.get("core"))
                except ValueError as exc:
                    return self.error(400, str(exc))
                except (RuntimeError, OSError):
                    return self.error(404, "Spiel oder Emulator nicht mehr verfügbar.")
            else:
                return self.error(400, "Ungültige Aktion")
            try:
                launch(argv)
            except OSError:
                return self.error(503, "Start fehlgeschlagen")
            self.server.next_launch = time.monotonic() + 1
        self.reply(200, {"ok": True})


def chromium_profile():
    browser = executable("chromium", "chromium-browser")
    snap = Path("/snap/bin/chromium")
    if (not browser or browser == "/usr/bin/chromium-browser") and snap.is_file() and os.access(snap, os.X_OK):
        return str(snap), Path.home() / "snap/chromium/common/zocko-profile"
    return browser, PROFILE


def main():
    parser = argparse.ArgumentParser(description="ZOCKO auf dem Linux-Desktop starten")
    parser.add_argument("--windowed", action="store_true", help="Im Fenster starten")
    media = parser.add_mutually_exclusive_group()
    media.add_argument("--sd-folder", type=Path, help="SD-Ordner mit den Systemordnern verknüpfen")
    media.add_argument("--forget-sd", action="store_true", help="SD-Verknüpfung entfernen und beenden")
    args = parser.parse_args()
    if os.getuid() == 0:
        sys.exit("Bitte als normaler Desktop-Benutzer starten.")
    try:
        if args.forget_sd:
            save_folder(SD_CONFIG, None)
            return
        if args.sd_folder is not None:
            root = check_folder(args.sd_folder.expanduser().absolute())
            with directory(root):
                save_folder(SD_CONFIG, root)
    except (ValueError, OSError):
        sys.exit("SD-Verknüpfung fehlgeschlagen. Prüfe Ordner, Zugriffsrechte und Verknüpfungen.")
    if not (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY")):
        sys.exit("Bitte in einer grafischen Desktop-Sitzung starten.")
    browser, profile = chromium_profile()
    if not browser or not (WEB / "index.html").is_file():
        sys.exit("Chromium oder web/index.html fehlt.")
    profile.mkdir(mode=0o700, parents=True, exist_ok=True)
    try:
        server = Server()
    except OSError as exc:
        sys.exit(f"Port {PORT} belegt oder nicht verfügbar. Läuft ZOCKO schon? {exc}")
    with server:
        args_browser = [browser, "--user-data-dir=" + str(profile), "--no-first-run",
                        "--no-default-browser-check", "--disable-session-crashed-bubble",
                        "--app=" + server.origin + server.session]
        if console_session():
            args_browser.extend(["--class=ZockoConsole", "--ozone-platform=x11"])
        if not args.windowed:
            args_browser.append("--kiosk")
        with subprocess.Popen(args_browser) as chrome:
            for sig in (signal.SIGTERM, signal.SIGINT):
                signal.signal(sig, lambda *_: server.stop_requested.set())
            server.timeout = 0.2
            try:
                while chrome.poll() is None and not server.stop_requested.is_set():
                    server.handle_request()
            finally:
                if chrome.poll() is None:
                    chrome.terminate()
                    try:
                        chrome.wait(timeout=8)
                    except subprocess.TimeoutExpired:
                        chrome.kill()


if __name__ == "__main__":
    main()
