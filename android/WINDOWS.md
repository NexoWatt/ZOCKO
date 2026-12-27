# PC-Spiele in der Android-App

ZOCKO benötigt nur seine eigene APK. Es installiert ausschließlich bestätigte Updates des eigenen Pakets. Bereits vorhandene Apps bleiben unverändert.

## Windows lokal

1. Gehe zu **Apps → PC-Spiele → + EXE oder ZIP**. Wähle eine eigene vertrauenswürdige EXE oder eine ZIP mit Setup und allen Spieldaten. Unterstützt sind PE32 für x86 und PE32+ für AMD64. Android-Programme und Konsolen-EXE-Dateien gehören nicht hierher.
2. **Datei auswählen** erkennt den Modus beim Import. Bei einem kleinen x86-Installer, der selbst später x64-Programme installiert, kannst du **Box64 verwenden** auswählen. Ein x64-Programm, ein gemischtes Paket oder mehr als 256 MiB entpackte Daten wählen den nativen Modus. Er benötigt ARM64, Android 12 oder neuer und 4-KiB-Speicherseiten. Kleine 32-Bit-Pakete laufen im bisherigen Boxedwine-Modus.
3. Der Import kopiert deine Dateien in den privaten Speicher der App. Die Obergrenzen sind 256 GiB entpackt, 100.000 Einträge und 256 erkannte Programme je Paket. Plane neben den Spieldaten Platz für die Installation auf C und mindestens 1,75 GiB Reserve für Box64 ein. Das sind Importgrenzen. Die Leistung ist vom Gerät und Spiel abhängig.
4. Öffne den Eintrag und starte das Setup oder die portable EXE. Der x64-Modus legt die importierten Dateien auf D ab. Installiere auf C. Beende das Spiel, speichere und kehre über **‹ ZOCKO** zurück. ZOCKO sucht auf dem virtuellen Laufwerk C nach neuen EXE-Dateien. Nutze bei Bedarf **Laufwerk C neu einlesen**.
5. Über **Spiel entfernen** löschst du nach Bestätigung Import, Installation, Titelbild und zugehörige Windows-Spielstände. Die Originaldatei bleibt am ursprünglichen Speicherort.

Der [Win64-Modus](../windows64/README.md) enthält Box64, Proton Wine und X11-Komponenten von Winlator. Er nutzt die Android-Berechtigungen von ZOCKO und ist kein sicherer Ausführungsort für fremde Programme. Es gibt keine Garantie für DirectX-Spiele, DRM, Anti-Cheat oder Online-Installer. Erst auf einem echten Handheld lässt sich testen, welche Spiele starten und wie flüssig sie laufen. [Win32-Modus](../windows/README.md)

Für einen freiwilligen Funktionstest kannst du die eigene Datei `ZOCKO-Win64-Test.zip` importieren, **Setup64.exe** starten und nach der Rückkehr zur Bibliothek **Spielen · Test64.exe** auf C wählen. Die Quellen und das Build-Skript sind unter `windows64/tests/` enthalten.

## Webbrowser und Rückkehr

Unter **Apps → Webbrowser** öffnest du eine HTTPS-Seite. **Zurück zu ZOCKO**, **Android-Zurück**, **B**, **Esc**, **F10** oder **L1 + R1 + Start** schließen den Browser. Die Pfeiltasten in der Leiste sowie **L1** und **R1** wechseln zwischen besuchten Seiten. **X** lädt die Seite neu. **Y** öffnet die Adresszeile.

Bestätige einen öffentlichen Download und wähle eine neue Datei im Android-Dateidialog. Verknüpfte Spieleordner werden nach der Rückkehr erneut eingelesen. Im lokalen Win32-Spiel bleibt die Rückkehrschaltfläche neben den verschiebbaren Tasten sichtbar. Beende und speichere das Spiel vor der Rückkehr.

## Eigener PC

1. Richte auf dem Spiele-PC einen browserfähigen Streaming-Dienst ein, beispielsweise [Moonlight Web Stream](https://github.com/MrCreativ3001/moonlight-web-stream) mit Sunshine. Sunshine allein stellt die benötigte Browseroberfläche nicht bereit.
2. Nutze einen vertrauenswürdigen HTTPS-Server mit gültigem Zertifikat und geschütztem Zugang. Verwende das Heimnetz oder eine geschützte Verbindung. Eine ungeschützte Internetfreigabe ist nicht notwendig.
3. Trage unter **Remote → Eigener Gaming-PC** den HTTPS-Ursprung ein. Zulässig sind der Rechnername und optional der Port, etwa `https://pc.example.org:8443`. Zugangsdaten, Pfade und weitere URL-Parameter gehören nicht in dieses Feld.
4. Wähle **Speichern → Verbinden**. ZOCKO speichert nur den Ursprung als Serverkonfiguration. Der Server stellt Anmeldung, Spielauswahl, Eingabe und Video bereit. Weiterleitungen im Hauptfenster zu anderen Ursprüngen sind für diesen Modus gesperrt. Externe Anmeldeseiten können dadurch ausfallen.
5. **Zurück zu ZOCKO** beendet die Ansicht. Die Pfeile blättern durch die besuchten Seiten. **Entfernen** löscht die gespeicherte Serveradresse. Melde dich separat beim Dienst ab.

## Cloud und Xbox

Mit **Zurück zu ZOCKO**, **Android-Zurück**, **L1 + R1 + Start** oder **F10** kehrst du direkt ins Menü zurück. Die Leiste bleibt auch bei Videos sichtbar. Wenn ein Anbieter die Wiedergabe im Vollbild voraussetzt, kann die Wiedergabe ausfallen. Die B-Taste bleibt für das gestreamte Spiel verfügbar. Die Kacheln öffnen die Anbieter in einer weiteren Webansicht innerhalb von ZOCKO. Die Webansicht hat keine ZOCKO-JavaScript-Schnittstelle. Sie darf keine anderen Apps installieren, APK-Dateien herunterladen oder Links per Android-Intent weiterreichen. Prüfe vor dem Anmelden die angezeigte Domain. Cookies und Sitzungsdaten können erhalten bleiben.

Die Anbieter bestimmen, ob sie Android WebView, Anmeldung, Konten, Controller und die Videowiedergabe zulassen. Dienste, die eine native App, Pop-up-Anmeldung, besondere DRM-Funktionen oder einen externen Browser erfordern, können ausfallen. Ein Webzugang belegt keine erfolgreiche Spielesitzung. Ein direkter PS4/PS5-Client fehlt in der Android-App.

Die Update-Berechtigung bleibt für ZOCKO erhalten. Der Updater prüft Paketnamen, Version, Signatur und Prüfsumme. Siehe [Updates](UPDATES.md).
