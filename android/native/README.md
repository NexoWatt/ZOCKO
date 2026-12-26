# Integrierter Konsolenspieler für Android

Die Android-App startet PlayStation, PlayStation 2 und Nintendo 64 in einem eigenen Prozess der ZOCKO-APK. Das Gerät braucht ARM64 und OpenGL ES 3.0, für Play! mindestens OpenGL ES 3.2 und JIT-Unterstützung. Die drei Kerne und die Herkunft ihrer Quellen stehen in der [Kernübersicht](../../nativecores/README.md).

## Steuerung

| Funktion | Touch | Controller |
| --- | --- | --- |
| Pause öffnen und schließen | Pause oder Weiterspielen | Zurück, Menü oder Start und Select zusammen |
| Figuren bewegen | Steuerkreuz oder linker Stick | Steuerkreuz oder linker Stick |
| PlayStation-Aktionstasten | ×, ○, □, △ | A, B, X, Y bei Xbox-Anordnung |
| PlayStation-Schultertasten | L1, R1, L2, R2 | LB, RB, LT, RT |
| Nintendo 64 | A, B, Z und rechter Stick für C | A, X oder B für die B-Taste, LT für Z und rechter Stick für C |

Unter **Pause → Touch ausblenden** verschwindet das virtuelle Gamepad. Die Pausentaste bleibt erreichbar. Der Spieler verarbeitet einen gemeinsamen Satz Eingaben für Spieler eins.

## Speichern und beenden

* **Pause → Speichern** ersetzt den letzten Schnellspeicherstand für diesen Eintrag nach vollständigem Schreiben. **Laden** setzt das Spiel dort fort. Verwende die spielinternen Speicherfunktionen zusätzlich. Ein Update des Kerns kann ältere Schnellspeicherstände unbrauchbar machen.
* ZOCKO sichert vom Kern bereitgestellten Modul- und Speicherkarteninhalt etwa alle 30 Sekunden, beim Pausieren und beim Beenden. Play! verwaltet seine Speicherkarten selbst. Die Dateien stehen im privaten App-Ordner unter `retro/saves/<gameId>/`. Die Originaldatei bleibt unverändert. Neu importierte Einträge können eine andere ID erhalten.
* **Titelbild setzen** speichert die aktuelle Szene ohne Bedienelemente als `cover.jpg` mit 384 × 288 Pixeln. Fehlt das Bild, versucht ZOCKO beim regulären Beenden eine Aufnahme. Die Bilder bleiben auf dem Gerät.
* **Zurück zu ZOCKO** beendet das Spiel. Der separate Prozess schließt den Kern und gibt seine Grafik- und Audioressourcen frei. Beim Löschen der App-Daten gehen auch die lokalen Spielstände verloren.

## Bauen und prüfen

Der reguläre Android-Build ruft `android/native/build.sh` auf. Zum separaten Bauen der Schnittstelle mit Android NDK r27d im Projektverzeichnis ausführen

```sh
export ANDROID_NDK_HOME="$ANDROID_HOME/ndk/27.3.13750724"
bash android/native/build.sh build/test/lib/arm64-v8a
```

Der optionale Linux-Test verwendet die gleichen C-Dateien für Eingaben, Speichern und Grafik. Er führt vier ZOCKO-Spiele und ein selbst erzeugtes N64-Testprogramm jeweils 180 Frames lang aus. Er prüft Bildinhalt, Eingabereaktion, Audiopuffer bei den PlayStation-Titeln, Wiederherstellen eines Spielstands und einen Austausch der Anzeigefläche. Das N64-Testprogramm zeigt drei Farbbalken ohne Ton.

Auf Linux x86-64 werden Python 3, ein C-Compiler, EGL- und GLES-Entwicklungsdateien sowie Mesa mit Software-Rendering benötigt. Im Cache liegen die geprüften Linux-Archive `pcsx_rearmed.zip`, `play.zip` und `parallel_n64.zip`. Die Option `--fetch` versucht fehlende Archive vom Libretro-Buildbot zu laden. Bei veränderten Nightly-Builds bricht der Test vor dem Laden des Kerns ab.

```sh
python3 -B android/native/tests/check.py --cache "$HOME/.cache/zocko/desktop-cores" --fetch --output build/screens
```

Die Desktop-Prüfung deckt weder die Android-Oberfläche noch die Grafiktreiber eines Handhelds ab. Der [ARM64-Test](../../nativecores/README.md) prüft weitere Teile der Android-Kerne. Für eine Gerätefreigabe auf echter Hardware zusätzlich Touch, Controller, Spielton, Wechsel in den Hintergrund und erneutes Starten mit gespeichertem Fortschritt prüfen.
