#!/usr/bin/env python3
"""Erstellt offline ein neues Abbild für den Raspberry Pi 5 mit mehr Platz für ROMs.

Verwende die SHA-256-Prüfsumme der offiziellen Veröffentlichung von GALAXIO OS.
Das Programm schreibt nur eine neue Datei. Schreibe diese anschließend
auf eine separate, leere Karte.
"""
import argparse
import contextlib
import hashlib
import lzma
import os
from pathlib import Path
import re
import stat
import struct
import sys
import zlib

VERSION = "0.12.54"
STEM = f"ZOCKO-OS-{VERSION}-RPi5-arm64"
SIZES = (8, 16, 40, 88, 176)
MIB = 1024 ** 2
SECTOR = 512
UNIT = MIB // SECTOR
PARTS = ((1, 3072, 12), (3073, 1024, 131), (4097, 1024, 131), (5121, 2047, 131))
MARKER = hashlib.sha256(b"ZOCKO OS / AB1 / aarch64").hexdigest()[:32].encode("ascii")
CHUNK = 8 * MIB
ZERO = bytes(CHUNK)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read_exact(file, length):
    data = file.read(length)
    require(len(data) == length, "Das Abbild ist unvollständig.")
    return data


def word(buf, offset):
    return struct.unpack_from("<H", buf, offset)[0]


def number(buf, offset):
    return struct.unpack_from("<I", buf, offset)[0]


def put(buf, offset, value):
    struct.pack_into("<I", buf, offset, value)


def crc(data):
    return struct.pack("<I", zlib.crc32(data))


def vli(value):
    """XZ variable-length integer for the number of blocks."""
    result = bytearray()
    while value >= 128:
        result.append((value & 127) | 128)
        value >>= 7
    result.append(value)
    return bytes(result)


def encode(data):
    """Use liblzma to build one complete XZ block and its index record."""
    stream = lzma.compress(data, format=lzma.FORMAT_XZ, preset=0)
    # XZ format sections 2.1.2 and 4. A single-block stream has a 12-byte
    # header, one padded block, its index and a 12-byte footer. Both sizes
    # are positive VLIs, so none ends in a zero byte (only padding does).
    index = len(stream) - 12 - (number(stream, -8) + 1) * 4
    require(stream[index:index + 2] == b"\0\1", "Unerwartete XZ-Blockstruktur.")
    return stream[:12], stream[12:index], stream[index + 2:-16].rstrip(b"\0")


