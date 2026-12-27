# Zusätzliche RetroArch-Laufzeit

Die Alpine-Version bleibt erhalten. Der Aufruf `/usr/local/bin/zocko-retro -L /pfad/zum/kern.so /pfad/zum/spiel` startet eine zweite RetroArch-Version mit dem glibc-Lader unter `/opt/zocko-retro`. Ausschließlich dieser Prozess erhält die zusätzlichen Bibliothekspfade und die Mesa-Treiber. Er verwendet die bestehende Konfiguration für X11, OpenGL, PulseAudio und udev. Installiert werden keine eigenen Dienste, Spiele, ROMs oder BIOS-Dateien. Die Kerne werden separat verwaltet. Nur vertrauenswürdige Kerne starten, sie können beliebigen nativen Code ausführen.

Der Raspberry Pi 5 verwendet für Mupen64Plus-Next den zusätzlichen Build `retroarch-gles3`. Der N64-Kern liegt im geprüften Verzeichnis `/opt/zocko-retro/cores`. Das Startskript wählt für ihn OpenGL ES 3 über X11 und EGL. Andere Kerne behalten ihre bisherige Laufzeit. Beim PC verwendet N64 weiterhin die Desktop-GL-Version von Alpine.

Für den Pi übersetzt `os/n64.py` [Mupen64Plus-Next, Stand 222acbd](https://github.com/libretro/mupen64plus-libretro-nx/tree/222acbd3f98391458a047874d0372fe78e14fe94) mit den beiden Alpine-Patches und derselben Debian-Bauumgebung wie das GLES3-Programm. Nach dem Bau der Laufzeit ist der passende Aufruf `python3 -B os/n64.py /work/aarch64 /work/n64`. Im vollständigen OS-Bau übernimmt `os/build.sh` diesen Schritt und erstellt danach die Prüfsummenliste `bundled.json`.

## N64-Grafiktest

Nach dem Pi-Build im ZOCKO-Checkout lassen sich die drei Dateiformate mit einer selbst erzeugten Test-Cartridge prüfen. Benötigt werden Python mit Pillow, Xvfb und xauth, auf x86-64 außerdem qemu-aarch64. Der Test startet den ARM64-Emulator inklusive Grafiktreiber und prüft auf jedem Bildschirmfoto die drei Farbbalken. Er verwendet Software-Rendering und prüft weder Ton noch Bildrate auf dem Pi.

```sh
xvfb-run -a -s "-screen 0 960x540x24" python3 -B os/retro-runtime/check_n64.py /work/aarch64
```

## Quellen zum jeweiligen Build

Im Image liegen die Nachweise unter `/opt/zocko-retro/licenses`. Im Quellarchiv stehen sie unter `RetroArch/<Architektur>/`. Die Datei `InRelease` enthält den signierten Debian-Index der verwendeten Ausgabe. `Packages.tsv` und `Sources.tsv` listen jeweils Paket, Version, SHA-256, Dateigröße und Adresse auf. `copyright/` enthält die Originalhinweise der Pakete. Verweise auf `/usr/share/common-licenses` beziehen sich auf die mitgelieferten Texte in `common-licenses/`.

Der Quellarchiv-Ordner enthält außerdem RetroArchs Originalquellen, das Debian-Quellpaket und dessen Patches. Der Build übernimmt die Debian-Patches einschließlich der Anpassungen für externe Bibliotheken. Die zusätzlichen Optionen in `compile.sh` wählen unter anderem GLX und GLcore für beide Architekturen und deaktivieren Netzwerk-Updates, Qt und FFmpeg. Es werden keine eigenen Änderungen am RetroArch-Quelltext vorgenommen.

Mit Python 3.11 oder neuer und curl lassen sich die in den Nachweisen aufgeführten Quellen abrufen und prüfen. Ein Aufruf ohne Paketnamen lädt auch die großen Quellen von GCC, LLVM und Mesa.

```sh
python3 download-sources.py ./quellen retroarch glibc
python3 download-sources.py ./quellen
```

Ältere Quellrevisionen können im [Debian-Archiv](https://snapshot.debian.org/) anhand von Name und Version gesucht werden. Vor der Verwendung muss die SHA-256-Prüfsumme der Datei mit dem Eintrag übereinstimmen.

## Neubau

Für einen neuen Build stellt `packaging-tools/ci-build-os.Dockerfile` den Debian-13-Bauhost bereit. Der erste Pfad bezeichnet das Wurzelverzeichnis des Zielimages. Er muss auf `x86_64` oder `aarch64` enden. Der zweite Pfad speichert signierte Paketlisten, den Downloadcache und die Nachweise.

```sh
python3 -B os/retro-runtime/build.py /work/x86_64 /work/retro-runtime
python3 -B os/retro-runtime/build.py /work/aarch64 /work/retro-runtime
```

Beide Builds prüfen denselben signierten Debian-Trixie-Index mit dem Debian-Archivschlüsselbund. Alle Binär- und Quellarchive werden vor dem Entpacken geprüft. Paket-Installationsskripte werden nicht ausgeführt. Eine neue Ausgabe des Debian-Archivs kann die Bibliotheksversionen ändern. Für ein bestimmtes Release gilt der jeweilige Nachweis.
