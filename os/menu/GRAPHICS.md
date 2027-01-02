# Grafik für einzelne Spiele in GALAXIO OS

Die Einstellungen gibt es seit ZOCKO OS 0.12.24.

Öffne im Spielprofil **Grafik für dieses Spiel**. GALAXIO zeigt die erkannte Hardware, das ausgewählte Profil und die Einstellungen für den nächsten Start an. Beende ein laufendes Spiel und starte es erneut über GALAXIO, damit die Änderungen greifen. Ein Start direkt aus dem geöffneten Steam-Client umgeht GALAXIOs Startoptionen.

**Automatisch** prüft beim Start erneut, welche Grafikeinheit, CPU, Speichermenge, Prozessorarchitektur und Bildschirmgröße verfügbar sind. Der Wechsel zwischen dem eingebauten Steam-Deck-Display und einem Fernseher wird dadurch berücksichtigt. **Leistung**, **Ausgewogen** und **Qualität** legen das Profil für diesen Titel fest. **Spielvorgabe** überlässt Auflösung und Bildfilter dem Spiel. Die Fokus-Pause für RetroArch und Dolphin bleibt aktiv. RetroArch verwendet dafür ein randloses Vollbildfenster. Mit **Automatisch** entfernst du die gespeicherte Auswahl.

## Was automatisch gewählt wird

- Bei fehlender Grafikbeschleunigung, weniger als vier CPU-Threads oder unter 3 GiB nutzbarem RAM beginnt GALAXIO mit **Leistung**. Das gilt auch, wenn die lokal gespeicherten Steam-Mindestanforderungen mehr RAM nennen, als das System meldet.
- Auf ARM64 wählt GALAXIO bei Steam, Dolphin und SuperTuxKart ebenfalls **Leistung**. Bei leichteren Spielen ist **Ausgewogen** möglich. Für automatische Startauflösungen ist die Breite auf dem Pi auf 1280 Pixel begrenzt.
- Bei ausgewählten leistungsstärkeren PC-Grafikkarten, mindestens sechs CPU-Threads und ausreichend RAM kann GALAXIO **Qualität** wählen. Ansonsten gilt **Ausgewogen**.
- Am Steam Deck LCD und OLED begrenzt **Automatisch** die Startauflösung unterstützter Spiele auf höchstens 1280 Pixel Breite, wenn ein externer Bildschirm als Hauptanzeige dient. Auf einem Fernseher mit 16:9 sind das 1280 × 720. Du kannst mit **Ausgewogen** oder **Qualität** höhere Auflösungen wählen. Die Bildwiederholrate und das Spieltempo der Emulatoren bleiben unverändert.
- Die Zielbreiten liegen bei höchstens 1280, 1600 oder 2560 Pixeln. GALAXIO erhält das Seitenverhältnis und berücksichtigt das primäre Display. Ein 1280 × 800 großes Steam-Deck-Display bleibt so bei 1280 × 800. Falls X11 keine Auflösung liefert, verwendet GALAXIO 1280 × 720 als vorsichtige Vorgabe.

Diese Regeln sind Startwerte. Sie messen keine Bildrate im Spiel und garantieren keine bestimmte Leistung. Nur Spiele mit passenden Startoptionen erhalten ein FPS-Ziel. Auf dem Pi oder bei knapper Leistung sind das im Profil **Leistung** höchstens 30 FPS, auf stärkeren PCs bis zu 120. **Ausgewogen** zielt auf bis zu 60 FPS und **Qualität** auf bis zu 120 FPS. Die erkannte Bildwiederholrate begrenzt diese Werte.

## Pi 5 und Mini-PC mit Intel J3455

GALAXIO verwendet auf dem Pi 5 den vorhandenen Mesa-Treiber mit V3D und lässt Linux den Arbeitsspeicher dynamisch verteilen. Es reserviert keinen festen Speicherblock für die Grafik. Prüfe unter **System → Konsole → Grafik & Leistung**, ob die Hardwarebeschleunigung aktiv ist und wie viele Hertz der Bildschirm anzeigt.

