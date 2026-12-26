# Lokales Win32 in der Android-APK

ZOCKO startet Boxedwine 26R2 ST-JIT mit dem Wine-11-Web-Dateisystem in einer eigenen WebView. Der Player braucht WebAssembly mit SIMD, IndexedDB und einen aktuellen Android System WebView. Der erste Start kann auf einem Handheld deutlich länger dauern als auf einem Desktop-PC. Der virtuelle Rechner startet mit 800 × 600 Pixeln.

## Umfang

- Importiert werden x86-Programme im PE32-Format als einzelne EXE oder zusammen mit ihren Dateien in einer ZIP. Spiel und Installer müssen mit Wine 11, dem emulierten Prozessor und den verfügbaren Grafikfunktionen kompatibel sein.
- Der lokale Modus ist für kleine ältere Windows-Spiele gedacht. Er unterstützt weder x64 noch Vulkan. Internet-Installer, Online-Anmeldung und die automatische Nachinstallation von .NET/Mono oder Gecko sind deaktiviert. Ein Spiel mit DRM, Kernel-Treiber oder Anti-Cheat kann scheitern.
- Das Quellpaket liegt unter `C:\files`. Installiere beispielsweise nach `C:\Spiele\Mein Spiel`. Verlasse den Installer über **‹ ZOCKO** und warte, bis ZOCKO zurückkehrt. Die erkannten Programme auf C erscheinen dann in der Bibliothek. Der Desktop ermöglicht die manuelle Auswahl.
- Einmal tippen klickt, zweimal tippen öffnet, Ziehen mit einem Finger hält die linke Maustaste und ein Tipp mit zwei Fingern klickt rechts. Gamepads mit Standardbelegung im WebView verwenden das Steuerkreuz und den linken Stick für die Pfeiltasten. A und Start drücken Enter, B und Select drücken Escape, X drückt die Leertaste und Y Tab. Andere Controller können sich je nach Android-Treiber anders verhalten.
- Für jeden Import nutzt ZOCKO einen separaten Ursprung und zwei persistente virtuelle Laufwerke in IndexedDB. ZOCKO kann dort gespeicherte Spielstände beim Entfernen eines Pakets löschen. Das Leeren der App-Daten entfernt diese ebenfalls. Vor dem Schließen im Spiel speichern. Ein Prozessabbruch oder fehlender Speicherplatz kann zum Datenverlust führen.
- Gastdateien verbleiben im virtuellen Dateisystem. Die Android-WebView lässt nur fest vorgegebene lokale Ressourcen laden und hat keine JavaScript-Schnittstelle zur App. Verwende nur vertrauenswürdige eigene Programme.

## Laufzeit für den Build vorbereiten

Aus dem Wurzelverzeichnis des Repositorys mit Python 3 ausführen.

```sh
python3 windows/prepare.py build/windows
```

Der Android-Build führt diesen Schritt automatisch aus. Die Skripte laden nur die gepinnten Laufzeitbestandteile von der offiziellen Release-Seite. SHA-256 und Größe werden bei jedem Durchlauf geprüft. Ein Proxy muss HTTP-Bytebereiche unterstützen. Der Cache liegt standardmäßig in `~/.cache/zocko/boxedwine-26r2`. Ein vorhandener Cache ermöglicht Offline-Builds. Für abweichende Pfade unterstützt das Skript `--cache` und der Android-Build `ZOCKO_WINDOWS_CACHE`.

`WinActivity` liefert die erzeugten Dateien und pro Import ein lokales `config.js` sowie `package.zip`. Für die Löschung lädt die App nur die Adapterseite mit dem Löschflag. Die Löschung erfolgt ohne laufendes Windows. Meldet der Browser einen Speicherfehler, zeigt die App einen Hinweis.

## Funktionstest ohne kommerzielle Spiele

Der Test verwendet Chromium über Python Playwright, Pillow, einen temporären lokalen HTTP-Server und den 32-Bit-Crosscompiler `i686-w64-mingw32-gcc`. Er baut zwei kleine Win32-Programme aus `tests/test_win32.c`, installiert eines davon auf dem virtuellen Laufwerk C, lädt eine neue Seite und prüft Neustart, Eingaben und Datenlöschung. Es wird kein Spiel heruntergeladen.

```sh
python3 windows/tests/smoke.py build/windows --screenshot build/win32.png
```

Mit `--chromium /pfad/zu/chromium` lässt sich ein vorhandener Browser verwenden. Ein Linux-System mit x86-GCC und passenden GNU-Binutils kann alternativ `--mingw-lib /usr/i686-w64-mingw32/lib` nutzen. Der Browsertest deckt die Android-Dateiauswahl, reale Controller und die Leistung auf Handhelds nicht ab.

## Quellen und Lizenztexte

`SOURCES.txt` nennt die verwendeten Revisionen und Bauanleitungen. Das Build-Skript kopiert die Lizenztexte des Players sowie die Wine- und Tiny-Core-Hinweise in `assets/windows/licenses`. Für öffentliche Binärveröffentlichungen gehören auch die zugehörigen Quelltexte und Bauanleitungen zum Veröffentlichungsprozess. Prüfe deren Vollständigkeit für alle enthaltenen Komponenten, insbesondere für das Wine-Dateisystem.
