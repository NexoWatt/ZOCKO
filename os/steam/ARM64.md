# Steam auf dem Raspberry Pi 5

ZOCKO OS kann ab 0.12.0 den experimentellen ARM64-Client von Steam direkt auf dem Pi einrichten. Er läuft lokal und braucht zum Spielen keinen zweiten PC. Valve unterstützt ARM-Geräte derzeit nicht offiziell. Auch eine erfolgreiche Installation sagt nichts über die Bildrate oder Kompatibilität eines einzelnen Spiels aus.

## Einrichtung

1. Starte das **Pi-Abbild**, verbinde den Pi mit dem Internet und prüfe den freien Datenbereich. Die Einrichtung setzt mindestens **10 GiB frei** voraus. Für Spiele, Proton und Systemupdates brauchst du zusätzlich Platz. Unter **System → Speicherplatz → Speicher erweitern** kannst du ungenutzten Platz auf dem ZOCKO-Medium freigeben.
2. Öffne **System → Spiele → Steam für ARM64** und wähle **Steam herunterladen**. ZOCKO prüft den Kernel und lädt den Client sowie eine separate Debian-Laufzeit. Die Einrichtung verändert weder die Pi-Startdateien noch die Alpine-Paketverwaltung.
3. Wähle **Steam starten** und melde dich im Client an. ZOCKO fordert auf dem Pi 5 beim Start die TV-Oberfläche von Steam an. Lass den Client seine eigenen Updates und Laufzeiten laden.
4. Wähle zunächst ein leichtes Spiel aus deiner Bibliothek. Ein guter Ausgangspunkt für den Test sind 720p und niedrige Grafikdetails. Installiere das Spiel in der Standardbibliothek und wähle in ZOCKO **System → Spiele → Bibliothek neu laden**.

| Spiel | Was du auf dem Pi brauchst |
| --- | --- |
| Linux für ARM64 | Einen zum Pi passenden ARM64-Build des Spiels |
| Windows für x86 oder x64 | In Steam unter **Eigenschaften → Kompatibilität** eine für ARM64 angebotene Proton-Version wählen. Sie enthält eine eigene FEX-Übersetzung. Fehlt diese Auswahl, ist der Windows-Start darüber nicht verfügbar. |
| Linux für x86 oder x64 | Steam beenden, **System → Spiele → Steam für ARM64 → Details → FEX-Gastsystem laden** wählen und Steam erneut starten. Steam muss das passende FEX-Werkzeug für den Titel bereitstellen. |

Für eigene Programme steht im Steam-Fenster der Ordner `/home/zocko/ZOCKO/Downloads` zur Verfügung. Füge nur vertrauenswürdige Dateien als Steam-fremdes Spiel hinzu. Das Steam-Profil hat Schreibzugriff auf diesen Ordner. Ein Windows-Programm braucht auch hier ein passendes Proton für ARM64. ZOCKO führt heruntergeladene Programme nicht automatisch aus.

Die Übersetzung kostet Rechenleistung. Der Pi kann fehlende Vulkan-Funktionen, Arbeitsspeicher, Anti-Cheat-Unterstützung oder einen nicht kompatiblen Kopierschutz nicht durch eine Einstellung ersetzen. Konsolendiscs und Konsolenlizenzen werden dadurch nicht zu PC-Spielen.

## Steam am Fernseher

