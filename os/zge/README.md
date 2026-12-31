# ZOCKO Graphics Engine 0.4.3

Die Engine für den Raspberry Pi 5 Model B (ARM64) kombiniert eine neue [EGL-Bildausgabe](egl/README.md) mit dem unveränderten Mesa-Build aus ZGE 0.3.0. Die Versionskennung des Mesa-Moduls bleibt deshalb 0.3.0. Der Starter und der Benchmark tragen die Versionsnummer 0.4.3. Der Treiber bleibt auf kompatible lokale Spiele und die Messprogramme begrenzt. Das Systemmenü sowie die PC- und Android-Treiber verwenden weiterhin ihre bisherigen Laufzeiten. [Bedienung](../README.md#grafik-und-takt-am-raspberry-pi-5) und [3D-Test](3D-Test.md).

## Erkennung während des Spiels

Der Starter verwendet für unterstützte lokale Spiele nur prozessbezogene Einstellungen. Die EGL-Ausgabe von Kipu & Taro bleibt innerhalb der musl-Laufzeit. Godot nutzt die glibc-Laufzeit. Ein Spielstart mit ZGE ist erst nach passender Treibermeldung und Abgleich mit den geladenen Bibliotheken bestätigt. Der Launcher schreibt einen kurzen Status mit PID und Startzeit in das flüchtige Benutzerverzeichnis. Die Anzeige prüft außerdem das aktive Fenster. Konsolenausgaben, ROM-Namen und Leistungsprotokolle der Spiele werden dabei nicht dauerhaft gespeichert.

Die Anzeige lässt sich auf dem ersten Controller mit **L3 + R3** für eine Sekunde und anschließendem Loslassen umschalten. Nicht jede Grafik-API liefert FPS. Bei einem gemeldeten Kontextverlust, einem erfolglosen Start oder einem Absturz bleibt der nächste Start beim Werkstreiber. Für die automatischen Profile werden Fehler nach Spiel und gegebenenfalls Emulatorkern getrennt.

## Neu in 0.4.3

Bei wiederholt abgelaufenen Wartefristen wechselt die EGL-Ausgabe zwischen einer sofortigen Prüfung und einer kurzen Wartezeit. Die [Simulation und Testanleitung](egl/README.md) beschreibt den Unterschied. Die neue Anzeige **Spitze** erfasst den längsten Abstand zwischen Bildübergaben im Messfenster. So sind auch kurze Aussetzer sichtbar, die im P95 fehlen können.

**L3 + R3** zeigt bei unterstützter Hardware zusätzlich Lüfterdrehzahl und die Auslastung der V3D-Renderwarteschlange. Im [Kombitest](3D-Test.md#kombitest) laufen drei CPU-Helfer parallel zur Grafikszene. Die Automatik verwendet ausschließlich Kurztests desselben Taktprofils, einschließlich passender Messungen aus 0.4.0 bis 0.4.2. Bestehende Sperren nach Grafikfehlern bleiben erhalten.

## Änderungen und Vergleich

- zge-v3d.patch prüft bei belegtem Grafikpuffer bis zu drei gleich große Kandidaten ohne Wartezeit. Bei seltener erfolgreicher Wiederverwendung prüft V3D nach mindestens 16 belegten Köpfen nur noch bei jedem achten Fehlschlag weitere Kandidaten. Vulkan behält seine Suchgrenze.
- v3d.patch hält pro Auftrag 32 Gruppen mit jeweils zwei positiven Treffern bereits registrierter Puffer. Bei einer Kollision folgt die vollständige Suche.
- v3dv.patch markiert in geeigneten Vulkan-Layouts die für Texturen relevanten Bindungsstellen. Die Treiberlogik liest weiterhin die aktuellen Deskriptoren. Große oder dichte Layouts behalten die vollständige Suche.
- probe-id.patch meldet den gewählten Treiber und die Stellung von ZGE_OPT. Die Messung akzeptiert die optimierten Läufe nur mit passender Kennung und ohne Software-Renderer.

ZGE mit ZGE_OPT=1 und ZGE_BO_PROBES=3 gegen die Basis desselben Builds mit den Werten 0 und 1 vergleichen. In der Basis bleiben die zusätzlichen Datenfelder vorhanden. Der Werkstreiber ist ein eigenständiger Vergleichswert. Die Patches erzwingen keine verringerte Auflösung und keine veränderte Texturqualität. Synthetische Messwerte können eine reale Spielprüfung nicht ersetzen.

## Build und Herkunft

Der im Repository enthaltene ARM64-Build wird vom Image-Bau mit einer festen SHA-256-Prüfsumme und einer eingeschränkten Dateiliste gelesen. Nur die Pi-Ausgabe erhält die Bibliotheken. Das Abbild verwendet die glibc-Laufzeit aus /opt/zocko-retro über den zugehörigen Loader. Im Quellen-ZIP fehlt das Binärarchiv, es kann aus demselben Git-Tag unter os/zge/pi5-arm64.tar.xz wieder eingesetzt werden. Die zugehörigen Hinweise stehen unter [mesa/notices](mesa/notices/).

Für die native Übersetzung auf Debian 13 ARM64 im Unterverzeichnis mesa das [Mesa-Quellarchiv 25.0.7](https://deb.debian.org/debian/pool/main/m/mesa/mesa_25.0.7.orig.tar.xz) als mesa_25.0.7.orig.tar.xz bereitstellen. build.sh prüft seinen Inhalt vor dem Entpacken. Erforderlich sind die Mesa-Bauabhängigkeiten einschließlich Meson, Ninja, GCC/G++, Binutils, Python mit Mako, Bison, Flex, pkg-config, patch, DRM, X11, XCB, GLVND, Wayland samt Protokollen und EGL-Backend, Vulkan, Kompressionsbibliotheken und libxcb-keysyms1. Der mitgelieferte Build wurde mit GCC 14 für Cortex-A76 crosskompiliert. Werkzeuge und Bibliotheksstände beeinflussen die Binärdateien.

Im Ordner os/zge als normaler Benutzer arbeiten. Die Tests in mesa prüfen die modifizierten C-Funktionen mit simulierten Puffern und Bindungen. Für die beiden Prüfprogramme sind zusätzlich libegl-dev, libgles-dev, libvulkan-dev und glslang-tools erforderlich.

```sh
(cd mesa && JOBS=2 sh build.sh)
sh benchmark/gles/build.sh
sh benchmark/vulkan/build.sh
```

Die aktualisierte ARM64-Probe für GLES und Zink wurde separat mit Clang 19 und LLD 19 für Debian 13 gebaut. Für einen passenden ARM64-Sysroot in `$RT` und die Debian-Clang-Header unter `$RT/usr/lib/llvm-19/lib/clang/19` lautet der Aufruf

```sh
CC=clang-19 \
CFLAGS="--target=aarch64-linux-gnu -mcpu=cortex-a76 --sysroot=$RT --gcc-toolchain=$RT/usr -resource-dir=$RT/usr/lib/llvm-19/lib/clang/19 -fuse-ld=lld -fPIE -fstack-protector-strong -D_FORTIFY_SOURCE=2 -Werror" \
LDFLAGS="-pie -Wl,--as-needed,-z,now,-z,relro,-z,noexecstack,--build-id=sha1" \
sh benchmark/gles/build.sh
```

Für ein neues Archiv das erzeugte zge-mesa sowie die beiden Programme als zge-tools/bin/glprobe und zge-tools/bin/vkprobe in einem leeren Ausgabeordner zusammenführen. Im Ausgabeordner ausführen.

```sh
tar --owner=0 --group=0 --sort=name --mtime="@0" --format=ustar -c zge-mesa zge-tools/bin | xz -T1 -5 > pi5-arm64.tar.xz
sha256sum pi5-arm64.tar.xz zge-mesa/manifest.json zge-tools/bin/*
```

Vor der Übernahme die neue Ausgabe und die Abhängigkeiten prüfen. Die SHA-256-Werte für das Archiv in driver.py, das Manifest in engine/start.py und ../menu/video_driver.py sowie die Prüfprogramme in zge-test aktualisieren. Abschließend make test und make test-ui im Stammverzeichnis ausführen und einen Test auf dem Pi machen.
