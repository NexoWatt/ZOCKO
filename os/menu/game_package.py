"""ZGAME v1. The OS supplies the public key. An archive cannot elect its own signer.

The same length-prefixed receipt works over read-only USB and in a future
download cache. It signs exact ZIP bytes and the unpacked file inventory.
Only a verified receipt may supply instructions to the installer.
"""
from functools import lru_cache
import base64
import hashlib
import io
import json
import os
from pathlib import Path
import re
import stat
import struct
import subprocess
import tempfile
import unicodedata
import zipfile
import zlib

MAGIC = b"ZGAME\x00\x01\n"
HEADER = struct.Struct(">8sIH")
DOMAIN = b"ZOCKO game package v1\x00"
MAX_JSON = 4 * 1024**2
MAX_RECEIPT = HEADER.size + MAX_JSON + 1024
MAX_FILES = 16384
MAX_SIZE = 128 * 1024**3
BLOCK = 1024**2
MACHINES = {"aarch64": 183, "x86_64": 62}
# ZGE 1.0 uses the pinned Godot 4.8 ARM64 ABI. A signed data pack may
# select a known title but can never provide an engine path or arguments.
ZGE_TITLES = {"aschorbit-free": "ASCHORBIT", "kardyron": "KARDYRON"}
RUNTIMES = ("native", "godot", "script", "zge1")
ACCESS = ("free", "premium")
_RESERVED = re.compile(r"(?:CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:[.].*)?", re.I)


def require(ok, message="Ungültiges ZOCKO-Spielpaket."):
    if not ok:
        raise ValueError(message)


def portable(name):
    """Use one unambiguous UTF-8 spelling across USB, OS and ZIP."""
    require(type(name) is str and name and name.isprintable()
            and unicodedata.normalize("NFC", name) == name and len(name.encode()) <= 1024
            and not set(name).intersection('\\:*?"<>|'), "Unzulässiger Dateipfad.")
    parts = name.split("/")
    require(parts[0].casefold() != ".zocko-receipt", "Reservierter Pfad im Paket.")
    require(len(parts) <= 32 and all(p and p == p.strip() and not p.endswith(".")
            and len(p.encode()) <= 255 and not _RESERVED.fullmatch(p)
            for p in parts), "Unzulässiger Dateipfad.")


def canonical(manifest):
    return json.dumps(manifest, sort_keys=True, ensure_ascii=False, allow_nan=False,
                      separators=(",", ":")).encode("utf-8")


def _digest(text):
    return type(text) is str and re.fullmatch("[0-9a-f]{64}", text)


def validate(m):
    fields = {"id", "name", "version", "arch", "access", "runtime",
              "entry", "size", "payload_size", "payload_sha256", "files", "channel"}
    require(type(m) is dict and set(m) in (fields, fields | {"cover"}), "Unbekanntes Manifest.")
    if "cover" in m:
        cover = m["cover"]
        require(type(cover) is str and 40 <= len(cover) <= 533336, "Ungültiges Titelbild.")
        data = base64.b64decode(cover, validate=True)
        require(30 <= len(data) <= 400000 and data[:4] == b"RIFF" and data[8:12] == b"WEBP"
                and int.from_bytes(data[4:8], "little") + 8 == len(data)
                and data[12:16] in (b"VP8 ", b"VP8X", b"VP8L")
                and base64.b64encode(data).decode("ascii") == cover, "Ungültiges WebP-Titelbild.")
    require(type(m["id"]) is str and re.fullmatch("[a-z][a-z0-9_-]{1,34}", m["id"]),
            "Ungültige Spiel-ID.")
    name = m["name"]
    require(type(name) is str and 1 <= len(name) <= 80 and name.isprintable()
            and name == name.strip() and not set(name).intersection("<>"), "Ungültiger Spielname.")
    require(type(m["version"]) is str and re.fullmatch(
        r"(?:0|[1-9][0-9]{0,5})(?:\.(?:0|[1-9][0-9]{0,5})){2}", m["version"]),
        "Version im Format 1.0.0 angeben.")
    require(type(m["arch"]) is str and m["arch"] in MACHINES and m["access"] in ACCESS
            and m["channel"] in ("dev", "release") and m["runtime"] in RUNTIMES, "Unbekannte Plattform, Zugriffsart oder Laufzeit.")
    portable(m["entry"])
    require(type(m["size"]) is int and 0 < m["size"] <= MAX_SIZE
            and type(m["payload_size"]) is int and 0 < m["payload_size"] <= MAX_SIZE + (256 << 20)
            and _digest(m["payload_sha256"]), "Unzulässige Paketgröße oder Prüfsumme.")
    require(type(m["files"]) is list and 0 < len(m["files"]) <= MAX_FILES,
            "Das Paket benötigt 1 bis 16384 Dateien.")
    inventory, folders, total = {}, {}, 0
    for item in m["files"]:
        require(type(item) is dict and set(item) == {"path", "size", "sha256", "executable"})
        path = item["path"]
        portable(path)
        key = path.casefold()
        require(key not in inventory and key not in folders, "Doppelter Pfad im Paket.")
        for parent in Path(path).parents:
            if parent == Path("."):
                break
            directory = str(parent)
            folded = directory.casefold()
            require(folded not in inventory and folders.setdefault(folded, directory) == directory,
                    "Uneindeutige Ordnernamen.")
        require(type(item["size"]) is int and item["size"] >= 0 and _digest(item["sha256"])
                and type(item["executable"]) is bool)
        total += item["size"]
        inventory[key] = item
    entry = inventory.get(m["entry"].casefold())
    require(total == m["size"] and entry and entry["path"] == m["entry"]
            and entry["size"], "Startdatei fehlt oder Dateigröße stimmt nicht.")
    if m["runtime"] == "zge1":
        title = ZGE_TITLES.get(m["id"])
        require(title and m["arch"] == "aarch64" and m["entry"] == title + ".pck"
                and not any(i["executable"] for i in m["files"]),
                "ZGE 1 benötigt ein passendes Pi-5-Datenpaket ohne Startprogramm.")
    else:
        require(entry["executable"], "Die Startdatei ist nicht ausführbar.")


