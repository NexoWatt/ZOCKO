<p align="center"><img src="design/ZOCKO.png" alt="ZOCKO" width="216"></p>

# ZOCKO

**Spiele-Launcher für Android und Linux** · Version 0.2.0 · Testversion · [MIT-Lizenz](LICENSE)

Starte **fünf eigene Spiele offline**, nutze dein Handheld für Remote Play oder ergänze deine Bibliothek über eine SD-Karte. ZOCKO ist ein Launcher für ein vorhandenes Android oder einen Linux-Desktop. Die Bibliothek und die Tastenbelegung bleiben auf dem jeweiligen Gerät.

| Bereich | Was du dort findest |
|---|---|
| Start | Jetstrom und fünf Plätze für deinen Schnellstart |
| Bibliothek | Eigene Spiele, Favoriten, Verlauf, Apps und Dienste |
| Retro | Mondkurier, Tiefenlot, Dachfunk und Lichtspur, Dateiimport, SD-Karte und 54 Systemprofile |
| Cloud | Xbox Cloud Gaming, Amazon Luna, GeForce NOW, Boosteroid, Shadow PC und Antstream Arcade |
| Remote | Xbox Remote Play, PS4 / PS5, Steam Link bzw. Steam und Moonlight |
| System | Controller testen, Tasten belegen, Geräteinformationen und Hilfe |

## Gleich spielen

Öffne **Retro → Spiele** und wähle eine der vier Kacheln. Mondkurier, Tiefenlot und Dachfunk sind [eigene NES-Spiele](retro/HOMEBREW.md). Im Game-Boy-Rätsel Lichtspur betrittst du jedes Feld genau einmal. B nimmt einen Zug zurück, A startet das Rätsel neu und Start öffnet das nächste der acht Rätsel. Die Module werden aus Python-Quellcode erzeugt. Die beiden Emulatoren sind im Paket enthalten. Der Jetstrom-Flug auf der Startseite läuft direkt in der Oberfläche.

Touch, Tastatur und Controller lassen sich kombinieren. Das Bildschirm-Steuerkreuz reagiert auch auf Ziehen und Diagonalen. Ein Druck auf L öffnet die Emulatorpause. Auf der Tastatur entsprechen Z/X den Spieltasten A/B, Enter ist Start, die Leertaste Select und Esc die Pause. NES bietet pro Spiel einen lokalen Speicherplatz über **Pause → Speichern / Laden** und optionalen Ton. Der eingebaute Game-Boy-Emulator läuft vorerst ohne Ton und ohne Spielstandspeicher. Für Handhelds gibt es **System → Controller testen** und **System → Tasten belegen**. Ändere Tasten in externen Apps jeweils dort.

## Eigene Spiele und SD-Karte

1. Über **Retro → Spiel hinzufügen → NES / Game Boy** legst du eine lokale Kopie einer eigenen kompatiblen Datei an. Unterstützt werden unkomprimierte .nes- und .gb-Dateien bis 4 MiB, unter anderem Game-Boy-Module mit ROM, MBC1 oder MBC3. Die Größe allein sichert keine Kompatibilität. Für andere Module kannst du externe Emulatoren nutzen.
2. Erzeuge optional mit `make sd` das SD-Starterpaket. Entpacke es auf der Karte, behalte vorhandene Dateien und wähle in ZOCKO **Retro → SD-Karte → Ordner wählen**. Wähle genau `ZOCKO/ROMs` mit seinen Unterordnern. Über **Neu suchen** liest ZOCKO die Karte wieder ein. **Trennen** entfernt die Verknüpfung. Die Spiele auf der Karte bleiben erhalten.
3. Der [Katalog](linux/catalog.json) beschreibt Dateiendungen und Emulatoren für 54 Systeme, darunter auch Heimcomputer und Arcade. Nur NES und der klassische Game Boy sind direkt integriert. Alle anderen Einträge sind Profile für installierte Emulatoren oder RetroArch mit dem passenden Core. Einzelne Titel erfordern zusätzlich ein eigenes BIOS. Nutze nur Spiele und Firmware, für die du die erforderlichen Rechte hast.

