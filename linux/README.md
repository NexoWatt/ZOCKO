# ZOCKO unter Linux

Ziel sind Raspberry Pi OS Desktop (64 Bit, Debian 13) und vergleichbare Linux-Desktops. Erforderlich sind eine grafische Sitzung, Python ab 3.9 und Chromium. Für Webdienste braucht der Desktop außerdem `xdg-open` mit einem eingerichteten Standardbrowser. Starte als normaler Benutzer. ZOCKO installiert keine Systempakete.

## Ausprobieren

Öffne das Terminal im entpackten Projektordner mit den Unterordnern `web` und `linux`.

```sh
python3 linux/launcher.py --windowed
```

Ohne `--windowed` öffnet sich die Oberfläche im Vollbild. Mit Alt+F4 im ZOCKO-Fenster oder der Beenden-Funktion kehrst du zum Desktop zurück. Eine gestartete App kannst du unabhängig schließen. Alt+Tab wechselt die Fenster.

## Einrichten und entfernen

```sh
python3 linux/install.py --autostart
```

Das kopiert die Dateien nach `~/.local/share/zocko/` und erstellt einen Menüeintrag und einen XDG-Autostart für deine Desktop-Anmeldung. Ohne Schalter legt die erste Installation nur den Menüeintrag an. Wiederhole die Installation nach einem Update. Mit `--no-autostart` entfernst du den automatischen Start. Ob der Desktop XDG-Autostart ausführt, hängt von der Sitzung ab.

```sh
python3 linux/install.py --uninstall
```

Das separate Chromium-Profil unter `~/.local/share/zocko-profile/` bleibt mit deinen Einstellungen erhalten. Zum Zurücksetzen kannst du diesen Ordner bei geschlossenem ZOCKO umbenennen.

## Funktionen und Grenzen

- Der lokale Server verwendet nur `127.0.0.1:38764`. Die Adresse vor dem Pfad bleibt für den Browserspeicher gleich. Bei jedem Start entsteht ein neuer zufälliger Sitzungspfad. Bei belegtem Port bricht ZOCKO ab.
- Die Oberfläche ruft relativ zur Startseite `GET api/apps`, `POST api/launch` mit JSON `{"id":"moonlight"}` und `POST api/exit` mit JSON `{}` auf. Schreibzugriffe erfordern denselben Ursprung und `Content-Type: application/json`. Nur fest hinterlegte Apps und Webziele sind erlaubt.
- Steam, Moonlight und RetroArch müssen separat für die Zielhardware eingerichtet sein. Die Erkennung sucht Standardpfade und übliche Flatpak-Installationen. Ein Handheld mit ARM-Prozessor kann etwa Steam für x86 nicht ohne Weiteres lokal starten.
- Für Webdienste bestätigt die App-Liste nur, dass der Browserstarter vorhanden ist. Konten, Spieleberechtigung, Browserunterstützung und Videobeschleunigung sind pro Gerät zu prüfen. ZOCKO speichert keine Anbieterpasswörter.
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
  cp linux/launcher.py linux/catalog.json "$stage/files/linux/"
  cp -R web "$stage/files/"
)
```

Danach den normalen pi-gen-Build für das passende Desktop-Ziel ausführen. Das Skript ist nur für die Build-Umgebung bestimmt. Es setzt weder Autologin noch Autostart. Das Betriebssystemabbild und der Start auf einem echten Pi wurden hier nicht getestet.
