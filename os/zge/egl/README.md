# ZGE 0.4.3 · Bildausgabe über EGL

Der Starter wählt die Bibliothek nur für passende lokale Spiele auf dem Pi 5. Für Kipu & Taro und die ausgewählten SDL-Spiele bleibt Mesa aus Alpine zuständig. Die EGL-Bibliothek von ZGE leitet die Aufrufe an `/usr/lib/libEGL.so.1` weiter. Für ASCHORBIT und KARDYRON mit Godot führt der zweite Weg über `/opt/zocko-retro/lib/libEGL.so.1` und die getrennte glibc-Laufzeit. Beide Bibliotheken werden beim Bau des Pi-Abbilds aus `present.c` übersetzt.

## Wartezeiten anpassen

Nach der ersten erfolgreichen Bildübergabe prüft die Bibliothek, ob V3D rendert. Die Optimierung benötigt OpenGL ES ab 3.0 oder Desktop-OpenGL ab 3.2 und die zugehörigen Sync-Funktionen. Auflösung, Texturen und das vom Spiel gesetzte VSync-Intervall bleiben erhalten.

- ZGE setzt zunächst pro Bild eine GPU-Marke und prüft sie zwei Bildübergaben später. Sind 16 Marken in Folge sofort fertig, setzt ZGE nur noch bei jedem vierten Bild eine neue Marke. Bereits gesetzte Marken werden weiter nach zwei Bildern geprüft.
- Ein einzelner Aufruf von `glClientWaitSync` prüft die Marke. War sie bereits fertig, kehrt der Aufruf sofort zurück.
- Ist eine geprüfte Marke offen, setzt ZGE ab diesem Bild wieder bei jedem Bild eine Marke. Bei anhaltendem Rückstau liegen höchstens vier Bildübergaben zwischen zwei Prüfungen. Kurze Lastspitzen zwischen zwei Stichproben können unentdeckt bleiben.
- Bei einer offenen Marke fordert ZGE zunächst bis zu 1 ms Wartezeit an. Laufen zwei solche Fristen nacheinander ab, prüft ZGE abwechselnd ohne Wartezeit und mit bis zu 0,25 ms. Sobald eine Marke rechtzeitig fertig wird, gilt wieder das normale Zeitlimit. Die tatsächliche Wartezeit hängt auch vom Betriebssystem ab.

Der kurze Warteversuch bei jeder zweiten Prüfung bremst die CPU bei anhaltender GPU-Last weiterhin etwas. Eine kürzere Wartezeit kann die Zahl der wartenden Bilder erhöhen. Deshalb bei der Prüfung am Pi auch auf die Reaktion des Spiels auf schnelle Steuerbewegungen achten.

## Bildabstände im Spiel

Bei bestätigter EGL-Ausgabe zählt die Leistungsanzeige erfolgreiche Bildübergaben pro Sekunde. **Bildabstand P95** zeigt den Abstand, den 95 % der gemessenen Intervalle höchstens erreichen. Der Wert wird auf 0,1 ms gerundet. Bei identischem Spieltempo und identischer Szene deutet ein kleinerer Wert auf weniger lange Unterbrechungen hin. Einzelne seltene Hänger können im P95 fehlen.

Die Auswertung erfolgt einmal pro Messfenster von mindestens einer Sekunde und verwendet für P95 höchstens die letzten 256 Abstände. Der **längste Bildabstand** (`ZGE-EGL peak`) berücksichtigt alle Abstände des Fensters. So bleibt ein kurzer Hänger auch dann sichtbar, wenn der P95 bei 16,7 ms liegt. Ein Wechsel des Kontexts oder der Zeichenfläche, ein rückwärts laufender Zeitstempel oder eine Pause von mehr als 60 Sekunden startet die Messung neu. Bei fehlenden, fehlerhaften oder mehr als 2,5 Sekunden alten Messwerten erscheinen Striche. Die Bildwiederholrate des Fernsehers, die Eingabeverzögerung und die Zahl verschiedener Spielzustände werden hier nicht gemessen.

## Vergleich am Pi 5

Ziel für eigene Pi-Spiele sind 1920 × 1080 bei 60 FPS. Bei anderen Spielen dient 1280 × 720 bei 60 FPS als Vergleichsziel, soweit Spiel und Plattform es unterstützen. Die folgende Auswahl stützt sich auf die Profile der jeweiligen Spielversion. Das Vollbild kann sich nach der HDMI-Ausgabe richten und die interne Auflösung kann unter der Fenstergröße liegen. Vergleiche Werkstakt und Boost getrennt.

Für Kipu & Taro, ASCHORBIT und KARDYRON pro Spiel denselben Spielstand, Grafikmodus, Bildschirm und Takt verwenden. In beiden Fassungen ZGE manuell auswählen. Nach dem Aufwärmen mit Controller 1 **L3 + R3** eine Sekunde drücken und loslassen. Eine ruhige und eine aufwendige Szene jeweils dreimal spielen, dabei FPS, Bildabstand, Temperatur und Drosselung beobachten. Die bisherige 0.4.0 zeigt nur FPS an. Zum direkten P95-Vergleich mit ihr ist eine separate Zeitmessung erforderlich. Der 3D-Test im Menü misst den Mesa-Treiber ohne diese Bildausgabe.

