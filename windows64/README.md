# Win64 in ZOCKO für Android

Die Android-APK enthält einen experimentellen Win64-Modus. Er kombiniert Box64 Bionic 0.4.2 mit Proton Wine 11.0-3, den eingebetteten Winlator-Komponenten für X11, Grafik, Eingabe und Ton sowie einem privaten Windows-Verzeichnis pro Import. Eine weitere Android-App wird nicht installiert.

## Gerät und Grenzen

- Android 12 oder neuer, 64-Bit-ARM-Prozess und Speicherseiten von 4 KiB. 16-KiB-Geräte unterstützt der ausgewählte Box64-Build nicht.
- Zusätzlich zu den Spiel- und Installationsdateien belegt die entpackte Laufzeit einmalig etwa 345 MiB und jedes neue Windows-Verzeichnis bis zu 410 MiB. Plane Platz für das Spiel, dessen entpackte Installation und Spielstände ein.
- Win64 unterstützt PE32+ für AMD64. Die Laufzeit bringt auch i386-Bibliotheken für WoW64 mit. Ob eine bestimmte EXE startet, hängt von den benötigten Windows-Funktionen und dem Gerät ab.
- Die Spielfläche hat 960 × 540 Pixel. Winlator zeigt X11-Fenster über OpenGL ES 3 an. Ein eigener Vulkan-Treiber, DXVK und ein Dienst für Steam-Anmeldungen sind nicht enthalten. 3D-Spiele, DRM, .NET und Anti-Cheat sind nicht zugesichert.
- Nur vertrauenswürdige eigene Programme verwenden. Der Prozess läuft mit den Android-Berechtigungen von ZOCKO und kann auf das Netzwerk zugreifen. Das eigene Windows-Verzeichnis isoliert Einstellungen und verhindert versehentliche Laufwerksfreigaben. Es ist keine Sicherheitsgrenze für unbekannte EXE-Dateien.

## Bedienung

Das importierte Paket liegt auf D. Installiere auf C und kehre über **‹ ZOCKO** zur Bibliothek zurück. Speichere vorher im Spiel. Der Button **Cover** speichert auf Wunsch ein Bild der aktiven Spielfläche in der lokalen Bibliothek. Der Button **Rechtsklick** gilt für die nächste Berührung. Tastatur und Controller lassen sich für die Navigation verwenden.

## Build und Test

Der Android-Build ruft das Skript automatisch auf. Für einen separaten Lauf benötigst du Python 3, zstd und Android NDK r27d. Für den ersten Build werden die Dateien aus den festgelegten Quellen geladen. Weitere Builds können mit einem vollständigen Cache offline erfolgen. Jedes verwendete externe Artefakt wird vor der Verarbeitung mit SHA-256 geprüft.

```sh
export ANDROID_NDK_HOME=/pfad/zum/android-ndk-r27d
python3 -B windows64/prepare.py build/win64
python3 -B windows64/tests/check_assets.py build/win64
```

Der Test prüft die Architektur der mitgelieferten CPU-Laufzeit, der Wine-Module und der System-DLLs sowie die Ausschlussliste. Für den Test auf einem Android-Gerät erzeugt `windows64/tests/pack.py` ein eigenes kleines Testpaket. Starte zuerst Setup64.exe, kehre zu ZOCKO zurück und öffne dann Test64.exe aus dem installierten Verzeichnis auf C. Nur der Gerätetest bestätigt, dass Eingabe, Grafik und das Starten der Unterprozesse zusammen funktionieren.

## Quelltexte

Die verwendeten Versionen und Bezugsquellen stehen in SOURCES.txt. Die Umwandlungen der Winlator-Quellen stehen in server.py. Bei einer öffentlichen Binärveröffentlichung müssen auch die vollständigen korrespondierenden Quellen und Lizenztexte der Bibliotheken aus dem Bionic-Dateisystem geprüft und bereitgestellt werden. Die Links ersetzen kein entsprechendes Quellarchiv.
