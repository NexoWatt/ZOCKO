# ZOCKO Game Engine 1.1 für PC und Raspberry Pi 5

`os/build.sh` führt zuerst die Offline-Tests aus. Anschließend bindet `os/stage.py` pro Systemabbild ausschließlich die passende Godot-Laufzeit ein. PCs mit Intel- und AMD-Prozessoren teilen sich die x86-64-Ausgabe. Der Pi 5 verwendet ARM64. Die Grafikprofile wählt die Engine auf der Konsole. Die Schnittstelle der Spielpakete bleibt bei ABI 1.

Der OS-Bau benötigt Python ab 3.11, CA-Zertifikate, einen Linux-Arbeitsordner mit Hardlinks und symbolischen Links, binutils und squashfs-tools. Diese Werkzeuge sind im OS-Baucontainer vorhanden.

## Bezug und lokaler Cache

Beim ersten Bau lädt das Skript das [offizielle Godot-Vorlagenarchiv 4.8-stable](https://github.com/godotengine/godot-builds/releases/download/4.8-stable/Godot_v4.8-stable_export_templates.tpz) per HTTPS. Für das temporäre Archiv werden zusätzlich rund 1,35 GB Platz benötigt. Vor dem Öffnen des ZIP prüft das Skript alle 1.351.038.273 Bytes gegen den SHA-256-Wert des Releases. Aus dem Archiv entnimmt es ausschließlich `templates/linux_release.x86_64` und `templates/linux_release.arm64`. Beide Vorlagen bleiben während des Baus unausgeführt.

| Objekt | SHA-256 |
| --- | --- |
| Vollständiges TPZ | `b8469c093e25fab3b78c8e3e12474cd962550116ba363eac7bb83adc9c730c78` |
| Ursprüngliche x86-64-Vorlage | `b82e14a8372e07ac58abf333459175bbe2c156e2c66258390dcc7adb4900a535` |
| x86-64 mit ZOCKO-Lader | `77e938a3972b53b277f6a0a8cab425cdb005b2331aa8081b81016ac218c7cee2` |
| Ursprüngliche ARM64-Vorlage | `db7d7d06119746bfc039cf647f54cf751326271d172c1a9c668e74eaac99d15b` |
| ARM64 mit ZOCKO-Lader | `2f3b1e66480bdf89f96de6ae404b0d74becf577e111d4e46f521ead2830d9d81` |

Das Skript prüft den ELF64-Architekturcode und den Programmeintrag PT_INTERP. Auf dem PC ersetzt es `/lib64/ld-linux-x86-64.so.2`, auf dem Pi `/lib/ld-linux-aarch64.so.1` durch `/opt/zocko-retro/ld-app`. Es füllt den verbleibenden Platz mit Nullbytes auf. Die Dateigröße bleibt gleich. Der abschließende SHA-256-Vergleich prüft das gesamte Programm. Quellstand und Lizenzhinweise stehen unter [Godot 4.8-stable](https://github.com/godotengine/godot/tree/4.8-stable) und in [Godot.txt](Godot.txt).

Damit ein Download beide Architekturen versorgt, speichert das Skript die angepassten Vorlagen im Bauordner unter `zge1-cache/godot-4.8-x86_64` und `zge1-cache/godot-4.8-arm64`. Für den Offline-Bau dieser Komponente kann dort vorab jeweils eine der beiden geprüften ELF-Fassungen der Zielarchitektur liegen. Eine falsche Dateigröße, Prüfsumme oder ein Symlink stoppt den Bau. Der Cache gehört außerhalb des Git-Verzeichnisses und der Zielpartition. Auf der Konsole findet kein Download der Laufzeit statt.

## Prüfung und Aktualisierung

Der Pfad `/usr/lib/zocko/zge1/` liegt im unveränderlichen Systembereich. Beide Startdateinamen bezeichnen denselben Inode mit 75.827.976 Byte auf dem PC bzw. 68.216.816 Byte auf dem Pi. Die zugehörigen PCK-Links verweisen ausschließlich auf die festgelegten Titelverzeichnisse in der Datenpartition unter `zocko-native/x86_64` bzw. `zocko-native/aarch64`. Bis zur Installation des jeweiligen Spiels ist ein noch nicht auflösbares Linkziel vorgesehen. Im Engine-Verzeichnis liegen nur Laufzeit, Links, der gemeinsame Regler und die Lizenzhinweise.

```bash
python3 -B os/zge/game/test_build.py
python3 -B os/retro-runtime/test_runtime.py
```

Der vollständige OS-Bau kontrolliert sowohl die vorbereiteten Dateien als auch die aus dem fertigen SquashFS gelesenen Dateien samt gemeinsamen Inode, Dateirechten und Linkzielen. Er prüft die dynamischen Bibliotheksanforderungen der Vorlage sowie die Treiber für Intel (iris) und AMD (radeonsi) im PC-Abbild bzw. V3D im Pi-Abbild. Der Test auf echter Hardware bleibt erforderlich.

Das geprüfte SquashFS ist identisch mit dem Systeminhalt der OTA-Datei. Die Größenprüfung der beiden 1.024-MiB-Systemslots bleibt unverändert. Bei einem Wechsel auf eine neue Godot-Fassung sind die Prüfsummen, die Lizenzhinweise, der ELF-Interpreter und die Kompatibilität der Spielpakete gemeinsam zu prüfen.
