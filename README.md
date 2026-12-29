<p align="center"><img src="design/ZOCKO.png" alt="ZOCKO" width="216"></p>

# ZOCKO

**[ZOCKO herunterladen](https://nexowatt.github.io/ZOCKO/)** · [Im Browser spielen](https://nexowatt.github.io/ZOCKO/spielen/) · [USB-Updates](https://nexowatt.github.io/ZOCKO/#usb) · [Installationshilfe](https://nexowatt.github.io/ZOCKO/#installation)

## Neu in [ZOCKO OS 0.12.18 (Beta)](https://github.com/NexoWatt/ZOCKO/releases/tag/v0.12.18)

- **Einmal koppeln, danach einschalten.** Ohne USB-Gamepad steuert der erste einsatzbereite Funkcontroller das Menü. Weitere Pads bekommen automatisch Platz 2, 3 und 4. Das gilt unabhängig vom Hersteller, sobald Linux das Pad als Gamepad erkennt.
- **[Zu zweit spielen](https://nexowatt.github.io/ZOCKO/#spielerplaetze)** · Schalte das zweite gekoppelte Pad auch nach dem Spielstart ein. Bei Standardbelegung in RetroArch, Dolphin und unterstützten Mednafen-Systemen erhält es automatisch den nächsten freien Platz. Die Spielerzahl wählst du im Spiel.
- **USB hat Vorrang.** Für zwei Funkpads auf Platz 1 und 2 ziehe weitere USB-Gamepads ab. Bei unterstützten Pro Controllern zeigen die LEDs den Spielerplatz.
- **Bluetooth verbunden, aber keine Eingabe?** Unter **System → Controller & Bluetooth → Spielerplätze** siehst du, ob ZOCKO noch auf den Treiber wartet. Bei erkannten Pro Controllern versucht ZOCKO, eine fehlgeschlagene Anmeldung selbst zu beheben.

Mit RetroArch, einem Testkern und simulierten Controllern unter Linux geprüft. Der Praxistest mit zwei GGiking-Pads auf dem Pi 5 steht aus.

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
