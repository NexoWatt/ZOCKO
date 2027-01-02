"""Generate a portable SD card ZIP from the catalog and original ZOCKO games."""

import argparse
import base64
import hashlib
import json
from pathlib import Path
import re
import sys
import tempfile
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from retro.gbhome import game
from retro.center_games import games as center_games
from retro.homebrew import games
from retro.psxgame import game as psx
from retro.psxmaze import game as maze
from retro.ps2ziel import game as ziel
from retro.ps2game import game as ps2, license_text

ARCHIVE = 'ZOCKO-SD-0.12.55.zip'



def programs():
    return (("psx", psx(), "sternwache.exe", b"PS-X EXE"),
            ("psx", maze(), "schaltwerk.exe", b"PS-X EXE"),
            ("ps2", ps2(), "funkfeuer.elf", b"\x7fELF\x01\x01"),
            ("ps2", ziel(), "blitzlicht.elf", b"\x7fELF\x01\x01"))


def ps2_notice():
    return license_text().replace("Funkfeuer (PS2)", "Funkfeuer, Blitzlicht (PS2)").replace(
        "retro/ps2game.py", "retro/ps2game.py\nSource: https://github.com/NexoWatt/ZOCKO/blob/main/retro/ps2ziel.py")


def community():
    meta = json.loads((ROOT / "retro/archive8.json").read_text(encoding="utf-8"))
    if meta["license"] != "CC0-1.0" or len(meta["games"]) != 10:
        raise ValueError("Prüfe die Freigabe und Auswahl der CHIP-8-Programme.")
    files = set()
    for title in meta["games"]:
        key = title["id"]
        raw = base64.b64decode(title["data"], validate=True)
        blob = b"blob %d\0" % len(raw) + raw
        if (not re.fullmatch(r"[a-zA-Z0-9_-]+", key) or key in files
                or not 1 <= len(raw) <= 3584
                or hashlib.sha1(blob, usedforsecurity=False).hexdigest() != title["sourceBlob"]):
            raise ValueError("Ungültige CHIP-8-Datei.")
        files.add(key)
        yield title, raw


