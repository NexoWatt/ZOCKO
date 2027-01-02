"""Install OS titles and signed studio games into the user's ext4 partition, never the OS.

Alpine verifies both repositories and packages. PortMaster games use a pinned
release archive and the Alpine LÖVE runtime, never an upstream shell launcher.
ZOCKO titles use separate, hash-pinned, architecture-specific local packages.
All commands originate here, only a catalogue ID crosses the UI boundary.
"""
from dataclasses import dataclass
import hashlib
import http.client
import os
from pathlib import Path
import re
import select
import shutil
import signal
import subprocess
import sys
import threading
import time
import urllib.request
import zipfile

from types import ModuleType
import zocko_games
import aschorbit
import studio_games

HOME = Path.home()
STORE = HOME / ".local/share/zocko-native"
APK = Path("/sbin/apk")
KEYS = Path("/etc/apk/keys")
ALPINE = "https://dl-cdn.alpinelinux.org/alpine/v3.25"
PORTS = "https://github.com/PortsMaster/PortMaster-New/releases/download"
MIB = 1024 ** 2
INSTALL_NICE = 5
MACHINES = {"aarch64": 183, "x86_64": 62}


@dataclass(frozen=True)
class Game:
    name: str
    detail: str
    mb: int  # Free space budget, including dependencies and unpacking
    packages: tuple
    executable: str
    data: str
    size: int = 0
    digest: str = ""
    release: str = ""
    payload: str = ""
    archive: str = ""
    # Only signed OS code can register a native package reader and access tier.
    distribution: ModuleType | studio_games.Product | None = None
    premium_required: bool = False


