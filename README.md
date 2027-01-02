<p align="center"><img src="design/ZOCKO.png" alt="ZOCKO" width="216"></p>

# ZOCKO

**[ZOCKO herunterladen](https://nexowatt.github.io/ZOCKO/)** · [Im Browser spielen](https://nexowatt.github.io/ZOCKO/spielen/) · [USB-Updates](https://nexowatt.github.io/ZOCKO/#usb) · [Installationshilfe](https://nexowatt.github.io/ZOCKO/#installation)

## Neu in ZOCKO OS 0.12.48 (Beta)

**3D-Test am PC** · Unter **System → Konsole → Grafikeinstellungen → 3D-Test → Spielelast** misst du 30 Sekunden lang drei Szenen in 1080p, 1440p oder 4K. Der Fernseher bleibt im gewählten Modus. Die Kurve zeigt, wann die Bildrate einbricht.

**FPS im Spiel** · In den **Grafikeinstellungen** kannst du für Kipu & Taro, ASCHORBIT und KARDYRON auf kompatiblen Mesa-OpenGL-Treibern eine Live-Anzeige einschalten. Starte das Spiel danach erneut.

**CPU-Lüfter am PC** · Unter **System → Konsole → Spiele-Boost → CPU-Lüfter** siehst du die Temperatur und, wenn verfügbar, die Drehzahl. Unterstützt dein Gerät die optionale Zusatzkühlung, kann ZOCKO ab 70 °C die höchste Lüfterstufe anfordern. Die Geräteautomatik behält Vorrang.

**PC-Menü im Leerlauf** · Ohne verbundenes Pad wartet das Menü auf das Verbindungssignal. Bei ruhenden Controllern entfällt ein Teil der Eingabeverarbeitung.

### Seit 0.12.47

**Bluetooth und Spielerplätze** · Schalte das gekoppelte und freigegebene Pad im gewohnten Modus ein. ZOCKO wartet beim Start auf verspätete Funkadapter und versucht nach einem kurzen Abbruch zuerst, den gerade verlorenen Spieler zurückzuholen. Ist nur ein Controller da, bedient er das Menü und behält seinen gewählten Platz für die nächste Mehrspielerrunde. [Spielerplätze und Kopplung](https://nexowatt.github.io/ZOCKO/#spielerplaetze)

**PC und Pi 5** · Mehr Bluetooth-, WLAN- und LAN-Adapter erhalten die passende Firmware. Auf dem PC kommen zusätzliche Grafik- und Audiofirmware sowie Realtek-Kartenleser beim Systemstart hinzu. Für ein bestehendes ZOCKO OS genügt **System → Konsole → Softwareupdate → Beta**.

**HDMI am PC** · Für einen einzelnen passenden Fernseher ist 1080p mit 60 Hz der Standard. ZOCKO kann jetzt den HDMI-Ausgang aktivieren, auch wenn die Soundkarte zunächst auf Analog steht. Wähle bei Bedarf **System → Geräte → Tonausgabe → HDMI** und dann **Testton**.

**Start und Steuerung** · Der PC zeigt das Standbild früher, sobald die grafische Oberfläche bereit ist. Das PC-Menü reagiert früher auf gehaltene Richtungstasten. Bei niedriger Bildrate fragt das aktive Konsolenmenü kurze Tastendrücke auch zwischen zwei Bildern ab.

**Xbox Cloud** · Auch wenn die Seite ein Cookie-Fenster erst später einblendet, kannst du mit dem linken Stick und A oder Kreuz selbst auswählen.

## Bedienung und Grafik

**3D-Startlogo** · Das gelbe Z dreht sich mit beleuchteten Kanten ins Bild. Unter **System → Geräte → Startlogo & Ton** kannst du Ton und Animation auswählen.

**Spiele und Xbox Cloud beenden** · Speichere zuerst deinen Fortschritt. Drücke **Home, PS oder Guide** und bestätige **Spiel beenden** oder **Verbindung beenden**. ZOCKO zeigt an, wenn ein zugehöriger Prozess weiterläuft. Ein verbliebenes Fenster kannst du separat schließen. Laufende Downloads bleiben geschützt. [Sitzungen verwalten](os/README.md#weiterspielen)

**Spieltakt am Pi 5** · Wähle **System → Konsole → Spiele-Boost → Dynamisch** und bestätige einmal. Linux regelt die CPU während erkannter Spiele nach Last. Der V3D-Treiber behält die Kontrolle über den Grafiktakt. Beim Wechsel ins Menü endet die Anforderung. Die Einstellung bleibt gespeichert. Ein aktiver Festtakt erfordert zuerst einen Neustart mit Werkstakt. [Taktprofile](os/README.md#leistung-und-messwerte)

**Grafik am Pi 5** · ZGE 0.4.3 ist die Voreinstellung für kompatible Spiele, wenn noch keine Treiberwahl gespeichert ist. Eine bewusste Wahl des Werkstreibers und der Rückfall nach Abstürzen bleiben erhalten.

**Update bei aktivem Dauerboost oder Festtakt** · Beim Wechsel aus 0.12.35 zuerst unter **System → Softwareupdate → Mit Werkstakt neu starten** wechseln. Ab 0.12.36 kannst du das nächste Update im bestätigten Boostprofil online oder per USB vorbereiten. Nach deiner Bestätigung wechselt ZOCKO für Installation und Teststart automatisch zum Werkstakt. Das Profil bleibt gespeichert. [Ablauf und Rückfall auf Werkstakt](os/README.md#grafik-und-takt-am-raspberry-pi-5)

**ZOCKO Graphics Engine 0.4.3** · Bei anhaltender GPU-Last wartet die EGL-Ausgabe kürzer. Kipu & Taro behält 1080p. Die Pi-Starter von KARDYRON und ASCHORBIT fordern ebenfalls 1920 × 1080 an. Interne Auflösung und Bildrate hängen vom Spiel und seinem Grafikprofil ab.

Unter **System → Konsole → Videotreiber** kannst du ZGE testen. Im Spiel auf Controller 1 **L3 + R3** eine Sekunde halten und loslassen. Die Anzeige zeigt bei unterstützter EGL-Ausgabe auch den längsten Bildabstand im letzten Messfenster. [Vergleich am Pi 5](os/zge/egl/README.md#vergleich-am-pi-5)

**Spiele per USB** · Private Testspiele werden separat verteilt. [USB-Spielespeicher einrichten und Spiele installieren](os/README.md#testspiele-per-usb-installieren-und-aktualisieren)

**KARDYRON ab 1.0.1** · Im separat erhältlichen Spiel stehen **Ausgewogen** und **Performance** frei zur Verfügung. Für **Qualität** prüft ZOCKO bei jedem Start, ob Premium oder der Entwicklertest aktiv ist.

**Vor dem Update von 0.12.22 oder 0.12.23 auf dem Pi 5** · Falls du Android im Hintergrund genutzt hast, sichere dort deine Spielstände und melde dich ab. Die bisherige Umgebung lässt sich danach in ZOCKO OS nicht mehr öffnen. [Hinweise zum Wechsel](os/android/README.md)

ZOCKO OS bleibt Open Source. Für Kipu & Taro gelten eigene Nutzungsbedingungen. Die Stabilität und die Bildrate bei unterschiedlichen Takten müssen auf dem jeweiligen Pi geprüft werden.

## [ZOCKO OS herunterladen](https://nexowatt.github.io/ZOCKO/#os) und installieren

**[PC und AK1 · Boot-ISO R3 herunterladen](https://nexowatt.github.io/ZOCKO/#ak1)** · Der [Installer für Rufus](https://nexowatt.github.io/ZOCKO/#ak1-hilfe) installiert ZOCKO OS 0.12.45 Beta direkt und offline auf Intel- und AMD-PCs mit x86-64, auch auf Notebooks und Mini-PCs. Unterstützt werden klassisches BIOS und 64-Bit-UEFI ohne Secure Boot. Du kannst leere Laufwerke oder bestehende Installationen wie Linux mit ext4, Windows oder ZOCKO auswählen. Für interne SATA-, NVMe- und eMMC-Laufwerke gelten die [Voraussetzungen des Installers](packaging-tools/ak1/README.md#internes-laufwerk-neu-einrichten). Verwende einen leeren Stick ab 8 GB und bei Nachfrage den DD-Abbild-Modus.

**Bei der Neuinstallation gehen alle Partitionen und Daten auf dem gewählten internen Laufwerk verloren.** Sichere deine Daten vorher extern, prüfe die Sicherung und trenne die Sicherungsplatte. Die Neuinstallation ersetzt keine sichere Datenlöschung.

Wähle das interne Laufwerk über seine Nummer. Bestätige die Sicherung mit `Ja`. Prüfe das Laufwerk erneut. Erst das zweite `Ja` startet die Neuinstallation. Bei beiden Fragen brichst du mit leerer Eingabe oder `Nein` ab. Nach erfolgreicher Installation drücke zum Ausschalten `Enter`. Ziehe den Stick erst danach ab. Für spätere Updates nutze **System → Softwareupdate**.

### Weitere Abbilder

**Das Schreiben des Abbilds löscht alle Daten auf dem gewählten Laufwerk.** Sichere deine Daten und verwende ein separates Medium.

1. Lade das passende Abbild aus der Tabelle herunter. Für das aktuelle PC-Abbild empfehlen wir ein leeres Medium ab 32 GB. Start, System A und System B erhalten je 5 GiB. ROMs und Spiele liegen im gemeinsamen Datenbereich. Für das Pi-Standardabbild reichen 8 GB. Für Pi-Karten ab 64 GB gibt es auch die [Variante mit 40 GiB für ROMs](os/card/README.md).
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
