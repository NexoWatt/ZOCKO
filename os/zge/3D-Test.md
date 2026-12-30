# 3D-Test und Messwerte

Der Test führt dieselbe Szene pro Grafikweg dreimal aus. Die Reihenfolge wechselt bei mehreren Runden. Verglichen werden der Werkstreiber, derselbe ZGE-Build mit ausgeschalteten Optimierungen und ZGE mit aktiven Optimierungen. Für die Wirkung der Änderungen die beiden ZGE-Spalten vergleichen. Der Werkstreiber kann aus einem anderen Mesa-Stand stammen.

## ZOCKO OS

Unter **System → Konsole → Videotreiber → 3D-Test** zuerst 720p und danach 1080p wählen. Pro Grafikweg und Treiber werden nach der Aufwärmphase 60 Bilder gemessen. Jeweils alle anderen Spiele schließen. Die Übersichtsseite zeigt für jede Grafik-API die P95-Bildzeiten in der Reihenfolge Werkstreiber, ZGE-Basis und ZGE aktiv. Der Test verwendet nur die jeweils eigene Grafikbibliothek im Testprozess. Die gespeicherte Spieleinstellung bleibt unverändert.

## Auswertung

**P95** ist die Bildzeit, die mindestens 95 % der gemessenen Bilder einhalten. Bei mehreren Runden erscheint der Median der einzelnen P95-Werte. Bei gleicher Szene und Auflösung ist ein kleinerer Wert günstiger. Die Werte sind Zeiten für das Rendern mit Synchronisation je Bild. Sie messen weder die komplette Spieleleistung noch die Reaktionszeit des Controllers oder die Bildausgabe auf dem Fernseher.

- OpenGL ES verwendet 480 Zeichenaufrufe und 184320 Dreiecke pro Bild. Zink wiederholt diese Szene über Vulkan. Der Vulkan-Test verwendet 576 Zeichenaufrufe und wechselt zwischen 24 Deskriptorsätzen.
- Die Läufe prüfen Grafikgerät, Datenmenge und die Kennung des eigenen Treibers. Sie verwerfen einen Vergleich bei unterschiedlichen Prüfsummen des letzten Kontrollbildes innerhalb desselben Grafikwegs. Verschiedene Grafikwege dürfen unterschiedliche Prüfsummen liefern. Ein einzelnes übereinstimmendes Bild schließt frühere Bildfehler nicht aus.
- Bei gemessenen 75 °C, aktueller Drosselung, einer aktuellen Versorgungswarnung oder weniger als 256 MiB verfügbarem RAM stoppt der Test. Ein Stern kennzeichnet fehlende Temperatur- oder Drosselungsdaten. Fehlende Taktraten erscheinen als Strich. Die Abfragen sind Stichproben. Sie können weder Überhitzung noch Instabilität zuverlässig verhindern und ändern keinen Takt.
- ARM ist die Stichprobe der Firmware, CPU-Soll der vom Linux-Treiber gemeldete Wert. V3D kommt von der Firmware oder ersatzweise aus devfreq. Die einzelnen Maxima können zu verschiedenen Zeiten auftreten. Ist ein Firmwarewert nicht lesbar, bleibt die Angabe leer. Dazu keine zusätzlichen Rechte vergeben.
- Ein Testlauf speichert lokal und schrittweise **bericht.json** unter **~/.local/share/ZOCKO/GraphicsEngine/DriverTests/** in einem Zeitordner. Bei gesetztem XDG_DATA_HOME ersetzt dieser Pfad den Teil ~/.local/share. Der Bericht enthält Einzelzeiten in Mikrosekunden, P50/P95/P99, Messwerte, Fehler und Treiberkennung. Das Feld boot_profile nennt das gelesene Startprofil. Ob der Takt anlag, lässt sich nur an den vorhandenen Messwerten ablesen.

## Vergleich der Startprofile

Zuerst den unveränderten Pi messen. Nur auf der Testkarte und mit aktiver Kühlung danach CPU und V3D einzeln prüfen, bei stabilen Ergebnissen beide zusammen. Gleiches Netzteil, gleicher Bildschirmmodus und gleiche Testparameter verwenden. Zwischen Durchgängen den Pi auf ein vergleichbares Temperaturniveau abkühlen lassen. Bei Grafikfehlern, Hängern, Drosselung, Stromwarnungen oder Startproblemen sofort zurück zum Werkprofil. Auch mehrere bestandene Kurztests ersetzen keinen längeren Spiele- und Stabilitätstest.