class Writer:
    """One indexed XZ stream. Encode the many identical zero blocks only once."""
    def __init__(self, file, compressed, verify):
        self.file = file
        self.compressed = compressed
        self.digest = hashlib.sha256() if verify else None
        self.size = 0
        self.records = []
        if compressed:
            self.blank = encode(ZERO)
            self.header = self.blank[0]
            file.write(self.header)

    def write(self, data):
        if not data:
            return
        self.size += len(data)
        if self.digest is not None:
            self.digest.update(data)
        blank = data == ZERO
        if self.compressed:
            header, block, record = self.blank if blank else encode(data)
            require(header == self.header, "Abweichende XZ-Kompression.")
            self.file.write(block)
            self.records.append(record)
        elif blank:
            self.file.seek(len(data), os.SEEK_CUR)
        else:
            self.file.write(data)

    def zeros(self, size):
        require(size >= 0, "Ungültige Partitionsgröße.")
        count, tail = divmod(size, CHUNK)
        for _ in range(count):
            self.write(ZERO)
        self.write(ZERO[:tail])

    def finish(self):
        if self.compressed:
            index = b"\0" + vli(len(self.records)) + b"".join(self.records)
            index += bytes(-len(index) % 4)
            # Backward Size includes the four-byte CRC, then subtracts one unit.
            footer = struct.pack("<I", len(index) // 4) + self.header[6:8]
            self.file.write(index + crc(index) + crc(footer) + footer + b"YZ")
        else:
            self.file.truncate(self.size)


def header(data, rom_gib):
    require(rom_gib in SIZES, "Nicht unterstützte ROM-Größe.")
    require(len(data) == MIB and data[510:512] == b"\x55\xaa" and not any(data[:440])
            and data[-512:-480] == MARKER and data[440:444] == hashlib.sha256(MARKER).digest()[:4],
            "Kein originales Raspberry-Pi-5-Abbild von GALAXIO OS.")
    result = bytearray(data)
    delta = rom_gib * 1024 - PARTS[0][1]
    for i, (start, size, kind) in enumerate(PARTS):
        offset = 446 + 16 * i
        entry = struct.unpack_from("<B3xB3xII", data, offset)
        require(entry == (0 if i else 128, kind, start * UNIT, size * UNIT),
                "Die Partitionstabelle entspricht nicht dem Original.")
        put(result, offset + 8, (start + (delta if i else 0)) * UNIT)
        put(result, offset + 12, (size + (0 if i else delta)) * UNIT)
    return result


def resize_fat(src, dst, rom_gib):
    boot = read_exact(src, SECTOR)
    spc, reserved, fats = boot[13], word(boot, 14), boot[16]
    track = word(boot, 24)
    old_total, length = number(boot, 32), number(boot, 36)
    info, backup = word(boot, 48), word(boot, 50)
    volume = PARTS[0][1] * UNIT
    # dosfstools can round the BPB down to a whole track in a disk image.
    require(boot[510:] == b"\x55\xaa" and boot[82:90] == b"FAT32   "
            and boot[71:82] == b"ZOCKO      " and word(boot, 11) == SECTOR
            and number(boot, 28) == UNIT and spc in (8, 16, 32, 64)
            and reserved == 32 and fats == 2 and info == 1 and backup == 6
            and not word(boot, 17) and not word(boot, 19) and not word(boot, 22)
            and not word(boot, 40) and not word(boot, 42) and number(boot, 44) == 2
            and 1 <= track <= 63 and volume - track < old_total <= volume
            and 1 <= length <= 8192,
            "Die Startpartition hat kein unterstütztes FAT32-Format für GALAXIO OS.")
    old_count = (old_total - reserved - fats * length) // spc
    require(65525 <= old_count and old_count + 2 <= length * 128, "Ungültige FAT32-Größe.")
    area = bytearray(boot + read_exact(src, (reserved - 1) * SECTOR))
    at = backup * SECTOR
    require(area[at:at + SECTOR] == boot, "Die FAT32-Startsektoren unterscheiden sich.")
    at = info * SECTOR
    require(area[at:at + 4] == b"RRaA" and area[at + 484:at + 488] == b"rrAa"
            and area[at + 508:at + 512] == b"\0\0\x55\xaa", "Ungültige FAT32-Speicherinfo.")
    table = read_exact(src, length * SECTOR)
    require(table == read_exact(src, len(table)) and number(table, 0) & 0x0FFFFFFF == 0x0FFFFFF8
            and number(table, 4) & 0x0FFFFFFF >= 0x0FFFFFF8
            and number(table, 8) & 0x0FFFFFFF, "Ungültige oder unterschiedliche FAT32-Tabellen.")
    # Each sector holds 128 entries. Solve 128*F >= (T - R - 2*F)/C + 2
    # then round up to cluster alignment. Existing file chains stay unchanged.
    # Match mkfs.fat's whole-track BPB geometry for mtools compatibility.
    # The MBR partition and the following A/B slots remain MiB-aligned.
    partition = rom_gib * 1024 * UNIT
    total = partition - partition % track
    divisor = spc * 128 + fats
    need = (total - reserved + 2 * spc + divisor - 1) // divisor
    new_length = ((need + spc - 1) // spc) * spc
    count = (total - reserved - fats * new_length) // spc
    require(old_count < count < 0x0FFFFFF5 and count + 2 <= new_length * 128,
            "Die neue FAT32-Tabelle ist zu klein.")
    valid = (old_count + 2) * 4
    allocated = 0
    first_free = None
    for cluster, (entry,) in enumerate(struct.iter_unpack("<I", memoryview(table)[8:valid]), 2):
        link = entry & 0x0FFFFFFF
        if link:
            require(2 <= link <= old_count + 1 or link >= 0x0FFFFFF8,
                    "Beschädigte Clusterkette im Original.")
            allocated += 1
        elif first_free is None:
            first_free = cluster
    put(area, 32, total)
    put(area, 36, new_length)
    put(area, info * SECTOR + 488, count - allocated)
    put(area, info * SECTOR + 492, first_free or old_count + 2)
    for sector in (0, info):
        start = sector * SECTOR
        dest = (backup + sector) * SECTOR
        area[dest:dest + SECTOR] = area[start:start + SECTOR]
    dst.write(area)
    for _ in range(fats):
        dst.write(table[:valid])
        dst.zeros(new_length * SECTOR - valid)
    original_data = (volume - reserved - fats * length) * SECTOR
    target_data = (partition - reserved - fats * new_length) * SECTOR
    transfer(src, dst, original_data)
    dst.zeros(target_data - original_data)
    print(f"FAT32 · {rom_gib} GiB · {count} Cluster mit je {spc * SECTOR} Bytes · "
          f"{allocated} belegt · 2 Tabellen mit je {new_length} Sektoren", flush=True)


def transfer(src, dst, size, part=0):
    first = True
    while size:
        block = read_exact(src, min(size, CHUNK))
        if first and part == 2:
            require(block[:4] == b"hsqs", "Ungültiges System in Slot A.")
        if part == 3:
            require(block == ZERO, "Slot B ist nicht leer.")
        if first and part == 4:
            require(block[1080:1082] == b"\x53\xef" and block[1144:1160].rstrip(b"\0") == b"ZOCKODATA",
                    "Die Datenpartition für GALAXIO OS fehlt.")
        dst.write(block)
        size -= len(block)
        first = False


def expand(src, dst, size):
    dst.write(header(read_exact(src, MIB), size))
    resize_fat(src, dst, size)
    pos = 1 + size * 1024
    for part, (_, mib, _) in enumerate(PARTS[1:], 2):
        require(dst.size == pos * MIB, "Unerwarteter Partitionsanfang.")
        print(f"Partition {part} · Start {pos} MiB · Größe {mib} MiB", flush=True)
        transfer(src, dst, mib * MIB, part)
        pos += mib
    require(not src.read(1) and dst.size == (size + 4) * 1024 * MIB,
            "Unerwartete Größe des Abbilds.")
    dst.finish()


def checksum(file):
    digest = hashlib.sha256()
    for block in iter(lambda: file.read(CHUNK), b""):
        digest.update(block)
    return digest.hexdigest()


def stamp(file):
    meta = os.fstat(file.fileno())
    require(stat.S_ISREG(meta.st_mode), "Nur reguläre Dateien sind erlaubt.")
    return meta.st_dev, meta.st_ino, meta.st_size, meta.st_mtime_ns, meta.st_ctime_ns


def check_path(path):
    if os.name == "nt":
        reserved = os.path.isreserved(path) if hasattr(os.path, "isreserved") else path.is_reserved()
        require(not str(path).startswith("\\\\") and ":" not in str(path)[len(path.drive):]
                and not reserved, "Bitte eine lokale Datei wählen.")


def prepare(source, target, sha256, size=40, verify=False):
    source, target = Path(source), Path(target)
    check_path(source)
    check_path(target)
    require(source.name in (STEM + ".img", STEM + ".img.xz"),
            f"Bitte die Originaldatei {STEM}.img.xz oder {STEM}.img verwenden.")
    require(target.name.endswith((".img", ".img.xz")), "Die Zieldatei muss .img oder .img.xz heißen.")
    require(re.fullmatch(r"[a-fA-F0-9]{64}", sha256) and size in SIZES,
            "Ungültige SHA-256-Prüfsumme oder ROM-Größe.")
    require(stat.S_ISREG(source.lstat().st_mode), "Die Quelle muss eine reguläre Datei sein.")
    require(not os.path.lexists(target), "Das Ziel existiert bereits. Bitte einen anderen Namen wählen.")
    compressed = target.suffix == ".xz"
    created = None
    try:
        with source.open("rb") as file, contextlib.ExitStack() as stack:
            original = stamp(file)
            require(0 < original[2] <= 2**31 if source.suffix == ".xz" else original[2] == 7168 * MIB,
                    "Unerwartete Größe der Originaldatei.")
            print("Prüfe SHA-256 des Originalabbilds …", flush=True)
            require(checksum(file) == sha256.lower(), "SHA-256 stimmt nicht mit der Originaldatei überein.")
            file.seek(0)
            src = stack.enter_context(lzma.LZMAFile(file, "rb")) if source.suffix == ".xz" else file
            with target.open("xb") as out:
                created = os.fstat(out.fileno())
                require(stat.S_ISREG(created.st_mode), "Ziel ist keine reguläre Datei.")
                writer = Writer(out, compressed, verify)
                expand(src, writer, size)
                require(stamp(file) == original, "Die Originaldatei wurde während der Verarbeitung geändert.")
            if verify:
                print("Prüfe das vollständige neue Abbild …", flush=True)
                with (lzma.open(target, "rb") if compressed else target.open("rb")) as result:
                    require(checksum(result) == writer.digest.hexdigest(), "Rückleseprüfung fehlgeschlagen.")
                print(f"SHA-256 des unkomprimierten Abbilds · {writer.digest.hexdigest()}")
    except BaseException:
        if created is not None:
            with contextlib.suppress(OSError):
                if os.path.samestat(created, target.lstat()):
                    target.unlink()
        raise
    print(f"Fertig · {target} · entpackt {size + 4} GiB")
    print("Nur auf eine andere, leere Karte schreiben. Dabei werden deren Daten gelöscht.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help=STEM + ".img.xz oder .img")
    parser.add_argument("--sha256", required=True, help="Offizielle SHA-256-Prüfsumme der Quelldatei")
    parser.add_argument("--rom-gib", type=int, default=40, choices=SIZES, help="ROM-Partition in GiB (Standard 40)")
    parser.add_argument("--output", type=Path, help="Neue Datei .img.xz oder .img")
    parser.add_argument("--verify", action="store_true", help="Ergebnis vollständig zurücklesen")
    args = parser.parse_args()
    target = args.output or args.source.with_name(f"{STEM}-ROMs-{args.rom_gib}GiB.img.xz")
    try:
        prepare(args.source, target, args.sha256, args.rom_gib, args.verify)
    except (OSError, EOFError, ValueError, lzma.LZMAError) as exc:
        parser.exit(1, f"Fehler · {exc}\n")


if __name__ == "__main__":
    main()
