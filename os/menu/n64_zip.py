"""Read a bounded N64 ZIP from a descriptor. Never extract paths from the archive."""
import re
import stat
import struct
import unicodedata
import zipfile
import zlib


MAX_GAME = 64 << 20
MAX_TEXT = 256 << 10
CHUNK = 64 << 10
END = struct.Struct("<4s4H2IH")
LOCAL = struct.Struct("<4s5H3I2H")
MAGIC = (b"\x80\x37\x12\x40", b"\x37\x80\x40\x12", b"\x40\x12\x37\x80")
TEXT = (".txt", ".nfo", ".md", ".diz", ".sfv", ".sha1", ".sha256", ".md5")
UNSAFE = re.compile(r"\.(?:exe|com|bat|cmd|ps1|sh|desktop|elf|apk|lnk|url|zip|7z|rar|msi|vbs|js|jar|"
                    r"crdownload|part|partial|download|tmp)(?:\.|$)", re.I)


def _directory(source):
    # Bound memory before ZipFile reads its directory. No ZIP64 or split volumes.
    length = source.seek(0, 2)
    if not END.size <= length <= MAX_GAME + (1 << 20):
        raise ValueError
    limit = 65535 + END.size + 20
    source.seek(max(0, length - limit))
    tail = source.read(limit)
    pos = tail.rfind(b"PK\x05\x06")
    if pos < 0 or tail[pos-20:pos-16] == b"PK\x06\x07":
        raise ValueError
    _, disk, start, count, entries, size, offset, comment = END.unpack_from(tail, pos)
    if (disk or start or count != entries or not 1 <= count <= 32 or size > 65536
            or pos + END.size + comment != len(tail) or offset + size + END.size + comment != length):
        raise ValueError
    return count, offset


def _name(info):
    raw = info.filename
    parts = raw.removesuffix("/").split("/")
    if (raw != info.orig_filename or not 1 <= len(parts) <= 8 or not raw.isprintable()
            or len(raw.encode()) > 1024 or re.search(r'[\\:*?"<>|]', raw)):
        raise ValueError
    for part in parts:
        if (not part or part != part.strip() or part.startswith((".", "-")) or part.endswith(".")
                or len(part.encode()) > 255
                or re.match(r"(?i)^(?:CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\.|$)", part)
                or UNSAFE.search(part)):
            raise ValueError
    return unicodedata.normalize("NFC", "/".join(parts)).casefold()


def _header(source, info, end):
    # ZipFile checks the name and CRC, but an encrypted local header or a
    # second unlisted file between members must also invalidate the archive.
    source.seek(info.header_offset)
    sig, _, flags, method, _, _, crc, packed, size, name, extra = LOCAL.unpack(source.read(LOCAL.size))
    expected = (info.CRC, info.compress_size, info.file_size)
    if (sig != b"PK\x03\x04" or flags != info.flag_bits or flags & ~0x80e
            or method != info.compress_type or method not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)
            or method == zipfile.ZIP_STORED and info.compress_size != info.file_size
            or info.file_size > max(1 << 20, info.compress_size * 256)):
        raise ValueError
    after = source.tell() + name + extra + info.compress_size
    if flags & 8:  # Data descriptor, with or without the optional signature.
        if end - after not in (12, 16) or (crc, packed, size) not in ((0, 0, 0), expected):
            raise ValueError
        source.seek(after)
        if end - after == 16 and source.read(4) != b"PK\x07\x08":
            raise ValueError
        if struct.unpack("<3I", source.read(12)) != expected:
            raise ValueError
    elif after != end or (crc, packed, size) != expected:
        raise ValueError


def _select(source, entries, offset):
    game = None
    names = set()
    text = 0
    if entries[0].header_offset:
        raise ValueError
    for i, info in enumerate(entries):
        _header(source, info, entries[i + 1].header_offset if i + 1 < len(entries) else offset)
        name = _name(info)
        if name in names or info.external_attr & 0x408:  # DOS volume label or reparse point
            raise ValueError
        names.add(name)
        mode = info.external_attr >> 16
        if info.is_dir():
            if info.file_size or stat.S_IFMT(mode) not in (0, stat.S_IFDIR):
                raise ValueError
            continue
        if stat.S_IFMT(mode) not in (0, stat.S_IFREG) or mode & 0o7111 or info.external_attr & 0x10:
            raise ValueError
        if name.endswith((".z64", ".v64", ".n64")):
            if game or not 4096 <= info.file_size <= MAX_GAME or info.file_size % 4:
                raise ValueError
            game = info
        else:
            text += info.file_size
            if text > MAX_TEXT or not (name.endswith(TEXT) or name.split("/")[-1] in ("readme", "license", "copying")):
                raise ValueError
    if game is None:
        raise ValueError
    return game


def _read(source, out):
    count, offset = _directory(source)
    with zipfile.ZipFile(source) as archive:
        entries = sorted(archive.infolist(), key=lambda entry: entry.header_offset)
        if count != len(entries):
            raise ValueError
        game = _select(source, entries, offset)
        for info in entries:
            if info is game:
                continue
            with archive.open(info) as member:
                data = member.read(MAX_TEXT + 1)
                if (len(data) != info.file_size or re.search(rb"[\x00-\x08\x0e-\x1f]", data)
                        or data.startswith((b"MZ", b"\x7fELF", b"#!", b"PK\x03\x04"))):
                    raise ValueError
        with archive.open(game) as member:
            remaining = game.file_size
            while remaining:
                n = min(CHUNK, remaining)
                block = member.read(n)
                if len(block) != n or remaining == game.file_size and block[:4] not in MAGIC:
                    raise ValueError
                if out.write(block) != n:
                    raise OSError("Incomplete N64 output")
                remaining -= n
            if member.read(1):
                raise ValueError
        return game.file_size


def unpack(source, out):
    """Write one unmodified cartridge, rewind the private output and return its size."""
    out.seek(0)
    out.truncate()
    try:
        size = _read(source, out)
    except (ValueError, LookupError, OverflowError, RuntimeError, EOFError, OSError, struct.error,
            zipfile.BadZipFile, zlib.error):
        out.seek(0)
        out.truncate()
        raise ValueError("Ungültiges N64-ZIP.") from None
    out.seek(0)
    return size
