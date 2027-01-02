"""Offline-first Kipu distribution. Only a pinned release can provide executable code.

The UI supplies neither paths nor commands. USB access stays within the same
read-only ROMs bind as the rest of the library, held open for the entire copy.
"""
from contextlib import contextmanager, ExitStack
import ctypes
from dataclasses import dataclass
import hashlib
import http.client
import io
import os
from pathlib import Path
import re
import stat
import tempfile
import time
import zipfile

import downloads
import usb_games

BOOT = Path("/media/zocko")
# The Pi OS image includes the approved offline archive in its system slot.
# A/B updates never need to overwrite a user's home or the visible FAT partition.
BUNDLED = Path("/usr/share/zocko")
FOLDER = "ZOCKO-Spiele"
VERSION = "1.7.0"
PREFIX = f"Kipu-und-Taro-{VERSION}"
MARKER = ".zocko-kipu"
LAUNCHER = "Spielen.sh"
LAUNCHER_SHA = "23750aae8be9968615501f65af05e2b9996497cdc094746aa52bf205643db0ac"
# Kipu 1.7.0 ships @napi-rs/canvas-linux-x64-musl 0.1.82. Only its
# non-AVX launch uses this second, OS-owned native binding.
PC_CANVAS = Path("/usr/lib/zocko/kipu/skia-0.1.77.node")
PC_CANVAS_SIZE = 32618168
PC_CANVAS_SHA256 = "ca8b5902847f45a6091a72c4428b9da02859eccf45054925b52849beb74dba63"
PC_RUNTIME = {
    "run/musl/node": "53c16a51d14c5d1fcb5d15cd64056afdf83ed352cc45b08763c80fdec5acafb4",
    "game/node_modules/@napi-rs/canvas/js-binding.js": "1602a483001c60f018c8345a21f5966e5177d96abd3b15275b4a7cdf68971922",
    "game/node_modules/@napi-rs/canvas-linux-x64-musl/skia.linux-x64-musl.node":
        "1f923707c3f5d71b3ee4497dd4cd167876a4c143b91f542a70fcd6aded06d9c5",
}
# Keep verified 1.6 and 1.5 installations playable until the user accepts an
# update, even offline on PC or after an interrupted transfer.
PREVIOUS_VERSION = "1.6.0"
PREVIOUS_LAUNCHER_SHA = "96a6b3ea4f4f7873cd3a560a905c5cd7f7c120f71e9879ec71400f957dc93f00"
PREVIOUS_SHA = {
    "aarch64": "b8ceef3ce3a6536a1f43dcc4f45c9c76f6900cf8bab9a2b6e293e7279d6c21c6",
    "x86_64": "0526206dbd6f670f7a7196a3f187177004c930b3649d4e111b68ea5b58382a2d",
}
LEGACY_VERSION = "1.5.0"
LEGACY_LAUNCHER_SHA = "e30d7e91a67fe7bfaf62603e9efa1073e5aef1548bb56702ae52419919434ed5"
LEGACY_SHA = {
    "aarch64": "f7f882e371586bd3a819a013bc440af05a82fb144f4eb90ac310aacb22e0fc36",
    "x86_64": "101813da34ebe98a3ba0c9f4f16e2798638718ed204b429ee33c6f7dde13d0ee",
}
# The earlier Pi preview is recognized on disk only. Its package is never
# offered for installation, downloaded, or copied into a system image.
PREVIEW_ARM_SHA = "94cb7d1f9d45f8dd18b013759e0ff278430795251510f8ca3b2924c3ea425e1e"
PREVIEW_LAUNCHER_SHA = "2764ecfca19c6c4414e4755d6958ad6df9f0f4bfe2f750aea401dacd2509b1b1"
MISSING = "Spielpaket fehlt. Bitte den USB-Spielestick verbinden."
BLOCK = 512 * 1024
PART_BYTES = 6 * 1024 * 1024
LIMIT = 300 * 1024 ** 2
# This public source is for the free ZOCKO build only. Pin the content commit
# separately from the OS branch so that moving main cannot change the binaries.
FREE_HOST = "raw.githubusercontent.com"
DISTRIBUTION_REV = "e56982677a105e8b0bfab2fab8739c4f59f4c002"


@dataclass(frozen=True)
class Package:
    name: str
    size: int
    sha: str


PACKAGES = {
    "aarch64": Package(f"{PREFIX}-ARM64.zip", 77352725,
                       "88b3fd1abe0db2e29c6730721e184981b8d22b8e1b883bdcf26251a9650c990e"),
    "x86_64": Package(f"{PREFIX}-x86_64.zip", 79759990,
                      "ebe20f94f1f710428059bb44dd96e5faaaa798b64111b8ff598adda7d407cad1"),
}


