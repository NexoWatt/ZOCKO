# Zusätzliche Linux-Emulatoren für ZOCKO OS

Die jeweiligen Projekte behalten ihre Urheberrechte und Lizenzbedingungen. Für Spiele und separat benötigte Systemdateien gelten eigene Rechte. Dieses Verzeichnis enthält Erkennungsdaten und Lizenztexte. Es enthält keine Spiele.

## Quellpaket der öffentlichen Version

| Kern | Projekt und Mitwirkende | Quellstand | Lizenz laut Quellprojekt |
| --- | --- | --- | --- |
| a5200 | Petr Stehlik, zx81, Alekmaul, wavemotion-dave | [5ebcb90](https://github.com/libretro/a5200/tree/5ebcb901d46b49cee77bae03f047c72b9441c39b) | [GPL-2.0-or-later](https://github.com/libretro/a5200/blob/5ebcb901d46b49cee77bae03f047c72b9441c39b/License.txt) |
| DOSBox Pure | DOSBox Team, Psyraven | [e39497e](https://github.com/libretro/dosbox-pure/tree/e39497e7c2a32c67c26e6598dd14f6d58c384bfd) | [GPL-2.0-or-later](https://github.com/libretro/dosbox-pure/blob/e39497e7c2a32c67c26e6598dd14f6d58c384bfd/LICENSE) |
| Gearcoleco | Ignacio (Nacho) Sánchez | [d3b027e](https://github.com/drhelius/Gearcoleco/tree/d3b027ec4f739e9355f0624382100811750472c0) | [GPL-3.0-or-later](https://github.com/drhelius/Gearcoleco/blob/d3b027ec4f739e9355f0624382100811750472c0/LICENSE) |
| PCSX ReARMed | [PCSX-Team, notaz und weitere Mitwirkende](licenses/PCSX-ReARMed.txt) | [e18c574](https://github.com/libretro/pcsx_rearmed/tree/e18c57469424764a191275868fa292da5899cb42) | [GPL Version 2](https://github.com/libretro/pcsx_rearmed/blob/e18c57469424764a191275868fa292da5899cb42/COPYING) |

Das Quellpaket enthält die unveränderten Quellarchive der mitgelieferten Kerne aus dieser Tabelle. Die Auswahl steht in `SHA256SUMS`. Die Lizenztexte liegen unter [GPL Version 2](licenses/GPL-2.txt), [GPL Version 3](licenses/GPL-3.txt) und [LGPL Version 2.1](licenses/LGPL-2.1.txt). Die [zusätzlichen Hinweise](licenses/Linux-cores.txt) betreffen unter anderem die freie Atari-OS-Alternative von Avery Lee, die libretro-API, die Audio-Bibliotheken und miniz. Bei DOSBox Pure gilt für den mitgebauten [OPL-MIDI-Treiber aus ScummVM](https://github.com/libretro/dosbox-pure/blob/e39497e7c2a32c67c26e6598dd14f6d58c384bfd/src/gui/midi_opl.h) die GPL ab Version 3. ZOCKO verteilt die kombinierte Bibliothek unter der GPL Version 3. Gearcoleco benötigt gesonderte Firmware seines Zielsystems. Die Quellarchive enthalten weitere Angaben der Autoren in den einzelnen Dateien.

### Unter Linux nachbauen

Für PCSX ReARMed verwendet das Skript `Makefile.libretro` im Hauptverzeichnis, auf ARM64 mit dem dynamischen Übersetzer ari64 und auf x86-64 mit Interpreter und SSE2. Das mitgelieferte HLE ersetzt fehlende BIOS-Funktionen. Ein eigenes BIOS kann bei manchen Spielen die Kompatibilität verbessern. ZOCKO liefert keine PlayStation-Firmware mit.

Entpacke das Quellpaket in ein neues Verzeichnis. Verwende auf der Zielarchitektur GNU Make, GCC, G++, Git, die Entwicklungsdateien der C-Bibliothek, Binutils, tar, gzip und sha256sum. Führe im entpackten Verzeichnis `sh build-linux.sh` aus. Das Skript kontrolliert die Prüfsummen, entpackt die Quellen und erzeugt die Kerne in `built/`. Es installiert nichts. Compiler, Bibliotheken, Build-Pfade und Zeitstempel können die erzeugten Dateien beeinflussen.

Für die öffentlichen Abbilder verwendet ZOCKO Clang und LLD 19 mit den Debian-13-Entwicklungspaketen aus `os/retro-runtime/build.py`. Nach dessen Lauf lautet der entsprechende Aufruf `sh build-linux.sh aarch64 /absoluter/pfad/retro-runtime/sysroot-aarch64` für den Raspberry Pi. Ersetze beide Vorkommen von `aarch64` durch `x86_64` für den PC. Die Makefiles liegen für a5200 und DOSBox Pure im Wurzelverzeichnis und für Gearcoleco unter `platforms/libretro/`. Die eigenen Builds liegen unter `/opt/zocko-retro/cores/`. Die Datei `bundled.json` dort enthält ihre Größen und SHA-256-Werte.

Wer das öffentliche Abbild anbietet, stellt das zugehörige Quellpaket beim gleichen Release bereit. `python3 os/extra-cores/opensource.py Quellen.zip` erzeugt es aus den festgelegten Quellständen. Das Skript prüft die Archive vor dem Verpacken und führt keine Programme aus den heruntergeladenen Quellen aus.

### PS1 ohne BIOS prüfen

Nach einem nativen Bau in einem neuen Verzeichnis prüft `check_pcsx.c` die beiden ZOCKO-Spiele aus `web/starter.zip`. Übergebe die entpackten PS-X-Programme direkt an den Test. Der Test zählt 125 Bildaufrufe, sendet einen Tastendruck auf Kreuz und prüft auf einen Bildwechsel und Audiodaten. Die Leistung der Grafikausgabe und echte USB-Geräte prüft er nicht.

```sh
set -e
cc -O2 -I built/pcsx_rearmed.*/deps/libretro-common/include check_pcsx.c \
  "$PWD/built/pcsx_rearmed_libretro.so" -o check_pcsx
mkdir leeres-verzeichnis
cd leeres-verzeichnis
../check_pcsx /pfad/zu/ZOCKO/ROMs/psx/sternwache.exe
../check_pcsx /pfad/zu/ZOCKO/ROMs/psx/schaltwerk.exe
```

## Mitgelieferter PS2-Kern Play!

Die Linux-Abbilder und Systemupdates enthalten Play! 0.77-22-gfcca0c4 von Jean-Philip Desjardins und Mitwirkenden. Der Build übernimmt die Linux-Bibliothek des Libretro-Buildbots unverändert. Er prüft ihre Größe und SHA-256-Prüfsumme, die Zielarchitektur, Libretro-Funktionen und Bibliotheken. Die genannten Prüfsummen in [provenance.json](provenance.json) beziehen sich auf die Einträge unter `play`. Auch bei geändertem ZIP-Zeitstempel muss die entpackte Bibliothek bytegenau passen.

Der [Quellstand mit Bauanleitung](https://github.com/jpd002/Play-/tree/fcca0c4ad8dc6cbc4f182194a067247a9c564f7c) verweist auf die zugehörigen Submodule. Die [Lizenz- und Urheberhinweise für Play! und eingebundene Bibliotheken](licenses/Play.txt) liegen im Quellpaket und unter `/opt/zocko-retro/licenses/Play.txt` im System. Es sind keine Sony-Systemdateien enthalten.

## Mitgelieferte Xbox-Kerne für den Raspberry Pi 5

Das Pi-5-Abbild und die zugehörigen Updates enthalten beide experimentellen ARM64-Kerne im schreibgeschützten System. Sie brauchen keine Nachinstallation und gehören nicht zu den zwölf separat beziehbaren Retro-Kernen. Die Ausgabe und Geschwindigkeit hängen vom jeweiligen Spiel und der Vulkan-Unterstützung ab.

| Konsole | Kern und Quellstand | Lizenz des Hauptprojekts |
| --- | --- | --- |
| Xbox | [xemu 0.8.136-53, Libretro ba39f0c](https://github.com/WizzardSK/xemu-libretro/tree/ba39f0c272d970ffe3b82b47f65e2673fca9cd1f) | [GPL-2.0](licenses/GPL-2.txt) und [Hinweise zu QEMU](licenses/xemu.txt) |
| Xbox 360 | [Xenia Edge 20261208.0, Libretro b17420e](https://github.com/WizzardSK/xenia-libretro/tree/b17420e73889e3ce5ee33874195666d726643e5d) | [BSD-3-Clause](licenses/Xenia-Edge.txt) |

Der Systembau übernimmt die Bibliotheken vom [Libretro-Buildbot](https://buildbot.libretro.com/nightly/linux/aarch64/latest/). Die Vorgaben für die Zielarchitektur, Größe und SHA-256 beider Bibliotheken stehen in `XBOX_PINS` in [zocko_cores.py](zocko_cores.py). Bei der ersten Xbox benötigst du die eigenen Startdateien `mcpx_1.0.bin` und `bios.bin`. Das freie Festplattenabbild aus [xemu-dashboard v20260516-0955](https://github.com/xemu-project/xemu-dashboard/releases/tag/v20260516-0955) ist im xemu-Kern enthalten. Es stimmt laut SHA-256 mit dem veröffentlichten Dashboard-Abbild überein. Für dieses Projekt gilt die MIT-Lizenz, Copyright © 2025 Ryzee119. Die [vollständigen Hinweise](licenses/xemu-dashboard.txt) umfassen auch die Bibliotheken des Dashboards.

Wenn der Buildbot die geprüfte Fassung ersetzt, kann der Systembau beide ARM64-Kerne aus dem [signierten Pi-Update 0.12.17](https://github.com/NexoWatt/ZOCKO/releases/tag/v0.12.17) wiederherstellen. [stage.py](stage.py) prüft zuerst die Größe und SHA-256 des vollständigen Pakets. Danach liest `unsquashfs` nur die beiden Kernbibliotheken aus. Es gelten weiterhin die ursprünglichen Prüfsummen, Größen, ELF- und Abhängigkeitsprüfungen. Der gesonderte Befehl `--audit-xbox` prüft ausschließlich die aktuellen Buildbot-Dateien. Der Pi benötigt keinen zusätzlichen Download.

### Quellpaket und Nachbau

Die beiden GitLab-Archive für libffi und libslirp liegen unter [packaging-tools/xemu-sources](../../packaging-tools/xemu-sources/). Sie stammen unverändert aus dem [Quellpaket von 0.12.15](https://github.com/NexoWatt/ZOCKO/releases/download/v0.12.15/ZOCKO-OS-Quellen.zip) mit der signierten SHA-256-Prüfsumme `782dd9634f43818a15865c6ef24cfe242507c081b53d55042b75d1c576e651ec`. Die Endung von libffi entspricht jetzt der tatsächlichen bzip2-Kompression. Die einzelnen SHA-256-Prüfsummen in `xbox-sources.tsv` gelten weiter. Der Paketbau bricht bei fehlenden oder veränderten Dateien ab.

Im Begleitpaket `ZOCKO-OS-Quellen.zip` liegen die Quellen unter `RetroArch/Xbox-aarch64/`. Die Datei `Herkunft.tsv` nennt den jeweiligen Zielpfad, die Prüfsummen der Originaldatei und der beigepackten Datei, die Bezugsadresse und die Prüfsumme des zugeordneten ARM64-Kerns. [xbox_sources.py](xbox_sources.py) kontrolliert die bereitgestellten Bibliotheken und die beiden Quellarchive. Die Prüfdaten der weiteren Quellen stehen in [xbox-sources.tsv](xbox-sources.tsv). Bei den gefilterten Archiven entfallen fremde Maschinenfirmware für andere QEMU-Ziele, Windows-Hilfsprogramme, vorkompilierte Beispielbibliotheken, Testabbilder und Tonbeispiele. Die enthaltenen Quelltexte bleiben unverändert.

Für den Nachbau entpackst du das jeweilige Hauptarchiv in einen eigenen Ordner. Prüfe vorab die Dateiprüfsummen anhand der mitgelieferten und der veröffentlichten Prüfsummenlisten. Lies die Build-Skripte vor dem Einsatz in einer getrennten Build-Umgebung.

* **xemu** nutzt laut `.ci/libretro-linux.sh` Ubuntu 24.04. Zum Bau des Libretro-Ziels ohne die ausgelassenen PC-Firmwaredateien entferne in der obersten `meson.build` die Zeile `subdir('pc-bios')`. Übernimm aus dem Skript die Optionen für statische, positionsunabhängige Bibliotheken, das Konfigurationskommando für `i386-softmmu` und das Ninja-Ziel `xemu_libretro.so`. Unter `xemu/deps/` liegen GLib 2.80.0, libslirp 4.7.0, PCRE2 10.42 samt Meson-Patch, die Meson-Portierung von libffi sowie die Quellen von DSP56300 0.1.3 und des Dashboards. Die DSP-Bibliothek wird im Originalbau als statisches Archiv bezogen. Ihr Quellpaket enthält die Rust-Werkzeugversion und `Cargo.lock`. Die in GLib verwendeten PCRE2-Dateien gehören in dessen `subprojects/packagecache/`, libffi unter `subprojects/libffi/`. Für die statischen Grafikbibliotheken enthält `xemu/ubuntu-24.04/` die Ubuntu-Quellpakete zu glslang, SPIRV-Tools und SPIRV-Headers. Die weiteren Meson-Projekte aus `xemu/subprojects/` entpackst du jeweils ohne den äußeren Archivordner unter dem Namen der zugehörigen `.wrap`-Datei. Das xxHash-Archiv und der Meson-Patch gehören in `subprojects/packagecache/`.
* **Xenia Edge** verwendet laut `.gitlab-ci.yml` Ubuntu 22.04, Clang 21 und die C++-Standardbibliothek von GCC 14. Entpacke die Archive aus `xenia_edge/third_party/` ohne den äußeren Archivordner an die gleichnamigen Submodulpfade unter `third_party/`. Die beiden FidelityFX-Projekte enthalten die benötigten Shader-Header und Lizenztexte direkt. Die Auswahl der 33 Projekte und Revisionen folgt dem Git-Baum des angegebenen Commits und dem Linux-Bau der Pipeline. Dazu gehört der FFmpeg-Fork mit der Build-Konfiguration von Xenia. Die Build-Schritte sind `./xenia-build.py slang`, `./xenia-build.py fetchdata` und `./xenia-build.py build --config=Release --target=xenia-libretro`. Für die freien Ersatzschriften stehen die Erzeugungsanleitung in `tools/xtt-build.py` und die OFL-Hinweise in `assets/font/` und `assets/system_font/`.

Die Projekte und Abhängigkeiten enthalten weitere Lizenz- und Urheberhinweise. Die ursprüngliche Build-Umgebung ist nur teilweise dokumentiert. GLib nennt für libffi den veränderlichen Zweig `meson`. Dem Paket liegt die geprüfte Revision `83d0cfd00d7d37af4b4349511d29f1f0512621b3` bei. Auch die exakten Paketstände der beim Buildbot installierten Ubuntu-Bibliotheken sind nicht belegt. Für Werkzeuge, Rust-Abhängigkeiten und generierte Daten können weitere Downloads nötig sein. Ein bytegleicher Nachbau beider Kerne ist nicht bestätigt.

Der reguläre OS-Bau prüft die benötigten Laufzeitbibliotheken anhand der hinterlegten ELF-Abhängigkeiten. Für eine zusätzliche Prüfung der aktuellen Downloads gegen eine fertig gebaute ARM64-Laufzeit führe im Git-Checkout diesen Befehl aus.

```sh
python3 -B os/extra-cores/stage.py --audit-xbox /work/aarch64/opt/zocko-retro
```

Diese Prüfung lädt beide Archive in einen temporären Ordner. Sie prüft die Kerne mit `readelf`, führt sie nicht aus und entfernt die temporären Dateien wieder.

## Weitere geprüfte Downloadstände

Die folgenden Referenzen beschreiben die Linux-Dateien des [Libretro-Buildbots](https://buildbot.libretro.com/nightly/linux/). Sie dokumentieren auch einzeln beziehbare Kerne. Sie sagen nichts darüber aus, ob der betreffende Kern vorinstalliert ist. Für separat aus den OS-Paketen gebaute Kerne wie Mupen64Plus-Next gelten die Quellstände der jeweiligen OS-Paketrezepte.

| Kern | Projekt und Mitwirkende | Quellstand | Lizenz laut Quellprojekt |
| --- | --- | --- | --- |
| blueMSX | Daniel Vik | [75de53a](https://github.com/libretro/blueMSX-libretro/tree/75de53a3c851e1e951f09add6b59314cdf06b46b) | [GPL-2.0 / BSD / Freeware](https://github.com/libretro/blueMSX-libretro/blob/75de53a3c851e1e951f09add6b59314cdf06b46b/license.txt) |
| Caprice32 | Ulrich Doewich, dantoine | [53ad3c3](https://github.com/libretro/libretro-cap32/tree/53ad3c3757fb8a7db1e77188248414be21ae20a0) | [GPL-2.0-or-later](https://github.com/libretro/libretro-cap32/blob/53ad3c3757fb8a7db1e77188248414be21ae20a0/cap32/COPYING.txt) |
| Citra | Citra Emulation Project | [ffd1281](https://github.com/libretro/citra/tree/ffd1281b76c0bc1ef3f71c711eed8f2a2b8d1ad3) | [GPL-2.0-or-later](https://github.com/libretro/citra/blob/ffd1281b76c0bc1ef3f71c711eed8f2a2b8d1ad3/license.txt) |
| FinalBurn Neo | Team FBNeo | [463c546](https://github.com/libretro/FBNeo/tree/463c546b4d200d5c6b56139b1dd04a1cfea9ed4e) | [FBNeo / MAME (nicht kommerziell)](https://github.com/libretro/FBNeo/blob/463c546b4d200d5c6b56139b1dd04a1cfea9ed4e/src/license.txt) |
| Flycast | flyinghead | [b515623](https://github.com/flyinghead/flycast/tree/b515623c6a88a10b76417891119cbe5c02faee23) | [GPL-2.0](https://github.com/flyinghead/flycast/blob/b515623c6a88a10b76417891119cbe5c02faee23/LICENSE) |
| FreeIntv | David Richardson | [73d7dc8](https://github.com/libretro/FreeIntv/tree/73d7dc863e0cadc798c0cdf110901dd0a0ed8c36) | [GPL-2.0-or-later](https://github.com/libretro/FreeIntv/blob/73d7dc863e0cadc798c0cdf110901dd0a0ed8c36/LICENSE) |
| Fuse | Team Fuse | [17dc553](https://github.com/libretro/fuse-libretro/tree/17dc5532aa29448a764a922a1b99f57d5e308dde) | [GPL-3.0](https://github.com/libretro/fuse-libretro/blob/17dc5532aa29448a764a922a1b99f57d5e308dde/LICENSE) |
| Mupen64Plus-Next | m4xw, Hacktarux, gonetz, GLideN64 Contributors, Mupen64Plus Team | [8623e49](https://github.com/libretro/mupen64plus-libretro-nx/tree/8623e490a8773fcb6c10f424cebbdb0ac44e88ea) | [GPL-2.0](https://github.com/libretro/mupen64plus-libretro-nx/blob/8623e490a8773fcb6c10f424cebbdb0ac44e88ea/LICENSE) |
| Opera | trapexit, JohnnyDude, FreeDO team | [ad9d717](https://github.com/libretro/opera-libretro/tree/ad9d717a44076282f059830ddf52f716bbd844d2) | [FreeDO / LGPL (nicht kommerziell)](https://github.com/libretro/opera-libretro/blob/ad9d717a44076282f059830ddf52f716bbd844d2/LICENSE) |
| PicoDrive | notaz, fdave, irixxxx | [dbdec26](https://github.com/libretro/picodrive/tree/dbdec263599e9aed2a845899ee7e2c32ee74ef0c) | [MAME (nicht kommerziell)](https://github.com/libretro/picodrive/blob/dbdec263599e9aed2a845899ee7e2c32ee74ef0c/COPYING) |
| Play! | Jean-Philip Desjardins | [fcca0c4](https://github.com/jpd002/Play-/tree/fcca0c4ad8dc6cbc4f182194a067247a9c564f7c) | [BSD-2-Clause](https://github.com/jpd002/Play-/blob/fcca0c4ad8dc6cbc4f182194a067247a9c564f7c/License.txt) |
| PUAE | UAE Team | [cf9ae8b](https://github.com/libretro/libretro-uae/tree/cf9ae8b26fdb9a8c81f49cb4cc2345df9e758c53) | [GPL-2.0-only](https://github.com/libretro/libretro-uae/blob/cf9ae8b26fdb9a8c81f49cb4cc2345df9e758c53/COPYING) |
| ScummVM | SCUMMVMdev | [9ca9983](https://github.com/libretro/scummvm/tree/9ca99835452ed8a1c2ef22d6e30a4795e5417877) | [GPL-3.0-or-later](https://github.com/libretro/scummvm/blob/9ca99835452ed8a1c2ef22d6e30a4795e5417877/COPYING) |
| VICE x64 | VICE Team | [cd72607](https://github.com/libretro/vice-libretro/tree/cd72607de795d70fee50b77b8ada053c7847ef55) | [GPL-2.0-or-later](https://github.com/libretro/vice-libretro/blob/cd72607de795d70fee50b77b8ada053c7847ef55/COPYING) |

### Hinweise zu den Einzelprojekten

- [FBNeo](licenses/FBNeo.txt) und die einbezogene [historische MAME-Lizenz](licenses/MAME.txt) schränken die Verwendung ein. Die FBNeo-Lizenz verbietet Gewinnerzielung und Spendenaufrufe für Projekte, die den FBNeo-Quellcode nutzen. FBNeo ist kein Teil des öffentlichen Quellpakets.
- [PicoDrive](licenses/PicoDrive.txt) untersagt Verkauf und kommerzielle Nutzung. [Opera und FreeDO](licenses/Opera.txt) verlangen vollständige Nennung der Urheber und für kommerzielle Nutzung die Zustimmung der Rechteinhaber.
- Für [Fuse](licenses/Fuse-ROMs.txt) gelten besondere Bedingungen für die integrierten ROMs, unter anderem zur Hardware-Einbettung. Auch [VICE](licenses/VICE-COPYRIGHT.txt) und [Caprice32](https://github.com/libretro/libretro-cap32/tree/53ad3c3757fb8a7db1e77188248414be21ae20a0/cap32/rom) enthalten Systemdaten mit eigenen Rechten.
- [Play!](licenses/Play.txt) nennt in seiner eigenen Datei `License.txt` BSD-Bedingungen. Die dort aufgeführten Abhängigkeiten enthalten weitere Hinweise, darunter den Copyright-Vermerk der MPEG Software Simulation Group für `IEEE1180.cpp`.
- Siehe auch die gesonderten Angaben für [blueMSX](licenses/blueMSX.txt), [FreeIntv](licenses/FreeIntv.txt) und [ScummVM](licenses/ScummVM-COPYRIGHT.txt). Bei einer Weiterverteilung sind jeweils auch eingebundene Bibliotheken und Daten zu berücksichtigen.

## Herkunft der Prüfsummen

[provenance.json](provenance.json) beschreibt die externen Libretro-Downloads. Die Datei enthält für jede Architektur den Stand des Buildbot-Index, die ursprüngliche Bezugsadresse, Dateigrößen in Byte und getrennte SHA-256-Werte für ZIP und entpackte Bibliothek. Der Pfad `latest` wechselt regelmäßig. Nur ein übereinstimmender SHA-256-Wert identifiziert dieselbe Datei. Das Indexdatum ist für den vorliegenden Satz der 26. Dezember 2026, bei Gearcoleco für x86_64 der 27. Dezember.

Die Git-Kürzel aus beiden Architekturen wurden gegen die angegebenen Quellprojekte aufgelöst. DOSBox Pure meldet ausschließlich die Version 1.0-preview8. Der zugehörige Commit ist durch die [Libretro-Pipeline](https://git.libretro.com/libretro/dosbox-pure/-/pipelines/153710) und die übereinstimmenden Build-Zeitfenster dokumentiert. Wo eindeutig zugeordnet, verweist `build_url` auf den jeweiligen Linux-Build. Diese Nachweise dienen der Zuordnung und stellen keine Signatur der Binärdateien dar.

Die Projektnamen und Autorenangaben basieren auf den [Libretro-Core-Informationen](https://github.com/libretro/libretro-core-info/tree/949b1ff9db5ff6790e78c874c6a16dbe5cf3bb21) und den einzelnen Projekten. Weitere Referenzen liefern die [Build-Rezepte](https://github.com/libretro/libretro-super/tree/f5a7279ee6177c661fe351d9aff8d2ad9e2caa21) und die [Lizenzübersicht von Libretro](https://docs.libretro.com/development/licenses/). Maßgeblich sind die Lizenzen und Urhebervermerke der einzelnen Quellen.
