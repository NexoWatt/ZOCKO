# PortMaster in GALAXIO OS

Unter **Lokal spielen → PortMaster** öffnest du die Liste für dein Gerät. Mit **Suchen** findest du Spiele nach Titel oder Genre. Verwende die Tasten auf dem Bildschirm oder eine Tastatur. Die Suche läuft auf dem Gerät.

Der Katalog entspricht dem [PortMaster-Stand vom 19. Dezember 2026](https://github.com/PortsMaster/PortMaster-New/releases/tag/2026-12-19_2234). Falls das Systemabbild die Liste beim Bau nicht laden konnte, siehst du zunächst die lokale Auswahl. Mit **Gesamtkatalog laden** ergänzt du die Liste über das Internet. Die geprüfte Liste bleibt nach dem Neustart verfügbar.

## Was lässt sich spielen?

- **Mit GALAXIO-Startweg** zeigt Titel, für die GALAXIO eine Installationsmethode auf dem Gerät kennt. Öffne den Titel und wähle **Installation prüfen**. Vor dem Download siehst du den benötigten freien Speicher.
- **Installiert** zeigt bereits eingerichtete Titel. Spielstände liegen im Benutzerprofil.
- **Spieldaten enthalten** und **Eigene Daten nötig** beziehen sich auf das PortMaster-Paket. Manche Ports benötigen Dateien aus dem Originalspiel.
- **CPU bei PortMaster gelistet** zeigt die Prozessorangaben des Projekts. Die tatsächliche Leistung hängt unter anderem von Grafiktreiber, Arbeitsspeicher und Auflösung ab.

Über **LÖVE** lassen sich 25 ausgewählte PortMaster-Pakete einrichten. GALAXIO nutzt die Spieldaten mit seiner passenden Linux-Laufzeit. Manche Spiele benötigen eine Tastatur oder Maus, weil die Controller-Skripte des Ports nicht ausgeführt werden. Die angegebenen Prozessoren des Originalports können von der in GALAXIO verwendeten Laufzeit abweichen.

Für SuperTux, SuperTuxKart, OpenTTD, Pingus, The Battle for Wesnoth und Luanti bietet GALAXIO Linux-Pakete an. Bei Luanti kannst du Mineclonia nach dem ersten Start unter **Inhalte** laden. Die Größe des Originalarchivs und der benötigte freie Speicher für die Linux-Installation unterscheiden sich.

## Technische Prüfung

Das System überprüft Größe und SHA-256 des offiziellen Katalogs und jeder freigegebenen PortMaster-ZIP-Datei. Der Katalog selbst legt keine ausführbaren Befehle fest. Die Installation verwendet signierte Pakete von Alpine Linux und festgelegte Spielpfade. Sie läuft als normaler Benutzer auf der Datenpartition.

Die Versionsbindung, die Filter und die Suchfunktion stehen in `ports.py`. Die Startparameter und Prüfsummen stehen in `native_games.py`. Bei einem neuen Katalogstand müssen die Release-Angaben, Prüfsummen und Startpfade erneut geprüft werden. Der Systembau prüft die Verfügbarkeit der Abhängigkeiten über die signierten Paketlisten für ARM64 und x86-64.
