<p align="center"><img src="design/ZOCKO.png" alt="ZOCKO" width="216"></p>

# ZOCKO

**[ZOCKO herunterladen](https://nexowatt.github.io/ZOCKO/)** · [Im Browser spielen](https://nexowatt.github.io/ZOCKO/spielen/) · [USB-Updates](https://nexowatt.github.io/ZOCKO/#usb) · [Installationshilfe](https://nexowatt.github.io/ZOCKO/#installation)

## Neu in ZOCKO OS 0.12.51 (Beta)

**Controller zwischen AK1 und Pi 5 wechseln** · Wenn die neue Konsole den Controller findet, aber die Kopplung scheitert, kannst du den alten Eintrag für dieses Pad gezielt entfernen und die Suche neu starten. ZOCKO räumt dabei den alten Verbindungsversuch auf. [ACEGAMER mit SHARE und PS neu koppeln](os/README.md#controller-zwischen-ak1-und-pi-5-wechseln)

**Intel-Mini-PCs** · Auf dem AK1 reagiert die Kachelauswahl mit weniger Rechenaufwand. Für Cloud-Spiele bevorzugt ZOCKO 720p mit dem Ziel 60 FPS. Unter **Cloud → Dienste → Stream einstellen → Messwerte & Tests** siehst du die tatsächliche Wiedergabe. [Intel-Profil prüfen](os/README.md#mini-pc-mit-intel-j3455)

**AK1 und Pi 5** · Das Startbild erscheint früher. ZOCKO prüft den HDMI-Ausgang beim Start und versucht, bekannte Bluetooth-Controller samt Spielerplatz wieder zu verbinden. Unter **System → Hilfe → Systemdiagnose → Treiber & Fehlerbericht** findest du Messwerte und den USB-Export.

**Im Spiel** · Mit Home gelangst du bei unterstützten Spielen zum Schnellmenü für Ton, Temperatur, freien Speicher und verfügbare FPS. Im Spielprofil legst du den Boost je Titel fest. Jetstrom passt die Renderauflösung im Automatikmodus an die Bildzeiten an.

**PC-Grafiktest** · Vergleiche unter **System → Konsole → Grafikeinstellungen → 3D-Test → Spielelast** dieselben drei Szenen in 1080p und 720p. Die Auswertung zeigt die langsamste Szene und wie oft Bilder zu spät fertig wurden. Die HDMI-Ausgabe bleibt gleich.

**Spiele und Cloud** · Unter **System → Spiele → Spielupdates** kannst du die Bibliothek neu laden oder automatische Updates für installierte ZOCKO-Spiele einschalten. Das Startmenü zeigt Spielinfos, Avatare und kurze Vorschauen. Nach dem ersten Cloud-Besuch aktualisieren sich die Empfehlungen bei eingeschalteter Automatik auch auf der Startseite.

**Öffentliche Beta** · Die automatischen Prüfungen ersetzen keinen Test mit deinem Fernseher, Funkadapter oder Controller. [Bedienung und Grenzen](os/README.md#spielprofile-und-diagnose)

### Seit 0.12.49

**Startmenü** · Die Bibliothek und die Favoriten sind direkt erreichbar. Rechts stehen die letzten Spiele. Darunter erscheinen neue lokale Spiele und Cloud-Empfehlungen.

**Cloud → Neuheiten** · Wechsle von „Spiele“ mit RT zu den Neuheiten. Dort findest du neue Xbox-Spielseiten und die Monatsauswahl von Luna. Anbieterbeiträge öffnen erst nach Bestätigung im Browser. Mit Y suchst du nach Spiel oder Meldung. Region, Lizenz und Abo prüft der Dienst.

**Aktualisierung** · Bei geöffneter Cloud- oder aktivierter Startseite prüft ZOCKO die öffentlichen Quellen alle sechs Stunden. Bei Ausfällen bleibt die letzte Auswahl mit Zeitangabe erhalten. „Automatisch aus“ stoppt den regelmäßigen Abruf. „Jetzt prüfen“ zeigt den letzten Stand und aktualisiert fällige Quellen.

**Cover** · Vorhandene Spielbilder und eigene ROM-Cover bleiben erhalten. Für Xbox und Luna nutzt ZOCKO passende Produktkennungen. Zusätzliche Steam-Cover lassen sich im Dialog „Cover für eigene Spiele“ einschalten. Fehlt ein Bild, erscheint eine lokale Illustration.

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
