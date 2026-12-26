# Sternwache für PlayStation 1

Fange zwölf goldene Sterne, bevor die drei Herzen aufgebraucht sind. Jeder verpasste Stern kostet ein Herz. Nach dem vierten und achten Treffer steigt das Tempo. Die Startposition wechselt mit jeder Runde.

| Taste am ersten Controller | Funktion |
|---|---|
| Kreuz (X) oder Start | Runde beginnen oder nach Sieg und Niederlage neu starten |
| Steuerkreuz links und rechts | Raumschiff bewegen |
| Start im laufenden Spiel | Pause einlegen oder weiterspielen |
| Select | Zurück zum Titel |

## Spiel selbst bauen

Der [Generator](psxgame.py) erzeugt das Spiel einschließlich aller Grafiken mit der Python-Standardbibliothek und der [ZOCKO-Schrift](homebrew.py). Quellcode und Spiel stehen unter der [MIT-Lizenz](../LICENSE). Der folgende Befehl erzeugt die Datei aus dem Projektverzeichnis heraus.

```sh
python3 -B - <<'PY'
from pathlib import Path
from retro.psxgame import game
out = Path("dist/psx")
out.mkdir(parents=True, exist_ok=True)
for name, data in game()["files"].items():
    (out / name).write_bytes(data)
PY
```

Öffne `dist/psx/sternwache.exe` im PS1-Emulator über dessen Funktion zum Laden von **PS-X EXE**. Diese Datei enthält MIPS-Maschinencode für die PlayStation und lässt sich unter Windows nicht direkt ausführen. Zum Beenden das Menü des Emulators verwenden.

## Technische Hinweise und Test

Das Spiel läuft ohne Ton und nutzt zwei Bildpuffer mit je 320 × 240 Pixeln. Es liest das digitale Steuerkreuz und die Tasten an Anschluss 1 aus. Spielstände werden nicht gespeichert. Das Spiel enthält weder Firmware noch Daten fremder Spiele.

Getestet mit PCSX-ReARMed im HLE-Modus ohne separate BIOS-Datei (`romdev-core-pcsx-rearmed@0.1.0`). Über Controller-Eingaben wurden beide Bewegungsrichtungen und Bildschirmränder, Pause und Fortsetzen, Verlust aller Herzen, Sieg mit zwölf Treffern, Neustart und Rückkehr zum Titel geprüft. Ein Test auf einer physischen PS1 steht aus.
