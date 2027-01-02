#!/usr/bin/env python3
"""Prepare a mounted development stick. Never format, mount or execute a game."""
import argparse
from contextlib import ExitStack
from dataclasses import dataclass
import fcntl
import hashlib
import os
from pathlib import Path
import secrets
import stat
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "os/menu"))
import game_package as pkg


DIR = os.O_DIRECTORY | os.O_RDONLY | os.O_NOFOLLOW
READ = os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW
SYSTEM = {"efi", "bootmgr", "syslinux.cfg", "cmdline.txt", "kernel_2712.img",
          "start4.elf", "config.txt", "vmlinuz", "initramfs"}


def folder(stack, path):
    path = Path(path)
    pkg.require(".." not in path.parts, "Übergeordnete Pfade sind nicht zulässig.")
    path = path.absolute()
    pkg.require(path != Path("/") and path != Path.home(), "Separaten Spielestick wählen.")
    fd = os.open("/", DIR)
    stack.callback(os.close, fd)
    for part in path.parts[1:]:
        fd = os.open(part, DIR, dir_fd=fd)
        stack.callback(os.close, fd)
    return fd


def library(stack, stick):
    fd = folder(stack, stick)
    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    with os.scandir(fd) as entries:
        for i, ent in enumerate(entries):
            name = ent.name.casefold()
            pkg.require(i < 4096 and name not in SYSTEM and not name.endswith((".ota.zip", ".ota.zip.sig")),
                        "Spielestick ohne Startsystem, Update-Dateien oder überfüllten Hauptordner wählen.")
    device = os.fstat(fd).st_dev
    for part in ("ROMs", "ZOCKO-Spiele"):
        try:
            os.mkdir(part, mode=0o700, dir_fd=fd)
            os.fsync(fd)
        except FileExistsError:
            pass
        fd = os.open(part, DIR, dir_fd=fd)
        stack.callback(os.close, fd)
        pkg.require(os.fstat(fd).st_dev == device, "Verschachtelter Datenträger im Ziel.")
    return fd


def identity(info):
    return info.st_dev, info.st_ino, info.st_size, info.st_ctime_ns, info.st_mtime_ns


def current(fd, name):
    try:
        return identity(os.stat(name, dir_fd=fd, follow_symlinks=False))
    except FileNotFoundError:
        return None


@dataclass(frozen=True)
class Game:
    path: str
    key: tuple
    version: tuple
    receipt: str
    header_bytes: int
    identity: tuple

    @property
    def title(self):
        return f"{self.key[0]} · {self.key[1]} · {'.'.join(map(str, self.version))}"


def inspect(stream, name, public):
    before = os.fstat(stream.fileno())
    pkg.require(stat.S_ISREG(before.st_mode) and before.st_nlink == 1, "Reguläre Paketdatei erforderlich.")
    m, receipt = pkg.read_header(stream, public)
    pkg.require(m["channel"] == "dev", "Dieses Werkzeug akzeptiert ausschließlich Entwicklerpakete.")
    pkg.require(before.st_size == len(receipt) + m["payload_size"], "Unvollständige Spieldatei.")
    h = hashlib.sha256()
    remaining = m["payload_size"]
    while remaining:
        block = stream.read(min(pkg.BLOCK, remaining))
        pkg.require(block, "Unvollständige Spieldatei.")
        h.update(block)
        remaining -= len(block)
    pkg.require(h.hexdigest() == m["payload_sha256"] and identity(before) == identity(os.fstat(stream.fileno())),
                "Beschädigtes oder während der Prüfung gewechseltes Spielpaket.")
    return Game(name, (m["id"], m["arch"]), tuple(map(int, m["version"].split("."))),
                hashlib.sha256(receipt).hexdigest(), len(receipt), identity(before))


def incoming(stack, args):
    pkg.require(1 <= len(args.games) <= 128, "1 bis 128 Entwicklerpakete auswählen.")
    games = {}
    seen = {}
    for path in args.games:
        pkg.require(path.suffix.lower() == ".zgame" and path.absolute() == path.resolve(strict=True),
                    "Nur direkte Pfade zu .zgame-Dateien auswählen.")
        pkg.require(stat.S_ISREG(path.lstat().st_mode), "Reguläre Paketdatei auswählen.")
        stream = stack.enter_context(os.fdopen(os.open(path, READ), "rb"))
        game = inspect(stream, str(path), args.public)
        pkg.require(seen.setdefault((game.key, game.version), game.receipt) == game.receipt,
                    "Unterschiedliche Dateien mit gleichem Spiel und Versionsstand.")
        if game.key not in games or games[game.key][0].version < game.version:
            games[game.key] = (game, stream)
    return games