Für N64 und PSP prüft **Automatisch** beim Start unter anderem die Grafikbeschleunigung, mindestens vier CPU-Threads und 3 GiB nutzbaren RAM. Beim Pi 5 muss V3D erkennbar sein. Meldet das Gerät weniger als 768 MiB verfügbaren RAM oder mindestens 75 °C CPU-Temperatur, wählen die Emulatorprofile **Leistung**. Die Auswahl bleibt während des Spiels gleich. Bei Aussetzern hilft oft **Leistung** für diesen Titel. Probiere **Qualität** erst aus, wenn eine anspruchsvolle Szene mit gleichmäßigem Bild und sauberem Ton läuft.

**RetroArch-FPS anzeigen** zählt die Ausgabebilder des Frontends. Ein Spiel kann einzelne Bilder mehrmals anzeigen. Wähle zum Vergleich dieselbe Szene und prüfe auch Ton und Eingabeverzögerung. Die Anzeige lässt sich für einen Titel bis zum nächsten Neustart einschalten.

## Welche Einstellungen tatsächlich übergeben werden

| Startweg | Änderung beim Start |
| --- | --- |
| SuperTux, SuperTuxKart, OpenTTD | Auflösung über die jeweilige Kommandozeile |
| Pingus und The Battle for Wesnoth | Auflösung und FPS-Ziel |
| LÖVE-Spiele aus PortMaster und Luanti | VSync-Vorgabe für kompatible Mesa-OpenGL-Treiber. Leistung und Ausgewogen erlauben dem Spiel, den Standard zu ändern. Qualität fordert synchronisierte Ausgabe an. Das Spiel wählt die Auflösung. |
| Dolphin | Interne Auflösung abhängig von Profil und Bildschirm, maximal 1×, 2× oder 4×. Auf Pi 5 und J3455 automatisch 1×. Dolphin wartet beim Start auf bekannte Shader. Neue Effekte können beim ersten Auftreten weiterhin ruckeln. MSAA und SSAA bleiben aus. Ausgewogen und Qualität verwenden 2× bzw. 4× anisotrope Filterung. |
| PPSSPPQt | Interne Auflösung bis 1×, 2× oder 4×, Vollbild und je nach Profil keine, 4× oder 8× anisotrope Filterung. Bei ausreichender Reserve automatisch bis 2× Auflösung auf Pi 5 und J3455. In dieser Sitzung speichert PPSSPP keine Einstellungsänderungen. Für Änderungen im Emulator wähle **Spielvorgabe**. Spielstände bleiben auf demselben Memory Stick. |
| Play! (PS2) | Je nach Bildschirm bis 1×, 2× oder 4× interne Auflösung. Auf dem Pi automatisch 1×. Qualität aktiviert den bilinearen Filter. Das Profil gilt für die Sitzung. |
| Xbox auf dem Pi 5 | xemu über Vulkan startet automatisch mit einfacher Auflösung. Qualität erlaubt bis zu 2×. |
| Xbox 360 auf dem Pi 5 | Xenia Edge mit Vulkan und 1×. Automatisch und Leistung fragen bei unterstützten Spielen 848 × 480 an, Ausgewogen und Qualität 1280 × 720. Das Spiel kann die Vorgabe ignorieren. |
| N64 mit Mupen64Plus-Next | 320 × 240, 640 × 480 oder 960 × 720 im Format 4:3. Auf Pi 5 und J3455 automatisch bis 640 × 480. Andere PCs behalten bei ausreichender Leistung ihre Kerneinstellung bei. |
| PS1 mit PCSX-ReARMed | Bis 2× für niedrige Auflösungen. Externe EXE-Dateien bleiben bei der Kerneinstellung. Für Sternwache und Schaltwerk ist 2× über Qualität verfügbar. |
| Nintendo DS | DeSmuME mit zwei Threads, in Qualität 512 × 384. melonDS kann mit Ausgewogen und Qualität einen eigenen Renderthread verwenden. |
| SNES mit bsnes | Scharfe Pixel. Qualität rendert Mode-7-Szenen in 2×. |
| Dreamcast mit Flycast | Je nach Profil 640 × 480, 800 × 600 oder 960 × 720. Auf dem Pi automatisch 640 × 480. |
| Weitere RetroArch-Kerne und Mednafen | Bei Leistung ganzzahlige Skalierung, bei Ausgewogen scharfes Bild mit beibehaltenem Seitenverhältnis und bei Qualität ein weicherer Filter. Eigene Core-, Modul- und Spielprofile können Vorrang haben. |
| Steam auf PC und Pi | Bekannte Titel bekommen Startoptionen für Source, Unity, Unreal oder OpenTTD. Für weitere installierte Titel prüft GALAXIO die Steam-Bibliothek auf typische Unity- oder Unreal-Dateien. Ohne eindeutige Zuordnung erscheint eine Empfehlung für die Einstellungen im Spiel. |
| Windows-EXE über Wine | Virtueller Desktop im eigenen Wine-Profil des Spiels und FPS-Ziel für kompatible DXVK-Versionen. WineD3D nutzt das DXVK-Limit nicht. |

