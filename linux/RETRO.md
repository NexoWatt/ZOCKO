# Eigene Spiele unter Linux

## Erstes Spiel starten

NES, klassischer Game Boy, CHIP-8 und SUPER-CHIP haben eigene interne Spieler. Für die beiden CHIP-Systeme lege .ch8 bzw. .sc8 in chip8 bzw. schip ab. Lege eine eigene `.nes`- oder `.gb`-Datei im passenden Systemordner ab, lade die Bibliothek neu und wähle den internen Spieler. Die Grenze liegt bei 4 MiB pro Datei. Andere Formate und nicht unterstützte Module benötigen einen externen Emulator.

Unter Retro → Systeme kannst du einen erkannten Emulator als Standard festlegen. Bei einem einzelnen Spiel lässt sich diese Wahl überschreiben. ZOCKO prüft den hinterlegten Emulator und Core beim Start erneut.

Für den Start über einen externen Emulator gehst du so vor.

1. Installiere zum Beispiel [RetroArch](https://www.retroarch.com/) aus der Paketverwaltung deiner Distribution oder von [Flathub](https://flathub.org/apps/org.libretro.RetroArch). Öffne RetroArch einmal und richte einen passenden Core ein. Ein Core ist der Emulator für eine bestimmte Konsole.
2. Öffne in ZOCKO das gewünschte System und dann den Spieleordner. Für das NES ist das `~/ZOCKO/ROMs/nes/`. Du kannst den Ordner auch selbst anlegen. Kopiere eine eigene oder frei weitergebbare Spieldatei hinein, beim NES zum Beispiel eine Datei mit der Endung `.nes`.
3. Lade die Bibliothek in ZOCKO neu. Wähle dein Spiel aus und starte es mit dem passenden Emulator. Speicherdaten, Controller und benötigte Firmware richtest du dort ein.

Die [Systemliste](catalog.json) enthält für jedes System den Ordnernamen unter `id`, die berücksichtigten Dateiendungen unter `ext` und die Emulatoren unter `emulators`. Ein gelistetes Spiel kann zum Beispiel wegen einer unpassenden Emulatorversion, eines nicht unterstützten Dateiformats oder fehlender Firmware beim Start scheitern. ZOCKO meldet, ob es den Prozess aufrufen konnte. Ob das Spiel geladen wurde, zeigt der Emulator an.

## Spiele direkt von der SD-Karte nutzen

1. Öffne die Karte im Dateimanager, damit Linux sie einbindet. Lege zum Beispiel `ZOCKO/ROMs/PS1`, `ZOCKO/ROMs/PS2` und `ZOCKO/ROMs/N64` auf der Karte an. Nutze bei anderen Systemen die jeweilige Kennung im [Katalog](catalog.json). Groß- und Kleinschreibung sind egal. Sowohl `PS1` als auch `PSX` stehen für die erste PlayStation.
2. Wähle im Retro-Bereich den SD-Ordner aus. Markiere im Dateidialog den gemeinsamen Ordner `ZOCKO/ROMs`, in dem die Konsolenordner liegen. Der Name dieses gemeinsamen Ordners ist frei wählbar.
3. Die Suche läuft im Hintergrund. Die Kartenbibliothek ergänzt die lokale Sammlung. Beim nächsten Start prüft ZOCKO denselben Pfad. Nach dem Kopieren neuer Dateien oder dem erneuten Einstecken die Karte erneut durchsuchen lassen. Bei geändertem Einhängepunkt den Ordner neu auswählen.
4. Zum Entfernen der Karte zuerst das Spiel und den Emulator schließen. Die Verknüpfung in ZOCKO lässt sich ohne Datenverlust trennen. Wirf die Karte anschließend im Linux-Dateimanager aus.

ZOCKO liest die Verzeichnisstruktur, ohne Dateien auf die Karte zu schreiben. Der Emulator kann eigene Spielstände und Einstellungen anlegen. Speichere sie möglichst in seinem Benutzerprofil. Der ausgewählte Pfad steht lokal in `~/.config/zocko/sd.json`, bei gesetztem `XDG_CONFIG_HOME` im dortigen Unterordner `zocko`. Es ist jeweils ein zusätzlicher Ordner verknüpft. Beim nächsten Auswählen wird die Verknüpfung ersetzt.

Der Ordnerdialog benötigt **Zenity** oder **KDialog**. Alternativ kannst du die Verknüpfung bei geschlossenem ZOCKO über das Terminal einstellen. Passe den Beispielpfad an deine Karte an.

```sh
zocko --sd-folder "/media/$USER/SPIELE/ZOCKO/ROMs"
```

Mit `zocko --forget-sd` entfernst du nur die gespeicherte Verknüpfung. Bei Nutzung des Quellcodes ersetzt du `zocko` in diesen Befehlen durch `python3 linux/launcher.py`.

## Was ZOCKO durchsucht

Unterhalb des jeweiligen Systemordners berücksichtigt die Suche bis zu vier weitere Ordnerebenen. Sie endet für die lokale Sammlung und die Karte jeweils nach 8.192 geprüften Einträgen oder 2.048 Treffern. Versteckte Dateien, symbolische Links, Namen mit Steuerzeichen und nicht registrierte Dateiendungen werden übersprungen. Nur Dateien aus vertrauenswürdigen Quellen verwenden. Bei Spielen mit mehreren Dateien wie einer CUE-Datei mit zugehörigen Audiotracks bleiben alle Teile im selben Ordner.

Der lokale Dienst liefert Anzeigenamen, System, Quelle und eine aus dem Pfad abgeleitete Kennung. Erst beim internen Spielen liest ZOCKO die ausgewählte NES- oder Game-Boy-Datei und überträgt sie über die lokale Sitzung an den eingebauten Spieler. Es findet kein Upload statt. Die Kennung ändert sich beim Umbenennen oder Verschieben. Ein alter Favorit muss dann gegebenenfalls neu gesetzt werden. Der Spieleordner liegt außerhalb des Installationsverzeichnisses und bleibt beim Entfernen von ZOCKO bestehen.

## Emulatoren

ZOCKO sucht nach den registrierten Programmnamen unter anderem in `~/.local/bin`, `/usr/bin` und `/usr/games`. Ist eine native Installation vorhanden, wird sie bevorzugt. Für Flatpaks werden die üblichen benutzerbezogenen und systemweiten Installationsorte geprüft. Beim Start über Flatpak fordert ZOCKO für den aktuellen Aufruf schreibgeschützten Zugriff auf den direkten Elternordner des Spiels an, damit auch zusammengehörende Dateien zugänglich sind. Bereits vorhandene weitergehende Berechtigungen bleiben bestehen. Spielstände sollten im Profil des Emulators liegen.

- **RetroArch** erhält den [Core und die Spieldatei](https://docs.libretro.com/guides/cli-intro/) als Startargumente. ZOCKO verwendet den ersten installierten Kandidaten aus `cores`. Es prüft `~/.config/retroarch/cores` bzw. den Konfigurationsordner aus `XDG_CONFIG_HOME`, die üblichen libretro-Systemverzeichnisse und bei der [Flatpak-Ausgabe](https://github.com/flathub/org.libretro.RetroArch) den Ordner `~/.var/app/org.libretro.RetroArch/config/retroarch/cores`. Benutzerdefinierte Core-Pfade werden nicht automatisch ausgelesen.
- **MAME** erwartet für den Direktstart den Originalkurznamen des Spielsets als ZIP- oder 7z-Dateinamen. Benötigte weitere Sets gehören in denselben [ROM-Suchpfad](https://docs.mamedev.org/commandline/commandline-all.html).
- **ScummVM** benötigt pro Spiel einen eigenen Ordner mit den Spieldaten. Lege darin als Markierung eine leere Datei namens `Spieltitel.scummvm` an. [ScummVM erkennt das Spiel](https://docs.scummvm.org/en/latest/advanced_topics/command_line.html) anhand des Ordnerinhalts.

## Schnittstelle

Der Desktop-Dienst akzeptiert Anfragen nur unter dem lokalen Sitzungspfad. `GET api/apps` liefert neben der App-Liste die Felder `games`, `gamesTruncated` und `sd`. Die Quelle jedes Spiels heißt `local` oder `sd`. Mit `GET api/sd` lässt sich der Status der Karte unabhängig von der Bibliothek abfragen. `connected` bezeichnet eine gespeicherte Verknüpfung. Die Felder `busy`, `count` und `error` zeigen eine laufende Suche, die Anzahl der gefundenen Spiele und etwaige Fehler. Die folgenden Aktionen benötigen denselben lokalen Ursprung und JSON.

| Anfrage | Inhalt | Wirkung |
| --- | --- | --- |
| `POST api/folder` | `{"system":"nes"}` | Legt bei Bedarf den registrierten Systemordner an und öffnet ihn. |
| `POST api/sd` | `{"action":"pick"}` | Öffnet einen lokalen Ordnerdialog und durchsucht nach Bestätigung die Karte. |
| `POST api/sd` | `{"action":"rescan"}` | Liest den ausgewählten Ordner erneut ein. |
| `POST api/sd` | `{"action":"disconnect"}` | Entfernt die gespeicherte Verknüpfung. |
| `POST api/cart` | `{"id":"rom:…"}` | Liest eine erfasste .nes-, .gb-, .ch8- oder .sc8-Datei nach Prüfung von System, Dateityp, Größe und Kopfbereich. Die Antwort enthält die Base64-Daten unter `data`. |
| `POST api/rom` | `{"id":"rom:…","emulator":"retroarch"}` | Prüft die Spielkennung erneut und startet den passenden Emulator. |
| `POST api/launch` | `{"id":"setup:retroarch"}` | Öffnet die hinterlegte Hilfs- oder Installationsseite. |

Pfade, Startoptionen, URLs und Programmdateien lassen sich bei diesen Aktionen nicht über die Anfrage vorgeben.

## Spiele aus dem Starterpaket

Bei einem direkten Start liest der Launcher eines der vier mitgelieferten PlayStation-Programme aus `web/starter.zip`. Er legt eine private Kopie in einem versionsabhängigen Unterordner von `~/.cache/zocko/starter` an. Damit kann der Emulator sie erneut öffnen. Du kannst diese Kopien nach dem Schließen des Emulators löschen. Die eigene Bibliothek und die SD-Karte werden dabei nicht verändert.

Für PS-X EXE eignen sich DuckStation oder ein kompatibler RetroArch-Core. Für PS2-ELF verwendet der Linux-Launcher PCSX2. Eine frühe Formatprüfung weist Windows-Programme und ELF-Dateien mit unpassender Architektur ab. Nutze nur Programme aus vertrauenswürdigen Quellen.
