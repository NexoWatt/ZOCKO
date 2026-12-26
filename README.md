<p align="center"><img src="design/ZOCKO.png" alt="ZOCKO" width="216"></p>

# ZOCKO

**Spiele-Launcher für Android und Linux** · Version 0.7.0 · Testversion · [MIT-Lizenz](LICENSE)

Starte **19 Spiele direkt offline**, nutze dein Handheld für Remote Play oder ergänze deine Bibliothek über eine SD-Karte. ZOCKO ist ein Launcher für ein vorhandenes Android oder einen Linux-Desktop. Die Bibliothek und die Tastenbelegung bleiben auf dem jeweiligen Gerät.

| Bereich | Was du dort findest |
|---|---|
| Start | Jetstrom, drei Schnellstarts und sechs direkte Cloud-Kacheln |
| Bibliothek | Eigene Spiele, Favoriten, Verlauf, Apps und Dienste |
| Retro | 18 direkt spielbare Titel, vier weitere für PS1 und PS2, Dateiimport, SD-Karte und 56 Systemprofile |
| Store | Sieben offizielle Shops und 20 weitere Einträge mit Suche, Anbieter und Plattform |
| Cloud | Xbox Cloud Gaming, Amazon Luna, GeForce NOW, Boosteroid, Shadow PC und Antstream Arcade |
| Remote | Xbox Remote Play, PS4 / PS5, Steam Link bzw. Steam und Moonlight |
| Apps | Plattformen, Geräteprofile und erkannte Clients |
| System | GitHub-Updates, Controller testen, Tasten belegen, Geräteinformationen und Hilfe |

## ZOCKO als Konsole nutzen

Auf einem Linux-PC mit x86-64 kannst du die [optionale ZOCKO-Sitzung](linux/console/README.md) ausprobieren. Installiere das Debian-Paket mit den empfohlenen Paketen auf einem vorhandenen X11-Desktop und wähle beim nächsten Anmelden **ZOCKO**. Das startet die Spieleoberfläche mit einem eigenen Fenstermanager. **Super + Z** holt das Menü nach vorne. Speichere offene Spiele, bevor du dich abmeldest. Dein anderer Desktop bleibt auswählbar. Auf Android wählst du unter **System → Start-App auswählen** die ZOCKO-App. Es handelt sich um eine App und eine experimentelle Linux-Sitzung. Ein bootfähiges Systemabbild ist nicht enthalten.

Auf der Startseite stehen neben Jetstrom die zuletzt gestarteten Titel, Favoriten und erkannte Spiele zur Auswahl. Die Cloud-Kacheln öffnen direkt die Seite des ausgewählten Spiels. Das Cloud-Menü beginnt mit der Spieleliste. Unter **Dienste** erreichst du die weiteren Anbieter. Ein Titel auf dem Startbildschirm bestätigt keine Lizenz und keine laufende Sitzung.

## Windows-Spiele auf Android

Unter **Apps → Windows-Spiele** kannst du GameNative und Winlator einrichten. Android bestätigt die Installation beider Apps einzeln. Über `#windows` lässt sich der Ablauf im Browser simulieren.

- **GameNative** übernimmt die Anmeldung und Installation von PC-Spielen. Übernimm ein installiertes Spiel per Startbildschirm-Verknüpfung, Steam-Link oder Spiel-ID in die ZOCKO-Bibliothek. Tippe auf die Kachel, um den Start in GameNative anzufordern.
- **Winlator** öffnet eigene Windows-Spiele. Ab Android 10 kopiert ZOCKO auf Wunsch die gewählte EXE mit den zugehörigen BIN-Dateien nach Downloads. Starte die EXE im Winlator-Container auf Laufwerk D. Winlator 11.3 unterstützt hier keinen direkten Aufruf einer einzelnen EXE von außen.

[Einrichtung, Varianten, Kompatibilität und Build-Anleitung](android/WINDOWS.md)

## Windows-Spiele unter Linux