| System | SD-Unterordner | Beispiele für Emulatoren |
|---|---|---|
| PS1 / PSX | `psx` | DuckStation oder RetroArch mit passendem Core |
| PS2 | `ps2` | Play! unter Android, PCSX2 unter Linux |
| Nintendo 64 | `n64` | M64Plus FZ unter Android oder RetroArch mit Mupen64Plus-Next |
| Nintendo DS | `nds` | melonDS |
| PSP | `psp` | PPSSPP |
| GameCube, Wii | `gc`, `wii` | Dolphin |

Android verwendet die Systemauswahl für Dateien oder einen Spieleordner. Die SD-Suche ist auf 2.000 Treffer und vier Ebenen innerhalb jedes Systems begrenzt. Einige Dateianbieter erlauben keine dauerhafte Freigabe. Nicht jeder Emulator nimmt einzelne Dateien per Android-Link entgegen. Öffne in diesem Fall den Spieleordner im Emulator, insbesondere bei Discs mit mehreren Dateien. Unter Linux findest du Details zur [Ordnerwahl, lokalen Ablage und Core-Suche](linux/RETRO.md). Das reine HTML öffnet lokale NES- und Game-Boy-Dateien, die native SD-Suche und externe Programme brauchen die jeweilige App.

## Streaming einrichten

ZOCKO startet Clients oder öffnet den externen Browser. Melde dich ausschließlich beim jeweiligen Dienst an. Verfügbarkeit, Preise, Spielekataloge, Touch-Overlay und Controller hängen vom Anbieter, der Region und dem Gerät ab.