def guide(systems):
    intro = """GALAXIO OS 0.12.55  •  Deine Spiele auf der SD-Karte

Gleich losspielen
Drei NES-Spiele, ein Game-Boy-Spiel und zehn CHIP-8-Spiele kannst du direkt
in GALAXIO OS spielen. Für eigene Spiele werden .nes, .gb, .gbc, .gba, .sms,
.gg, .sg, .ch8 und .sc8 erkannt.
Die ARM64-APK enthält auch PS1-, PS2- und N64-Emulatoren. Die vier
PlayStation-Titel des Starterpakets kannst du dort direkt auswählen.
Unter Linux benötigen sie einen passenden externen Emulator.
Zum Spielen genügt auch ein Ordner im internen Speicher deines Handys.

Eigene Spiele hinzufügen
1. Entpacke die ZIP-Datei. Kopiere den Ordner ZOCKO auf die SD-Karte.
   Hast du schon einen Ordner ZOCKO? Behalte deine bisherigen Spiele und
   füge nur die fehlenden Ordner und Dateien hinzu.
2. Öffne ZOCKO/ROMs. Kopiere jedes Spiel in den Ordner seiner Konsole.
   In der Liste unten stehen die Ordnernamen und passenden Dateiendungen.
3. Öffne in GALAXIO OS unter Android oder Linux Retro → SD-Karte → Ordner wählen.
   Wähle auf der Karte den Ordner ZOCKO/ROMs mit allen Konsolenordnern.
   Bestätige den Zugriff. Lass die Karte beim Spielen im Gerät.
4. Fehlt ein neues Spiel? Nutze unter SD-Karte den Knopf „Neu suchen“, um die Liste
   neu einzulesen. Prüfe auch den Ordnernamen und die Dateiendung.

Unter Linux nutzt die Ordnerwahl Zenity oder KDialog. Alternativ
kannst du den Ordner ZOCKO in deinen persönlichen Ordner
kopieren. Lade danach in der App unter System die Bibliothek neu.

Beispiele für Android und Linux
NES             ZOCKO/ROMs/nes/Mein Spiel.nes
Game Boy        ZOCKO/ROMs/gb/Mein Spiel.gb
Game Boy Color  ZOCKO/ROMs/gbc/Mein Spiel.gbc
Game Boy Advance ZOCKO/ROMs/gba/Mein Spiel.gba
Master System   ZOCKO/ROMs/sms/Mein Spiel.sms
Game Gear       ZOCKO/ROMs/gamegear/Mein Spiel.gg
SG-1000         ZOCKO/ROMs/sg1000/Mein Spiel.sg
CHIP-8          ZOCKO/ROMs/chip8/Mein Spiel.ch8
SUPER-CHIP      ZOCKO/ROMs/schip/Mein Spiel.sc8

Weitere Beispiele für Android ARM64 und Linux
PlayStation 1   ZOCKO/ROMs/psx/Mein Spiel.chd
PlayStation 2   ZOCKO/ROMs/ps2/Mein Spiel.iso
Nintendo 64     ZOCKO/ROMs/n64/Mein Spiel.z64

Für Android verwende bei mehreren CD-Spuren eine einzelne CHD-Datei.
Unter Linux kann eine Disc aus mehreren Dateien bestehen. Bei einem PS1-Spiel mit
.cue und .bin kopierst du die .cue und alle zugehörigen .bin-Dateien
zusammen in den Ordner psx. Starte die .cue. Behalte die Dateinamen und
Unterordner bei. Bei mehreren Discs kopierst du auch alle Dateien, auf
die eine vorhandene .m3u-Liste verweist. Falls der Emulator nur die eine
ausgewählte Datei lesen kann, öffne den Spielordner direkt im Emulator.

Die zehn mitgelieferten Spiele auf dieser Karte
Mondkurier   Fliege mit dem Steuerkreuz zu den Kristallen. Halte A für
             mehr Schub und weiche den roten Kometen aus.
Tiefenlot    Steuere das Boot nach links oder rechts. Drücke über einer
             Truhe A, wenn die Qualle den Weg freigibt.
Dachfunk     Laufe nach links oder rechts. Springe mit A über die Drohnen
             und sammle die hoch schwebenden Akkus.

Bei diesen drei NES-Spielen sammelst du je zwölf Ziele. Start pausiert
und setzt die Runde fort. Nach Spielende beginnt mit Start eine neue Runde.

Prismapuls   Lenke die Plattform mit links und rechts. A startet den Ball.
Nebelwacht   Bewege dich mit links und rechts. Schieße mit A.

Lichtspur    Betritt jedes Feld genau einmal. Das Steuerkreuz bewegt dich.
             B nimmt einen Zug zurück. A startet das Rätsel neu.
             Mit Start geht es nach dem Ziel zum nächsten Rätsel.

Lichtspur braucht einen Game-Boy-Emulator, der ohne BIOS startet.
Der eingebaute Emulator von GALAXIO OS kann das bereits.

Sternwache   Steuere dein Schiff nach links oder rechts und fange zwölf
             Sterne. Kreuz oder Start beginnt die Runde. Start pausiert.
             Die Datei psx/sternwache.exe ist ein PS1-Programm. Lade sie
             als PS-X EXE im PS1-Emulator, z. B. PCSX-ReARMed.
Funkfeuer    Lade ps2/funkfeuer.elf als PS2-Programm in einem passenden
             Emulator wie PCSX2. Hinweise zur Steuerung stehen
             unten. Die Kompatibilität hängt vom Gerät und Emulator ab.

Schaltwerk   Lade psx/schaltwerk.exe im PS1-Emulator. Sammle die Schlüssel
             und aktiviere die Schalter. Viereck setzt den Raum zurück.
Blitzlicht   Lade ps2/blitzlicht.elf im PS2-Emulator. Fotografiere in 45
             Sekunden acht Leuchtkäfer. Steuerkreuz zielt, Kreuz löst aus.

Die vier Konsolenprogramme sind für den jeweiligen Emulator bestimmt.
Auf Android öffnet Start + Select das Pausenmenü. Die Bildschirmtasten
können während des Spiels ausgeblendet werden.

Was brauche ich für andere Spiele?
Nutze nur eigene oder zur Nutzung freigegebene Spieldateien. Für die
meisten Systeme brauchst du einen passenden externen Emulator. Manche
benötigen zusätzlich ein eigenes BIOS, also Systemsoftware der Konsole.
Das Paket enthält weder BIOS-Dateien noch kommerzielle Spiele.

Die Liste zeigt, welche Dateiendungen GALAXIO OS erkennt. Ob ein Spiel läuft,
hängt vom Emulator, dem Dateiformat und deinem Gerät ab. Umbenennen
ändert das Dateiformat nicht. Bei Arcade-Spielen bleibt das Archiv in
der Regel gepackt.
"""
    rows = [intro, ps2()["description"], "", f"Die {len(systems)} Ordner in ZOCKO/ROMs", "",
            f"{'Ordner':<14} {'System':<22} Dateiendungen"]
    group = None
    for system in systems:
        if group != system["group"]:
            group = system["group"]
            rows.extend(["", group])
        endings = "  ".join("." + ext for ext in system["ext"])
        rows.append(f'{system["id"]:<14} {system["name"]:<22} {endings}')
    return ("\n".join(rows) + "\n").replace("\n", "\r\n").encode("utf-8")


