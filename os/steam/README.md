# Steam und Proton auf ZOCKO OS für PC

Das PC-Abbild für x86-64 enthält die Einrichtung für Steam, die erforderlichen Flatpak-Werkzeuge und Geräteeinstellungen für das Steam Deck. Steam selbst wird nach Bestätigung aus dem Community-Paket auf [Flathub](https://flathub.org/apps/com.valvesoftware.Steam) geladen. Proton und die Spiele stellt Steam bereit. Dafür brauchst du Internet, ein Steam-Konto und bei kostenpflichtigen Spielen eine Lizenz. Für den Raspberry Pi gibt es die separate [experimentelle ARM64-Einrichtung](ARM64.md).

## Auf dem Steam Deck testen

Bereits eingerichtet? Unter **Start → Steam** kannst du [installierte Spiele direkt in ZOCKO auswählen](../README.md#steam-in-der-bibliothek). **Steam-Client öffnen** wechselt zu Big Picture.

1. Schreibe das **PC-Abbild** auf einen eigenen USB-Datenträger. Alle Daten darauf werden überschrieben. Verwende für Steam möglichst eine schnelle externe SSD mit ausreichend Platz für deine Spiele. Lass die interne SSD mit SteamOS unverändert. Schließe nur ein ZOCKO-Startmedium an.
2. Schalte das Steam Deck aus. Halte die Leiser-Taste gedrückt und drücke die Einschalttaste. Wähle im Bootmenü den USB-Datenträger.
3. Verbinde das WLAN unter **System → Netzwerk**. Öffne **System → Speicherplatz → Speicher erweitern**, um ungenutzten Platz am Ende des ZOCKO-Datenträgers der Datenpartition zuzuweisen. Die Einrichtung prüft auf mindestens 10 GiB freien Platz. Plane zusätzlich Platz für Spiele und Systemupdates ein.
4. Öffne **System → Steam und Proton → Steam installieren**. Bestätige den Download. Wenn du das Fenster ausblendest, siehst du den Status beim erneuten Öffnen.
5. Wähle **Steam starten** und melde dich im Steam-Client an. Für die Ersteinrichtung kann eine USB-Tastatur hilfreich sein. Öffne danach die Spielebibliothek in Steam. Die Spielstände, die du auf diesem ZOCKO-Medium erzeugst, liegen im eigenen Benutzerprofil. Ob Steam Cloud weitere Spielstände synchronisiert, hängt vom Titel ab.
6. Windows-Spiele nutzen die von Steam gewählte Kompatibilitätsversion. Bei Bedarf öffnet **Proton Experimental** eine Installationsanfrage in Steam. Bestätige den Download dort. Unter **Eigenschaften → Kompatibilität** des jeweiligen Spiels kannst du die Version auswählen. Die Anzeige „Proton erkannt“ bestätigt eine installierte Proton-Version. Sie sagt nichts darüber aus, ob ein bestimmtes Spiel startet. Grafik, Kopierschutz, zusätzliche Launcher und Anti-Cheat können die Kompatibilität einschränken.
7. Kehre mit **Super + Z** oder bei unterstützten Controllern mit **L1 + R1 + Start** zu ZOCKO zurück. Unter **System → Bibliothek neu laden** werden installierte Spiele neu eingelesen. Beende Steam und alle Spiele vor dem Ausschalten oder dem Aktualisieren des Steam-Pakets.

**System → Steam und Proton → Steam-Paket aktualisieren** aktualisiert das Flatpak. Der Steam-Client verwaltet seine eigenen Downloads einschließlich Proton und Spielen. Die ZOCKO-Softwareaktualisierung ist für das Betriebssystem zuständig.

## Umfang und Prüfstand

- ZOCKO erkennt die DMI-Kennungen Jupiter und Galileo, korrigiert bei Bedarf die Hochformatausrichtung des internen Bildschirms und ordnet die interne Touch-Eingabe zu. Die Lautstärketasten steuern PulseAudio. Die Akkuanzeige nutzt den vom Kernel gemeldeten Ladezustand.
- Steam Input erhält über Gerätezugriffsregeln Zugriff auf Valve-Controller und die virtuelle Eingabe. Das System startet Steam im Big-Picture-Modus. Spiele aus der erkannten Bibliothek lassen sich über ihre geprüften Steam-Kennungen starten.
- Der Installationsdienst läuft als Konsolenbenutzer und akzeptiert feste Aktionen. Das Paket wird im Benutzerprofil installiert. Die Datei [flathub.flatpakrepo](https://dl.flathub.org/repo/flathub.flatpakrepo) enthält die öffentliche Quelle mit dem Flathub-Signaturschlüssel. Bei einem Wechsel des Schlüssels muss die Quelle vor dem nächsten Build geprüft werden. Der bei der Erstellung gelesene Fingerabdruck lautet `6E5C 05D9 79C7 6DAF 93C0 8135 4184 DD4D 907A 7CAE`.
- Die automatisierten Tests prüfen die Steuerung, die Menüaktionen, die Erkennung anhand lokaler Testdateien und die Startbefehle mit simuliertem Steam-Client. Tests am physischen Steam Deck, die vollständige Installation von Flathub, Anmeldung, ein echter Proton-Spielstart und der Ruhezustand stehen noch aus.

## Tests aus dem Projektordner

```sh
make ui
python3 -B os/steam/check.py
python3 -B os/steam/check.py --chromium /usr/bin/chromium
```

Der Browserlauf benötigt Playwright und eine lokale Chromium-Installation. Er lädt keine Spiele und führt keine echte Paketinstallation aus.