1. Wähle **Apps → PC einrichten**. ZOCKO erkennt auf x86-64 vorhandene Clients und zeigt RAM und, sofern prüfbar, Vulkan an. Im Browser öffnet `#linux` eine lokale Simulation mit Beispieldaten.
2. Wähle eine Komponente oder **Fehlende einrichten**. Lies die Schritte vor dem Start. [Details zu Paketen und Berechtigungen](linux/README.md) findest du im Linux-Handbuch.
3. **Steam** öffnet die Spielinstallation. [Proton](https://github.com/ValveSoftware/Proton) wird über Steam angefordert. Bestätige den Download im Client und prüfe anschließend die Erkennung. Die Kompatibilität kann pro Spiel eine Einstellung in Steam erfordern. Für die ausgewählten Steam-Angebote gibt es Berichte bei [ProtonDB](https://www.protondb.com/). Treiber, Kopierschutz, fehlende 32-Bit-Bibliotheken oder [Anti-Cheat](https://partner.steamgames.com/doc/steamhardware/proton) können einen Start verhindern.
4. **[Heroic](https://heroicgameslauncher.com/)** verwaltet deine Konten und Spiele von Epic, GOG und Amazon. Melde dich dort an, installiere das Spiel und kehre zu **Bibliothek → Lokal** zurück. ZOCKO liest lokale Spieleinträge und prüft beim Start erneut den Installationsordner.
5. **Wine** startet eigene vertrauenswürdige Windows-Dateien. Nutze **Installer wählen**, installiere auf Laufwerk C und wähle danach die eigentliche Spiel-EXE. Bei portablen Spielen reicht **Portable EXE wählen**. Wine hat Zugriff auf persönliche Dateien. Die getrennten Spielordner ersetzen keine Sandbox.

## Spielebibliothek und Konten

**Bibliothek** bündelt lokal installierte Spiele, Importe, Offline-Spiele, Plattformen und ausgewählte Store-Titel. Über das Suchfeld findest du Namen und Plattformen. Unter **Installieren** steht eine erste Auswahl von zehn Einträgen für Android und zehn für den Linux-PC mit x86-64 zur Verfügung. Einträge können sich überschneiden. Der Store prüft den Kauf und das Gerät.

- **Android** öffnet die konkrete Produktseite in Google Play oder im Browser. Nach der Installation startet ZOCKO das erkannte Android-Paket direkt. Weitere installierte Spiele werden über die für ZOCKO sichtbaren Start-Apps erkannt. Die Kategorie kann herstellerabhängig fehlen.
- **Linux** liest lokale Steam-Bibliotheken einschließlich Flatpak und zusätzlicher Laufwerke. ZOCKO erkennt vollständig installierte Titel anhand der Manifestdateien. Über **Steam installieren** öffnet sich die Installationsanfrage im eingerichteten [Steam-Client](https://store.steampowered.com/about/linux). Prüfe vor dem Kauf Linux-Unterstützung, Proton und Systemanforderungen. Ein PC-Spiel kann auch an fehlendem Anti-Cheat-Support scheitern.
- **Bibliothek → Konten** öffnet die jeweilige App oder Anbieter-Webseite. Nur dort gibst du deine Anmeldedaten ein. Die Spielebibliothek deines Online-Kontos wird nicht synchronisiert. Die Verknüpfungen bleiben vom Zugriff auf die jeweiligen Dienste abhängig.
- **Remote** startet installierte Clients oder hilft beim Einrichten. Die Kopplung erfolgt im jeweiligen Dienst. Bei Xbox öffnet sich die Remote-Webseite. Für PlayStation, Steam und Moonlight sind die passenden Clients erforderlich. Das Spiel wählst du auf dem Zielgerät oder im Client.
- **Browser-Vorschau** zeigt die installierbaren Fassungen für das ausgewählte Profil. Sie öffnet Store-Seiten und installiert keine Programme. Direktlinks sind etwa `#bibliothek/android`, `#installieren/pc`, `#remote` und `#konten`.

Unter **Apps → Emulatoren** kannst du die integrierten Spieler mit einem mitgelieferten Spiel testen. Eigene unkomprimierte .ch8- oder .sc8-Dateien mit 2 bis 3584 Byte importierst du über **Bibliothek → Hinzufügen → Eigene Spieldateien**. Select öffnet bei diesen Importen das Tastenfeld 0 bis F. Manche Varianten der Interpreter verwenden abweichende Befehle. Kompatibilität ist titelabhängig.

## Apps je nach Gerät

**Apps** zeigt die Zugänge für Xbox, PlayStation, Steam, Nintendo, Epic Games, GOG und Amazon Luna. Auf Android kommt Google Play hinzu. Für kompatible Linux-PCs ist zusätzlich der unabhängige Heroic Launcher vorgesehen. Die Schaltflächen öffnen installierte Clients, die jeweilige Bezugsquelle oder den Webdienst. Anmeldung und Installation erfolgen beim Anbieter. ZOCKO liefert keine fremden Apps oder Kundenkonten mit.

In der Browser-Vorschau kannst du Android, einen Linux-PC mit x86-64, den Raspberry Pi 5 oder den Browser vergleichen. Die Endungen `#apps/android`, `#apps/pc`, `#apps/pi` und `#apps/web` am Seitenlink führen direkt zur gewünschten Ansicht. Die Auswahl simuliert nur die verfügbaren Zugänge. Sie installiert keine Apps.

Android und Linux lesen Modell, Prozessorarchitektur, RAM und sichtbare Apps lokal aus. **Installiert** zeigt erkannte Clients aus dem ZOCKO-Katalog. **Neu suchen** aktualisiert die Liste. Langes Drücken oder X legt einen Favoriten an. Die Erkennung ist kein Leistungstest. Verwende bei einem Raspberry Pi für Steam Link die verlinkte [Anleitung von Valve](https://help.steampowered.com/en/faqs/view/6424-467A-31D9-C6CB). Manche Plattformen bieten nur Webzugänge oder Begleit-Apps. Eine App allein macht Konsolenspiele nicht auf anderer Hardware lauffähig.

## Gleich spielen

Öffne **Retro → Spiele**. Die [Spieleliste](SPIELE.md) nennt alle 23 Titel und ihre Herkunft. Mondkurier, Tiefenlot und Dachfunk sind [eigene NES-Spiele](retro/HOMEBREW.md). Im Game-Boy-Rätsel Lichtspur betrittst du jedes Feld genau einmal. B nimmt einen Zug zurück, A startet das Rätsel neu und Start öffnet das nächste der acht Rätsel. Die Module werden aus Python-Quellcode erzeugt. Die beiden Emulatoren sind im Paket enthalten. Der Jetstrom-Flug auf der Startseite läuft direkt in der Oberfläche.

| Spiel | So geht es los |
|---|---|
| Wolkensaat | Laufe zu den Windblumen. A springt, ein zweiter Druck löst den Luftsprung aus. Halte B zum Gleiten. |
| Bogenbucht | Ziele mit links und rechts. Stelle mit hoch und runter die Stärke ein. A schlägt, B nimmt den Schlag zurück. |
| Kurvenwind | Lenke mit links und rechts. A beschleunigt, B bremst. Auf drei Strecken zählt die Zeit. |
| SUPER-CHIP | Leuchtfang ist ein neues, in ZOCKO enthaltenes Programm. Lenke das Boot nach links und rechts und fange neun Kristalle. |
| CHIP-8 | Zehn Spiele aus dem [CHIP-8 Community Archive](https://github.com/JohnEarnest/chip8Archive) laufen mit einem eigenen Interpreter ohne Ton. Die Pause zeigt die Steuerung. Start beginnt neu. |
| PS1 | [Sternwache](retro/PSX.md) und [Schaltwerk](retro/PSXMAZE.md) als PS-X EXE im externen Emulator öffnen. |
| PS2 | [Funkfeuer](retro/PS2.md) und [Blitzlicht](retro/PS2ZIEL.md) als ELF in Play! oder PCSX2 öffnen. |

Die vier PlayStation-Programme sind im Paket enthalten. Wähle die Kachel und einen kompatiblen, bereits eingerichteten Emulator. Eine SD-Karte ist dafür optional. Falls die direkte Übergabe scheitert, entpacke das Starterpaket und lade das Spiel über das Dateimenü des Emulators. Eine PS-X EXE ist ein Programm für die erste PlayStation. Öffne sie ausschließlich im passenden Emulator. Das ZOCKO-Paket enthält kein BIOS.

Touch, Tastatur und Controller lassen sich kombinieren. Das Bildschirm-Steuerkreuz reagiert auch auf Ziehen und Diagonalen. Ein Druck auf L öffnet die Emulatorpause. Auf der Tastatur entsprechen Z/X den Spieltasten A/B, Enter ist Start, die Leertaste Select und Esc die Pause. NES bietet pro Spiel einen lokalen Speicherplatz über **Pause → Speichern / Laden** und optionalen Ton. Der eingebaute Game-Boy-Emulator läuft vorerst ohne Ton und ohne Spielstandspeicher. Für Handhelds gibt es **System → Controller testen** und **System → Tasten belegen**. Ändere Tasten in externen Apps jeweils dort.

## Eigene Spiele und SD-Karte

1. Über **Retro → Spiel hinzufügen → Spieldateien auswählen** legst du eine lokale Kopie einer eigenen kompatiblen Datei an. Unterstützt werden unkomprimierte .nes- und .gb-Dateien bis 4 MiB, unter anderem Game-Boy-Module mit ROM, MBC1 oder MBC3. Die Größe allein sichert keine Kompatibilität. Für andere Module kannst du externe Emulatoren nutzen.
2. Speichere das enthaltene Paket über **Retro → SD-Starterpaket → ZIP speichern** oder baue es mit `make sd` selbst. Entpacke es auf der Karte, behalte vorhandene Dateien und wähle in ZOCKO **Retro → SD-Karte → Ordner wählen**. Wähle genau `ZOCKO/ROMs` mit seinen Unterordnern. Über **Neu suchen** liest ZOCKO die Karte wieder ein. **Trennen** entfernt die Verknüpfung. Die Spiele auf der Karte bleiben erhalten.
3. Der [Katalog](linux/catalog.json) beschreibt Dateiendungen und Emulatoren für 54 Systeme, darunter auch Heimcomputer und Arcade. Für eigene Spieldateien sind NES und der klassische Game Boy direkt integriert. Dazu kommen die zwei internen Profile CHIP-8 und SUPER-CHIP für manuelle Importe mit .ch8 und .sc8. Die SD-Suche verwendet weiterhin die 54 Ordner des Katalogs. Alle anderen Einträge sind Profile für installierte Emulatoren oder RetroArch mit dem passenden Core. Einzelne Titel erfordern zusätzlich ein eigenes BIOS. Nutze nur Spiele und Firmware, für die du die erforderlichen Rechte hast.

| System | SD-Unterordner | Beispiele für Emulatoren |
|---|---|---|
| PS1 / PSX | `psx` | DuckStation oder RetroArch mit passendem Core |
| PS2 | `ps2` | Play! unter Android, PCSX2 unter Linux |
| Nintendo 64 | `n64` | M64Plus FZ unter Android oder RetroArch mit Mupen64Plus-Next |
| Nintendo DS | `nds` | melonDS |
| PSP | `psp` | PPSSPP |
| GameCube, Wii | `gc`, `wii` | Dolphin |

Android verwendet die Systemauswahl für Dateien oder einen Spieleordner. Die SD-Suche ist auf 2.000 Treffer und vier Ebenen innerhalb jedes Systems begrenzt. Einige Dateianbieter erlauben keine dauerhafte Freigabe. Nicht jeder Emulator nimmt einzelne Dateien per Android-Link entgegen. Öffne in diesem Fall den Spieleordner im Emulator, insbesondere bei Discs mit mehreren Dateien. Unter Linux findest du Details zur [Ordnerwahl, lokalen Ablage und Core-Suche](linux/RETRO.md). Das reine HTML öffnet lokale NES- und Game-Boy-Dateien, die native SD-Suche und externe Programme brauchen die jeweilige App.

## Spiele kaufen und starten

Über **Store → Shops** kommst du zum Nintendo eShop, PlayStation Store, Xbox Store, zu Google Play, Steam, Epic Games und GOG. Die Ansicht zeigt die Adresse und mögliche Spielwege. **Zum Shop** öffnet die Seite des Anbieters. Nur dort meldest du dich an und bestätigst einen Kauf. ZOCKO erfasst keine Zahlungsdaten, prüft keinen Kauf und synchronisiert keine Kontobibliotheken. Ein Kauf gilt für die beim Anbieter aufgeführten Geräte.

- **Android** öffnet installierte Apps über die Bibliothek. Aktualisiere sie nach einer Installation. **Store → Mario** verlinkt Super Mario Run. Bei Mario Kart Tour steht der [Hinweis zur Einstellung des Dienstes](https://faq.mariokarttour.com/hc/de/articles/55861637745305-Hinweise-zur-Beendigung-des-Service-f%C3%BCr-Mario-Kart-Tour).
- **PlayStation und Xbox** lassen sich für geeignete Titel mit einer eigenen Konsole über Remote Play nutzen. Ein Xbox-Cloud-Zugang hängt zusätzlich von Spiel, Konto und Dienst ab.
- **Nintendo** zeigt den eShop an. Switch-Käufe bleiben auf dafür vorgesehene Geräte beschränkt. ZOCKO enthält keinen Switch-Emulator.
- **PC** nutzt je nach Gerät GameNative oder Winlator unter Android, Steam unter Linux oder einen eigenen Streaming-Host mit Steam Link bzw. Moonlight. Vor dem Kauf die Systemanforderungen prüfen.

Unter **Store** gibt es auch 13 Homebrew-Spiele von externen Entwicklern und Verweise auf Sammlungen. Bei den externen Quellen gelten die Bedingungen des jeweiligen Angebots. Die Suche filtert den ZOCKO-Katalog lokal. Für freigegebene Spieldateien zeigt die Detailansicht den Zielordner und passende Importmöglichkeiten. ZOCKO installiert keine externen Downloads automatisch.

## Ohne eigene Konsole

Unter **Cloud → Spiele** findest du 21 ausgewählte Titel mit Links zur jeweiligen Xbox-Spielseite. Die Suche filtert diese Auswahl. Für das vollständige Angebot öffnest du den Xbox-Katalog oder den GeForce-NOW-Katalog. **Cloud → Eigene Käufe** hilft dir vor dem Kauf zu prüfen, ob der Anbieter die richtige Fassung für dein Gerät unterstützt. Eine PlayStation-Lizenz beinhaltet keine automatische PC-Lizenz. Für [GTA VI](https://www.xbox.com/de-DE/games/store/p/9NP019G7NZXT) ist ein Cloud-Start auf Android und Linux ohne Xbox hier nicht bestätigt.

Auf Linux öffnet ZOCKO Xbox Remote Play und einzelne Xbox-Cloud-Spiele in einem eigenen Chromium-Fenster. Unter **System → Xbox-Streaming** kannst du stattdessen den Standardbrowser wählen. Android fordert dafür einen Browser-Tab an. Der Browser muss Xbox-Streaming unterstützen. Für Xbox Remote Play ist keine Xbox-App erforderlich.

Die Cloud-Anbieter übernehmen Anmeldung, Lizenzprüfung und Streaming. ZOCKO speichert keine Zugangsdaten dieser Dienste. Für Remote Play brauchst du eine eigene spielbereite Konsole oder einen eigenen PC.

## Streaming einrichten

ZOCKO startet den passenden Client oder öffnet ein Browserfenster. Melde dich ausschließlich beim jeweiligen Dienst an. Verfügbarkeit, Preise, Spielekataloge, Touch-Overlay und Controller hängen vom Anbieter, der Region und dem Gerät ab.

- **Xbox** · Unter [Remote Play](https://www.xbox.com/remoteplay) verwendest du die eigene Xbox mit aktivierten Remotefeatures. [Cloud Gaming](https://www.xbox.com/de-DE/play) ist ein separater Dienst.
- **PlayStation** · Aktiviere Remote Play auf der eigenen PS4 oder PS5. Wähle unter Android [PS Remote Play](https://www.playstation.com/de-de/support/games/playstation-remote-play-on-mobile-devices/) oder unter Linux den unabhängigen Client [chiaki-ng](https://chiaki-ng.github.io/chiaki-ng/setup/installation/). Unter Linux-PC kannst du chiaki-ng direkt über **Remote → Mit ZOCKO einrichten** beziehen. Die Konsole wählst und koppelst du im Client. Für eine einzelne Konsole unterstützt er [Auto Connect](https://chiaki-ng.github.io/chiaki-ng/setup/configuration/).
- **PC** · Verbinde Steam Link bzw. Steam mit dem Spiele-PC oder kopple [Moonlight](https://moonlight-stream.org/) mit einem Sunshine-Host.
- **Weitere Spiele** · Unter Store → Sammlungen findest du die Angebote von [ScummVM](https://www.scummvm.org/games/), [MAME](https://www.mamedev.org/roms/) und dem CHIP-8 Community Archive. Beachte die jeweiligen Download- und Nutzungsbedingungen.

## Updates ab 0.4.0

Öffne **System → Updates → Jetzt prüfen**. Für ein Geräteupdate braucht es ein [stabiles GitHub-Release](https://github.com/NexoWatt/ZOCKO/releases) mit höherer Versionsnummer und dem passenden Installationspaket. Änderungen am Quellcode, Entwürfe und Vorabversionen lösen kein Geräteupdate aus.

- **Browser** prüft nur auf Wunsch. Die gehostete Vorschau lässt sich über **Live-Version neu laden** aktualisieren. Sie installiert nichts. Eine lokale HTML-Datei bleibt beim Neuladen auf ihrem Dateistand.
- **Android und Linux** fragen beim Start und anschließend etwa alle sechs Stunden im Vordergrund die öffentliche GitHub-API ab. Während eines Spiels wartet die Prüfung. **Automatisch prüfen** schaltet die Suche aus oder ein. Das Angebot erscheint unter **System**. Erst deine Auswahl startet den Download.
- **Android** prüft Dateigröße, Prüfsumme, Paketname, Versionsnummer, Versionscode und Signatur. Die [Android-Installation](android/UPDATES.md) muss bestätigt werden. Eine lokal signierte APK kann nur mit demselben Zertifikat aktualisiert werden.
- **Linux** öffnet den passenden Download im Browser. Bei der persönlichen Installation führst du im Downloadordner z. B. `python3 ZOCKO-0.7.0.zip` aus. Bei der systemweiten Installation öffnest du das DEB-Paket im Paketmanager. Prüfe vor dem Start die SHA-256-Summe anhand der Veröffentlichung. Quellinstallationen zeigen nur den Versionshinweis.

Für Maintainer gibt es eine [Anleitung zur Paketprüfung und Veröffentlichung](packaging-tools/PUBLISH.md).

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
| `retro/` | NES, Game Boy und CHIP-8, Touch, Tastenbelegung, eigene Programme und Archivspiele |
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

Android benötigt Bash, zip, ein JDK ab 17 mit javac und keytool sowie das Android SDK mit Plattform 35 und Build Tools 35.0.0. ANDROID_HOME muss auf den lokalen SDK-Ordner zeigen. Standardmäßig signiert das Skript mit einem lokalen Entwicklungsschlüssel unter ~/.android/zocko-local. Keine Signaturschlüssel, Passwörter oder Nutzerdaten in ein Auslieferungspaket kopieren.

```sh
bash android/build.sh ./dist/ZOCKO-0.7.0.apk
python3 -B packaging-tools/build_deb.py ./dist/zocko_0.7.0_all.deb
python3 -B packaging-tools/sd_pack.py ./dist
python3 -B packaging-tools/release.py ./dist
python3 dist/ZOCKO-0.7.0.zip --verify
```

Das DEB-Skript verwendet dpkg-deb. Der ZIP-Build prüft, dass alle drei Ausgaben dieselbe Oberfläche enthalten. Siehe auch [Linux-Anleitung](linux/README.md). Der Zusatz für pi-gen ist experimentell. Für den MANGMI Air X wird hier Android als Basis verwendet. Das Debian-Paket ist kein Installationsweg für das Handheld unter ROCKNIX.

## Prüfen

```sh
python3 -B -m unittest discover -s linux -v
node tests/check_chip8.js
python3 -B tests/check_ui.py
python3 -B tests/check_retro.py
```

Der CHIP-8-Test nutzt Node.js ab Version 18. Die Oberflächentests brauchen Playwright für Python und Chromium. Optional lässt sich mit ZOCKO_CHROMIUM der Pfad zur Browserdatei festlegen. Die Tests simulieren die Android-Schnittstelle und externe Programme. Sie prüfen unter anderem die echte lokale Linux-HTTP-Anbindung, alle integrierten Retro-Spiele, die vier externen Startwege, die sieben Shop-Verknüpfungen, Controller- und Touch-Eingaben, NES-Spielstände sowie eine SD-Verzeichnisstruktur. Die native Installation, Videowiedergabe, Controllerbelegung, Latenz und Rückkehr aus einer Cloud-Sitzung müssen auf dem jeweiligen Gerät geprüft werden.

## Datenschutz und Grenzen

Kein ZOCKO-Konto, keine Analyse- oder Werbeintegration. Die optionale automatische Updatesuche kontaktiert api.github.com ohne Anmeldung. GitHub erhält dabei die IP-Adresse. Die Android-App fragt den Netzstatus ab und öffnet Dienste extern. Die Oberfläche speichert Favoriten, Verlauf und Rekord lokal. Die Liste installierter Programme und lokale Steam-Manifestdaten werden nicht hochgeladen. Linux bindet ausschließlich an die Loopback-Adresse. Fremde Dienste haben ihre eigenen Bedingungen. Dienstnamen dienen der Orientierung. ZOCKO ist ein unabhängiges Projekt. Markenrechte wurden nicht geprüft. Der Programmcode wird unter der MIT-Lizenz bereitgestellt. Das [Spieleverzeichnis](SPIELE.md) nennt auch die abweichenden Lizenzen für CHIP-8 und PS2SDK. Für die [Emulatoren für NES und Game Boy](retro/vendor/README.md) gelten Apache-2.0 bzw. ISC. Die beiden Schriften werden mit ihren OFL-Texten ausgeliefert.
