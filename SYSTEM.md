# ZOCKO als Handheld-Oberfläche

## Android heute

Installiere die einzelne ARM64-APK. Öffne **System → Handheld-Modus**. Prüfe den freien Speicher und die gemeldete Windows-Unterstützung. Wähle **Als Start-App wählen** und bestätige den Android-Dialog. Wenn dein Gerät eine eigene Auswahl für die Start-App anbietet, kannst du sie dort ändern. Die Home-Taste öffnet danach ZOCKO. Zur Rückkehr zum ursprünglichen Launcher wählst du unter **System → Handheld-Modus → Startbildschirm ändern** deine bisherige Start-App.

## Google Play und installierte Apps

**ZOCKO OS auf dem Pi 5 ab 0.12.22** · Unter **Apps → Google Play → Android auf dem Pi 5** kannst du [Android im Hintergrund einrichten](os/android/README.md). Für den experimentellen Betrieb sind 8 GiB freier Platz und rund 1,47 GB Download nötig. Mit **Android starten** und **Android öffnen** gelangst du zur Ersteinrichtung. Der Pi ist nicht Google-zertifiziert. Wähle **Play Store öffnen**, falls verfügbar. Die Installation weiterer Spiele hängt von Google und den jeweiligen Apps ab.

**ZOCKO OS auf Pi 5 oder PC** · Für OpenTTD wähle **Apps → Google Play → OpenTTD → Auf ZOCKO installieren**. ZOCKO prüft den Platz für die Linux-Fassung. Im Google-Dialog „Gerät auswählen“ würde die Android-Fassung an das dort ausgewählte Gerät gehen.

