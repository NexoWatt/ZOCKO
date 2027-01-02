"""User-chosen Windows games. A Wine prefix separates settings, not permissions."""
import json
import os
from pathlib import Path
import re
import secrets
import stat
import subprocess
import threading
import time

MAX_GAMES = 256
MAX_BYTES = 2 * 1024 * 1024
ACTIONS = re.compile(r"(install|portable)|(?:select|play|forget):wine:([0-9a-f]{32})")


def _valid_path(path, root=None):
    if (not path.is_absolute() or ".." in path.parts or path.suffix.lower() != ".exe"
            or not str(path).isprintable() or len(os.fsencode(path)) >= 4096
            or (root is not None and not path.is_relative_to(root))):
        raise ValueError("Wähle die Spiel-EXE im Laufwerk C dieses Spiels." if root else
                         "Bitte eine lokale EXE-Datei ohne Verknüpfungen wählen.")


def _identity(directory, path):
    """Check a regular x86 / x64 PE file, never a link, device or named pipe."""
    with directory(path.parent) as parent:
        info = os.stat(path.name, follow_symlinks=False, dir_fd=parent)
        if not stat.S_ISREG(info.st_mode):
            raise ValueError("Wähle eine normale Datei ohne Verknüpfungen.")
        fd = os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
    with os.fdopen(fd, "rb") as source:
        info = os.fstat(fd)
        dos = source.read(64)
        if len(dos) == 64 and dos[:2] == b"MZ":
            source.seek(int.from_bytes(dos[60:64], "little"))
            pe = source.read(24)
            flags = int.from_bytes(pe[22:24], "little")
            if (len(pe) == 24 and pe[:4] == b"PE\0\0" and flags & 2 and not flags & 0x2000
                    and int.from_bytes(pe[4:6], "little") in (0x14c, 0x8664)):
                return [info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns]
    raise ValueError("Keine Windows-EXE für x86 oder x64 erkannt.")


def _dialog(argv):
    result = subprocess.run(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL, timeout=300)
    if result.returncode == 1:
        return None
    if result.returncode:
        raise ValueError("Der Desktop-Dialog konnte nicht geöffnet werden.")
    return os.fsdecode(result.stdout).removesuffix("\n")


def _pick(picker, mode, root, directory):
    zenity = Path(picker).name == "zenity"
    title = "GALAXIO OS – " + ("Windows-Installer wählen" if mode == "install" else "Spiel-EXE wählen")
    folder = str(root or Path.home()) + "/"
    options = ([picker, "--file-selection", "--title=" + title, "--filename=" + folder,
                "--file-filter=Windows | *.[eE][xX][eE]", "--file-filter=Alle | *"] if zenity else
               [picker, "--title", title, "--getopenfilename", folder, "*.[eE][xX][eE]"])
    selected = _dialog(options)
    if selected is None:
        return None
    path = Path(selected)
    _valid_path(path, root)
    identity = _identity(directory, path)
    task = {"install": "Installer starten", "portable": "Spiel hinzufügen und starten",
            "select": "Als Spiel verknüpfen"}[mode]
    # Do not let filenames supply markup to the desktop prompt.
    label = path.name.translate(str.maketrans({"<": "‹", ">": "›", "&": "＆"}))
    warning = (f"{task}?\n{label}\n\nNur Dateien aus vertrauenswürdigen Quellen verwenden. "
               "Wine ist keine Sandbox. Das Programm kann auf deine persönlichen Dateien zugreifen.")
    prompt = ([picker, "--question", "--default-cancel", "--no-markup", "--title=GALAXIO OS · Wine",
               "--text=" + warning, "--ok-label=" + task, "--cancel-label=Abbrechen"] if zenity else
              [picker, "--title", "GALAXIO OS · Wine", "--warningcontinuecancel", warning])
    if _dialog(prompt) is None:
        return None
    if identity != _identity(directory, path):
        raise ValueError("Datei während der Auswahl geändert. Bitte erneut auswählen.")
    return path, identity