def center_modules():
    items = list(center_games())
    if (len(items) != 2 or {row[0] for row in items} != {"prismapuls","nebelwacht"}
            or len({hashlib.sha256(row[3]).digest() for row in items}) != len(items)):
        raise ValueError("Unbekanntes Modul im Game Center")
    for key, name, description, data in items:
        if not (data.startswith(b"NES\x1a") and len(data) <= 4 << 20 and name and description):
            raise ValueError(f"Ungültiges NES-Modul {key}")
    return items


def build(dist):
    systems = json.loads((ROOT / "linux/catalog.json").read_text(encoding="utf-8"))["systems"]
    ids = [s["id"] for s in systems]
    if (len(ids) != len(set(ids)) or not {"nes", "gb", "psx", "ps2"} <= set(ids)
            or not all(re.fullmatch(r"[a-z0-9_-]+", key) for key in ids)):
        raise ValueError("Ungültige oder doppelte Ordnerkennung im Katalog.")

    # Only the named games from this project and the CC0 archive, never a user's ROM folder.
    entries = {f"ZOCKO/ROMs/{key}/": b"" for key in ids}
    entries["ZOCKO/START.txt"] = guide(systems)
    entries["ZOCKO/LICENSE"] = (ROOT / "LICENSE").read_bytes()
    for system, titles in (("nes", games()), ("gb", [game()])):
        expected = {"mondkurier", "tiefenlot", "dachfunk"} if system == "nes" else {"lichtspur"}
        if len(titles) != len(expected) or {t["id"] for t in titles} != expected:
            raise ValueError(f"Unerwartete Spiele für {system}.")
        for title in titles:
            entries[f'ZOCKO/ROMs/{system}/{title["id"]}.{system}'] = title["data"]

    for slug, _, _, data in center_modules():
        entries[f"ZOCKO/ROMs/nes/{slug}.nes"] = data
    for title, raw in community():
        entries[f'ZOCKO/ROMs/chip8/{title["id"]}.ch8'] = raw
    for system, title, filename, magic in programs():
        files = title["files"]
        if set(files) != {filename} or not files[filename].startswith(magic):
            raise ValueError(f"Unerwartetes Konsolenprogramm für {system}.")
        entries[f"ZOCKO/ROMs/{system}/{filename}"] = files[filename]

    entries["ZOCKO/PS2-LIZENZEN.txt"] = ps2_notice().encode("utf-8")
    entries["ZOCKO/SPIELE.md"] = (ROOT / "SPIELE.md").read_bytes()
    entries["ZOCKO/SHA256SUMS"] = "".join(
        f"{hashlib.sha256(data).hexdigest()}  {name[6:]}\n"
        for name, data in entries.items() if not name.endswith("/")
    ).encode("ascii")
    dist.mkdir(exist_ok=True, parents=True)
    target = dist / ARCHIVE
    with tempfile.TemporaryDirectory(dir=dist) as work:
        archive = Path(work) / target.name
        with ZipFile(archive, "w") as z:
            for name, data in entries.items():
                # Explicit directory records preserve empty console folders.
                # Fixed ZIP metadata keeps the archive reproducible.
                info = ZipInfo(name)
                info.create_system = 0
                info.external_attr = 0x10 if info.is_dir() else 0x20
                if not info.is_dir():
                    info.compress_type = ZIP_DEFLATED
                z.writestr(info, data)
        with ZipFile(archive) as z:
            if z.namelist() != list(entries) or any(z.read(k) != v for k, v in entries.items()):
                raise ValueError("SD-Paket konnte nicht vollständig geprüft werden.")
        archive.replace(target)
    return target


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Starterpaket für GALAXIO OS auf einer SD-Karte erstellen.")
    parser.add_argument("dist", type=Path, help="Ausgabeordner")
    print(build(parser.parse_args().dist))
