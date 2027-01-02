"""Experimental, opt-in Steam ARM64. Never install packages into the host OS."""
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from functools import lru_cache
import errno
import hashlib
from http.client import HTTPException
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import subprocess
import tarfile
import tempfile
from threading import Event
import time
import urllib.error
import urllib.request
import zipfile


UID = 1000
BWRAP = "/usr/bin/bwrap"
IPC_TOOLS = "/opt/zocko-steam-ipc"
PINS = Path("/usr/share/zocko/arm-runtime.json")
STEAM = ".local/share/Steam"
PRIVATE = ".local/share/zocko/steam-home"
BINARY = "steamrtarm64/steam"
RUNTIME = ".local/share/zocko/steam-arm64"
GUEST = ".local/share/fex-emu/RootFS/ArchLinux"
PROVIDER = "/usr/share/guestos/fex-mesa"
LIB = "usr/lib/aarch64-linux-gnu"
DEBIAN = "https://deb.debian.org/debian/"
VALVE = "https://client-update.steamstatic.com/"
BETA = "https://client-update.fastly.steamstatic.com/steam_client_publicbeta_linuxarm64"
FEX = "https://rootfs.fex-emu.gg/ArchLinux/2026-08-11/ArchLinux.sqsh"
FEX_SHA256 = "5d0c1a38590c68e5c2597c2c8a26d2f80170b1b738c857d63e1cdadada5f5f2a"
MIB = 1024**2
MIN_FREE_GIB = 10
DEB_WORKERS = 4
DEB_HEARTBEAT = 3


def local(name, create=False):
    """Use only the console user's real, private directories on the ext4 partition."""
    path = Path.home()
    for part in PurePosixPath(name).parts:
        path /= part
        if path.is_symlink():
            raise ValueError("Verknüpfung im Steam-Installationspfad. Prüfe deinen Datenordner.")
        if create:
            path.mkdir(mode=0o700, exist_ok=True)
        if path.exists() and (not path.is_dir() or path.stat().st_uid != UID):
            raise ValueError("Steam-Ordner gehört nicht dem Systembenutzer.")
    return path


def arm_executable(file):
    if file.is_symlink() or not file.is_file() or not os.access(file, os.X_OK):
        return False
    with file.open('rb') as stream:
        elf = stream.read(20)
    return elf[:7] == b'\x7fELF\x02\x01\x01' and elf[18:20] == b'\xb7\x00'