class WineGames:
    """One local index and one private WINEPREFIX per game. Only opaque IDs reach the UI."""

    def __init__(self, launcher):
        self.launcher = launcher
        self.root = Path.home().resolve() / "ZOCKO" / "Wine"
        self.config = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "zocko/wine.json"
        self.lock = threading.Lock()
        self.busy = False
        self.next_start = 0.0
        self.message = self.error = ""
        self.games = {}
        self.broken = set()
        try:
            self.games = self._load()
        except (ValueError, KeyError, TypeError, RecursionError, OSError):
            self.error = "Wine-Bibliothek nicht lesbar. Bitte die Datei wine.json prüfen."
            self.games = None  # Never replace unreadable metadata.

    def _load(self):
        try:
            with self.launcher.directory(self.config.parent) as parent:
                fd = os.open(self.config.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
        except FileNotFoundError:
            return {}
        with os.fdopen(fd, "rb") as source:
            st = os.fstat(fd)
            if (not stat.S_ISREG(st.st_mode) or st.st_uid != os.geteuid()
                    or st.st_mode & 0o077 or st.st_size > MAX_BYTES):
                raise ValueError
            games = json.loads(source.read(MAX_BYTES + 1))
        if not isinstance(games, dict) or len(games) > MAX_GAMES:
            raise ValueError
        for key, entry in games.items():
            if (not re.fullmatch(r"[a-f0-9]{32}", key) or not isinstance(entry, dict)
                    or set(entry) != {"name", "path", "portable", "identity"}
                    or not isinstance(entry["name"], str) or not entry["name"].isprintable()
                    or not 1 <= len(entry["name"]) <= 120 or type(entry["portable"]) is not bool
                    or not isinstance(entry["path"], str)):
                raise ValueError
            if not entry["path"] and not entry["portable"] and entry["identity"] is None:
                continue  # Installed, still waiting for the user to select a game.
            identity = entry["identity"]
            if not isinstance(identity, list) or len(identity) != 4 or any(type(n) is not int for n in identity):
                raise ValueError
            _valid_path(Path(entry["path"]), None if entry["portable"] else self.root / key / "drive_c")
        return games

    def _save(self, key, entry):
        games = self.games.copy()
        if entry is None:
            del games[key]
        else:
            games[key] = entry
        data = json.dumps(games, ensure_ascii=False).encode()
        if len(data) > MAX_BYTES:
            raise ValueError("Die Wine-Bibliothek ist voll.")
        with self.launcher.directory(self.config.parent, create=True) as parent:
            temp = ".wine-" + secrets.token_hex(12)
            fd = os.open(temp, os.O_CREAT | os.O_EXCL | os.O_WRONLY, mode=0o600, dir_fd=parent)
            try:
                with os.fdopen(fd, "wb") as target:
                    target.write(data)
                os.replace(temp, self.config.name, src_dir_fd=parent, dst_dir_fd=parent)
            except OSError:
                os.unlink(temp, dir_fd=parent)
                raise
        with self.lock:
            self.games = games
            self.broken.discard(key)

    def _tools(self):
        supported = (self.launcher.hardware_info()["arch"] == "x86_64"
                     and os.getuid() != 0 and os.geteuid() != 0)
        return supported, self.launcher.executable("wine", "wine64"), self.launcher.executable("zenity", "kdialog")

    def status(self):
        supported, wine, picker = self._tools()
        with self.lock:
            games = [{"id": "wine:" + key, "name": item["name"],
                      "ready": bool(item["path"] and supported and wine and key not in self.broken)}
                     for key, item in (self.games or {}).items()]
            return {"supported": supported, "wine": bool(wine), "picker": bool(picker), "busy": self.busy,
                    "message": self.message, "error": self.error, "games": games}

    def start(self, action):
        match = ACTIONS.fullmatch(action) if isinstance(action, str) else None
        if not match:
            raise ValueError("Unbekannte Wine-Aktion.")
        mode, key = action.partition(":")[0], match.group(2)
        supported, wine, picker = self._tools()
        with self.lock:
            if not supported:
                raise ValueError("Wine-Spiele benötigen einen x86-64-Linux-PC ohne Root-Rechte.")
            if self.busy or time.monotonic() < self.next_start:
                raise ValueError("Bitte den aktuellen Vorgang abwarten.")
            if self.games is None:
                raise ValueError(self.error)
            if key and (key not in self.games or (mode == "play" and not self.games[key]["path"])):
                raise ValueError("Spiel nicht gefunden. Bitte zuerst eine EXE auswählen.")
            if not key and len(self.games) >= MAX_GAMES:
                raise ValueError("Die Wine-Bibliothek ist voll.")
            if not wine and mode != "forget":
                raise ValueError("Bitte zuerst Wine installieren.")
            if not picker and mode not in ("play", "forget"):
                raise ValueError("Für die Dateiauswahl wird Zenity oder KDialog benötigt.")
            self.busy, self.error = True, ""
            self.next_start = time.monotonic() + 1
            self.message = {"play": "Spiel wird gestartet …", "forget": "Verknüpfung wird entfernt …"}.get(
                mode, "Wähle und bestätige die EXE im Desktop-Dialog.")
            try:
                threading.Thread(target=self._worker, args=(mode, key, wine, picker), daemon=True).start()
            except RuntimeError:
                self.busy, self.message = False, ""
                raise
        return self.status()

    def _worker(self, mode, key, wine, picker):
        message = error = ""
        try:
            if mode == "forget":
                self._save(key, None)
                message = "Verknüpfung entfernt. Alle Spieldateien bleiben erhalten."
            else:
                message = self._run(mode, key, wine, picker)
        except subprocess.TimeoutExpired:
            error = "Die Zeit für die Dateiauswahl ist abgelaufen."
        except ValueError as exc:
            error = str(exc)
        except OSError:
            error = "Wine, Spiel oder Ordner nicht verfügbar. Prüfe Rechte und Dateipfad."
        finally:
            with self.lock:
                if mode == "play" and error:
                    self.broken.add(key)
                self.busy, self.message, self.error = False, message, error

    def _run(self, mode, key, wine, picker):
        portable = mode == "portable" or (key is not None and self.games[key]["portable"])
        new = key is None
        key = key or secrets.token_hex(16)
        prefix = self.root / key
        directory = self.launcher.directory
        if mode == "play":
            item = self.games[key]
            path, identity = Path(item["path"]), item["identity"]
        else:
            root = prefix / "drive_c" if mode == "select" and not portable else None
            if root:
                with directory(root):
                    pass
            selection = _pick(picker, mode, root, directory)
            if selection is None:
                return "Auswahl abgebrochen."
            path, identity = selection
            if new:
                with directory(self.root, create=True) as parent:
                    os.mkdir(key, mode=0o700, dir_fd=parent)
            self._save(key, {"name": path.stem[:120], "portable": portable,
                             "path": "" if mode == "install" else str(path),
                             "identity": None if mode == "install" else identity})
            if mode == "select":
                return "Spiel verknüpft. Du kannst es jetzt in der Bibliothek starten."
        with directory(prefix) as folder:
            info = os.fstat(folder)
            if info.st_uid != os.geteuid() or info.st_mode & 0o022:
                raise ValueError("Die Berechtigungen des Wine-Ordners sind ungeeignet.")
        if _identity(directory, path) != identity:
            raise ValueError("Die Datei hat sich geändert. Wähle die EXE erneut aus.")
        env = os.environ.copy()
        for name in ("WINEARCH", "WINELOADER", "WINESERVER"):
            env.pop(name, None)
        env["WINEPREFIX"] = str(prefix)
        process = subprocess.Popen([wine, str(path)], cwd=str(path.parent), env=env,
                                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                   stderr=subprocess.DEVNULL, start_new_session=True)
        if mode == "install":
            with self.lock:
                self.message = "Folge dem Installer und installiere auf Laufwerk C."
            if process.wait():
                raise ValueError("Installer mit Fehler beendet. Prüfe die Wine-Kompatibilität.")
            return "Nach der Installation die Spiel-EXE im Laufwerk C auswählen."
        try:
            if process.wait(timeout=1):
                raise ValueError("Das Spiel wurde mit einem Fehler beendet. Prüfe die Wine-Kompatibilität.")
        except subprocess.TimeoutExpired:
            threading.Thread(target=process.wait, daemon=True).start()
        return "Spiel an Wine übergeben."
