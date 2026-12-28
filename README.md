<p align="center"><img src="design/ZOCKO.png" alt="ZOCKO" width="216"></p>

# ZOCKO

**[ZOCKO herunterladen](https://nexowatt.github.io/ZOCKO/)** · [Im Browser spielen](https://nexowatt.github.io/ZOCKO/spielen/) · [USB-Updates](https://nexowatt.github.io/ZOCKO/#usb) · [Installationshilfe](https://nexowatt.github.io/ZOCKO/#installation)

## Neu in [ZOCKO OS 0.12.9 (Beta)](https://github.com/NexoWatt/ZOCKO/releases/tag/v0.12.9)

- **Anmelden** – Ein Klick oder Tipp ins sichtbare E-Mail-, Passwort- oder Suchfeld öffnet die Bildschirmtastatur jetzt auch im normalen Cloud-Spielmodus. Im Webmodus kannst du mit **L1 / R1** ein Feld anwählen. [Bedienung und Ausnahmen](https://nexowatt.github.io/ZOCKO/#cloud-pad)
- **Steam auf dem Pi 5** – Der Fehler „Ungültiger Eintrag im Steam-Archiv“ ist behoben. Wähle **System → Spiele → Steam für ARM64 → Steam herunterladen**. [Einrichtung und Grenzen](os/steam/ARM64.md)
- **Controller am 4K-Fernseher** – Unter **System → Controller & Bluetooth** passen sich Texte, Spielerplätze und Kopplungscodes der Bildschirmgröße an. Das gilt auch beim ersten Start.
- **Cloud-Steuerung** – Bei verspäteter Reaktion kannst du **Cloud → Dienste → Stream einstellen → Direkt** testen. Bei Bildaussetzern gibt es **Ruhiges Bild**. Speichere die Partie und starte das Cloud-Fenster nach dem Wechsel neu. [Hilfe für Luna und Pi 5](os/README.md#spiele-und-bedienung)
- **Cloud-Spiel wechseln** – Speichere im Spiel. Drücke Home, PS oder Guide und bestätige unter **Aktive Sitzung → Verbindung beenden**. Bleibt der Start bei **Aktualisieren** hängen, wähle **Start freigeben**.
- **Grafik auf Pi 5 und Mini-PC** – Unter **Grafik für dieses Spiel** kannst du [Emulatorprofile und RetroArch-FPS](os/menu/GRAPHICS.md) auswählen. Am Pi 5 bietet **System → Grafik & Leistung → HDMI** bei passenden Bildschirmen einen Test mit 1080p und rund 60 Hz.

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