@lru_cache(maxsize=1)
def namespaces():
    result = subprocess.run([BWRAP, "--unshare-user", "--unshare-pid", "--ro-bind", "/", "/",
                             "--", "/bin/true"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL, timeout=5)
    return result.returncode == 0


def has_proton(steam):
    for base in ("compatibilitytools.d", "steamapps/common"):
        folder = steam / base
        if folder.is_symlink() or folder.parent.is_symlink() or not folder.is_dir():
            continue
        with os.scandir(folder) as entries:
            for index, entry in enumerate(entries):
                if index >= 4096:
                    break
                if not (entry.is_dir(follow_symlinks=False) and
                        re.search(r'proton.*(?:arm64|aarch64)', entry.name, re.I)):
                    continue
                script = Path(entry.path) / "proton"
                config = Path(entry.path) / "compatibilitytool.vdf"
                if (not script.is_symlink() and script.is_file() and script.stat().st_size
                        and os.access(script, os.X_OK) and not config.is_symlink() and config.is_file()):
                    return True
    return False


def status():
    pages = os.sysconf("SC_PAGE_SIZE")
    info = dict(ready=False, installed=False, pagesize=pages, canInstall=False, fex=False, proton=False)
    try:
        if os.uname().machine != "aarch64" or os.getuid() != UID or os.geteuid() != UID:
            raise ValueError("Steam ARM64 benötigt das Pi-System und den Systembenutzer.")
        if pages != 4096:
            raise ValueError(f"Kernel mit {pages // 1024} KiB Seiten erkannt. Steam ARM64 benötigt 4 KiB.")
        if not PINS.is_file() or not os.access(BWRAP, os.X_OK):
            raise ValueError("Steam-ARM64-Werkzeuge fehlen im Systemabbild.")
        if not namespaces():
            raise ValueError("Der Kernel erlaubt keine isolierte Steam-Umgebung.")
        steam, runtime, guest = local(STEAM), local(RUNTIME), local(GUEST)
        for name in (STEAM + "/steamrtarm64", RUNTIME + "/" + LIB, RUNTIME + "/etc",
                     PRIVATE, "ZOCKO/Downloads", GUEST + "/usr/lib"):
            local(name)
        info["installed"] = arm_executable(steam / BINARY)
        info["proton"] = has_proton(steam)
        provider = guest / "graphics_provider.json"
        info["fex"] = not provider.is_symlink() and provider.is_file() and (guest / "usr/lib").is_dir()
        if steam.exists() and not info["installed"] and any(steam.iterdir()):
            raise ValueError("Steam-Ordner enthält eine andere oder unvollständige Installation.")
        if runtime.exists() and not arm_executable(runtime / LIB / "ld-linux-aarch64.so.1"):
            raise ValueError("Die ARM64-Laufzeit ist unvollständig. Prüfe den Datenordner.")
        info["ready"] = runtime.exists() and info["installed"]
        info["canInstall"] = not info["ready"]
        info["message"] = ("Steam ARM64 erkannt. Spiele und Proton sind experimentell." if info["ready"]
                           else "Steam ARM64 und Debian-Laufzeit im Benutzerprofil einrichten.")
    except ValueError as exc:
        info["message"] = str(exc)
    except (OSError, subprocess.SubprocessError):
        info["message"] = "Die lokale Steam-Umgebung konnte nicht geprüft werden."
    return info


def sandbox(runtime, *, client_tools=False):
    # Steam looks up lsof on PATH to validate the local WebHelper connection.
    # Bind the OS copy even for old Debian installations. Do not copy tools
    # into the user's game library or extend the client's LD_LIBRARY_PATH.
    path = "/usr/bin:/usr/sbin"
    extra = []
    if client_tools:
        path = IPC_TOOLS + "/bin:" + path
        extra = ["--ro-bind", IPC_TOOLS, IPC_TOOLS]
    return [BWRAP, "--die-with-parent", "--unshare-user", "--unshare-pid", "--clearenv",
            "--setenv", "PATH", path, "--setenv", "LANG", "C.UTF-8", *extra,
            "--ro-bind", str(runtime / "usr"), "/usr", "--ro-bind", str(runtime / "etc"), "/etc",
            "--symlink", "usr/bin", "/bin", "--symlink", "usr/sbin", "/sbin",
            "--symlink", "usr/lib", "/lib", "--dev", "/dev", "--proc", "/proc",
            "--tmpfs", "/tmp", "--dir", "/var/cache", "--dir", "/run", "--symlink", "/run", "/var/run"]


# The ARM client is launched directly, without Valve's desktop steam.sh.
# Status 42 requests a post-update restart (SteamARM STEAM_FRAME_COMPAT_TOOLS
# §6). Only retry a bare UI launch once. Never replay a URI or -applaunch.
# Fixed script, all arguments are positional and are never parsed as shell text.
START_CLIENT = r"""
export LD_LIBRARY_PATH="$1"
shift
"$@"
code=$?
if [ "$code" -eq 42 ]; then
    if [ "$#" -eq 1 ]; then
        exec "$@"
    elif [ "$#" -eq 2 ]; then
        case "$2" in -bigpicture|-gamepadui) exec "$@" ;; esac
    fi
fi
exit "$code"
"""


def client_libs(root):
    folder = root + "/steamrtarm64"
    return folder + ":" + folder + "/panorama"


def _entry(root):
    return ["/bin/sh", "-c", START_CLIENT, "zocko-steam", client_libs(root), root + "/" + BINARY]


def tv_client(argv):
    """Match the native Pi client before any Steam arguments are appended."""
    entry = _entry("/home/zocko/" + STEAM)
    if (argv[:2] != [BWRAP, "--die-with-parent"] or argv[-len(entry):] != entry
            or os.environ.get("ZOCKO_SESSION") != "1" or os.environ.get("XDG_SESSION_TYPE") != "x11"
            or os.environ.get("DISPLAY") != ":0"):
        return False
    import boost
    return boost.pi5()


def client():
    info = status()
    if not info["ready"]:
        return None
    home = "/home/zocko"
    session = "/run/user/1000"
    args = sandbox(local(RUNTIME), client_tools=True)
    for key, value in dict(USER="zocko", LOGNAME="zocko", HOME=home, DISPLAY=":0",
                           XDG_RUNTIME_DIR=session, XDG_SESSION_TYPE="x11",
                           XAUTHORITY=session + "/Xauthority", PULSE_SERVER="unix:" + session + "/pulse/native",
                           LANGUAGE="de_DE:de").items():
        args += ["--setenv", key, value]
    # Private Steam home, never bind the kiosk browser profile or updater data.
    args += ["--bind", str(local(PRIVATE, True)), home,
             "--bind", str(local(STEAM)), home + "/" + STEAM,
             "--bind-try", str(local("ZOCKO/Downloads")), home + "/ZOCKO/Downloads",
             "--dev-bind", "/dev/dri", "/dev/dri", "--dev-bind-try", "/dev/input", "/dev/input",
             "--dev-bind-try", "/dev/uinput", "/dev/uinput", "--ro-bind", "/sys", "/sys",
             "--perms", "0700", "--dir", session, "--bind-try", session + "/pulse", session + "/pulse"]
    for path in ("/tmp/.X11-unix", session + "/Xauthority", "/etc/resolv.conf", "/etc/hosts", "/etc/passwd",
                 "/etc/group", "/etc/machine-id", "/etc/ssl/certs", "/run/udev/data"):
        args += ["--ro-bind-try", path, path]
    if info["fex"]:
        args += ["--ro-bind", str(local(GUEST)), PROVIDER,
                 "--setenv", "STEAM_COMPAT_GRAPHICS_PROVIDER", PROVIDER + "/graphics_provider.json"]
    root = home + "/" + STEAM
    return args + ["--chdir", root, "--", "/usr/bin/dbus-run-session", "--", *_entry(root)]


def _open_command_pipe():
    """Follow Steam's aliases inside its two bind mounts, never host symlinks."""
    home = PurePosixPath("/home/zocko")
    path = home / ".steam/steam.pipe"
    flags = os.O_PATH | os.O_NOFOLLOW
    for _ in range(8):
        for mount, source in ((home / ".steam", PRIVATE + "/.steam"), (home / STEAM, STEAM)):
            if path.is_relative_to(mount):
                break
        else:
            raise ValueError("Die Steam-Verbindung zeigt außerhalb des Steam-Profils.")
        # Pin every component. Re-open only a verified FIFO for writing so a
        # racing rename cannot turn a command into a write to an ordinary file.
        fd = os.open(Path.home(), flags | os.O_DIRECTORY)
        try:
            parts = path.relative_to(mount).parts
            prefix = PurePosixPath(source).parts
            if not parts:
                raise ValueError("Ungültiges Steam-Verbindungsziel.")
            for i, part in enumerate(prefix + parts):
                current = os.open(part, flags, dir_fd=fd)
                os.close(fd)
                fd = current
                info = os.fstat(fd)
                if info.st_uid != UID:
                    raise ValueError("Die Steam-Verbindung gehört nicht dem Systembenutzer.")
                if stat.S_ISLNK(info.st_mode):
                    if i < len(prefix):
                        raise ValueError("Verknüpfung im Steam-Installationspfad.")
                    offset = i - len(prefix)
                    # Absolute links are relative to the guest's root. In
                    # particular, .steam/root usually aliases the Steam mount.
                    target = mount.joinpath(*parts[:offset], os.readlink("", dir_fd=fd), *parts[offset + 1:])
                    path = PurePosixPath(os.path.normpath(target))
                    break
            else:
                if not stat.S_ISFIFO(info.st_mode) or info.st_nlink != 1 or info.st_mode & 0o022:
                    raise ValueError("Ungültige Steam-Verbindung. Beende Steam und prüfe das Profil.")
                return os.open(f"/proc/self/fd/{fd}", os.O_WRONLY | os.O_NONBLOCK)
        finally:
            os.close(fd)
    raise ValueError("Zu viele Verknüpfungen im Steam-Profil.")


def forward_uri(uri, *, installed_id=None, tv=False):
    """Reuse the running ARM client. False means no listener, so a cold start is appropriate.

    https://github.com/ValveSoftware/steam-for-linux/issues/10107 describes
    the Linux FIFO line 'steam <URI>' followed by LF. A new bubblewrap PID namespace cannot check the old
    client's PID. Both instances do share the same private Steam home.
    """
    match = re.fullmatch(r"steam://(install|store|run)/([1-9][0-9]{0,9})", uri) if type(uri) is str else None
    if not match or int(match[2]) >= 0xffffffff:
        raise ValueError("Ungültiger Steam-Aufruf.")
    # Only the launcher validates an installation against its registered
    # library and appmanifest. Never accept this confirmation from a web page.
    if match[1] == "run" and (type(installed_id) is not str or installed_id != match[2]):
        raise ValueError("Steam-Spiel ist nicht installiert.")
    return _send(uri, tv=tv and match[1] in ("install", "store"))


def open_big_picture():
    """Only the fixed, local client action may reopen the controller UI."""
    return _send("steam://open/bigpicture")


def _send(uri, *, tv=False):
    if os.uname().machine != "aarch64" or os.getuid() != UID or os.geteuid() != UID:
        raise ValueError("Steam ARM64 benötigt das Pi-System und den Systembenutzer.")
    try:
        try:
            fd = _open_command_pipe()
        except OSError as exc:
            if exc.errno in (errno.ENOENT, errno.ENXIO):
                return False
            raise
        try:
            # One atomic, bounded write. Backpressure must not start a second
            # Steam instance or stall the controller loop.
            line = f"steam {uri}\n".encode("ascii")
            if tv:
                # Two fixed-format FIFO records, one atomic write to the same
                # verified client. Never retry a store/installation request.
                line = b"steam steam://open/bigpicture\n" + line
            if os.write(fd, line) != len(line):
                raise ValueError("Steam konnte den Befehl nicht vollständig empfangen.")
            return True
        finally:
            os.close(fd)
    except OSError as exc:
        raise ValueError("Steam antwortet nicht. Bitte versuche es erneut oder starte Steam neu.") from exc


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        raise ValueError("Die Downloadquelle hat sich geändert. Bitte prüfe die Version von GALAXIO OS.")


def download(url, dest, limit, sha=None, exact=False, progress=None, *, cancel=None):
    if not url.startswith((DEBIAN, VALVE)) and url not in (BETA, FEX):
        raise ValueError("Unbekannte Downloadquelle.")
    deb = url.startswith(DEBIAN)
    # Socket timeouts alone cannot stop a server trickling bytes. Budget
    # the whole package across retries, allowing longer for larger archives.
    deadline = time.monotonic() + min(600, max(120, limit / 65536)) if deb else None

    def check():
        if cancel is not None and cancel.is_set():
            raise ValueError("Download abgebrochen.")
        if deadline is not None and time.monotonic() >= deadline:
            raise ValueError("Zeitlimit beim Download erreicht. Bitte erneut versuchen.")

    digest, count = hashlib.sha256(), 0
    for attempt in range(3):
        check()
        try:
            request = url
            if count:
                request = urllib.request.Request(url, headers={"Range": f"bytes={count}-"})
            with urllib.request.build_opener(NoRedirect).open(request, timeout=15 if deb else 45) as src:
                check()
                if src.status == 200:
                    # A mirror ignoring Range always starts a new file.
                    digest, count = hashlib.sha256(), 0
                elif src.status == 206 and count:
                    span = re.fullmatch(r"bytes (\d+)-(\d+)/(\d+)", src.headers.get("Content-Range", ""))
                    if not span or int(span[1]) != count or int(span[2]) + 1 != int(span[3]):
                        raise ValueError("Die Downloadquelle lieferte einen falschen Dateibereich.")
                else:
                    raise OSError("Download unvollständig")
                length = src.headers.get("Content-Length")
                total = count + int(length) if length and length.isdecimal() else None
                # HTTPResponse.read1 returns after a single socket read. Check
                # cancellation even when the response never fills a MiB.
                read = getattr(src, "read1", src.read) if deb else src.read
                with dest.open("ab" if count else "wb") as out:
                    while True:
                        check()
                        chunk = read(MIB)
                        if not chunk:
                            break
                        count += len(chunk)
                        if count > limit:
                            raise ValueError("Herstellerdatei ist größer als vorgesehen.")
                        digest.update(chunk)
                        out.write(chunk)
                        if progress and count // MIB % 8 == 0:
                            progress(f"{count // MIB} MiB geladen · {url.split('/')[2]}")
                if total is not None and count != total:
                    raise OSError("Download unterbrochen")
            check()
            if not count or (exact and count != limit) or (sha and digest.hexdigest() != sha):
                raise ValueError("Download unvollständig oder Prüfsumme falsch. Installation abgebrochen.")
            return dest
        except (OSError, HTTPException) as exc:
            code = exc.code if isinstance(exc, urllib.error.HTTPError) else None
            if code:
                exc.close()
            if getattr(exc, "errno", None) == errno.ENOSPC:
                raise ValueError("Nicht genug freier Speicher für den Download.") from exc
            permanent = code and 400 <= code < 500 and code not in (408, 429)
            if attempt == 2 or permanent:
                detail = f" (HTTP {code})" if code else ""
                if isinstance(getattr(exc, "reason", exc), TimeoutError):
                    detail = " (Zeitüberschreitung)"
                hint = "Bitte GALAXIO OS aktualisieren." if deb and code in (404, 410) else "Bitte erneut versuchen."
                raise ValueError(f"Download fehlgeschlagen bei {url.split('/')[2]}{detail}. {hint}") from exc
            if cancel is None:
                time.sleep(2**attempt)
            else:
                cancel.wait(2**attempt)


def valve_entry(manifest):
    key = 'bins_linuxarm64_linuxarm64'
    blocks = re.findall(r'"' + key + r'"\s*\{([^{}]*)\}', manifest)
    if len(blocks) == 1:
        names = re.findall(r'"file"\s+"(' + key + r'\.zip\.[a-f0-9]{40})"', blocks[0])
        hashes = re.findall(r'"sha2"\s+"([a-fA-F0-9]{64})"', blocks[0])
        if len(names) == len(hashes) == 1:
            return names[0], hashes[0].lower()
    raise ValueError("Valve stellt zurzeit kein passendes ARM64-Paket mit Prüfsumme bereit.")


# Valve's ARM package has DOS separators, non-executable Unix modes even on
# programs, and library aliases listed before their targets. Keep the staging
# tree free of symlinks, including when a later entry supplies a child path.
CLIENT_TOOLS = frozenset({
    "steam", "steamwebhelper", "steamwebhelper.sh", "steam_monitor", "steamerrorreporter",
    "gldriverquery", "vulkandriverquery", "steamsysinfo", "fossilize_replay", "gameoverlayui",
    "reaper", "streaming_client", "vgui_panel_zoo",
})
CLIENT_LIBRARIES = PurePosixPath("steamrtarm64/libs")


def unpack_client(archive, target):
    aliases, regular, seen = {}, set(), set()
    with zipfile.ZipFile(archive) as source:
        if len(source.filelist) > 20000 or sum(item.file_size for item in source.filelist) > 2 * 1024 * MIB:
            raise ValueError("Steam-Archiv überschreitet das Größenlimit.")
        # Extract exclusively into a fresh private staging directory.
        if target.is_symlink() or target.exists():
            raise ValueError("Steam-Zielordner ist bereits belegt.")
        target.mkdir(mode=0o700)
        for item in source.filelist:
            raw = item.filename.replace('\\', '/')
            name = PurePosixPath(raw)
            mode = item.external_attr >> 16
            kind = stat.S_IFMT(mode)
            if (item.orig_filename != item.filename or name.is_absolute() or '..' in name.parts
                    or not name.parts or ':' in raw or name in seen):
                raise ValueError("Ungültiger oder doppelter Pfad im Steam-Archiv.")
            seen.add(name)
            if kind == stat.S_IFLNK:
                # A Valve .so alias can name only a more specific version of
                # the same library in this directory. No paths or link chains.
                if (item.create_system != 3 or name.parent != CLIENT_LIBRARIES or raw.endswith('/')
                        or name.name not in ('libcurl.so', 'libnghttp2.so', 'libnghttp2.so.14')
                        or not 1 <= item.file_size <= 96):
                    raise ValueError("Unzulässige Verknüpfung im Steam-Archiv.")
                value = source.read(item)
                if not re.fullmatch(re.escape(name.name.encode()) + rb'(?:\.[0-9]+)+', value):
                    raise ValueError("Ungültiges Bibliotheksziel im Steam-Archiv.")
                aliases[name] = name.with_name(value.decode('ascii'))
                continue
            if kind not in (0, stat.S_IFREG, stat.S_IFDIR):
                raise ValueError("Unzulässiger Dateityp im Steam-Archiv.")
            dest = target / name
            if raw.endswith('/') or kind == stat.S_IFDIR:
                if item.file_size:
                    raise ValueError("Ungültiger Ordner im Steam-Archiv.")
                dest.mkdir(parents=True, exist_ok=True)
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            with source.open(item) as src, dest.open('xb') as out:
                shutil.copyfileobj(src, out)
            if mode & 0o111 or (name.parent == PurePosixPath('steamrtarm64') and name.name in CLIENT_TOOLS):
                dest.chmod(0o755)
            regular.add(name)
    for name, origin in aliases.items():
        # Both endpoints belong to this verified archive. Link only an
        # extracted regular file, after every archive write has finished.
        if origin not in regular or (target / name).exists():
            raise ValueError("Bibliotheksziel im Steam-Archiv fehlt oder ist belegt.")
        os.link(target / origin, target / name, follow_symlinks=False)
    if not arm_executable(target / BINARY):
        raise ValueError("Valve-Paket enthält keinen ARM64-Client.")
    (target / 'package').mkdir(exist_ok=True)
    (target / 'package/beta').write_text('publicbeta\n')
    (target / "compatibilitytools.d").mkdir(exist_ok=True)


def data_tar(stream):
    """Locate Debian's tar member in ar. Never run maintainer scripts."""
    if stream.read(8) == b'!<arch>\n':
        while header := stream.read(60):
            if len(header) != 60 or header[-2:] != b'`\n':
                break
            if header.startswith(b'data.tar.'):
                return tarfile.open(fileobj=stream, mode="r|*")
            size = int(header[48:58])
            if size < 0:
                break
            stream.seek(size + size % 2, os.SEEK_CUR)
    raise ValueError("Ungültiges Debian-Paket.")


def deb_path(name):
    path = PurePosixPath(name)
    if path.is_absolute() or '..' in path.parts:
        raise ValueError("Ungültiger Pfad im Debian-Paket.")
    if path.parts and path.parts[0] in ('lib', 'sbin', 'bin'):
        path = 'usr' / path
    return path


def unpack_deb(archive, root, links, budget):
    # Defer all links until regular files have been written. No package can
    # redirect a subsequent package write, including via absolute usrmerge links.
    with archive.open('rb') as stream, data_tar(stream) as source:
        for item in source:
            path = deb_path(item.name)
            if path.parts[:1] not in (('etc',), ('usr',)):
                continue
            budget[0] -= item.size
            budget[1] -= 1
            if min(budget) < 0:
                raise ValueError("Die Debian-Laufzeit überschreitet das Größenlimit.")
            dest = root / path
            dest.parent.mkdir(parents=True, exist_ok=True)
            if item.isdir():
                dest.mkdir(exist_ok=True)
            elif item.isreg():
                with source.extractfile(item) as src, dest.open('xb') as out:
                    shutil.copyfileobj(src, out)
                dest.chmod(0o755 if item.mode & 0o111 else 0o644)
            elif item.issym() or item.islnk():
                # Map a link as it would resolve inside / in the guest.
                origin = '/' if item.islnk() else '/' + path.parent.as_posix()
                target = os.path.normpath(os.path.join(origin, item.linkname))
                links[dest] = root / deb_path(target.lstrip('/'))


def runtime_links(root, links):
    for path, target in {
        'usr/bin/sh': 'usr/bin/dash', 'usr/bin/awk': 'usr/bin/gawk',
        'usr/bin/which': 'usr/bin/which.debianutils',
        'usr/lib/ld-linux-aarch64.so.1': LIB + '/ld-linux-aarch64.so.1',
        # Same compatibility name as the Armbian ARM64 client installer.
        LIB + '/libvpx.so.6': LIB + '/libvpx.so.9',
    }.items():
        links.setdefault(root / path, root / target)
    for path in ('usr/share/guestos/fex-mesa', 'etc/ssl/certs'):
        (root / path).mkdir(parents=True, exist_ok=True)
    for name in ('group', 'passwd', 'hosts', 'machine-id', 'resolv.conf'):
        (root / 'etc' / name).touch(exist_ok=True)
    for path, target in links.items():
        if not path.exists() and not path.is_symlink():
            path.symlink_to(os.path.relpath(target, path.parent))


def install_runtime(work, progress):
    pins = json.loads(PINS.read_text())
    if not 1 <= len(pins) <= 512 or sum(p[2] for p in pins.values()) > 1024 * MIB:
        raise ValueError("Laufzeitliste ungültig.")
    root, links, budget = work / 'root', {}, [3 * 1024 * MIB, 300000]
    root.mkdir()

    stop = Event()
    remaining = iter(pins)
    pending = {}
    checked = 0

    def fetch(name):
        path, sha, size = pins[name]
        try:
            return download(DEBIAN + path, work / (name + '.deb'), size, sha, exact=True, cancel=stop)
        except ValueError as exc:
            raise ValueError(f"Debian-Paket {name} · {exc}") from exc

    def report(detail):
        progress(f"Debian-Laufzeit · {checked} von {len(pins)} Paketen geprüft · {detail}")

    # Keep only one request per worker outstanding. A failed transfer must
    # stop its peers before the temporary directory is removed.
    with ThreadPoolExecutor(max_workers=DEB_WORKERS) as pool:
        try:
            report("Download beginnt")
            while checked < len(pins):
                while len(pending) < DEB_WORKERS:
                    if any(f.done() and f.exception() for f in pending):
                        break
                    name = next(remaining, None)
                    if name is None:
                        break
                    pending[pool.submit(fetch, name)] = name, time.monotonic()
                done, _ = wait(pending, timeout=DEB_HEARTBEAT, return_when=FIRST_COMPLETED)
                if not done:
                    name, started = next(iter(pending.values()))
                    report(f"{name} wird geladen ({int(time.monotonic() - started)} s)")
                    continue
                # Surface any completed error before unpacking other files.
                archives = [(future.result(), pending.pop(future)[0]) for future in done]
                for archive, name in archives:
                    checked += 1
                    report(f"{name} wird entpackt")
                    unpack_deb(archive, root, links, budget)
                    archive.unlink()
        finally:
            stop.set()
            for future in pending:
                future.cancel()
    runtime_links(root, links)
    if not arm_executable(root / LIB / 'ld-linux-aarch64.so.1'):
        raise ValueError("Der ARM64-Lader fehlt.")
    return root


def install_fex(work, progress):
    progress("FEX · Arch-Linux-Abbild wird geladen und geprüft.")
    image = download(FEX, work / "ArchLinux.sqsh", 2 * 1024 * MIB, FEX_SHA256, progress=progress)
    progress("FEX · x86-Bibliotheken werden entpackt.")
    # Only the temporary directory is writable. No devices, game files, profile or
    # network are exposed to the extractor. The OS never mounts the image.
    args = sandbox(local(RUNTIME)) + [
        "--unshare-net", "--unshare-ipc", "--bind", str(work), "/work",
        "--chdir", "/work", "--", "/usr/bin/unsquashfs", "-no-xattrs", "-processors", "2",
        "-d", "/work/guest", "/work/" + image.name]
    res = subprocess.run(args, timeout=1800, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL)
    guest = work / 'guest'
    provider = guest / 'graphics_provider.json'
    # squashfs-tools uses 2 for non-fatal metadata/device-node errors as non-root.
    if (res.returncode not in (0, 2) or provider.is_symlink() or not provider.is_file()
            or not (guest / 'usr/lib').is_dir() or not isinstance(json.loads(provider.read_text()), dict)):
        raise ValueError("Das FEX-Abbild konnte nicht entpackt werden.")
    guest.rename(local(GUEST))


def prepare_home():
    base = local(PRIVATE + "/.steam", True)
    for name, target in (("root", "../.local/share/Steam"), ("steam", "../.local/share/Steam"),
                         ("sdkarm64", "../.local/share/Steam/linuxarm64")):
        path = base / name
        if not path.exists() and not path.is_symlink():
            path.symlink_to(target)


def provision(action, progress_callback=None):
    """Blocking worker for SteamSetup. Caller serialises requests."""
    progress = progress_callback or (lambda message: None)
    if action not in ("install", "fex"):
        raise ValueError("Unbekannte Steam-Aktion.")
    state = status()
    if action == "install" and not state["canInstall"]:
        raise ValueError("Steam ist bereits installiert." if state["ready"] else state["message"])
    if action == "fex" and (not state["ready"] or state["fex"] or local(GUEST).exists()):
        raise ValueError("Installiere zuerst Steam und prüfe den vorhandenen FEX-Ordner.")
    if shutil.disk_usage(Path.home()).free < MIN_FREE_GIB * 1024**3:
        raise ValueError(f"Mindestens {MIN_FREE_GIB} GiB freier Platz für die Einrichtung erforderlich.")
    try:
        with tempfile.TemporaryDirectory(dir=local(".local/share/zocko", True)) as temp:
            work = Path(temp)
            if action == 'fex':
                local(str(PurePosixPath(GUEST).parent), True)
                install_fex(work, progress)
                return
            if not state["installed"]:
                progress("Steam ARM64 · Valve-Paket wird geladen und geprüft.")
                manifest = download(BETA, work / 'manifest', MIB)
                name, sha = valve_entry(manifest.read_text())
                archive = download(VALVE + name, work / "steam.zip", 512 * MIB, sha, progress=progress)
                unpack_client(archive, work / 'Steam')
            runtime = local(RUNTIME)
            if not runtime.exists():
                runtime = install_runtime(work, progress)
            progress("Steam ARM64 · Laufzeit wird geprüft.")
            steam = local(STEAM) if state["installed"] else work / "Steam"
            probe = sandbox(runtime) + ["--unshare-net", "--ro-bind", str(steam), "/steam",
                                        "--chdir", "/steam", "--", "/lib/ld-linux-aarch64.so.1",
                                        "--library-path", client_libs("/steam"), "--list"]
            # The launcher alone does not require the networking or
            # PipeWire libraries used by the actual client. Check both without
            # starting Steam or invoking the desktop session.
            targets = [BINARY]
            shared = "steamrtarm64/steamclient.so"
            if (steam / shared).is_file() and not (steam / shared).is_symlink():
                targets.append(shared)
            for relative in targets:
                result = subprocess.run(probe + ["/steam/" + relative], timeout=30, stdin=subprocess.DEVNULL,
                                        stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
                if result.returncode:
                    lib = re.search(rb'([A-Za-z0-9._+-]{1,60}\.so[.0-9]*): cannot open', result.stderr)
                    if lib:
                        raise ValueError(f"Steam ARM64 benötigt zusätzlich {lib[1].decode()}.")
                    raise ValueError("Steam ARM64 konnte die Debian-Laufzeit nicht laden.")
            prepare_home()
            # Publish completed trees on the same filesystem. Never merge with
            # or replace an existing game library.
            if runtime != local(RUNTIME):
                runtime.rename(local(RUNTIME))
            if not state["installed"]:
                steam.rename(local(STEAM))
    except (OSError, tarfile.TarError, zipfile.BadZipFile, subprocess.SubprocessError) as exc:
        raise ValueError("Steam-Paket konnte nicht eingerichtet werden. Prüfe den freien Datenbereich.") from exc
