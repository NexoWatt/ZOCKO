"""OS browser inbox. Read local metadata only, never the browser profile or URLs."""
from contextlib import ExitStack, contextmanager
import os
from pathlib import Path
import re
import select
import stat
import struct
import sys
import threading
import time
import zipfile
import zlib


MAX_ITEMS = 48
MAX_SCAN = 4096
MAX_MEMBER = 128 << 20
IMPORT_NICE = 5
RESERVE = 64 << 20
STALE = 120
TEMP = ('.crdownload', '.part', '.partial', '.tmp', '.download')
# Do not auto-import programs, archives with their own interpreters or
# descriptors referring to other files, even if a single core accepts them.
SKIP = {'exe', 'elf', '3dsx', 'prg', 'lha', 'dosz', '7z', 'zip', 'adz',
        'gdi', 'cue', 'm3u', 'scummvm', 'bin', 'iso', 'chd', 'rom', 'pbp'}
DIR = os.O_DIRECTORY | os.O_RDONLY | os.O_NOFOLLOW
READ = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
NUMBER = re.compile(r' \([0-9]+\)(?=\.[^.]+$)')
END = struct.Struct('<4s4H2IH')


class InboxWatch:
    """Skip repeat directory walks only while Linux confirms an idle inbox."""
    # MODIFY, ATTRIB, CLOSE_WRITE, MOVED_FROM/TO, CREATE, DELETE, DELETE_SELF,
    # MOVE_SELF. Never use event names to choose a file to open or import.
    CHANGES = 0x002 | 0x004 | 0x008 | 0x040 | 0x080 | 0x100 | 0x200 | 0x400 | 0x800

    def __init__(self):
        self.fd = None
        self.retry = 0

    def close(self):
        if self.fd is not None:
            os.close(self.fd)
            self.fd = None

    def quiet(self, folder):
        now = time.monotonic()
        if sys.platform != 'linux' or now < self.retry:
            return False
        try:
            info = os.fstat(folder)
            key = info.st_dev, info.st_ino, info.st_mtime_ns
            if self.fd is not None:
                # Any event, overflow or invalidation requires a fresh scan.
                if key == self.key and now < self.deadline and not self.events.poll(0):
                    return True
                self.close()
            # Watch the verified directory before walking it. Writes during
            # the scan then invalidate the result at the next worker tick.
            import ctypes
            libc = ctypes.CDLL(None)
            fd = libc.inotify_init1(os.O_CLOEXEC | os.O_NONBLOCK)
            if fd < 0:
                raise OSError
            self.fd = fd
            if libc.inotify_add_watch(fd, f'/proc/self/fd/{folder}'.encode(), self.CHANGES) < 0:
                raise OSError
            self.events = select.poll()
            self.events.register(fd, select.POLLIN)
            self.key, self.deadline = key, now + 30
        except (AttributeError, ImportError, OSError, ValueError):
            self.close()
            self.retry = now + 60
        return False


@contextmanager
def directory(path):
    if not path.is_absolute() or '..' in path.parts:
        raise ValueError
    fd = os.open('/', DIR)
    try:
        for part in path.parts[1:]:
            try:
                child = os.open(part, DIR, dir_fd=fd)
            except FileNotFoundError:
                try:
                    os.mkdir(part, mode=0o700, dir_fd=fd)
                except FileExistsError:
                    pass
                child = os.open(part, DIR, dir_fd=fd)
            os.close(fd)
            fd = child
        yield fd
    finally:
        os.close(fd)


def safe(name):
    return (bool(name) and name.isprintable() and name == name.strip() and not name.startswith(('.', '-'))
            and len(os.fsencode(name)) <= 255 and not re.search(r'[\\/:*?"<>|]', name)
            and not re.match(r'(?i)^(?:CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\.|$)', name)
            and not re.search(r'(?i)\.(?:exe|elf|apk|desktop|sh|crdownload|part|partial|download|tmp)\.', name))


def identity(st):
    return st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_mode


def space(fd):
    usage = os.fstatvfs(fd)
    return usage.f_bavail * usage.f_frsize, usage.f_blocks * usage.f_frsize


