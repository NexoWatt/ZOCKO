"""Local Premium catalogue entry for ZOCKO OS with a pinned, private ASCHORBIT build."""
import ctypes
import fcntl
import shutil
from contextlib import contextmanager, ExitStack
import downloads
import usb_games
import hashlib
import json
import math
import os
from pathlib import Path
import re
import stat
import tempfile
import zipfile

from zocko_games import Package, InvalidPackage, FOLDER

VERSION = '0.3.1'
PREFIX = "ASCHORBIT-USB-0.3.1"
MARKER = ".zocko-aschorbit"
LAUNCHER = "ASCHORBIT"
BLOCK = 512 * 1024
PACKAGES = {
    'aarch64': Package('ASCHORBIT-USB-0.3.1-ARM64.zip', 74266618, 'a2108100262a0517885769cf72df628b30a729301a3fa39c510abf8bd5be844e'),
    'x86_64': Package('ASCHORBIT-USB-0.3.1-x86_64.zip', 76342730, '2e38046266ba1b125d74387ffeb49a8b35ce633358078b4f8d5c9c56aac59682'),
}
FILES = {'aarch64': {'ASCHORBIT': (68216816, '2f3b1e66480bdf89f96de6ae404b0d74becf577e111d4e46f521ead2830d9d81'),
             'ASCHORBIT.pck': (48819724, '236093cf7f56b86de20baf90c647859ee8996ffb61e6146c26da877daec5268a'),
             'Hinweise.txt': (411, '0de37bd21386bf030e466eb4ca7a6a53ecb442fea16c8d195fb7a4fb479a987b'),
             'Lizenzen/Godot.txt': (95108, '16653774ad0225fd9b9a16f7f7ded5729fba29c6c3473759ca89526aedca42e3'),
             'Lizenzen/barlow-condensed-OFL.txt': (4377, '186d750eb496a4c17a76385f82be6aea2ac1cf2de074a811d63786cf374ea73f'),
             'Lizenzen/dm-mono-OFL.txt': (4484, '2bada5ea45c3c63b7f1ea1f88ce9672c9e4f0c42b2c3b7378949084fe55a3066'),
             'Lizenzen/space-grotesk-OFL.txt': (4495, '564ce565c371c5e5bbf286006565a7c9aa55a9f56e7ca58d56e05d649dd61a72')},
 'x86_64': {'ASCHORBIT': (75827976, '77e938a3972b53b277f6a0a8cab425cdb005b2331aa8081b81016ac218c7cee2'),
            'ASCHORBIT.pck': (48819740, '722e0e0c93104131e376f1360182c5b63e8e4499337a84c4c275410b65529da1'),
            'Hinweise.txt': (412, '3b01e09090cbc3346d5003606c16b7527ae74aed7d3860e250ed5172b8cc9863'),
            'Lizenzen/Godot.txt': (95108, '16653774ad0225fd9b9a16f7f7ded5729fba29c6c3473759ca89526aedca42e3'),
            'Lizenzen/barlow-condensed-OFL.txt': (4377, '186d750eb496a4c17a76385f82be6aea2ac1cf2de074a811d63786cf374ea73f'),
            'Lizenzen/dm-mono-OFL.txt': (4484, '2bada5ea45c3c63b7f1ea1f88ce9672c9e4f0c42b2c3b7378949084fe55a3066'),
            'Lizenzen/space-grotesk-OFL.txt': (4495, '564ce565c371c5e5bbf286006565a7c9aa55a9f56e7ca58d56e05d649dd61a72')}}
RUNTIME = Path("/opt/zocko-retro")
MARKERS = {'aarch64': '96a34af8069cb504ad841527445e48b8', 'x86_64': '4595e72d84dd11e1dbbce2c69fc84f03'}


PORTABLE = Path("/run/user/1000/aschorbit-usb")


