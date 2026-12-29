"""Experimental Xbox emulation in the unprivileged OS session.

ARM64 uses the system image's Libretro cores and glibc/Vulkan runtime.
The x86-64 build uses xemu on Flathub or Xenia Canary in Freedesktop.
No browser-supplied paths, firmware downloads or host executable imports.
"""
from functools import lru_cache
import hashlib
from http.client import HTTPException
import os
from pathlib import Path
import re
import shutil
import stat
import struct
import subprocess
import tempfile
import threading
import time
import tomllib
import urllib.parse
import urllib.request

import hardware
import pcsetup
import xbox_disc
import zocko_deck

HOME = Path.home()
BIOS = Path("/media/zocko/BIOS/xbox")
XEMU = "app.xemu.xemu"
PLATFORM = "org.freedesktop.Platform"
BRANCH = "26.08"
XENIA = "9f27f98"
URL = f"https://github.com/xenia-canary/xenia-canary/releases/download/{XENIA}/xenia_canary_linux.AppImage"
SIZE = 17095160
SHA256 = "6fe3eec2fec791de14db7889a49774b641f9ccf4979bb33b188613fcbaba8fdf"
PROFILE = ".var/app/app.xemu.xemu/data/xemu/xemu/zocko"
STORAGE = ".local/share/zocko/xenia"
FILES = {"bootrom_path": "mcpx_1.0.bin", "flashrom_path": "bios.bin", "hdd_path": "xbox_hdd.qcow2"}
ARM_ROOT = ".local/share/zocko/console-system"
ARM_FILES = {**FILES, "flashrom_path": "Complex_4627v1.03.bin"}
ARM_CORES = {"xbox": "xemu", "xbox360": "xenia_edge"}
SYSTEMS = ("xbox", "xbox360")
CORE_MISSING = "Der Xbox-Systemkern fehlt oder ist beschädigt. Prüfe unter System → Softwareupdate, ob ein Update verfügbar ist."
MIB = 1024**2
_lock = threading.Lock()
_profile_lock = threading.Lock()
_task = dict(busy=False, message="")


def check(valid, error):
    if not valid:
        raise ValueError(error)


def ref(system, arch):
    return f"app/{XEMU}/{arch}/stable" if system == "xbox" else f"runtime/{PLATFORM}/x86_64/{BRANCH}"


def deployed(package):
    return (HOME / ".local/share/flatpak" / package / "active").is_dir()


def trusted(package):
    return (pcsetup.output([zocko_deck.FLATPAK, "info", "--user", "--show-origin", package]) or "").strip() == "flathub"