def check_entry(head, manifest):
    if manifest["runtime"] == "zge1":
        # Godot 4.8 PCK v4, plain, standalone (not a delta, embedded or encrypted).
        require(len(head) >= 104 and struct.unpack_from("<4s5I", head) ==
                (b"GDPC", 4, 4, 8, 0, 2), "ZGE 1 benötigt ein vollständiges Godot-4.8-Datenpaket.")
        return
    if manifest["runtime"] == "script":
        require(head.startswith((b"#!/bin/sh\n", b"#!/usr/bin/env sh\n")),
                "Startskript muss mit #!/bin/sh und Linux-Zeilenende beginnen.")
        return
    require(len(head) >= 64 and head[:6] == b"\x7fELF\x02\x01"
            and int.from_bytes(head[16:18], "little") in (2, 3)
            and int.from_bytes(head[18:20], "little") == MACHINES[manifest["arch"]],
            "Startdatei passt nicht zur gewählten Architektur.")


def _verify_signature(data, sig, key_bytes):
    # The signature file is private, short lived, and never obtained by path
    # from the removable volume. No key embedded in a package is trusted.
    with tempfile.TemporaryDirectory(prefix="zg-") as tmp:
        path = Path(tmp) / "signature"
        path.write_bytes(sig)
        public_key = Path(tmp) / "game-publisher.pem"
        public_key.write_bytes(key_bytes)
        try:
            result = subprocess.run(
                ["openssl", "dgst", "-sha256", "-verify", str(public_key),
                 "-signature", str(path)], input=DOMAIN + data, capture_output=True, timeout=10)
        except subprocess.TimeoutExpired as exc:
            raise ValueError("Zeitüberschreitung bei der Signaturprüfung.") from exc
    require(result.returncode == 0, "Signatur des Spielpakets ungültig.")


# Only successes are cached. Both signature and actual key bytes participate,
# so a changed or removed key takes effect immediately, even at the same path.
_cached_signature = lru_cache(maxsize=32)(_verify_signature)


def _verify(data, sig, public_key):
    path = Path(public_key)
    require(stat.S_ISREG(path.lstat().st_mode), "Kein gültiger öffentlicher Spieleschlüssel.")
    with path.open("rb") as f:
        key_bytes = f.read(8193)
    require(len(key_bytes) <= 8192 and key_bytes.startswith(b"-----BEGIN PUBLIC KEY-----"),
            "Öffentlicher Spieleschlüssel fehlt oder ist ungültig.")
    verify = _cached_signature if len(data) + len(sig) + HEADER.size <= 262144 else _verify_signature
    verify(data, sig, key_bytes)


def read_header(stream, public_key):
    raw = stream.read(HEADER.size)
    require(len(raw) == HEADER.size, "Unvollständiger Paketkopf.")
    magic, n, s = HEADER.unpack(raw)
    require(magic == MAGIC and 1 <= n <= MAX_JSON and s in (384, 512),
            "Nicht unterstützter Paketkopf.")
    data, sig = stream.read(n), stream.read(s)
    require(len(data) == n and len(sig) == s, "Unvollständiger Paketkopf.")
    _verify(data, sig, public_key)
    try:
        m = json.loads(data.decode("utf-8"))
        require(canonical(m) == data, "Uneindeutiges Paketmanifest.")
        validate(m)
    except (RecursionError, OverflowError) as exc:
        raise ValueError("Ungültiges Paketmanifest.") from exc
    return m, raw + data + sig


def read_receipt(receipt, public_key):
    require(isinstance(receipt, bytes) and len(receipt) <= MAX_RECEIPT)
    manifest, exact = read_header(io.BytesIO(receipt), public_key)
    require(receipt == exact, "Zusätzliche Daten im Paketkopf.")
    return manifest


