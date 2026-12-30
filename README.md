<p align="center"><img src="design/ZOCKO.png" alt="ZOCKO" width="216"></p>

# ZOCKO

**[ZOCKO herunterladen](https://nexowatt.github.io/ZOCKO/)** · [Im Browser spielen](https://nexowatt.github.io/ZOCKO/spielen/) · [USB-Updates](https://nexowatt.github.io/ZOCKO/#usb) · [Installationshilfe](https://nexowatt.github.io/ZOCKO/#installation)

## Neu in [ZOCKO OS 0.12.26 (Beta)](https://github.com/NexoWatt/ZOCKO/releases/tag/v0.12.26)

**Kipu & Taro 1.6.0** bringt 64 längere Strecken mit Abzweigungen und 248 Kontrollpunkten. In der Zwischenwelt springt ihr mit **A** ins Portal. Der Vorspann läuft mit 30 Bildern pro Sekunde. Eine Korrektur der Tonausgabe verhindert, dass die Musik und die Spielgeräusche beim Umrechnen der Abtastrate abbrechen.

- **Spiel aktualisieren** · Beende das Spiel, installiere das Systemupdate und wähle nach dem Neustart **Store → Kostenlose Spiele → Kipu & Taro → Aktualisieren**. Auf dem Pi 5 ist das kostenlose Paket enthalten. Auf dem PC bestätigst du den Download. Die drei Speicherplätze bleiben erhalten. [Spielanleitung](os/README.md#kipu-und-taro-installieren)
- **Titelbilder** · Jedes eigene Spiel im ZOCKO-Store hat ein eigenes Titelbild. Es erscheint auch offline in der Bibliothek, im Schnellstart und in der Spielansicht.
- **Speicherplatz prüfen** · Unter **System → Speicherplatz** siehst du den verfügbaren Platz für Spiele und Updates sowie die freie Kapazität der Startpartition. Abgebrochene Update-Downloads kannst du nach Bestätigung löschen.

**Vor dem Update von 0.12.22 oder 0.12.23 auf dem Pi 5** · Falls du Android im Hintergrund genutzt hast, sichere dort deine Spielstände und melde dich ab. Die bisherige Umgebung lässt sich danach in ZOCKO OS nicht mehr öffnen. [Hinweise zum Wechsel](os/android/README.md)

ZOCKO OS bleibt Open Source. Für Kipu & Taro gelten eigene Nutzungsbedingungen. Die Tests liefen auf dem PC und unter ARM64-Emulation. HDMI-Ton und Bildrate am echten Pi 5 stehen noch zur Prüfung aus.

## [ZOCKO OS herunterladen](https://nexowatt.github.io/ZOCKO/#os) und installieren

**Das Schreiben des Abbilds löscht alle Daten auf dem gewählten Laufwerk.** Sichere deine Daten und verwende ein separates Medium.

1. Lade das passende Abbild aus der Tabelle herunter. Das Standardabbild benötigt mindestens 8 GB. Für Pi-Karten ab 64 GB gibt es auch die [Variante mit 40 GiB für ROMs](os/card/README.md).
2. Öffne das Abbild im Raspberry Pi Imager als eigenes Image. Falls nötig, entpacke es zuerst zur `.img`-Datei. Prüfe das Ziellaufwerk und starte den Schreibvorgang.
3. Starte dein Gerät vom neuen Medium.

| Gerät | Auswahl auf der Downloadseite | So startest du ZOCKO OS |
| --- | --- | --- |
| Raspberry Pi 5 | Pi 5 · Standard oder Pi 5 · ab 64 GB | Stecke die microSD-Karte in den ausgeschalteten Pi, verbinde den Bildschirm mit HDMI 0 und schalte den Pi ein. |
| PC (x86-64) | PC & Steam Deck | Wähle das USB-Laufwerk im Bootmenü. Bei erzwungenem Secure Boot startet das Abbild nicht. |
| Steam Deck | PC & Steam Deck | Halte beim Einschalten die Leiser-Taste gedrückt und wähle das USB-Laufwerk. |

## ZOCKO OS aktualisieren

- **Online** – Öffne **System → Softwareupdate**, stelle den Kanal auf **Beta** und wähle **Jetzt prüfen**. Installiere die angebotene Version und wähle **Neustart zum Testen**.
- **Per USB** – Kopiere [Update-ZIP und Signatur](https://nexowatt.github.io/ZOCKO/#usb) unverändert ins Hauptverzeichnis eines separaten FAT32- oder exFAT-Sticks. Wähle **System → Softwareupdate → Update vom USB-Stick → USB-Stick prüfen** und bestätige die Installation. Sobald **Update bereit** erscheint, entferne den Update-Stick und wähle **Neustart zum Testen**.

## ZOCKO Mobile und Desktop installieren

- **[Android ab Version 8 (ARM64)](https://nexowatt.github.io/ZOCKO/#mobile)** – Öffne die APK und bestätige die Installation.
- **[Linux](https://nexowatt.github.io/ZOCKO/#desktop)** – Öffne das DEB-Paket mit der Paketverwaltung oder nutze die [ZIP-Installation](https://nexowatt.github.io/ZOCKO/#linux).

[Ausführliche OS-Anleitung](os/README.md) · [Alle Versionen auf GitHub](https://github.com/NexoWatt/ZOCKO/releases)
