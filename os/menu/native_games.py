"""Install a fixed catalogue into the user's ext4 partition, never the OS.

Alpine verifies both repositories and packages. PortMaster games use a pinned
release archive and the Alpine LÖVE runtime, never an upstream shell launcher.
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
import subprocess
import threading
import time
import urllib.request
import zipfile

HOME = Path.home()
STORE = HOME / ".local/share/zocko-native"
APK = Path("/sbin/apk")
KEYS = Path("/etc/apk/keys")
ALPINE = "https://dl-cdn.alpinelinux.org/alpine/v3.25"
PORTS = "https://github.com/PortsMaster/PortMaster-New/releases/download/2025-08-14_1207"
MIB = 1024 ** 2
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


def _port(name, detail, size, digest):
    return Game(name, detail, 320 + 2 * (size // MIB), ("love",), "love", "game.love", size, digest)


# Sizes and SHA-256 from the official release's asset metadata. Only these
# self-contained LÖVE 11.5 ports have a matching launch recipe here.
GAMES = {
    "supertux": Game("SuperTux", "Jump ’n’ Run · Gamepad oder Tastatur", 640,
                     ("supertux",), "supertux2", "usr/share/games/supertux2"),
    "supertuxkart": Game("SuperTuxKart", "Kartrennen · Gamepad oder Tastatur", 1600,
                         ("supertuxkart",), "supertuxkart", "usr/share/supertuxkart/data"),
    "openttd": Game("OpenTTD", "Transport und Aufbau · Maus und Tastatur", 480,
                    ("openttd", "openttd-lang", "openttd-opengfx"), "openttd", "usr/share/games/openttd"),
    "luanti": Game("Luanti", "Blockwelten · Spiel nach dem Start unter „Inhalte“ laden · Maus und Tastatur",
                   512, ("luanti", "luanti-lang"), "luanti", "usr/share/luanti/builtin"),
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


def _download_port(key, game, root):
    _progress(73, "PortMaster-Spiel wird geladen …")
    archive = root / "port.zip"
    digest = hashlib.sha256()
    count = 0
    with urllib.request.urlopen(f"{PORTS}/{key}.zip", timeout=30) as response, archive.open("xb") as out:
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
        member = source.getinfo(f"{key}/{key}.love")
        if not 0 < member.file_size <= 128 * MIB:
            raise Failure("Ungültige Spieldatei.")
        with source.open(member) as data, (root / game.data).open("xb") as out:
            shutil.copyfileobj(data, out, length=256 * 1024)
    archive.unlink()


def _executable(game, root):
    # OpenTTD also searches its binary's directory for lang/ and data/.
    directory = game.data if game.executable == "openttd" else "usr/bin"
    return root / directory / game.executable


def _valid(game, root, arch):
    try:
        exe = _executable(game, root)
        data = root / game.data
        if (exe.resolve(strict=True) != exe or not exe.is_file() or not os.access(exe, os.X_OK)
                or data.resolve(strict=True) != data
                or not (data.is_file() if game.digest else data.is_dir())):
            return False
        with exe.open("rb") as stream:
            header = stream.read(20)
        return header[:6] == b"\x7fELF\x02\x01" and int.from_bytes(header[18:20], "little") == MACHINES[arch]
    except (OSError, RuntimeError):
        return False


def _argv(game, root):
    args = ["/bin/busybox", "env", f"LD_LIBRARY_PATH={root}/usr/lib:{root}/lib"]
    if game.executable == "supertuxkart":
        args.append(f"SUPERTUXKART_DATADIR={root}/usr/share/supertuxkart")
    args.append(str(_executable(game, root)))
    if game.digest:
        args.append(str(root / game.data))
    elif game.executable == "supertux2":
        args.extend(["--fullscreen", "--datadir", str(root / game.data)])
    elif game.executable == "supertuxkart":
        args.append("--fullscreen")
    return args


def _worker(key, game, target, arch, remove):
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
            _packages(game, stage, arch)
            _check()
            if game.digest:
                _download_port(key, game, stage)
            if key == "openttd":
                os.link(stage / "usr/bin/openttd", _executable(game, stage))
            if not _valid(game, stage, arch):
                raise Failure("Spiel oder Daten passen nicht zu diesem Gerät.")
            _check()
            stage.rename(target)
            message = f"{game.name} ist installiert."
        progress = 100
    except Failure as exc:
        message = str(exc)
    except (OSError, http.client.HTTPException, subprocess.SubprocessError, zipfile.BadZipFile, KeyError):
        message = ("Spiel konnte nicht entfernt werden." if remove else
                   "Download oder Speichern fehlgeschlagen. Bitte erneut versuchen.")
    finally:
        shutil.rmtree(stage, ignore_errors=True)
        with _lock:
            _state.update(busy=False, message=message, progress=progress)


def _running(game, target):
    executable = str(_executable(game, target))
    for link in Path("/proc").glob("[0-9]*/exe"):
        try:
            if os.readlink(link) == executable:
                return True
        except OSError:
            pass
    return False


def request(data):
    if type(data) is not dict or os.getuid() != 1000 or os.geteuid() != 1000:
        return {"ok": False}
    action, key = data.get("action"), data.get("id")
    if action in ("native-status", "native-cancel"):
        if set(data) != {"action"}:
            return {"ok": False}
    elif type(key) is not str or key not in GAMES:
        return {"ok": False}
    elif action == "native-play":
        if set(data) != {"action", "id"}:
            return {"ok": False}
    elif action not in ("native-install", "native-remove") or data != {
            "action": action, "id": key, "confirm": "yes"}:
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
            return _dispatch(action, key, arch, base, free, ready)
    except (OSError, RuntimeError):
        return {"ok": False, "error": "Ungültiger Spieleordner."}


def _dispatch(action, key, arch, base, free, ready):
    games = []
    for slug, game in GAMES.items():
        path = base / slug
        stage = path.with_suffix(".partial")
        installed = _valid(game, path, arch)
        removable = (not path.is_symlink() and not stage.is_symlink()
                     and (path.is_dir() or stage.is_dir()))
        reason = ""
        if not installed:
            if path.is_symlink() or stage.is_symlink():
                reason = "Ungültiger Spieleordner."
            elif path.exists():
                reason = "Installation beschädigt. Bitte entfernen und erneut laden."
            elif not ready:
                reason = "Paketverwaltung oder Signaturschlüssel fehlen."
            elif free < game.mb:
                reason = f"{game.mb} MiB freier Speicher erforderlich."
        games.append(dict(id=slug, name=game.name, detail=game.detail, mb=game.mb,
                          source="PortMaster" if game.digest else "Alpine Linux",
                          installed=installed, removable=removable, available=not reason, reason=reason))

    def result(error=""):
        return dict(ok=not error, arch=arch, free=free, games=games, error=error, **_state)

    if action == "native-status":
        return result()
    if action == "native-cancel":
        if _state["busy"]:
            _cancel.set()
        return result()
    if _state["busy"]:
        return result("Bitte den laufenden Vorgang abwarten.")
    game, target = GAMES[key], base / key
    entry = next(g for g in games if g["id"] == key)
    if action == "native-play":
        if not entry["installed"]:
            return result("Bitte zuerst installieren.")
        import zocko_os
        try:
            zocko_os.launch_native(_argv(game, target))
        except OSError:
            return result("Spielstart fehlgeschlagen.")
        _state.update(current=key, message=f"{game.name} startet …", progress=0)
        return result()
    remove = action == "native-remove"
    if remove:
        if not entry["removable"]:
            return result("Spiel nicht installiert.")
        if _running(game, target):
            return result("Bitte das Spiel vor dem Entfernen beenden.")
    elif entry["installed"] or entry["reason"]:
        return result(entry["reason"] or "Bereits installiert.")
    _cancel.clear()
    _state.update(busy=True, current=key, progress=0,
                  message="Spiel wird entfernt …" if remove else "Installation wird vorbereitet …")
    try:
        threading.Thread(target=_worker, args=(key, game, target, arch, remove), daemon=True).start()
    except RuntimeError:
        _state.update(busy=False, message="Vorgang konnte nicht gestartet werden.")
        return result(_state["message"])
    return result()