def installed(fd, public):
    result = {}
    count = 0
    with os.scandir(fd) as entries:
        for i, ent in enumerate(entries):
            pkg.require(i < 4096, "Zu viele Dateien im Spieleordner.")
            count += 1
            if not ent.name.lower().endswith(".zgame"):
                continue
            pkg.require(ent.is_file(follow_symlinks=False), "Unzulässige Datei im Zielordner.")
            with os.fdopen(os.open(ent.name, READ, dir_fd=fd), "rb") as stream:
                pkg.require(os.fstat(stream.fileno()).st_dev == os.fstat(fd).st_dev, "Fremder Datenträger.")
                game = inspect(stream, ent.name, public)
            pkg.require(game.key not in result, "Mehrere Versionen desselben Spiels auf dem Stick. Bestand prüfen.")
            result[game.key] = game
            pkg.require(len(result) <= 128, "Zu viele Spielpakete auf dem Stick.")
    return result, count


def cleanup(fd, name, original):
    actual = current(fd, name)
    if actual and actual[:2] == original[:2]:
        os.unlink(name, dir_fd=fd)


def stage(stack, fd, game, stream, public):
    name = ".zocko-" + secrets.token_hex(16) + ".partial"
    handle = os.open(name, os.O_CREAT | os.O_EXCL | os.O_RDWR | os.O_NOFOLLOW, 0o600, dir_fd=fd)
    with os.fdopen(handle, "w+b") as output:
        stack.callback(cleanup, fd, name, identity(os.fstat(handle)))
        stream.seek(0)
        remaining = game.identity[2]
        while remaining:
            block = stream.read(min(pkg.BLOCK, remaining))
            pkg.require(block, "Quellpaket während des Kopierens entfernt.")
            output.write(block)
            remaining -= len(block)
        output.flush()
        os.fsync(handle)
        output.seek(0)
        copied = inspect(output, name, public)
        pkg.require(copied.receipt == game.receipt and identity(os.fstat(stream.fileno())) == game.identity,
                    "Quelldatei oder Ziel während des Kopierens geändert.")
    return copied


def write(args):
    with ExitStack() as stack:
        games = incoming(stack, args)
        fd = library(stack, args.stick)
        existing, count = installed(fd, args.public)
        final = {**existing, **{key: pair[0] for key, pair in games.items()}}
        pkg.require(len(final) <= 128 and count + len(games.keys() - existing.keys()) <= 4096,
                    "Zu viele Dateien für die Spieleübersicht von GALAXIO OS.")
        pkg.require(sum(game.header_bytes for game in final.values()) <= 16 * 1024**2,
                    "Über 16 MiB Paketinformationen. Weitere Spiele auf einen zweiten Stick verteilen.")
        space = os.fstatvfs(fd)
        pkg.require(sum(game.identity[2] for game, _ in games.values()) <= space.f_bavail * space.f_frsize,
                    "Zu wenig freier Speicher für alle neuen Spielpakete.")
        plan = []
        for key, (game, stream) in games.items():
            previous = existing.get(key)
            pkg.require(not previous or game.version > previous.version,
                        f"{game.title} · Nur eine höhere Version kann installiert werden.")
            name = previous.path if previous else f"{key[0]}-{key[1]}.zgame"
            before = previous.identity if previous else None
            pkg.require(current(fd, name) == before, "Ziel ist bereits belegt oder wurde ausgetauscht.")
            plan.append((game, stream, name, before))
        # Verify the complete batch first. Publication is atomic per file.
        pending = []
        for game, stream, name, before in plan:
            print("Kopiere und prüfe", game.title, flush=True)
            pending.append((stage(stack, fd, game, stream, args.public), name, before))
        for copied, name, before in pending:
            pkg.require(current(fd, name) == before and current(fd, copied.path) == copied.identity,
                        "Ziel während des Kopierens geändert.")
            os.replace(copied.path, name, src_dir_fd=fd, dst_dir_fd=fd)
            os.fsync(fd)
            print("Gespeichert", copied.title, flush=True)
        print("Fertig. Stick vor dem Abziehen sicher auswerfen.")


def main():
    parser = argparse.ArgumentParser(description="Bereits eingebundenen USB-Spielestick für Entwicklertests bestücken.")
    parser.add_argument("--public", type=Path, required=True, help="Öffentlicher Spieleschlüssel des Herausgebers.")
    parser.add_argument("--stick", type=Path, required=True, help="Bestehender Einhängeordner des Spielesticks.")
    parser.add_argument("games", type=Path, nargs="+", help="Eine oder mehrere signierte .zgame-Dateien im Kanal dev.")
    try:
        write(parser.parse_args())
    except (OSError, ValueError, RuntimeError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
