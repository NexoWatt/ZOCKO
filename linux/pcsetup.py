"""Desktop setup for ZOCKO. The client can select a step, never a package, URL or path."""
import os
from pathlib import Path
import re
import stat
import subprocess
import threading
import time

NAMES = {"flatpak": "Flatpak", "flathub": "Flathub", "steam": "Steam", "proton": "Proton",
         "heroic": "Heroic", "wine": "Wine", "picker": "Zenity",
         "chiaki": "chiaki-ng", "moonlight": "Moonlight"}
# The user chooses only an action. Fix both the catalog lookup and the install ID here.
# Upstream chiaki-ng still uses Chiaki4deck as its official Flathub ID.
PACKAGES = {"steam": "com.valvesoftware.Steam", "heroic": "com.heroicgameslauncher.hgl",
            "chiaki": "io.github.streetpea.Chiaki4deck", "moonlight": "com.moonlight_stream.Moonlight"}
FLATPAK = "/usr/bin/flatpak"
PKEXEC = "/usr/bin/pkexec"
APT = "/usr/bin/apt-get"
REPOSITORY = "https://dl.flathub.org/repo/flathub.flatpakrepo"
PROTON = "steam://install/1493710"  # Valve's Proton Experimental, confirmed inside Steam.
RETRY = "Prüfe die Internetverbindung, den Speicherplatz und die Paketquellen."


def system_tool(path):
    return os.path.isfile(path) and os.access(path, os.X_OK)


def apt_problem():
    try:
        lines = Path("/etc/os-release").read_text(encoding="utf-8").splitlines()
        distro = next((line[3:].strip("\"'") for line in lines if line.startswith("ID=")), "")
    except (OSError, UnicodeError):
        distro = ""
    if distro not in ("debian", "ubuntu") or not system_tool(APT):
        return "Bitte über die Paketverwaltung deines Systems installieren."
    if not system_tool(PKEXEC):
        return "Die grafische Freigabe mit pkexec fehlt. Nutze die Paketverwaltung."
    return ""


def output(argv):
    """Short, read-only local queries. Do not send raw output to the web view."""
    try:
        result = subprocess.run(argv, check=True, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                stdin=subprocess.DEVNULL, env=dict(os.environ, LC_ALL="C"), timeout=3)
        return result.stdout.decode("utf-8", "replace")
    except (OSError, subprocess.SubprocessError):
        return None


def user_remote():
    # Keep the query and all writes in the same scope. A system remote is not sufficient.
    listing = output([FLATPAK, "remotes", "--user", "--show-disabled", "--columns=name,url,options"])
    if listing is None:
        return False, "Flatpak konnte die Quellen deines Benutzers nicht prüfen."
    rows = (line.split(None, 2) for line in listing.splitlines())
    records = [row for row in rows if row and row[0] == "flathub"]
    if not records:
        return False, ""
    fields = records[0]
    # Single-user listings normally have an empty options column. Respect client filters.
    options = {value.strip() for value in fields[2].split(",")} if len(fields) == 3 else set()
    if (len(records) == 1 and len(fields) >= 2
            and fields[1] in ("https://dl.flathub.org/repo/", "https://dl.flathub.org/repo",
                              "https://flathub.org/repo/", "https://flathub.org/repo")
            and options <= {"user", "filtered"}):
        return True, ""
    # No automatic repair of unknown URLs, disabled remotes or no-gpg-verify configurations.
    return False, "Prüfe Adresse, Aktivierung und Signaturprüfung deiner Flathub-Quelle."


def vulkan_status():
    if system_tool("/usr/bin/vulkaninfo"):
        data = output(["/usr/bin/vulkaninfo", "--summary"]) or ""
        types = set(re.findall(r"^\s*deviceType\s*=\s*(?:VK_)?PHYSICAL_DEVICE_TYPE_(\w+)", data, re.M))
        if types & {"INTEGRATED_GPU", "DISCRETE_GPU"}:
            return "hardware"
        if types == {"CPU"}:
            return "software"
    return "unknown"


def has_proton(launcher, client):
    """Look in the selected client's registered libraries. Never run a discovered script."""
    if not client:
        return False
    checked = 0
    for root in launcher.steam_libraries(client):
        apps = root / "steamapps"
        try:
            with launcher.directory(apps) as fd, os.scandir(fd) as entries:
                for entry in entries:
                    checked += 1
                    if checked > launcher.ENTRY_LIMIT:
                        return False
                    match = re.fullmatch(r"appmanifest_([1-9][0-9]{0,9})\.acf", entry.name)
                    if not match:
                        continue
                    app = launcher.steam_vdf(fd, entry.name, "appstate")
                    folder = app.get("installdir")
                    if (app.get("appid") != match[1] or app.get("stateflags") != "4"
                            or not isinstance(folder, str) or not folder.startswith("Proton ")
                            or "/" in folder or "\\" in folder or not folder.isprintable()):
                        continue
                    try:
                        with launcher.directory(apps / "common" / folder) as tool:
                            script = os.stat("proton", dir_fd=tool, follow_symlinks=False)
                            if stat.S_ISREG(script.st_mode) and script.st_size and script.st_mode & 0o111:
                                return True
                    except (OSError, ValueError):
                        continue
        except (OSError, ValueError):
            continue
    return False


