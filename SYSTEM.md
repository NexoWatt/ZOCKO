# GALAXIO als Handheld-Oberfläche

## Android heute

Installiere die einzelne ARM64-APK. Öffne **System → Handheld-Modus**. Prüfe den freien Speicher und die gemeldete Windows-Unterstützung. Wähle **Als Start-App wählen** und bestätige den Android-Dialog. Wenn dein Gerät eine eigene Auswahl für die Start-App anbietet, kannst du sie dort ändern. Die Home-Taste öffnet danach GALAXIO. Zur Rückkehr zum ursprünglichen Launcher wählst du unter **System → Handheld-Modus → Startbildschirm ändern** deine bisherige Start-App.

## Installierte Apps auf Android

1. Öffne **Apps → Installiert → Installierte Apps anzeigen → Lokal anzeigen**. GALAXIO zeigt startbare Apps im aktuellen Profil an. Wähle bei Bedarf **Neu suchen**.
2. Unter **Sortierung** wechselst du zwischen A–Z, Z–A und Kategorie. Markiere eine Kachel und drücke **A**. Die Controller-Bedienung in der App hängt vom Anbieter ab.
3. Über **Android-Apps ausblenden** beendest du die Freigabe. Die Apps bleiben installiert. GALAXIO speichert die Sortierung und einen lokalen Schlüssel für die App-Zuordnung. Die Liste bleibt auf dem Gerät.

**Apps → Streaming** enthält YouTube, Netflix, Prime Video und Disney+. Wiedergabe, Kopierschutz, Konto, Region und Eingabegeräte müssen zum Dienst passen.

Unter **Bibliothek → Android-Spiele** kannst du die Suche nach installierten Spielen einschalten. Dazu musst du GALAXIO nicht als Startbildschirm festlegen. GALAXIO prüft die Startmenü-Einträge des aktuellen Profils und zeigt nur aktivierte Apps mit Spielkategorie unter **Lokal** an. Die Liste bleibt auf dem Gerät. Bestätige den Start der gewünschten App und wechsle über die Android-App-Übersicht zurück zu GALAXIO. Über **Android-Spiele** kannst du die Suche ausschalten. Deine Spiele bleiben installiert.

Interne Spiele, Windows und Cloud verwenden verschiedene Ansichten derselben App. Die Anmeldeseite des Cloud-Dienstes erhält keinen Zugriff auf die native GALAXIO-Schnittstelle. Prüfe vor dem Anmelden die sichtbare Anbieter-Domain. Die Schaltfläche **Zurück zu GALAXIO** bleibt sichtbar. Auch Android-Zurück, L1 + R1 + Start oder F10 beenden diese Cloud-Ansicht. Login und Stream müssen vom Dienst in Android WebView unterstützt werden.

## Browser

In der gehosteten Webfassung haben eigene HTTPS-Seiten eine feste Rückkehrleiste. **Im Tab öffnen** eignet sich für gesperrte Einbettungen. Cloud-Dienste und Anmeldeseiten lassen sich über einen eigenen Tab aufrufen. Schließe ihn, um wieder zu GALAXIO zu wechseln. Die Web-Emulatoren starten auf der GALAXIO-Website. Mit der Rückkehrtaste im Spieler gelangst du wieder zur Auswahl.

## Linux heute

Die Linux-Desktop-App kann unter **Apps → Installiert** die startbaren Apps einer bereits laufenden Waydroid-Sitzung unter Wayland anzeigen. Die Freigabe gilt nur für die aktuelle GALAXIO-Sitzung. GALAXIO prüft den Eintrag vor dem Start erneut.

**GALAXIO OS** bietet [OpenTTD](os/README.md#openttd-auf-zocko-os-installieren) unter **Bibliothek → Lokal spielen → Linux-Spiele** an. Auf dem Pi 5 kannst du mit microSD und einem eigenen Android-Laufwerk [direkt in Android starten](os/android/README.md). Dafür startet der Pi neu.

Die [eigene X11-Sitzung](linux/console/README.md) startet im Vollbild. **Super + Z** holt GALAXIO nach vorn. Cloud-Dienste nutzen standardmäßig ein eigenes Chromium-Profil je Anbieter. Mit **Alt + F4** beendest du das Streaming-Fenster. Webseiten öffnen im normalen, maximierten Fenster. In GALAXIO OS bleibt eine eigene Rückkehrleiste sichtbar. Unter **System → Cloud-Fenster** kannst du weiterhin den Standardbrowser wählen.

## Raspberry-Pi-Image vorbereiten

Der vorhandene pi-gen-Schritt unter `linux/pi-gen/99-zocko/` kann den Launcher im Zielsystem für den grafischen Sitzungsstart registrieren. Lege die Stufe nach der Installation des Desktops und Chromium ab. Die folgenden Befehle kopieren die für die Stufe benötigten Quellen an die gewünschte Stelle im eigenen pi-gen-Arbeitsverzeichnis. Führe sie aus dem GALAXIO-Projektordner aus.

```sh
make ui
stage="${PI_GEN_STAGE:?Zielordner einer eigenen Desktop-Stufe angeben}/99-zocko"
install -d "$stage/files/linux" "$stage/files/web"
install -m 755 linux/pi-gen/99-zocko/00-run.sh "$stage/"
install -m 644 linux/launcher.py linux/pcsetup.py linux/winegames.py linux/heroicgames.py linux/catalog.json "$stage/files/linux/"
install -m 644 web/index.html web/starter.zip "$stage/files/web/"
```

Setze im Build von pi-gen die Umgebungsvariable `ZOCKO_HANDHELD=1` für die Stufe. Die normale Einstellung ohne Variable installiert nur einen Menüeintrag. Der Handheld-Modus legt zusätzlich einen XDG-Autostart für die grafische Anmeldung an. Er ändert keine Passwörter oder Anmeldevorgaben. Der Test prüft die erzeugte Verzeichnisstruktur in einem temporären Zielsystem. Die Android-spezifischen Kerne und Windows-Komponenten sind kein Bestandteil dieses Linux-Schritts.

## GALAXIO OS von microSD oder USB

Mit den [GALAXIO-OS-Abbildern](os/README.md) lässt sich die Oberfläche direkt von einem separaten Medium starten. Das Pi-5-Image enthält einen eigenen ARM64-Kernel samt Gerätedaten. Das PC-Image nutzt GRUB für UEFI und klassisches BIOS. Beide enthalten ein schreibgeschütztes Basissystem und starten ohne Desktop-Anmeldung. Die oben beschriebene pi-gen-Stufe ist weiterhin eine unabhängige Option für Raspberry Pi OS.

## Weitere Hardware

Die APK und das Debian-Paket enthalten weder Bootloader noch Kernel oder Gerätetreiber. Für ein flashbares Android-Image braucht jedes Modell seine eigene passende Gerätebasis, etwa Herstellerquellen und einen unterstützten Build für Display, Touch, Tasten, Audio, Funk, Akku und Lüfter. Vor einer Verteilung sind die benötigten Nutzungsrechte, Signaturschlüssel, der Wiederherstellungsweg und ein getestetes Updateverfahren zu klären. Der Handheld-Modus ermöglicht bereits Tests ohne Änderungen an der Firmware.
