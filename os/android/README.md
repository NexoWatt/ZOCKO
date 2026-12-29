# Android auf dem Raspberry Pi 5

## Android im Hintergrund ab 0.12.22 · experimentell

Mit ZOCKO OS auf einem Raspberry Pi 5 kannst du [Waydroid](https://waydro.id/) über das Menü einrichten. Android läuft nach dem Start in einem Linux-Container. ZOCKO bleibt geöffnet. Der Android-Start von USB ist eine separate Option weiter unten.

### Einrichten und Spiele installieren

1. Prüfe unter **System → Speicherplatz**, dass du mindestens **8 GiB frei** hast. Plane zusätzlich Platz für Spiele ein. Halte Maus und Tastatur bereit.
2. Wähle **Apps → Google Play → Android auf dem Pi 5 → Download prüfen**. Mit **Herunterladen und installieren** bestätigst du den einmaligen Download von rund 1,47 GB über SourceForge. Du kannst währenddessen ins Menü zurückkehren. Die Karte muss im Pi bleiben.
3. Öffne dieselbe Kachel und wähle **Android starten**. Beim ersten Start kann die Einrichtung einige Minuten dauern. Wähle **Android öffnen** für die Android-Oberfläche.
4. Sobald der Play Store als startbare App erkannt ist, erscheint **Play Store öffnen**. Suche Spiele direkt dort. Die Auswahl ist unabhängig vom ZOCKO-Katalog. Anmeldung, Installation und Updates erfolgen in Android. Der Google-Dialog im Linux-Browser kann weiterhin das Smartphone als Ziel anzeigen.
5. Mit **Home** oder **Super + Z** kommst du zurück. Unter **Installierte Apps** kannst du die lokale Liste der startbaren Apps freigeben. Spiele außerhalb des ZOCKO-Katalogs stehen in dieser Liste, sobald Android sie meldet. Bei Bedarf aktualisiere die Liste.
6. Speichere vor dem Beenden deine Spiele. **Android beenden** schließt alle Android-Apps. Installierte Spiele und Einstellungen bleiben auf der Datenpartition. Nach einem Neustart wählst du wieder **Android starten**. Zum Einrichten ist kein Neustart erforderlich.

### Wenn Spiele oder die Anmeldung fehlen

Der Pi ist durch die Einrichtung **kein von Google zertifiziertes Android-Gerät**. [Google beschreibt mögliche Einschränkungen](https://support.google.com/googleplay/answer/7165974?hl=de). Der [Hinweis von Waydroid zu Google Play](https://docs.waydro.id/faq/google-play-certification) gilt auch für das ARM64-Abbild. Google kann die Anmeldung oder eine App ablehnen. Spiele können beispielsweise Touch-Eingabe, bestimmte Grafikfunktionen oder eine Integritätsprüfung benötigen. Die Controller-Steuerung des ZOCKO-Menüs gilt nicht automatisch für Android-Apps. Prüfe zunächst ein kostenloses Spiel. Verwende auf einem ungetesteten System keine sensiblen Konten.

**Wenn Google „Gerät ist nicht zertifiziert“ meldet** · In der laufenden Sitzung findest du **Google-Anmeldung prüfen → Geräte-ID anzeigen**. Nur nach deiner Bestätigung liest ZOCKO die numerische Android-ID des Google Services Framework aus dem Container. Der QR-Code enthält nur die öffentliche [Registrierungsseite von Google](https://www.google.com/android/uncertified). Falls Google die Registrierung für dein eigenes Konto anbietet, trage die Nummer dort selbst ein. Teile sie nicht im Chat oder auf einem Foto. Warte einige Minuten, beende Android und starte es erneut. Diese Registrierung ersetzt keine Herstellerzertifizierung und garantiert keinen Zugang zu bestimmten Spielen.

Bei einem abgebrochenen Download öffne die Kachel erneut und prüfe Netzwerk, Uhrzeit und freien Speicher. Wenn Android nicht reagiert, wähle **Android beenden** und starte es erneut. Spiele und Konten werden auf dem Pi gespeichert. Ein Systemwechsel oder ein Rollback entfernt diese Daten nicht. Melde dich vor der Weitergabe des Geräts in Android ab und sichere deine Spielstände.

### Herkunft und Teststand

ZOCKO liefert die Hostwerkzeuge mit. Beim bestätigten Download prüft es Größe und SHA-256 der festgelegten ZIP-Dateien aus den Waydroid-Verzeichnissen [System, ARM64 GAPPS](https://ota.waydro.id/system/lineage/waydroid_arm64/GAPPS.json) und [Vendor, ARM64 MAINLINE](https://ota.waydro.id/vendor/waydroid_arm64/MAINLINE.json). Die Basisabbilder sind an diese Ausgabe gebunden. Der Container hat keinen automatischen System-Updater. Die geprüften Abbilder liegen unter `/data/waydroid`, die Benutzerdaten im persistenten ZOCKO-Profil. Der Zugriff auf den Play Store erfolgt in Android. ZOCKO benötigt dafür kein Google-Passwort.

Geprüft wurden die ARM64-Hostwerkzeuge, die Paketquellen, die Menüabläufe und die Sitzungssteuerung mit simulierten Geräteantworten. Die vollständige Inbetriebnahme auf dem Pi 5 einschließlich der Anmeldung bei Google, Beschleunigung, Ton und Eingabegeräte ist noch offen.

## Android vom USB-Laufwerk

ZOCKO kann einen Raspberry Pi 5 Model B für den nächsten Start auf ein eigenes Android-USB-Laufwerk umschalten. Android läuft dabei direkt auf dem Pi. Der Wechsel erfordert einen Neustart. **Die Funktion ist experimentell. Ein Start mit dem hier beschriebenen Android-Abbild auf einem echten Pi 5 wurde im Rahmen dieser Freigabe nicht geprüft.**

## Vorbereiten

Du brauchst ZOCKO OS auf einer microSD-Karte, einen Pi 5 Model B mit mindestens 2 GB RAM und einen [Pi-5-Bootloader ab 14. Januar 2025](https://github.com/raspberrypi/rpi-eeprom/blob/master/firmware-2712/release-notes.md). Verwende ein eigenes bootfähiges USB-Laufwerk mit ausreichend Kapazität, zum Beispiel 32 GB oder mehr. Für die Vorbereitung eignen sich ein Computer mit Python 3.9 oder neuer und [Raspberry Pi Imager](https://www.raspberrypi.com/software/).

**Sichere deine Daten. Beim Schreiben des Abbilds wird das gewählte USB-Laufwerk gelöscht.** Halte die ZOCKO-microSD und andere wertvolle Laufwerke beim Schreiben getrennt. Das ZOCKO-Softwareupdate und das Android-Startlaufwerk haben unterschiedliche Aufgaben.

1. Lade das vollständige Abbild [LineageOS 24.0 für Raspberry Pi 5 von KonstaKANG](https://konstakang.com/devices/rpi5/LineageOS24/) direkt beim Anbieter herunter. Das Prüfprogramm unterstützt die Datei `lineage-24.0-20261118-UNOFFICIAL-KonstaKANG-rpi5.zip`. Das kleinere OTA-Paket eignet sich nur für bestehende Android-Installationen.
2. Lege [prepare.py](prepare.py) und die ZIP-Datei in einen Ordner mit mindestens 17 GB freiem Platz und Unterstützung für Dateien über 4 GB. Öffne dort ein Terminal. Unter Windows kannst du `python3` durch `py -3` ersetzen.
3. Erstelle mit diesem Befehl eine neue Datei im selben Ordner.

   ```sh
   python3 prepare.py lineage-24.0-20261118-UNOFFICIAL-KonstaKANG-rpi5.zip
   ```

   Das Programm prüft zuerst die [vom Anbieter veröffentlichte SHA-256-Prüfsumme](https://github.com/KonstaT/KonstaT.github.io/blob/main/_devices/rpi5/LineageOS24.md). Danach entpackt es die IMG-Datei und schaltet nur in der neuen Kopie die Android-Startoption von SD auf USB um. Es überschreibt weder vorhandene Dateien noch Laufwerke.

   ```text
   127efdcf6cec06c019a469c9faef5e8bd96b98cc6cb4c44f082097fa4953bde0
   ```

4. Wähle im Raspberry Pi Imager über **Eigenes Image** die Datei `ZOCKO-Android-USB-rpi5.img`. Prüfe, dass das Ziel das separate USB-Laufwerk ist. Schreibe das Abbild und lass den Imager den Schreibvorgang überprüfen.
5. Teste den ersten Start nach der [Anleitung des Anbieters](https://konstakang.com/devices/rpi5/LineageOS24/). Schalte den Pi aus, nimm die microSD heraus und starte mit dem Android-USB-Laufwerk. Schließe die Android-Einrichtung ab. Falls gewünscht, installiere anschließend die ARM64-APK aus den [ZOCKO-Freigaben](https://github.com/NexoWatt/ZOCKO/releases). Unter **Bibliothek → Android-Spiele** kannst du die lokale Suche einschalten.
6. Schalte Android vollständig aus, ziehe das USB-Laufwerk ab und stecke die ZOCKO-Karte wieder ein.

Falls die ZIP-Prüfsumme abweicht, verwende die Datei erst nach Klärung ihrer Herkunft. Bei einem anderen überprüften Pi-5-Abbild mit passender Struktur kannst du die USB-Startoption nach der Anleitung des Anbieters selbst auf der ersten FAT-Partition des **Android-Laufwerks** in `config.txt` einstellen. Lass die ZOCKO-Startpartition unverändert.

```ini
#dtoverlay=android-sdcard
dtoverlay=android-usb
#dtoverlay=android-nvme
```

## Zwischen ZOCKO und Android wechseln

1. Starte ZOCKO von der microSD. Schließe das vorbereitete Android-Laufwerk als einzigen USB-Massenspeicher an. Entferne auch andere USB-Sticks und Kartenleser.
2. Speichere laufende Spiele und schließe externe Apps. Beende gegebenenfalls das Softwareupdate samt Neustart.
3. Öffne **Bibliothek → Lokal spielen → Weitere Optionen → Android auf dem Pi 5 → Android-Laufwerk prüfen**. Bestätige den Neustart innerhalb von 90 Sekunden. Lass das USB-Laufwerk während des Wechsels angeschlossen und verändere die USB-Verkabelung nicht.
4. Zur Rückkehr schaltest du Android vollständig aus. Ziehe das USB-Laufwerk ab und starte den Pi wieder mit der ZOCKO-Karte. Falls Android nicht startet, schalte den Pi aus und kehre auf diesem Weg zu ZOCKO zurück.

**Verwende nur ein persönlich geprüftes, vertrauenswürdiges Laufwerk.** Android kann bei eingelegter microSD auf die ZOCKO-Karte zugreifen. Bestätige in Android keine Formatierung dieser Karte. Für den vollständig getrennten Betrieb kannst du den Pi ausschalten und die SD-Karte für den gesamten Android-Betrieb herausnehmen. Der Anbieter beschreibt den USB-Start mit entfernter SD-Karte. Der gemeinsame Betrieb beider Laufwerke ist die experimentelle Erweiterung von ZOCKO.

Der genannte Android-Build ist inoffiziell, laut Anbieter für private und andere nicht kommerzielle Nutzung vorgesehen und wird von ZOCKO nicht mitgeliefert. Laut Anbieter läuft SELinux im permissiven Modus und die Nutzerdaten sind unverschlüsselt. Vermeide sensible Daten. Einzelne Spiele können an Android-Version, Grafiktreiber, Eingabegeräten, Kopierschutz oder fehlenden Diensten scheitern.

## Was die Prüfung abdeckt

- Die Firmware muss den Pi 5 und einen SD-Start melden. ZOCKO prüft den Bootloader, die Firmware-Schnittstelle und die Speicherausstattung. Die nötige [einmalige Startreihenfolge](https://www.raspberrypi.com/documentation/computers/config_txt.html#set_reboot_order) steht ab dem genannten Bootloader-Stand zur Verfügung.
- ZOCKO bindet nur die erste Partition eines eindeutigen, unbenutzten USB-Mediums kurzzeitig schreibgeschützt ein. Es prüft die Pi-5-Startdateien, den Android-USB-Eintrag, den Kernel und den Gerätebaum. Beim Bestätigen prüft es die Datenträgerkennung und die Prüfsumme der Startdateien erneut. Ein Austausch erfordert eine neue Prüfung. Die Prüfung der Startdateien allein belegt weder die Herkunft des gesamten Laufwerks noch die Spielbarkeit eines Titels.
- Ein ausstehendes ZOCKO-Update, ein Teststart oder eine laufende externe Anwendung verhindern den Wechsel. Die Bestätigung gilt einmalig. Die Firmware erhält über `/dev/vcio` den Befehl `set_reboot_order=0xf14`. Gemäß [Raspberry Pi BOOT_ORDER](https://www.raspberrypi.com/documentation/computers/raspberry-pi.html#BOOT_ORDER) versucht sie zuerst USB, dann SD. Der Bootloader verbraucht diese Auswahl beim nächsten Neustart. Der normale Bootloader-Eintrag im EEPROM sowie die A/B-Startdateien bleiben unverändert. Kann der Neustart nicht bestätigt werden, versucht ZOCKO als einmalige Rückfalloption ausschließlich SD.
- Der Prüfstand verwendet simulierte USB-Geräte, Firmwareantworten und Neustarts. Mit `python3 -B os/android/test_android_boot.py` lassen sich die Tests unter Linux ausführen. Die Tests schreiben keine Geräte und starten keinen Rechner neu.
