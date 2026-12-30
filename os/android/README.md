# Android auf dem Raspberry Pi 5

**Wechsel von 0.12.22 oder 0.12.23** · Der experimentelle Android-Dienst im Hintergrund entfällt. Sichere benötigte Spielstände vor dem Update in der bisherigen Android-Sitzung und melde dich dort ab. Das Update lässt heruntergeladene Abbilder und Profildaten auf der Datenpartition liegen. Sie belegen weiterhin Speicherplatz. Die separate Android-Installation auf USB übernimmt diese Daten nicht automatisch.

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
