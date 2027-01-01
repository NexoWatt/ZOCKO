#!/usr/bin/env python3
"""Build a private, unsigned first-install image offline. Never distribute it.

Use the matching ZOCKO source release, the original compressed image with
its adjacent .sig and a directory of 12 local ZIPs for that architecture.
Requires Python 3, OpenSSL, mtools, e2fsprogs and xz (Pi) or zstd (PC). No mounts,
network requests, root privileges or private signing key are needed.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import struct
import subprocess as sp
import sys
import tempfile
import threading
import zipfile

import zocko_cores as cores

OS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(OS))
import slots
from pi.piboot import DTBS

KEY = OS.parent / "linux/update-public.pem"
FORMATS = {"aarch64": (".img.xz", "xz", "-1"), "x86_64": (".img.zst", "zstd", "-3")}
ZERO = bytes(slots.MIB)


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(slots.MIB):
            h.update(chunk)
    return h.hexdigest()


def archives(folder, arch, work):
    names = cores.required(arch)
    if len(set(names)) != 12:
        raise ValueError("Diese Version erwartet 12 Zusatzkerne")
    files = {}
    for name in names:
        spec = cores.PINS[name][arch]
        path = folder / (cores.filename(name) + ".zip")
        if (not cores.valid_archive(path, spec) or path.stat().st_size != spec["zip_size"]
                or digest(path) != spec["zip_sha256"]):
            raise ValueError(f"{path.name} fehlt oder stimmt nicht mit {arch} überein")
        cores.extract(path, name, arch, work, threading.Event(), save=False)
        files[path] = spec["zip_sha256"]
    return files


def unpack(image, arch, work):
    # Keep MBR/BIOS and both OS slots plus data completely out of mtools' reach.
    parts = [work / name for name in ("header", "boot.fat", "systems", "data.ext4")]
    layout = slots.image_parts(arch)
    start, size, _ = layout[0]
    data_start, data_size, _ = layout[-1]
    signature = Path(str(image) + ".sig")
    for path, limit in ((signature, 1024), (image, 2**31)):
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= limit:
            raise ValueError(f"Unzulässige Datei oder Dateigröße: {path.name}")
    with image.open("rb") as src:
        stamp = os.fstat(src.fileno())
        verify = sp.run(["openssl", "dgst", "-sha256", "-verify", KEY, "-signature",
                         signature], stdin=src, capture_output=True)
        if verify.returncode:
            raise ValueError("Signatur des Originalabbilds nicht bestätigt")
        src.seek(0)
        with sp.Popen([FORMATS[arch][1], "-dc"], stdin=src, stdout=sp.PIPE) as proc:
            with proc.stdout as stream:
                for path, mib in zip(parts, (start, size, data_start - start - size, data_size)):
                    with path.open("xb") as dst:
                        for _ in range(mib):
                            block = stream.read(slots.MIB)
                            if len(block) != slots.MIB:
                                raise ValueError("Unvollständiges Systemabbild")
                            if block == ZERO:
                                dst.seek(slots.MIB, os.SEEK_CUR)
                            else:
                                dst.write(block)
                        dst.truncate()
                if stream.read(1):
                    raise ValueError("Unerwartete Größe des Systemabbilds")
            if proc.wait() != 0 or stamp.st_ctime_ns != os.fstat(src.fileno()).st_ctime_ns:
                raise ValueError("Systemabbild beschädigt oder während der Prüfung verändert")
    header = parts[0].read_bytes()
    if header[510:512] != b"\x55\xaa" or header[2047*512:2047*512+32] != slots.marker(arch).encode():
        raise ValueError("Falsche Plattform oder Startkennung")
    for i, (start, size, kind) in enumerate(layout):
        entry = struct.unpack_from("<B3xB3xII", header, 446 + 16*i)
        if entry != (0 if i else 128, kind, start*2048, size*2048):
            raise ValueError("Unbekannte Partitionstabelle")
    return parts


def snapshot(fat, dest):
    dest.mkdir()
    sp.run(["mcopy", "-i", fat, "-s", "::/*", dest], check=True, stdin=sp.DEVNULL)
    return {p.relative_to(dest).as_posix(): None if p.is_dir() else digest(p)
            for p in dest.rglob("*")}


def check_boot(folder, arch):
    version = (folder / "ZOCKO.txt").read_text(encoding="utf-8-sig").splitlines()[0]
    if (version.split(" / ")[0] != f"ZOCKO OS {slots.VERSION}"
            or (folder / "Retro/arch.txt").read_text().strip() != arch
            or json.loads((folder / "Retro/provenance.json").read_bytes()) != cores.PINS):
        raise ValueError("Systemabbild und Quellversion passen nicht zusammen")
    required = {"A/initramfs"}
    if arch == "aarch64":
        required.add("A/kernel_2712.img")
        expected = {"config.txt": slots.config("A"), "tryboot.txt": slots.config("A"),
                    "A/cmdline.txt": slots.cmdline("A")}
        for name in DTBS:
            required.add("A/" + name)
            expected["B/" + name] = (folder / "A" / name).read_bytes()
    else:
        required.update(("EFI/BOOT/BOOTX64.EFI", "A/vmlinuz", "boot.cfg"))
        expected = {"grubenv": slots.env("A")}
    if (any(not (folder / f).stat().st_size for f in required)
            or any((folder / f).read_bytes() != data for f, data in expected.items())):
        raise ValueError("Die Startdateien des Originalabbilds sind unvollständig")


def populate(fat, arch, files, work):
    before = work / "before"
    expected = snapshot(fat, before)
    check_boot(before, arch)
    target = f"Retro/{arch}"
    if target in expected:
        raise ValueError("Originalabbild mit leerem Zielverzeichnis erforderlich")
    sp.run(["mmd", "-i", fat, "::/" + target], check=True, stdin=sp.DEVNULL)
    sp.run(["mcopy", "-i", fat, *files, "::/" + target + "/"], check=True, stdin=sp.DEVNULL)
    expected[target] = None
    for path, checksum in files.items():
        expected[f"{target}/{path.name}"] = checksum
    if snapshot(fat, work / "after") != expected:
        raise ValueError("Rückleseprüfung der Startpartition fehlgeschlagen")


def preinstall(data, arch, folder, work):
    """Provision the player's persistent home inside the verified blank ext4 file."""
    data = data.resolve()
    if not data.is_file() or data.stat().st_size != slots.image_parts(arch)[3][1] * slots.MIB:
        raise ValueError("Keine passende Datenpartition")
    env = dict(os.environ, LC_ALL="C")

    def inspect(command):
        return sp.run(["debugfs", "-R", command, data], cwd=work, env=env,
                      capture_output=True, check=True, text=True).stdout

    sp.run(["e2fsck", "-fn", data], check=True, env=env)
    if "/home/" in inspect("ls -p /"):
        raise ValueError("Das Abbild enthält bereits ein Benutzerprofil")
    base = Path("/home/.local/share/zocko/retro")
    directories, targets = set(), []
    # Only use internal, validated names in debugfs commands, never host paths.
    for name in cores.required(arch):
        spec = cores.PINS[name][arch]
        if not re.fullmatch(r"[a-z0-9_]+", name) or not re.fullmatch(r"[0-9a-f]{64}", spec["so_sha256"]):
            raise ValueError("Ungültige Kerndaten")
        src = cores.filename(name)
        target = cores.target(name, arch, base)
        directories.update(p for p in target.parents if p != Path("/"))
        targets.append((src, target, spec))
        cores.extract(folder / (src + ".zip"), name, arch, work, threading.Event())
    commands = []
    entries = {}
    for directory in sorted(directories):
        commands.append(f"mkdir {directory}")
        entries[directory] = ("directory", "0700", "040700")
    for source, target, _ in targets:
        commands.append(f"write {source} {target}")
        entries[target] = ("regular", "0600", "0100600")
    for path, (_, _, mode) in entries.items():
        commands.extend([f"sif {path} uid 1000", f"sif {path} gid 1000", f"sif {path} mode {mode}"])
    sp.run(["debugfs", "-w", "-f", "-", data], cwd=work, env=env, check=True,
           input="\n".join(commands) + "\n", text=True, stdout=sp.DEVNULL)
    # debugfs can return zero after an individual command failed.
    sp.run(["e2fsck", "-fn", data], check=True, env=env)
    for path, (kind, mode, _) in entries.items():
        info = inspect(f"stat {path}")
        if (not re.search(rf"Type:\s+{kind}\s+Mode:\s+{mode}\b", info)
                or not re.search(r"User:\s+1000\s+Group:\s+1000\b", info)):
            raise ValueError(f"Zugriffsprüfung fehlgeschlagen: {path}")
    check = work / "readback.so"
    for source, target, spec in targets:
        (work / source).unlink()
        inspect(f"dump {target} {check.name}")
        if not cores.verified(check, spec):
            raise ValueError(f"Rückleseprüfung fehlgeschlagen: {target}")
        check.unlink()


