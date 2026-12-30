"""User-session providers. Never accept executable names, paths, URLs or options from the UI."""
import hashlib
import os
from pathlib import Path
import shutil
import stat
import struct
import subprocess
import threading

import native_games
import pcsetup
import zocko_deck
import zocko_os

HOME = Path.home()
WINE = "org.winehq.Wine"
REF = f"app/{WINE}/x86_64/stable"
MINIMUM = 4
ROOTS = ("Windows", "Downloads/Windows")
_lock = threading.Lock()
_task = dict(busy=False, message="", job="", failed=False)


def pc():
    return os.uname().machine == "x86_64"


def wine():
    return (pc() and pcsetup.system_tool(zocko_deck.FLATPAK)
            and (HOME / ".local/share/flatpak/app" / WINE / "x86_64/stable/active").is_dir())


def machine(path):
    # Regular PE executables only. Never invoke a file to find out its type.
    with path.open("rb") as file:
        header = file.read(64)
        if len(header) != 64 or header[:2] != b"MZ":
            return
        offset, = struct.unpack_from("<I", header, 60)
        if not 64 <= offset <= 1024**2:
            return
        file.seek(offset)
        pe = file.read(24)
        if len(pe) != 24 or pe[:4] != b"PE\0\0":
            return
        flags = int.from_bytes(pe[22:24], "little")
        if flags & 2 and not flags & 0x2000:
            return {0x14c: "x86", 0x8664: "x64"}.get(int.from_bytes(pe[4:6], "little"))


def windows():
    remaining = 2048
    for name in ROOTS:
        root = HOME / "ZOCKO" / name
        if not root.is_dir() or root.resolve() != root:
            continue
        for parent, directories, files in os.walk(root, followlinks=False):
            folder = Path(parent)
            if folder.resolve() != folder:
                directories.clear()
                continue
            remaining -= 1 + len(directories) + len(files)
            if remaining < 0:
                return
            directories[:] = sorted(n for n in directories if not n.startswith(".") and
                                    (folder / n).is_dir() and not (folder / n).is_symlink()
                                    and ":" not in n and n.isprintable()) if len(folder.relative_to(root).parts) < 3 else []
            for filename in sorted(files):
                if not filename.lower().endswith(".exe") or filename.startswith(".") or not filename.isprintable():
                    continue
                path = folder / filename
                try:
                    info = path.lstat()
                    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or path.resolve() != path:
                        continue
                    arch = machine(path)
                    if arch:
                        key = hashlib.sha256(os.fsencode(str(path.relative_to(HOME)))).hexdigest()[:32]
                        yield key, path, arch
                except (ValueError, OSError):
                    continue


def play(key):
    if not wine():
        raise ValueError("Richte zuerst Wine auf diesem Gerät ein.")
    for identifier, path, _ in windows():
        if key != identifier:
            continue
        prefix = HOME / ".var/app" / WINE / "data" / "zocko" / key
        if prefix.resolve() != prefix:
            raise ValueError("Ungültiges Wine-Profil.")
        prefix.mkdir(parents=True, mode=0o700, exist_ok=True)
        # Clear inherited host/home permissions. Share only the selected game folder.
        zocko_os.launch_native([zocko_deck.FLATPAK, "run", "--user", "--arch=x86_64",
                                "--branch=stable", "--nofilesystem=host:reset",
                                "--filesystem=" + str(path.parent), "--cwd=" + str(path.parent),
                                "--env=WINEPREFIX=" + str(prefix), WINE, str(path)], session_id="zlocal:exe:"+key)
        return
    raise ValueError("Spiel nicht mehr gefunden. Lade die Liste neu.")


def exe_list():
    items = []
    for key, path, arch in windows():
        items.append(dict(id=key, name=path.stem[:90], source="Wine",
                          detail=f"{arch} · {path.relative_to(HOME)}"))
        if len(items) == 128:
            break
    return items


def device_info(arm):
    result = {}
    try:
        result["freeMB"] = shutil.disk_usage(HOME).free // 1_000_000
        if arm:
            import arm_steam
            available = arm_steam.status()
            result.update(armProton=available["proton"], armFex=available["fex"])
    except OSError:
        pass
    return result