| Spiel | Vergleichsszene und Einstellung | Worauf achten? |
|---|---|---|
| Kipu & Taro 1.7.0 | In der 3D-Zwischenwelt dieselbe Strecke mit dem 1080p-Startfenster wiederholen. Einen Durchlauf mit geringerer interner Auflösung getrennt messen. | Bleiben die Abstände auch bei Drehungen gleichmäßig? Bei Auto kann sich die interne Auflösung ändern. |
| ASCHORBIT 0.3.4 | **Pi 5 · Auto** wählen und den **Boss-Stresstest** dreimal wiederholen. | Das Profil zielt auf 30 FPS. Die Spielauswertung nennt auch einzelne Bilder über 50 ms. Die kurze P95-Messung im Fenster kann solche Ausreißer übersehen. |
| KARDYRON 1.0.1 | Dieselbe Fahrt zuerst mit **Ausgewogen**, dann mit **Performance** wiederholen. | 30 und 60 FPS sind Ziele. Auch auf die Schärfe bewegter Objekte achten, da das Spiel je nach Profil weniger Pixel berechnen kann. |

Bei 30 FPS stehen pro Bild rund 33,3 ms zur Verfügung, bei 60 FPS rund 16,7 ms. Für den Versionsvergleich Profil, Spielerzahl und Bildschirmauflösung jeweils gleich lassen. Die ersten Sekunden nach Laden einer Szene getrennt betrachten. Sinken die Bildabstände durch eine niedrigere interne Auflösung deutlich, lohnt sich eine genauere Prüfung der Pixel- und Effektkosten. Bleiben die Abstände trotz verfehltem Ziel ähnlich, als Nächstes Spiellogik und Zeichenaufrufe untersuchen. Für Aussagen über eine CPU- oder GPU-Grenze sind zusätzliche Messungen erforderlich.

## Entwicklung

Für den Vergleich mit ZGE 0.4.0 aus dem Git-Tag `v0.12.33` wurde der EGL-Code beider Versionen auf dem Entwicklungsrechner gegen dasselbe simulierte Grafikgerät ausgeführt. Die Testfolge umfasst 600 erfolgreiche Bildübergaben.

| Simuliertes Verhalten | ZGE 0.4.0 | ZGE 0.4.2 aus `v0.12.35` | Aktueller Stand |
|---|---:|---:|---:|
| Sofort fertig, gesetzte GPU-Marken | 599 | 163 | 163 |
| Durchgehend beschäftigt, gesetzte GPU-Marken | 599 | 599 | 599 |
| Alle Wartefristen laufen ab, Summe der angeforderten Zeitlimits | 597 ms | 150,75 ms | 76,25 ms |

Die erste Bildübergabe dient der Erkennung. Bei fortlaufenden Zeitüberschreitungen entfallen von 597 Prüfungen zwei auf das Zeitlimit von 1 ms, 298 auf die sofortige Abfrage und 297 auf das Zeitlimit von 0,25 ms. Die Zeitlimits sind Vorgaben an den Treiber. Aus diesen Zahlen lassen sich weder der FPS-Gewinn noch die Eingabeverzögerung auf dem Pi ableiten.

Gegenüber dem Stand von `present.c` aus `d24225f` (0.12.34) sinkt bei derselben Simulation die Anzahl der Aufrufe von `glClientWaitSync`. Bei 600 erfolgreichen Bildübergaben und durchgehend beschäftigter GPU sind es 597 statt 1.194 Aufrufe. Bei stets sofort fertigen Marken bleibt es bei 162 Aufrufen.

Der P95-Ringpuffer belegt 512 statt 1.024 Byte pro Thread. Vor Ablauf der ersten Sekunde passen die gerundeten Abstände in 16 Bit. Der letzte Abstand kann länger sein und fließt mit 32 Bit direkt in die Auswahl der bis zu 13 größten Werte ein. Die Tests vergleichen das Ergebnis mit vollständig sortierten Messreihen, auch nach mehreren Pufferumläufen und bei langen Pausen. Bei beiden ARM64-Bibliotheken sinkt der Speicherbedarf des TLS-Segments laut `readelf -lW` von 1.128 auf 616 Byte pro Thread.

Im Projektstamm führt `python3 -B os/zge/egl/test_egl.py -v` die Tests mit einem simulierten Grafikgerät und dem lokalen C-Compiler aus. Mit `clang-19` und `ld.lld-19` im Suchpfad prüft der Test zusätzlich den reproduzierbaren ARM64-Bau und erkennt eine beschädigte Ausgabedatei. Ein Praxistest am Pi 5 bleibt erforderlich.
