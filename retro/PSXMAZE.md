# Schaltwerk für PlayStation 1

Führe den kleinen Roboter durch drei Labyrinthe. In jedem Raum musst du den goldenen Schlüssel einsammeln, bevor du den Ausgang benutzen kannst. Der Ausgang wechselt dann von einem gelben **X** zu einem grünen **Z**.

Tritt auf ein Feld mit **S**, um alle Tore umzuschalten. Geschlossene Tore haben Gitterstäbe, offene Tore erkennst du an den vier farbigen Ecken. Manchmal musst du nach dem Einsammeln des Schlüssels denselben Schalter erneut betreten.

| Taste am ersten Controller | Funktion |
|---|---|
| Kreuz (X) oder Start | Spiel beginnen oder nach dem Sieg neu starten |
| Steuerkreuz | Einen Schritt gehen, zum Weiterlaufen gedrückt halten |
| Viereck | Aktuellen Raum zurücksetzen |
| Start | Pause oder weiterspielen |
| Select | Zurück zum Titel |

## Selbst bauen

Der [Generator](psxmaze.py) verwendet die Python-Standardbibliothek, die ZOCKO-Schrift und den Assembler sowie die Controller-Routine aus [Sternwache](psxgame.py). Spiel und Quellcode stehen unter der [MIT-Lizenz](../LICENSE). Aus dem Projektverzeichnis heraus erzeugt dieser Befehl eine eigenständige PS-X EXE.

```sh
python3 -B - <<'PY'
from pathlib import Path
from retro.psxmaze import game
out = Path("dist/psx")
out.mkdir(parents=True, exist_ok=True)
for name, data in game()["files"].items():
    (out / name).write_bytes(data)
PY
```

Öffne `dist/psx/schaltwerk.exe` in einem PS1-Emulator mit Unterstützung für **PS-X EXE**. Die Datei enthält PlayStation-Maschinencode. Zum Beenden das Menü des Emulators verwenden. Das Spiel hat keinen Ton und speichert keinen Fortschritt.

## Test

Für alle drei Räume wurden kürzeste Wege mit 56, 94 und 96 Schritten ermittelt und in PCSX-ReARMed im HLE-Modus über Controller-Eingaben bis zum Sieg nachgespielt. Geprüft wurden auch Pause, Neustart des Raums und Rückkehr zum Titel. Verwendet wurde `romdev-core-pcsx-rearmed@0.1.0` ohne separate BIOS-Datei. Ein Test auf einer physischen PS1 steht aus.
