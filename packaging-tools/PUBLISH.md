# ZOCKO 0.11.0 veröffentlichen

Die Geräte suchen nach einer neueren, passenden [GitHub-Veröffentlichung](https://github.com/NexoWatt/ZOCKO/releases). Ein Commit, ein Tag oder ein unveröffentlichter Entwurf löst keine Installation aus. **Stabil** ist voreingestellt. **Beta** berücksichtigt auch als Vorabversion markierte Releases.

## Versionsnummer und Schlüssel

Für beide Kanäle gilt eine aufsteigende Folge numerischer Versionen. Verwende etwa `v0.11.1` für eine Beta und `v0.11.2` für die folgende stabile Fassung. Der Zusatz `-beta` im Tag ist unzulässig. Erhöhe auch den Android-Versionscode bei jeder Veröffentlichung. Ein Wechsel zu Stabil führt zu keinem Downgrade.

Die Schlüssel bleiben außerhalb des Repositorys. Sichere sie getrennt von den Passwörtern. Behalte dieselben Schlüssel für künftige Aktualisierungen.

- `ZOCKO_UPDATE_KEY` enthält den absoluten Dateipfad zum privaten PEM-Schlüssel für die Signierung der Linux-Pakete, der SD-ZIP, der OS-Images, der OTA-Pakete und der Prüfsummenliste. Der entsprechende öffentliche Schlüssel liegt in `linux/update-public.pem` und wird in die Linux- und OS-Pakete eingebaut.
- `ZOCKO_RELEASE_CERT_SHA256` enthält den unabhängig geprüften SHA-256-Fingerabdruck des Android-Freigabezertifikats als 64 kleine Hexadezimalzeichen ohne Doppelpunkte. Prüfe ihn am gesicherten Keystore mit `keytool -list -v`.
- Nur für den Android-Build sind zusätzlich `ZOCKO_KEYSTORE`, `ZOCKO_KEY_ALIAS` und `ZOCKO_KEYSTORE_PASS_FILE` nötig. Gib absolute Pfade zum PKCS12-Keystore und zur privaten Passwortdatei an. Schlüssel und Keystore verwenden dasselbe Passwort.

Eine anders signierte Android-Testinstallation kann keine Aktualisierung mit dem Freigabezertifikat übernehmen. Vor einer Deinstallation die lokalen Spielstände sichern. Einzelheiten stehen unter [Android-Updates](../android/UPDATES.md).

## Pakete erstellen

Verwende einen frischen Build-Ordner. Die Prüfwerkzeuge benötigen Linux mit Python ab 3.9, Git, OpenSSL, `dpkg-deb`, `xz`, `zstd`, `apksigner` und `aapt2`. Die Android-Werkzeuge werden im Suchpfad oder unter `ANDROID_HOME/build-tools/35.0.0` gesucht. Eine abweichende Version kann in `BUILD_TOOLS_VERSION` stehen. Für den eigentlichen Bau kommen SDK, NDK, JDK und die in der [OS-Anleitung](../os/README.md) aufgeführten Werkzeuge hinzu.

Für Android, Linux und SD im Projektordner ausführen.

```sh
bash android/ci-build.sh
make deb sd
python3 -B packaging-tools/linux_zip.py dist
```

Beide Startabbilder und OTA-Archive mit `os/build.sh` bauen und nach `dist/` übernehmen. Erstelle das OS-Quellenarchiv aus denselben Paketständen mit `os/sources.py`. Kontrolliere die benötigten Pfade mit `python3 -B os/sources.py --help`. Die Veröffentlichung berücksichtigt genau elf Nutzdateien.

| Inhalt | Dateiname | Eigene Signaturdatei |
|---|---|---|
| Android ARM64 | `ZOCKO-0.11.0.apk` | Android-Signatur in der APK |
| Linux für ein Benutzerkonto | `ZOCKO-0.11.0.zip` | Ja |
| Debian | `zocko_0.11.0_all.deb` | Ja |
| Spielespeicher für SD | `ZOCKO-SD-0.11.0.zip` | Ja |
| PC-Startabbild | `ZOCKO-OS-0.11.0-PC-x86_64.img.zst` | Ja |
| PC-Systemupdate | `ZOCKO-OS-0.11.0-PC-x86_64.ota.zip` | Ja |
| Pi-5-Startabbild | `ZOCKO-OS-0.11.0-RPi5-arm64.img.xz` | Ja |
| Pi-5-Systemupdate | `ZOCKO-OS-0.11.0-RPi5-arm64.ota.zip` | Ja |
| Android-Kerne und Quellstände | `ZOCKO-Android-Kerne.zip` | Über die signierte Prüfsummenliste |
| Android-Quellen und Hinweise | `ZOCKO-Android-Quellen.zip` | Über die signierte Prüfsummenliste |
| OS-Quellen und Hinweise | `ZOCKO-OS-Quellen.zip` | Über die signierte Prüfsummenliste |

Das Linux-ZIP ist eine eigenständige Benutzerinstallation. Ein älteres Gesamtpaket mit integrierter APK passt nicht zu diesem Format. Das SD-Starterpaket enthält Spieleordner und ersetzt kein Startabbild. Ein OTA-Paket ist ausschließlich für das jeweilige ZOCKO-OS-A/B-System vorgesehen. Für den Wechsel von 0.10.0 zunächst die Daten sichern und das passende vollständige Image auf ein separates Medium schreiben.

Prüfe vor der Weitergabe Bildrechte, Lizenztexte und die Verfügbarkeit aller benötigten korrespondierenden Quellen. Die Begleitarchive enthalten auch Referenzen auf externe Quellen. Das betrifft insbesondere die [Tiny-Core-](../windows/README.md) und [Bionic-Komponenten](../windows64/README.md) sowie Alpine-Pakete. Führe reale Gerätetests für Installationen, Spielstände, Steuerung und den Rückfall nach einem fehlgeschlagenen Teststart durch.

## Offline signieren und prüfen

Beende laufende Builds. Für den folgenden Signaturschritt werden `ZOCKO_UPDATE_KEY` und `ZOCKO_RELEASE_CERT_SHA256` benötigt. Nach der Prüfung entstehen sieben Signaturen mit zusätzlicher Endung `.sig` sowie `SHA256SUMS` und `SHA256SUMS.sig`. Der Befehl ersetzt bestehende Signaturdateien nach erfolgreicher Prüfung. Die 18 Einträge der Liste umfassen alle elf Nutzdateien und ihre sieben separaten Signaturen.

```sh
python3 -B packaging-tools/publish.py --sign
```

Für die anschließende Kontrolle ist kein privater Schlüssel nötig. Setze den Android-Fingerabdruck auch bei der Kontrolle, um zusätzlich das bekannte Freigabezertifikat abzugleichen.

```sh
python3 -B packaging-tools/publish.py
python3 -B packaging-tools/test_publish.py
```

Die lokale Prüfung vergleicht Versionsnummern, gemeinsame Oberfläche und Inhalte, Android-Kerne, Quellarchive, Paketdaten, Signaturen und Prüfsummen. Sie entpackt die beiden vollständigen Startabbilder als Datenstrom, kontrolliert die Partitionstabelle und vergleicht die erste Systempartition mit dem zugehörigen OTA-System. Es entsteht keine unkomprimierte Kopie des Startabbilds. Die Tests verwenden temporäre Dateien, einen Wegwerfschlüssel und simulierte GitHub-Antworten.

Für die reine Prüfung heruntergeladener Dateien im Ordner `dist/` genügen ein zuvor vertrauenswürdig bezogener öffentlicher Schlüssel und die folgenden Befehle.

```sh
openssl dgst -sha256 -verify ../linux/update-public.pem -signature SHA256SUMS.sig SHA256SUMS
sha256sum -c SHA256SUMS
```

## Auf GitHub freigeben

**Die folgenden Befehle veröffentlichen öffentlich. Wähle genau einen Kanal.** Benötigt werden eine authentifizierte GitHub CLI mit Schreibzugriff auf `NexoWatt/ZOCKO`, der Android-Fingerabdruck und ein sauberer Git-Arbeitsbaum. Der Dateibaum des Tags oder bei fehlendem Tag von `main` auf GitHub muss mit dem lokalen `HEAD` übereinstimmen.

Für eine stabile Fassung ausführen.

```sh
python3 -B packaging-tools/publish.py --publish
```

Für eine Vorabversion ausführen.

```sh
python3 -B packaging-tools/publish.py --publish --beta
```

Nur bei einer Veröffentlichung erstellt das Skript für den Upload separate Kopien aller 20 Dateien. Plane dafür ausreichend freien Speicher im Build-Verzeichnis ein. Nach der lokalen Prüfung erstellt die GitHub CLI einen Entwurf für den geprüften Commit. Das Skript kontrolliert vor der Freigabe den Kanal, die Ziel-Revision, Dateianzahl, Namen, Größen und GitHub-SHA-256-Werte. Danach vergleicht es die veröffentlichten Dateien einschließlich ihrer Downloadadressen. Nur stabile Releases werden als neuestes Release markiert.

Bei einem Fehler vor der Veröffentlichung kann ein Entwurf zurückbleiben. Nach einem Fehler bei der abschließenden Kontrolle kann das Release bereits öffentlich sein. Kontrolliere in beiden Fällen die [Releases](https://github.com/NexoWatt/ZOCKO/releases). Bestehende Entwürfe und veröffentlichte Versionen werden nicht überschrieben.
