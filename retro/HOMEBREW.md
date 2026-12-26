# Die drei NES-Spiele von ZOCKO

Alle drei Spiele laufen offline. Mit dem Steuerkreuz oder A beginnt die Runde. Die NES-Taste **Start** pausiert das Spiel, setzt es fort oder beginnt nach Sieg und Niederlage eine neue Runde. Die obere Anzeige zählt die zwölf Ziele und die drei verbleibenden Herzen.

| Spiel | Steuerung | Tipp |
|---|---|---|
| Mondkurier | Fliege mit dem Steuerkreuz zu den goldenen Kristallen. Halte A für zusätzlichen Schub. | Die beiden Kometen bewegen sich spiegelbildlich. Bremse vor dem nächsten Kristall, indem du A loslässt. |
| Tiefenlot | Bewege das Boot nach links oder rechts. Drücke über der Truhe einmal A. | Der Greifer fährt selbst zurück. Warte vor dem nächsten Versuch, bis die Qualle vorbeigeschwommen ist. |
| Dachfunk | Laufe nach links oder rechts. Springe mit A über die Drohnen. | Die Akkus erscheinen abwechselnd auf dem Dach und über einer Drohne. Nach dem sechsten Akku steigt das Tempo. |

## Eigene Module erzeugen

Die Grafik, die Schrift, die Toneffekte und der Spielcode sind für ZOCKO entstanden. Die drei Module stehen wie ihr Python-Quellcode unter der [MIT-Lizenz](../LICENSE). Der Generator verwendet ausschließlich die Python-Standardbibliothek. Er benötigt keine heruntergeladenen Spiele, BIOS-Dateien oder Netzwerkverbindungen.

Dieser Befehl erzeugt im Projektverzeichnis unter `dist/nes` drei einzeln spielbare Dateien für einen NES-Emulator. Die Dateinamen entsprechen den Spielnamen in Kleinbuchstaben.

```sh
python3 -B - <<'PY'
from pathlib import Path
from retro.homebrew import games
out = Path("dist/nes")
out.mkdir(parents=True, exist_ok=True)
for game in games():
    path = out / (game["id"] + ".nes")
    path.write_bytes(game["data"])
    print(path, path.stat().st_size)
PY
```

Jede Datei enthält einen 16-Byte-iNES-Header, 16 KiB Programmcode einschließlich Tabellen und Interruptvektoren sowie 8 KiB Grafikdaten. Der Mapper ist NROM-128 (Mapper 0). Das Spiel liest den ersten Controller. Es verwendet weder Batteriepuffer noch zusätzliche Chips.

## Änderungen testen

In [homebrew.py](homebrew.py) legt `graphics()` das Spielfeld und die Sprites an. `engine()` erzeugt die gemeinsame Steuerung und Anzeige. Die Routinen `moon()`, `dive()` und `runner()` beschreiben die jeweilige Spiellogik. Nach Änderungen erzeugt `python3 -B build.py` erneut die gemeinsame Oberfläche für Android und Linux.

Zum Nachspielen in einem Emulator zuerst pro Spiel ein Ziel sammeln. Mit **Start** pausieren und prüfen, dass sich die Objekte nicht weiterbewegen. Die Runde fortsetzen und zwölf Ziele sammeln. Nach der Sieganzeige muss **Start** den Zähler auf null und die Herzen auf drei setzen. In JSNES 3.1.0 wurden alle drei Spiele über Controller-Eingaben bis zum Sieg getestet. Ein Test auf einer physischen NES-Konsole steht aus.
