#!/usr/bin/env python3
"""Build a signed game for USB or a later download, independent of OS releases."""
import argparse
import base64
import hashlib
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "os/menu"))
import game_package as pkg


def write_exclusive(path, content, mode):
    with os.fdopen(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, mode), "wb") as fd:
        fd.write(content)
        fd.flush()
        os.fsync(fd.fileno())


def keygen(private, public):
    """Keep signing material off the console, outside source and version control."""
    pkg.require(ROOT not in private.resolve().parents and
                not any((p / ".git").exists() for p in private.resolve().parents),
                "Privaten Spieleschlüssel außerhalb der Quellverwaltung aufbewahren.")
    pkg.require(private.resolve() != public.resolve() and
                not any(os.path.lexists(p) for p in (private, public)),
                "Zwei verschiedene, neue Schlüsseldateien angeben.")
    key = subprocess.run(["openssl", "genpkey", "-algorithm", "RSA", "-pkeyopt",
                          "rsa_keygen_bits:3072"], capture_output=True, check=True).stdout
    public_der = subprocess.run(["openssl", "pkey", "-pubout"], input=key,
                                capture_output=True, check=True).stdout
    write_exclusive(private, key, 0o600)
    try:
        write_exclusive(public, public_der, 0o644)
    except BaseException:
        private.unlink()
        raise
    print("Neues Schlüsselpaar für Spiele angelegt. Den privaten Schlüssel offline sichern.")
    print("SHA-256 der öffentlichen PEM-Datei", hashlib.sha256(public_der).hexdigest())


def enumerate_files(source):
    def descend(directory):
        for file in sorted(directory.iterdir()):
            name = file.relative_to(source).as_posix()
            pkg.portable(name)
            info = file.lstat()
            if stat.S_ISDIR(info.st_mode):
                pkg.require(file.name != ".git", "Nur einen fertigen Spieleexport verpacken.")
                yield from descend(file)
            else:
                pkg.require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1,
                            "Nur reguläre Dateien ohne Verknüpfungen verpacken.")
                yield file, name, info
    yield from descend(source)


def build_payload(args, source, stream):
    executable = set(args.executable)
    if args.runtime != "zge1":
        executable.add(args.entry)
    else:
        pkg.require(not executable, "ZGE 1 enthält ausschließlich Spieldaten.")
    files, total = [], 0
    with zipfile.ZipFile(stream, "w", allowZip64=True) as archive:
        for path, name, info in enumerate_files(source):
            total += info.st_size
            pkg.require(len(files) < pkg.MAX_FILES and total <= pkg.MAX_SIZE,
                        "Zu viele Dateien oder Spiel zu groß.")
            is_exec = name in executable or bool(info.st_mode & stat.S_IXUSR)
            member = zipfile.ZipInfo(name)
            member.create_system = 3
            member.file_size = info.st_size
            member.external_attr = (stat.S_IFREG | (0o700 if is_exec else 0o600)) << 16
            member.compress_type = zipfile.ZIP_DEFLATED
            digest = hashlib.sha256()
            with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW), "rb") as src:
                pkg.require(os.path.samestat(info, os.fstat(src.fileno())))
                head = src.read(8192)
                pkg.require(b"PRIVATE KEY-----" not in head, "Privater Schlüssel im Spieleexport.")
                if name == args.entry:
                    pkg.check_entry(head, vars(args))
                src.seek(0)
                with archive.open(member, "w", force_zip64=True) as dst:
                    while data := src.read(pkg.BLOCK):
                        digest.update(data)
                        dst.write(data)
                pkg.require(info.st_size == src.tell() and info.st_ctime_ns == os.fstat(src.fileno()).st_ctime_ns,
                            "Eine Quelldatei wurde beim Packen geändert.")
            files.append(dict(path=name, size=info.st_size, executable=is_exec, sha256=digest.hexdigest()))
    pkg.require(executable <= {f["path"] for f in files}, "Ausführbare Datei fehlt im Export.")
    size = stream.tell()
    stream.seek(0)
    digest = hashlib.file_digest(stream, "sha256").hexdigest()
    return dict(id=args.id, name=args.name, version=args.version, arch=args.arch, access=args.access,
                runtime=args.runtime, entry=args.entry, channel=args.channel, size=total,
                files=files, payload_size=size, payload_sha256=digest)


