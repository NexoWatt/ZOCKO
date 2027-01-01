<p align="center"><img src="design/ZOCKO.png" alt="ZOCKO" width="216"></p>

# ZOCKO

**[ZOCKO herunterladen](https://nexowatt.github.io/ZOCKO/)** · [Im Browser spielen](https://nexowatt.github.io/ZOCKO/spielen/) · [USB-Updates](https://nexowatt.github.io/ZOCKO/#usb) · [Installationshilfe](https://nexowatt.github.io/ZOCKO/#installation)

## Neu in [ZOCKO OS 0.12.39 (Beta)](https://github.com/NexoWatt/ZOCKO/releases/tag/v0.12.39)

**Xbox Cloud und Anmeldung** · Beim Tippen mit der Bildschirmtastatur erhält die Xbox-Seite im Hintergrund neutrale Controllerwerte. Im erkannten Google-E-Mail-Feld schließt **Start** die Tastatur. Bewege den Zeiger mit dem linken Stick auf **Weiter** und drücke **A**. Bei einem Xbox-Hinweis schickt **B** die Zurück-Taste. [Bedienung mit Controller](os/README.md#weiterspielen)

**Sitzung beenden** · Über **Home, PS oder Guide** kommst du zur Auswahl. Wähle **Weiterspielen**, **Spiel beenden** oder bei Cloud-Spielen **Verbindung beenden**. Bestätige das Beenden. Ein verbliebenes Anmeldefenster kannst du separat schließen. Die Spielzeit beim Anbieter kann weiterlaufen.

**Vollbildstart** · Bei Kipu & Taro, ASCHORBIT und KARDYRON verdeckt das ZOCKO-Startbild die kleinen Fenster beim Laden. Das Menü gibt das Bild frei, sobald das Spielfenster stabil im Vollbild steht. Rückfragen und Fehlerfenster bleiben erreichbar. KARDYRON wird beim aktivierten Leistungsprofil für Spiele berücksichtigt.

**Update bei aktivem Dauerboost oder Festtakt** · Beim Wechsel aus 0.12.35 zuerst unter **System → Softwareupdate → Mit Werkstakt neu starten** wechseln. Ab 0.12.36 kannst du das nächste Update im bestätigten Boostprofil online oder per USB vorbereiten. Nach deiner Bestätigung wechselt ZOCKO für Installation und Teststart automatisch zum Werkstakt. Das Profil bleibt gespeichert. [Ablauf und Rückfall auf Werkstakt](os/README.md#grafik-und-takt-am-raspberry-pi-5)

**ZOCKO Graphics Engine 0.4.3** · Bei anhaltender GPU-Last wartet die EGL-Ausgabe kürzer. Kipu & Taro behält 1080p. Die Pi-Starter von KARDYRON und ASCHORBIT fordern ebenfalls 1920 × 1080 an. Interne Auflösung und Bildrate hängen vom Spiel und seinem Grafikprofil ab.

Unter **System → Konsole → Videotreiber** kannst du ZGE testen. Im Spiel auf Controller 1 **L3 + R3** eine Sekunde halten und loslassen. Die Anzeige zeigt bei unterstützter EGL-Ausgabe auch den längsten Bildabstand im letzten Messfenster. [Vergleich am Pi 5](os/zge/egl/README.md#vergleich-am-pi-5)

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
