# Blitzlicht für die PlayStation 2

Fotografiere acht Leuchtkäfer in 45 Sekunden. Bring den leuchtenden Körper in den weißen Rahmen und drücke **Kreuz**. Auf dem Bildschirm erscheint nach einem Treffer kurz „OK“. Nach jedem Foto fliegt der nächste Käfer schneller. Ein verfehltes Foto kostet eine zusätzliche Sekunde. Die gelben Felder oben zählen die gelungenen Aufnahmen.

| Taste am ersten PS2-Controller | Aktion |
|---|---|
| Kreuz oder Start | Runde beginnen oder nach Spielende neu starten |
| Steuerkreuz | Den Sucher bewegen, auch diagonal |
| Kreuz | Fotografieren |
| Start im Spiel | Pausieren und fortsetzen |

Starte `ps2/blitzlicht.elf` aus dem SD-Paket im PS2-Emulator. Die Touch-Belegung und die Tasten des Handhelds richtest du dort ein. Das Spiel läuft offline, ohne Ton und ohne Zugriff auf eine echte Kamera.

## Entwicklung

[ps2ziel.py](ps2ziel.py) enthält Spiellogik, Zeichencode und die komprimierte ELF. Der Startcode, die Eingabe, die Grafikausgabe und die Schrift stammen aus [ps2game.py](ps2game.py). Beide Dateien gehören zusammen. Zum Extrahieren im Projektverzeichnis genügt Python ab 3.9.

```sh
python3 retro/ps2ziel.py --output blitzlicht.elf
```

Der Neubau verwendet dieselbe PS2DEV-Version und dieselben freien PS2SDK-Bibliotheken wie [Funkfeuer](PS2.md). Dort stehen auch die Lizenzhinweise und die Prüfsumme der Toolchain. Nach dem Entpacken prüft der folgende Befehl, ob Quelltext und mitgelieferte ELF bytegenau zusammenpassen.

```sh
PS2DEV="$PWD/ps2dev" python3 retro/ps2ziel.py --check
```

Mit `--emit` statt `--check` erzeugst du nach Änderungen neue Werte für `DIGEST` und `PACKED`. Bei der Weitergabe gehören die [MIT-Lizenz](../LICENSE) und der Lizenztext aus `license_text()` dazu.

Die ELF wurde im Browser-Port von Play! 0.77-22-gfcca0c4a ohne externes BIOS getestet. Mit emulierten Controllertasten gelangen Zielen, Auslösen, Pause, Fortsetzen und acht erfolgreiche Fotos. Tests auf PCSX2, echter PS2 und Android stehen aus.
