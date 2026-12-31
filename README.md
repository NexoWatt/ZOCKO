<p align="center"><img src="design/ZOCKO.png" alt="ZOCKO" width="216"></p>

# ZOCKO

**[ZOCKO herunterladen](https://nexowatt.github.io/ZOCKO/)** · [Im Browser spielen](https://nexowatt.github.io/ZOCKO/spielen/) · [USB-Updates](https://nexowatt.github.io/ZOCKO/#usb) · [Installationshilfe](https://nexowatt.github.io/ZOCKO/#installation)

## Neu in ZOCKO OS 0.12.35 (Beta)

**Bluetooth-Controller** · Bei PS4-kompatiblen Pads mit dem Namen „Wireless Controller“ fordert ZOCKO fehlende Spieleingaben direkt nach der Verbindung an. Bleibt die Eingabe aus, kannst du das betroffene Pad unter **System → Controller & Bluetooth → Spielerplätze** auswählen und **Eingabe verbinden** öffnen. Andere Spieler behalten ihre Verbindung.

**ZOCKO Graphics Engine 0.4.2** spart auf dem Raspberry Pi 5 Warteaufrufe und Speicher bei der EGL-Bildausgabe. Kipu & Taro startet auf dem Pi 5 mit 1080p. Wähle **System → Konsole → Videotreiber → ZOCKO Graphics Engine · Test → Dauerhaft**. Im Spiel auf Controller 1 **L3 + R3** eine Sekunde halten und loslassen. Die Anzeige nennt den erkannten Treiber, die verfügbaren Bildzeiten, V3D-Renderlast und Lüfterdrehzahl.

**Grafik testen** · Unter **Videotreiber → 3D-Test** bleibt der kurze 1080p-Test die Grundlage der Treiberautomatik. **Lasttest → CPU + GPU · 1080p** belastet zusätzlich die CPU. Die [Testanleitung](os/zge/3D-Test.md) erklärt die Messwerte und Abbruchgründe.

**Festtakt für Tests** · Unter **System → Konsole → Übertaktung** kannst du 2.800 MHz für die CPU und 1.050 MHz für V3D als Unter- und Obergrenze anfordern. Dieses Profil ist standardmäßig aus. Nur mit Datensicherung, funktionierender aktiver Kühlung und stabiler Stromversorgung testen. Übertaktung kann Abstürze und Datenverlust verursachen. [Taktprofile und Rückkehr zum Werkstakt](os/README.md#grafik-und-takt-am-raspberry-pi-5)

**Update mit Dauerboost** · Beende offene Spiele und wähle unter **System → Softwareupdate** zuerst **Mit Werkstakt neu starten**. Deine Boost-Einstellung bleibt gespeichert. Öffne anschließend **System → Softwareupdate → Beta → Jetzt prüfen**. Nach dem erfolgreichen Teststart kann ZOCKO den Dauerboost beim nächsten sauberen Neustart wieder laden.

**Spiele per USB** · Private Testspiele werden separat verteilt. [USB-Spielespeicher einrichten und Spiele installieren](os/README.md#testspiele-per-usb-installieren-und-aktualisieren)

**KARDYRON ab 1.0.1** · Im separat erhältlichen Spiel stehen **Ausgewogen** und **Performance** frei zur Verfügung. Für **Qualität** prüft ZOCKO bei jedem Start, ob Premium oder der Entwicklertest aktiv ist.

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
