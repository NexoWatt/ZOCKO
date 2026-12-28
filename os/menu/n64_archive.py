"""Read one cartridge from 7z in the launcher's resource-limited worker."""
import ctypes as c
import os
import re
import stat
import unicodedata

import downloads


MAX_ROM = 64 << 20
MAX_ARCHIVE = MAX_ROM + (1 << 20)
MAX_ENTRIES = 8
MAX_NOTE = 64 << 10
MAX_NOTES = 256 << 10
BLOCK = 64 << 10
INVALID = "Bitte eine unverschlüsselte 7z-Datei mit genau einem N64-Modul verwenden."
MAGIC = b"7z\xbc\xaf\x27\x1c"
CARTRIDGES = (b"\x80\x37\x12\x40", b"\x37\x80\x40\x12", b"\x40\x12\x37\x80")
TEXT = (".txt", ".nfo", ".md", ".diz", ".sfv", ".sha1", ".sha256", ".md5")


def _check(valid):
    if not valid:
        raise ValueError(INVALID)


def _library():
    lib = c.CDLL("libarchive.so.13")
    ptr = c.c_void_p
    for name, result, *args in (
        ("read_new", ptr),
        ("read_free", c.c_int, ptr),
        ("read_support_format_7zip", c.c_int, ptr),
        ("read_support_filter_none", c.c_int, ptr),
        ("read_open_fd", c.c_int, ptr, c.c_int, c.c_size_t),
        ("read_next_header", c.c_int, ptr, c.POINTER(ptr)),
        ("read_has_encrypted_entries", c.c_int, ptr),
        ("read_data", c.c_ssize_t, ptr, ptr, c.c_size_t),
        ("entry_mode", c.c_uint, ptr),
        ("entry_size_is_set", c.c_int, ptr),
        ("entry_size", c.c_int64, ptr),
        ("entry_hardlink", ptr, ptr),
        ("entry_symlink", ptr, ptr),
        ("entry_is_encrypted", c.c_int, ptr),
        ("entry_pathname_utf8", c.c_char_p, ptr),
    ):
        func = getattr(lib, "archive_" + name)
        func.argtypes, func.restype = args, result
    return lib


def _entry(lib, entry, seen):
    _check(not lib.archive_entry_is_encrypted(entry) and not lib.archive_entry_hardlink(entry)
           and not lib.archive_entry_symlink(entry) and lib.archive_entry_size_is_set(entry))
    mode = lib.archive_entry_mode(entry)
    kind = stat.S_IFMT(mode)
    size = lib.archive_entry_size(entry)
    name = lib.archive_entry_pathname_utf8(entry)
    _check(name and len(name) <= 1024)
    name = name.decode("utf-8")
    if kind == stat.S_IFDIR:
        name = name.removesuffix("/")
    parts = name.split("/")
    _check(len(parts) <= 5 and all(downloads.safe(p) and not p.endswith(".") and
           not re.search(r"(?i)\.(?:com|bat|cmd|ps1|lnk|url|zip|7z|rar)(?:\.|$)", p) for p in parts))
    normalized = unicodedata.normalize("NFC", name).casefold()
    _check(normalized not in seen)
    seen.add(normalized)
    if kind == stat.S_IFDIR:
        _check(size == 0)
        return False, 0
    _check(kind == stat.S_IFREG and not mode & 0o7111)
    base = parts[-1].casefold()
    if base.endswith((".n64", ".v64", ".z64")):
        _check(4096 <= size <= MAX_ROM and size % 4 == 0)
        return True, size
    _check(0 <= size <= MAX_NOTE and (base.endswith(TEXT) or base in ("readme", "license", "copying")))
    return False, size


def _read(lib, reader, fd, out):
    # No automatic filters, external programs or filesystem extraction APIs.
    _check(lib.archive_read_support_filter_none(reader) == 0)
    _check(lib.archive_read_support_format_7zip(reader) == 0)
    _check(lib.archive_read_open_fd(reader, fd, BLOCK) == 0)
    buf = c.create_string_buffer(BLOCK)
    entry = c.c_void_p()
    seen = set()
    rom = notes = 0
    for index in range(MAX_ENTRIES + 1):
        status = lib.archive_read_next_header(reader, c.byref(entry))
        if status == 1:  # ARCHIVE_EOF
            break
        _check(status == 0 and entry.value and index < MAX_ENTRIES)
        game, remaining = _entry(lib, entry, seen)
        if game:
            _check(not rom)
            rom = remaining
        else:
            notes += remaining
            _check(notes <= MAX_NOTES)
        # Read and check every byte, including accompanying text in solid archives.
        prefix = b""
        while remaining:
            n = lib.archive_read_data(reader, buf, min(BLOCK, remaining))
            _check(0 < n <= min(BLOCK, remaining))
            block = buf[:n]
            prefix += block[:4 - len(prefix)]
            if game:
                _check(out.write(block) == n)
            else:
                _check(b"\0" not in block)
            remaining -= n
        _check(lib.archive_read_data(reader, buf, 1) == 0)
        if game:
            _check(prefix in CARTRIDGES)
        else:
            _check(not prefix.startswith((b"MZ", b"\x7fELF", b"#!", b"PK\x03\x04")))
    _check(rom and lib.archive_read_has_encrypted_entries(reader) == 0)
    return rom


def unpack(source, out):
    """Write raw bytes to a private scratch file, rewind it and return its size.

    The caller owns both streams and normalizes byte order after successful validation.
    Archive names are only metadata, never destinations for filesystem operations.
    """
    try:
        fd = source.fileno()
        info = os.fstat(fd)
        _check(stat.S_ISREG(info.st_mode) and 32 <= info.st_size <= MAX_ARCHIVE)
        _check(os.pread(fd, len(MAGIC), 0) == MAGIC)
        os.lseek(fd, 0, os.SEEK_SET)
        out.seek(0)
        out.truncate(0)
        lib = _library()
        reader = lib.archive_read_new()
        _check(reader)
        try:
            size = _read(lib, reader, fd, out)
        finally:
            lib.archive_read_free(reader)
        out.seek(0)
        return size
    except (AttributeError, OSError, TypeError, ValueError, OverflowError, MemoryError):
        try:
            out.seek(0)
            out.truncate(0)
        except (OSError, ValueError):
            pass
        raise ValueError(INVALID) from None
