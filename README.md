<p align="center"><img src="docs/mark.svg" alt="" width="50"> &nbsp; <img src="docs/type.svg" alt="GALAXIO" width="246"></p>

# GALAXIO OS

**ZOCKO OS heißt jetzt GALAXIO OS.** Auf PC, AK1 und Raspberry Pi 5 kannst du lokale Spiele, Retro-Konsolen, Cloud-Gaming und Remote Play mit dem Controller steuern. Für Android und Linux gibt es die Oberfläche auch als App.

**[GALAXIO herunterladen](https://nexowatt.github.io/ZOCKO/)** · [Im Browser spielen](https://nexowatt.github.io/ZOCKO/spielen/) · [USB-Updates](https://nexowatt.github.io/ZOCKO/#usb) · [Installationshilfe](https://nexowatt.github.io/ZOCKO/#installation)

Die signierte Beta **0.12.54** und die Boot-ISO **0.12.53 R4** tragen noch den Namen ZOCKO. Lass die Namen der Dateien und Ordner unverändert. Für bereits eingerichtete Geräte genügt das Softwareupdate.

[![Vorschau der GALAXIO-Startseite mit der laufenden ASCHORBIT-Partie und fünf zuletzt gespielten Titeln](design/galaxio-home.jpg)](https://nexowatt.github.io/ZOCKO/)

*Vorschau der neuen Oberfläche. Die Beta 0.12.54 zeigt noch das bisherige Menü.*

## Neu in [ZOCKO OS 0.12.54 (Beta)](https://github.com/NexoWatt/ZOCKO/releases/tag/v0.12.54)

**HDMI am AK1** · Bleibt ein angezeigter HDMI-Ausgang stumm, beende laufende Spiele und Streams. Öffne **System → Geräte → Tonausgabe → Neu suchen** und wähle **Intel Stereo (48 kHz)**, sofern angeboten. Der PC-Testton prüft beide Kanäle gemeinsam und einzeln. [Hilfe zum HDMI-Ton](os/HARDWARE-MANAGER.md)

**Menü auf AK1 und Pi 5** · Bei unveränderten Geräten behält das Menü die Spielerzuordnung bei. Die Retro-Übersicht zählt die Spiele in einem Durchlauf. Die Hardwareanzeige vermeidet doppelte Abfragen.

**Update** · Wähle **System → Konsole → Softwareupdate → Kanal · Beta → Jetzt prüfen**. Für ein bereits installiertes ZOCKO OS brauchst du keine Neuinstallation. [USB-Update](https://nexowatt.github.io/ZOCKO/#usb)

## Bedienung und Grafik

**Startlogo und Ton** · In der Beta 0.12.54 siehst du beim Start noch das gelbe Z. Unter **System → Geräte → Startlogo & Ton** kannst du Ton und Animation auswählen.

**Spiele und Xbox Cloud beenden** · Speichere zuerst deinen Fortschritt. Drücke **Home, PS oder Guide** und bestätige **Spiel beenden** oder **Verbindung beenden**. GALAXIO zeigt an, wenn ein zugehöriger Prozess weiterläuft. Ein verbliebenes Fenster kannst du separat schließen. Laufende Downloads bleiben geschützt. [Sitzungen verwalten](os/README.md#weiterspielen)

**Spieltakt am Pi 5** · Wähle **System → Konsole → Spiele-Boost → Dynamisch** und bestätige einmal. Linux regelt die CPU während erkannter Spiele nach Last. Der V3D-Treiber behält die Kontrolle über den Grafiktakt. Beim Wechsel ins Menü endet die Anforderung. Die Einstellung bleibt gespeichert. Ein aktiver Festtakt erfordert zuerst einen Neustart mit Werkstakt. [Taktprofile](os/README.md#leistung-und-messwerte)

**Grafik am Pi 5** · ZGE 0.4.3 ist die Voreinstellung für kompatible Spiele, wenn noch keine Treiberwahl gespeichert ist. Eine bewusste Wahl des Werkstreibers und der Rückfall nach Abstürzen bleiben erhalten.

**Update bei aktivem Dauerboost oder Festtakt** · Beim Wechsel aus 0.12.35 zuerst unter **System → Softwareupdate → Mit Werkstakt neu starten** wechseln. Ab 0.12.36 kannst du das nächste Update im bestätigten Boostprofil online oder per USB vorbereiten. Nach deiner Bestätigung wechselt GALAXIO für Installation und Teststart automatisch zum Werkstakt. Das Profil bleibt gespeichert. [Ablauf und Rückfall auf Werkstakt](os/README.md#grafik-und-takt-am-raspberry-pi-5)

**GALAXIO Graphics Engine 0.4.3 (ZGE)** · Bei anhaltender GPU-Last wartet die EGL-Ausgabe kürzer. Kipu & Taro behält 1080p. Die Pi-Starter von KARDYRON und ASCHORBIT fordern ebenfalls 1920 × 1080 an. Interne Auflösung und Bildrate hängen vom Spiel und seinem Grafikprofil ab.

Unter **System → Konsole → Videotreiber** kannst du ZGE testen. Im Spiel auf Controller 1 **L3 + R3** eine Sekunde halten und loslassen. Die Anzeige zeigt bei unterstützter EGL-Ausgabe auch den längsten Bildabstand im letzten Messfenster. [Vergleich am Pi 5](os/zge/egl/README.md#vergleich-am-pi-5)

**Spiele per USB** · Private Testspiele werden separat verteilt. [USB-Spielespeicher einrichten und Spiele installieren](os/README.md#testspiele-per-usb-installieren-und-aktualisieren)

**KARDYRON ab 1.0.1** · Im separat erhältlichen Spiel stehen **Ausgewogen** und **Performance** frei zur Verfügung. Für **Qualität** prüft GALAXIO bei jedem Start, ob Premium oder der Entwicklertest aktiv ist.

**Vor dem Update von 0.12.22 oder 0.12.23 auf dem Pi 5** · Falls du Android im Hintergrund genutzt hast, sichere dort deine Spielstände und melde dich ab. Die bisherige Umgebung lässt sich danach in GALAXIO OS nicht mehr öffnen. [Hinweise zum Wechsel](os/android/README.md)

GALAXIO OS bleibt Open Source. Für Kipu & Taro gelten eigene Nutzungsbedingungen. Die Stabilität und die Bildrate bei unterschiedlichen Takten müssen auf dem jeweiligen Pi geprüft werden.

<a id="zocko-os-herunterladen-und-installieren"></a>

## [GALAXIO OS herunterladen](https://nexowatt.github.io/ZOCKO/#os) und installieren

**[PC und AK1 · Boot-ISO R4 herunterladen](https://nexowatt.github.io/ZOCKO/#ak1)** · Der [Installer für Rufus](https://nexowatt.github.io/ZOCKO/#ak1-hilfe) installiert ZOCKO OS 0.12.53 Beta direkt und offline auf Intel- und AMD-PCs mit x86-64, auch auf Notebooks und Mini-PCs. Unterstützt werden klassisches BIOS und 64-Bit-UEFI ohne Secure Boot. Du kannst leere Laufwerke oder bestehende Installationen wie Linux mit ext4, Windows oder ZOCKO auswählen. Für interne SATA-, NVMe- und eMMC-Laufwerke gelten die [Voraussetzungen des Installers](packaging-tools/ak1/README.md#internes-laufwerk-neu-einrichten). Verwende einen leeren Stick ab 8 GB und bei Nachfrage den DD-Abbild-Modus. Installiere nach dem ersten Start das [Beta-Update auf 0.12.54](https://nexowatt.github.io/ZOCKO/#online).

**Bei der Neuinstallation gehen alle Partitionen und Daten auf dem gewählten internen Laufwerk verloren.** Sichere deine Daten vorher extern, prüfe die Sicherung und trenne die Sicherungsplatte. Die Neuinstallation ersetzt keine sichere Datenlöschung.

Wähle das interne Laufwerk über seine Nummer. Bestätige die Sicherung mit `Ja`. Prüfe das Laufwerk erneut. Erst das zweite `Ja` startet die Neuinstallation. Bei beiden Fragen brichst du mit leerer Eingabe oder `Nein` ab. Nach erfolgreicher Installation drücke zum Ausschalten `Enter`. Ziehe den Stick erst danach ab. Für spätere Updates nutze **System → Konsole → Softwareupdate**.

### Weitere Abbilder

**Das Schreiben des Abbilds löscht alle Daten auf dem gewählten Laufwerk.** Sichere deine Daten und verwende ein separates Medium.

1. Lade das passende Abbild aus der Tabelle herunter. Für das aktuelle PC-Abbild empfehlen wir ein leeres Medium ab 32 GB. Start, System A und System B erhalten je 5 GiB. ROMs und Spiele liegen im gemeinsamen Datenbereich. Für das Pi-Standardabbild reichen 8 GB. Für Pi-Karten ab 64 GB gibt es auch die [Variante mit 40 GiB für ROMs](os/card/README.md).
2. Öffne das Abbild im Raspberry Pi Imager als eigenes Image. Falls nötig, entpacke es zuerst zur `.img`-Datei. Prüfe das Ziellaufwerk und starte den Schreibvorgang.
3. Starte dein Gerät vom neuen Medium.

| Gerät | Auswahl auf der Downloadseite | So startest du GALAXIO OS |
| --- | --- | --- |
| Raspberry Pi 5 | Pi 5 · Standard oder Pi 5 · ab 64 GB | Stecke die microSD-Karte in den ausgeschalteten Pi, verbinde den Bildschirm mit HDMI 0 und schalte den Pi ein. |
| PC (x86-64) | PC & Steam Deck | Wähle das USB-Laufwerk im Bootmenü. Bei erzwungenem Secure Boot startet das Abbild nicht. |
| Steam Deck | PC & Steam Deck | Halte beim Einschalten die Leiser-Taste gedrückt und wähle das USB-Laufwerk. |

<a id="zocko-os-aktualisieren"></a>

## GALAXIO OS aktualisieren

- **Online** – Öffne **System → Konsole → Softwareupdate**, stelle den Kanal auf **Beta** und wähle **Jetzt prüfen**. Installiere die angebotene Version und wähle **Neustart zum Testen**.
- **Per USB** – Kopiere [Update-ZIP und Signatur](https://nexowatt.github.io/ZOCKO/#usb) unverändert ins Hauptverzeichnis eines separaten FAT32- oder exFAT-Sticks. Wähle **System → Konsole → Softwareupdate → Update vom USB-Stick → USB-Stick prüfen** und bestätige die Installation. Sobald **Update bereit** erscheint, entferne den Update-Stick und wähle **Neustart zum Testen**.

<a id="zocko-mobile-und-desktop-installieren"></a>

## GALAXIO Mobile und Desktop installieren

- **[Android ab Version 8 (ARM64)](https://nexowatt.github.io/ZOCKO/#mobile)** – Öffne die APK und bestätige die Installation.
- **[Linux](https://nexowatt.github.io/ZOCKO/#desktop)** – Öffne das DEB-Paket mit der Paketverwaltung oder nutze die [ZIP-Installation](https://nexowatt.github.io/ZOCKO/#linux).

[Ausführliche OS-Anleitung](os/README.md) · [Alle Versionen auf GitHub](https://github.com/NexoWatt/ZOCKO/releases)
