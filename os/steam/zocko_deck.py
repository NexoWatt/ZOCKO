"""Steam account on both OS images and user-only x86-64 client setup."""
import os
from pathlib import Path
import re
import shutil
import subprocess
import threading
import time

import pcsetup

DMI = Path("/sys/class/dmi/id")
REMOTE = Path(__file__).with_name("flathub.flatpakrepo")
FLATPAK = "/usr/bin/flatpak"
APP = "com.valvesoftware.Steam"
REF = f"app/{APP}/x86_64/stable"
MIN_FREE_GIB = 10
ACTIONS = ("status", "install", "update", "proton", "battery")


def open_steam_page(url):
    # Same persistent catalog profile as the product pages, never the launcher.
    # No URL, profile path, or Steam ID comes from the JavaScript caller.
    if not (url.startswith("https://steamcommunity.com/openid/login?") or
            re.fullmatch(r"https://steamcommunity\.com/profiles/[0-9]{17}/games/\?tab=all", url)):
        raise ValueError("Unbekanntes Steam-Ziel.")
    if os.geteuid() == 0:
        raise PermissionError("Benutzerprofil erforderlich.")
    process = subprocess.Popen(["/usr/local/bin/xdg-open", url], stdin=subprocess.DEVNULL,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    threading.Thread(target=process.wait, daemon=True).start()


def account_request(link, data):
    if data != {"action": "games"}:
        return link.request(data)
    state = link.request({"action": "status"})
    user = state.get("steamId") or ""
    if state.get("state") != "linked" or not re.fullmatch("[0-9]{17}", user):
        return {"ok": False, "error": "Bitte verknüpfe dein Steam-Konto erneut."}
    try:
        open_steam_page(f"https://steamcommunity.com/profiles/{user}/games/?tab=all")
    except (OSError, ValueError):
        return {"ok": False, "error": "Die Steam-Spieleliste konnte nicht geöffnet werden."}
    return {"ok": True}


def battery(power=Path("/sys/class/power_supply")):
    for path in sorted(power.glob("BAT*")):
        try:
            if (path / "type").read_text().strip() != "Battery":
                continue
            level = int((path / "capacity").read_text())
            if 0 <= level <= 100:
                return level
        except (OSError, ValueError):
            continue
    return -1


def model():
    try:
        if (DMI / "sys_vendor").read_text().strip() == "Valve":
            product = (DMI / "product_name").read_text().strip()
            return {"Jupiter": "Steam Deck LCD", "Galileo": "Steam Deck OLED"}.get(product, "ZOCKO PC")
    except OSError:
        pass
    return "ZOCKO PC"


def client():
    if os.uname().machine == "aarch64":
        import arm_steam
        return arm_steam.client()
    # Keep APP as the last element: ZOCKO scans this Flatpak's own registered
    # Steam libraries, not those from a mounted SteamOS installation.
    path = Path.home() / ".local/share/flatpak/app" / APP / "x86_64/stable/active"
    if os.uname().machine == "x86_64" and pcsetup.system_tool(FLATPAK) and path.is_dir():
        return [FLATPAK, "run", "--user", "--arch=x86_64", "--branch=stable", APP]
    return None


def provision(action):
    install_flatpak(action, REF, MIN_FREE_GIB, "Steam", client)


def install_flatpak(action, ref, minimum, name, detected):
    if action not in ("install", "update"):
        raise ValueError("Unbekannter Auftrag.")
    if action == "install" and shutil.disk_usage(Path.home()).free < minimum * 1024**3:
        raise ValueError(f"Für die Ersteinrichtung werden {minimum} GiB freier Platz vorausgesetzt.")
    if not pcsetup.system_tool(FLATPAK):
        raise ValueError("Flatpak fehlt im Systemabbild.")

    def invoke(*args):
        subprocess.run([FLATPAK, *args], check=True, stdin=subprocess.DEVNULL,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       start_new_session=True, timeout=3600)

    available, error = pcsetup.user_remote()
    if not available and not error and action == "install":
        # Import the preconfigured HTTPS remote and signing key from SquashFS.
        invoke("remote-add", "--user", "--if-not-exists", "--from", "flathub", str(REMOTE))
        available, error = pcsetup.user_remote()
    if not available:
        raise ValueError(error or "Flathub ist nicht eingerichtet.")
    if action == "update":
        if (pcsetup.output([FLATPAK, "info", "--user", "--show-origin", ref]) or "").strip() != "flathub":
            raise ValueError(f"{name} stammt nicht aus der eingerichteten Flathub-Quelle.")
        invoke("update", "--user", "--noninteractive", "--assumeyes", ref)
    else:
        invoke("install", "--user", "--noninteractive", "--assumeyes", "flathub", ref)
    if not detected():
        raise ValueError(f"{name} wurde nach der Installation nicht erkannt.")


class SteamSetup:
    def __init__(self, launcher):
        self.launcher = launcher
        self.lock = threading.Lock()
        self.busy = False
        self.message = ""
        self.last = 0

    def request(self, req):
        if (not isinstance(req, dict) or set(req) != {"action"} or req["action"] not in ACTIONS):
            return {"ok": False, "error": "Unbekannte Steam-Aktion."}
        if os.getuid() != 1000 or os.geteuid() != 1000 or os.uname().machine != "x86_64":
            return {"ok": False, "error": "Steam benötigt GALAXIO OS für x86-64."}
        action = req["action"]
        try:
            if action == "battery":
                return {"ok": True, "charge": battery()}
            with self.lock:
                steam = client()
                if action != "status":
                    if self.busy or time.monotonic() - self.last < 1:
                        raise ValueError("Vorgang läuft. Bitte kurz warten.")
                    if action == "install" and steam:
                        raise ValueError("Steam ist bereits installiert.")
                    if action == "proton":
                        if not steam:
                            raise ValueError("Installiere zuerst Steam.")
                        self.launcher.launch(steam + [pcsetup.PROTON])
                        self.message = "Bestätige Proton Experimental in Steam und prüfe anschließend die Installation."
                    else:
                        if action == "update" and not steam:
                            raise ValueError("Installiere zuerst Steam.")
                        threading.Thread(target=self.worker, args=(action,), daemon=True).start()
                        self.busy = True
                        self.message = "Steam und Laufzeiten werden geladen. Lass das Gerät eingeschaltet."
                    self.last = time.monotonic()
                return {"ok": True, "busy": self.busy, "steam": bool(steam),
                        "free": shutil.disk_usage(Path.home()).free // (1024 ** 3),
                        "minimum": MIN_FREE_GIB,
                        "proton": bool(steam and pcsetup.has_proton(self.launcher, steam)),
                        "message": self.message}
        except (OSError, RuntimeError, ValueError) as err:
            return {"ok": False, "error": str(err) if isinstance(err, ValueError) else "Steam nicht verfügbar."}

    def worker(self, action):
        message = "Download fehlgeschlagen. Prüfe WLAN, Speicherplatz und Uhrzeit."
        try:
            provision(action)
            message = ("Steam ist eingerichtet. Starte Steam und melde dich an." if action == "install"
                       else "Steam-Paket geprüft. Verfügbare Aktualisierungen wurden eingespielt.")
        except ValueError as err:
            message = str(err)
        except (OSError, subprocess.SubprocessError):
            pass
        finally:
            with self.lock:
                self.busy = False
                self.message = message
