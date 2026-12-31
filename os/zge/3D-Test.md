# 3D-Test und Messwerte · ZGE 0.4.1

Im Menü misst der 3D-Test die Renderzeit der Testszene ohne die EGL-Bildausgabe der Spiele. Die [Leistungsanzeige im Spiel](egl/README.md#bildabstände-im-spiel) misst die Zeit zwischen erfolgreichen Bildübergaben. Ein direkter Vergleich dieser beiden P95-Werte wäre irreführend.

## Kurzvergleich

Beende alle Spiele und wähle **System → Konsole → Videotreiber → 3D-Test → 1080p testen**. Diese Messung dient der Automatik als Referenz. Den 720p-Vergleich kannst du zusätzlich ausführen. Die Szenen werden im Hintergrund gerendert. Das Menü zeigt die aktuelle Runde, den Grafikweg und die Treibervariante an.

In drei Runden wechseln Werkstreiber, ZGE-Basis und ZGE mit Optimierungen ihre Startpositionen. Jeder Messprozess rendert 24 Aufwärmbilder und anschließend 60 Messbilder. Die Treiberauswahl für den Spielstart spielt dabei keine Rolle. Antwortet eine einzelne Probe im Kurztest nach 30 Sekunden nicht, überspringt ZOCKO diesen Grafikweg und prüft die übrigen. Ein Teilergebnis wie **2/3 Grafikwege** bedeutet, dass nur zwei Wege vergleichbare Bildzeiten geliefert haben.

- Die Bildzeit P95 ist die Zeit, die mindestens 95 % der gemessenen Bilder einhalten. Angezeigt wird der Median der drei P95-Werte. Bei gleicher Szene und Auflösung ist ein kleinerer Wert besser.
- Für den Vergleich im selben Taktprofil zeigt das Menü an, wie viel kürzer oder länger die optimierte ZGE pro Bild braucht als der Werkstreiber. Bei 7 ms gegenüber 10 ms steht dort „30 % kürzer“. Im Rohbericht entspricht das −30 % bei Δ P95. Der Wert sagt nichts darüber aus, wie viel das Übertakten allein bringt. Grün bedeutet kürzer, Orange länger. Bei gleicher Bildzeit bleibt die Anzeige neutral. Für die isolierte Wirkung der Optimierungen die Spalten Basis und ZGE vergleichen. Der Werkstreiber kann aus einem anderen Mesa-Stand stammen.
- Die Render-FPS sind die Anzahl gemessener Bilder geteilt durch ihre gesamte Renderzeit. Synchronisation je Bild ist enthalten. Bildschirm, Controller-Latenz und Spiellogik werden dabei nicht gemessen.
- ARM und V3D sind gemessene Höchstwerte der Stichproben. Die Werte kommen über eine reine Leseabfrage beim Systemdienst, ersatzweise aus lokal verfügbaren Firmwarewerten bzw. devfreq für V3D. CPU-Soll ist die Angabe des Linux-Treibers. Bei fehlenden Taktwerten steht dort „nicht lesbar“. Die Maxima können aus unterschiedlichen Zeitpunkten stammen.

## Ohne Neustart testen

**1080p testen** und **720p optional** beginnen die Messung direkt im aktuellen Taktprofil. Ist der Spieltakt bereits aktiv, bleibt er nach der Messung erhalten.

**Spieltakt …** öffnet eine eigene Auswahl. Nur der bestätigte Sonderstart aus dem Werkstakt bei der Einstellung „Ab erstem Spiel“ benötigt zwei Neustarts. Auf den ersten folgt die Messung und auf den zweiten die Rückkehr zum Werkstakt. Die Konsole übernimmt die Ergebnistabelle einmalig in den normalen Start. Sie bleibt im 3D-Test bis zur nächsten Messung in dieser Sitzung abrufbar. Die Anzeige selbst startet weder einen weiteren Test noch einen Neustart.

## Grafikszenen und Lasttest

OpenGL ES zeichnet 480 bewegte Objekte mit 184.320 Dreiecken pro Bild. Zink wiederholt diese Szene über Vulkan. Der Vulkan-Test zeichnet 576 Würfel und wechselt zwischen 24 Deskriptorsätzen. Der Lasttest ergänzt eine zweite bewegte Ebene. Er verwendet 120 Messbilder je Durchgang und wiederholt vollständige Dreiergruppen für mindestens fünf Minuten.

ZOCKO prüft Temperatur, Drosselungsstatus und verfügbaren Arbeitsspeicher stichprobenartig. Fehlt ein Wert, nennt die Anzeige den betroffenen Messwert. Der Lasttest stoppt in diesem Fall. Eine fehlende Messung bedeutet für sich genommen weder Überhitzung noch Speichermangel. Bei aktuellen Firmwarewarnungen, mindestens 75 °C oder weniger als 256 MiB verfügbarem RAM stoppen beide Tests. Bei einer Warnung zuerst die Ursache beheben und mit Werkstakt testen.

ZOCKO fragt die Messwerte über eine separate Verbindung zum Systemdienst ab. Liefert die direkte Firmwareabfrage keinen Drosselungsstatus, versucht der Dienst zusätzlich den festen [Statusbefehl get_throttled](https://www.raspberrypi.com/documentation/computers/os.html#vcgencmd). Fehlt der Wert weiterhin, unterscheidet die Meldung zwischen einer fehlenden Antwort des Dienstes und einem fehlenden Firmwarewert. Diese Ersatzabfrage dient nur der Messung und kann keine Übertaktung freigeben.

Die Messung prüft die Identität des Treibers, die Bildanzahl, den Renderer und die Prüfsumme des letzten Kontrollbildes. Softwaregrafik wird abgelehnt. Zink verwendet bevorzugt einen EGL-Kontext ohne Hilfsfläche. Bei passenden Startfehlern wird der komplette Grafikweg einheitlich ohne Kopper erneut versucht. Scheitert die EGL-Initialisierung erneut, darf der lokale X11-Bildschirm der Konsole als weiterer Versuch dienen. Jeder Ersatzversuch beginnt mit einem getrennten Shader-Cache für alle drei Varianten. Nur der reguläre Zink-Weg kann für Play! automatisch ausgewählt werden. Bei einem Fehler zeigt ZOCKO den betroffenen Weg, die Treibervariante und, sofern verfügbar, den EGL-Schritt und den Fehlercode. Ein ungültiger Grafikweg kann nicht gewinnen. Ein gleiches Kontrollbild schließt Bildfehler in anderen Szenen nicht aus.

## Automatik

**Automatisch pro Spiel** ist freiwillig. Die Automatik liest nur reguläre Kurztests desselben Builds und Startprofils. Bei nicht bestätigtem Profil gelten nur Messungen desselben Systemstarts. Die Automatik verwendet die 1080p-Referenz. Spiele mit 720p-Profil wie N64 und ASCHORBIT bevorzugen eine zusätzlich gemessene 720p-Reihe, sonst gilt auch dort 1080p. Für Play! wird eine passende Zink-Messung benötigt. Bei unbekannter Grafik-API müssen die OpenGL-ES- und Vulkan-Ergebnisse übereinstimmen.

Für die Wahl der ZGE-Basis oder der optimierten Variante muss die P95-Bildzeit mindestens 3 % kürzer sein, in mindestens zwei von drei Runden besser ausfallen und die Render-FPS dürfen höchstens 3 % niedriger liegen. Bei uneindeutigen oder fehlenden Daten gilt der Werkstreiber. Ein abgebrochener automatischer Versuch sperrt weitere automatische Versuche für dieses Spiel und diesen Kern innerhalb der Treiberversion. Manuelle Auswahl bleibt möglich. Die Automatik misst synthetische Szenen und kann die schnellste Variante im konkreten Spiel nicht garantieren.

Der Bericht liegt im Zeitordner unter **~/.local/share/ZOCKO/GraphicsEngine/DriverTests/** als **bericht.json**. Bei gesetztem XDG_DATA_HOME ersetzt dieser Pfad den Teil ~/.local/share. Der Bericht enthält Einzelzeiten in Mikrosekunden, P50/P95/P99, Messwerte, Fehler und Treiberkennung. Bei abgebrochenen Messungen können Daten fehlen. Die Dateien bleiben auf dem Gerät.

[Spieltakt und Rückkehr zum Werkstakt](../README.md#grafik-und-takt-am-raspberry-pi-5)