def inventory():
    if os.getuid() != 1000 or os.geteuid() != 1000:
        return []
    entries = []
    try:
        games = native_games.request({"action": "native-status"})
        entries = [dict(id="native:" + g["id"], name=g["name"], source=g["source"], detail=g["detail"],
                        **({"updateAvailable": True} if g.get("updateAvailable") else {}),
                        **({"usbPlayable": True} if g.get("usbPlayable") else {}),
                        **({"gameCover": g["gameCover"]} if g.get("gameCover") else {}),
                        **({"premiumRequired": True} if g.get("premiumRequired") else {}),
                        **({"developerRequired": True} if g.get("developerRequired") else {}),
                        **({"entitled": g.get("entitled") is True}
                           if g.get("premiumRequired") or g.get("developerRequired") else {}))
                   for g in games.get("games", []) if g["installed"] or g.get("usbPlayable")]
        if wine():
            entries.extend(dict(g, id="exe:" + g["id"]) for g in exe_list())
    except (OSError, RuntimeError, ValueError):
        pass  # An unreadable games directory must not disable the system menu.
    return entries


def progress(message):
    with _lock:
        _task["message"] = message


def worker(job):
    failed = True
    message = "Einrichtung fehlgeschlagen. Prüfe Verbindung und freien Speicher."
    try:
        if job == "wine":
            zocko_deck.install_flatpak("update" if wine() else "install", REF, MINIMUM, "Wine", wine)
            message = "Wine ist eingerichtet."
        else:
            import arm_steam
            arm_steam.provision("fex" if job == "fex" else "install", progress)
            message = "FEX-Gastsystem ist eingerichtet." if job == "fex" else "Steam für ARM64 wurde eingerichtet."
        failed = False
    except ValueError as exc:
        message = str(exc)[:240]
    except (OSError, RuntimeError, subprocess.SubprocessError):
        pass
    finally:
        with _lock:
            _task.update(busy=False, failed=failed, message=message)


def request(data):
    invalid = {"ok": False, "error": "Auf diesem Gerät ist die Aktion nicht verfügbar."}
    if (os.getuid() != 1000 or os.geteuid() != 1000 or type(data) is not dict
            or os.uname().machine not in ("x86_64", "aarch64")):
        return invalid
    try:
        action = data.get("action")
        if data == {"action": "games-status"}:
            with _lock:
                response = dict(_task)
            if pc():
                response.update(wine=wine(), games=exe_list(), minimum=MINIMUM)
            else:
                import arm_steam
                response.update(arm=arm_steam.status(), minimum=arm_steam.MIN_FREE_GIB)
            return dict(response, ok=True, free=shutil.disk_usage(HOME).free // 1024**3)
        if data == {"action": "games-exe", "id": data.get("id"), "confirm": "yes"} and pc():
            play(data.get("id"))
            return {"ok": True}
        if action not in ("games-wine", "games-arm", "games-fex") or data != {"action": action, "confirm": "yes"}:
            return invalid
        if pc() != (action == "games-wine"):
            return invalid
        if not pc():
            import arm_steam
            state = arm_steam.status()
            if action == "games-fex" and (not state["ready"] or state["fex"]):
                return invalid
            if shutil.disk_usage(HOME).free < arm_steam.MIN_FREE_GIB * 1024**3:
                return {"ok": False, "error": f"Für die Einrichtung müssen {arm_steam.MIN_FREE_GIB} GiB frei sein."}
            if action == "games-arm" and (not state["canInstall"] or state["ready"]):
                return invalid
        with _lock:
            if _task["busy"]:
                return {"ok": False, "error": "Ein Download läuft bereits."}
            thread = threading.Thread(target=worker, args=(action[6:],), daemon=True)
            thread.start()
            _task.update(busy=True, failed=False, job=action[6:], message="Einrichtung läuft. Lass das Gerät eingeschaltet.")
            return dict(ok=True, **_task)
    except ValueError as exc:
        return {"ok": False, "error": str(exc)[:240]}
    except (OSError, RuntimeError):
        return {"ok": False, "error": "Spiel oder Laufzeit nicht erreichbar. Prüfe den Spieleordner."}
