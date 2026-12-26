# Updates auf GitHub veröffentlichen

Die App sucht im [neuesten stabilen Release](https://github.com/NexoWatt/ZOCKO/releases/latest) nach ihrer Paketversion. Ein Commit auf `main`, ein Tag oder ein Entwurf allein löst kein Update aus.

## Offline prüfen

Im Git-Arbeitsbaum werden Python 3.9 oder neuer, Git, `dpkg-deb`, `aapt2` und `apksigner` benötigt. Die Android-Werkzeuge können im Suchpfad oder unter `ANDROID_HOME/build-tools/35.0.0` liegen. Für andere Build Tools setze `BUILD_TOOLS_VERSION`.

Baue und teste die Pakete auf dem Release-Rechner. Für `v0.10.0` erwartet das Skript in `dist/` genau diese vier Dateien.

- `ZOCKO-0.10.0.apk`
- `ZOCKO-0.10.0.zip`
- `zocko_0.10.0_all.deb`
- `ZOCKO-SD-0.10.0.zip`

Im Projektordner ausführen.

```sh
python3 -B packaging-tools/publish.py
```

Der lokale Test liest die Versionsnummer aus dem Android-Manifest, vergleicht Paketdaten und Quellen, prüft die beiden ZIP-Prüfsummenlisten und gibt die vier SHA-256-Werte aus. Er ruft GitHub nicht auf.

## Android-Schlüssel für die erste stabile Version

Für lokale Tests erzeugt `android/build.sh` einen Entwicklungsschlüssel. Die Offline-Prüfung akzeptiert eine gültig signierte Test-APK. Die Veröffentlichung verlangt einen fest hinterlegten Freigabefingerabdruck und lehnt die ZOCKO-Testzertifikate ab.

Verwende für alle stabilen Versionen denselben dauerhaft gesicherten PKCS12-Schlüssel. Halte ihn und die Passwortdatei außerhalb des Projekts. Setze auf dem Build-Rechner vor `make release` die folgenden Variablen.

- `ZOCKO_KEYSTORE` ist der absolute Pfad zum Keystore.
- `ZOCKO_KEY_ALIAS` ist der Alias des Schlüssels.
- `ZOCKO_KEYSTORE_PASS_FILE` ist der absolute Pfad zur nur für den Herausgeber lesbaren Passwortdatei. Der Schlüssel nutzt dasselbe Passwort.
- `ZOCKO_RELEASE_CERT_SHA256` ist der unabhängig hinterlegte SHA-256-Fingerabdruck des Freigabezertifikats mit 64 kleinen Hexadezimalzeichen ohne Doppelpunkte. Prüfe ihn vorab mit `keytool -list -v` am gesicherten Keystore.

Build und Freigabe prüfen die Signatur gegen diesen Wert. Ein Wechsel von einer anders signierten Testversion erfordert eine neue Installation und kann lokale Spielstände kosten. Sichere Daten vor dem Wechsel.

## Als stabile Version freigeben

Verwende eine aktuelle GitHub CLI mit Schreibzugriff auf `NexoWatt/ZOCKO` und einen sauberen Git-Arbeitsbaum. Liegt der Tag bereits auf GitHub, muss sein Dateibaum dem lokalen `HEAD` entsprechen. Sonst gilt derselbe Vergleich für den GitHub-Branch `main`. Die lokale Commit-Historie darf abweichen.

**Der folgende Befehl veröffentlicht das Update öffentlich.**

```sh
python3 -B packaging-tools/publish.py --publish
```

Das Skript prüft erneut, verwendet die vollständige Commit-ID von GitHub und erstellt einen [Entwurf](https://cli.github.com/manual/gh_release_create) mit den vier Paketen und `SHA256SUMS`. Es vergleicht für alle fünf [Uploads](https://docs.github.com/en/rest/releases/assets) Namen, Größen und SHA-256-Werte. Erst danach [veröffentlicht](https://cli.github.com/manual/gh_release_edit) es den Entwurf als neueste stabile Version.

Bei einem Fehler vor der Freigabe kann ein Entwurf zurückbleiben. Prüfe ihn unter [Releases](https://github.com/NexoWatt/ZOCKO/releases), bevor du einen neuen Anlauf startest. Bestehende Releases und Entwürfe werden nicht überschrieben.

## Android ab 0.10.0

Vor einer öffentlichen Binärfreigabe die Windows-Lizenzen, die vollständigen korrespondierenden Quellen und die Bildrechte prüfen. Das Archiv mit den drei nativen Kernen und deren Quellständen muss zusammen mit dem passenden Quellstand verfügbar bleiben. Das Veröffentlichungsprogramm lädt dieses zusätzliche Archiv nicht automatisch mit hoch. Verwende für die Hardwareprüfung zuerst den lokalen Test-Build. Prüfe PS2-Grafikausgabe und Win64-Installation auf tatsächlichen Zielgeräten. Ältere APKs mit einem Downloadlimit von 128 MiB benötigen für den Wechsel auf 0.10.0 die manuelle Installation über die bisherige App mit identischer Signatur.
