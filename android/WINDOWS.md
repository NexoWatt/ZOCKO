# Windows-Spiele auf dem Android-Handheld

Öffne **Apps → Windows-Spiele**. Die gleiche Ansicht ist in **Bibliothek** und **System** erreichbar. Die Web-Vorschau unter `#windows` simuliert nur die Bedienung. Sie ändert keine installierten Apps.

## Welche APK passt?

Alle Varianten nutzen den Paketnamen `org.zocko.launcher` und dieselbe Versionsnummer. Wähle eine Variante.

| Variante | Enthaltene Original-Installer | Bedarf bei der Einrichtung |
| --- | --- | --- |
| Standard | keine | ZOCKO lädt die jeweils gewählte Komponente nach |
| Handheld | Winlator | GameNative wird bei Bedarf nachgeladen |
| Komplett | GameNative und Winlator | Beide Installer sind lokal verfügbar |

ZOCKO übergibt die geprüften Pakete einzeln an Android. Android installiert die Komponenten mit eigener App-Identität. Bestätige nur die gewünschten Installationen. Falls die Berechtigung fehlt, wähle ZOCKO als Installationsquelle, kehre zurück und tippe erneut auf **Einrichten**. Danach kannst du die Berechtigung wieder entziehen. Schalte die Android-Sicherheitsprüfung nicht ab. Installierte Apps werden erkannt und nicht überschrieben.

Plane für die Einrichtung zusätzlich Platz für die temporäre APK, Androids Installationskopie und die entpackten Daten ein. Spiele brauchen eigenen Speicherplatz. Die Komplett-APK ist auch nach der Einrichtung entsprechend groß. Sie enthält keine Windows-Spiele, Konten oder Lizenzen. Bei der ersten Anmeldung, dem Laden von Spielen oder weiteren Komponenten kann Internet nötig sein. Über den ZOCKO-Updater wird die kleine Standard-APK aktualisiert. Eine solche Aktualisierung ersetzt auch eine große ZOCKO-Variante. Bereits installierte Clients bleiben eigenständig.

## GameNative

1. **Einrichten** wählen und die Installation bestätigen. GameNative öffnen, beim passenden Dienst anmelden, Spiel suchen und installieren. Die Windows-Lizenz ist Voraussetzung. ZOCKO speichert keine Zugangsdaten.
2. **Ohne Wechsel der Start-App** in ZOCKO auf **Spiel verknüpfen** tippen. Gib den Namen und bei Steam die App-ID oder einen Link wie `https://store.steampowered.com/app/504230/` ein. Bei anderen Plattformen zählt die numerische GameNative-ID. Bereits hinterlegte Steam-Spiele haben in den Spieldetails die Option **Windows über GameNative**.
3. **Ohne Tippen** kannst du stattdessen ZOCKO als Android-Start-App auswählen. Wähle in GameNative die Funktion zum Hinzufügen eines Spiels zum Startbildschirm. Bestätige die Verknüpfung in ZOCKO. Du kannst die Start-App später in Android wieder ändern. Die Android-Verknüpfungen stehen ZOCKO nur mit der nötigen Launcher-Berechtigung zur Verfügung.
4. Über die Kachel in **Bibliothek** oder **Meine Windows-Spiele** fordert ZOCKO den Spielstart an. GameNative prüft selbst, ob der Titel installiert ist. Die Beschriftung „Verknüpft“ bestätigt nur die Verknüpfung. **Entfernen** löscht die Verknüpfung, das Spiel bleibt erhalten.