def check_header(file, ext, size):
    header = file.read(512)
    file.seek(0)
    if not header or header.startswith((b'MZ', b'\x7fELF', b'#!', b'PK\x03\x04', b'dex\n',
                                         b'%PDF-', b'Rar!', b'7z\xbc\xaf\x27\x1c')):
        raise ValueError
    # Some ordinary downloads share an extension with cartridge images.
    if header.lstrip().lower().startswith((b'<!doctype html', b'<html', b'<script')):
        raise ValueError
    if ext == 'md' and header[256:260] != b'SEGA':
        raise ValueError
    if ext == 'crt' and not header.startswith(b'C64 CARTRIDGE   '):
        raise ValueError
    if ext == 'nes':
        if len(header) < 16 or not header.startswith(b'NES\x1a'):
            raise ValueError
        minimum = 16 + (512 if header[6] & 4 else 0) + 16384 * header[4] + 8192 * header[5]
        if not header[4] or size < minimum:
            raise ValueError
    if ext == 'gba' and (len(header) < 192 or header[3] != 0xea or header[0xb2] != 0x96
                         or header[0xbd] != (-25 - sum(header[0xa0:0xbd])) & 255):
        raise ValueError
    if ext in ('n64', 'v64', 'z64') and (size < 4096 or header[:4] not in (
            b'\x80\x37\x12\x40', b'\x37\x80\x40\x12', b'\x40\x12\x37\x80')):
        raise ValueError


def zip_entry(stack, file, length):
    # Bound central-directory memory before ZipFile creates any ZipInfo list.
    if not END.size <= length <= MAX_MEMBER + (1 << 20):
        raise ValueError
    file.seek(max(0, length - 65535 - END.size - 20))
    tail = file.read(65535 + END.size + 20)
    pos = tail.rfind(b'PK\x05\x06')
    if pos < 0:
        raise ValueError
    _, disk, start, count, entries, size, offset, comment = END.unpack_from(tail, pos)
    if (tail[pos-20:pos-16] == b'PK\x06\x07' or disk or start or count != 1 or entries != 1 or size > 8192
            or pos + END.size + comment != len(tail) or offset + size + END.size + comment != length):
        raise ValueError
    archive = stack.enter_context(zipfile.ZipFile(file))
    entry, = archive.infolist()
    mode = entry.external_attr >> 16
    if (entry.header_offset or entry.orig_filename != entry.filename or not safe(entry.filename)
            or stat.S_IFMT(mode) not in (0, stat.S_IFREG) or mode & 0o111
            or entry.external_attr & 0x10 or entry.flag_bits & 1
            or entry.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)
            or not 0 < entry.file_size <= MAX_MEMBER
            or entry.file_size > max(1 << 20, entry.compress_size * 256)):
        raise ValueError
    return archive, entry


def matches(fd, name, file, size, *, archived=False):
    try:
        info = os.stat(name, dir_fd=fd, follow_symlinks=False)
    except FileNotFoundError:
        return False
    if not stat.S_ISREG(info.st_mode) or info.st_size != size or info.st_mode & 0o111:
        return False
    if not archived and os.path.samestat(info, os.fstat(file.fileno())):
        return True
    if size > MAX_MEMBER:
        return False
    with os.fdopen(os.open(name, READ, dir_fd=fd), 'rb') as other:
        if identity(info) != identity(os.fstat(other.fileno())):
            return False
        file.seek(0)
        left = size
        while left:
            buf = file.read(min(1 << 20, left))
            if not buf or buf != other.read(len(buf)):
                return False
            left -= len(buf)
    return True


def publish(dest, name, file, size):
    # Chromium adds " (1)" etc. for repeated downloads. Keep both originals
    # but avoid a second library entry for the same bytes.
    plain = NUMBER.sub('', name)
    if plain != name and matches(dest, plain, file, size):
        return
    try:
        # linkat follows only this process's pinned descriptor, never a path
        # on the stick. The target must not exist, even if it is a symlink.
        os.link('/proc/self/fd/' + str(file.fileno()), name, dst_dir_fd=dest,
                follow_symlinks=True)
    except FileExistsError:
        if not matches(dest, name, file, size):
            raise
    else:
        os.fsync(dest)


