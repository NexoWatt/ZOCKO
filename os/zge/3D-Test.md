# 3D-Test und Messwerte · ZGE 0.3.0

## Kurzvergleich

Unter **System → Konsole → Videotreiber → 3D-Test** zuerst 720p und dann 1080p testen. Vorher alle Spiele beenden. Pro Grafikweg wechseln in drei Runden die Startpositionen von Werkstreiber, ZGE-Basis und ZGE mit Optimierungen. Jeder Messprozess rendert 24 Aufwärmbilder und anschließend 60 Messbilder. Die Auswahl für den Spielstart spielt dabei keine Rolle.

- Die Bildzeit P95 ist die Zeit, die mindestens 95 % der gemessenen Bilder einhalten. Angezeigt wird der Median der drei P95-Werte. Bei gleicher Szene und Auflösung ist ein kleinerer Wert besser.
- Δ P95 ist die prozentuale Änderung von ZGE mit Optimierungen gegenüber dem Werkstreiber. Minus steht für kürzere Bildzeiten. Für die isolierte Wirkung der Optimierungen die Spalten Basis und ZGE vergleichen. Der Werkstreiber kann aus einem anderen Mesa-Stand stammen.
- Die Render-FPS sind die Anzahl gemessener Bilder geteilt durch ihre gesamte Renderzeit. Synchronisation je Bild ist enthalten. Bildschirm, Controller-Latenz und Spiellogik werden dabei nicht gemessen.
- ARM und V3D sind gemessene Höchstwerte der Stichproben. Die Werte kommen über eine reine Leseabfrage beim Systemdienst, ersatzweise aus lokal verfügbaren Firmwarewerten bzw. devfreq für V3D. CPU-Soll ist die Angabe des Linux-Treibers. Ein Strich bedeutet, dass der Wert fehlt. Die Maxima können aus unterschiedlichen Zeitpunkten stammen.

## Grafikszenen und Lasttest

OpenGL ES zeichnet 480 bewegte Objekte mit 184.320 Dreiecken pro Bild. Zink wiederholt diese Szene über Vulkan. Der Vulkan-Test zeichnet 576 Würfel und wechselt zwischen 24 Deskriptorsätzen. Der Lasttest ergänzt eine zweite bewegte Ebene. Er verwendet 120 Messbilder je Durchgang und wiederholt vollständige Dreiergruppen für mindestens fünf Minuten. Bei fehlenden Schutzwerten, aktuellen Firmwarewarnungen, mindestens 75 °C oder weniger als 256 MiB verfügbarem RAM wird der Lasttest abgebrochen. Die Kontrollen sind Stichproben.

Die Messung prüft die Identität des Treibers, die Bildanzahl, den Renderer und die Prüfsumme des letzten Kontrollbildes. Softwaregrafik wird abgelehnt. Zink verwendet bevorzugt einen EGL-Kontext ohne Hilfsfläche. Bei passenden Startfehlern wird der komplette Grafikweg einheitlich ohne Kopper erneut versucht. Ein ungültiger Grafikweg liefert eine Diagnose und kann nicht gewinnen. Ein gleiches Kontrollbild schließt Bildfehler in anderen Szenen nicht aus.

## Automatik

**Automatisch pro Spiel** ist freiwillig. Die Automatik liest nur reguläre Kurztests desselben Builds und Startprofils. Bei nicht bestätigtem Profil gelten nur Messungen desselben Systemstarts. Für N64 und ASCHORBIT wird die 720p-Messung bevorzugt. Für Play! wird eine passende Zink-Messung benötigt. Bei unbekannter Grafik-API müssen die OpenGL-ES- und Vulkan-Ergebnisse übereinstimmen.

Für die Wahl der ZGE-Basis oder der optimierten Variante muss die P95-Bildzeit mindestens 3 % kürzer sein, in mindestens zwei von drei Runden besser ausfallen und die Render-FPS dürfen höchstens 3 % niedriger liegen. Bei uneindeutigen oder fehlenden Daten gilt der Werkstreiber. Ein abgebrochener automatischer Versuch sperrt weitere automatische Versuche für dieses Spiel und diesen Kern innerhalb der Treiberversion. Manuelle Auswahl bleibt möglich. Die Automatik misst synthetische Szenen und kann die schnellste Variante im konkreten Spiel nicht garantieren.

Der Bericht liegt im Zeitordner unter **~/.local/share/ZOCKO/GraphicsEngine/DriverTests/** als **bericht.json**. Bei gesetztem XDG_DATA_HOME ersetzt dieser Pfad den Teil ~/.local/share. Der Bericht enthält Einzelzeiten in Mikrosekunden, P50/P95/P99, Messwerte, Fehler und Treiberkennung. Bei abgebrochenen Messungen können Daten fehlen. Die Dateien bleiben auf dem Gerät.

[Spieltakt und Rückkehr zum Werkstakt](../README.md#grafik-und-takt-am-raspberry-pi-5)
