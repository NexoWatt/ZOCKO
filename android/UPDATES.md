# Android-Updates über GitHub

Diese APK ist für den direkten Download aus den [ZOCKO-Releases](https://github.com/NexoWatt/ZOCKO/releases) bestimmt. Die erste Installation erfolgt manuell. Ab Version 0.4.0 prüft ZOCKO beim Start und anschließend etwa alle sechs Stunden im Vordergrund auf neue Versionen. Unter **System → Updates** kannst du die automatische Prüfung ausschalten oder **Jetzt prüfen** wählen. Erst wenn du die angezeigte Version auswählst, lädt ZOCKO die APK herunter. Die Installation bestätigst du im Android-Systemdialog.

Ab 0.11.0 kannst du unter **System → Updates → Kanal** zwischen **Stabil** und **Beta** wechseln. Stabil ist voreingestellt. Ein Kanalwechsel prüft die Veröffentlichungen neu. Beim Wechsel zurück zu Stabil bleibt eine bereits installierte höhere Beta erhalten, bis eine neuere stabile Fassung verfügbar ist.

Die offizielle 0.11.0 trägt den Android-Versionscode 12. Der SHA-256-Fingerabdruck ihres Signaturzertifikats ist `4fe3c2c29ab18386ae959e61b7c50baff637a6898fec5d9d5cf3ca3ede6118f8`. Eine ältere Test-APK kann anders signiert sein. Android lehnt dann das direkte Update ab. Durch eine Deinstallation gehen lokale Spielstände, Importdaten und Einstellungen verloren. Sichere deine Daten vor einem Wechsel und behalte die bisherige Installation, solange eine Sicherung fehlt.

Falls Android zuerst die Einstellungen für unbekannte Apps öffnet, kannst du die Installation aus dieser Quelle für ZOCKO erlauben. Kehre anschließend zurück, prüfe erneut und wähle das Update. Nach der Installation kannst du die Freigabe zurücknehmen. Eine abgebrochene Installation lässt die bisherige App bestehen.

## Was die App prüft

- Im Kanal Stabil fragt die native App [das neueste stabile GitHub-Release](https://api.github.com/repos/NexoWatt/ZOCKO/releases/latest) ab. Im Kanal Beta wählt sie die höchste passende Version aus den [letzten 20 Releases](https://api.github.com/repos/NexoWatt/ZOCKO/releases?per_page=20) einschließlich Vorabversionen. Sie bindet jede Installation an den geprüften Kanal und die geprüfte Versionsnummer. Die eingebettete Webansicht bleibt für Netzwerkzugriffe gesperrt. Die Oberfläche kann eine Version auswählen und keine Downloadadresse oder Dateipfade übergeben.
- Die Versionsnummer besteht aus drei Dezimalzahlen, beispielsweise `0.11.0`. Das Git-Tag darf zusätzlich mit `v` beginnen. Entwürfe werden immer übersprungen. Kennzeichne eine Vorabversion auf GitHub als „Pre-release“ und gib ihr eine eigene Versionsnummer. Das Präfix `v` ist zulässig, Zusätze wie `-beta` sind ausgeschlossen.
- Das Release muss genau eine passende APK mit dem Namen `ZOCKO-0.11.0.apk` für das Beispiel enthalten. Der Download ist auf 768 MiB und 1200 Sekunden begrenzt. Für die Metadaten gelten 1 MiB und 20 Sekunden. Weiterleitungen für die APK sind nur über HTTPS an die GitHub-Hosts `release-assets.githubusercontent.com` und `objects.githubusercontent.com` erlaubt.
- ZOCKO vergleicht Länge und SHA-256-Prüfsumme mit den beim Prüfen erhaltenen GitHub-Metadaten. Anschließend prüft Android die APK. Paketname, Versionsname und aktuelle Signaturzertifikate müssen passen. Versionsnummer und Android-Versionscode müssen höher sein als bei der installierten App.
- Die APK wird im privaten Cache zwischengespeichert. Nach der Übergabe an Android oder einem Fehler entfernt ZOCKO die temporäre Datei. Schließt du ZOCKO vor dem Bestätigungsdialog, prüfe beim nächsten Start erneut.

## Hinweise für Veröffentlichungen

Erhöhe `versionName` und `versionCode` im Manifest. Signiere Updates für `org.zocko.launcher` dauerhaft mit demselben geschützten Schlüssel. Sichere den Schlüssel außerhalb des Repositorys. Der Testschlüssel aus `android/build.sh` ist lokal. Eine anders signierte Testversion kann keine Updates aus dem offiziellen Kanal übernehmen. Das gilt auch bei einem Wechsel der Signaturzertifikate.

Lade die fertige, signierte APK unter dem exakten Dateinamen als Release-Asset hoch. Kontrolliere über die [GitHub-Releases-API](https://docs.github.com/en/rest/releases/releases), ob das Feld `digest` eine SHA-256-Prüfsumme enthält. Ein Quellcodearchiv allein reicht nicht aus.

Diese Variante verwendet die Berechtigungen `INTERNET` und `REQUEST_INSTALL_PACKAGES`. Für eine Google-Play-Ausgabe müssen die Selbstaktualisierung und die Installationsberechtigung entfallen. Siehe die [Vorgaben von Google Play](https://support.google.com/googleplay/android-developer/answer/12085295) und [Android PackageInstaller](https://developer.android.com/reference/android/content/pm/PackageInstaller).

## Signierter Build

Im Projektordner mit Linux, JDK ab 17, Python 3, make, zip, curl, zstd, dem Android SDK für API 35, Build Tools 35.0.0 und NDK r27d arbeiten. Setze `ANDROID_HOME`, `ANDROID_NDK_HOME` und die vier Signaturvariablen aus [PUBLISH.md](../packaging-tools/PUBLISH.md). Für lokale Tests ohne Freigabeschlüssel genügt `make android`.

```sh
bash android/ci-build.sh
```

Das Skript prüft den Updater und die nativen Kerne, baut die APK und vergleicht den Signaturfingerabdruck. Es lädt keine Dateien auf GitHub hoch. Die Dateien in `dist/` gehören zusammen.

- `ZOCKO-0.11.0.apk` ist die vollständige Android-App.
- `ZOCKO-Android-Kerne.zip` enthält die festgelegten Libretro-Bibliotheken und zugehörigen Quellstände. Für Folgebuilds das Archiv in den Ordner `ZOCKO_CORE_CACHE` entpacken, falls der nächtliche Libretro-Build bereits gewechselt hat.
- `ZOCKO-Android-Quellen.zip` enthält die verwendeten Winlator-Quellen, ZOCKO-Anpassungen, Anbieterhinweise und Prüfsummen der APK-Dateien. Die Bezugsquellen der übrigen Laufzeiten stehen im Archiv. Vollständigkeit der externen Laufzeitquellen und Lizenzen vor der Weitergabe gesondert prüfen, insbesondere die [Tiny-Core-](../windows/README.md) und [Bionic-Komponenten](../windows64/README.md).

Für den Offline-Build werden vollständige Caches für die Kerne, Windows- und Win64-Laufzeit sowie `JSON_JAR` für `org.json:json:20250517` benötigt. Ohne lokales JAR lädt das Skript dieses Testwerkzeug aus Maven Central und prüft seinen SHA-256-Wert.

## Offline-Test

Führe die Befehle im Verzeichnis `android` mit einem JDK und einem lokalen `org.json`-JAR aus. Setze `JSON_JAR` auf dessen Pfad. Die Testklasse ersetzt die HTTPS-Antworten nur in ihrem eigenen Java-Prozess. Sie prüft beide Kanäle, Kanalbindung, Versionsvergleich, Asset-Auswahl, fehlende Releases, Weiterleitungen, Dateilänge und Prüfsumme.

```sh
work=$(mktemp -d)
javac -cp "$JSON_JAR" -d "$work" src/org/zocko/launcher/GitHubRelease.java tests/org/zocko/launcher/GitHubReleaseTest.java
java -ea -cp "$work:$JSON_JAR" org.zocko.launcher.GitHubReleaseTest
```

Der Offline-Test deckt die Android-Systemdialoge und die Installation auf einem Gerät nicht ab.

## Enthaltene Komponenten

Die APK aktualisiert ZOCKO, die eingebetteten Emulatoren und die [Windows-Komponenten](WINDOWS.md) als ein Paket. Bereits eingerichtete Laufwerke und Spielstände bleiben bei einer normalen Aktualisierung im appinternen Speicher. Das Android-System und dessen Treiber verwaltet der Gerätehersteller.
