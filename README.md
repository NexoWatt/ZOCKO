<p align="center"><img src="design/ZOCKO.png" alt="ZOCKO" width="216"></p>

# ZOCKO

**Spiele-Launcher für Android und Linux** · Version 0.1.0 · Testversion · [MIT-Lizenz](LICENSE)

Starte installierte Apps, öffne Cloud-Dienste oder fliege in **Jetstrom** offline durch einen Canyon. Android und Linux nutzen dasselbe Menü, dieselbe Spielsteuerung und denselben Code für Favoriten. Der Spielstand bleibt auf dem jeweiligen Gerät.

| System | Was funktioniert |
|---|---|
| Android | Lokale App-Liste, Start von Apps und Webdiensten, Touch und Controller |
| Linux mit Desktop | Chromium-Oberfläche, Webdienste, Erkennung von Steam, Moonlight und RetroArch |
| Browser | Jetstrom und Weblinks ohne Installation |

Die Oberfläche ist im Browser getestet. Die Android-Anbindung wurde simuliert. Praxistests auf dem Xiaomi Mi 10T Lite, dem MANGMI Air X und dem Raspberry Pi 5 stehen aus. Die Anbieter bestimmen die Verfügbarkeit einzelner Cloud-Spiele.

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
| `make release` | Beide Pakete, gemeinsames ZIP und Prüfsummentest |

## Architektur

| Teil | Aufgabe |
|---|---|
| `design/layout.html`, `theme.css`, `art.py`, Logo und Schriften | Offline-Oberfläche mit ZOCKO-Symbol und Jetstrom-Illustration |
| `main.js` | Bibliothek, Schnellstart, Gerätestatus, Tasten, Dienstaufrufe und lokaler Speicher |
| `game.js` | Eigenständiges Offline-Spiel Jetstrom |
| `build.py` | Erstellt aus denselben Quelldateien genau eine HTML-Datei und schreibt sie für beide Systeme |
| `android/` | Lokale WebView mit nur vier nativen Aufrufen, sichtbare Apps, Gamepad und optionale Android-Startseite |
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
bash android/build.sh ./dist/ZOCKO-0.1.0.apk
python3 -B packaging-tools/build_deb.py ./dist/zocko_0.1.0_all.deb
python3 -B packaging-tools/release.py ./dist
python3 dist/ZOCKO-0.1.0.zip --verify
```

Das DEB-Skript verwendet dpkg-deb. Der ZIP-Build prüft, dass alle drei Ausgaben dieselbe Oberfläche enthalten. Siehe auch [Linux-Anleitung](linux/README.md). Der Zusatz für pi-gen ist experimentell. Für den MANGMI Air X wird hier Android als Basis verwendet. Das Debian-Paket ist kein Installationsweg für das Handheld unter ROCKNIX.

## Prüfen

```sh
python3 -B -m unittest discover -s linux -v
python3 -B tests/check_ui.py
```

Der zweite Test braucht Playwright für Python und Chromium. Optional lässt sich mit ZOCKO_CHROMIUM der Pfad zur Browserdatei festlegen. Der Test verwendet eine simulierte Android-Schnittstelle und ersetzt den Start externer Prozesse durch eine Attrappe. Er prüft die echte lokale Linux-HTTP-Anbindung. Die native Installation, Videowiedergabe, Controllerbelegung, Latenz und Rückkehr aus einer Cloud-Sitzung müssen auf dem jeweiligen Gerät geprüft werden.

## Datenschutz und Grenzen

Kein ZOCKO-Konto, keine Analyse- oder Werbeintegration. Die Android-App fragt den Netzstatus ab und öffnet Dienste extern. Die Oberfläche speichert Favoriten, Verlauf und Rekord lokal. Linux bindet ausschließlich an die Loopback-Adresse. Fremde Dienste haben ihre eigenen Bedingungen. Dienstnamen dienen der Orientierung. ZOCKO ist ein unabhängiges Projekt. Vor Veröffentlichung sind Markenname und Rechte an Kennzeichen separat zu klären. Der Programmcode wird unter der MIT-Lizenz bereitgestellt. Die beiden Schriften werden mit ihren OFL-Texten ausgeliefert.
