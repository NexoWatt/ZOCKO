# ZOCKO Game Engine 1.0 im ARM64-Systemabbild

Der normale Aufruf von `os/build.sh` führt die Offline-Tests aus. Im Pi-Zweig ruft `os/stage.py` anschließend den Baustein `runtime.py` auf. Die PC-Fassung bleibt unverändert. Der OS-Bau benötigt Python ab 3.11, CA-Zertifikate, einen Linux-Arbeitsordner mit Hardlinks und symbolischen Links sowie squashfs-tools. Diese Werkzeuge sind im OS-Baucontainer vorhanden.

## Bezug und lokaler Cache

Beim ersten Pi-Bau lädt das Skript das [offizielle Godot-Vorlagenarchiv 4.8-stable](https://github.com/godotengine/godot-builds/releases/download/4.8-stable/Godot_v4.8-stable_export_templates.tpz) per HTTPS. Für das temporäre Archiv werden zusätzlich rund 1,35 GB Platz im temporären Verzeichnis benötigt. Vor dem Lesen des ZIP prüft das Skript alle 1.351.038.273 Bytes gegen den SHA-256-Wert des Releases. Aus dem Archiv wird ausschließlich `templates/linux_release.arm64` verwendet. Die Vorlage wird beim Bau nie ausgeführt.

| Objekt | SHA-256 |
| --- | --- |
| Vollständiges TPZ | `b8469c093e25fab3b78c8e3e12474cd962550116ba363eac7bb83adc9c730c78` |
| Ursprüngliche ARM64-Vorlage | `db7d7d06119746bfc039cf647f54cf751326271d172c1a9c668e74eaac99d15b` |
| Vorlage mit ZOCKO-Lader | `2f3b1e66480bdf89f96de6ae404b0d74becf577e111d4e46f521ead2830d9d81` |

In der geprüften ELF-Datei ändert sich ausschließlich der Pfad des Interpreters von `/lib/ld-linux-aarch64.so.1` auf `/opt/zocko-retro/ld-app`. Das ermöglicht den Einsatz der mitgelieferten Linux-Laufzeit. Quellstand und Lizenzhinweise stehen unter [Godot 4.8-stable](https://github.com/godotengine/godot/tree/4.8-stable) und in [Godot.txt](Godot.txt).

Nach dem Download speichert das Skript nur die angepasste Vorlage in `<Bauordner>/zge1-cache/godot-4.8-arm64`. Für den Offline-Bau dieser Komponente kann dort vorab eine der beiden geprüften ELF-Fassungen liegen. Eine falsche Dateigröße, Prüfsumme oder ein Symlink stoppt den Bau. Der Cache gehört außerhalb des Git-Verzeichnisses und der Zielpartition. Auf der Konsole findet kein Download der Laufzeit statt.

## Prüfung und Aktualisierung

Der Pfad `/usr/lib/zocko/zge1/` liegt im unveränderlichen Systembereich. Beide Startdateinamen bezeichnen denselben 68.216.816 Byte großen Inode. Die zugehörigen PCK-Links verweisen ausschließlich auf die festgelegten Titelverzeichnisse in der Datenpartition. Bis zur Installation des jeweiligen Spiels ist ein noch nicht auflösbares Linkziel vorgesehen. Im Systemabbild liegen nur Laufzeit, Links, der gemeinsame Regler und die Lizenzhinweise. Ein separater Eintrag im PC-Abbild wird als Fehler behandelt.

```bash
python3 -B os/zge/game/test_build.py
```

Der vollständige OS-Bau kontrolliert sowohl die vorbereiteten Dateien als auch die aus dem fertigen SquashFS gelesenen Dateien samt gemeinsamen Inode, Dateirechten und Linkzielen. Das geprüfte SquashFS ist identisch mit dem Systeminhalt der OTA-Datei. Die Größenprüfung der beiden 1.024-MiB-Systemslots bleibt unverändert. Bei einem Wechsel auf eine neue Godot-Fassung sind die Prüfsummen, die Lizenzhinweise, der ELF-Interpreter und die Kompatibilität der Spielpakete gemeinsam zu prüfen.
