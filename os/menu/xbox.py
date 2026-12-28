"""Experimental Xbox emulation in the unprivileged OS session.

xemu runs as its verified Flathub application. Xenia Canary ships glibc
AppImages, so launch the pinned Linux build inside Freedesktop, not on musl.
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
SOFTWARE = {"LIBGL_ALWAYS_SOFTWARE": "true", "GALLIUM_DRIVER": "llvmpipe"}
SYSTEMS = ("xbox", "xbox360")
MIB = 1024**2
_lock = threading.Lock()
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


def gl4(software):
    # xemu also creates a desktop GL 4.0 context with its Vulkan backend.
    env = dict(os.environ, LC_ALL="C")
    if software:
        env.update(SOFTWARE)
    try:
        process = subprocess.run(["/usr/bin/glxinfo", "-B"], check=True, timeout=2, env=env,
                                 stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return False
    out = process.stdout.decode("utf-8", "replace")
    renderer, accelerated = hardware._gl(out)
    gl = re.search(r"^OpenGL (?:core profile )?version string:\s+(\d+)\.", out, re.M)
    valid = ("llvmpipe" in (renderer or "").lower() if software else accelerated is True)
    return bool(gl and int(gl[1]) >= 4 and valid)


@lru_cache(maxsize=8)
def capability(system, arch, period):
    # Avoid repeatedly waking the GPU when the library refreshes.
    if system == "xbox360" and arch != "x86_64":
        return False, "Xenia Canary benötigt einen x86-64-PC mit AVX und Vulkan. Für den Pi fehlt ein passendes Linux-Paket."
    if arch not in ("x86_64", "aarch64") or not pcsetup.system_tool(zocko_deck.FLATPAK):
        return False, "Passendes ZOCKO-OS-Abbild mit Flatpak erforderlich."
    if system == "xbox360":
        flags = re.findall(r"^flags\s*:\s*(.*)$", hardware._read(Path("/proc/cpuinfo")), re.M)
        if not flags or not all("avx" in row.split() for row in flags):
            return False, "Der Prozessor stellt kein AVX für Xenia Canary bereit."
        if not hardware._vk(hardware._probe("/usr/bin/vulkaninfo", "--summary"))[0]:
            return False, "Xenia Canary benötigt eine Grafikkarte mit Vulkan."
        return True, "Xenia Canary für Linux ist experimentell."
    if arch == "aarch64":
        if not gl4(True):
            return False, "xemu benötigt OpenGL 4.0. Der CPU-Treiber llvmpipe ist nicht verfügbar."
        return True, "Pi-Test mit CPU-Grafik (llvmpipe). Sehr langsame Wiedergabe möglich."
    if not gl4(False):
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


def inputs(folder):
    total = 0
    for field, name in FILES.items():
        path = folder / name
        try:
            size = regular(path).st_size
            total += size
            if field == "hdd_path":
                check(standalone_disk(path, size), "Eigenständige Xbox-Festplatte im QCOW2-Format ohne externe Dateien erforderlich.")
            elif field == "bootrom_path":
                check(size == 512, "mcpx_1.0.bin muss 512 Byte groß sein.")
            else:
                check(size in (256 * 1024, 512 * 1024, MIB), "Prüfe die Größe von bios.bin (256, 512 oder 1024 KiB).")
        except FileNotFoundError:
            raise ValueError(f"{name} fehlt in BIOS/xbox/ auf der ZOCKO-Karte." if folder == BIOS
                             else f"{name} fehlt im gespeicherten Xbox-Profil.") from None
    return total


def paths():
    return {key: str(HOME / PROFILE / name) for key, name in FILES.items()}


def profile_ok():
    directory = HOME / PROFILE
    inputs(directory)
    config = directory / "xemu.toml"
    message = "Prüfe die Dateipfade im gespeicherten Xbox-Profil."
    check(regular(config).st_size <= MIB, message)
    try:
        with config.open("rb") as data:
            files = tomllib.load(data)["sys"]["files"]
        check(all(files[key] == name for key, name in paths().items()), message)
    except (KeyError, TypeError, ValueError):
        raise ValueError(message) from None


def prepare():
    directory = HOME / PROFILE
    check(directory.resolve() == directory, "Ungültiger Xbox-Profilordner.")
    if directory.exists():
        profile_ok()
        return
    total = inputs(BIOS)
    check(shutil.disk_usage(HOME).free > total + 1536 * MIB, "Zu wenig Platz für die Xbox-Festplatte und 1,5 GiB Reserve.")
    directory.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
    # Publish a complete new profile in one step. Updates never overwrite saves.
    with tempfile.TemporaryDirectory(dir=directory.parent) as temp:
        target = Path(temp)
        for name in FILES.values():
            shutil.copyfile(BIOS / name, target / name)
        inputs(target)
        config = "[general]\nshow_welcome = false\n[sys.files]\n"
        for key, path in paths().items():
            config += f'{key} = "{path}"\n'
        (target / "xemu.toml").write_text(config)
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
    available, message = capability(system, arch, int(time.monotonic() // 60))
    installed = deployed(ref(system, arch)) and (system == "xbox" or verified(binary(), cached=True))
    result = dict(available=available, installed=installed, ready=False, detail=message)
    if not available:
        return result
    try:
        if system == "xbox":
            if (HOME / PROFILE).exists():
                profile_ok()
            else:
                inputs(BIOS)
                result["detail"] += " Eigene Dateien gefunden. Bitte die Einrichtung bestätigen."
                return result
        result["ready"] = installed
    except ValueError as exc:
        result["detail"] += " " + str(exc)
    except (OSError, RuntimeError, struct.error):
        result["detail"] += " Prüfe die Xbox-Dateien."
    return result


def worker(system, arch):
    message = "Einrichtung fehlgeschlagen. Prüfe den Speicherplatz, die Verbindung und die Paketquelle."
    try:
        package = ref(system, arch)
        update = deployed(package)
        if system == "xbox":
            if (HOME / PROFILE).exists():
                profile_ok()
            else:
                inputs(BIOS)
        zocko_deck.install_flatpak("update" if update else "install", package, 4,
                                  "xemu" if system == "xbox" else "Freedesktop", lambda: deployed(package))
        check(trusted(package), "Die installierte Laufzeit stammt nicht von Flathub.")
        if system == "xbox":
            prepare()
        else:
            get_xenia()
        message = ("xemu" if system == "xbox" else "Xenia Canary") + " eingerichtet."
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
    if system not in SYSTEMS or data != {"action": "xbox-install", "system": system, "confirm": "yes"}:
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
    # Xenia's DiscImageDevice::Verify also allows video-partition offsets.
    offsets = (0,) if system == "xbox" else (0, 0xFB20, 0x20600, 0x2080000, 0xFD90000)
    wanted = b"default.xbe" if system == "xbox" else b"default.xex"
    with game.open("rb") as file:
        check(file.read(4) != b"QFI\xfb", bad)
        for start in offsets:
            file.seek(start + 32 * 2048)
            header = file.read(2048)
            if len(header) != 2048 or not header.startswith(b"MICROSOFT*XBOX*MEDIA"):
                continue
            sector, count = struct.unpack_from("<II", header, 20)
            pos = start + sector * 2048
            check(14 <= count <= 32 * MIB and pos + count <= size, bad)
            # Child offsets are 16-bit integers in units of four bytes.
            file.seek(pos)
            tree = file.read(min(count, 65536 * 4 + 269))
            seen, todo = set(), [0]
            while todo:
                offset = todo.pop()
                check(offset not in seen and offset + 14 <= len(tree), bad)
                seen.add(offset)
                left, right, block, length, flags, n = struct.unpack_from("<HHIIBB", tree, offset)
                check(offset + 14 + n <= len(tree), bad)
                if tree[offset+14:offset+14+n].lower() == wanted and not flags & 0x10:
                    check(length and start + block * 2048 + length <= size, bad)
                    return
                todo.extend(i * 4 for i in (left, right) if i)
    raise ValueError(bad)


def command(system, game_path: Path):
    check(os.getuid() == os.geteuid() == 1000 and system in SYSTEMS, "Xbox-Start nicht verfügbar.")
    arch = os.uname().machine
    state = device(system, arch)
    check(state["ready"], state["detail"] + " Öffne die Einrichtung unter PlayStation und Xbox.")
    check(trusted(ref(system, arch)), "Xbox-Laufzeit aus unbekannter Quelle.")
    disc(system, game_path)
    _, app, _, branch = ref(system, arch).split("/")
    args = [zocko_deck.FLATPAK, "run", "--user", "--arch=" + arch, "--branch=" + branch,
            "--nofilesystem=host:reset", "--unshare=network", "--nodevice=all", "--device=dri", "--device=input",
            "--share=ipc", "--socket=x11", "--socket=pulseaudio", f"--filesystem={game_path}:ro"]
    if system == "xbox":
        if arch == "aarch64":
            args.extend(f"--env={key}={value}" for key, value in SOFTWARE.items())
        return args + [app, "-full-screen", "-config_path", str(HOME / PROFILE / "xemu.toml"), "-dvd_path", str(game_path)]
    image = binary()
    check(verified(image), "Xenia-Prüfsumme falsch. Bitte die Einrichtung erneuern.")
    saves = HOME / STORAGE / "saves"
    check(saves.resolve() == saves, "Ungültiger Xenia-Spielstandordner.")
    saves.mkdir(mode=0o700, exist_ok=True)
    return args + [f"--filesystem={image}:ro", f"--filesystem={saves}", f"--command={image}",
                   "--env=APPIMAGE_EXTRACT_AND_RUN=1", app, "--gpu=vulkan", "--hid=sdl", "--fullscreen=true",
                   f"--storage_root={saves}", str(game_path)]
