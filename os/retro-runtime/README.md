# Zusätzliche RetroArch-Laufzeit

Die Alpine-Version bleibt erhalten. Der Aufruf `/usr/local/bin/zocko-retro -L /pfad/zum/kern.so /pfad/zum/spiel` startet eine zweite RetroArch-Version mit dem glibc-Lader unter `/opt/zocko-retro`. Ausschließlich dieser Prozess erhält die zusätzlichen Bibliothekspfade und die Mesa-Treiber. Er verwendet die bestehende Konfiguration für X11, OpenGL, PulseAudio und udev. Installiert werden keine eigenen Dienste, Spiele, ROMs oder BIOS-Dateien. Die Kerne werden separat verwaltet. Nur vertrauenswürdige Kerne starten, sie können beliebigen nativen Code ausführen.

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