@contextmanager
def _source(home, package):
    # Only the read-only, device-checked game stick. No fallback to a local
    # or downloaded archive. Recheck the mount identity after the final read.
    with ExitStack() as stack:
        try:
            root, _ = stack.enter_context(usb_games._mounted())
            folder = os.open(FOLDER, downloads.DIR, dir_fd=root)
            stack.callback(os.close, folder)
            fd = os.open(package.name, downloads.READ, dir_fd=folder)
            src = stack.enter_context(os.fdopen(fd, "rb"))
            file = os.fstat(fd)
        except (OSError, RuntimeError) as exc:
            raise InvalidPackage("Spielestick mit ROMs/ZOCKO-Spiele/" + package.name + " anschließen.") from exc
        if not (stat.S_ISREG(file.st_mode) and file.st_nlink == 1
                and file.st_dev == os.fstat(root).st_dev and file.st_size == package.size):
            raise InvalidPackage("Das USB-Paket ist unvollständig oder hat eine andere Version.")
        yield src


def _files(arch):
    return dict(FILES[arch])


def _stamp(arch):
    return f"{VERSION}\n{PACKAGES[arch].sha}\n".encode("ascii")


def _safe(path):
    info = path.lstat()
    return (path.resolve(strict=True) == path and stat.S_ISREG(info.st_mode)
            and info.st_nlink == 1 and info.st_uid == os.geteuid()
            and info.st_mode & 0o077 == 0)


def _version(root):
    stamp = root / MARKER
    try:
        if _safe(stamp) and stamp.stat().st_size <= 100:
            old = stamp.read_bytes().partition(b"\n")[0]
            if re.fullmatch(rb"[0-9]{1,6}(\.[0-9]{1,6}){2}", old):
                return old.decode("ascii")
    except (OSError, RuntimeError):
        pass
    return ""


def _older(root):
    version = _version(root)
    return bool(version) and tuple(map(int,version.split("."))) < tuple(map(int,VERSION.split(".")))


def _arena(home, arch):
    """Only expose bounded numeric results on the local game tile."""
    try:
        path = home / ".local/share/ZOCKO/Aschorbit/leistungstest.json"
        if path.resolve(strict=True) != path:
            return ""
        with os.fdopen(os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW), "rb") as stream:
            info = os.fstat(stream.fileno())
            if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid()
                    or info.st_size > 4096 or info.st_nlink != 1):
                return ""
            result = json.loads(stream.read(4097))
        expected = "arm64" if arch == "aarch64" else "x86_64"
        if (type(result) is not dict or result.get("szene") != "Arena"
                or result.get("architektur") != expected):
            return ""
        adapter = result.get("grafik")
        if type(adapter) is not str or not adapter or adapter == "headless":
            return ""
        if any(s in adapter.lower() for s in ("llvmpipe", "softpipe", "swrast")):
            return "Softwaregrafik erkannt. Bitte den Grafiktreiber prüfen."
        fps, p95, slow, count, duration = (result[k] for k in ("fps", "p95_ms", "ueber_50_ms", "bilder", "sekunden"))
        if (not all(type(n) in (float, int) and math.isfinite(n) for n in (fps, p95, slow, count, duration))
                or not (0 < fps <= 2000 and 0 < p95 <= 60000 and 0 <= slow <= count <= 100000)
                or count != int(count) or slow != int(slow) or not 19 <= duration <= 60
                or abs(fps * duration - count) > 1):
            return ""
        label = "Boss-Stresstest" if result.get("lastprofil") == "Brandherz" and result.get("gegner") == 24 else "Letzter Arenatest"
        return (f"{label} · {fps:.1f} FPS · P95 {p95:.1f} ms · {int(slow)} Bilder über 50 ms").replace(".", ",")
    except (OSError, ValueError, RuntimeError, OverflowError, KeyError):
        return ""


def status(home, root, arch):
    reason = ""
    package = PACKAGES[arch]
    try:
        with _source(home, package):
            pass
    except InvalidPackage as exc:
        reason = str(exc)
    except OSError:
        reason = "Der Spielestick wurde gewechselt. Bitte den Store erneut öffnen."
    return dict(source="ZOCKO", version=VERSION, freeGame=False, packageName=package.name,
                sourceMode="usb", packageAvailable=not reason, updateAvailable=_older(root), installedVersion=_version(root),
                lastArena=_arena(home, arch)), reason


