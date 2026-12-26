# Android-Updates über GitHub

Diese APK ist für den direkten Download aus den [ZOCKO-Releases](https://github.com/NexoWatt/ZOCKO/releases) bestimmt. Die erste Installation erfolgt manuell. Ab Version 0.4.0 prüft ZOCKO beim Start und anschließend etwa alle sechs Stunden im Vordergrund auf neue Versionen. Unter **System → Updates** kannst du die automatische Prüfung ausschalten oder **Jetzt prüfen** wählen. Erst wenn du die angezeigte Version auswählst, lädt ZOCKO die APK herunter. Die Installation bestätigst du im Android-Systemdialog.

Falls Android zuerst die Einstellungen für unbekannte Apps öffnet, kannst du die Installation aus dieser Quelle für ZOCKO erlauben. Kehre anschließend zurück, prüfe erneut und wähle das Update. Nach der Installation kannst du die Freigabe zurücknehmen. Eine abgebrochene Installation lässt die bisherige App bestehen.

## Was die App prüft

- Die native App fragt ausschließlich [das letzte öffentliche GitHub-Release](https://api.github.com/repos/NexoWatt/ZOCKO/releases/latest) ab. Die eingebettete Webansicht bleibt für Netzwerkzugriffe gesperrt. Die Oberfläche kann eine Version auswählen und keine Downloadadresse oder Dateipfade übergeben.
- Die Versionsnummer besteht aus drei Dezimalzahlen, beispielsweise `0.10.0`. Das Git-Tag darf zusätzlich mit `v` beginnen. Entwürfe und Vorabversionen werden übersprungen.
- Das Release muss genau eine passende APK mit dem Namen `ZOCKO-0.10.0.apk` für das Beispiel enthalten. Der Download ist auf 768 MiB und 1200 Sekunden begrenzt. Für die Metadaten gelten 1 MiB und 20 Sekunden. Weiterleitungen für die APK sind nur über HTTPS an die GitHub-Hosts `release-assets.githubusercontent.com` und `objects.githubusercontent.com` erlaubt.
- ZOCKO vergleicht Länge und SHA-256-Prüfsumme mit den beim Prüfen erhaltenen GitHub-Metadaten. Anschließend prüft Android die APK. Paketname, Versionsname und aktuelle Signaturzertifikate müssen passen. Versionsnummer und Android-Versionscode müssen höher sein als bei der installierten App.
- Die APK wird im privaten Cache zwischengespeichert. Nach der Übergabe an Android oder einem Fehler entfernt ZOCKO die temporäre Datei. Schließt du ZOCKO vor dem Bestätigungsdialog, prüfe beim nächsten Start erneut.

## Hinweise für Veröffentlichungen

Erhöhe `versionName` und `versionCode` im Manifest. Signiere Updates für `org.zocko.launcher` dauerhaft mit demselben geschützten Schlüssel. Sichere den Schlüssel außerhalb des Repositorys. Der Testschlüssel aus `android/build.sh` ist lokal. Eine anders signierte Testversion kann keine Updates aus dem offiziellen Kanal übernehmen. Das gilt auch bei einem Wechsel der Signaturzertifikate.

Lade die fertige, signierte APK unter dem exakten Dateinamen als Release-Asset hoch. Kontrolliere über die [GitHub-Releases-API](https://docs.github.com/en/rest/releases/releases), ob das Feld `digest` eine SHA-256-Prüfsumme enthält. Ein Quellcodearchiv allein reicht nicht aus.

Diese Variante verwendet die Berechtigungen `INTERNET` und `REQUEST_INSTALL_PACKAGES`. Für eine Google-Play-Ausgabe müssen die Selbstaktualisierung und die Installationsberechtigung entfallen. Siehe die [Vorgaben von Google Play](https://support.google.com/googleplay/android-developer/answer/12085295) und [Android PackageInstaller](https://developer.android.com/reference/android/content/pm/PackageInstaller).

## Offline-Test

Führe die Befehle im Verzeichnis `android` mit einem JDK und einem lokalen `org.json`-JAR aus. Setze `JSON_JAR` auf dessen Pfad. Die Testklasse ersetzt die HTTPS-Antworten nur in ihrem eigenen Java-Prozess. Sie prüft Versionsvergleich, Asset-Auswahl, fehlende Releases, Weiterleitungen, Dateilänge und Prüfsumme.

```sh
work=$(mktemp -d)
javac -cp "$JSON_JAR" -d "$work" src/org/zocko/launcher/GitHubRelease.java tests/org/zocko/launcher/GitHubReleaseTest.java
java -ea -cp "$work:$JSON_JAR" org.zocko.launcher.GitHubReleaseTest
```

Der Offline-Test deckt die Android-Systemdialoge und die Installation auf einem Gerät nicht ab.

## PC-Komponenten

Der ZOCKO-Updater prüft die kleine Standard-APK. Die [optionalen PC-Komponenten](WINDOWS.md) werden separat und nur nach Auswahl eingerichtet. Sie haben eigene Paketnamen und werden nicht vom ZOCKO-Updater aktualisiert.
