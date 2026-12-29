# PlayStation Remote Play in ZOCKO OS

Die [Anleitung für Spieler](../README.md#playstation-mit-psn-namen-und-pin-koppeln) gilt für die OS-Abbilder für Raspberry Pi 5 und PC. Bestehende Konsolen bleiben über denselben Profilpfad erreichbar.

## Aufbau

- Die Oberfläche in `os/menu/living_room.js` sucht auf ausdrückliche Auswahl eingeschaltete Konsolen per UDP-Broadcast. Die Suche enthält keine Nutzerdaten. ZOCKO übernimmt ausschließlich die lokale IPv4-Adresse des antwortenden Geräts.
- `os/menu/psn_lookup.py` fragt bei bestätigter Namenssuche den unabhängigen Dienst von FlipScreen ab. Er benötigt den öffentlichen Namen. Bei einer manuellen Konto-ID entfällt die Abfrage. ZOCKO verwendet keinen eigenen PSN-Zugang und speichert weder Namen noch PIN im Zielprofil.
- `os/menu/ps_pair.py` übergibt die Konsolengeneration, Adresse, Konto-ID und PIN über eine Pipe an `zocko-ps-pair`. Die Registrierung läuft mit der normalen Benutzerkennung und einer Zeitgrenze. Bei Erfolg schreibt der Helfer die lokale Kopplung per Qt in das vorhandene Profil. Er gibt nur den Konsolennamen zurück. Der Launcher prüft die Liste erneut und speichert Name und Adresse für den Direktstart.
- `style.cpp` ist ein Qt-5-Stil für die Vollbildübertragung. Nur der gestartete Remote-Play-Prozess erhält den Pfad und die Stilwahl über seine Umgebung. Das Plugin ändert die Darstellung der Dialoge. Es verarbeitet keine Videobilder oder Eingaben.

## Bau und Lizenzhinweise

`os/build.sh` baut zuerst das x86-64-Abbild, dann das ARM64-Abbild. Der im Projekt vorgesehene Debian-Builder enthält Clang und LLD 19. `os/packages.py` lädt zusätzlich die Entwicklungspakete für musl, OpenSSL, libstdc++ und Qt 5 aus den gleichen signierten Alpine-Indizes. Sie bleiben im Build-Verzeichnis. `build.py` prüft die Paketsignaturen und den SHA-512-Wert des Originalarchivs. Das Qt-Werkzeug moc aus dem x86-64-Paket erzeugt die Metadaten für beide Ziele. Der Build benötigt keine PSN-Zugangsdaten.

Der Helfer bindet unveränderte Teile von **Chiaki 2.2.0** ein. Für das zusammengesetzte Programm gilt die GNU AGPL Version 3 mit der zusätzlichen Erlaubnis für OpenSSL aus der Originaldatei COPYING. Die eigenen Dateien werden unter der MIT-Lizenz des Projekts bereitgestellt. Qt wird dynamisch eingebunden. Das OS-Quellenarchiv enthält die vollständigen Originalarchive von Chiaki und OpenSSL unter `distfiles/`, die Lizenztexte unter `Lizenzen/` und diese Bauanleitung mit den zusätzlichen Quellen. Bezugsquelle ist die zum Release gehörende Datei `ZOCKO-OS-Quellen.zip` auf der [Downloadseite](https://nexowatt.github.io/ZOCKO/).

## Prüfung vor der Freigabe

Nach dem Laden der Pakete mit `os/packages.py` kannst du den Helfer im selben Build-Verzeichnis separat prüfen. Führe zuerst `python3 -B os/ps-pair/build.py "$cache" x86_64 --test` und dann `python3 -B os/ps-pair/build.py "$cache" aarch64 --test` aus. Der ARM64-Test benötigt `qemu-aarch64`. Beide Tests simulieren die Konsolenantwort, schreiben ein isoliertes Testprofil und prüfen dessen Erkennung sowie den ZOCKO-Stil mit dem echten Streaming-Client.

1. Führe `make test` und `python3 -B os/menu/check.py . --chromium /usr/bin/chromium` aus. Die Tests simulieren Antworten und Eingaben. Sie benötigen keine Konsole und kein Konto.
2. Teste im Heimnetz mit einem öffentlich auffindbaren Testprofil. Prüfe bei mehreren Konsolen die Auswahl und bei ausgeschalteter Konsole die manuelle Adresse. Gib zunächst eine ungültige PIN ein und prüfe dann die Kopplung mit einer frischen PIN.
3. Starte die Übertragung, prüfe Bild, Ton, Controller und das Beenden. Starte das Gerät neu und prüfe den Direktstart sowie die bereits vor dem Update gekoppelten Konsolen.
4. Teste die manuelle Konto-ID ohne Internetzugang. Prüfe die Bedienung auf 720p und 4K. Halte Testergebnisse ohne PIN, Konto-ID oder Kopplungsschlüssel fest.
