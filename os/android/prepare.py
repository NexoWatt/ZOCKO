"""Prepare the privately downloaded Pi 5 image, without opening a drive for writing."""
import argparse
import hashlib
from pathlib import Path
import re
import shutil
import stat
import struct
import zipfile


SOURCE = "https://konstakang.com/devices/rpi5/LineageOS24/"
ARCHIVE = "lineage-24.0-20261118-UNOFFICIAL-KonstaKANG-rpi5.zip"
SHA256 = "127efdcf6cec06c019a469c9faef5e8bd96b98cc6cb4c44f082097fa4953bde0"
OUTPUT = "ZOCKO-Android-USB-rpi5.img"
BLOCK = 1024 * 1024


def check(condition, message="Unerwartetes Format des Pi-5-Abbilds."):
    if not condition:
        raise ValueError(message)


def verify(source):
    digest = hashlib.sha256()
    for part in iter(lambda: source.read(BLOCK), b""):
        digest.update(part)
    check(digest.hexdigest() == SHA256, "SHA-256 stimmt nicht mit dem veröffentlichten Original überein.")
    source.seek(0)


def switch_usb(cfg):
    # Change just the two boot device choices. Keep file size and FAT chains.
    sd = rb"(?m)^([ \t]*)dtoverlay=android-sdcard(?=[ \t\r]*$)"
    usb = rb"(?m)^([ \t]*)#dtoverlay=android-usb(?=[ \t\r]*$)"
    result, a = re.subn(sd, rb"\1#dtoverlay=android-sdcard", cfg)
    result, b = re.subn(usb, rb"\1dtoverlay=android-usb", result)
    check(a == b == 1 and len(cfg) == len(result) and
          re.findall(rb"(?m)^\s*dtoverlay=android-(sdcard|usb|nvme)\b", result) == [b"usb"],
          "Die Startoptionen in config.txt sind nicht eindeutig.")
    return result


def patch_copy(image):
    """Locate CONFIG.TXT in the first FAT16/32 partition of the pinned image.
    Work on the new regular file, even if the config spans disjoint clusters.
    """
    def read(offset, size):
        image.seek(offset)
        data = image.read(size)
        check(len(data) == size)
        return data

    mbr = read(0, 512)
    check(mbr[-2:] == b"\x55\xaa")
    start, sectors = struct.unpack_from("<II", mbr, 454)
    if mbr[450] == 0xee:
        header = read(512, 512)
        check(header.startswith(b"EFI PART"))
        table, count, entry_size = struct.unpack_from("<QII", header, 72)
        check(2 <= table < 2048 and count and entry_size >= 128)
        first = read(table * 512, 128)
        start, last = struct.unpack_from("<QQ", first, 32)
        sectors = last + 1 - start
    base, end = start * 512, (start + sectors) * 512
    check(0 < base < end <= image.seek(0, 2))
    bpb = read(base, 512)
    fat16 = bpb[54:62] == b"FAT16   "
    check((fat16 or bpb[82:90] == b"FAT32   ") and bpb[-2:] == b"\x55\xaa")
    sector, per_cluster, reserved, fats = struct.unpack_from("<HBHB", bpb, 11)
    fat_size = struct.unpack_from("<H", bpb, 22)[0] if fat16 else struct.unpack_from("<I", bpb, 36)[0]
    dir_entries = struct.unpack_from("<H", bpb, 17)[0]
    check(sector == 512 and 1 <= per_cluster <= 128 and reserved and fats in (1, 2) and fat_size)
    fat = base + reserved * sector
    directory_base = fat + fats * fat_size * sector
    directory_size = ((dir_entries * 32 + sector - 1) // sector) * sector
    data = directory_base + directory_size
    check(data < end and fat16 == (dir_entries > 0))
    size = per_cluster * sector
    step = 2 if fat16 else 4
    stop = 0xfff8 if fat16 else 0x0ffffff8

    def clusters(number):
        seen = set()
        while number < stop:
            check(2 <= number < fat_size * sector // step and number not in seen and len(seen) < 512)
            seen.add(number)
            offset = data + (number - 2) * size
            check(offset + size <= end)
            yield offset
            number = int.from_bytes(read(fat + number * step, step), "little") & 0x0fffffff

    entries = []
    root = [directory_base] if fat16 else clusters(struct.unpack_from("<I", bpb, 44)[0])
    for location in root:
        directory = read(location, directory_size if fat16 else size)
        for pos in range(0, len(directory), 32):
            item = directory[pos:pos + 32]
            if item[:11].upper() == b"CONFIG  TXT" and not item[11] & 0x18:
                entries.append(item)
    check(len(entries) == 1, "Keine eindeutige config.txt in der Startpartition.")
    item = entries[0]
    first = struct.unpack_from("<H", item, 26)[0]
    if not fat16:
        first |= struct.unpack_from("<H", item, 20)[0] << 16
    length = struct.unpack_from("<I", item, 28)[0]
    check(0 < length <= 65536)
    locations = list(clusters(first))
    check(len(locations) == (length + size - 1) // size)
    cfg = b"".join(read(offset, size) for offset in locations)[:length]
    replacement = switch_usb(cfg)
    for index, offset in enumerate(locations):
        image.seek(offset)
        image.write(replacement[index * size:(index + 1) * size])
    check(b"".join(read(offset, size) for offset in locations)[:length] == replacement)


def prepare(path):
    check(stat.S_ISREG(path.lstat().st_mode), "Wähle die unveränderte ZIP-Datei.")
    dest = path.with_name(OUTPUT)
    with path.open("rb") as source:
        verify(source)
        with zipfile.ZipFile(source) as archive:
            images = [item for item in archive.infolist() if item.filename.lower().endswith(".img")]
            check(len(images) == 1 and 0 < images[0].file_size <= 32 * 1024**3)
            check(shutil.disk_usage(dest.parent).free > images[0].file_size, "Nicht genug freier Speicherplatz.")
            with archive.open(images[0]) as payload:
                output = dest.open("x+b")
                try:
                    with output:
                        shutil.copyfileobj(payload, output, BLOCK)
                        check(output.tell() == images[0].file_size)
                        patch_copy(output)
                except BaseException:
                    dest.unlink(missing_ok=True)
                    raise
    return dest


def main():
    parser = argparse.ArgumentParser(description="Pi 5 · Privates USB-Abbild aus der geprüften ZIP-Datei erstellen.")
    parser.add_argument("zip", type=Path, help=ARCHIVE + " von " + SOURCE)
    args = parser.parse_args()
    try:
        dest = prepare(args.zip)
    except (OSError, ValueError, zipfile.BadZipFile) as exc:
        parser.error(str(exc))
    print("ZIP geprüft. USB-Abbild erstellt:", dest)
    print("Schreibe die IMG-Datei mit Raspberry Pi Imager auf ein separates, leeres USB-Laufwerk.")


if __name__ == "__main__":
    main()