class Downloads:
    def __init__(self, inbox, library, systems):
        self.inbox, self.library = Path(inbox), Path(library)
        self.extensions = {}
        for system, spec in systems.items():
            if re.fullmatch('[a-z0-9_-]+', system):
                for ext in spec['ext']:
                    self.extensions.setdefault(ext.lower(), set()).add(system)
        self.cache = {}
        self.guard = threading.Lock()
        self.revision = 0
        self.status = dict(free=0, total=0, revision=0, items=[])
        self.stop = threading.Event()
        self.watch = InboxWatch()
        self.settled = False
        self.thread = threading.Thread(target=self._run, name='ZOCKO downloads', daemon=True)

    def start(self):
        if self.thread.ident is None:
            self.thread.start()

    def close(self):
        self.stop.set()
        if self.thread.is_alive():
            self.thread.join(.25)

    def snapshot(self):
        current = self.status
        return dict(current, items=[item.copy() for item in current['items']])

    def _run(self):
        # Linux niceness is per native thread. Keep ZIP decompression below
        # games without changing the launcher or the children it starts.
        if sys.platform == 'linux' and threading.current_thread() is self.thread:
            try:
                tid = threading.get_native_id()
                if tid != os.getpid() and os.getpriority(os.PRIO_PROCESS, tid) < IMPORT_NICE:
                    os.setpriority(os.PRIO_PROCESS, tid, IMPORT_NICE)
            except (AttributeError, OSError):
                pass  # The importer still works where priority changes are denied.
        try:
            while not self.stop.is_set():
                self.scan()
                self.stop.wait(1.25)
        finally:
            with self.guard:
                self.watch.close()

    def _import(self, inbox, name, info):
        if not safe(name) or not info.st_size or info.st_mode & 0o111:
            return 'error', '', 'Keine geeignete Spieldatei.'
        with os.fdopen(os.open(name, READ, dir_fd=inbox), 'rb') as file, ExitStack() as stack:
            if identity(os.fstat(file.fileno())) != identity(info):
                raise ValueError
            if info.st_nlink == 2 and name.lower().endswith((".7z", ".zip")):
                # An archive explicitly linked to an N64 title in the menu.
                try:
                    with directory(self.library / "n64") as dest:
                        linked = os.stat(name, dir_fd=dest, follow_symlinks=False)
                        if os.path.samestat(info, linked):
                            return "library", "n64", "In der Bibliothek."
                except FileNotFoundError:
                    pass
            entry = None
            if name.lower().endswith('.zip'):
                archive, entry = zip_entry(stack, file, info.st_size)
            target = entry.filename if entry else name
            ext = Path(target).suffix[1:].lower()
            systems = self.extensions.get(ext, ())
            if len(systems) != 1 or ext in SKIP:
                return 'unknown', '', 'Bitte Spielsystem und Format selbst prüfen.'
            system, = systems
            with directory(self.library / system) as dest:
                if entry:
                    # Reboot or repeated download: verify the existing file
                    # against the archive without a temporary SD-card write.
                    with archive.open(entry) as source:
                        check_header(source, ext, entry.file_size)
                        for candidate in {target, NUMBER.sub('', target)}:
                            if matches(dest, candidate, source, entry.file_size, archived=True):
                                return 'library', system, 'In der Bibliothek.'
                    if space(dest)[0] < RESERVE + entry.file_size:
                        return 'error', '', 'Zu wenig freier Speicher zum Entpacken.'
                    # Anonymous ext4 file: no partially extracted title is ever
                    # visible, even after an interrupted write or power loss.
                    tmp = os.open('.', os.O_TMPFILE | os.O_RDWR, mode=0o600, dir_fd=dest)
                    with os.fdopen(tmp, 'w+b') as out:
                        with archive.open(entry) as source:
                            written = 0
                            while buf := source.read(1 << 20):
                                written += len(buf)
                                if written > entry.file_size:
                                    raise ValueError
                                out.write(buf)
                        if written != entry.file_size or identity(os.fstat(file.fileno())) != identity(info):
                            raise ValueError
                        out.seek(0)
                        check_header(out, ext, written)
                        os.fsync(tmp)
                        publish(dest, target, out, written)
                else:
                    check_header(file, ext, info.st_size)
                    if identity(os.stat(name, dir_fd=inbox, follow_symlinks=False)) != identity(info):
                        raise ValueError
                    publish(dest, target, file, info.st_size)
            return 'library', system, 'In der Bibliothek.'

    def scan(self):
        with self.guard:
            return self._scan()

    def _scan(self):
        try:
            with directory(self.inbox) as inbox:
                free, total = space(inbox)
                # Keep the regular tick for active transfers, pending imports
                # and small folders. Explicit scans always see current files.
                if (threading.current_thread() is self.thread and self.settled
                        and self.revision == self.status['revision']):
                    if self.watch.quiet(inbox):
                        self.status = dict(self.status, free=free, total=total)
                        return
                else:
                    self.watch.close()
                records = []
                with os.scandir(inbox) as entries:
                    for i, entry in enumerate(entries):
                        if i >= MAX_SCAN:
                            break
                        if entry.name.startswith('.') or not entry.name.isprintable():
                            continue
                        try:
                            info = entry.stat(follow_symlinks=False)
                        except OSError:
                            continue
                        if stat.S_ISREG(info.st_mode):
                            records.append((entry.name, info))
                records.sort(key=lambda pair: pair[1].st_mtime_ns, reverse=True)
                cache = {}
                budget = 6
                # Process Chromium's first copy before its numbered duplicates
                # even if both completed while the launcher was closed.
                for name, info in sorted(records, key=lambda pair: bool(NUMBER.search(pair[0]))):
                    stamp, result = self.cache.get(name, (None, None))
                    if stamp != identity(info):
                        result = None
                    partial = name.lower().endswith(TEMP)
                    if partial:
                        if time.time() - info.st_mtime >= STALE:
                            result = 'partial', '', 'Unvollständig oder pausiert.'
                        else:
                            result = 'running', '', 'Download läuft.'
                    elif result is None and stamp == identity(info) and budget:
                        budget -= 1
                        try:
                            result = self._import(inbox, name, info)
                        except FileExistsError:
                            result = 'error', '', 'Dateiname bereits belegt. Nichts überschrieben.'
                        except (zipfile.BadZipFile, ValueError, RuntimeError, EOFError,
                                OverflowError, LookupError, struct.error, zlib.error):
                            result = 'error', '', 'Datei oder ZIP-Inhalt ungeeignet.'
                        except OSError:
                            result = 'error', '', 'Spiel konnte nicht übernommen werden.'
                        if result[0] == 'library':
                            self.revision += 1
                    cache[name] = identity(info), result
                # Only allocate display records for the bounded visible list.
                # A download in progress still outranks newer finished files.
                running, recent = [], []
                for name, info in records:
                    result = cache[name][1]
                    queue = running if result and result[0] == 'running' else recent
                    if len(queue) < MAX_ITEMS:
                        queue.append((name, info, result))
                    if len(running) == MAX_ITEMS:
                        break
                items = []
                for name, info, result in (running + recent)[:MAX_ITEMS]:
                    state, system, detail = result or ('complete', '', 'Datei wird geprüft.')
                    items.append(dict(name=name, time=int(info.st_mtime), received=info.st_size,
                                      total=0 if state in ('running','partial') else info.st_size,
                                      state=state, system=system, detail=detail))
                self.cache = cache
                self.settled = (len(cache) >= MAX_ITEMS and
                                all(result and result[0] != 'running' for _, result in cache.values()))
                if not self.settled:
                    self.watch.close()
        except (OSError, ValueError):
            self.settled = False
            self.watch.close()
            free, total = 0, 0
            items = [dict(name='Downloads', time=0, received=0, total=0, state='error', system='',
                          detail='Downloadordner nicht verfügbar.')]
        self.status = dict(free=free, total=total, revision=self.revision, items=items)