class InvalidPackage(Exception):
    """Fixed user-facing errors only."""


def _published():
    return bool(FREE_HOST and re.fullmatch(r"[a-f0-9]{40}", DISTRIBUTION_REV))


@contextmanager
def _part(package, number, size):
    # Rebuild the second URL locally. Never accept a Location or change the revision.
    for repo in ("ZOCKO", "GALAXIO"):
        client = http.client.HTTPSConnection(FREE_HOST, timeout=15)
        try:
            client.request("GET", f"/NexoWatt/{repo}/{DISTRIBUTION_REV}/{package.name}.{number:03d}",
                           headers={"Accept-Encoding": "identity", "Connection": "close",
                                    "User-Agent": "GALAXIO-OS-Store"})
            with client.getresponse() as response:
                if repo == "ZOCKO" and response.status in (301, 308, 404):
                    continue
                # Preserve the size, transfer framing and full package hash checks.
                length = response.getheader("Content-Length")
                encoding = response.getheader("Transfer-Encoding", "").lower()
                if (response.status != 200 or length not in (None, str(size))
                        or encoding not in ("", "chunked") or (encoding and length is not None)
                        or response.getheader("Content-Encoding", "identity").lower() != "identity"):
                    raise InvalidPackage("Download nicht verfügbar oder falsche Paketgröße.")
                yield response
                return
        finally:
            client.close()


class _Parts(io.RawIOBase):
    """Concatenate the pinned package parts on demand, one HTTPS response at a time."""

    def __init__(self, package):
        self.package = package
        self.offset = 0
        self.response = None
        self.current = ExitStack()

    def readable(self):
        return True

    def readinto(self, buffer):
        if not len(buffer) or self.offset == self.package.size:
            return 0
        if self.response is None:
            number = self.offset // PART_BYTES + 1
            self.remaining = min(PART_BYTES, self.package.size - self.offset)
            self.response = self.current.enter_context(_part(self.package, number, self.remaining))
        data = self.response.read1(min(len(buffer), self.remaining))
        if not data or len(data) > self.remaining:
            raise InvalidPackage("Unvollständiger oder zu großer Teil des Spielpakets.")
        self.remaining -= len(data)
        if not self.remaining:
            # Check the body boundary even without Content-Length. Never let a long
            # part compensate for a short one, or fetch the next before it's needed.
            if self.response.read1(1):
                raise InvalidPackage("Ein Teil des Spielpakets ist größer als erwartet.")
            self.current.close()
            self.response = None
        self.offset += len(data)
        buffer[:len(data)] = data
        return len(data)

    def close(self):
        try:
            self.current.close()
        finally:
            super().close()


@contextmanager
def _cloud(package):
    if not _published():
        raise InvalidPackage("Für diese Version ist kein Download freigegeben.")
    with io.BufferedReader(_Parts(package)) as stream:
        yield stream


@contextmanager
def _source(home, package):
    # A missing or unsuitable location must not shadow another available copy.
    # Do not call downloads.directory(), which would create missing folders.
    wrong_size = False
    for base, folder in ((BUNDLED, FOLDER), (None, FOLDER), (BOOT, FOLDER),
                         (home, FOLDER), (home / "ZOCKO", "Downloads")):
        with ExitStack() as stack:
            try:
                if base is None:
                    root, _ = stack.enter_context(usb_games._mounted())
                else:
                    if base.resolve(strict=True) != base:
                        continue
                    root = os.open(base, downloads.DIR)
                    stack.callback(os.close, root)
                directory = os.open(folder, downloads.DIR, dir_fd=root)
                stack.callback(os.close, directory)
                fd = os.open(package.name, downloads.READ, dir_fd=directory)
                stream = stack.enter_context(os.fdopen(fd, "rb"))
                info = os.fstat(fd)
                if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                        or info.st_dev != os.fstat(root).st_dev):
                    continue
                if info.st_size != package.size:
                    wrong_size = True
                    continue
            except (OSError, RuntimeError):
                continue
            yield stream
            return
    if wrong_size:
        raise InvalidPackage("Spielpaket unvollständig oder falsche Version. Bitte erneut kopieren.")
    raise InvalidPackage(MISSING)


def _small(path):
    if path.resolve(strict=True) != path or not path.is_file() or path.stat().st_size > 4096:
        raise OSError
    return path.read_bytes()


