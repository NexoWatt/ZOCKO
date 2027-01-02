# An GALAXIO mitarbeiten

Änderungen an Menü und Spiel gehören in `design/`, `main.js` oder `game.js`. Die Android- und Linux-Integrationen liegen in ihren eigenen Ordnern. Änderungen am gemeinsamen Code müssen mit Touch, Tastatur und Controller bedienbar bleiben.

1. Lege für die Änderung einen Branch an.
2. Führe `make test` und für die Oberfläche zusätzlich `make test-ui` aus. Dafür brauchst du Python, Node.js ab 18, ein JDK und Playwright für Python mit Chromium. Mit `ZOCKO_CHROMIUM` kannst du den Browserpfad festlegen.
3. Gib im Pull Request an, welche Geräte du tatsächlich getestet hast und welche Fälle simuliert wurden.
4. Prüfe mit `git status --short`, dass keine Anmeldedaten, lokalen Signaturschlüssel, Spielkopien oder Protokolle enthalten sind.

Für die erste Prüfung am Gerät starte Jetstrom offline, pausiere den Flug, öffne die Bibliothek und speichere einen Favoriten. Starte die App neu und prüfe, ob der Favorit erhalten geblieben ist. Teste danach die Rückkehr aus einem externen Dienst. Dokumentiere auch das Betriebssystem und die Eingabemethode.
