"""Private KARDYRON Pi builds identified by the signed OS, never by USB metadata.

These ZIPs predate ZGAME. Their receipt only selects an embedded manifest.
Nothing from the stick is executed or used as a path or a library.
"""
import hashlib
import os
from pathlib import Path
import stat
import struct
import tempfile
import zipfile
import zlib

import game_package as fmt

# Each hash below names the complete original archive or an installed file.
# Both versions use the same Godot executable and license texts. The executable
# digest includes the private OS interpreter path, as in ASCHORBIT.
_COMMON = (
    ("KARDYRON", 68216816, "2f3b1e66480bdf89f96de6ae404b0d74becf577e111d4e46f521ead2830d9d81"),
    ("licenses/libxcursor1.txt", 2774, "817abc0ccc9e2591057be256b0f6d80edb134221ced29dd545a9eafaf40b423c"),
    ("licenses/libxfixes3.txt", 2320, "051ffe073ab38244c504bb379903b4ecda6081fb3d97d0d3dce44bc11712eef2"),
    ("licenses/libxi6.txt", 4435, "c812f9c54513ae593aab9580b54a4b18219648df7068d49ca1daa47f522ba3fa"),
    ("licenses/barlow-condensed-OFL.txt", 4377, "186d750eb496a4c17a76385f82be6aea2ac1cf2de074a811d63786cf374ea73f"),
    ("licenses/dm-mono-OFL.txt", 4484, "2bada5ea45c3c63b7f1ea1f88ce9672c9e4f0c42b2c3b7378949084fe55a3066"),
    ("licenses/inter-OFL.txt", 4377, "5b9321a4298cfeb6b34354164a1c3afc3db114569984c502b9b35d988fd58c57"),
    ("licenses/Godot.txt", 87117, "55d7436fdfe8e7fbca4057aae616286b9cd2989516c9f931dcd21a27b2d37bba"),
)
_BUILDS = (
    ("0.14.0", 192968483, "895a864f5dba8b3028094ea36ede4ae60602803273696adf3bfc8740019b8952",
     172334272, "5b05dbc9b99fe2f24ae4eb78a866a40626e7f405c0abefed064d4f0088ccddba",
     36497, "87f5c8c5ad6f681b337a1ca5f455427f2ce89c71e52b22c7d2d557ec93a8af4a"),
    ("1.0.0", 226125193, "832f531563c08c9fb9f8b658263f2dd74b5eb4c5a172ecf018cccd29b344bc48",
     207460068, "6055284665554c843a15e0748d8d22f3149c659295139cd86ccc0c108d46b3aa",
     39989, "ff3c460b24f96055d267dab916334a0bd3b70ac3c21db5d1cdf0e0583cd35b66"),
)
_SOURCES = {"KARDYRON": "game/KARDYRON.arm64", "KARDYRON.pck": "game/KARDYRON.pck"}
_SKIP = {"Spielen.sh", "lib/libXcursor.so.1", "lib/libXfixes.so.3", "lib/libXi.so.6"}
_ORIGINAL = b"/lib/ld-linux-aarch64.so.1\0"
_LOADER = b"/opt/zocko-retro/ld-app\0"


def _package(version, size, digest, pck_size, pck_hash, guide_size, guide_hash):
    specs = (*_COMMON, ("KARDYRON.pck", pck_size, pck_hash), ("SPIELEN.txt", guide_size, guide_hash))
    files = [dict(path=p, size=n, sha256=h, executable=p == "KARDYRON") for p, n, h in specs]
    meta = dict(id="kardyron", name="KARDYRON", version=version, arch="aarch64",
                access="premium", runtime="godot", channel="dev", entry="KARDYRON",
                payload_size=size, payload_sha256=digest, files=files,
                size=sum(f["size"] for f in files))
    fmt.validate(meta)
    receipt = b"ZOCKO-OS-KARDYRON-PI-1\0" + bytes.fromhex(digest)
    return receipt, meta


PACKAGES = {f"KARDYRON-{build[0]}-ARM64.zip": _package(*build) for build in _BUILDS}


