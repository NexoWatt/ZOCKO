# ZGE 0.4.0 · Bildausgabe über EGL

Der Starter wählt die Bibliothek nur für passende lokale Spiele auf dem Pi 5. Für Kipu & Taro und die ausgewählten SDL-Spiele bleibt Mesa aus Alpine zuständig. Die EGL-Bibliothek von ZGE leitet die Aufrufe an `/usr/lib/libEGL.so.1` weiter. Bei Godot führt der zweite Weg über `/opt/zocko-retro/lib/libEGL.so.1` und die getrennte glibc-Laufzeit. Beide Bibliotheken werden beim Bau des Pi-Abbilds aus `present.c` übersetzt.

Nach der ersten erfolgreichen Bildübergabe prüft die Bibliothek die Rendererkennung. Erst ein V3D-Kontext erlaubt die Meldung „aktiv“. Bei OpenGL ES ab 3.0 oder Desktop-OpenGL ab 3.2 und verfügbaren Sync-Funktionen kann ZGE pro Bild eine GPU-Marke setzen. Ist die Marke von vor zwei Bildübergaben noch offen, wartet ZGE einmal mit einem Zeitlimit von einer Millisekunde auf die GPU. Das kann bei Rückstau die Verzögerung von Eingaben verringern. Die Wirkung hängt vom Spiel ab. Auflösung, Bildinhalt und das vom Spiel gesetzte VSync-Intervall bleiben erhalten.

Die FPS-Anzeige zählt erfolgreiche Übergaben an EGL pro Messzeitraum. Sie misst weder die Bildwiederholrate des Fernsehers noch die Anzahl unterschiedlicher Spielzustände. Beim Verlust des Kontexts oder einem Fehler in der Bildübergabe kann der Starter für den nächsten Start zum Werkstreiber zurückkehren. Ein fehlgeschlagener Grafiktest im Menü und ein Fehler im Spiel sind getrennte Ereignisse.

## Entwicklung

Im Projektstamm führt `python3 -B os/zge/egl/test_egl.py -v` die Tests mit einem simulierten Grafikgerät und dem lokalen C-Compiler aus. Mit `clang-19` und `ld.lld-19` im Suchpfad prüft der Test zusätzlich den reproduzierbaren ARM64-Bau und erkennt eine beschädigte Ausgabedatei. Ein Praxistest am Pi 5 bleibt erforderlich.