**ZOCKO auf Android** · Öffne den Play Store mit demselben Konto wie im Browser. [Google beschreibt die Verknüpfung hier](https://support.google.com/googleplay/answer/6178908?hl=de). Unter **Apps → Google Play → Gerät bei Google Play → Geräte bei Google verwalten** öffnest du die [Geräteliste](https://play.google.com/library/devices). Aktiviere dort bei Bedarf **In Menüs anzeigen**. Gib dem Android-Gerät den Alias **ZOCKO** und wähle **Aktualisieren**. Ein Alias ändert nur den angezeigten Namen. Falls Google die Anmeldung in der eingebetteten Ansicht ablehnt, öffne die Liste im Browser deines Smartphones oder PCs.

1. Wähle **Apps → Google Play → Google Play Store**. ZOCKO öffnet die vorhandene Store-App. Auf der Produktseite kannst du die Installation für dieses Gerät bestätigen. Der Store entscheidet über Verfügbarkeit, Kauf und Kompatibilität.
2. Kehre zu ZOCKO zurück. Öffne **Apps → Installiert → Installierte Apps anzeigen → Lokal anzeigen**. Die Liste enthält startbare Android-Apps im aktuellen Profil, auch Spiele und TV-Apps. ZOCKO fragt beim Zurückkehren erneut ab. Mit **Neu suchen** kannst du die Liste jederzeit aktualisieren.
3. **Sortierung** wechselt zwischen A–Z, Z–A und Kategorie. Wähle die Kachel und drücke **A**. Bedienung und Zurück-Taste in externen Apps hängen vom Anbieter ab. Android leitet Home zur gewählten Start-App.
4. Über **Android-Apps ausblenden** beendest du die Freigabe. Die Apps bleiben installiert. ZOCKO speichert die Sortierung und einen lokalen Schlüssel für die App-Zuordnung. Die Liste wird weder hochgeladen noch in den Favoriten oder im Verlauf gespeichert.

Nach der Freigabe kannst du erkannte Katalogspiele auch direkt unter **Apps → Google Play → Spiele** starten. Fehlt ein gerade installiertes Spiel, wähle nach Abschluss des Downloads **Aktualisieren**.

**Apps → Streaming** enthält YouTube, Netflix, Prime Video und Disney+. Bei erkannten Installationen steht „App starten“ zur Verfügung. Die Website und Google Play sind getrennte Ziele. Wiedergabe, Kopierschutz, Konto, Region und Eingabegeräte müssen zum Dienst passen. Die Android-TV-Variante benötigt ein kompatibles ARM64-Gerät mit System-WebView.

Fehlt der Store auf dem Gerät, kennzeichnet ZOCKO den [Webkatalog für kompatible Android-Geräte](https://support.google.com/googleplay/answer/113409). ZOCKO liefert keine Google-Dienste mit. Siehe [Play Protect-Zertifizierung](https://support.google.com/googleplay/answer/7165974).

Unter **Bibliothek → Android-Spiele** kannst du die Suche nach installierten Spielen einschalten. Dazu musst du ZOCKO nicht als Startbildschirm festlegen. ZOCKO prüft die Startmenü-Einträge des aktuellen Profils und zeigt nur aktivierte Apps mit Spielkategorie unter **Lokal** an. Die Liste bleibt auf dem Gerät. Bestätige den Start der gewünschten App und wechsle über die Android-App-Übersicht zurück zu ZOCKO. Über **Android-Spiele** kannst du die Suche ausschalten. Deine Spiele bleiben installiert.

Interne Spiele, Windows und Cloud verwenden verschiedene Ansichten derselben App. Die Anmeldeseite des Cloud-Dienstes erhält keinen Zugriff auf die native ZOCKO-Schnittstelle. Prüfe vor dem Anmelden die sichtbare Anbieter-Domain. Die Schaltfläche **Zurück zu ZOCKO** bleibt sichtbar. Auch Android-Zurück, L1 + R1 + Start oder F10 beenden diese Cloud-Ansicht. Login und Stream müssen vom Dienst in Android WebView unterstützt werden.

## Browser

In der gehosteten Webfassung haben eigene HTTPS-Seiten eine feste Rückkehrleiste. **Im Tab öffnen** eignet sich für gesperrte Einbettungen. Cloud-Dienste und Anmeldeseiten lassen sich über einen eigenen Tab aufrufen. Schließe ihn, um wieder zu ZOCKO zu wechseln. Die Web-Emulatoren starten auf der ZOCKO-Website. Mit der Rückkehrtaste im Spieler gelangst du wieder zur Auswahl.

## Linux heute

Unter **Apps → Installiert** kannst du die Liste einer laufenden Android-Sitzung für die aktuelle ZOCKO-Sitzung freigeben. Ein in Waydroid verfügbarer Store lässt sich direkt öffnen. Eine App wird vor dem Start erneut geprüft. Die separate Linux-Desktop-App setzt einen bereits laufenden Container voraus.

Auf einem Linux-Desktop mit Wayland erkennt ZOCKO Android-Spiele aus dem Katalog in einer bereits laufenden Waydroid-Sitzung. Öffne **Bibliothek → Neu suchen → Lokal**. ZOCKO prüft vor dem Start erneut, ob Waydroid und der Spieleintrag verfügbar sind. Die Gerätearchitektur und die Anforderungen des Spiels entscheiden, ob es läuft. ZOCKO OS verwendet X11. Auf dem Pi 5 kannst du mit microSD und einem eigenen Android-Laufwerk [direkt in Android starten](os/android/README.md). Dafür startet der Pi neu.

Die [eigene X11-Sitzung](linux/console/README.md) startet im Vollbild. **Super + Z** holt ZOCKO nach vorn. Cloud-Dienste nutzen standardmäßig ein eigenes Chromium-Profil je Anbieter. Mit **Alt + F4** beendest du das Streaming-Fenster. Webseiten öffnen im normalen, maximierten Fenster. In ZOCKO OS bleibt eine eigene Rückkehrleiste sichtbar. Unter **System → Cloud-Fenster** kannst du weiterhin den Standardbrowser wählen.

## Raspberry-Pi-Image vorbereiten

Der vorhandene pi-gen-Schritt unter `linux/pi-gen/99-zocko/` kann den Launcher im Zielsystem für den grafischen Sitzungsstart registrieren. Lege die Stufe nach der Installation des Desktops und Chromium ab. Die folgenden Befehle kopieren die für die Stufe benötigten Quellen an die gewünschte Stelle im eigenen pi-gen-Arbeitsverzeichnis. Führe sie aus dem ZOCKO-Projektordner aus.

```sh
make ui
stage="${PI_GEN_STAGE:?Zielordner einer eigenen Desktop-Stufe angeben}/99-zocko"
install -d "$stage/files/linux" "$stage/files/web"
install -m 755 linux/pi-gen/99-zocko/00-run.sh "$stage/"
install -m 644 linux/launcher.py linux/pcsetup.py linux/winegames.py linux/heroicgames.py linux/catalog.json "$stage/files/linux/"
install -m 644 web/index.html web/starter.zip "$stage/files/web/"
```

Setze im Build von pi-gen die Umgebungsvariable `ZOCKO_HANDHELD=1` für die Stufe. Die normale Einstellung ohne Variable installiert nur einen Menüeintrag. Der Handheld-Modus legt zusätzlich einen XDG-Autostart für die grafische Anmeldung an. Er ändert keine Passwörter oder Anmeldevorgaben. Der Test prüft die erzeugte Verzeichnisstruktur in einem temporären Zielsystem. Die Android-spezifischen Kerne und Windows-Komponenten sind kein Bestandteil dieses Linux-Schritts.

## ZOCKO OS von microSD oder USB

Mit den [ZOCKO-OS-Abbildern](os/README.md) lässt sich die Oberfläche direkt von einem separaten Medium starten. Das Pi-5-Image enthält einen eigenen ARM64-Kernel samt Gerätedaten. Das PC-Image nutzt GRUB für UEFI und klassisches BIOS. Beide enthalten ein schreibgeschütztes Basissystem und starten ohne Desktop-Anmeldung. Die oben beschriebene pi-gen-Stufe ist weiterhin eine unabhängige Option für Raspberry Pi OS.

## Weitere Hardware

Die APK und das Debian-Paket enthalten weder Bootloader noch Kernel oder Gerätetreiber. Für ein flashbares Android-Image braucht jedes Modell seine eigene passende Gerätebasis, etwa Herstellerquellen und einen unterstützten Build für Display, Touch, Tasten, Audio, Funk, Akku und Lüfter. Vor einer Verteilung sind die benötigten Nutzungsrechte, Signaturschlüssel, der Wiederherstellungsweg und ein getestetes Updateverfahren zu klären. Der Handheld-Modus ermöglicht bereits Tests ohne Änderungen an der Firmware.
