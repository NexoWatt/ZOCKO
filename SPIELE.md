# GALAXIO · Spiele und Herkunft

Diese Übersicht gilt für den Softwarestand 0.12.54.

GALAXIO enthält 25 unterschiedliche Spiele. 19 laufen direkt im Launcher. Zwei weitere NES-Module installiert das Game Center offline. Für vier weitere Titel bringt die ARM64-APK die PS1- und PS2-Emulatoren mit. Auch die gehostete Webfassung enthält PS1 und experimentell PS2. Unter Linux kannst du lokale Emulatoren oder den Web-Player verwenden. Die ZIP-Datei für Speicherkarten enthält die zehn einzelnen Konsolenprogramme sowie die zehn CHIP-8-Spiele. Jetstrom, Wolkensaat, Kurvenwind und Bogenbucht sind Teil der App.

## GALAXIO-Spiele

Der Quelltext steht unter https://github.com/NexoWatt/ZOCKO. Für den eigenen Code und die eigenen Grafiken gilt die MIT-Lizenz in LICENSE. Die vier PlayStation-Bilder sind Bildschirmaufnahmen der eigenen Programme im Emulator.

| Titel | Format | Quelle im Projekt |
|---|---|---|
| Jetstrom | App | game.js |
| Leuchtfang | SUPER-CHIP | retro/schip-demo.js |
| Wolkensaat | App | retro/sprung.js |
| Kurvenwind | App | retro/kurvenwind.js |
| Bogenbucht | App | retro/bogenbucht.js |
| Mondkurier | NES | retro/homebrew.py |
| Tiefenlot | NES | retro/homebrew.py |
| Dachfunk | NES | retro/homebrew.py |
| Prismapuls | NES | retro/center_games.py |
| Nebelwacht | NES | retro/center_games.py |
| Lichtspur | Game Boy | retro/gbhome.py |
| Sternwache | PS-X EXE | retro/psxgame.py |
| Schaltwerk | PS-X EXE | retro/psxmaze.py |
| Funkfeuer | PS2 ELF | retro/ps2game.py |
| Blitzlicht | PS2 ELF | retro/ps2ziel.py |

Die PS2-Programme enthalten unveränderte Bibliotheken aus PS2SDK unter der Academic Free License 2.0. Der vollständige Hinweis steht in PS2-LIZENZEN.txt im SD-Paket und im Bereich „Über GALAXIO“ (in der bisherigen Beta „Über ZOCKO“). Die Konsolenprogramme enthalten keine Hersteller-Firmware.

## CHIP-8 Community Archive

Die folgenden Dateien stammen unverändert aus dem [Archiv](https://github.com/JohnEarnest/chip8Archive/tree/761e3ffc63f43e6a849e80714122feff2afca208/roms). Das Archiv gibt sie laut [Projektbeschreibung](https://github.com/JohnEarnest/chip8Archive/blob/761e3ffc63f43e6a849e80714122feff2afca208/Readme.md#licensing) unter [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/) frei. Die Zuordnung der Autorennamen folgt dem Archiv. In retro/archive8.json sind Revision, Dateikennungen und die Tastenbelegung hinterlegt.

| Spiel | Urheber im Archiv | Datei |
|---|---|---|
| Slippery Slope | JohnEarnest | slipperyslope.ch8 |
| Cave Explorer | JohnEarnest | caveexplorer.ch8 |
| Flight Runner | TodPunk | flightrunner.ch8 |
| Piper | Aeris, JordanMecom, LillianWang | piper.ch8 |
| down8 | tinaun | down8.ch8 |
| Danm8ku | buffi | danm8ku.ch8 |
| Glitch Ghost | JackieKircher | glitchGhost.ch8 |
| Mato8 | nortti | mato8.ch8 |
| Ghost Escape | TomRintjema | ghostEscape.ch8 |
| Octo Rancher | SystemLogoff | octorancher.ch8 |

Die CHIP-8-Dateien liegen zur Weiterverwendung im Ordner CHIP-8 auf der Karte. In der App starten sie direkt über Retro. Die Datei SHA256SUMS im Ordner ZOCKO erlaubt einen Abgleich mit den ausgelieferten Dateien.

## Retro Store und externe Spiele

Die zwölf Store-Einträge führen zu offiziellen PC-Ausgaben und Sammlungen. Die Bibliothek verweist außerdem auf Steam und Xbox Cloud. Diese Spiele sind nicht im Paket enthalten. Konten, Käufe und Abonnements verwaltest du beim Anbieter.

Titelbilder stammen aus den jeweiligen Produktkatalogen von Steam und Microsoft. Die Zuordnung erfolgt nach der Produktnummer der Ausgabe. Im Quellcode liegen Links und Kennungen. Privat gebaute Ausgaben können die Bilder für die Offline-Anzeige zwischenspeichern. Die Projektlizenz umfasst diese Bilder, Marken, externen Spiele und deren Inhalte nicht.
