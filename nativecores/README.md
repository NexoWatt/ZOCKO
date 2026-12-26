# ZOCKO · Native Android-Kerne

Das Verzeichnis enthält die Versionsliste und das Prüfprogramm für drei
unveränderte ARM64-Bibliotheken aus dem Libretro-Buildbot. Beim Bau der APK
wird nur ihr Dateiname geändert. Zur Laufzeit werden keine Kerne, ROMs,
Datenträgerabbilder oder Konsolen-BIOS-Dateien nachgeladen.

| System | APK-Datei unter `lib/arm64-v8a/` | Stand | Bildausgabe |
| --- | --- | --- | --- |
| PlayStation | `libpcsx_rearmed.so` | PCSX ReARMed r26 e18c574 | Software, HLE statt externer Firmware |
| Nintendo 64 | `libparallel_n64.so` | ParaLLEl N64 1.0 0cedd9f | Angrylion in Software |
| PlayStation 2 | `libplay.so` | Play! 0.77-22-gfcca0c4 | OpenGL ES 3.2, JIT erforderlich |

Ein HLE-Start ersetzt nicht jede BIOS-Funktion. Die Kompatibilität hängt
vom Spiel und der Geschwindigkeit des Zielgeräts ab. Die ELF-Segmente
sind für 16-KiB-Seiten ausgerichtet. Diese Prüfung belegt keine
Gerätekompatibilität und keine Bildrate.

## Offline bauen

Entpacke das zur ZOCKO-Version gehörende `ZOCKO-Android-Kerne.zip` in
einen separaten Ordner. Der Ordner enthält die drei archivierten Kerne
sowie die passenden Quelltextarchive, Prüfsummen und Lizenztexte.
Im ZOCKO-Projekt genügt dann beispielsweise

```sh
export ZOCKO_CORE_CACHE="$HOME/.cache/zocko/libretro"
mkdir -p "$ZOCKO_CORE_CACHE"
unzip -o ~/Downloads/ZOCKO-Android-Kerne.zip -d "$ZOCKO_CORE_CACHE"
python3 -B nativecores/prepare.py build/test/lib/arm64-v8a --cache "$ZOCKO_CORE_CACHE" --offline
```

Der Android-Build ruft dasselbe Prüfprogramm auf. Es akzeptiert nur die
in `cores.json` festgelegten SHA-256-Werte für ZIP und Bibliothek. Fehlt
eine ZIP-Datei und ist `--offline` nicht gesetzt, versucht es einen Abruf von
[Libretro](https://buildbot.libretro.com/nightly/android/latest/arm64-v8a/).
Dieser Server wird fortlaufend aktualisiert. Bei abweichenden Bytes bricht
der Build vor dem Kopieren der Bibliotheken ab. Verwende dann das passende
Kernarchiv. Aktualisiere die Prüfsummen nur nach Prüfung des neuen
Quellstands, der Lizenzen und der Tests.

## Quellstände und Weitergabe

| Archiv | Unveränderter Quellstand | Build-Dateien | Lizenz des Hauptprojekts |
| --- | --- | --- | --- |
| `pcsx-src.tgz` | [PCSX ReARMed](https://github.com/libretro/pcsx_rearmed/tree/e18c57469424764a191275868fa292da5899cb42) | `jni/Android.mk`, `jni/Application.mk` | GPL v2 |
| `parallel-src.tgz` | [ParaLLEl N64](https://github.com/libretro/parallel-n64/tree/0cedd9f78cc1a2d4bacb2727a2dc32e7b4ee4f66) | `jni/Android.mk`, `jni/Application.mk` | GPL v2 |
| `play-src.tgz` | [Play!](https://github.com/jpd002/Play-/tree/fcca0c4ad8dc6cbc4f182194a067247a9c564f7c) | `build_retro/android_build.sh` | BSD-2-Clause |

Die Archive enthalten die jeweiligen Upstream-Projekte und ihre
Build-Dateien. Für Play! die im Quellbaum verzeichneten Git-Submodule
ebenfalls am angegebenen Stand auschecken. Die fertigen Bibliotheken
stammen aus dem Buildbot. Die Quellstände wurden anhand der eingebetteten
Revisionsangaben zugeordnet. Ein eigener bitidentischer Nachbau ist
nicht nachgewiesen. Die Lizenztexte für die APK stehen im Projekt unter
`third-party/libretro-*.txt` und im Kernarchiv. Biete bei der Weitergabe
der APK auch die zu genau dieser Fassung gehörenden Quellen an.

Mit folgendem Befehl erzeugst du das Kernarchiv aus einem vollständigen
Cache neu. Ohne `--offline` werden fehlende Quellen vom jeweiligen
GitHub-Quellstand abgerufen und ebenfalls anhand ihrer Prüfsummen geprüft.

```sh
python3 -B nativecores/prepare.py build/test/lib/arm64-v8a --cache "$ZOCKO_CORE_CACHE" --offline --bundle build/ZOCKO-Android-Kerne.zip
```

## Tests im ZOCKO-Quellbaum

`python3 -B nativecores/check.py --cache "$ZOCKO_CORE_CACHE"` kontrolliert
die Bibliotheken offline und weist einen absichtlich veränderten Cache zurück.

Optional lässt sich der unveränderte native Adapter `android/native/player.c`
auf einem Linux-x86-64-Buildrechner mit dem Android NDK, QEMU im User-Modus
und einer lokal eingerichteten ARM64-Bionic-Testumgebung prüfen. Das
Testverzeichnis enthält `system/bin/linker64` und `system/lib64` einer
passenden AOSP-Umgebung. Diese Dateien sind nicht Teil des Archivs.

```sh
python3 -B nativecores/check.py --bionic /pfad/zur/android-testumgebung \
  --ndk "$ANDROID_NDK_HOME" --qemu qemu-aarch64 --cache "$ZOCKO_CORE_CACHE"
```

Der Test nutzt die vier ZOCKO-Programme und ein eigenes Testbild für das
N64. `probe_n64.py` erzeugt das Bild per MIPS-Programm ohne fremden Startcode.
Für PS1 und N64 prüft der Test Bilddaten, für PS1 auch Audioausgabe.
Für PS2 prüft er das Laden der ELF-Datei, die Anbindung des Arbeitsthreads
an eine simulierte Java-VM und die Anforderung von GLES 3.2.
Eine Prüfung der Android-Bildausgabe über EGL, der Touchbedienung und der
Leistung auf einem echten Handheld bleibt erforderlich.