def _check_payload(stream, m, check, progress):
    start = stream.tell()
    total = m["payload_size"]
    require(stream.seek(0, os.SEEK_END) == start + total, "Spielpaket unvollständig oder verändert.")
    stream.seek(start)
    digest, done, previous = hashlib.sha256(), 0, -1
    while done < total:
        check()
        data = stream.read(min(total - done, BLOCK))
        require(data, "Spielpaket unvollständig.")
        digest.update(data)
        done += len(data)
        percent = done * 35 // total
        if percent != previous:
            progress(percent)
            previous = percent
    require(digest.hexdigest() == m["payload_sha256"], "Prüfsumme der Spieldaten stimmt nicht.")
    stream.seek(start)
    return start


def _unpack(stream, m, root, check, progress):
    start = _check_payload(stream, m, check, progress)
    # Python's ZIP64 reader supports prepended bytes. Never extract by a
    # pathname from the ZIP. Names, file modes, sizes and hashes are signed.
    with zipfile.ZipFile(stream, "r") as z:
        members = z.infolist()
        require(len(members) == len(m["files"]) and not z.comment)
        done, previous = 0, 35
        for member, item in zip(members, m["files"]):
            check()
            path = item["path"]
            require(member.orig_filename == member.filename == path and member.header_offset >= start
                    and member.file_size == item["size"] and not member.flag_bits & 1
                    and member.compress_type in (zipfile.ZIP_DEFLATED, zipfile.ZIP_STORED)
                    and member.create_system == 3 and stat.S_ISREG(member.external_attr >> 16),
                    "Datei entspricht nicht dem signierten Verzeichnis.")
            directory = root
            for part in path.split("/")[:-1]:
                directory /= part
                directory.mkdir(mode=0o700, exist_ok=True)
                require(stat.S_ISDIR(directory.lstat().st_mode))
            digest, size = hashlib.sha256(), 0
            with z.open(member) as src, (root / path).open("xb") as dst:
                while True:
                    check()
                    block = src.read(BLOCK)
                    if not block:
                        break
                    if size == 0 and path == m["entry"]:
                        check_entry(block, m)
                    size += len(block)
                    require(size <= item["size"])
                    dst.write(block)
                    digest.update(block)
                    done += len(block)
                    percent = 35 + done * 64 // m["size"]
                    if percent != previous:
                        progress(percent)
                        previous = percent
                require(size == item["size"] and digest.hexdigest() == item["sha256"],
                        "Beschädigte Datei im Paket.")
                os.fchmod(dst.fileno(), 0o700 if item["executable"] else 0o600)
        check()
    progress(100)


def extract(stream, manifest, dest, check, progress):
    """Caller owns the fresh staging directory, including cleanup on failure."""
    root = Path(dest).absolute()
    info = root.lstat()
    require(stat.S_ISDIR(info.st_mode) and info.st_uid == os.geteuid()
            and root.resolve(strict=True) == root and not any(root.iterdir()),
            "Leeres privates Zielverzeichnis erforderlich.")
    root.chmod(0o700)
    try:
        _unpack(stream, manifest, root, check, progress)
    except (zipfile.BadZipFile, zlib.error, NotImplementedError, EOFError, struct.error,
            OverflowError) as exc:
        raise ValueError("Beschädigtes Spielarchiv.") from exc


def verify_tree(root, manifest, full=True, *, with_receipt=False):
    """Validate a private immutable game tree. Save data belongs outside it."""
    root = Path(root).absolute()
    try:
        if root.resolve(strict=True) != root:
            return False
        if with_receipt:
            receipt = (root / ".zocko-receipt").lstat()
            if (not stat.S_ISREG(receipt.st_mode) or receipt.st_uid != os.geteuid()
                    or receipt.st_nlink != 1 or stat.S_IMODE(receipt.st_mode) != 0o600
                    or not HEADER.size < receipt.st_size <= MAX_RECEIPT):
                return False
        expected = {root / f["path"]: f for f in manifest["files"]}
        folders = {root}
        for path in expected:
            parent = path.parent
            while parent not in folders:
                if parent == parent.parent:
                    return False
                folders.add(parent)
                parent = parent.parent
        todo = [root]
        while todo:
            directory = todo.pop()
            meta = directory.lstat()
            if (not stat.S_ISDIR(meta.st_mode) or meta.st_uid != os.geteuid()
                    or stat.S_IMODE(meta.st_mode) != 0o700):
                return False
            for path in directory.iterdir():
                if with_receipt and directory == root and path.name == ".zocko-receipt":
                    continue
                if path in folders:
                    todo.append(path)
                    continue
                item = expected.pop(path, None)
                if item is None:
                    return False
                info = path.lstat()
                if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                        or info.st_uid != os.geteuid() or info.st_size != item["size"]
                        or stat.S_IMODE(info.st_mode) != (0o700 if item["executable"] else 0o600)):
                    return False
                entry = item["path"] == manifest["entry"]
                if full or entry:
                    with path.open("rb") as f:
                        if entry:
                            check_entry(f.read(104), manifest)
                            f.seek(0)
                        if full and hashlib.file_digest(f, "sha256").hexdigest() != item["sha256"]:
                            return False
        return not expected
    except (OSError, ValueError, RuntimeError, TypeError, KeyError):
        return False
