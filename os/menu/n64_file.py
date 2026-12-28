"""Check and prepare an N64 cartridge for one emulator session."""
from array import array
from contextlib import contextmanager, ExitStack
import errno
import os
from pathlib import Path
import stat
import subprocess
import sys
import struct
import tempfile
import zipfile
import zlib

import downloads


# The packaged Mupen64Plus core's ROM_OPEN and CART_ROM_MAX_SIZE limits.
MIN_SIZE = 4096
MAX_SIZE = 64 << 20
CHUNK = 1 << 20
RUNTIME = Path("/run/user/1000")
MAGIC = {b"\x80\x37\x12\x40": "z64", b"\x37\x80\x40\x12": "v64", b"\x40\x12\x37\x80": "n64"}
RAW = {".z64", ".v64", ".n64"}
BAD_ZIP = "Archiv nicht lesbar oder mehrdeutig. Bitte eine einzelne .z64-, .v64- oder .n64-Datei am PC entpacken und nach ROMs/n64 kopieren."
NO_RUNTIME = "Der private N64-Arbeitsspeicher ist nicht verfügbar. Bitte ZOCKO neu starten."
CHANGED = "Die N64-Datei hat sich geändert. Bitte den Download oder Kopiervorgang abschließen."


class Invalid(ValueError):
    """Fixed diagnostic for display by the launcher."""


@contextmanager
def _source(path):
    if not path.is_absolute() or ".." in path.parts or path.suffix.lower() not in RAW | {".zip", ".7z"}:
        raise Invalid("Bitte eine N64-Datei im Format .z64, .v64, .n64, .zip oder .7z wählen.")
    folder = os.open("/", downloads.DIR)
    try:
        for name in path.parent.parts[1:]:
            child = os.open(name, downloads.DIR, dir_fd=folder)
            os.close(folder)
            folder = child
        before = os.stat(path.name, dir_fd=folder, follow_symlinks=False)
        if not stat.S_ISREG(before.st_mode):
            raise Invalid("Bitte eine einzelne N64-Datei ohne Verknüpfungen wählen.")
        with os.fdopen(os.open(path.name, downloads.READ, dir_fd=folder), "rb") as file:
            info = os.fstat(file.fileno())
            if not os.path.samestat(info, before):
                raise Invalid(CHANGED)
            yield file, info.st_size
            current = os.stat(path.name, dir_fd=folder, follow_symlinks=False)
            if (downloads.identity(current) != downloads.identity(info)
                    or current.st_ctime_ns != info.st_ctime_ns):
                raise Invalid(CHANGED)
    finally:
        os.close(folder)


def _temporary(session, name):
    # This directory is private tmpfs on the OS. Never fall back to the SD card.
    try:
        meta = RUNTIME.lstat()
    except OSError:
        raise Invalid(NO_RUNTIME) from None
    if not stat.S_ISDIR(meta.st_mode) or meta.st_uid != os.getuid() or meta.st_mode & 0o077:
        raise Invalid(NO_RUNTIME)
    folder = session.enter_context(tempfile.TemporaryDirectory(prefix="n64-", dir=RUNTIME))
    # RetroArch names its save files after the outer game, never a ZIP member.
    return Path(folder) / name


def _copy(source, size, order, target):
    flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW
    with os.fdopen(os.open(target, flags, 0o600), "wb") as out:
        while size:
            block = source.read(min(size, CHUNK))
            if len(block) != min(size, CHUNK):
                raise Invalid(CHANGED)
            size -= len(block)
            if order == "z64":
                out.write(block)
            else:
                words = array("H" if order == "v64" else "I", block)
                words.byteswap()
                out.write(words)
        if source.read(1):
            raise Invalid(CHANGED)


def _read(path, session=None):
    try:
        path = Path(path)
        archive = path.suffix.lower() in (".zip", ".7z")
        with _source(path) as (source, size), ExitStack() as stack:
            if archive:
                if size > MAX_SIZE + (1 << 20):
                    raise Invalid(BAD_ZIP)
                # Pass a pinned read handle and an unnamed, private RAM file.
                # A child limits CPU, memory, output size and wall time.
                scratch = stack.enter_context(tempfile.TemporaryFile(dir=RUNTIME))
                try:
                    job = subprocess.run(
                        [sys.executable, "-I", "-B", str(Path(__file__).with_name("n64_unpack.py")),
                         path.suffix[1:].lower(), str(source.fileno()), str(scratch.fileno())],
                        pass_fds=(source.fileno(), scratch.fileno()), cwd="/", timeout=18,
                        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                except subprocess.TimeoutExpired:
                    raise Invalid(BAD_ZIP) from None
                if job.returncode:
                    raise Invalid(BAD_ZIP)
                source = scratch
                size = os.fstat(source.fileno()).st_size
                source.seek(0)
            if size > MAX_SIZE:
                raise Invalid("Dieses N64-Modul ist größer als die unterstützten 64 MiB.")
            if size < MIN_SIZE or size % 4:
                raise Invalid("N64-Datei zu kurz oder unvollständig. Bitte die Originaldatei erneut kopieren.")
            order = MAGIC.get(source.read(4))
            if not order:
                raise Invalid("Der N64-Dateikopf ist ungültig. Bitte Format und Originaldatei prüfen.")
            result = dict(format=order, archive=archive, size=size)
            target = path
            if session is not None and (archive or order != "z64" or path.suffix.lower() != ".z64"):
                target = _temporary(session, path.with_suffix(".z64").name)
                source.seek(0)
                _copy(source, size, order, target)
            return result, target
    except Invalid:
        raise
    except OSError as exc:
        if exc.errno in (errno.ENOSPC, errno.ENOMEM, errno.EDQUOT):
            raise Invalid("Zu wenig Arbeitsspeicher für die N64-Kopie. Bitte andere Spiele schließen.") from None
        raise Invalid("N64-Datei nicht lesbar. Bitte die Datei auf dem Datenträger prüfen.") from None
    except (ValueError, TypeError, LookupError, OverflowError, RuntimeError,
            EOFError, struct.error, zipfile.BadZipFile, zlib.error):
        raise Invalid(BAD_ZIP) from None


def inspect(path):
    """Return format (from the bytes), archive flag and uncompressed size in bytes."""
    return _read(path)[0]


@contextmanager
def prepare(path):
    """Yield a big-endian game Path. Keep this context open until the emulator exits."""
    with ExitStack() as session:
        _, target = _read(path, session)
        yield target