Bei Emulatoren verändert GALAXIO das Spieltempo nicht. Steam, Proton und FEX müssen für den Titel und die Hardware geeignet sein. Spiele können Optionen ignorieren oder ihre eigenen Einstellungen behalten. Die GALAXIO-Auswahl entfernt keine vom Spiel selbst gespeicherten Werte.

## Technische Hinweise

Die Auswahl pro Spielkennung liegt in `~/.config/zocko/game-graphics.json`. Hardwaredaten, ROM-Pfade, Konten und Startbefehle werden dort nicht gespeichert. Temporäre Emulatoroptionen liegen im privaten Laufzeitverzeichnis der Sitzung. Die Grafikeinrichtung ändert weder den X11-Desktop noch die Systemkonfiguration. Das Spiel selbst kann im Vollbild einen anderen Anzeigemodus verwenden.

Die Erkennung nutzt den aktiven Steam-Client und dessen registrierte Bibliotheken. GALAXIO prüft die App-ID und den Installationsstatus. Bei Unity werden Player-Bibliothek, passendes Programm und Spieldaten benötigt. Bei Unreal werden der Engine-Ordner, eine passende Shipping-Datei und der Datenordner geprüft. Die Suche ist auf 256 Einträge im Installationsordner begrenzt. GALAXIO folgt dort keinen symbolischen Links und startet keine Erkennungsprogramme aus dem Spielordner. Die Kommandozeile verwendet ausschließlich fest hinterlegte Optionen und berechnete Zahlenwerte.

Die Umsetzung orientiert sich an [Dolphin 2606a](https://github.com/dolphin-emu/dolphin/blob/2606a/Source/Core/Core/Config/GraphicsSettings.cpp), [PPSSPP 1.19.3](https://github.com/hrydgard/ppsspp/blob/v1.19.3/UI/NativeApp.cpp), [RetroArch](https://github.com/libretro/RetroArch/blob/master/docs/retroarch.6), [Mednafen](https://mednafen.github.io/documentation/mednafen.html), [Steam](https://help.steampowered.com/en/faqs/view/7d01-d2dd-d75e-2955) und [DXVK](https://github.com/doitsujin/dxvk/wiki/Configuration).

Die Offline-Tests laufen mit `python3 -B os/menu/test_game_graphics.py`. Sie prüfen Startbefehle, simulierte Geräte, den Umgang mit vorhandenen Einstellungen und die Erkennung in temporären Steam-Bibliotheken. Die tatsächliche Bildausgabe und Geschwindigkeit einzelner Spiele auf Pi 5 und Steam Deck müssen noch auf den Geräten geprüft werden.
