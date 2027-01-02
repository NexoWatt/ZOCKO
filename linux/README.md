# GALAXIO unter Linux

Ziel sind Raspberry Pi OS Desktop (64 Bit, Debian 13) und vergleichbare Linux-Desktops. Erforderlich sind eine grafische Sitzung, Python ab 3.9 und Chromium. Für Webdienste braucht der Desktop außerdem `xdg-open` mit einem eingerichteten Standardbrowser. Starte als normaler Benutzer. Die optionale PC-Einrichtung kann nach deiner Bestätigung Pakete installieren. Auf dem Raspberry Pi ist sie deaktiviert.

## Ausprobieren

Öffne das Terminal im entpackten Projektordner mit den Unterordnern `web` und `linux`.

```sh
python3 linux/launcher.py --windowed
```

Ohne `--windowed` öffnet sich die Oberfläche im Vollbild. Mit Alt+F4 im GALAXIO-Fenster oder der Beenden-Funktion kehrst du zum Desktop zurück. Eine gestartete App kannst du unabhängig schließen. Alt+Tab wechselt die Fenster.

## Einrichten und entfernen

```sh
python3 linux/install.py --autostart
```

Das kopiert die Dateien nach `~/.local/share/zocko/` und erstellt einen Menüeintrag und einen XDG-Autostart für deine Desktop-Anmeldung. Ohne Schalter legt die erste Installation nur den Menüeintrag an. Mit `--no-autostart` entfernst du den automatischen Start. Ob der Desktop XDG-Autostart ausführt, hängt von der Sitzung ab.

```sh
python3 linux/install.py --uninstall
```

Das separate Chromium-Profil unter `~/.local/share/zocko-profile/` bleibt mit deinen Einstellungen erhalten. Zum Zurücksetzen kannst du diesen Ordner bei geschlossenem GALAXIO umbenennen.

## Updates ab 0.11.0

Öffne **System → Updates**. Standardmäßig sucht GALAXIO beim Start und danach im Vordergrund ungefähr alle sechs Stunden. Du kannst die automatische Prüfung ausschalten und weiterhin **Jetzt prüfen** verwenden. Der stabile Kanal fragt das jüngste stabile GitHub-Release ab. Der Beta-Kanal berücksichtigt die höchste gültige Versionsnummer unter den letzten 20 Veröffentlichungen einschließlich Testversionen. Der Wechsel zurück zu Stabil belässt die vorhandene Version bis zum nächsten höheren stabilen Release.

Erst **Update installieren** lädt die Datei aus dem Projekt NexoWatt/ZOCKO bzw. nach dem Wechsel NexoWatt/GALAXIO. Die feste Projekt-ID wird vor der Versionsabfrage geprüft. GALAXIO prüft mit OpenSSL die abgetrennte SHA-256-Signatur an der mitgelieferten öffentlichen Schlüsseldatei und kontrolliert die Versionsnummer im Paket. Lass die App während der Aktualisierung geöffnet und starte sie nach der Erfolgsmeldung neu.

- **DEB** benötigt eine grafische Polkit-Freigabe. Der Systemhelfer prüft eine private Kopie erneut und erlaubt nur ein neueres Paket namens `zocko` für die Architektur `all`. APT installiert es ohne Entfernen anderer Pakete.
- **ZIP** aktualisiert die von GALAXIO verwaltete Installation im eigenen Benutzerkonto. Der Menüeintrag und die Autostart-Einstellung bleiben erhalten. Installiere für die erste Einrichtung mit `python3 ZOCKO-0.12.55.zip` und bei Bedarf dem Zusatz `--autostart`. Für die Updateprüfung und Installation müssen die CA-Zertifikate und `/usr/bin/openssl` verfügbar sein.
- **Quellordner** zeigt verfügbare Versionen an. Aktualisiere den Projektordner wie bisher mit Git und führe `python3 -B build.py` aus.

Die Linux-App ersetzt ihre eigenen Programmdateien. Bewahre eigene Spiele und Spielstände außerhalb des Installationsordners auf. Das getrennte Browserprofil, der Ordner `~/ZOCKO/ROMs` und die SD-Karten-Verknüpfung bleiben bestehen.

Für einen eigenständigen Linux-Build ohne Android-Anteil kannst du nach `python3 -B build.py` den Befehl `python3 -B packaging-tools/linux_zip.py dist` verwenden. Eine bereits vorhandene ZIP desselben Namens wird nicht überschrieben. Für ein Update müssen das gewählte ZIP oder DEB und die jeweils passende Signatur mit zusätzlicher Endung `.sig` im selben Release liegen.

## Spielen über die PC-Einrichtung

Die GALAXIO-Sitzung ist [hier beschrieben](console/README.md). Du kannst dieselben Funktionen auch auf deinem gewohnten Desktop nutzen. Starte die Einrichtung unter **Apps → PC einrichten**. Auf dem Raspberry Pi bleibt dieser Bereich ausgeblendet.