def pack(args):
    source = args.source.resolve(strict=True)
    pkg.require(source.is_dir() and not args.source.is_symlink() and source not in args.out.resolve().parents
                and source not in args.private.resolve().parents,
                "Spielordner, Spieleschlüssel und Ausgabedatei müssen getrennt sein.")
    pkg.require(args.out.suffix == ".zgame" and not os.path.lexists(args.out),
                "Neue Ausgabedatei mit der Endung .zgame wählen.")
    keyinfo = args.private.lstat()
    pkg.require(stat.S_ISREG(keyinfo.st_mode) and keyinfo.st_uid == os.geteuid()
                and keyinfo.st_nlink == 1 and not (keyinfo.st_mode & 0o077),
                "Privaten Spieleschlüssel als eigene Datei mit Modus 0600 sichern.")
    with tempfile.TemporaryFile(dir=args.out.parent) as stream:
        m = build_payload(args, source, stream)
        if args.cover:
            pkg.require(args.cover.is_file() and not args.cover.is_symlink() and args.cover.stat().st_size <= 400000,
                        "WebP-Titelbild bis 400000 Byte wählen.")
            with args.cover.open("rb") as image:
                m["cover"] = base64.b64encode(image.read(400001)).decode("ascii")
        pkg.validate(m)
        data = pkg.canonical(m)
        pkg.require(len(data) <= pkg.MAX_JSON, "Manifest zu groß.")
        signature = subprocess.run(["openssl", "dgst", "-sha256", "-sign", str(args.private)],
                                   input=pkg.DOMAIN + data, capture_output=True, check=True).stdout
        pkg.require(len(signature) in (384, 512), "RSA-Spieleschlüssel mit 3072 oder 4096 Bit verwenden.")
        prefix = pkg.HEADER.pack(pkg.MAGIC, len(data), len(signature))
        stream.seek(0)
        file = args.out.open("xb")
        try:
            with file:
                file.write(prefix + data + signature)
                shutil.copyfileobj(stream, file, pkg.BLOCK)
                file.flush()
                os.fsync(file.fileno())
        except BaseException:
            args.out.unlink()
            raise
    print("Spielpaket erstellt", args.out)
    print(m["name"], m["version"], m["arch"], m["access"], m["channel"], len(m["files"]), "Dateien")


def verify(args):
    with args.package.open("rb") as stream, tempfile.TemporaryDirectory() as work:
        m, _ = pkg.read_header(stream, args.public)
        pkg.extract(stream, m, Path(work), lambda: None, lambda _: None)
        pkg.require(pkg.verify_tree(Path(work), m), "Installierte Dateien weichen vom Paket ab.")
    print("Signatur und alle Dateien geprüft.", m["name"], m["version"], m["arch"],
          m["access"], m["channel"], len(m["files"]), "Dateien")


def main():
    parser = argparse.ArgumentParser(description="Spielpakete für GALAXIO OS vorbereiten und prüfen.")
    actions = parser.add_subparsers(dest="action", required=True, title="Befehle")
    key = actions.add_parser("keygen", help="Separates RSA-Schlüsselpaar für Spiele erstellen.")
    key.add_argument("--private", required=True, type=Path, help="Neue private PEM-Datei außerhalb des Projekts.")
    key.add_argument("--public", required=True, type=Path, help="Neue öffentliche PEM-Datei für GALAXIO OS.")
    packer = actions.add_parser("pack", help="Einen fertigen Spieleexport signieren und verpacken.")
    packer.add_argument("--source", required=True, type=Path, help="Quellordner des Spiels.")
    packer.add_argument("--id", required=True, help="Dauerhafte Spiel-ID aus Kleinbuchstaben, Zahlen, - und _.")
    packer.add_argument("--name", required=True, help="Anzeigename des Spiels.")
    packer.add_argument("--version", required=True, help="Drei Versionszahlen, zum Beispiel 1.0.0.")
    packer.add_argument("--arch", required=True, choices=tuple(pkg.MACHINES), help="Architektur der Konsole.")
    packer.add_argument("--access", required=True, choices=pkg.ACCESS, help="Kostenlos oder Premium.")
    packer.add_argument("--channel", choices=("dev", "release"), default="dev", help="Standard ist dev.")
    packer.add_argument("--runtime", required=True, choices=pkg.RUNTIMES, help="Startverfahren.")
    packer.add_argument("--entry", required=True, help="Relativer Pfad der Startdatei, bei zge1 die .pck-Datei.")
    packer.add_argument("--executable", action="append", default=[], help="Weitere ausführbare Datei. Mehrfach möglich.")
    packer.add_argument("--cover", type=Path, help="Optionales WebP-Titelbild im signierten Paketkopf.")
    packer.add_argument("--private", required=True, type=Path, help="Privater Spieleschlüssel.")
    packer.add_argument("--out", required=True, type=Path, help="Neue .zgame-Datei außerhalb des Quellordners.")
    checker = actions.add_parser("verify", help="Signatur, Inhalt und entpackte Dateien vollständig prüfen.")
    checker.add_argument("--public", required=True, type=Path, help="Vertrauenswürdiger öffentlicher Spieleschlüssel.")
    checker.add_argument("package", type=Path, help="Zu prüfende .zgame-Datei.")
    args = parser.parse_args()
    try:
        if args.action == "keygen":
            keygen(args.private, args.public)
        elif args.action == "pack":
            pack(args)
        else:
            verify(args)
    except subprocess.CalledProcessError:
        parser.error("OpenSSL fehlgeschlagen. Spieleschlüssel und Installation prüfen.")
    except (ValueError, OSError, RuntimeError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