- **Xbox** · Unter [Remote Play](https://www.xbox.com/remoteplay) verwendest du die eigene Xbox mit aktivierten Remotefeatures. [Cloud Gaming](https://www.xbox.com/de-DE/play) ist ein separater Dienst.
- **PlayStation** · Aktiviere Remote Play auf der eigenen PS4 oder PS5. Wähle unter Android [PS Remote Play](https://www.playstation.com/de-de/support/games/playstation-remote-play-on-mobile-devices/) oder unter Linux den unabhängigen Client [chiaki-ng](https://streetpea.github.io/chiaki-ng/setup/installation/). Die Konsole wählst und koppelst du im Client.
- **PC** · Verbinde Steam Link bzw. Steam mit dem Spiele-PC oder kopple [Moonlight](https://moonlight-stream.org/) mit einem Sunshine-Host.
- **Weitere Spiele** · Unter Retro → Neue Spiele findest du die Angebote von [ScummVM](https://www.scummvm.org/games/), [MAME](https://www.mamedev.org/roms/) und itch.io. Die jeweiligen Download- und Nutzungsbedingungen gelten. Das Paket enthält keine Spiele fremder Anbieter.

## Schnellstart aus dem Quellcode

Nach dem Klonen im Projektordner mit Python ab Version 3.9 ausführen.

```sh
python3 -B build.py
```

Danach kannst du `web/index.html` lokal im Browser öffnen. Die generierten HTML-Dateien sind vom Git-Verlauf ausgenommen. Das GitHub-Quellarchiv enthält keine APK und kein DEB. Die [Installationsanleitung](LIESMICH.txt) bezieht sich auf das gebaute Installationspaket. Hinweise für Entwickler stehen in [CONTRIBUTING.md](CONTRIBUTING.md).

## Kurze Build-Befehle

Mit GNU Make kannst du unter Linux die folgenden Ziele verwenden. Die einzelnen Befehle und Abhängigkeiten findest du weiter unten.

| Befehl | Ergebnis |
|---|---|
| `make preview` | Linux-Fenster |
| `make test` | Linux-Tests und Vergleich der Oberflächen |
| `make test-ui` | Browser- und Integrationstests |
| `make android` | Lokal signierte Test-APK |
| `make deb` | Debian-Paket |
| `make sd` | Starterpaket für eine eigene SD-Karte |
| `make release` | Beide Pakete, SD-Starterpaket, gemeinsames ZIP und Prüfsummentest |

## Architektur

| Teil | Aufgabe |
|---|---|
| `design/layout.html`, `theme.css`, `art.py`, Logo und Schriften | Offline-Oberfläche mit ZOCKO-Symbol und Jetstrom-Illustration |
| `main.js` | Bibliothek, Schnellstart, Gerätestatus, Tasten, Dienstaufrufe und lokaler Speicher |
| `game.js` | Eigenständiges Offline-Spiel Jetstrom |
| `retro/` | Zwei Emulatoren, Touch, Tastenbelegung und vier eigenständige Spiele |
| `linux/catalog.json` | Gemeinsame Quelle für Dienste, Programme und Systemprofile |
| `build.py` | Erstellt aus denselben Quelldateien genau eine HTML-Datei und schreibt sie für beide Systeme |
| `android/` | Lokale WebView, Dateiauswahl, Paket- und Controller-Erkennung und optionale Android-Startseite |
| `linux/` | Chromium im App-Modus, lokaler Dienst, Einrichtung und optionale Integration in pi-gen |
| `packaging-tools/` | Gemeinsames ZIP, Überprüfung der Versionen und Debian-Paket |
| `design/ZOCKO.png` | Quadratisches Motiv mit Schriftzug für die Marke |
| `design/mark.svg` und `design/type.svg` | Skalierbare Bestandteile für die Benutzeroberfläche |

## Ändern und bauen

Im Projektordner arbeiten. Die generierten Dateien in `web/` und `android/assets/` werden beim Build ersetzt. Bei einem anderen Signaturschlüssel musst du die bisherige Test-App vor der Installation entfernen. Lokale App-Daten gehen dabei verloren.

```sh
python3 -B build.py
python3 linux/launcher.py --windowed
```

Android benötigt Bash, zip, ein JDK ab 17 mit javac und keytool sowie das Android SDK mit Plattform 35 und Build Tools 35.0.0. ANDROID_HOME muss auf den lokalen SDK-Ordner zeigen. Das Skript signiert mit einem lokalen Entwicklungsschlüssel unter ~/.android/zocko-local. Keine Signaturschlüssel, Passwörter oder Nutzerdaten in ein Auslieferungspaket kopieren.

```sh
bash android/build.sh ./dist/ZOCKO-0.2.0.apk
python3 -B packaging-tools/build_deb.py ./dist/zocko_0.2.0_all.deb
python3 -B packaging-tools/sd_pack.py ./dist
python3 -B packaging-tools/release.py ./dist
python3 dist/ZOCKO-0.2.0.zip --verify
```

Das DEB-Skript verwendet dpkg-deb. Der ZIP-Build prüft, dass alle drei Ausgaben dieselbe Oberfläche enthalten. Siehe auch [Linux-Anleitung](linux/README.md). Der Zusatz für pi-gen ist experimentell. Für den MANGMI Air X wird hier Android als Basis verwendet. Das Debian-Paket ist kein Installationsweg für das Handheld unter ROCKNIX.

## Prüfen

```sh
python3 -B -m unittest discover -s linux -v
python3 -B tests/check_ui.py
python3 -B tests/check_retro.py
```

Die Oberflächentests brauchen Playwright für Python und Chromium. Optional lässt sich mit ZOCKO_CHROMIUM der Pfad zur Browserdatei festlegen. Die Tests simulieren die Android-Schnittstelle und externe Programme. Sie prüfen unter anderem die echte lokale Linux-HTTP-Anbindung, Start und Rückkehr der vier emulierten Spiele, Controller- und Touch-Eingaben, NES-Spielstände sowie eine SD-Verzeichnisstruktur. Die native Installation, Videowiedergabe, Controllerbelegung, Latenz und Rückkehr aus einer Cloud-Sitzung müssen auf dem jeweiligen Gerät geprüft werden.

## Datenschutz und Grenzen

Kein ZOCKO-Konto, keine Analyse- oder Werbeintegration. Die Android-App fragt den Netzstatus ab und öffnet Dienste extern. Die Oberfläche speichert Favoriten, Verlauf und Rekord lokal. Linux bindet ausschließlich an die Loopback-Adresse. Fremde Dienste haben ihre eigenen Bedingungen. Dienstnamen dienen der Orientierung. ZOCKO ist ein unabhängiges Projekt. Markenrechte wurden nicht geprüft. Der Programmcode wird unter der MIT-Lizenz bereitgestellt. Für die [integrierten Emulatoren](retro/vendor/README.md) gelten Apache-2.0 bzw. ISC. Die beiden Schriften werden mit ihren OFL-Texten ausgeliefert.
