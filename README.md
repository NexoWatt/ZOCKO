<p align="center"><img src="design/ZOCKO.png" alt="ZOCKO" width="216"></p>

# ZOCKO

**[ZOCKO herunterladen](https://nexowatt.github.io/ZOCKO/)** · [Im Browser spielen](https://nexowatt.github.io/ZOCKO/spielen/) · [USB-Updates](https://nexowatt.github.io/ZOCKO/#usb) · [Installationshilfe](https://nexowatt.github.io/ZOCKO/#installation)

## Neu in ZOCKO OS 0.12.32 (Beta)

**Spiele suchen** · Klicke oder tippe in die Suchzeile. Mit dem Controller öffnest du die Tastatur über **Y** oder über **↑** vom ersten Treffer und **A**. **Suchen** oder **Start** markiert den ersten Treffer in der aktuellen Rubrik, **B** verwirft die Eingabe. Das funktioniert in Bibliothek, Retro, Game Center, Store und Cloud.

**Grafiktest auf dem Raspberry Pi 5** · Für **Automatisch pro Spiel** genügt der **1080p-Kurztest** unter **System → Konsole → Videotreiber → 3D-Test**. 720p und der fünfminütige Lasttest sind optional. Du siehst die laufende Runde und den Treiber. Das Ergebnis nennt die Bildzeit in Prozent als „kürzer“ oder „länger“ im Vergleich zum Werkstreiber. Bleibt ein Schutzwert beim Lasttest unlesbar, stoppt der Test und nennt ihn.

**Pi 5 mit Dauerboost** · Unter **System → Konsole → Übertaktung** kannst du **Dauerboost …** wählen. Nach der einmaligen Bestätigung gilt der Spieltakt auch im Menü. Das Beenden oder Wechseln von Spielen löst keinen Neustart aus. Nach sauberem Ausschalten lädt der Pi das Profil mit einem zusätzlichen Startschritt. Bei einem Fehlstart bleibt der Boost pausiert. Für Updates kannst du vorübergehend mit Werkstakt starten. Die Einstellung bleibt gespeichert. [Risiken und Ablauf](os/README.md#grafik-und-takt-am-raspberry-pi-5)

**Nach dem Ausschalten** · Unter **System → Konsole → Grafik & Leistung** zeigt der Pi 5 Informationen zum aktuellen Start und zum letzten erfassten Systemlauf. Ein Tastendruck vor dem Laden von ZOCKO lässt sich damit nicht erkennen. [Startproblem eingrenzen](os/README.md#start-am-raspberry-pi-5-prüfen)

**USB-Testspiele** · Signierte Entwicklungsfassungen lassen sich auch in dieser Beta ohne Testpass installieren, aktualisieren und offline spielen. Die Spiele werden separat verteilt. Für Premium-Vollversionen ist weiterhin eine Freischaltung erforderlich.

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