def compress(parts, arch, dest):
    _, codec, level = FORMATS[arch]
    original = hashlib.sha256()
    with dest.open("xb") as out:
        with sp.Popen([codec, "-T2", level, "-c"], stdin=sp.PIPE, stdout=out) as proc:
            with proc.stdin as stream:
                for path in parts:
                    with path.open("rb") as f:
                        while block := f.read(slots.MIB):
                            original.update(block)
                            stream.write(block)
            if proc.wait():
                raise ValueError("Komprimierung fehlgeschlagen")
        os.fsync(out.fileno())
    restored = hashlib.sha256()
    with sp.Popen([codec, "-dc", dest], stdout=sp.PIPE) as proc:
        with proc.stdout as stream:
            while block := stream.read(slots.MIB):
                restored.update(block)
        if proc.wait() or restored.digest() != original.digest():
            raise ValueError("Das komprimierte Abbild ist beschädigt")


def build(image, folder, output, *, archives_only=False):
    arch = next((a for a, (suffix, _, _) in FORMATS.items()
                 if image.name == f"ZOCKO-OS-{slots.VERSION}-{slots.MODELS[a]}{suffix}"), None)
    if not arch or not output.name.endswith(FORMATS[arch][0]):
        raise ValueError(f"Originaldateinamen für {slots.VERSION} und passende Zielendung verwenden")
    if any(c in output.name for c in "\n\r\\"):
        raise ValueError("Ungültiger Dateiname für die SHA256-Prüfsumme")
    checksum = Path(str(output) + ".sha256")
    if any(os.path.lexists(p) for p in (output, checksum, Path(str(output) + ".sig"))):
        raise FileExistsError("Ziel, Signatur oder Prüfsumme bereits vorhanden")
    with tempfile.TemporaryDirectory(prefix="zocko-") as tmp:
        work = Path(tmp)
        files = archives(folder, arch, work)
        print(f"{len(files)} Kerne geprüft. Prüfe und entpacke {image.name} …", flush=True)
        parts = unpack(image, arch, work)
        with tempfile.TemporaryDirectory(dir=work) as fatcheck:
            populate(parts[1], arch, files, Path(fatcheck))
        if not archives_only:
            print("Installiere Kerne auf der Datenpartition und prüfe alle Dateien …", flush=True)
            preinstall(parts[3], arch, folder, work)
        print("Startdateien und Archive zurückgelesen. Komprimiere …", flush=True)
        with tempfile.TemporaryDirectory(dir=output.parent) as stage:
            packed = Path(stage) / ("private" + FORMATS[arch][0])
            compress(parts, arch, packed)
            line = f"{digest(packed)}  {output.name}\n"
            sums = Path(stage) / "sha256"
            sums.write_text(line, encoding="utf-8")
            # Publish only complete files. Hard links never overwrite an existing target.
            os.link(packed, output)
            try:
                os.link(sums, checksum)
            except OSError:
                output.unlink()
                raise
            print("Fertig. Privates, unsigniertes Abbild. Nicht weitergeben.\n" + line, end="")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path, help="Originalabbild mit benachbarter .sig")
    parser.add_argument("folder", type=Path, help="Verzeichnis mit den 12 ZIP-Dateien")
    parser.add_argument("output", type=Path, help="Neues privates .img.xz oder .img.zst")
    parser.add_argument("--archives-only", action="store_true",
                        help="Nur Reparaturarchive einfügen, erst beim Start entpacken (ohne e2fsprogs)")
    args = parser.parse_args()
    try:
        build(args.image.absolute(), args.folder.absolute(), args.output.absolute(),
              archives_only=args.archives_only)
    except (OSError, ValueError, zipfile.BadZipFile, sp.CalledProcessError) as exc:
        parser.exit(1, f"Abbruch: {exc}\n")


if __name__ == "__main__":
    main()
