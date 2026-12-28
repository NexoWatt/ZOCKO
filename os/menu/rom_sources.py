"""Find the exact inbox copies that would otherwise re-import a removed game."""
from contextlib import ExitStack
import os
from pathlib import Path
import stat
import struct
import zipfile
import zlib

import downloads


def stamp(st):
    return st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns, st.st_nlink


def _same(stream, target, size):
    offset = 0
    while offset < size:
        chunk = stream.read(min(size - offset, 1 << 20))
        if not chunk or chunk != os.pread(target, len(chunk), offset):
            return False
        offset += len(chunk)
    return not stream.read(1)


def _matches(inbox, name, st, relative, fd, game):
    # The importer only publishes directly in a system directory. It may
    # keep an unnumbered original when the browser adds a " (1)" suffix.
    def candidate(label):
        return relative.name in (label, downloads.NUMBER.sub('', label))
    if os.path.samestat(game, st):
        if game.st_nlink != 2 or not candidate(name):
            raise ValueError
        return 0
    if st.st_nlink != 1 or game.st_size > downloads.MAX_MEMBER:
        return None
    archived = name.lower().endswith('.zip')
    if not archived and (not candidate(name) or st.st_size != game.st_size):
        return None
    with os.fdopen(os.open(name, downloads.READ, dir_fd=inbox), "rb") as source, ExitStack() as stack:
        if stamp(os.fstat(source.fileno())) != stamp(st):
            raise ValueError
        if archived:
            try:
                archive, entry = downloads.zip_entry(stack, source, st.st_size)
                if not candidate(entry.filename) or entry.file_size != game.st_size:
                    return None
                with archive.open(entry) as stream:
                    equal = _same(stream, fd, game.st_size)
            except (zipfile.BadZipFile, ValueError, RuntimeError, EOFError, OverflowError,
                    LookupError, struct.error, zlib.error):
                return None
        else:
            equal = _same(source, fd, game.st_size)
        if equal:
            return st.st_size
    return None


def match(root, relative, fd):
    relative = Path(relative)
    game = os.fstat(fd)
    if game.st_nlink not in (1, 2):
        raise ValueError
    found = []
    inbox = Path(root).parent / "Downloads"
    if len(relative.parts) == 2 and os.path.lexists(inbox):
        with downloads.directory(inbox) as folder, os.scandir(folder) as entries:
            for n, item in enumerate(entries):
                if n >= downloads.MAX_SCAN:
                    raise ValueError
                if not downloads.safe(item.name) or item.name.lower().endswith(downloads.TEMP):
                    continue
                meta = item.stat(follow_symlinks=False)
                if not stat.S_ISREG(meta.st_mode) or meta.st_mode & 0o111:
                    continue
                extra = _matches(folder, item.name, meta, relative, fd, game)
                if extra is not None:
                    found.append((item.name, extra, stamp(meta)))
                    if len(found)>8:
                        raise ValueError
    if game.st_nlink == 2 and not any(extra==0 for _,extra,_ in found):
        raise ValueError
    return tuple(sorted(found))


def remove(root, sources):
    if not sources:
        return
    from rom_delete import remove_file
    with downloads.directory(Path(root).parent / "Downloads") as folder, ExitStack() as pinned:
        verified = []
        for name, _, expected in sources:
            if not downloads.safe(name):
                raise ValueError
            source = os.open(name, downloads.READ, dir_fd=folder)
            pinned.callback(os.close, source)
            meta = os.fstat(source)
            if not stat.S_ISREG(meta.st_mode) or stamp(meta) != expected:
                raise ValueError
            verified.append((name, source))
        for name, source in verified:
            remove_file(folder, name, source)
        os.fsync(folder)