Über **Start → Steam** öffnest du die [Steam-Übersicht in ZOCKO](../README.md#steam-in-der-bibliothek). Dort findest du deine lokal installierten Spiele und unter **Einstellungen** auch die Controller-Hilfe. Zum Anmelden und zum Ändern der Steam-eigenen Einstellungen wählst du **Steam-Client öffnen**. Mit **Home** oder **PS** kehrst du zu ZOCKO zurück.

Für Anmeldung, Einstellungen und Downloads nutzt ZOCKO auf dem Pi 5 den [Big-Picture-Modus von Steam](https://help.steampowered.com/de/faqs/view/3725-76D3-3F31-FB63). Steam bestimmt die Größe der TV-Oberfläche anhand des Bildschirms und deiner eigenen Steam-Einstellungen. Falls du die Größe ändern möchtest, öffne in Big Picture **Einstellungen → Anzeige**. Einzelne Start-, Update- und Desktopfenster können weiterhin kleiner erscheinen.

Beim ersten Start sowie beim Öffnen einer Store- oder Installationsseite übergibt ZOCKO [Valves Startoption `-gamepadui`](https://store.steampowered.com/news/posts/?enddate=1669850713&feed=s) direkt an den ARM64-Client. Läuft Steam schon, fordert ZOCKO über die lokale Steam-Verbindung zuerst Big Picture und dann die gewünschte Seite an. Eine Installationsanfrage wird nach einem Steam-Update nicht automatisch wiederholt. Öffne sie bei Bedarf erneut.

Die Bildschirmeinstellungen von X11, deine Steam-Konfiguration und die Auflösung laufender Spiele bleiben unverändert. ZOCKO gibt keine zusätzlichen Skalierungsvariablen an Steam, FEX oder Proton weiter. Beim direkten Start eines installierten Spiels entfällt der zusätzliche Wechsel in die TV-Oberfläche.

## Free-to-Play

Unter **Store → Free-to-Play** lässt sich der lokale Steam-Client getrennt von der Webanmeldung öffnen. Auf einer Produktseite führt **In ZOCKO öffnen** zu den verfügbaren Wegen. Für [Asphalt Legends](https://store.steampowered.com/app/1815780/) bietet ZOCKO zusätzlich [Xbox Cloud](https://play.xbox.com/de-de/products/9NZQPT0MWTD0/asphalt-legends) an. Xbox prüft den Zugang separat. [Schritt für Schritt](../README.md#free-to-play)

## Wenn die Einrichtung stoppt

- **„Unexpected Transport Error (0x3008)“** betrifft die Verbindung von Steam zu seiner Oberfläche. Speichere laufende Spiele und beende Steam vollständig über **Exit Steam**. Nach dem Systemupdate starte Steam erneut über die ZOCKO-Startseite. Eine Neuinstallation ist für diese Korrektur nicht erforderlich. Falls die Meldung wieder erscheint, notiere den Fehlercode und den Zeitpunkt. Lösche keine Profil- oder Spieldaten.
- **„Ungültiger Eintrag im Steam-Archiv“** – Aktualisiere ZOCKO OS auf 0.12.9 oder neuer und wähle erneut **Steam herunterladen**. Die korrigierte Version erkennt die internen Bibliotheksverweise des ARM64-Pakets. Du musst dafür keine Ordner löschen.
- **Im Hintergrund laden** – Öffne **System → Spiele → Steam für ARM64** erneut. Bis zum Beenden der ZOCKO-Sitzung bleibt dort der letzte Fehler sichtbar. Ist ein weiterer Versuch möglich, wähle **Erneut herunterladen**. Nach erfolgreicher Einrichtung erscheint **Steam starten**.
- **FEX oder Proton fehlen** – Beides ist für die Anmeldung im Client optional. Die Zusatzfunktionen findest du unter **Details**.

- **Seitengröße** – Der Steam-Client benötigt derzeit einen Kernel mit 4 KiB großen Speicherseiten. Bei 16 oder 64 KiB bleibt die Installation gesperrt. ZOCKO schreibt keinen anderen Kernel auf das Medium.
- **Unvollständige Installation** – Ein belegter Steam-Ordner wird nicht überschrieben. Sichere vorhandene Bibliotheken und Spielstände vor manuellen Änderungen.
- **Prüfsumme oder Download** – Starte die Einrichtung erneut. Bei dauerhaft fehlenden Herstellerdateien oder einer geänderten Version ist ein aktualisierter Paketstand in ZOCKO erforderlich. ZOCKO akzeptiert keine ungeprüfte Ersatzdatei.
- **FEX erkannt** bezieht sich auf das entpackte x86-Linux-Gastsystem. **Proton erkannt** bezieht sich auf ein lokal gefundenes ARM64-Kompatibilitätswerkzeug. Keines davon bestätigt einen erfolgreich gestarteten Titel.

## Technische Hinweise und Prüfstand

Steam und `steamwebhelper` kommunizieren lokal. [Valve beschreibt die Fehlerfamilie 0x3000](https://github.com/ValveSoftware/steam-for-linux/issues/11921) und [die Prüfung der Verbindungsenden mit lsof](https://github.com/ValveSoftware/steam-for-linux/issues/11822). Der Pi-Systembau liefert ein eigenes ARM64-`lsof` mit passendem Lader und Bibliotheken unter `/opt/zocko-steam-ipc`. Der Starter bindet dieses Verzeichnis nur für den Client schreibgeschützt ein. Der Suchpfad stellt das Werkzeug auch bereits eingerichteten Profilen zur Verfügung. Die Debian-Laufzeit im Benutzerverzeichnis bleibt unverändert. Ein eigener Thread startet und überwacht Bubblewrap bis zum Ende der Sitzung, damit der Abschluss der Startanfrage Steam nicht mit beendet.

Im ARM64-Test mit zwei lokalen Prozessen zeigte das Werkzeug beide Enden einer Loopback-Verbindung. Der Lebensdauertest mit Bubblewrap und einem Testprozess prüfte die Rückkehr aus der Startanfrage. Beide Tests ersetzen keinen vollständigen Steam-Start auf dem Pi.

Der Systembau erzeugt mit `arm_index.py` aus dem bereits durch `os/retro-runtime/build.py` authentifizierten Debian-Trixie-Index eine Liste von Paketpfaden, Größen und SHA-256-Prüfsummen. Der Installer entpackt die Dateien als Konsolenbenutzer ohne Debian-Installationsskripte. Die Laufzeit liegt unter `~/.local/share/zocko/steam-arm64`. Wie beim [Armbian-Verfahren](https://docs.armbian.com/software/steam/) wird innerhalb dieser Laufzeit der ältere Bibliotheksname `libvpx.so.6` auf `libvpx.so.9` abgebildet. Das garantiert keine vollständige ABI-Kompatibilität.

Der Installer prüft bis zu vier Debian-Pakete gleichzeitig. Bleibt ein Download hängen, zeigt er den Paketnamen und die Wartezeit. Schlägt die Prüfung fehl, stoppt der laufende Auftrag. Die Einrichtung ersetzt keine vorhandene Spielebibliothek.

Der [Valve-Betakanal](https://client-update.fastly.steamstatic.com/steam_client_publicbeta_linuxarm64) liefert Dateiname und SHA-256 des ARM64-Clients. Die Vertrauensbasis für dieses Manifest ist HTTPS. Der Client liegt in `~/.local/share/Steam`. ZOCKO prüft vor der Freigabe den ELF-Typ und lässt den Debian-Lader die Abhängigkeiten des Startprogramms und der enthaltenen `steamclient.so` auflösen. Bubblewrap bindet für den Start die Laufzeit schreibgeschützt ein und stellt ein separates Benutzerprofil bereit. Der Client nutzt X11, Grafik, Eingabegeräte, Audio und Netzwerk. Diese Integration ist keine Sicherheitsgrenze für fremde Spiele.

Das optionale [Arch-Gastsystem von FEX](https://rootfs.fex-emu.gg/ArchLinux/2026-08-11/ArchLinux.sqsh) wird nach Abgleich der fest hinterlegten SHA-256 mit `unsquashfs` ohne Netzwerkzugriff entpackt. Die Prüfsumme ist auch bei [Armada](https://github.com/armada-os/armada/blob/eb9ebc32c7b2f2153536c11618650495e490cb9c/packages/fex-rootfs-archlinux/fex-emu-rootfs-archlinux.spec) und [Retroforge](https://github.com/retroforge-linux/os-build/blob/0e0665cf30be4bbd0fbf71d7e07317ae8375ef07/packages/mesa-x86/guest.pin) dokumentiert. Das Gastsystem liegt in `~/.local/share/fex-emu/RootFS/ArchLinux` und wird nur für Steam unter `/usr/share/guestos/fex-mesa` eingebunden. Die Debian-Laufzeit und das FEX-Gastsystem bleiben im Benutzerprofil erhalten. Sie werden bei einem ZOCKO-Update nicht automatisch ersetzt.

Die [Rückmeldung von Valve zum ARM64-Client](https://github.com/ValveSoftware/steam-for-linux/issues/13745) beschreibt die Einschränkungen bei der Seitengröße. Die Entpackprüfung vom 28.12.2026 mit dem per SHA-256 geprüften Valve-Paket `bins_linuxarm64_linuxarm64.zip.3516b3a6f07100d33e43bb20bc8af85231184210` umfasste 50 reguläre Dateien, zwei Ordner und drei Bibliotheksverweise. Nur die bekannten Namen von libcurl und libnghttp2 dürfen auf passende Versionsdateien desselben Archivordners zeigen. Die Verweise entstehen als zusätzliche Dateinamen erst nach dem Entpacken. ZOCKO verteilt das Valve-Archiv nicht mit.

In einer virtuellen ARM64-Umgebung mit Raspberry-Pi-Kernel konnte der Debian-Lader die Abhängigkeiten von `steam` und `steamclient.so` mit der erweiterten Paketliste auflösen. Das bisherige Paketset enthielt weder die benötigte PipeWire-Bibliothek noch libnm. Der Test hat den Steam-Client nicht ausgeführt.

Die Offline-Tests laufen mit `python3 -B os/steam/test_arm_steam.py` und verwenden lokale Testpakete. Ein vollständiger Download, eine Anmeldung, die Grafikbeschleunigung und ein echter Spielstart mit FEX oder Proton auf einem physischen Pi 5 stehen noch aus.