def _release(root, arch):
    try:
        stamp = _small(root / MARKER)
    except (OSError, RuntimeError):
        return "", ""
    if stamp == _stamp(PACKAGES[arch]):
        return VERSION, LAUNCHER_SHA
    if stamp == f"{PREVIOUS_VERSION}\n{PREVIOUS_SHA[arch]}\n".encode():
        return PREVIOUS_VERSION, PREVIOUS_LAUNCHER_SHA
    if stamp == f"{LEGACY_VERSION}\n{LEGACY_SHA[arch]}\n".encode():
        return LEGACY_VERSION, LEGACY_LAUNCHER_SHA
    if arch == "aarch64" and stamp == f"{LEGACY_VERSION}\n{PREVIEW_ARM_SHA}\n".encode():
        return LEGACY_VERSION, PREVIEW_LAUNCHER_SHA
    return "", ""


def status(home, root, arch):
    package = PACKAGES[arch]
    reason = ""
    try:
        with _source(home, package):
            pass  # Only metadata on menu refresh. Hash the private copy on install.
    except InvalidPackage as exc:
        reason = str(exc)
    except OSError:
        reason = MISSING
    installed_version, _ = _release(root, arch)
    cloud = bool(reason and _published())
    if cloud:
        reason = ""
    return dict(source="ZOCKO", version=VERSION, freeGame=True, packageName=package.name,
                sourceMode="cloud" if cloud else "local",
                packageAvailable=not reason, installedVersion=installed_version,
                updateAvailable=installed_version in (PREVIOUS_VERSION, LEGACY_VERSION)), reason


def _stamp(package):
    return f"{VERSION}\n{package.sha}\n".encode()


def valid(root, arch, machine):
    """Check the ZOCKO musl runtime, release marker and startup assets offline."""
    version, launcher_sha = _release(root, arch)
    if not version:
        return False
    script = root / LAUNCHER
    if not os.access(script, os.X_OK) or hashlib.sha256(_small(script)).hexdigest() != launcher_sha:
        return False
    cpu = "arm64" if arch == "aarch64" else "x64"
    for path in (root / "game/main.cjs", root / "game/windtal.pak", root / "game/sound/intro.pcm",
                 root / f"game/node_modules/@napi-rs/canvas-linux-{cpu}-musl/skia.linux-{cpu}-musl.node",
                 root / f"game/node_modules/koffi/build/koffi/musl_{cpu}/koffi.node"):
        if path.resolve(strict=True) != path or not path.is_file() or not path.stat().st_size:
            return False
    for node in runtimes(root):
        if node.resolve(strict=True) != node or not node.is_file() or not os.access(node, os.X_OK):
            return False
        with node.open("rb") as stream:
            header = stream.read(20)
        if header[:6] != b"\x7fELF\x02\x01" or int.from_bytes(header[18:20], "little") != machine:
            return False
    return True


def runtimes(root):
    return (root / "run/musl/node",)


def _without_avx():
    try:
        rows = [line.partition(":")[2].split() for line in Path("/proc/cpuinfo").read_text().splitlines()
                if line.partition(":")[0].strip() == "flags"]
    except OSError:
        return False
    return any(flags and "avx" not in flags for flags in rows)


def _matches(path, expected):
    if path.resolve(strict=True) != path or not path.is_file() or path.stat().st_size > LIMIT:
        return False
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest() == expected