class PCSetup:
    """One user-confirmed step at a time. Subsequent steps always probe again."""

    def __init__(self, launcher):
        self.launcher = launcher
        self.lock = threading.Lock()
        self.job = {"action": "", "state": "idle", "message": ""}
        self.running = None
        self.graphics = "unknown"
        self.graphics_until = 0

    def _plan(self):
        launcher = self.launcher
        reason = ""
        if launcher.hardware_info()["arch"] != "x86_64":
            reason = "Diese Einrichtung ist für Linux-PCs mit x86-64 vorgesehen."
        elif os.getuid() == 0 or os.geteuid() == 0:
            reason = "Starte GALAXIO OS mit einem normalen Benutzerkonto."
        tools, commands = {}, {}
        data = {"supported": not reason, "reason": reason, "tools": tools,
                "vulkan": "unknown", "job": self.job.copy(), "busy": False}
        if reason:
            for key in NAMES:
                tools[key] = {"installed": False, "available": False, "reason": reason}
            tools["wine"]["picker"] = False
            return data, commands

        if time.monotonic() >= self.graphics_until:
            self.graphics = vulkan_status()
            self.graphics_until = time.monotonic() + 30
        data["vulkan"] = self.graphics
        apt = apt_problem()
        flatpak = system_tool(FLATPAK)
        hub, error = user_remote() if flatpak else (False, "Richte zuerst Flatpak ein.")
        clients = {key: launcher.native_command("app_" + key if key in ("steam", "heroic") else key)
                   for key in PACKAGES}
        picker = bool(launcher.executable("zenity", "kdialog"))

        def step(name, installed, problem, command):
            tools[name] = {"installed": bool(installed), "available": not (installed or problem),
                           "reason": "Bereits eingerichtet." if installed else problem}
            if tools[name]["available"]:
                commands[name] = command

        # No shell, sudo, arbitrary package names, unattended upgrades or forced removals.
        install = [PKEXEC, "--disable-internal-agent", APT, "install", "-y", "--no-remove", "--no-upgrade"]
        step("flatpak", flatpak, apt, install + ["flatpak"])
        wine = launcher.executable("wine", "wine64")
        step("wine", wine, apt, install + (["wine"] if picker else ["wine", "zenity"]))
        tools["wine"]["picker"] = picker
        step("picker", picker, apt if wine else "Die Dateiauswahl wird mit Wine installiert.",
             install + ["zenity"])
        step("flathub", hub, error,
             [FLATPAK, "remote-add", "--user", "--if-not-exists", "flathub", REPOSITORY])
        for key, package in PACKAGES.items():
            step(key, clients[key], "" if hub else error or "Richte zuerst Flathub für dein Konto ein.",
                 [FLATPAK, "install", "--user", "--noninteractive", "--assumeyes", "flathub",
                  f"app/{package}/x86_64/stable"])
        steam = clients["steam"]
        step("proton", has_proton(launcher, steam), "" if steam else "Richte zuerst Steam ein.",
             (steam or []) + [PROTON])
        return data, commands

    def status(self):
        with self.lock:
            if self.running is not None:
                return self.running
            return self._plan()[0]

    def start(self, action):
        if not isinstance(action, str) or action not in NAMES:
            raise ValueError("Unbekannter Einrichtungsschritt.")
        with self.lock:
            if self.running is not None:
                raise ValueError("Eine Einrichtung läuft bereits.")
            data, commands = self._plan()
            if action not in commands:
                raise ValueError(data["tools"][action]["reason"])
            job = {"state": "running", "action": action, "message": NAMES[action] + " wird eingerichtet …"}
            for info in data["tools"].values():
                if info["available"]:
                    info.update(available=False, reason="Einrichtung läuft.")
            data.update(busy=True, job=job.copy())
            self.running = data
            self.job = job
            try:
                threading.Thread(target=self._worker, args=(action, commands[action]), daemon=True).start()
            except RuntimeError as err:
                self.running = None
                self.job.update(state="error", message="Einrichtung konnte nicht gestartet werden.")
                raise ValueError(self.job["message"]) from err
            return data

    def _worker(self, action, argv):
        state = "error"
        message = NAMES[action] + " konnte nicht eingerichtet werden. " + RETRY
        try:
            if action == "proton":
                self.launcher.launch(argv)
                state = "done"
                message = "Anfrage an Steam gesendet. Bestätige Proton Experimental und prüfe danach erneut."
            else:
                # The desktop authenticates with polkit. Never collect passwords or kill dpkg mid-write.
                result = subprocess.run(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                        stderr=subprocess.DEVNULL, start_new_session=True)
                if result.returncode == 0:
                    if self._plan()[0]["tools"][action]["installed"]:
                        state = "done"
                        message = NAMES[action] + " ist eingerichtet."
                    else:
                        message = NAMES[action] + " noch nicht erkannt. Bitte erneut prüfen."
                elif argv[0] == PKEXEC and result.returncode in (126, 127):
                    message = "Systemfreigabe abgebrochen oder nicht verfügbar. Nutze die Paketverwaltung."
        except (OSError, subprocess.SubprocessError, RuntimeError, ValueError):
            message = "Start fehlgeschlagen. Prüfe die Paketverwaltung und die Desktop-Sitzung."
        finally:
            with self.lock:
                self.job = {"action": action, "state": state, "message": message}
                self.running = None
