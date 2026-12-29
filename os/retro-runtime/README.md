# Zusätzliche RetroArch-Laufzeit

Die Alpine-Version bleibt erhalten. Der Aufruf `/usr/local/bin/zocko-retro -L /pfad/zum/kern.so /pfad/zum/spiel` startet eine zweite RetroArch-Version mit dem glibc-Lader unter `/opt/zocko-retro`. Ausschließlich dieser Prozess erhält die zusätzlichen Bibliothekspfade und die Mesa-Treiber. Er verwendet die bestehende Konfiguration für X11, OpenGL, PulseAudio und udev. Installiert werden keine eigenen Dienste, Spiele, ROMs oder BIOS-Dateien. Die Kerne werden separat verwaltet. Nur vertrauenswürdige Kerne starten, sie können beliebigen nativen Code ausführen.

Der Raspberry Pi 5 verwendet für Mupen64Plus-Next den zusätzlichen Build `retroarch-gles3`. Der N64-Kern liegt im geprüften Verzeichnis `/opt/zocko-retro/cores`. Das Startskript wählt für ihn OpenGL ES 3 über X11 und EGL. Andere Kerne behalten ihre bisherige Laufzeit. Beim PC verwendet N64 weiterhin die Desktop-GL-Version von Alpine.

Für den Pi übersetzt `os/n64.py` [Mupen64Plus-Next, Stand 222acbd](https://github.com/libretro/mupen64plus-libretro-nx/tree/222acbd3f98391458a047874d0372fe78e14fe94) mit den beiden Alpine-Patches und derselben Debian-Bauumgebung wie das GLES3-Programm. Nach dem Bau der Laufzeit ist der passende Aufruf `python3 -B os/n64.py /work/aarch64 /work/n64`. Im vollständigen OS-Bau übernimmt `os/build.sh` diesen Schritt und erstellt danach die Prüfsummenliste `bundled.json`.

## Separates Steam-Werkzeug auf dem Pi 5

Der ARM64-Bau verwendet denselben signierten Debian-Index für das Hilfsprogramm `lsof` und seine Bibliotheken. Sie liegen getrennt unter `/opt/zocko-steam-ipc`. Nur der Steam-Client bindet diese Kopie ein. Die Paket- und Quellnachweise sowie Lizenztexte liegen zusammen mit den anderen Debian-Nachweisen unter `/opt/zocko-retro/licenses`. Details zum Start findest du in der [Steam-Anleitung](../steam/ARM64.md).

## Play! für PS2

Play! liegt auf beiden Geräten als geprüfter Linux-Kern unter `/opt/zocko-retro/cores/play_libretro.so`. Die vorhandenen Downloads auf der Datenpartition bleiben für die Vorversion erhalten. Eine zusätzliche Installation und ein PS2-BIOS sind für diesen Kern entbehrlich. Der Spielstart bleibt experimentell. Kompatibilität, Grafik und Geschwindigkeit hängen vom jeweiligen Spiel und Gerät ab.

Beide Linux-Bibliotheken fordern [OpenGL Core 3.2](https://github.com/jpd002/Play-/blob/fcca0c4ad8dc6cbc4f182194a067247a9c564f7c/Source/ui_libretro/main_libretro.cpp) an und enthalten GLSL-150-Shader. Das Startskript fügt für Play! `play.cfg` hinter den vorhandenen Controller- und Grafikeinstellungen ein. Auf dem Pi verwendet nur dieser Kern [Mesa Zink](https://docs.mesa3d.org/drivers/zink.html) für Desktop-OpenGL über den Broadcom-Vulkan-Treiber V3DV. Die Treiber aus den Debian-13-Paketen `libvulkan1` und `mesa-vulkan-drivers` gehören zur glibc-Laufzeit. ZOCKO wählt den Treiber über eine eigene ICD-Datei für diesen Prozess. Alle übrigen Anwendungen behalten ihre Treiberauswahl. Auf dem PC startet Play! direkt mit Desktop-OpenGL.

### Optionaler PS2-Grafiktest

Führe diesen Test aus dem vollständigen Git-Checkout aus. Er verwendet `android/native/libretro.h`, die beiden eigenen PS2-Programme Funkfeuer und Blitzlicht aus `retro/` und den geprüften Play!-Kern des jeweiligen OS-Baus. Es werden weder ein Bildschirm noch Sony-Firmware oder andere Spiele benötigt. Übergib das Verzeichnis der vertrauenswürdigen, fertig gebauten Laufzeit. Der Test lädt native Bibliotheken daraus.

Für den PC genügen auf einem x86-64-Linux-System Python 3, ein C-Compiler und die Entwicklungsdateien für EGL und OpenGL. Der zweite Aufruf prüft die ARM64-Ausgabe auf Zink mit dem Vulkan-Softwaretreiber Lavapipe. Er benötigt zusätzlich Clang und LLD 19, `qemu-aarch64` und das noch vorhandene Bausystem für ARM64. Verwende dafür einen lokalen Build ohne `ZOCKO_CI_TRIM=1`.

```sh
python3 -B os/retro-runtime/check_play.py /work/x86_64/opt/zocko-retro
python3 -B os/retro-runtime/check_play.py /work/aarch64/opt/zocko-retro \
  --arch aarch64 --sysroot /work/retro-runtime/sysroot-aarch64 --zink
```

Der Test prüft SHA-256 und Dateigröße des Kerns, fordert einen OpenGL-Core-Kontext über EGL an und zählt mehrfarbige Bilder und Controller-Abfragen für beide Programme. Das bestätigt die Ausgabe mit einem Testprogramm als Libretro-Frontend. Die Darstellung über RetroArch mit X11, der Broadcom-Treiber, reale Controller und die Bildrate auf dem Pi benötigen weiterhin einen Gerätetest.

## Xbox und Xbox 360 auf ARM64

Der Desktop-Build von RetroArch für den Pi enthält neben OpenGL den Vulkan-Treiber für X11. Für die mitgelieferten und geprüften ARM64-Kerne xemu und Xenia Edge wählt das Startskript den Broadcom-Treiber über `VK_DRIVER_FILES`. Das Profil `xbox-vulkan.cfg` aktiviert Vulkan mit dem X11-Kontext `vk_x`. Die vorhandenen Konfigurationsdateien für Controller, Systemverzeichnis, Spieloptionen und Speicherstände bleiben Teil des Aufrufs. Die GLES3-Laufzeit für N64 und der PC-Build bleiben unverändert.

Das Xbox-Profil schaltet Fensterrahmen und Titelleiste bereits vor der ersten Vulkan-Bildausgabe ab. Andernfalls kann Openbox bei 1280 × 720 zunächst nur 1278 × 697 Bildpunkte für das Spiel melden. Das Vollbild folgt der in ZOCKO gewählten Ausgabeauflösung. Die Einstellung 1× im Spielprofil betrifft die interne Auflösung des Emulators und lässt die HDMI-Auflösung unverändert.

Die Laufzeit enthält unter anderem die glibc-Varianten von LZ4, Fontconfig, FreeType, libepoxy, libusb und libsamplerate. Die Pakete stammen wie der Vulkan-Loader und der Broadcom-Treiber aus dem geprüften Debian-13-Index. Die tatsächliche Kompatibilität des Spiels mit dem ARM64-Kern und der GPU ist separat zu prüfen.

Nach einem ARM64-Build auf x86-64 lässt sich der Treiberumfang mit QEMU ohne ROM, Firmware oder angeschlossene Grafik prüfen. Der Eintrag für Vulkan sollte `yes` anzeigen.

```sh
rt=/work/aarch64/opt/zocko-retro
qemu-aarch64 "$rt/lib/ld-linux-aarch64.so.1" --inhibit-cache --library-path "$rt/lib" "$rt/retroarch" --features
```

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
