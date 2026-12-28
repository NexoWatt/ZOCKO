# Eine ZOCKO-Version veröffentlichen

Die [Downloadseite](https://nexowatt.github.io/ZOCKO/) zeigt ZOCKO OS, ZOCKO Mobile und ZOCKO Desktop. GitHub Pages veröffentlicht den Ordner `docs/` auf `main`. Die Seite berücksichtigt nur vollständige Releases mit passenden Downloadadressen. Stabil hat Vorrang. Eine neuere Beta steht gesondert zur Wahl. Ohne JavaScript oder bei einem Ausfall der API bleiben die fest verlinkten Downloads der Beta 0.12.6 inklusive [USB-Updates](https://nexowatt.github.io/ZOCKO/#usb) verfügbar. Aktualisiere die statischen Links, Größen und Tests nur für bereits veröffentlichte Versionen.

## GitHub Actions

1. Prüfe den Code und die Änderungen seit dem letzten Release. Bereite die höhere Version im Projektverzeichnis vor, beispielsweise mit `python3 -B packaging-tools/ci-plan.py --prepare 0.11.1 --channel Beta`. Für eine stabile Ausgabe verwende `--channel Stabil` mit einer eigenen, höheren Nummer. Das Skript erhöht den Android-Code, aktualisiert die Paketnamen und erstellt `release-plan.json`. Es führt keinen Commit und keinen Upload aus.
2. Prüfe den Diff und übernimm alle zusammengehörigen Änderungen in einem Commit nach `main`. Eine Änderung von `release-plan.json` auf diesem Zweig startet [ZOCKO veröffentlichen](https://github.com/NexoWatt/ZOCKO/actions/workflows/release.yml). Gewöhnliche Codeänderungen lösen keine Freigabe aus. Alternativ lässt sich auf `main` ein Lauf mit dem vorbereiteten Quellstand und dem gewünschten Kanal manuell starten.
3. Der Lauf prüft Versionsfolge und Quellstand, baut Android und Linux sowie die PC- und Pi-Systeme getrennt und prüft die zwölf Ergebnisse ohne Freigabeschlüssel. Die kurzlebigen Testartefakte sind für die Pipeline bestimmt. Die Test-APK trägt keine Freigabesignatur.
4. Öffne den wartenden Lauf. Prüfe den Commit einschließlich Workflow, Build- und Signierskripten, den Kanal und die Testergebnisse. Wähle nur für einen vertrauenswürdigen Stand **Review deployments → zocko-release → Approve and deploy**. Als Prüfer ist nur das Konto NexoWatt vorgesehen. Eine abgelehnte Freigabe verhindert den Signierschritt.
5. Die Signierung und die erneute Kontrolle erfolgen auf einem separaten Runner. Nur der letzte Job darf das Release schreiben. Er prüft die 22 Dateien vor und nach der Veröffentlichung. Die Downloadseite liest das neue Release von GitHub ein. Bei einem Fehler alle Jobs neu starten, da die übergebenen Artefakte pro Versuch getrennt sind. Vorher auf einen bereits angelegten Entwurf prüfen.

6. Aktualisiere nach der Veröffentlichung die [Projektseite](../README.md) und die Downloadseite gemeinsam. Ersetze den Abschnitt „Neu in …“ durch die wichtigsten Änderungen der gerade veröffentlichten Version. Verlinke deren GitHub-Release und prüfe den Updatekanal. Behalte die Anleitungen für Installation und Updates bei. Frühere Änderungen bleiben in den [GitHub Releases](https://github.com/NexoWatt/ZOCKO/releases).

### Testen ohne Veröffentlichung

Unter **Actions → ZOCKO veröffentlichen → Run workflow** auf `main` ist **Probelauf** voreingestellt. Er baut und prüft alle Pakete ohne Zugriff auf die geschützte Umgebung. **Schluesseltest** prüft nach persönlicher Freigabe ausschließlich die hinterlegten Signaturidentitäten. Beide Modi veröffentlichen nichts.

### Freigabe und Wiederherstellung

Die Umgebung `zocko-release` erlaubt ausschließlich den Branch `main`. Erforderlicher Prüfer ist NexoWatt. Das Überspringen durch Administratoren ist abgeschaltet. Die eigene Freigabe bleibt erlaubt, damit derselbe Kontoinhaber einen Lauf starten und gezielt bestätigen kann. Diese Regeln sind separate GitHub-Einstellungen. Nach einer Projektübertragung oder Neuerstellung zuerst die Regeln prüfen. Keine gleichnamigen Secrets auf Repository- oder Organisationsebene anlegen.

Für eine Wiederherstellung werden als **Environment secrets** einmalig `ZOCKO_SIGNING_ZIP_B64` (Base64 des verschlüsselten Schlüsselarchivs mit den Einträgen `zocko.p12` und `update.encrypted.pem`) und `ZOCKO_SIGNING_PASSWORD` (gemeinsamer Wiederherstellungscode) benötigt. Den Code getrennt vom Archiv sichern. Niemals Schlüssel, Codes oder ihren Base64-Text in Issues, Commits, Artefakte oder Workflow-Eingabefelder eintragen. Im geprüften Workflow erhält ausschließlich der Signierschritt die Werte. Wer den Code eines anschließend genehmigten Laufs kontrolliert, kann sie dort verwenden. Änderungen vor jeder Freigabe prüfen.

Die Abhängigkeiten aus v0.11.0 bleiben in `ci-build-inputs.py` auf feste Prüfsummen gebunden. Der Test erkannter Versionen ändert sie nicht. Aktualisiere sie bei einem geplanten Wechsel der Abhängigkeiten separat.

## Manuelle Veröffentlichung im Ausnahmefall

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

Für 0.11.1 enthält `packaging-tools/alpine-recipes.zip` 45 zusätzliche, unveränderte Alpine-Paketrezepte mit den zugehörigen Patches. Der Build prüft vor dem Einlesen die SHA-256-Summe und wählt über den Paketnamen und die genaue Revision aus der Alpine-Paketdatenbank aus. Er führt keine APKBUILD-Datei aus. Herkunft und Prüfsummen stehen im erzeugten Quellenarchiv unter `Pakete.tsv` und `Distfiles.tsv`. Bei einem Paketwechsel ermittelt `os/sources.py` fehlende Revisionen neu.

Alle drei Startabbilder und OTA-Archive mit `os/build.sh` bauen und nach `dist/` übernehmen. Erstelle das OS-Quellenarchiv aus denselben Paketständen mit `os/sources.py`. Kontrolliere die benötigten Pfade mit `python3 -B os/sources.py --help`. Die Veröffentlichung berücksichtigt genau zwölf Nutzdateien.

| Inhalt | Dateiname | Eigene Signaturdatei |
|---|---|---|
| Android ARM64 | `ZOCKO-0.11.0.apk` | Android-Signatur in der APK |
| Linux für ein Benutzerkonto | `ZOCKO-0.11.0.zip` | Ja |
| Debian | `zocko_0.11.0_all.deb` | Ja |
| Spielespeicher für SD | `ZOCKO-SD-0.11.0.zip` | Ja |
| PC-Startabbild | `ZOCKO-OS-0.11.0-PC-x86_64.img.zst` | Ja |
| PC-Systemupdate | `ZOCKO-OS-0.11.0-PC-x86_64.ota.zip` | Ja |
| Pi-5-Abbild ab 64 GB | `ZOCKO-OS-0.12.6-RPi5-arm64-ROMs-40GiB.img.xz` | Ja |
| Pi-5-Startabbild | `ZOCKO-OS-0.11.0-RPi5-arm64.img.xz` | Ja |
| Pi-5-Systemupdate | `ZOCKO-OS-0.11.0-RPi5-arm64.ota.zip` | Ja |
| Android-Kerne und Quellstände | `ZOCKO-Android-Kerne.zip` | Über die signierte Prüfsummenliste |
| Android-Quellen und Hinweise | `ZOCKO-Android-Quellen.zip` | Über die signierte Prüfsummenliste |
| OS-Quellen und Hinweise | `ZOCKO-OS-Quellen.zip` | Über die signierte Prüfsummenliste |

Das Linux-ZIP ist eine eigenständige Benutzerinstallation. Ein älteres Gesamtpaket mit integrierter APK passt nicht zu diesem Format. Das SD-Starterpaket enthält Spieleordner und ersetzt kein Startabbild. Ein OTA-Paket ist ausschließlich für das jeweilige ZOCKO-OS-A/B-System vorgesehen. Für den Wechsel von 0.10.0 zunächst die Daten sichern und das passende vollständige Image auf ein separates Medium schreiben.

Prüfe vor der Weitergabe Bildrechte, Lizenztexte und die Verfügbarkeit aller benötigten korrespondierenden Quellen. Die Begleitarchive enthalten auch Referenzen auf externe Quellen. Das betrifft insbesondere die [Tiny-Core-](../windows/README.md) und [Bionic-Komponenten](../windows64/README.md) sowie Alpine-Pakete. Führe reale Gerätetests für Installationen, Spielstände, Steuerung und den Rückfall nach einem fehlgeschlagenen Teststart durch.

## Offline signieren und prüfen

Beende laufende Builds. Für den folgenden Signaturschritt werden `ZOCKO_UPDATE_KEY` und `ZOCKO_RELEASE_CERT_SHA256` benötigt. Nach der Prüfung entstehen acht Signaturen mit zusätzlicher Endung `.sig` sowie `SHA256SUMS` und `SHA256SUMS.sig`. Der Befehl ersetzt bestehende Signaturdateien nach erfolgreicher Prüfung. Die 20 Einträge der Liste umfassen alle zwölf Nutzdateien und ihre acht separaten Signaturen.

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

Nur bei einer Veröffentlichung erstellt das Skript für den Upload separate Kopien aller 22 Dateien. Plane dafür ausreichend freien Speicher im Build-Verzeichnis ein. Nach der lokalen Prüfung erstellt die GitHub CLI einen Entwurf für den geprüften Commit. Das Skript kontrolliert vor der Freigabe den Kanal, die Ziel-Revision, Dateianzahl, Namen, Größen und GitHub-SHA-256-Werte. Danach vergleicht es die veröffentlichten Dateien einschließlich ihrer Downloadadressen. Nur stabile Releases werden als neuestes Release markiert.

Bei einem Fehler vor der Veröffentlichung kann ein Entwurf zurückbleiben. Nach einem Fehler bei der abschließenden Kontrolle kann das Release bereits öffentlich sein. Kontrolliere in beiden Fällen die [Releases](https://github.com/NexoWatt/ZOCKO/releases). Bestehende Entwürfe und veröffentlichte Versionen werden nicht überschrieben.
