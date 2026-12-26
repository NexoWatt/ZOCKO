# PC-Spiele in der Android-App

Ab 0.8.0 installiert ZOCKO ausschließlich bestätigte Updates für das eigene Paket. Es gibt eine APK. Die bisherigen Installer und Verknüpfungen zu GameNative und Winlator entfallen. Bereits installierte Apps bleiben unverändert. Diese Version hat keine integrierte Wine-Laufzeit. Eine Windows-EXE lässt sich unter Android deshalb nicht lokal ausführen.

## Eigener PC

1. Richte auf dem Spiele-PC einen browserfähigen Streaming-Dienst ein, beispielsweise [Moonlight Web Stream](https://github.com/MrCreativ3001/moonlight-web-stream) mit Sunshine. Sunshine allein stellt die benötigte Browseroberfläche nicht bereit.
2. Nutze einen vertrauenswürdigen HTTPS-Server mit gültigem Zertifikat und geschütztem Zugang. Verwende das Heimnetz oder eine geschützte Verbindung. Eine ungeschützte Internetfreigabe ist nicht notwendig.
3. Trage unter **Remote → Eigener Gaming-PC** den HTTPS-Ursprung ein. Zulässig sind der Rechnername und optional der Port, etwa `https://pc.example.org:8443`. Zugangsdaten, Pfade und weitere URL-Parameter gehören nicht in dieses Feld.
4. Wähle **Speichern → Verbinden**. ZOCKO speichert nur den Ursprung als Serverkonfiguration. Der Server stellt Anmeldung, Spielauswahl, Eingabe und Video bereit. Weiterleitungen im Hauptfenster zu anderen Ursprüngen sind für diesen Modus gesperrt. Externe Anmeldeseiten können dadurch ausfallen.
5. Mit **Vollbild** blendest du die Leiste aus. Android-Zurück bringt sie wieder zum Vorschein. **‹ ZOCKO** beendet die Ansicht. **Entfernen** löscht die gespeicherte Serveradresse. Melde dich separat beim Dienst ab.

## Cloud und Xbox

Die Kacheln öffnen die Anbieter in einer weiteren Webansicht innerhalb von ZOCKO. Die Webansicht hat keine ZOCKO-JavaScript-Schnittstelle. Sie darf keine anderen Apps installieren, APK-Dateien herunterladen oder Links per Android-Intent weiterreichen. Prüfe vor dem Anmelden die angezeigte Domain. Cookies und Sitzungsdaten können erhalten bleiben.

Die Anbieter bestimmen, ob sie Android WebView, Anmeldung, Konten, Controller und die Videowiedergabe zulassen. Dienste, die eine native App, Pop-up-Anmeldung, besondere DRM-Funktionen oder einen externen Browser erfordern, können ausfallen. Ein Webzugang belegt keine erfolgreiche Spielesitzung. Ein direkter PS4/PS5-Client fehlt in der Android-App.

Die Update-Berechtigung bleibt für ZOCKO erhalten. Der Updater prüft Paketnamen, Version, Signatur und Prüfsumme. Siehe [Updates](UPDATES.md).
