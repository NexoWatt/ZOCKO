<p align="center"><img src="design/ZOCKO.png" alt="ZOCKO" width="216"></p>

# ZOCKO

**[ZOCKO herunterladen](https://nexowatt.github.io/ZOCKO/)** · [Im Browser spielen](https://nexowatt.github.io/ZOCKO/spielen/) · [USB-Updates](https://nexowatt.github.io/ZOCKO/#usb) · [Installationshilfe](https://nexowatt.github.io/ZOCKO/#installation)

## Neu in ZOCKO OS 0.12.31 (Beta)

**Spielesticks mit mehreren Partitionen** funktionieren, wenn genau eine geeignete Partition den Ordner `ROMs` enthält. Wähle **Retro → Spiel hinzufügen → USB-Spielespeicher → Als Spielespeicher nutzen**. ZOCKO sucht schreibgeschützt. Bei mehreren passenden Spieleordnern meldet es den Konflikt. Das Premium-Menü unterscheidet Verbindungsfehler, fehlende Dateien und einen Testpass für eine andere Beta.

**Signierte Entwicklungsfassungen** lassen sich in dieser Beta per USB ohne Testpass installieren, aktualisieren und offline spielen. Die Spiele werden separat verteilt. Premium-Vollversionen und die übrigen Premium-Funktionen brauchen weiterhin eine Freischaltung.

**Cloud durchsuchen** · Drücke **Y** oder wähle vom ersten Spiel aus **↑** und **A**. Auf der Bildschirmtastatur bestätigt **A** einen Buchstaben, **X** löscht und **Y** setzt ein Leerzeichen. **Start** markiert den ersten Treffer. **B** verwirft die Eingabe.

**ZOCKO Graphics Engine 0.3.0 für den Raspberry Pi 5** vergleicht den Werkstreiber und zwei ZGE-Varianten. Unter **System → Konsole → Videotreiber** kannst du drei Messrunden starten, die Render-FPS und Bildzeiten vergleichen und die automatische Auswahl für kompatible Spiele einschalten. Der Lasttest dauert etwa fünf Minuten.

**Übertaktung → Nur für Spiele** bleibt zunächst aus. Erst beim bestätigten Start eines unterstützten Spiels wechselt der Pi per Neustart auf 2.800 MHz CPU und 1.050 MHz V3D. Nach Spielende kehrt er per Neustart zum Werkstakt zurück. Aktive Kühlung, geeignete Stromversorgung und Sicherung verwenden.

Für das Update aus einem früheren Taktversuch zunächst normal neu starten. Dann **System → Softwareupdate → Beta → Jetzt prüfen** wählen. [Anleitung und Grenzen](os/README.md#grafik-und-takt-am-raspberry-pi-5) · [Spiele vom USB-Stick](os/README.md#testspiele-per-usb-installieren-und-aktualisieren)

**Vor dem Update von 0.12.22 oder 0.12.23 auf dem Pi 5** · Falls du Android im Hintergrund genutzt hast, sichere dort deine Spielstände und melde dich ab. Die bisherige Umgebung lässt sich danach in ZOCKO OS nicht mehr öffnen. [Hinweise zum Wechsel](os/android/README.md)

ZOCKO OS bleibt Open Source. Für Kipu & Taro gelten eigene Nutzungsbedingungen. Die Stabilität und die Bildrate bei unterschiedlichen Takten müssen auf dem jeweiligen Pi geprüft werden.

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
