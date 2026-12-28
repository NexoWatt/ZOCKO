# Spiele auf der Systemkarte

Windows zeigt mit **ZOCKO → ROMs** die FAT32-Startpartition. Bei der Standardinstallation ist sie 3 GiB groß. Startdateien, BIOS und Spiele teilen sich den Platz. Zwei weitere Partitionen sind für die wechselnden Systemversionen vorgesehen. Die letzte Partition **ZOCKODATA** enthält die persönliche Bibliothek, Spielstände, Downloads und Einstellungen. Der Windows-Explorer kann sie normalerweise nicht öffnen.

**Wenn Windows zum Formatieren auffordert, brich ab.** Verändere die Partitionen einer benutzten Karte nicht in der Datenträgerverwaltung.

## Bestehende Karte behalten

1. Sichere wichtige Daten. Falls noch Platz ungenutzt ist, wähle auf dem Pi **System → Speicherplatz → Speicher erweitern** und lasse die Stromversorgung angeschlossen. Der Datenbereich wächst bis ans Ende der Karte. Die Windows-Partition bleibt gleich groß.
2. Installiere bei Bedarf über **System → Softwareupdate → Beta → Jetzt prüfen** die Version 0.12.10. Das [USB-Update](https://nexowatt.github.io/ZOCKO/#usb) ist ab 0.11.5 eine Alternative. Beide Wege erhalten die vorhandene Aufteilung.
3. Öffne **System → Spiele übertragen** und wähle eine Quelle.

| Quelle | Vorgehen |
|---|---|
| **Vom PC im Heimnetz** | Lass die Karte im Pi. Wähle **Empfang starten**. Öffne die angezeigte Adresse im Browser am PC und gib den achtstelligen Einmalcode ein. Wähle eigene Dateien für jeweils ein System und starte die Übertragung. Warte auf die Bestätigung und wähle auf dem Pi **Beenden und Bibliothek öffnen**. |
| **USB-Spielespeicher** | Direkt von einem separaten Stick oder einer Festplatte spielen. [Anleitung](../README.md#usb-spielespeicher) |
| **Von USB kopieren** | Kopiere die Dateien auf einen separaten FAT32- oder exFAT-Stick, etwa nach `ROMs/snes` oder `ROMs/ps2`. Schließe ihn an den Pi an. Wähle **Spiele suchen**, prüfe die Übersicht und bestätige mit **Jetzt kopieren**. Lass den Stick bis zum Ende eingesteckt. |
| **Aus ROMs auf der Karte** | Bereits auf die sichtbare Partition kopierte Dateien lassen sich genauso suchen und übernehmen. Beende vorher Spiele und externe Browserfenster. |

Die Dateien landen in `/home/zocko/ZOCKO/ROMs`. Vorhandene Dateien bleiben erhalten. ZOCKO reserviert bei der Platzprüfung 1,5 GiB für das System. Der Import von Karte und USB liest die Kopien zur Prüfung nochmals ein. Ist ein Spiel auf beiden Partitionen vorhanden, kann es zweimal in der Bibliothek erscheinen. Durch das Kopieren wird auf der Quelle noch kein Platz frei. **Teste die Kopien und sichere die Originale separat.** Erst dann kannst du bei ausgeschaltetem Pi am PC gezielt übernommene Originale unter `ROMs` entfernen. Behalte übersprungene Dateien und alle Startdateien.

Verwende den Empfang nur in deinem vertrauten privaten Heimnetz. PC und Pi müssen im gleichen IPv4-Teilnetz sein. HTTP überträgt den Code und die Dateien unverschlüsselt. Der Code gilt fünf Minuten und für einen Browser. Der Empfang endet nach zehn Minuten Inaktivität oder spätestens nach zwei Stunden. Maximal 12 GiB je Datei und 128 Dateien mit zusammen höchstens 64 GiB pro Sitzung. Das Formular zeigt die passenden Systeme an. Es akzeptiert einzelne unterstützte Spieldateien und keine ZIP-Archive, Programme oder mehrteiligen CUE/BIN-Sätze.

## Neue Karte ab 64 GB für direktes Kopieren im Explorer

**Das Schreiben eines Abbilds löscht alle Partitionen auf dem Ziel. Verwende eine separate leere Karte.** Die neue Karte übernimmt keine Konten, Spiele oder Spielstände von der alten.

1. Lade das [Pi-5-Abbild mit 40 GiB für Windows](https://github.com/NexoWatt/ZOCKO/releases/download/v0.12.10/ZOCKO-OS-0.12.10-RPi5-arm64-ROMs-40GiB.img.xz) herunter. Die [Veröffentlichung](https://github.com/NexoWatt/ZOCKO/releases/tag/v0.12.10) enthält die passende Signatur und die Prüfsummen.
2. Schreibe das Abbild mit Raspberry Pi Imager als eigenes Image auf die leere microSD. Prüfe das Ziellaufwerk vor dem Schreiben. Entpackt belegt das Image 44 GiB.
3. Stecke die Karte wieder in den PC. Lege eigene Spiele unter **ZOCKO → ROMs → Systemordner** ab, zum Beispiel `ROMs/nes/Spiel.nes`. Lass Platz für die Startdateien künftiger Updates. Wirf die Karte sicher aus.
4. Starte den Pi 5 und erweitere unter **System → Speicherplatz** den Datenbereich. Für alle Pi-5-Varianten gelten anschließend dieselben Software- und USB-Updates.

| Bei einer Karte mit nominell 64 GB | Standardabbild | Großes Abbild |
|---|---:|---:|
| Windows-Partition einschließlich Startdateien | 3 GiB | 40 GiB |
| Systeme A und B zusammen | 2 GiB | 2 GiB |
| Datenpartition nach Erweiterung, ungefähr | 54,6 GiB | 17,6 GiB |

Die Zahlen gelten für 64 Milliarden Byte vor Dateisystem- und Speicherbedarf. Die tatsächliche Kapazität hängt von der Karte ab. **Einzelne Dateien ab 4 GiB passen auch auf der großen FAT32-Partition nicht.** Nutze für große Abbilder den Heimnetzempfang oder einen separaten exFAT-Stick. Die Erkennung einer Datei garantiert keinen passenden Emulator oder ausreichende Leistung.

## Andere Aufteilungen für neue Pi-Karten

Der optionale [Abbildhelfer](prepare.py) erzeugt aus dem unveränderten Standardabbild eine neue Datei. Er greift auf keine physische Karte zu. Wähle für `--rom-gib` den Wert 8, 16, 40, 88 oder 176. Das entpackte Abbild benötigt jeweils 4 GiB zusätzlich. Verwende die SHA-256-Prüfsumme der **komprimierten Standarddatei** aus den geprüften `SHA256SUMS`. Ersetze den Platzhalter durch die 64 Hexadezimalzeichen. Unter Windows funktioniert mit installiertem Python 3.11 oder neuer auch `py -3` anstelle von `python3`.

```sh
python3 prepare.py ZOCKO-OS-0.12.10-RPi5-arm64.img.xz --sha256 PRUEFSUMME --rom-gib 88 --verify
```

Der Helfer prüft die Quelldatei und liest mit `--verify` das vollständige Ergebnis nochmals ein. Persönlich erzeugte Varianten sind nicht separat von ZOCKO signiert. Für das fertige Abbild mit 40 GiB ist dieser Schritt unnötig.