def valid(root, arch, machine, *, full=False):
    """Cheap checks for the menu. Hash every installed asset again before launching."""
    marker = root / MARKER
    try:
        if (not _safe(marker) or marker.stat().st_size != len(_stamp(arch))
                or marker.read_bytes() != _stamp(arch)):
            return False
        for name, (size, digest) in _files(arch).items():
            path = root / name
            if (not _safe(path) or path.stat().st_size != size
                    or bool(path.stat().st_mode & 0o100) != (name == LAUNCHER)):
                return False
            if name == LAUNCHER:
                with path.open("rb") as binary:
                    head = binary.read(20)
                if (head[:6] != b"\x7fELF\x02\x01"
                        or int.from_bytes(head[18:20], "little") != machine):
                    return False
            if full:
                with path.open("rb") as stream:
                    if hashlib.file_digest(stream, "sha256").hexdigest() != digest:
                        return False
        return True
    except (OSError, RuntimeError):
        return False


def running(target):
    executable = str(target / LAUNCHER)
    for link in Path("/proc").glob("[0-9]*/exe"):
        try:
            if os.readlink(link) == executable:
                return True
        except OSError:
            pass
    return False


def command(root, arch, *, full_hd=True):
    pi = arch == "aarch64"
    # Request a bounded initial window on the Pi. Fullscreen follows the
    # connected display. Dynamic resolution belongs to the in-game 3D views.
    window = ["--resolution", "1920x1080" if full_hd else "1280x720"] if pi else []
    return [str(root / LAUNCHER), *window, "--fullscreen", "--display-driver", "x11",
            "--rendering-method", "gl_compatibility", "--rendering-driver",
            "opengl3_es" if pi else "opengl3", "--audio-driver", "PulseAudio",
            "--", "--zocko"] + (["--pi"] if pi else [])


@contextmanager
def _volatile(home, arch):
    # /run is tmpfs. The launcher retains this context through proc.wait().
    # Retain no game payload on the data partition after a portable launch.
    parent = PORTABLE.parent
    info = parent.stat()
    if parent.resolve() != parent or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise ValueError("Der geschützte Arbeitsspeicher für das Spiel fehlt.")
    flags = os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CREAT
    with os.fdopen(os.open(parent / ".aschorbit-usb.lock", flags, 0o600), "r+b") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise ValueError("ASCHORBIT läuft bereits.") from exc
        if PORTABLE.exists() or PORTABLE.is_symlink():
            # Never recursively delete an unfamiliar directory.
            if (PORTABLE.is_symlink() or not valid(PORTABLE,arch,183 if arch=="aarch64" else 62)
                    or running(PORTABLE)):
                raise ValueError("USB-Sitzung belegt. Spiel beenden oder GALAXIO neu starten.")
            shutil.rmtree(PORTABLE)
        required = PACKAGES[arch].size + sum(size for size, _ in _files(arch).values()) + 32*1024**2
        if shutil.disk_usage(parent).free < required:
            raise ValueError("Zu wenig Platz im Arbeitsspeicher für den USB-Start.")
        PORTABLE.mkdir(mode=0o700)
        try:
            try:
                install(home,PORTABLE,arch,lambda: None,lambda *_: None)
            except InvalidPackage as exc:
                raise ValueError(str(exc)) from exc
            yield PORTABLE
        finally:
            shutil.rmtree(PORTABLE,ignore_errors=True)


def launch_environment(argv, session, resources):
    import native_games
    arch = os.uname().machine
    root = native_games.STORE / arch / "aschorbit"
    portable = argv == command(PORTABLE, arch)
    if (arch not in PACKAGES or not (portable or argv == command(root, arch))
            or os.getuid() != 1000 or os.geteuid() != 1000
            or not native_games._premium_access()):
        raise ValueError("Keine aktive Premium-Freischaltung für ASCHORBIT.")
    env = godot_environment(session, arch, native_games.HOME)
    if portable:
        root = resources.enter_context(_volatile(native_games.HOME, arch))
    if not valid(root,arch,native_games.MACHINES[arch],full=True):
        raise ValueError("Spielprüfung fehlgeschlagen. Bitte das unveränderte USB-Paket verwenden.")
    return env