def _port(name, detail, size, digest, release="2025-08-14_1207", payload="", archive=""):
    return Game(name, detail, 320 + 2 * (size // MIB), ("love",), "love", "game.love",
                size, digest, release, payload, archive)


KIPU = Game("Kipu & Taro – Die Windinseln", "Jump ’n’ Run · 1–2 Spieler · Gamepad oder Tastatur",
            256, (), zocko_games.LAUNCHER, "game", distribution=zocko_games)


# Sizes and SHA-256 from the official release's asset metadata. Only these
# self-contained LÖVE 11.5 ports have a matching launch recipe here.
GAMES = {
    "kipu": KIPU,
    "aschorbit": Game("ASCHORBIT", "3D-Shooter · USB-Test · 1–2 Spieler",
                      224, (), aschorbit.LAUNCHER, "ASCHORBIT.pck", distribution=aschorbit, premium_required=True),
    "supertux": Game("SuperTux", "Jump ’n’ Run · Gamepad oder Tastatur", 640,
                     ("supertux",), "supertux2", "usr/share/games/supertux2"),
    "supertuxkart": Game("SuperTuxKart", "Kartrennen · Gamepad oder Tastatur", 1600,
                         ("supertuxkart",), "supertuxkart", "usr/share/supertuxkart/data"),
    "openttd": Game("OpenTTD", "Transport und Aufbau · Maus und Tastatur", 480,
                    ("openttd", "openttd-lang", "openttd-opengfx"), "openttd", "usr/share/games/openttd"),
    "luanti": Game("Luanti", "Blockwelten · Spiel nach dem Start unter „Inhalte“ laden · Maus und Tastatur",
                   512, ("luanti", "luanti-lang"), "luanti", "usr/share/luanti/builtin"),
    "wesnoth": Game("The Battle for Wesnoth", "Fantasy-Rundenstrategie · Maus und Tastatur",
                    1280, ("wesnoth",), "wesnoth", "usr/share/wesnoth"),
    "pingus": Game("Pingus", "Pinguin-Rätsel · Maus und Tastatur",
                   384, ("pingus",), "pingus.bin", "usr/share/pingus"),
    "mrrescue": _port("Mr. Rescue", "Feuerwehr-Arcade · Gamepad oder Tastatur", 12018785,
                      "a62874edf1247b6d14e26cab22f9bc3dea6c1448607cbda6f62512bf165f4423"),
    "maxdownforce": _port("Max Downforce", "Arcade-Rennen gegen die Uhr · Tastatur", 24294512,
                          "941867bcef45c1582ca6bbb5c8c0aa2c62a3ccdaed27c4252afeaa6e98adce9a"),
    "geometrystrike": _port("Geometry Strike", "Weltraum-Arcade · Tastatur", 8881590,
                            "9311e7b3ec2948f41579e7fe76c8200ff63d1f101369cc8855e5d3361f6e2631"),
    "bytepath": _port("BYTEPATH", "Arcade mit Fähigkeitenbaum · Tastatur", 56749561,
                      "f4062f78bcfb5edeffd76acbba456fac6b0a939b2af5c849e617b1a6cf07c1f0"),
    "goinghomerevisited": _port("Going Home Revisited", "Erkundung und Geschichte · Tastatur", 6235832,
                               "c5bbdc3dd687ec0036c6a0bbde784a56b44c16816277068d214a8f38aca102c1"),
    "guessword": _port("Guess Word", "Wörter raten", 375043,
        "f36e72db4d17c01ab3ee01372845158b4524d0e240777674b3f1e6decaf94e4b",
        "2026-12-19_2234", "guessword/gamedata/"),
    "goldminer": _port("Gold Miner", "Goldsuche auf Zeit", 1686437,
        "16fa0b1cf8ce9dcf190a902329ed13485ea7f5ddbee5552df55ef8d710578c19",
        "2026-12-13_2238", "goldminer/gamedata/"),
    "gonefishing": _port("Gone Fishing", "Angeln in Pixelwelten", 66877262,
        "b548e3d1ecb25608af4f41e5afd407aec69045bcacf31a1b59b11b4e5a1097b2",
        "2026-11-02_1442", "gonefishing/gonefishing.love"),
    "linovictus": _port("Linovictus: Portable Edition", "Weltraum-Arcade", 35116489,
        "dd28099e4140338cd7fc692999dadac1f963c60455f2f5a7c921233069d4aa6e",
        "2026-10-24_2025", "linovictus/linovictus.love"),
    "iyfct": _port("In Your Face City Trains", "Hindernislauf am Bahnsteig", 1777978,
        "4ab05a0eba9b21ea0382091d7b312a62ac47b044af0c2e95bd9244003836400c",
        "2026-10-17_2016", "iyfct/gamedata/"),
    "dinolove2d": _port("Dino Love2D", "Dinosaurier-Lauf", 49297,
        "d2812a897a854cef5ebd7638389504208f71f0c28eda5143381f4c906ac6916d",
        "2026-10-05_1447", "dinolove2d/Dino-Love2D.love"),
    "thehermetictower": _port("The Hermetic Tower", "Fantasy-Abenteuer", 16743539,
        "b6db0446b0423328473dd2e08f7e0207955caf6833c411bd53c6f01091116238",
        "2026-09-23_2213", "thehermetictower/thehermetictower.love"),
    "copter": _port("Copter", "Hubschrauber-Arcade", 4940097,
        "fd778525bf65eaeb563ee35fc49ed0f932997b91f06a00a0910bdc54313c9116",
        "2026-09-18_0145", "copter/copter.love"),
    "emojimerge": _port("Emoji Merge", "Emoji-Puzzle", 4998755,
        "7504a9d85b7adc4615a8792279b3797ee19d1e070fce33db2a6a0dcf65ec8263",
        "2026-08-13_2211", "emojimerge/emojimerge.love"),
    "labyrinthoflegendaryloot": _port("Labyrinth of Legendary Loot", "Rundenbasiertes Dungeon-Abenteuer", 48010497,
        "4a3b96e7885bd3e49f6c4acab036e381fac8fef8940cc0b853e2c96aef76115e",
        "2026-08-13_2211", "labyrinthoflegendaryloot/gamedata/LabyrinthOfLegendaryLoot-1.12.love"),
    "leadhaul": _port("Lead Haul", "Action aus der Ego-Perspektive", 7231687,
        "d746cb49bc0d02fac15a79dff193ec85d9cd3ab27059c8d23161d16dd3ed5cc8",
        "2026-05-14_1654", "leadhaul/leadhaul.love"),
    "100liljumps": _port("100 Lil Jumps", "Geschicklichkeit mit 100 Sprüngen", 87022919,
        "7e28ca7d8a37d8e6f77100a9a34a6d3f87d5de47c16e3b1891179617207afc99",
        "2025-12-24_0552", "100liljumps/100liljumps.love"),
    "runmaverick": _port("Run Maverick, Run!", "Hindernislauf", 3244700,
        "3157c74b03effbdd64e0c3c7d7303509cc3d908fad91292e7df2b96c24611320",
        "2025-10-04_1030", "runmaverick/gamedata/runmaverick.love"),
    "bananaduck": _port("Banana Duck", "Plattform-Abenteuer", 5034424,
        "da24aa9a273071ffc44cd1fba91bd6a6b4aaf5c46f6a33806de6d2e7bef7eb4f",
        "2025-08-14_1207", "bananaduck/game/", "banana.duck"),
    "justanotherpong": _port("Just Another Pong", "Tischtennis-Arcade", 1473124,
        "67ff1ac29b106e1b1e76de8fd77eba7c3159028f78dca3f94129564f6620f925",
        "2025-08-14_1207", "justanotherpong/gamedata/just-another-pong.love"),
    "roadinvaders": _port("Road Invaders", "Rennspiel und Puzzle", 4266289,
        "182efd7e74ad7083591e46ab3b84ec454f201e0737b2ed56e9859bf4fe61a6f3",
        "2025-08-14_1207", "roadinvaders/game/", "road.invaders"),
    "curseofthearrow": _port("Curse of the Arrow", "Abenteuer mit Bogen", 24702539,
        "3285f104f2d1e09639ee1b3b15d8b361cc1549ad1d0b3b4b062eb06ec48fb80c",
        "2025-07-27_0947", "curseofthearrow/gamedata/"),
    "clockwind": _port("Clockwind", "Zeitreise-Puzzle", 406000,
        "3cff32bb2a22eaf3067899638327b1a98881d6576b145798f90302bd26049fe0",
        "2025-07-24_0745", "clockwind/gamedata/"),
    "nova_pinball": _port("Nova Pinball", "Flipper", 15076658,
        "7f948eb0cd857315f10a1ad082e413c612696da4810e82fb3563b06b42cadb08",
        "2025-07-24_0745", "nova_pinball/game/"),
    "paused": _port("PAUSED", "Physik-Puzzle", 7197946,
        "6291acd7c60765b0d18e0bc92657e523dd8019aa990f951f3b25b5c14b1dfd34",
        "2025-07-24_0745", "paused/game/"),
}

_lock = threading.Lock()
_cancel = threading.Event()
_state = dict(busy=False, current="", progress=0, message="")


class Failure(Exception):
    """Only these messages are safe for the menu."""


def _check():
    if _cancel.is_set():
        raise Failure("Installation abgebrochen.")


def _progress(value, message):
    with _lock:
        _state.update(progress=value, message=message)


def _packages(game, root, arch):
    # The OS ships the same keys used by its builder. Never consult a
    # user-writable repositories file or request installation scripts.
    argv = [str(APK), "--root", str(root), "--arch", arch, "--keys-dir", str(KEYS),
            "--repositories-file", "/dev/null", "--repository", ALPINE + "/main",
            "--repository", ALPINE + "/community", "--no-cache", "--no-scripts",
            "--progress-fd", "1", "add", "--usermode", "--initdb", *game.packages]
    end = 72 if game.digest else 98
    _progress(1, "Signierte Paketlisten werden geladen …")
    with subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, env={"PATH": "/usr/sbin:/usr/bin:/sbin:/bin",
                                                       "LC_ALL": "C"}) as proc:
        pending = b""
        errors = b""
        last = time.monotonic()
        try:
            while True:
                _check()
                if time.monotonic() - last > 180:
                    raise Failure("Kein Downloadfortschritt seit drei Minuten. Bitte erneut versuchen.")
                if not select.select([proc.stdout], [], [], 0.3)[0]:
                    continue
                chunk = os.read(proc.stdout.fileno(), 65536)
                if not chunk:
                    break
                last = time.monotonic()
                lines = (pending + chunk).split(b"\n")
                pending = lines.pop()[-512:]
                for line in lines:
                    match = re.match(rb"^(\d{1,20})/([1-9]\d{0,19})(?: |$)", line)
                    if match:
                        done, total = map(int, match.groups())
                        _progress(min(end, 2 + done * (end - 2) // total),
                                  "Spiel und Bibliotheken werden installiert …")
                    else:
                        errors = (errors + line.lower())[-4096:]
            if proc.wait(timeout=10):
                if b"no space" in errors:
                    raise Failure("Zu wenig Speicher auf der Datenpartition.")
                if b"signature" in errors or b"untrusted" in errors:
                    raise Failure("Alpine-Signatur ungültig. Installation verworfen.")
                raise Failure("Alpine konnte die Spielpakete nicht laden oder prüfen. Bitte erneut versuchen.")
        finally:
            if proc.poll() is None:
                proc.kill()


def _pack_love(source, prefix, destination):
    """Repackage only the audited game directory. No files are extracted."""
    seen = set()
    total = 0
    with zipfile.ZipFile(destination, "x", zipfile.ZIP_DEFLATED, compresslevel=1) as output:
        for item in source.infolist():
            _check()
            if not item.filename.startswith(prefix) or item.is_dir():
                continue
            name = item.filename[len(prefix):]
            total += item.file_size
            if (total > 128 * MIB or len(seen) >= 8192 or name in seen or "\\" in name
                    or any(part in ("", ".", "..") for part in name.split("/"))
                    or (item.external_attr >> 16) & 0o170000 == 0o120000
                    or name.lower().endswith((".sh", ".dll", ".exe", ".so", ".dylib"))):
                raise Failure("Unerwarteter Inhalt im PortMaster-Archiv.")
            seen.add(name)
            with source.open(item) as src, output.open(name, "w") as out:
                shutil.copyfileobj(src, out, length=256 * 1024)
        if "main.lua" not in seen:
            raise Failure("Spieldaten fehlen.")


def _download_port(key, game, root):
    _progress(73, "PortMaster-Spiel wird geladen …")
    archive = root / "port.zip"
    digest = hashlib.sha256()
    count = 0
    url = f"{PORTS}/{game.release}/{game.archive or key}.zip"
    with urllib.request.urlopen(url, timeout=30) as response, archive.open("xb") as out:
        while True:
            _check()
            chunk = response.read(256 * 1024)
            if not chunk:
                break
            count += len(chunk)
            if count > game.size:
                raise Failure("PortMaster-Dateigröße stimmt nicht.")
            out.write(chunk)
            digest.update(chunk)
            _progress(73 + count * 24 // game.size, "PortMaster-Spiel wird geladen …")
    if count != game.size or digest.hexdigest() != game.digest:
        raise Failure("PortMaster-Download unvollständig oder Prüfsumme falsch.")
    # Keep only game data. Never extract paths or run .sh files from the ZIP.
    with zipfile.ZipFile(archive) as source:
        if game.payload.endswith("/"):
            _pack_love(source, game.payload, root / game.data)
        else:
            member = source.getinfo(game.payload or f"{key}/{key}.love")
            if not 0 < member.file_size <= 128 * MIB:
                raise Failure("Ungültige Spieldatei.")
            with source.open(member) as data, (root / game.data).open("xb") as out:
                shutil.copyfileobj(data, out, length=256 * 1024)
    archive.unlink()


def _executable(game, root):
    if game.distribution is not None:
        return root / game.executable
    # OpenTTD also searches its binary's directory for lang/ and data/.
    directory = game.data if game.executable == "openttd" else "usr/bin"
    return root / directory / game.executable


def _openttd_icu(root):
    # Alpine installs ICU data in a versioned directory. The read-only OS
    # can have a different ICU version after a slot switch.
    for lib in (root / "usr/lib").glob("libicuuc.so.*.*"):
        version = lib.name.removeprefix("libicuuc.so.")
        if re.fullmatch(r"[0-9]+[.][0-9]+", version):
            folder = root / "usr/share/icu" / version
            data = folder / ("icudt" + version.split(".")[0] + "l.dat")
            if data.is_file() and data.resolve() == data:
                return folder


def _valid(game, root, arch):
    try:
        if game.distribution is not None:
            return game.distribution.valid(root, arch, MACHINES[arch])
        exe = _executable(game, root)
        data = root / game.data
        if (exe.resolve(strict=True) != exe or not exe.is_file() or not os.access(exe, os.X_OK)
                or data.resolve(strict=True) != data
                or not (data.is_file() if game.digest else data.is_dir())):
            return False
        if game.executable == "openttd":
            # A hard link alone is not a playable installation.
            for asset in ("lang/english.lng", "baseset/openttd.grf", "data/opengfx.obg", "data/ogfx1_base.grf"):
                path = data / asset
                if not path.is_file() or path.resolve() != path or not path.stat().st_size:
                    return False
        with exe.open("rb") as stream:
            header = stream.read(20)
        return header[:6] == b"\x7fELF\x02\x01" and int.from_bytes(header[18:20], "little") == MACHINES[arch]
    except (OSError, RuntimeError):
        return False


def _argv(game, root):
    if isinstance(game.distribution, studio_games.Product):
        return game.distribution.argv(root)
    if game.distribution is aschorbit:
        return aschorbit.command(root, root.parent.name)
    if game.distribution is not None:
        return [str(_executable(game, root))]
    args = ["/bin/busybox", "env", f"LD_LIBRARY_PATH={root}/usr/lib:{root}/lib"]
    if game.executable == "openttd":
        # libpulse normally looks in the system's /usr/lib/pulseaudio.
        args[-1] += f":{root}/usr/lib/pulseaudio"
        icu = _openttd_icu(root)
        if icu:
            args.append(f"ICU_DATA={icu}")
    if game.executable == "supertuxkart":
        args.append(f"SUPERTUXKART_DATADIR={root}/usr/share/supertuxkart")
    args.append(str(_executable(game, root)))
    if game.digest:
        args.append(str(root / game.data))
    elif game.executable == "supertux2":
        args.extend(["--fullscreen", "--datadir", str(root / game.data)])
    elif game.executable == "supertuxkart":
        args.append("--fullscreen")
    elif game.executable == "wesnoth":
        args.extend(["--data-dir", str(root / game.data)])
    elif game.executable == "pingus.bin":
        args.extend(["--datadir", str(root / game.data)])
    return args


def _worker(key, game, target, arch, remove, download=False):
    stage = target.with_suffix(".partial")
    message = "Installation fehlgeschlagen."
    progress = 0
    try:
        target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        if stage.is_dir():
            shutil.rmtree(stage)
        if remove:
            if target.is_dir():
                target.rename(stage)
            message = f"{game.name} entfernt. Spielstände bleiben erhalten."
        else:
            stage.mkdir(mode=0o700)
            # On Linux only this short-lived installer and its apk child
            # inherit the lower priority. Games launch on a separate path.
            if sys.platform == "linux" and threading.current_thread() is not threading.main_thread():
                try:
                    if os.getpriority(os.PRIO_PROCESS, 0) < INSTALL_NICE:
                        os.setpriority(os.PRIO_PROCESS, 0, INSTALL_NICE)
                except (AttributeError, OSError):
                    pass  # Scheduling is optional even on restricted systems.
            if game.distribution is not None:
                game.distribution.install(HOME, stage, arch, _check, _progress, download=download)
            else:
                _packages(game, stage, arch)
            _check()
            if game.digest:
                _download_port(key, game, stage)
            if key == "openttd":
                os.link(stage / "usr/bin/openttd", _executable(game, stage))
            if not _valid(game, stage, arch):
                raise Failure("Spiel oder Daten passen nicht zu diesem Gerät.")
            _check()
            if game.distribution is not None:
                update = target.exists()
                game.distribution.publish(stage, target, arch)
                message = (f"{game.name} wurde auf {game.distribution.VERSION} aktualisiert."
                           if update else f"{game.name} ist installiert.")
            else:
                stage.rename(target)
                message = f"{game.name} ist installiert."
        progress = 100
    except (Failure, zocko_games.InvalidPackage) as exc:
        message = str(exc)
    except (OSError, http.client.HTTPException, subprocess.SubprocessError, zipfile.BadZipFile, KeyError):
        message = ("Spiel konnte nicht entfernt werden." if remove else
                   "Download oder Speichern fehlgeschlagen. Bitte erneut versuchen.")
    finally:
        shutil.rmtree(stage, ignore_errors=True)
        with _lock:
            _state.update(busy=False, message=message, progress=progress)


def _running(game, target):
    if isinstance(game.distribution, studio_games.Product):
        return (studio_games.running(target) or
                (target.name == "aschorbit" and aschorbit.running(aschorbit.PORTABLE)))
    if game.distribution is aschorbit:
        return aschorbit.running(target) or aschorbit.running(aschorbit.PORTABLE)
    executables = {str(_executable(game, target))}
    if game.distribution is not None:
        # Spielen.sh replaces itself with the bundled runtime via exec.
        executables.update(map(str, game.distribution.runtimes(target)))
    for link in Path("/proc").glob("[0-9]*/exe"):
        try:
            if os.readlink(link) in executables:
                return True
        except OSError:
            pass
    return False


def _eligible(entry, allow_download):
    """Only newer production offers for an already installed, playable title."""
    if not (entry.get("source")=="ZOCKO" and entry.get("installed") and entry.get("updateAvailable")
            and entry.get("available") and entry.get("packageAvailable") and not entry.get("reason")
            and entry.get("entitled", True) is True and not entry.get("developerRequired")
            and entry.get("channel","release")=="release"):
        return False
    mode=entry.get("sourceMode")
    if mode not in ("cloud","local","usb","package"):
        return False
    if mode=="cloud" and (not allow_download or entry.get("premiumRequired")):
        return False
    if mode=="package" and not re.fullmatch(r"[a-f0-9]{64}",entry.get("packageToken") or ""):
        return False
    try:
        old, new = entry["installedVersion"], entry["version"]
        return (all(re.fullmatch(r"[0-9]{1,6}(?:[.][0-9]{1,6}){2}", v) for v in (old,new))
                and studio_games.number(new)>studio_games.number(old))
    except (ValueError,TypeError,KeyError):
        return False


def request(data):
    if type(data) is not dict or os.getuid() != 1000 or os.geteuid() != 1000:
        return {"ok": False}
    action, key = data.get("action"), data.get("id")
    if action=="native-update-next":
        if data not in ({"action":"native-update-next","confirm":"local"},
                        {"action":"native-update-next","confirm":"online"}):
            return {"ok":False}
        import game_sessions
        state=game_sessions.request({"action":"sessions"})
        if not state.get("ok") or state.get("sessions")!=[]:
            return {"ok":False,"error":"Spiel oder Browser aktiv. Aktualisierung zurückgestellt."}
    elif action in ("native-status", "native-cancel"):
        if set(data) != {"action"}:
            return {"ok": False}
    elif type(key) is not str or not (key in GAMES or studio_games.SLUG.fullmatch(key)):
        return {"ok": False}
    elif action == "native-play":
        if set(data) != {"action", "id"}:
            return {"ok": False}
    elif action == "native-install" and "token" in data:
        if (set(data) != {"action", "id", "confirm", "token"} or data["confirm"] != "yes"
                or type(data["token"]) is not str or not re.fullmatch("[0-9a-f]{64}", data["token"])):
            return {"ok": False}
    elif (action not in ("native-install", "native-remove") or set(data) != {"action", "id", "confirm"}
          or (data["confirm"] != "yes" and not (
              data["confirm"] == "download" and action == "native-install"
              and key in GAMES and GAMES[key].distribution is not None and not GAMES[key].premium_required))):
        return {"ok": False}

    arch = os.uname().machine
    if arch not in MACHINES:
        return {"ok": False, "error": "Für diesen Prozessor fehlen passende Spielpakete."}
    base = STORE / arch
    try:
        if base.resolve() != base:
            return {"ok": False, "error": "Ungültiger Spieleordner."}
        free = shutil.disk_usage(HOME).free // MIB
        ready = os.access(APK, os.X_OK) and any(KEYS.glob("*.pub"))
        with _lock:
            return _dispatch(action, key, arch, base, free, ready, data.get("confirm") in ("download","online"), data.get("token"))
    except (OSError, RuntimeError):
        return {"ok": False, "error": "Ungültiger Spieleordner."}


def _premium_access():
    # Local status only. KARDYRON also uses this for optional visual detail.
    # No checkout, claim or network request is initiated here.
    try:
        import premium_service
        result = premium_service.handle({"action": "premium-status"})
        return result.get("ok") is True and result.get("active") is True
    except (ImportError, OSError, ValueError, RuntimeError):
        return False


def _dispatch(action, key, arch, base, free, ready, download=False, token=None):
    catalogue, errors = studio_games.catalogue(base, arch, GAMES, Game)
    games = []
    entitled = None
    for slug, game in catalogue.items():
        path = base / slug
        stage = path.with_suffix(".partial")
        installed = _valid(game, path, arch)
        removable = (not path.is_symlink() and not stage.is_symlink()
                     and (path.is_dir() or stage.is_dir()))
        if game.distribution is not None:
            fields, package_error = game.distribution.status(HOME, path, arch)
        else:
            fields = dict(source="PortMaster" if game.digest else "Alpine Linux")
            package_error = ""
        reason = ""
        # For an older release availability describes the upgrade only.
        # Insufficient free space must not disable play or remove the library tile.
        if not installed or fields.get("updateAvailable"):
            if path.is_symlink() or stage.is_symlink():
                reason = "Ungültiger Spieleordner."
            elif path.exists() and not fields.get("updateAvailable"):
                reason = "Installation beschädigt. Bitte entfernen und erneut laden."
            elif game.distribution is None and not ready:
                reason = "Paketverwaltung oder Signaturschlüssel fehlen."
            elif free < game.mb:
                reason = f"{game.mb} MiB freier Speicher erforderlich."
            else:
                reason = package_error
        if game.distribution is aschorbit:
            # A temporary USB launch never consumes the install budget.
            fields.update(usbPlayable=not installed and fields["packageAvailable"],
                          installSpace=free >= game.mb)
        if isinstance(game.distribution, studio_games.Product):
            fields["installSpace"] = free >= game.mb
            if not fields["entitled"]:
                reason = package_error
        elif game.premium_required:
            # Never distribute paid titles from a public mirror in this private test.
            if fields.get("sourceMode") == "cloud":
                fields.update(packageAvailable=False, sourceMode="local")
                if not installed or fields.get("updateAvailable"):
                    reason = "Für dieses Spiel wurde noch kein privater Download freigegeben."
            deferred = (game.distribution is aschorbit and key != slug and not installed
                        and not fields.get("packageAvailable"))
            if not deferred and entitled is None:
                entitled = _premium_access()
            fields.update(premiumRequired=True, freeGame=False, entitled=False if deferred else entitled)
            if deferred:
                fields["packageFirst"] = True
            elif not entitled:
                reason = "Für dieses Spiel ist eine aktive Premium-Freischaltung nötig."
        games.append(dict(id=slug, name=game.name, detail=game.detail, mb=game.mb,
                          **fields,
                          installed=installed, removable=removable, available=not reason, reason=reason))

    def result(error=""):
        return dict(ok=not error, arch=arch, free=free, games=games, usbErrors=errors, error=error, **_state)

    if action == "native-status":
        return result()
    if action == "native-cancel":
        if _state["busy"]:
            _cancel.set()
        return result()
    if _state["busy"]:
        return result("Bitte den laufenden Vorgang abwarten.")
    if action=="native-update-next":
        # Keep eligibility, source, receipt and installation under one lock.
        # Neither the UI nor the stick can supply a target path or version.
        entry=next((g for g in games if _eligible(g,download)),None)
        if entry is None:
            return {"ok":True,"started":False,"pending":sum(1 for g in games if g.get("updateAvailable"))}
        key=entry["id"]
        token=entry.get("packageToken")
        download=entry.get("sourceMode")=="cloud"
        action="native-install"
    if key not in catalogue:
        return result(studio_games.CHANGED)
    game, target = catalogue[key], base / key
    entry = next(g for g in games if g["id"] == key)
    if action == "native-install":
        if entry.get("usbGame"):
            if not token or token != entry["packageToken"] or not entry["packageAvailable"]:
                return result(studio_games.CHANGED)
        elif token is not None:
            return result(studio_games.CHANGED)
    if ((game.premium_required or entry.get("developerRequired"))
            and action != "native-remove" and not entry.get("entitled")):
        return result(entry["reason"])
    if action == "native-play":
        if entry["installed"]:
            argv = _argv(game, target)
            if game.distribution is aschorbit and not aschorbit.valid(target, arch, MACHINES[arch], full=True):
                return result("Spielprüfung fehlgeschlagen. Bitte vom Stick neu installieren.")
        elif game.distribution is aschorbit and entry.get("usbPlayable"):
            argv = aschorbit.command(aschorbit.PORTABLE, arch)
        else:
            return result(entry["reason"] if game.distribution is aschorbit else "Bitte zuerst installieren.")
        import zocko_os
        try:
            proc = zocko_os.launch_native(argv, session_id="zlocal:native:"+key)
        except ValueError as exc:
            return result(str(exc))
        except OSError:
            return result("Spielstart fehlgeschlagen.")
        if key == "kipu" and arch == "x86_64" and proc is not None:
            # The launcher execs Node in place. Catch immediate loader / GLES
            # failures without waiting for gameplay or restarting a session.
            try:
                code = proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                pass
            else:
                if code in (126, 127):
                    return result("Die Laufzeit von Kipu & Taro konnte nicht geladen werden. "
                                  "Bitte prüfe die OS-Version und das Spielpaket.")
                if code == -signal.SIGILL:
                    return result("Kipu & Taro wurde wegen eines ungültigen CPU-Befehls beendet.")
                status = f"Signal {-code}" if code < 0 else f"Code {code}"
                return result(f"Kipu & Taro wurde beim Start beendet ({status}). "
                              "Prüfe die Grafik unter Grafikeinstellungen → 3D-Test.")
        _state.update(current=key, message=f"{game.name} startet …", progress=0)
        return result()
    remove = action == "native-remove"
    if remove:
        if not entry["removable"]:
            return result("Spiel nicht installiert.")
        if _running(game, target):
            return result("Bitte das Spiel vor dem Entfernen beenden.")
    elif (entry["installed"] and not entry.get("updateAvailable")) or entry["reason"]:
        return result(entry["reason"] or "Bereits installiert.")
    elif download != (entry.get("sourceMode") == "cloud"):
        return result("Die Paketquelle hat sich geändert. Bitte die Installation erneut bestätigen.")
    elif entry.get("updateAvailable") and _running(game, target):
        return result("Bitte das Spiel vor der Aktualisierung beenden.")
    _cancel.clear()
    _state.update(busy=True, current=key, progress=0,
                  message="Spiel wird entfernt …" if remove else "Installation wird vorbereitet …")
    try:
        threading.Thread(target=_worker, args=(key, game, target, arch, remove, download), daemon=True).start()
    except RuntimeError:
        _state.update(busy=False, message="Vorgang konnte nicht gestartet werden.")
        return result(_state["message"])
    return result()