def pc_compatibility(root, env):
    """Only for the exact Kipu recipe after normal package verification.

    The 1.7.0 shell hardcodes its AVX-only Skia library. Retain the game's
    own loader, Node, main script, controllers and saves. Change only the
    process-local N-API target. The original installation stays intact.
    """
    if os.uname().machine != "x86_64" or not _without_avx():
        return
    version = (env.get("ZOCKO_GAME_VERSION") if env.get("ZOCKO_GAME_ID") == "kipu"
               else _release(root, "x86_64")[0])
    if version != "1.7.0":
        return
    try:
        if (PC_CANVAS.stat().st_size != PC_CANVAS_SIZE or not _matches(PC_CANVAS, PC_CANVAS_SHA256)):
            raise ValueError
    except (OSError, RuntimeError, ValueError):
        raise ValueError("Die PC-Grafikbibliothek für Kipu & Taro fehlt oder ist beschädigt. "
                         "Bitte die Systemaktualisierung prüfen.") from None
    main = root / "game/main.cjs"
    libs = root / "run/musl/lib"
    try:
        if (hashlib.sha256(_small(root / LAUNCHER)).hexdigest() != LAUNCHER_SHA
                or not main.is_file() or main.resolve(strict=True) != main
                or not libs.is_dir() or libs.resolve(strict=True) != libs
                or any(not _matches(root / path, sha) for path, sha in PC_RUNTIME.items())):
            raise ValueError
    except (OSError, RuntimeError, ValueError):
        raise ValueError("Die PC-Laufzeit von Kipu & Taro ist beschädigt. Bitte das Spielpaket prüfen.") from None
    for key in list(env):
        if key.startswith(("NODE_", "NAPI_RS_", "LD_")):
            env.pop(key)
    env.update(PWD=str(root), LD_LIBRARY_PATH=str(libs), NAPI_RS_NATIVE_LIBRARY_PATH=str(PC_CANVAS))
    if env.get("XDG_SESSION_TYPE") == "x11" and env.get("DISPLAY"):
        # Kipu resolves GLES directly in libGLESv2. Match the tested EGL
        # context on X11 with either SDL2 or sdl2-compat and its bundled font.
        env.update(SDL_VIDEODRIVER="x11", SDL_VIDEO_DRIVER="x11",
                   SDL_OPENGL_ES_DRIVER="1", SDL_VIDEO_X11_FORCE_EGL="1",
                   SDL_VIDEO_FORCE_EGL="1", DISABLE_SYSTEM_FONTS_LOAD="1")
    return [str(root / "run/musl/node"), str(main)]


def _extract(archive, root, check, progress):
    seen = set()
    members = archive.infolist()
    total = sum(item.file_size for item in members)
    if not 0 < total <= LIMIT or len(members) > 256:
        raise InvalidPackage("Ungültige Größe des Spielpakets.")
    done = 0
    for item in members:
        prefix, _, name = item.filename.partition("/")
        if (prefix != PREFIX or "\\" in name or name in seen or name == MARKER
                or any(p in ("", ".", "..") for p in name.split("/"))
                or not stat.S_ISREG(item.external_attr >> 16) or item.flag_bits & 1):
            raise InvalidPackage("Unerwarteter Inhalt im Spielpaket.")
        seen.add(name)
        path = root / name
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with archive.open(item) as source, path.open("xb") as target:
            while True:
                check()
                data = source.read(BLOCK)
                if not data:
                    break
                target.write(data)
                done += len(data)
                progress(35 + done * 63 // total, "Spiel wird auf der Datenpartition installiert …")
        path.chmod(0o700 if path == root / LAUNCHER or path in runtimes(root) else 0o600)


def install(home, root, arch, check, progress, *, download=False):
    package = PACKAGES[arch]
    digest = hashlib.sha256()
    count = 0
    # Never reopen an externally mutable archive after verifying it.
    with tempfile.TemporaryFile(dir=root) as snapshot:
        deadline = time.monotonic() + 1800
        with (_cloud(package) if download else _source(home, package)) as source:
            while True:
                check()
                if download and time.monotonic() > deadline:
                    raise InvalidPackage("Download abgebrochen. Bitte die Verbindung prüfen.")
                # Check cancellation between network reads, even on a slow link.
                data = source.read1(BLOCK) if download else source.read(BLOCK)
                if not data:
                    break
                count += len(data)
                if count > package.size:
                    raise InvalidPackage("Das Spielpaket ist größer als erwartet.")
                snapshot.write(data)
                digest.update(data)
                progress(1 + count * 33 // package.size, "Spielpaket wird heruntergeladen und geprüft …"
                         if download else "Spielpaket wird kopiert und geprüft …")
        if count != package.size or digest.hexdigest() != package.sha:
            raise InvalidPackage("Prüfsumme des Spielpakets stimmt nicht. Bitte das Originalpaket verwenden.")
        check()
        with zipfile.ZipFile(snapshot) as archive:
            _extract(archive, root, check, progress)
    (root / MARKER).write_bytes(_stamp(package))


def publish(stage, target, arch):
    if _release(stage, arch)[0] != VERSION:
        raise InvalidPackage("Die neue Spielfassung ist unvollständig.")
    if not target.exists():
        stage.rename(target)
        return
    # Linux RENAME_EXCHANGE keeps the older copy intact until the new one is
    # complete. A failed or unsupported exchange leaves the previous game intact.
    exchange = getattr(ctypes.CDLL(None), "renameat2", None)
    if (_release(target, arch)[0] not in (PREVIOUS_VERSION, LEGACY_VERSION) or exchange is None
            or exchange(-100, bytes(stage), -100, bytes(target), 2) != 0):
        raise InvalidPackage("Aktualisierung fehlgeschlagen. Die bisherige Installation bleibt erhalten.")