def _interpreter(head, meta):
    """Only replace the ELF64 PT_INTERP segment. Leave offsets and sizes intact."""
    fmt.check_entry(head, meta)
    start, = struct.unpack_from("<Q", head, 32)
    width, count = struct.unpack_from("<HH", head, 54)
    fmt.require(start == 64 and width == 56 and 0 < count <= 64 and start + count * width <= len(head))
    segments = [struct.unpack_from("<IIQQQQQQ", head, start + i * width) for i in range(count)]
    interp = [s for s in segments if s[0] == 3]
    fmt.require(len(interp) == 1)
    _, _, offset, _, _, size, mem, _ = interp[0]
    fmt.require(offset >= start + count * width and size == mem == len(_ORIGINAL)
                and head[offset:offset+size] == _ORIGINAL and len(_LOADER) <= size)
    return head[:offset] + _LOADER.ljust(size, b"\0") + head[offset+size:]


def _snapshot(stream, dest, meta, check, progress):
    """Keep the exact bytes that passed validation even if USB changes later."""
    total = meta["payload_size"]
    fmt.require(stream.tell() == 0 and stream.seek(0, os.SEEK_END) == total)
    stream.seek(0)
    digest = hashlib.sha256()
    previous = -1
    while dest.tell() < total:
        check()
        data = stream.read(min(fmt.BLOCK, total - dest.tell()))
        fmt.require(data)
        dest.write(data)
        digest.update(data)
        percent = dest.tell() * 35 // total
        if percent != previous:
            progress(percent)
            previous = percent
    fmt.require(not stream.read(1) and digest.hexdigest() == meta["payload_sha256"],
                "KARDYRON ist unvollständig oder verändert.")
    dest.seek(0)


def _unpack(archive, root, meta, check, progress):
    prefix = "KARDYRON-" + meta["version"] + "/"
    sources = {prefix + _SOURCES.get(f["path"], f["path"]): f for f in meta["files"]}
    expected = set(sources) | {prefix + name for name in _SKIP}
    members = archive.infolist()
    fmt.require(len(members) == len(expected) and not archive.comment)
    for member in members:
        fmt.require(member.orig_filename == member.filename and member.filename in expected
                    and not member.flag_bits & 1 and member.create_system == 3
                    and stat.S_ISREG(member.external_attr >> 16)
                    and member.compress_type in (zipfile.ZIP_DEFLATED, zipfile.ZIP_STORED))
        expected.remove(member.filename)
        item = sources.get(member.filename)
        if item:
            fmt.require(member.file_size == item["size"])
    (root / "licenses").mkdir(mode=0o700)
    done, previous = 0, 35
    for name, item in sources.items():
        check()
        size, digest = 0, hashlib.sha256()
        with archive.open(name) as src, (root / item["path"]).open("xb") as dst:
            while block := src.read(fmt.BLOCK):
                check()
                if not size and item["executable"]:
                    block = _interpreter(block, meta)
                size += len(block)
                fmt.require(size <= item["size"])
                digest.update(block)
                dst.write(block)
                done += len(block)
                percent = 35 + done * 64 // meta["size"]
                if percent != previous:
                    progress(percent)
                    previous = percent
            fmt.require(size == item["size"] and digest.hexdigest() == item["sha256"])
            os.fchmod(dst.fileno(), 0o700 if item["executable"] else 0o600)


def extract(stream, stage, check, progress, meta):
    """Caller owns the private staging directory, receipt and atomic install."""
    # Do not let an ordinary signed game or a ZIP choose a different manifest.
    selected = next((pinned for _, pinned in PACKAGES.values() if meta == pinned), None)
    fmt.require(selected is not None)
    root = Path(stage).absolute()
    info = root.lstat()
    fmt.require(stat.S_ISDIR(info.st_mode) and info.st_uid == os.geteuid()
                and root.resolve(strict=True) == root and not any(root.iterdir()))
    root.chmod(0o700)
    try:
        with tempfile.TemporaryFile(dir=root) as snapshot:
            _snapshot(stream, snapshot, selected, check, progress)
            check()
            with zipfile.ZipFile(snapshot) as archive:
                _unpack(archive, root, selected, check, progress)
    except (zipfile.BadZipFile, zlib.error, NotImplementedError, EOFError, struct.error,
            OverflowError) as exc:
        raise ValueError("Beschädigtes KARDYRON-Archiv.") from exc
    check()
    progress(100)