def gl4():
    env = dict(os.environ, LC_ALL="C")
    try:
        process = subprocess.run(["/usr/bin/glxinfo", "-B"], check=True, timeout=2, env=env,
                                 stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return False
    out = process.stdout.decode("utf-8", "replace")
    renderer, accelerated = hardware._gl(out)
    gl = re.search(r"^OpenGL (?:core profile )?version string:\s+(\d+)\.", out, re.M)
    return bool(gl and int(gl[1]) >= 4 and accelerated is True)


def engine(system, arch):
    if system == "xbox":
        return "xemu"
    return "Xenia Edge" if arch == "aarch64" else "Xenia Canary"


def arm_core(system):
    import zocko_cores
    try:
        return zocko_cores.installed(ARM_CORES[system])
    except (OSError, ValueError, RuntimeError):
        return None


@lru_cache(maxsize=8)
def capability(system, arch, period):
    # Avoid repeatedly waking the GPU when the library refreshes.
    if arch == "aarch64":
        name, version, _ = hardware._vk(hardware._probe("/usr/bin/vulkaninfo", "--summary"))
        # The ARM64 runtime contains the Broadcom ICD only. Never count lavapipe.
        if (not name or not re.search(r"v3d\s+7[.]1\b", name, re.I)
                or tuple(map(int, version.split(".")[:2])) < (1, 1)):
            return False, "Für die Xbox-Emulation auf dem Pi 5 brauchst du V3D 7.1 mit Vulkan 1.1 oder neuer."
        return True, f"Vulkan {version}. Die Emulation ist experimentell. Manche Spiele laufen langsam oder starten nicht."
    if arch != "x86_64" or not pcsetup.system_tool(zocko_deck.FLATPAK):
        return False, "Passendes ZOCKO-OS-Abbild mit Flatpak erforderlich."
    if system == "xbox360":
        flags = re.findall(r"^flags\s*:\s*(.*)$", hardware._read(Path("/proc/cpuinfo")), re.M)
        if not flags or not all("avx" in row.split() for row in flags):
            return False, "Der Prozessor stellt kein AVX für Xenia Canary bereit."
        if not hardware._vk(hardware._probe("/usr/bin/vulkaninfo", "--summary"))[0]:
            return False, "Xenia Canary benötigt eine Grafikkarte mit Vulkan."
        return True, "Xenia Canary für Linux ist experimentell."
    if not gl4():
        return False, "xemu benötigt beschleunigtes Desktop-OpenGL 4.0."
    return True, "xemu für Xbox ist experimentell."


def regular(path):
    check(path.is_absolute() and path.resolve() == path, "Ungültiger Pfad im Xbox-Ordner.")
    info = path.lstat()
    check(stat.S_ISREG(info.st_mode) and info.st_nlink == 1, "Nur einzelne Dateien ohne Verknüpfungen verwenden.")
    return info


def standalone_disk(path, size):
    # https://www.qemu.org/docs/master/interop/qcow2.html
    # Reject backing chains, encryption and external data *before* opening in xemu.
    with path.open("rb") as stream:
        header = stream.read(104)
        if len(header) != 104:
            return False
        magic, version, offset, length, bits, virtual, crypt = struct.unpack_from(">4sIQIIQI", header)
        if (magic != b"QFI\xfb" or version not in (2, 3) or offset or length or crypt
                or not 9 <= bits <= 21 or not 0 < virtual <= 128 * 1024**3 or size < (1 << bits)):
            return False
        start = 72
        if version == 3:
            start = int.from_bytes(header[100:104], "big")
            if (start < 104 or start % 8 or int.from_bytes(header[72:80], "big") & ~1
                    or int.from_bytes(header[88:96], "big") & 2):
                return False
        # The feature name table is safe. Unknown extensions are not required
        # for the standard Xbox disk and must not introduce external paths.
        while start + 8 <= 1 << bits:
            stream.seek(start)
            kind, length = struct.unpack(">II", stream.read(8))
            if kind == 0:
                return length == 0
            if kind != 0x6803F857:
                return False
            start += 8 + ((length + 7) & ~7)
        return False


def inputs(folder, arm=False):
    total = 0
    files = ARM_FILES if arm and folder != BIOS else FILES
    for field, name in files.items():
        path = folder / name
        try:
            size = regular(path).st_size
            total += size
            if field == "hdd_path":
                check(standalone_disk(path, size), "Eigenständige Xbox-Festplatte im QCOW2-Format ohne externe Dateien erforderlich.")
            elif field == "bootrom_path":
                check(size == 512, "mcpx_1.0.bin muss 512 Byte groß sein.")
            else:
                if arm:
                    check(size in (256 * 1024, MIB), "Für den Pi braucht bios.bin 256 oder 1024 KiB.")
                else:
                    check(size in (256 * 1024, 512 * 1024, MIB), "Prüfe die Größe von bios.bin (256, 512 oder 1024 KiB).")
        except FileNotFoundError:
            # The pinned ARM64 build supplies an open source dashboard disk.
            # Never replace an existing HDD or treat a dangling link as absent.
            if arm and field == "hdd_path" and not os.path.lexists(path):
                continue
            raise ValueError(f"{name} fehlt in BIOS/xbox/ auf der ZOCKO-Karte." if folder == BIOS
                             else f"{name} fehlt im gespeicherten Xbox-Profil.") from None
    return total


def paths():
    return {key: str(HOME / PROFILE / name) for key, name in FILES.items()}


def profile(arm):
    return HOME / ARM_ROOT / "xemu" if arm else HOME / PROFILE


def check_space(total):
    check(shutil.disk_usage(HOME).free > total + 1536 * MIB,
          "Zu wenig Platz für die Xbox-Festplatte und 1,5 GiB Reserve.")


def profile_ok(arm=False):
    directory = profile(arm)
    inputs(directory, arm)
    if arm:
        eeprom = directory / "xbox_eeprom.bin"
        if os.path.lexists(eeprom):
            regular(eeprom)
        return
    config = directory / "xemu.toml"
    message = "Prüfe die Dateipfade im gespeicherten Xbox-Profil."
    check(regular(config).st_size <= MIB, message)
    try:
        with config.open("rb") as data:
            files = tomllib.load(data)["sys"]["files"]
        check(all(files[key] == name for key, name in paths().items()), message)
    except (KeyError, TypeError, ValueError):
        raise ValueError(message) from None


def prepare(arm=False):
    # Concurrent requests must never publish over an existing user profile.
    with _profile_lock:
        _prepare(arm)


def _prepare(arm):
    directory = profile(arm)
    check(directory.resolve() == directory, "Ungültiger Xbox-Profilordner.")
    if os.path.lexists(directory):
        profile_ok(arm)
        return
    check_space(inputs(BIOS, arm))
    directory.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
    # Publish a complete new profile in one step. Updates never overwrite saves.
    with tempfile.TemporaryDirectory(dir=directory.parent) as temp:
        target = Path(temp)
        names = ARM_FILES if arm else FILES
        for field, name in FILES.items():
            if arm and field == "hdd_path" and not os.path.lexists(BIOS / name):
                continue
            shutil.copyfile(BIOS / name, target / names[field])
        inputs(target, arm)
        if not arm:
            config = "[general]\nshow_welcome = false\n[sys.files]\n"
            for key, path in paths().items():
                config += f'{key} = "{path}"\n'
            (target / "xemu.toml").write_text(config)
        check(not os.path.lexists(directory), "Xbox-Profil wurde geändert. Bitte erneut starten.")
        target.rename(directory)


class ReleaseRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        url = urllib.parse.urlsplit(newurl)
        check(url.scheme == "https" and url.netloc in ("release-assets.githubusercontent.com", "objects.githubusercontent.com"),
              "Unbekanntes Xbox-Downloadziel.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def binary():
    return HOME / STORAGE / XENIA / "xenia_canary_linux.AppImage"


@lru_cache(maxsize=4)
def digest_matches(path, stamp):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest() == SHA256


def verified(path, cached=False):
    try:
        info = regular(path)
        if info.st_size != SIZE or not info.st_mode & stat.S_IXUSR:
            return False
        # Refreshes can reuse a digest. Always reread on download and launch.
        if cached:
            return digest_matches(path, (info.st_dev, info.st_ino, info.st_ctime_ns, info.st_mtime_ns))
        return digest_matches.__wrapped__(path, None)
    except (OSError, ValueError, RuntimeError):
        return False


def get_xenia():
    image = binary()
    check(image.resolve() == image, "Ungültiger Xenia-Ordner.")
    image.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
    if verified(image):
        return
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), ReleaseRedirect)
    request = urllib.request.Request(URL, headers={"User-Agent": "ZOCKO", "Accept-Encoding": "identity"})
    with tempfile.TemporaryDirectory(dir=image.parent) as work:
        candidate = Path(work) / image.name
        with opener.open(request, timeout=35) as response, candidate.open("xb") as dest:
            check(response.status == 200, "Xenia-Download nicht verfügbar.")
            remaining = SIZE + 1
            while remaining and (chunk := response.read(min(MIB, remaining))):
                dest.write(chunk)
                remaining -= len(chunk)
        candidate.chmod(0o700)
        check(verified(candidate), "Xenia-Download unvollständig oder Prüfsumme falsch. Prüfe die ZOCKO-Version.")
        candidate.replace(image)