def godot_environment(session, arch, home):
    lib = RUNTIME / "lib"
    if (os.pread(session.fileno(), 33, 0) != MARKERS[arch].encode("ascii")
            or os.environ.get("XDG_CURRENT_DESKTOP") != "ZOCKO"
            or not os.access(RUNTIME / "ld-app", os.X_OK)
            or not (RUNTIME / "50_mesa.json").is_file()
            or (arch == "aarch64" and not (lib / "dri/v3d_dri.so").is_file())
            or not all((lib / name).is_file() for name in REQUIRED)):
        raise ValueError("Bitte zuerst die passende ZOCKO-OS-Version für ASCHORBIT installieren.")
    env = {k:v for k,v in os.environ.items() if not k.startswith(("LD_", "ZGE_", "ZOCKO_ORBIT_", "ZOCKO_GAME_", "ZOCKO_SAVE_"))}
    # The same data root is used by the installed and volatile versions.
    env.update(XDG_DATA_HOME=str(home / ".local/share"),
               LD_LIBRARY_PATH=str(lib), LIBGL_DRIVERS_PATH=str(lib / "dri"),
               __GLX_VENDOR_LIBRARY_NAME="mesa", __EGL_VENDOR_LIBRARY_FILENAMES=str(RUNTIME / "50_mesa.json"),
               ZOCKO_ORBIT_SESSION=str(session.fileno()))
    return env


REQUIRED = ("libc.so.6", "libm.so.6", "libX11.so.6", "libXcursor.so.1", "libXi.so.6",
            "libXrender.so.1", "libXext.so.6", "libXrandr.so.2", "libXinerama.so.1",
            "libXfixes.so.3", "libxkbcommon.so.0", "libpulse.so.0", "libudev.so.1",
            "libGL.so.1", "libEGL.so.1", "libGLESv2.so.2", "libfontconfig.so.1",
            "libEGL_mesa.so.0", "libGLX_mesa.so.0")


def install(home, root, arch, check, progress, *, download=False):
    if download:
        raise InvalidPackage("Diese Fassung wird ausschließlich vom USB-Spielestick geladen.")
    package = PACKAGES[arch]
    expected = _files(arch)
    # Copy once. The removable source can change while a checksum is calculated.
    with tempfile.TemporaryFile(dir=root) as snapshot:
        digest = hashlib.sha256()
        with _source(home, package) as source:
            while True:
                check()
                data = source.read(BLOCK)
                if not data:
                    break
                if snapshot.tell() + len(data) > package.size:
                    raise InvalidPackage("Die Paketgröße hat sich geändert.")
                snapshot.write(data)
                digest.update(data)
                progress(1 + 44 * snapshot.tell() // package.size, "ASCHORBIT wird geprüft …")
        if snapshot.tell() != package.size or digest.hexdigest() != package.sha:
            raise InvalidPackage("ASCHORBIT ist unvollständig oder verändert. Bitte das Originalpaket verwenden.")
        check()
        with zipfile.ZipFile(snapshot) as archive:
            members = archive.infolist()
            if len(members) != len(expected):
                raise InvalidPackage("Die Anzahl der Dateien stimmt nicht.")
            for i, member in enumerate(members):
                check()
                prefix, _, name = member.filename.partition("/")
                if (prefix != PREFIX or name not in expected or not stat.S_ISREG(member.external_attr >> 16)
                        or member.flag_bits & 1 or member.file_size != expected[name][0]):
                    raise InvalidPackage("Unerwartete Datei im ASCHORBIT-Paket.")
                # Names are allowlisted by the OS, not supplied by the UI.
                output = root / name
                output.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                filehash = hashlib.sha256()
                with archive.open(member) as src, output.open("xb") as dst:
                    while True:
                        check()
                        chunk = src.read(BLOCK)
                        if not chunk:
                            break
                        dst.write(chunk)
                        filehash.update(chunk)
                if filehash.hexdigest() != expected.pop(name)[1]:
                    raise InvalidPackage("Eine ASCHORBIT-Datei ist beschädigt.")
                output.chmod(0o700 if name == LAUNCHER else 0o600)
                progress(45 + 53 * (i + 1) // len(members), "ASCHORBIT wird installiert …")
    with (root / MARKER).open("xb") as file:
        os.fchmod(file.fileno(), 0o600)
        file.write(_stamp(arch))


def publish(stage, target, arch):
    if not target.exists():
        stage.rename(target)
        return
    exchange = getattr(ctypes.CDLL(None), "renameat2", None)
    if (not _older(target) or exchange is None
            or exchange(-100, bytes(stage), -100, bytes(target), 2) != 0):
        raise InvalidPackage("Das Update wurde abgebrochen. Die vorige Installation bleibt erhalten.")