GameNative 1.4.2 bietet einen [Startbefehl](https://github.com/utkarshdalal/GameNative/blob/v1.4.2/app/src/main/java/app/gamenative/utils/IntentLaunchManager.kt) für installierte Spiele. Der Download des gewählten Spiels muss im Client ausgelöst werden. Ein Kaltstart mit Anmeldung kann weitere Eingaben erfordern. ZOCKO liest weder die private Spieledatenbank noch Steam-Zugangsdaten aus.

## Winlator

1. Winlator einrichten, öffnen und einen Container anlegen. Die Standardzuordnung von Laufwerk D zum Android-Downloadordner beibehalten.
2. Ab Android 10 in ZOCKO **EXE auswählen** nutzen. Eine vertrauenswürdige EXE und gegebenenfalls alle zugehörigen BIN-Dateien gemeinsam wählen. Die Dateien werden in einen neuen Unterordner von `Download/ZOCKO` kopiert. ZOCKO öffnet oder analysiert das Spiel selbst nicht. Lass ZOCKO während des Kopierens geöffnet. Unter Android 8 oder 9 die Dateien selbst in Downloads ablegen.
3. **Winlator öffnen**, den Container starten und unter `D:\ZOCKO` den angezeigten Unterordner öffnen. Die EXE dort ausführen. Für installierbare Spiele als Ziel C wählen und anschließend in Winlator eine Verknüpfung anlegen. Die [Startaktivität für einzelne Spiele](https://github.com/brunodev85/winlator-app/blob/main/app/src/main/AndroidManifest.xml) ist bei der offiziellen Version 11.3 privat. Deshalb bleibt die Auswahl im Container oder im Winlator-Menü nötig.
4. Kopien in Downloads sind für andere berechtigte Apps sichtbar und bleiben beim Deinstallieren von ZOCKO erhalten. Lösche sie im Dateimanager, wenn du sie nicht mehr brauchst. Ein portables Spiel kann weiterhin auf die Dateien angewiesen sein.

Pro Kopie werden eine EXE und maximal 127 BIN-Dateien im selben Verzeichnis unterstützt. Komplexe Ordnerstrukturen, weitere Begleitdateien oder Archive direkt im Dateimanager vorbereiten. Eine gültige Dateiendung und eine MZ-Kennung bieten keinen Schutz vor schädlicher Software.

## Kompatibilität und Testumfang

Die Originalpakete benötigen mindestens Android 8. GameNative 1.4.2 bietet ARM64 und 32-Bit-ARM, Winlator 11.3 ARM64. Grafiktreiber, Hauptspeicher, DRM, Anti-Cheat, Controller und die jeweilige App-Version beeinflussen den Start. Für die Orientierung gibt es [Geräteberichte](https://gamenative.app/will-it-run/). Controllerbelegung, Touch-Overlay und Grafikeinstellungen für das Windows-Spiel werden im jeweiligen Client konfiguriert.

Getestet werden Gleichheit und Signatur der APKs, kontrollierte ID-Übergabe, simulierte Android-Ereignisse und die Oberfläche. Ein Test auf Hardware muss noch Installation, Start, Rückkehr zur Bibliothek, Spielstand und Eingabe einschließlich beider Sticks und Trigger prüfen.

## Eigener Build

Die Standard-APK enthält den Java-Code für Einrichtung, Übergabe, Verknüpfungen und Dateikopien. Die Original-Installer gehören nicht ins Git-Repository. Für einen privaten Test die unten verlinkten Originaldateien als `gamenative.apk` und `winlator.apk` außerhalb des Projekts ablegen. Die Handheld-Variante benötigt nur `winlator.apk`. Im Projektordner wie beim normalen Android-Build das SDK konfigurieren und ausführen.

```sh
make ui
ZOCKO_PC_BUNDLE=/absoluter/pfad/installer ZOCKO_PC_MODE=handheld bash android/build.sh ./dist/ZOCKO-0.7.0-Handheld.apk
ZOCKO_PC_BUNDLE=/absoluter/pfad/installer ZOCKO_PC_MODE=full bash android/build.sh ./dist/ZOCKO-0.7.0-Komplett.apk
```

Der Build gleicht Dateigröße und SHA-256 mit den geprüften Release-Dateien ab. Der Android-Installer verifiziert diese Werte erneut und kontrolliert den Paketnamen. Er lädt nur die fest eingebauten Versionen der genannten Projekte. Bei geänderten Dateien bricht er ab. Eigene Programmargumente oder Download-URLs akzeptiert die Schnittstelle nicht.

| Projekt und zugehöriger Quellcode | Unverändertes Originalpaket | SHA-256 |
| --- | --- | --- |
| [GameNative 1.4.2](https://github.com/utkarshdalal/GameNative/tree/v1.4.2) | [gamenative-v1.4.2.apk](https://github.com/utkarshdalal/GameNative/releases/download/v1.4.2/gamenative-v1.4.2.apk) | `f23baa74239ece5ff8cc728655ea7ef4167950f679986287b426f88da6d959c8` |
| [Winlator 11.3](https://github.com/brunodev85/winlator/tree/v11.3.0) | [Winlator_11.3.apk](https://github.com/brunodev85/winlator/releases/download/v11.3.0/Winlator_11.3.apk) | `5593adf02d807874fed7a734bdc90b9bbbdd85aae1f4403c38369f17799630dc` |

Die Lizenzen der Drittanbieter gelten separat. Für eine öffentliche Verteilung eines Bundles sind die enthaltenen Komponenten, Lizenzhinweise und zugehörigen Quellstände gesondert zu prüfen. Die automatisierte Release-Vorbereitung dieses Projekts ist für die Standard-APK bestimmt.