| Baustein | Was GALAXIO nach Freigabe tut |
|---|---|
| Flatpak, Wine und gegebenenfalls Zenity | Auf Debian und Ubuntu mit grafischem Polkit-Dialog über APT systemweit installieren. Die Paketverwaltung lädt nötige Abhängigkeiten. Auf anderen Systemen kannst du vorhandene Installationen nutzen. |
| Flathub | Bei Bedarf die offizielle Quelle für das eigene Benutzerkonto hinzufügen. Eine gleichnamige Quelle mit unbekannter Adresse oder deaktivierter Signaturprüfung bleibt unangetastet. |
| Steam, Heroic | Bei Bedarf im Benutzerkonto über Flathub installieren. [Steam auf Flathub](https://flathub.org/apps/com.valvesoftware.Steam) ist ein Community-Paket. Bestehende native Installationen haben Vorrang. |
| Proton | Wenn keine Version im gewählten Steam erkannt wurde, öffnet GALAXIO die Steam-Anfrage für Proton Experimental. Steam verwaltet den Download und die Spielzuordnung. |
| Remote Play | **Remote → Mit GALAXIO einrichten** kann je nach Auswahl chiaki-ng, Steam oder Moonlight hinzufügen. Melde dich dort an oder kopple dein Gerät. |
| Vulkan | Optionaler lokaler Test über `vulkaninfo --summary`. Ohne Werkzeug bleibt die Grafikfähigkeit ungeklärt. |

Die Installation stoppt beim ersten Fehler. Fertige Schritte bleiben bestehen. Nach einem Abbruch oder einer manuellen Installation **Neu prüfen** wählen. Die automatische Installation ändert keine CPU-Architekturen und ersetzt keine Treiber. Manche ältere Spiele benötigen zusätzliche 32-Bit-Pakete. GALAXIO fragt keine Passwörter ab.

**Wine** nutzt ein eigenes Verzeichnis pro Spiel unter `~/ZOCKO/Wine`. Die Verknüpfungen stehen in `$XDG_CONFIG_HOME/zocko/wine.json`, normalerweise unter `~/.config/zocko`. Im Browser sind keine Dateipfade zulässig. Verwende vertrauenswürdige EXE-Dateien. Bei einer geänderten Datei wählst du die EXE erneut. **Verknüpfung lösen** lässt Spieldateien und Spielstände auf der Festplatte.

**Heroic** liest lokal gespeicherte Spieleinträge von Legendary, GOG und Nile. Installationen in anderen Ordnerstrukturen, mit symbolischen Links oder abweichenden Metadaten können fehlen. Bei fehlendem Titel kann der Ordnername erscheinen. Im Zweifel im Client selbst prüfen. Es gibt keine Synchronisierung von Käufen.

**Streaming** startet in einem maximierten Chromium-Fenster mit Adressleiste, Zurück-Pfeil und Schließen-Schaltfläche. Die Anbieter haben getrennte Profile, etwa `~/.local/share/zocko-xbox`. Der Webbrowser unter **Apps** verwendet `~/.local/share/zocko-web`. Bei der Snap-Version liegen die Profile unter `~/snap/chromium/common`. Cookies können nach dem Schließen bestehen bleiben. Melde dich auf gemeinsam genutzten Geräten ab.

Mit **Alt + Tab** wechselst du zu GALAXIO, mit **Alt + F4** schließt du das aktive Fenster. Im Konsolenmodus holt **Super + Z** GALAXIO nach vorn. Bei manueller Vollbildwiedergabe helfen je nach Anbieter **Esc** oder **F11**. Für Links über `xdg-open` gelten die Fenstereinstellungen deines Standardbrowsers.

## Funktionen und Grenzen

- Der lokale Server verwendet nur `127.0.0.1:38764`. Die Adresse vor dem Pfad bleibt für den Browserspeicher gleich. Bei jedem Start entsteht ein neuer zufälliger Sitzungspfad. Bei belegtem Port bricht GALAXIO ab.
- Die Oberfläche ruft relativ zur Startseite `GET api/apps`, `POST api/launch` mit JSON `{"id":"moonlight"}` und `POST api/exit` mit JSON `{}` auf. Schreibzugriffe erfordern denselben Ursprung und `Content-Type: application/json`. Der App-Start akzeptiert nur fest hinterlegte Apps und Webziele. Für den separaten Webbrowser nimmt `POST api/browser` eine HTTPS-Adresse mit öffentlichem DNS-Namen entgegen, etwa `{"url":"https://example.org/"}`.
- Für Steam und Moonlight gibt es auf dem Linux-PC einen Einrichtungsdialog. RetroArch wird separat eingerichtet. Die Erkennung sucht Standardpfade und übliche Flatpak-Installationen. Ein Handheld mit ARM-Prozessor kann etwa Steam für x86 nicht ohne Weiteres lokal starten.
- Für Webdienste bestätigt die App-Liste nur, dass der Browserstarter vorhanden ist. Konten, Spieleberechtigung, Browserunterstützung und Videobeschleunigung sind pro Gerät zu prüfen. GALAXIO speichert keine Anbieterpasswörter.
- Tests im Projektordner laufen mit `python3 -B -m unittest discover -s linux -v`. Sie prüfen den lokalen Server und die Installation, keine Videos oder echten Konten.

## Optionaler Baustein für pi-gen

Experimentell. Für ein bereits eingerichtetes [pi-gen](https://github.com/RPi-Distro/pi-gen) mit Desktop, Python 3, Chromium und xdg-utils kann ein zusätzlicher Schritt am Ende von stage4 den Launcher und einen Menüeintrag einbetten. Setze `PI_GEN` auf dein Build-Verzeichnis. Die folgende Vorbereitung erwartet einen freien Unterordner.

```sh
(
  set -eu
  stage="${PI_GEN:?Bitte PI_GEN setzen}/stage4/99-zocko"
  mkdir "$stage"
  install -m 755 linux/pi-gen/99-zocko/00-run.sh "$stage/"
  mkdir -p "$stage/files/linux"
  cp linux/launcher.py linux/pcsetup.py linux/winegames.py linux/heroicgames.py linux/catalog.json "$stage/files/linux/"
  cp -R web "$stage/files/"
)
```

Danach den normalen pi-gen-Build für das passende Desktop-Ziel ausführen. Das Skript ist nur für die Build-Umgebung bestimmt. Es setzt weder Autologin noch Autostart. Das Betriebssystemabbild und der Start auf einem echten Pi wurden hier nicht getestet.
