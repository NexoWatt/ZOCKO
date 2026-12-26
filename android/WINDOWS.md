# PC-Spiele in der Android-App

ZOCKO benötigt nur seine eigene APK. Es installiert ausschließlich bestätigte Updates des eigenen Pakets. Bereits vorhandene Apps bleiben unverändert.

## Windows lokal

1. Gehe zu **Apps → PC-Spiele → + EXE oder ZIP**. Wähle eine eigene vertrauenswürdige 32-Bit-EXE oder eine ZIP mit Setup und Spieldaten. Bei Bedarf kannst du im Android-Dateidialog deine SD-Karte auswählen. ZOCKO kopiert das Paket in seinen privaten Speicher.
2. Tippe auf den neuen Eintrag. Starte die portable EXE oder das Setup und installiere auf C. Mit **Windows-Desktop** kannst du die virtuelle Umgebung öffnen.
3. Beende das Programm und wähle **‹ ZOCKO**. Warte auf die Rückkehr zur Bibliothek. Beim nächsten Aufruf listet ZOCKO auch neu installierte Programme auf. **Titelbild setzen** speichert eine Aufnahme für genau dieses Paket.
4. Über **Spiel entfernen** löschst du nach Bestätigung Import, Installation, Titelbild und zugehörige Windows-Spielstände. Die Originaldatei bleibt am ursprünglichen Speicherort.

[Technik, Eingaben, Grenzen und Funktionstest](../windows/README.md) beschreiben den eingebetteten Win32-Player. GameNative und Winlator sind keine Bestandteile der APK. Für moderne Windows-Spiele kannst du Streaming verwenden.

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