def device(system, arch):
    arm = arch == "aarch64"
    # Both ARM cores use the same V3D gate. Launch vulkaninfo only once per interval.
    available, message = capability("xbox" if arm else system, arch, int(time.monotonic() // 60))
    result = dict(available=available, installed=False, ready=False, detail=message,
                  arm=arm, engine=engine(system, arch))
    if not available:
        return result
    try:
        installed = bool(arm_core(system)) if arm else (
            deployed(ref(system, arch)) and (system == "xbox" or verified(binary(), cached=True)))
        result["installed"] = installed
        if arm and not installed:
            result["detail"] = CORE_MISSING
            return result
        if system == "xbox":
            if os.path.lexists(profile(arm)):
                profile_ok(arm)
            else:
                total = inputs(BIOS, arm)
                if not arm:
                    result["detail"] += " Eigene Dateien gefunden. Bitte die Einrichtung bestätigen."
                    return result
                check_space(total)
                result["detail"] += " Beim ersten Start kopiert ZOCKO deine Xbox-Dateien in ein privates Profil."
        result["ready"] = installed
    except ValueError as exc:
        result["detail"] += " " + str(exc)
    except (OSError, RuntimeError, struct.error):
        result["detail"] += " Prüfe die Xbox-Dateien."
    return result


def worker(system, arch):
    message = "Einrichtung fehlgeschlagen. Prüfe den Speicherplatz, die Verbindung und die Paketquelle."
    try:
        check(arch == "x86_64", "Die Xbox-Kerne sind im Pi-System enthalten.")
        if system == "xbox":
            if profile(False).exists():
                profile_ok()
            else:
                inputs(BIOS)
        package = ref(system, arch)
        update = deployed(package)
        zocko_deck.install_flatpak("update" if update else "install", package, 4,
                                  "xemu" if system == "xbox" else "Freedesktop", lambda: deployed(package))
        check(trusted(package), "Die installierte Laufzeit stammt nicht von Flathub.")
        if system == "xbox360":
            get_xenia()
        if system == "xbox":
            prepare()
        message = engine(system, arch) + " eingerichtet."
    except ValueError as exc:
        message = str(exc)[:240]
    except (OSError, HTTPException, RuntimeError, subprocess.SubprocessError, struct.error):
        pass
    finally:
        with _lock:
            _task.update(busy=False, message=message)


def request(data):
    invalid = {"ok": False, "error": "Xbox-Aktion nicht verfügbar."}
    if type(data) is not dict or os.getuid() != 1000 or os.geteuid() != 1000:
        return invalid
    arch = os.uname().machine
    if data == {"action": "xbox-status"}:
        with _lock:
            response = dict(_task)
        return dict(ok=True, devices={key: device(key, arch) for key in SYSTEMS}, **response)
    system = data.get("system")
    if arch != "x86_64" or system not in SYSTEMS or data != {"action": "xbox-install", "system": system, "confirm": "yes"}:
        return invalid
    available, detail = capability(system, arch, int(time.monotonic() // 60))
    if not available:
        return dict(ok=False, error=detail)
    with _lock:
        if _task["busy"]:
            return dict(ok=False, error="Einrichtung läuft bereits.")
        thread = threading.Thread(target=worker, args=(system, arch), daemon=True)
        thread.start()
        _task.update(busy=True, message="Einrichtung läuft. Lass das Gerät eingeschaltet.")
        return dict(ok=True, **_task)


def disc(system, game):
    """Check sector 32 and the root directory for the correct generation."""
    bad = ("Xbox braucht eine XISO-Datei mit default.xbe." if system == "xbox"
           else "Xbox 360 braucht ein ISO-Abbild mit default.xex.")
    check(game.suffix.lower() == ".iso" and str(game).isprintable() and ":" not in str(game)
          and "\\" not in str(game), bad)
    size = regular(game).st_size
    with game.open("rb") as file:
        xbox_disc.validate(system, file, size)


def arm_command(system, game):
    import emulator_pads
    import game_graphics
    import zocko_cores

    core = arm_core(system)
    check(core, CORE_MISSING)
    root = HOME / ARM_ROOT
    work = root / ("xemu" if system == "xbox" else "Xenia-Edge")
    check(work.resolve() == work and re.fullmatch(r"/[A-Za-z0-9._/-]+", str(root)),
          "Ungültiger Xbox-Spielstandordner.")
    if system == "xbox":
        # command() has checked the disc or the explicit dashboard action.
        prepare(True)
    else:
        work.mkdir(parents=True, mode=0o700, exist_ok=True)
    opt = game_graphics.xbox_options(ARM_CORES[system])
    check(re.fullmatch(r"/[A-Za-z0-9._/-]+", opt), "Ungültiger Laufzeitordner.")
    cfg = game_graphics._fragment(f'system_directory = "{root}"\ncore_options_path = "{opt}"\n'
                                  'global_core_options = "true"\nvideo_fullscreen = "true"\n'
                                  'config_save_on_exit = "false"\n')
    argv = [zocko_cores.WRAPPER, "-L", str(core)]
    if game is not None:
        argv.append(str(game))
    argv = emulator_pads.configure(argv, system, "retroarch")
    if argv[1] == "--appendconfig":
        argv[2] += "|" + cfg
        return argv
    return [argv[0], "--appendconfig", cfg, *argv[1:]]


def command(system, game_path: Path | None):
    check(os.getuid() == os.geteuid() == 1000 and system in SYSTEMS, "Xbox-Start nicht verfügbar.")
    arch = os.uname().machine
    state = device(system, arch)
    check(state["ready"], state["detail"] + ("" if state["arm"] else " Öffne die Einrichtung unter PlayStation und Xbox."))
    if game_path is not None:
        disc(system, game_path)
    else:
        check(system == "xbox", "Kein Dashboard für Xbox 360.")
    if arch == "aarch64":
        return arm_command(system, game_path)
    check(trusted(ref(system, arch)), "Xbox-Laufzeit aus unbekannter Quelle.")
    _, app, _, branch = ref(system, arch).split("/")
    args = [zocko_deck.FLATPAK, "run", "--user", "--arch=" + arch, "--branch=" + branch,
            "--nofilesystem=host:reset", "--unshare=network", "--nodevice=all", "--device=dri", "--device=input",
            "--share=ipc", "--socket=x11", "--socket=pulseaudio"]
    if game_path is not None:
        args.append(f"--filesystem={game_path}:ro")
    if system == "xbox":
        args += [app, "-full-screen", "-config_path", str(HOME / PROFILE / "xemu.toml")]
        return args + (["-dvd_path", str(game_path)] if game_path is not None else [])
    image = binary()
    check(verified(image), "Xenia-Prüfsumme falsch. Bitte die Einrichtung erneuern.")
    saves = HOME / STORAGE / "saves"
    check(saves.resolve() == saves, "Ungültiger Xenia-Spielstandordner.")
    saves.mkdir(mode=0o700, exist_ok=True)
    return args + [f"--filesystem={image}:ro", f"--filesystem={saves}", f"--command={image}",
                   "--env=APPIMAGE_EXTRACT_AND_RUN=1", app, "--gpu=vulkan", "--hid=sdl", "--fullscreen=true",
                   f"--storage_root={saves}", str(game_path)]
