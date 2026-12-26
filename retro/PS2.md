# Funkfeuer für die PlayStation 2

Fange zwölf blaue Rauten mit deiner Antenne. Nach dem dritten, sechsten und neunten Treffer fallen vier rote Kreuze gleichzeitig. Wechsle dann in die einzige freie Spur. Ein verpasstes Signal oder ein Treffer durch ein rotes Kreuz kostet ein Herz. Du hast drei Herzen und das Tempo steigt nach jedem Signal.

| Taste am ersten PS2-Controller | Aktion |
|---|---|
| Kreuz oder Start | Runde beginnen oder nach Sieg und Niederlage neu starten |
| Steuerkreuz links und rechts | Eine Spur wechseln. Halten bewegt die Antenne über mehrere Spuren. |
| Start im Spiel | Pausieren und fortsetzen |

Öffne `ps2/funkfeuer.elf` aus dem SD-Paket als ELF-Programm in einem PS2-Emulator. Die Belegung für Controller, Tastatur und Touch stellst du im Emulator ein. Das Spiel läuft offline und ohne Ton. Das Paket enthält kein BIOS.

## Datei aus dem Quellprojekt holen

Führe die Befehle im Hauptverzeichnis von ZOCKO aus. Für die mitgelieferte Version genügt Python ab 3.9. Das Skript entpackt die Datei lokal und prüft ihre SHA-256-Prüfsumme.

```sh
python3 retro/ps2game.py --output funkfeuer.elf
```

Der vollständige C-Quelltext steht in `SOURCE` in [ps2game.py](ps2game.py). Grafik, Schrift und Spielablauf sind eigene Entwicklungen. Die ELF bindet drei unveränderte Bibliotheken aus [PS2SDK](https://github.com/ps2dev/ps2sdk) ein. Für den Spielcode gilt die [MIT-Lizenz](../LICENSE). Für libkernel, libpad und libgraph gilt die Academic Free License 2.0. Bei der Weitergabe gehören die MIT-Lizenz und die von `license_text()` ausgegebenen Hinweise samt Lizenztext dazu. Der SD-Export übernimmt das.

## Aus dem C-Code neu bauen

Lade für Linux das Archiv `ps2dev-ubuntu-latest.tar.gz` aus [PS2DEV v2.0.0](https://github.com/ps2dev/ps2dev/releases/tag/v2.0.0) herunter. Die folgenden Befehle prüfen das Archiv, entpacken es und vergleichen den Neubau byteweise mit der mitgelieferten ELF.

```sh
echo 'c8e5dedccf62084d476894e88cd0451b57f1ed288e741eb3c1263010aaffc028  ps2dev-ubuntu-latest.tar.gz' | sha256sum --check - &&
tar -xzf ps2dev-ubuntu-latest.tar.gz &&
PS2DEV="$PWD/ps2dev" python3 retro/ps2game.py --check
```

Nach Änderungen am Spiel erzeugt `PS2DEV="$PWD/ps2dev" python3 retro/ps2game.py --emit` die neuen Werte für `DIGEST` und `PACKED`. Ersetze beide Blöcke in der Python-Datei und wiederhole den Vergleich.

## Teststand

Die entpackte ELF wurde im Browser-Port von Play! 0.77-22-gfcca0c4a ohne externes BIOS getestet. Über die emulierten Tasten gelangen Spurwechsel, Pause, Fortsetzen, ein Sieg mit zwölf Treffern, eine Niederlage und der Neustart. PCSX2, echte Konsolen und die Android-Version wurden für diesen Test nicht verwendet.
