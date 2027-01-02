# GALAXIO OS · Testabbilder mit A/B-Updates

ZOCKO OS heißt jetzt **GALAXIO OS**. Ältere Abbilder und Updates tragen noch den Namen ZOCKO. Lass die Dateinamen, Ordner und Laufwerksbezeichnungen unverändert. Die folgenden Anleitungen nennen die neuen Menünamen. Auf älteren Geräten steht an diesen Stellen noch „ZOCKO“.

**Neu in 0.12.55** · Nach dem Update erscheint beim nächsten Start das goldene G von GALAXIO OS. Mit **Weiterspielen** kehrst du in die laufende Sitzung zurück. **Spiel beenden** fragt nach, bevor die Sitzung beendet wird. Darunter siehst du bis zu fünf zuletzt gespielte Titel und weiter unten die Cloud-Empfehlungen. Die Lupe öffnet die Suche.

**Bestehende Installation** · Installiere das signierte Beta-Update auf dem AK1 oder dem Raspberry Pi 5 über **System → Konsole → Softwareupdate**. Die Ordner, Lizenzen und Paketkennungen bleiben unverändert. Benenne weder Spiele noch USB-Verzeichnisse um. Der Updater prüft die GitHub-Projekt-ID vor dem Abruf der Release-Liste. Er prüft außerdem weiterhin die Updatesignatur.

**Seit 0.12.54** · Die Retro-Übersicht zählt die Spiele einmal pro Ansicht. Bei unveränderten Geräten behält das Menü die Controller-Zuordnung bei und liest Tasten und Sticks weiterhin bei jeder Abfrage. Die Hardwareanzeige vermeidet doppelte Abfragen. Auf dem AK1 prüft GALAXIO zusätzlich, ob der Bildschirm Stereo über Intel-HDMI unterstützt.

[Hardware Manager, automatische Spielprofile und HDMI-Ton am AK1](HARDWARE-MANAGER.md). Unter **System → Konsole → Hardware Manager** kannst du die Treiber prüfen und direkt die Softwareaktualisierung öffnen.

**Vor dem Update von 0.12.22 oder 0.12.23 auf dem Pi 5** · Wer Android im Hintergrund genutzt hat, sollte dort zuerst Spielstände sichern und sich abmelden. Die bisherige Umgebung lässt sich nach dem Update nicht mehr öffnen. Die Daten bleiben auf der Karte. [Hinweise zum Wechsel](android/README.md)

Beim ersten Start öffnet GALAXIO OS die Einrichtung der Eingabegeräte. Ab dem zweiten Start erscheint direkt die Spieleauswahl. Die normale Startfolge zeigt das GALAXIO-Logo und den Spielbildschirm. Der Hersteller des Geräts kann vorher einen eigenen Startbildschirm anzeigen. Die Systeme verwenden Alpine Linux 3.25, Xorg, Openbox und Chromium im Vollbild. Es gibt keine Desktop-Leiste, Benutzeranmeldung, dauerhaften Netzfreigaben oder SSH-Einrichtung. Die Firmware im EEPROM oder UEFI bleibt unverändert.

| Gerät | Datei | Start |
|---|---|---|
| Raspberry Pi 5 Modell B | `ZOCKO-OS-0.12.55-RPi5-arm64.img.xz` | microSD, Bildschirm zunächst an HDMI 0 |
| Raspberry Pi 5 Modell B · leere Karte ab 64 GB | `ZOCKO-OS-0.12.55-RPi5-arm64-ROMs-40GiB.img.xz` | [40 GiB für Windows und ROMs](card/README.md) |
| PC mit Intel- oder AMD-Prozessor, x86-64 | `ZOCKO-OS-0.12.55-PC-x86_64.img.zst` | USB-Stick über einmaliges Bootmenü, UEFI oder klassisches BIOS |

Die PC-Version enthält einen unsignierten EFI-Loader. Auf einem Gerät mit erzwungenem Secure Boot ist sie nicht startfähig. Auf x86-64 sind Mesa-Treiber für Intel, AMD und unterstützte NVIDIA-Grafikkarten (Nouveau und NVK) enthalten. Die Grafikausgabe und Funkchips hängen vom Treiber des Geräts ab. Proprietäre NVIDIA-Treiber sind nicht enthalten. Die kompakte PC-Ausgabe enthält passende Versionen der Intel-WLAN-Firmware und lässt Treiber für Kameras, TV-Karten, FireWire und spezielle Servergeräte aus. Wenn der WLAN-Chip nicht erkannt wird, verwende Ethernet. Für ARM-PCs und andere Pi-Modelle sind diese Abbilder nicht vorgesehen.

## Spielprofile und Diagnose

**System → Hilfe → Systemdiagnose → Treiber & Fehlerbericht** prüft unter anderem die PCI- und USB-Treiberbindung, HDMI-Ausgabe und Anzahl der Bluetooth-Adapter. Eine fehlende Bindung ist ein Hinweis. Ein gewählter Ausgang garantiert keinen hörbaren Ton. Die Zeitwerte beginnen beim Kernelstart und messen, wann die Anzeige bereit war und das Logo angefordert wurde. Die Zeit im BIOS ist darin nicht enthalten. Die Lüfterdrehzahl wird nur bei verfügbarem Messwert angezeigt.

Der Bericht enthält Messwerte und bis zu 32 Fehlerkategorien der Sitzung. Wähle **Auf USB speichern** und bestätige mit **Bericht speichern**. Ziel ist der Messordner `ZOCKO-MESSUNGEN/ASCHORBIT` auf dem verbundenen FAT- oder exFAT-Spielespeicher mit Ordner `ROMs`. War der Messordner inaktiv, schließt GALAXIO ihn anschließend wieder. Der Bericht enthält keine Kontonamen, Eingaben oder Geräteadressen. Es gibt keinen automatischen Upload.

**System → Spiele → Spielupdates** startet mit ausgeschalteter Automatik. Wähle lokale Pakete oder erlaube zusätzlich freigegebene Downloads. GALAXIO prüft im Startmenü nur installierte eigene Spiele. Voraussetzung sind eine neuere geprüfte Fassung für die Architektur, freier Platz und gegebenenfalls die passende Lizenz. Entwicklerpakete bleiben manuell. Beim Ausschalten der Automatik laufen begonnene Installationen zu Ende. Der Eintrag **Bibliothek neu laden** befindet sich ebenfalls hier.

**Spiele-Boost für diesen Titel** kann die Gerätevorgabe bei unterstützten lokalen Spielen einschränken. Der Temperaturschutz hat Vorrang. Das FPS-Limit für unterstützte Godot-Spiele und das Mesa-Overlay gelten ab dem nächsten Start. Das **Schnellmenü** über Home zeigt die verfügbaren Messwerte. Fehlende FPS bleiben offen. Jetstrom regelt die interne Auflösung im Automatikmodus nach den gemessenen Bildzeiten. Das HDMI-Signal bleibt unverändert.

## Cloud und Cover

**Cloud → Neuheiten** zeigt Xbox-Spielseiten, die Luna-Monatsauswahl und Beiträge von Xbox, Luna, GeForce NOW, Boosteroid, Antstream und Shadow, soweit die öffentlichen Seiten erreichbar sind. Beiträge können auf Englisch sein. Der Anbieterfilter grenzt die Auswahl ein. Die Liste sagt nichts über deinen eigenen Tarif oder die Spielbarkeit eines Titels aus.

Der erste Besuch der Cloud-Seite startet die Aktualisierung im Hintergrund. Danach prüft GALAXIO auf der Cloud-Seite und im Startmenü in Abständen von 15 Minuten, ob eine Quelle seit mindestens sechs Stunden nicht aktualisiert wurde. Nach einem Fehler wartet GALAXIO mindestens 15 Minuten. Der letzte Stand bleibt im Benutzerkonto des Geräts gespeichert. „Jetzt prüfen“ fragt den lokalen Stand ab und stößt fällige Abrufe an. „Automatisch aus“ beendet die regelmäßige Aktualisierung.

Die Startseite zeigt bei Kurvenwind, Bogenbucht und Wolkensaat kurze stumme Spielszenen. Reduzierte Bewegung deaktiviert die Vorschau. Zusätzlich kannst du eine eigene Aufnahme als Vorschau wählen. Über das Profilbild stehen acht lokale Avatare zur Verfügung.

Der Abruf verwendet öffentliche Seiten ohne Anmeldecookies. GALAXIO sendet dafür weder eine Spieleliste noch den Spielverlauf. Beim Laden der Bilder erhält der jeweilige Bilddienst die IP-Adresse und die angefragte Bildadresse. Die Startseite lädt bei eingeschalteter Automatik Bilder der öffentlichen Cloud-Empfehlungen. Bei ausgeschalteter Automatik verwendet sie vorhandene Bilder und Illustrationen. Zusätzliche Steam-Bilder für eigene Spiele sind standardmäßig aus. Lokale Cover und Illustrationen funktionieren auch ohne Internet.

## Quellstand und Lizenzen

Für GALAXIO OS 0.12.55 gilt [dieser Quellstand](https://github.com/NexoWatt/ZOCKO/tree/v0.12.55). Kipu & Taro ist ein eigenständiges Spiel mit eigenen Nutzungsbedingungen. Sein Quellcode ist nicht Teil dieses Archivs.

## Grafik und Takt am Raspberry Pi 5

Bei einer Neuinstallation gilt Werkstakt. Auf dem Pi 5 ist ZGE 0.4.3 für kompatible Spiele voreingestellt. Das gilt nach dem Update auch dann, wenn bisher keine Auswahl gespeichert war. Unter **System → Konsole → Videotreiber** bedeutet „Standard“ die Voreinstellung und „Gewählt“ deine gespeicherte Wahl. Bestehende Einstellungen haben Vorrang. Das Menü, nicht unterstützte Spiele und Cloud-Dienste nutzen die Systemgrafik. Messungen aus 0.4.0 bis 0.4.2 für dasselbe Mesa-Paket und Taktprofil sowie bestehende Sperren für einzelne Spiele bleiben erhalten. Nach einem unterbrochenen Treiberversuch bleibt der Werkstreiber vorgemerkt. Die Treiberwahl und der Dauerboost sind unabhängig voneinander.

**Leistungsanzeige** · Prüfe **System → Konsole → Videotreiber**. Bei einer früheren Werkswahl kannst du **GALAXIO Graphics Engine → Dauerhaft wählen** bestätigen. Starte ein lokales Spiel. Drücke auf Controller 1 beide Sticks **L3 + R3** zusammen für eine Sekunde und lass sie los. Wiederholen blendet das Fenster aus. Beim Wechsel ins Menü schließt es sich. Die erste Zeile zeigt den erkannten Treiber. Ein Strich bedeutet, dass ein Messwert fehlt. **V3D Render** zeigt die Auslastung der Render-Warteschlange des Pi in der letzten Sekunde. **V3D** ohne Zusatz verwendet den allgemeinen GPU-Wert, falls verfügbar. **Lüfter** meldet die Drehzahl, wenn der Pi ein Tachosignal bereitstellt. Die FPS zählen erfolgreiche Bildübergaben über EGL. **Bildabstand P95** zeigt, wie weit 95 % dieser Übergaben höchstens auseinanderliegen. Bei gleicher Szene und gleichem Takt sind kürzere Abstände besser. **Spitze** zeigt den längsten Bildabstand im letzten Messfenster. Ohne EGL können diese Werte fehlen. Unter **Videotreiber** erscheint auch der letzte erkannte Status der laufenden Konsolensitzung.

- **Kipu & Taro 1.7.0** und die integrierten LÖVE-Spiele wie **Mr. Rescue** und **Max Downforce** verwenden mit ZGE als Standard oder bei manueller ZGE-Wahl die EGL-Bildausgabe mit dem Mesa-Treiber des Systems. Das Menü meldet bei bestätigten Optimierungen **ZGE 0.4.3 · EGL**. Die Automatik bleibt für diese Spiele beim Werkstreiber, weil der 3D-Test nur den separaten Mesa-Build vergleicht.
- **KARDYRON**, **ASCHORBIT** und passende signierte Godot-Spiele nutzen die private ARM64-Laufzeit mit ZGE-Mesa und EGL. Auch die integrierte RetroArch-Laufzeit kann ZGE-Mesa nutzen. Der Bildschirm zeigt **ZGE 0.4.3**, **ZGE · Basis**, **Werkstreiber** oder **Treiber unbestätigt**. Der Menüeintrag „Gewählt“ gilt für kommende Spielstarts. Er bestätigt keine tatsächliche Aktivierung.
- Bei einem Absturz, einem erkannten Grafikfehler oder einer fehlenden Bestätigung startet der nächste Versuch mit dem Werkstreiber. Die Automatik sperrt den betroffenen Titel, bei der Standard- und Dauerwahl bleibt der Werkstreiber vorgemerkt. GALAXIO beendet kein laufendes Spiel und ändert den Takt dafür nicht. Sichtbare Grafikfehler ohne technische Fehlermeldung können unentdeckt bleiben. In diesem Fall den Werkstreiber selbst auswählen.

1. Unter **System → Konsole → Videotreiber → 3D-Test** **1080p testen** wählen. Nur dieser Kurztest ist für die Automatik erforderlich. **720p** ist optional und kann die Auswahl für Spiele mit diesem Ziel verfeinern. Der Test wechselt die Reihenfolge der drei Treibervarianten. Die Anzeige vergleicht die P95-Bildzeiten im selben Taktprofil. 7 ms bei ZGE gegenüber 10 ms beim Werkstreiber ergeben „30 % kürzer“. Die Render-FPS beziehen sich auf die Prüfszene. [Messverfahren](zge/3D-Test.md)
2. **Automatisch pro Spiel** nutzt die lokalen Messungen für die jeweilige Grafik-API und das Taktprofil. Unterstützt sind unter anderem die integrierte ARM64-RetroArch-Laufzeit und kompatible ASCHORBIT-Starts. Bei unklaren Ergebnissen bleibt der Werkstreiber aktiv. **Einmal**, **Dauerhaft** und **Werkstreiber** stehen weiterhin zur Wahl. Bildfehler bitte mit dem Werkstreiber gegenprüfen. Die Änderung gilt ab dem nächsten Spielstart.
3. Der optionale **Lasttest** zeichnet in 1080p oder 720p doppelt so viele Objekte. Für gleichzeitige CPU-Last gibt es im selben Dialog **CPU + GPU · 1080p**. Plane etwa fünf Minuten ein. Der [Kombitest](zge/3D-Test.md#kombitest) verlangt eine funktionierende Kühlung. Du kannst jederzeit **Test stoppen** wählen. Bei einem Abbruch steht in der Meldung, ob Temperatur, Drosselungsstatus oder freier RAM fehlen oder eine Warnung vorliegt. Eine fehlende Messung allein belegt keine Überhitzung. Die Ergebnisse sind kein Nachweis für Dauerstabilität.
4. Unter **System → Konsole → Übertaktung** kannst du drei Profile wählen. Bei **Ab erstem Spiel** startet der Pi für das erste unterstützte lokale Spiel oder einen externen Emulator einmal neu. Er prüft Zugriff und Verfügbarkeit erneut. USB-ROMs benötigen eine gespeicherte Wiederverbindung. Nach Spielende kehrst du ohne Neustart ins Menü zurück. Alle weiteren Spiele nutzen in dieser Sitzung denselben Takt. Eine frühere Wahl „Nur für Spiele“ entspricht „Ab erstem Spiel“.
5. Für einen längeren Test wähle **Dauerboost … → Einschalten & neu starten**. Das Profil gilt auch im Menü. Beim nächsten Einschalten nach einer erfassten sauberen Abschaltung lädt GALAXIO es nach einem zusätzlichen Startschritt wieder. Kein Spiel wird dabei automatisch geöffnet. Bei unbestätigtem Start, fehlenden Schutzwerten oder einem erkannten Stromausfall bleibt der Boost am nächsten normalen Start pausiert. Prüfe Kühlung und Stromversorgung und wähle erst dann **Boost fortsetzen …**. Mit **Ausschalten** setzt du die Wahl zurück.
6. **Festtakt …** fordert die gleichen Werte als Minimum und Maximum an, auch im Menü. Dies kann den Stromverbrauch im Leerlauf erhöhen. Der Start prüft beide Grenzen für CPU und V3D. Bestätigt die Firmware sie nicht, folgt ein Neustart mit Werkstakt. In diesem Fall unter **Übertaktung** den Grund prüfen. Für einen Wechsel aus dem laufenden Boost zuerst mit Werkstakt neu starten. Die Firmware darf bei einer Warnung weiterhin drosseln.
7. Alle drei Einstellungen bleiben bei Softwareupdates erhalten. Bei einer bewussten Rückkehr zu einer älteren Version ohne Festtakt wird das Profil als pausiert gespeichert. Bei beschädigter Taktwahl ist **Taktwahl zurücksetzen** verfügbar. Beim Wechsel aus 0.12.35 beende offene Spiele und wähle bei aktivem Spieltakt **Softwareupdate → Mit Werkstakt neu starten**. Öffne das Update danach erneut. Ab 0.12.36 gilt der unten beschriebene Ablauf.
8. **1080p testen**, **720p optional** und **Lasttest** starten direkt im aktuellen Taktprofil. Im aktiven Dauerboost bleibt der Takt auch nach dem Test erhalten. Möchtest du aus dem Werkstakt heraus nur einen Vergleich mit erhöhtem Takt, wähle bei „Ab erstem Spiel“ separat **Spieltakt …** und bestätige den Sonderstart. Der Pi startet für den Test neu und kehrt 45 Sekunden nach der Messung per Neustart zum Werkstakt zurück. Nach dem Wechsel siehst du die letzte Ergebnistabelle erneut, diesmal ohne Zeitlimit. Falls eine andere Meldung Vorrang hat, kannst du sie bis zur nächsten Messung über **Videotreiber → 3D-Test** ansehen. Die Treiberautomatik verwendet die Messungen des jeweiligen Taktprofils.

**Aktualisieren bei Dauerboost oder Festtakt ab 0.12.36**

1. Spiele schließen, unter **System → Softwareupdate** online oder per USB prüfen und **Vorbereiten** wählen. Das System kopiert das Paket auf die Datenpartition und prüft Signatur und Zielversion. Bei unbestätigtem Profil, „Ab erstem Spiel“ oder zu wenig Platz für die Kopie steht weiterhin **Mit Werkstakt neu starten** zur Verfügung.
2. Nach der Prüfung den Update-Stick entfernen. Unter **Softwareupdate → Weiter zur Installation** kannst du **Installieren und neu starten** bestätigen. **Später** hält das Paket bis zum Neustart in dieser Sitzung bereit. **Vorbereitung aufheben** entfernt die Kopie.
3. Das Netzteil angeschlossen lassen. GALAXIO startet mit Werkstakt, prüft das Paket erneut, schreibt in den inaktiven Bereich und startet selbstständig zum Test. Nach einer Unterbrechung kann die Vorbereitung verfallen. Bei einer fehlgeschlagenen Prüfung den Hinweis unter **Softwareupdate** beachten.
4. Nach erfolgreichem Teststart lädt GALAXIO das gespeicherte Boostprofil beim nächsten regulären Neustart mit intakten Schutzwerten. Während des Teststarts bleibt der Werkstakt aktiv.

**Übertakten kann Startfehler, Abstürze und Datenverlust verursachen.** Nur mit aktueller Sicherung, aktiver Kühlung und stabiler Stromversorgung testen. Ziele sind 2.800 MHz CPU und 1.050 MHz für den 3D-Block V3D. GALAXIO ändert die Spannung nicht manuell und setzt kein `force_turbo`. Änderungen gelten jeweils für einen Teststart und lassen `config.txt` unverändert. Temperatur und Taktraten sind Stichproben. Bei Störungen zum Werkstakt zurückkehren. Die Bildrate hängt von Gerät, Spiel und Einstellungen ab.

## Start am Raspberry Pi 5 prüfen

Fahre GALAXIO über das Ausschaltmenü herunter. Warte, bis das Gerät ausgeschaltet ist. Lasse das Netzteil angeschlossen und drücke den Gehäusetaster einmal kurz. Bleibt der Bildschirm schwarz, achte auf den Lüfter, die LED an der Platine und ein mögliches Blinkmuster. Wenn der Taster direkt am Pi frei zugänglich ist, vergleiche bei ausgeschaltetem Gerät dessen Verhalten mit dem Gehäusetaster. Starte für diesen Vergleich mit Werkstakt. Unterbrich während eines Updates oder laufender Schreibvorgänge niemals die Stromversorgung.

Nach dem nächsten erfolgreichen Start findest du unter **System → Konsole → Grafik & Leistung** zwei Angaben.

- **Dieser Start** zeigt den Systembereich und verfügbare Firmwareangaben wie das erkannte Stromlimit und den Rücksetzcode des Stromversorgungsbausteins (PMIC). Das Stromlimit ist keine Verbrauchsmessung.
- **Zuletzt erfasst** zeigt den letzten gespeicherten Zustand. „Abschaltroutine erreicht“ bestätigt, dass GALAXIO das Herunterfahren begonnen hat. Der Eintrag belegt weder das vollständige Abschalten noch einen späteren Tastendruck. Bei der ersten Nutzung kann er fehlen.

Bei einem erneuten Fehler bitte beide Zeilen, das Gehäusemodell und die Farbe oder Blinkfolge der LED am Pi festhalten. Ein Startversuch, der die Datenpartition gar nicht erreicht, kann dort keinen Eintrag hinterlassen. [Taster am Raspberry Pi 5](https://www.raspberrypi.com/documentation/computers/raspberry-pi.html#power-button)

## Grafik und Ton auf dem PC prüfen

Öffne **System → Konsole → Grafikeinstellungen → 3D-Test**. Wähle **1080p** oder **720p** und beende vorher laufende Spiele. Die Messung rendert eine eigene Szene mit dem installierten Grafiktreiber. Sie zeigt die Bildrate dieser Szene und den Renderer. Eine Anzeige wie „Softwaregrafik“ bedeutet, dass die CPU rendert. Die Messung ändert die TV-Auflösung nicht und sagt die Bildrate eines bestimmten Spiels nicht voraus.

GALAXIO OS bevorzugt am PC beim Start des Menüs **1920 × 1080 mit 60 Hz**. Ist 1080p mit 60 oder 59,94 Hz bereits aktiv, bleibt die Ausgabe unverändert. Bei einem einzelnen passenden HDMI-Fernseher prüft GALAXIO die angebotenen Modi, die Bildschirmkennung und den Verbindungsstatus. Falls nötig und verfügbar, wählt es 1080p mit 60 Hz oder ersatzweise 59,94 Hz. Höhere Bildfrequenzen, mehrere Monitore und abweichende Seitenverhältnisse bleiben unverändert. Bei einem fehlgeschlagenen Wechsel versucht GALAXIO, den ursprünglichen Modus am selben Bildschirm wiederherzustellen. Unter **Grafikeinstellungen → HDMI → Zurücksetzen** kannst du nach einem automatischen Wechsel für die aktuelle Sitzung zur ursprünglichen Ausgabe zurückkehren. Die interne Auflösung jedes Spiels kann abweichen.

Unter **HDMI** kannst du bei einem einzelnen passenden Bildschirm einen angebotenen Modus testen. Bestätige das Bild innerhalb von zwölf Sekunden. Andernfalls stellt GALAXIO den vorherigen Modus wieder her. Unter **Spielprofile** kannst du Einstellungen für einzelne Spiele wählen. Die Videotreiber- und Übertaktungsoptionen des Pi bleiben gerätespezifisch.

Bei einer vorhandenen Installation genügt das **Softwareupdate**. Die PC-Boot-ISO ist für Neuinstallationen gedacht. Sie löscht nach zweimaliger Bestätigung alle Partitionen auf dem ausgewählten internen Laufwerk, auch Spielstände und Kopplungen. Sichere deine Daten vorher extern.

## Kipu und Taro installieren

**Kipu & Taro – Die Windinseln** ist kostenlos und ohne Premium spielbar. Halte auf der Datenpartition deines GALAXIO-Startmediums mindestens **256 MiB** für die Installation frei. Den freien Platz siehst du unter **System → Speicherplatz**.

Öffne **Store → Kostenlose Spiele → Kipu & Taro – Die Windinseln**.

**Auf 1.7.0 wechseln** · Beende das Spiel, installiere das Systemupdate auf GALAXIO OS 0.12.55 und wähle nach dem Neustart im Store **Aktualisieren**. Bestätige den Vorgang. Bis dahin bleibt deine bisherige Version über die Bibliothek spielbar. Die drei Speicherplätze, Sterne und Medaillen bleiben erhalten. Die Strecken und Kontrollpunkte aus 1.6.0 ändern sich nicht. Bei einem direkten Wechsel von 1.5.0 beginnen die Bestzeiten für die verlängerten Strecken neu.

**Goldhelme und Rotoren** · Der farbige Ring zeigt, wo ein Wurf landet. Springe aus der Flugbahn oder sprinte mit **B** in das Geschoss, um es zurückzuschicken. Blaue Perlen springen einmal weiter. Rote Beeren platzen mit Verzögerung. An drehenden und schwingenden Armen sind nur die roten Spitzen gefährlich. Ein Sprint gegen eine Spitze hält den Arm kurz an. Solange er blau leuchtet, kannst du vorbeilaufen.

**Wächter** · Jede Welt hat eine eigene Kampfregel. Beachte den Hinweis in der Arena. Beim Eiswächter lockst du einen Eiszapfen über die Kristallrune und weichst aus. Beim Zeitwächter sammelst du beide Zahnräder in der Luft ein und greifst während des Stillstands an.

In der Zwischenwelt springt ihr mit **A** ins Portal. Auf goldenen Plattformen führt **↓ + A** auf den unteren Weg. Bei fehlendem Ton prüft **Pause → Ton einschalten**, sofern der Eintrag erscheint, und **System → Tonausgabe → Testton**.

- **Raspberry Pi 5** · Das signierte Systemupdate enthält das Spielpaket. Wähle **Auf Gerät installieren → Installieren**. Du brauchst keinen weiteren Download.
- **PC mit x86-64** · Wähle **Herunterladen und installieren** und bestätige den Download.

**Offline spielen** · Öffne **Bibliothek → Alle** oder **Bibliothek → Lokal**, wähle die Kachel und drücke **A**.

**PC** · Auf x86-64-Prozessoren ohne AVX verwendet GALAXIO für Kipu & Taro 1.7.0 automatisch eine kompatible Zeichenbibliothek. Das installierte Spiel und seine Spielstände bleiben erhalten. Falls das Spiel direkt wieder endet, notiere den angezeigten Fehlercode und prüfe unter **System → Konsole → Grafikeinstellungen → 3D-Test**, welcher Renderer verwendet wird. Schließe vor dem Test alle Spiele.

**Bildqualität** · Auf dem Raspberry Pi 5 startet Kipu & Taro immer mit **1920 × 1080 Pixeln**. Auch bei niedriger Bildrate bleibt die Spielauflösung fest. Unter **Pause → Bildqualität** kannst du sie bis zum nächsten Spielstart ändern. Die HDMI-Ausgabe und andere Spiele bleiben unverändert.

**Zu zweit spielen** · Drückt auf beiden Controllern eine Taste. Wählt mit dem ersten Controller **Spielen**, einen der drei Speicherplätze und **Kipu & Taro**.

**Deinstallieren** · Beende das Spiel, markiere die Kachel in der Bibliothek und drücke **Select**. Bestätige mit **Deinstallieren**. Deine Spielstände bleiben für die nächste Installation erhalten.

Die Menüs wurden mit simulierten Geräteeingaben geprüft, das Spiel zu zweit unter ARM64-Emulation. Der Test auf einem echten Pi 5 mit zwei Controllern steht aus.

GALAXIO OS bleibt Open Source. Für das mit GALAXIO OS bereitgestellte Spiel gelten eigene Nutzungsbedingungen. Die MIT-Lizenz des GALAXIO-Quellcodes erstreckt sich nicht auf Kipu & Taro. Die Lizenzen der mitgelieferten Drittkomponenten bleiben gültig.

## Premium auf dem Pi 5 und PC testen

### Testspiele per USB installieren und aktualisieren

Diese Funktion braucht einmalig ein signiertes Systemupdate mit dem öffentlichen Spieleschlüssel. Anschließend lassen sich kompatible Spiele für Pi 5 und PC unabhängig von der GALAXIO-Version aktualisieren. Der Bereich **Softwareupdate** ist weiterhin für das Betriebssystem zuständig.

Für Entwicklungspakete brauchst du in 0.12.55 den **Entwicklertest** unter Premium. Die Ausnahme für passfreie Tests galt bis einschließlich 0.12.32. Vollversionen mit Premium-Zugriff bleiben geschützt.

**KARDYRON 1.0.1 für Pi 5** · Entpacke die separate USB-ZIP einmal auf den Spielestick. Lass `ROMs/ZOCKO-Spiele/KARDYRON-1.0.1-Pi5.zgame` geschlossen. Folge der Anleitung ab Schritt 2 und wähle **Installieren** oder **Aktualisieren**. Die Bildprofile **Ausgewogen** und **Performance** sind frei verfügbar. Für **Qualität** aktiviere Premium oder den Entwicklertest und starte das Spiel neu. GALAXIO prüft den Status lokal bei jedem Start. Scheitert die Abfrage, bleiben die freien Profile verfügbar.

**KARDYRON für Pi 5** · Für die privaten ARM64-Tests erkennt diese Beta zusätzlich die unveränderten Dateien `KARDYRON-1.0.0-ARM64.zip` und `KARDYRON-0.14.0-ARM64.zip`. Lege das ZIP ohne Entpacken in `ROMs/ZOCKO-Spiele/` und fahre mit Schritt 2 fort. Plane für die Installation mindestens 512 MiB freien Speicher ein. Die signierte Systemversion enthält nur die Prüfdaten für diese exakten Archive. GALAXIO überprüft die komplette Datei vor der Installation. Geänderte Fassungen brauchen ein eigenes signiertes Spielpaket. Keine Spieldaten sind Teil der öffentlichen Freigabe.

1. Kopiere die signierten Dateien mit der Endung `.zgame` in `ROMs/ZOCKO-Spiele/` auf einen Spielestick. Für große Pakete ab 4 GiB verwende exFAT. Du kannst mehrere Spiele und beide Prozessorvarianten auf demselben Stick mitnehmen.
2. Öffne **Retro → Spiel hinzufügen → USB-Spielespeicher → Als Spielespeicher nutzen**. Bei erfolgreicher Verbindung erscheint **Sicher auswerfen**. Zusätzliche Partitionen ohne passenden Spieleordner dürfen auf dem Stick bleiben.
3. Falls das Spiel einen Entwicklertest verlangt, wähle **Store → Premium → USB-Testpass aktivieren** oder **Entwicklercode → Test starten**. Kehre zum USB-Spielespeicher zurück. Bei mehreren Treffern führt **GALAXIO-Spiele öffnen** zur Auswahl. Wähle das Spiel und bestätige **Installieren** oder **Aktualisieren**.
4. Warte die Erfolgsmeldung ab und wähle **Sicher auswerfen**. Starte das Spiel unter **Bibliothek → Lokal**. Für ein Update beende zuerst das Spiel und stecke den Stick mit der neueren Fassung ein. Die bisherige Fassung bleibt bis zum erfolgreichen Wechsel erhalten.
5. Lege Testpakete und Systemupdates getrennt ab. Bei Fehlern nutze die Hinweise im USB-Menü. Für eine geänderte Fassung muss die Versionsnummer steigen. Eine neue Spiel-ID erzeugt einen eigenen Eintrag.

Für das Entwicklerteam erzeugt `packaging-tools/zocko-game.py` signierte Spiele. Mit `--cover Titel.webp` reist das lokale Titelbild im signierten Paket mit. `packaging-tools/zocko-stick.py` kopiert und prüft Testpakete. Nur der öffentliche RSA-Spieleschlüssel steht in `os/menu/game-publisher.pub`. Ohne ihn bleiben die allgemeinen Pakete gesperrt. Der private Schlüssel gehört ausschließlich auf den Entwicklungsrechner. Der Installationsordner ist für geprüfte Programmdateien reserviert. Spielstände in neuen Spielen gehören nach `ZOCKO_SAVE_DIR`. Testpakete werden nicht ins Netz übertragen.

Ein persönlicher Testpass liegt separat als `ROMs/ZOCKO-Spiele/ZOCKO-Entwicklertest.zpass` auf dem privaten Stick. Er gilt für die ausgewiesene Systemversion ohne eingerichtete Kasse. GALAXIO prüft den Pass erst auf ausdrückliche Auswahl. Die Freischaltung endet über **Entwicklertest beenden** oder beim Launcher-Neustart. Wer eine Kopie des Passes hat, kann den Test in dieser Version ebenfalls aktivieren. Gib ihn nicht weiter.

### ASCHORBIT vom USB-Stick installieren

**ASCHORBIT – Gratis 0.3.8 auf dem Pi 5** · Entpacke das separate USB-Paket auf den Stick. Lass die Datei `ROMs/ZOCKO-Spiele/aschorbit-free-aarch64.zgame` unverändert. Die Gratis-Ausgabe erhält eine eigene Kachel. Der Starter fordert 1920 × 1080 an. Die Automatik verwendet den 1080p-Kurztest. Das Spiel legt intern Auflösung und Bildrate fest.

**Pi 5 mit ASCHORBIT 0.3.4** · Entpacke `ASCHORBIT-Pi5-0.3.4-USB.zip`. Die signierte Datei `aschorbit-aarch64.zgame` gehört auf dem Stick in `ROMs/ZOCKO-Spiele/`. Aktiviere den Entwicklertest und installiere das Spiel wie [oben beschrieben](#testspiele-per-usb-installieren-und-aktualisieren). Der direkte Start vom Stick gilt nur für das ältere Paket. Für einen Vergleich wähle im Spiel **Pi 5 · Auto** und wiederhole den Boss-Stresstest bei identischem Takt. Das Profil zielt auf 30 FPS und kann die interne 3D-Auflösung anpassen. Achte beim Vergleich auch auf die Bildschärfe.

**Ursprüngliches ZIP 0.3.1** · Der folgende separate Weg ist für den privaten Test mit dem ursprünglichen ZIP vorgesehen. Die Spieledateien werden separat verteilt. Das normale signierte Systemupdate auf der vorhandenen GALAXIO-Karte ergänzt die Unterstützung. Wer das System selbst per USB aktualisiert, entfernt nach dem erfolgreichen Neustart die beiden Update-Dateien aus dem Hauptverzeichnis, bevor derselbe Stick als Spielespeicher verwendet wird.

1. Aktiviere die Testfreischaltung für diese Launcher-Sitzung unter **Store → Premium → Entwicklercode → Test starten**. Halte mindestens 224 MiB auf der Datenpartition frei.
2. Kopiere das unveränderte ZIP nach `ROMs/ZOCKO-Spiele/` auf einen separaten FAT32- oder exFAT-Stick. Auf dem Pi 5 heißt es `ASCHORBIT-USB-0.3.1-ARM64.zip`, auf dem PC `ASCHORBIT-USB-0.3.1-x86_64.zip`.
3. Wähle **Retro → Spiel hinzufügen → USB-Spielespeicher → Als Spielespeicher nutzen → ASCHORBIT installieren** und bestätige mit **Installieren**. Nach Abschluss kannst du den Stick sicher auswerfen. Starte das Spiel unter **Bibliothek → Lokal**.
4. Zum Ausprobieren vor der Installation findest du unter **Store → Premium-Spiele → ASCHORBIT** auch **Vom USB-Stick spielen**. Lass den Stick während der Sitzung angeschlossen. Beide Wege verwenden denselben lokalen Spielstand.
5. Im Spiel startet **Einstellungen → Boss-Stresstest** die Messung. Die letzte Auswertung steht nach dem Beenden im Store. Die vollständigen Berichte bleiben im lokalen Spielprofil unter `~/.local/share/ZOCKO/Aschorbit/Messungen/`. Bei der Deinstallation bleiben Spielstände und Messungen erhalten.

### Premium aktivieren

Unter **Store → Premium** kannst du dir die Funktionen ansehen. Mit **Entwicklercode → Test starten** und deinem persönlichen Code schaltest du sie für diese Launcher-Sitzung frei. **Entwicklertest beenden** oder ein Neustart des Launchers beendet den Test. In der Beta ist keine Kasse eingerichtet.

Öffne **Party-Stream** und starte im Heimnetz zum Beispiel **Neonpass**. Lade bis zu drei Gäste einzeln ein und bestätige, wer mitspielen oder zuschauen darf. Nur der Gastgeber braucht die Freischaltung. Ein Gast braucht seinen eigenen Einladungscode und niemals deinen Entwicklercode. Für Verbindungen über das Internet brauchst du einen eigenen Dienst. Die [Premium-Anleitung](../commerce/README.md) beschreibt die Voraussetzungen und die verfügbaren Spiele.

## Mit dem Controller durch die Bereiche wechseln

Steuerkreuz und linker Stick wählen die nächste Schaltfläche in der gedrückten Richtung. In der Bibliothek führt der Weg über das breite Suchfeld mit Hoch und direkt wieder Runter zur gleichen Spalte. **L1 und R1** wechseln den Hauptbereich. Im System öffnet **Links** die Kategorien. Wähle mit Hoch oder Runter eine Kategorie und drücke **Rechts**, um zum zuletzt dort gewählten Eintrag zurückzukehren. Mit **A** auf einer Kategorie beginnst du beim ersten Eintrag.

## Weiterspielen

Drücke **Home, PS oder Guide** am Hauptcontroller. GALAXIO holt seine Oberfläche nach vorn und zeigt die laufende Sitzung an. **Zurück zu GALAXIO** lässt das Spiel offen. Unter **Start → Aktive Sitzung** stehen der Titel und die Plattform. **Weiterspielen** ist direkt ausgewählt. Rechts daneben kannst du die Partie beenden. Ohne laufende Sitzung erreichst du hier **Bibliothek** und **Remote Play**. Jetstrom bleibt in der **Bibliothek → Lokal**. In anderen Bereichen findest du die Sitzung unten oder über **System → Spiele → Laufendes Spiel**. In der GALAXIO-Oberfläche öffnet auch **F9** die Auswahl. Bei einem eingebauten Spiel wechselt F9 zuerst ins Menü. Bei einem externen Spiel holt **Super + Z** die Oberfläche zurück.

- Bei **Xbox Cloud, Amazon Luna, GeForce NOW und weiteren Cloud-Diensten** prüft GALAXIO nach der Rückkehr auch verspätet gemeldete Spielfenster. Wenn ein aktueller Titel erkennbar ist, steht er auf der Startseite. Sonst erscheint der Name des Anbieters. Zum Trennen wählst du **Verbindung beenden** und bestätigst. Zeigt GALAXIO danach noch ein Zusatzfenster an, wähle **Fenster schließen** und bestätige erneut. Andere Programme und Browserprofile bleiben geöffnet. **Andere Sitzung** wechselt zwischen mehreren erkannten Sitzungen.
- Wenn der zugehörige Cloud-Browser nach dem Schließen noch läuft, siehst du **Cloud-Browser läuft noch**. Nach der Wartezeit kann **Cloud-Browser beenden …** erscheinen, sofern GALAXIO den ursprünglichen Prozess noch sicher zuordnen kann und keine offene Übertragung erkennbar ist. Bestätige nur, wenn du deine Daten gesichert hast. Ein separater Browser oder die Sitzung beim Anbieter kann weiterlaufen.
- Beim Prozessende gibt Linux den privaten Arbeitsspeicher frei. GALAXIO entfernt nach geprüftem Sitzungsende die dafür angelegten temporären Cache-Ordner auf dem RAM-Dateisystem. Das System behält gemeinsam genutzte Daten und wiederverwendbaren Cache. Prüfe unter **System → Konsole → Grafik & Leistung** den verfügbaren RAM. Ein integriertes Spiel teilt sich den laufenden Menüprozess.
- Wenn ein von GALAXIO gestartetes eigenes Spiel nach dem Schließen noch ohne Fenster weiterläuft, kann nach 15 Sekunden **Prozess beenden …** erscheinen. Prüfe zuerst, ob du deinen Fortschritt gespeichert hast. Eine zweite Bestätigung fordert das Spiel zum Beenden auf.
- Beim Start von Kipu & Taro, ASCHORBIT und KARDYRON verdeckt das Startbild vorübergehend kleine Fenster. Das Spiel erhält die Anzeige, wenn es im Vollbild bereit ist. **Home** und Rückfragen bleiben erreichbar. Bei längeren Ladezeiten verschwindet das Startbild nach spätestens 14 Sekunden.
- Bei Luna und Xbox Cloud zeigt GALAXIO den Titel, solange die Spielseite ein aktuell laufendes Video bestätigt. Fehlt diese Meldung, siehst du den Dienst. Zuletzt gespielte Titel dienen nicht als Nachweis einer laufenden Partie.
- **Weiterspielen** aktiviert die bestehende Partie. **Spiel beenden** fragt nach, zuerst ist **Abbrechen** ausgewählt. Speichere vorher im Spiel. Manche Spiele fragen in ihrem eigenen Fenster erneut nach oder lassen sich nur über ihr eigenes Menü beenden.
- GALAXIO prüft vor dem Start, ob schon ein Spiel aktiv ist. Beende es vor dem Titelwechsel und wähle anschließend den nächsten Titel. Der normale Webbrowser, der Shop und das Steam-Menü zählen separat. Starte Spiele über GALAXIO. Direkt in Fremdprogrammen gestartete Spiele können sich dieser Kontrolle entziehen.
- Die integrierten Spiele pausieren im Speicher. RetroArch ist auf Pause bei Fokusverlust eingestellt. Andere Programme und Online-Partien können weiterlaufen. **Verbindung beenden** schließt das lokale Streamfenster. Ob die Sitzung beim Anbieter oder auf der entfernten Konsole weiterläuft, entscheidet der jeweilige Dienst.
- Bleibt ein Cloud-Spiel bei **Aktualisieren** stehen, wähle **Start freigeben** und bestätige. Öffnet sich kein Spielfenster, gibt GALAXIO den Start nach spätestens 15 Sekunden von selbst frei. Ein bereits geöffnetes Fenster kannst du mit **Verbindung beenden** schließen. Falls der Anbieter im Fenster noch eine Rückfrage stellt, öffne es mit **Weiterspielen**. Sobald die Sitzung aus der Startseite verschwunden ist, kannst du ein anderes Spiel starten.
- Bei ausgeschaltetem Gerät oder nach einem Neustart benötigst du einen gespeicherten Spielstand. Die Fensterverwaltung verwendet für die Wiederaufnahme keine gespeicherten Seitentitel oder Passwörter.

## Spiele-Boost und Verbindung

### LAN bevorzugen

**System → Netzwerk** zeigt die aktive Standardroute und die zugehörige Adresse. GALAXIO OS bevorzugt LAN für IPv4 und IPv6 auf Pi, PC und Steam Deck, auch am Ethernet-Dock. Je nach Netz können IPv4 und IPv6 unterschiedliche Wege nutzen. Die GALAXIO-Standardprofile erhalten für LAN eine Routenmetrik von 100, für WLAN 600. Eigene feste Netzwerkeinstellungen bleiben erhalten.

- Verbinde das WLAN einmal und lass es als Reserve angemeldet. Beim Abziehen des Kabels oder Docks übernimmt die verfügbare WLAN-Route. Sobald die LAN-Verbindung wieder bereit ist, hat sie erneut Vorrang.
- **LAN-Vorrang → Internetprüfung ein → Aktivieren** berücksichtigt auch einen Internetausfall bei verbundenem Kabel. Nach deiner Zustimmung fragt [NetworkManager](https://networkmanager.dev/docs/api/latest/NetworkManager.conf.html) über aktive Verbindungen regelmäßig eine kleine [Testdatei bei GitHub Pages](https://nexowatt.github.io/ZOCKO/net.txt) ab. GitHub sieht die öffentliche IP-Adresse. Das System sendet dabei keine Spielnamen oder Zugangsdaten. Das Prüfintervall ist auf 20 Sekunden eingestellt, die Zeitgrenze je Anfrage auf 5 Sekunden. Die Wahl bleibt gespeichert. Mit **Internetprüfung aus** schaltest du diese Anfragen wieder ab.
- Die Prüfung erkennt die Erreichbarkeit des Testziels. Bei einem Ausfall beider Wege kann sie keine Internetverbindung herstellen. Einzelne Ruckler oder eine Störung nur beim Spielanbieter lösen keinen gezielten Wechsel aus. Nach einem Netzwechsel kann der Anbieter die Partie neu verbinden müssen.

### Leistung und Messwerte

Öffne **System → Konsole → Spiele-Boost** auf dem Pi 5 oder auf dem PC. Am PC wählst du **Boost einschalten → Einschalten**. „Eingeschaltet“ zeigt die gespeicherte Wahl, „Aktiv“ das angeforderte Leistungsprofil im Spiel. Die Anzeige aktualisiert sich alle vier Sekunden, solange das Fenster geöffnet ist.

- **Dynamisch … → Ohne Neustart aktivieren** speichert auf dem Pi 5 ein Laufzeitprofil. Beim Wechsel in ein erkanntes Spielfenster oder einen Stream fordert GALAXIO den CPU-Regler `schedutil` oder ersatzweise `ondemand` an. Linux passt die Frequenz laufend an die Auslastung an. Bei Home, Fokusverlust oder ausbleibender Spielmeldung stellt GALAXIO den vorherigen Regler wieder her. Eine zwischenzeitliche externe Änderung bleibt erhalten. Bei 75 °C, Drosselung, Unterspannung oder fehlenden Schutzmessungen pausiert die Anforderung. Sie kann ab 67 °C bei unauffälligen Werten wieder aktiv werden.
- **Taktgrenzen** · Das Profil arbeitet mit den bereits gebooteten Grenzen für CPU und V3D. V3D bleibt treibergeregelt. Falls mehrere Stufen und `simple_ondemand` verfügbar sind, verkürzt GALAXIO bei lokalen Spielen das Prüfintervall bei Bedarf auf 16 ms. Ein unterstützter Cloud-Stream erhält diese Anpassung mit Cloud-Boost. Die CPU-Anzeige trennt die aktuell gemeldete Frequenz vom zulässigen Bereich. Bei nur einer Stufe oder fehlendem Regler fehlt die Auswahl **Dynamisch**.
- **Kein Neustart beim Spielstart** · Im Modus **Dynamisch** pausiert die gespeicherte Wahl „Ab erstem Spiel“. Um einen aktiven Festtakt zu lösen, wähle unter **Übertaktung → Ausschalten & neu starten** einmal Werkstakt. Ein Wechsel der Firmwaregrenzen erfordert weiterhin einen Neustart. **Dynamisch** ändert weder Spannung noch Höchsttakt. **Maximal …** oder **Boost ausschalten** beendet den dynamischen Modus. Danach gilt die gespeicherte Übertaktungswahl wieder.
- **Boost einschalten** ist auf dem Raspberry Pi 5 Model B optional. Die Wahl bleibt gespeichert. Sobald GALAXIO den Fokus auf einem Spielfenster wie RetroArch oder einem GALAXIO-Streamfenster erkennt, fordert es das Linux-Profil `performance` an. Auch integrierte Spiele nutzen dieses Profil. Das gilt auch im Menü des jeweiligen Cloud-Anbieters. Beim Wechsel in den Webmodus oder bei Home meldet der Eingabedienst das Ende des Spielfokus. Ohne weitere Meldung läuft die Anforderung nach neun Sekunden aus. Ein nicht erkanntes Fenster bleibt beim normalen Profil.
- **Cloud-Boost · Aus → Einschalten** aktiviert zusätzlich zum CPU-Boost weitere Funktionen im separaten, aktiven Cloud-Fenster. GALAXIO priorisiert die geprüfte Chromium-Sitzung über die Linux-Autogroup, sofern sie eine eigene Gruppe mit Standardpriorität hat. Beim Pi-5-Treiber mit aktiver Energieverwaltung verlängert GALAXIO die Wartezeit bis zur V3D-Ruhephase von den voreingestellten 50 ms auf 100 ms. Das kann kurze Pausen zwischen Grafikaufträgen überbrücken. In längeren Pausen darf der Treiber den Takt weiterhin absenken. Eigene Werte bleiben erhalten. Bei einem eindeutig zugeordneten V3D-Gerät mit aktivem Linux-Regler `simple_ondemand` und mehreren verfügbaren Taktstufen fordert GALAXIO eine Prüfung alle 16 ms an, falls das bisherige Intervall länger ist. Home und Schutzabschaltung stellen die früheren Werte wieder her. Auf dem Pi-Kernel ohne Devfreq wirkt nur die Anpassung der Ruhephase. Die zuletzt wirksamen Funktionen und, wenn messbar, der V3D-Takt stehen im Cloud-Boost-Dialog. Eine Anmeldeseite im eigenen Fenster, eine geöffnete Bildschirmtastatur und der Webmodus beenden diese Priorisierung.
- **Browser-Cache** · Beim nächsten Start des Cloud-Browsers kann GALAXIO einen privaten Ordner im Arbeitsspeicher für den HTTP-Cache nutzen. Ab 2 GiB verfügbarem RAM sind 16 MiB vorgesehen, ab 4 GiB 32 MiB. Bei wenig Platz oder abweichender Konfiguration bleibt der normale Cache aktiv. Anmeldungen und gespeicherte Einstellungen bleiben im bisherigen Profil. Nach einem Wechsel gilt die Cache-Wahl bis zum Schließen des Cloud-Browsers.
- **Grafik und Arbeitsspeicher** · Ab 4 GiB freiem Arbeitsspeicher erhält Mesa beim passenden V3D-Start des Cloud-Browsers zusätzlich einen privaten Shader-Cache mit einem Zielwert von 16 MiB auf dem temporären Dateisystem. Die Treibervorgaben anderer Anwendungen bleiben erhalten. Bei anhaltendem RAM-Mangel prüft GALAXIO die Speicherwartezeiten. Liefert der Kernel diese Werte nicht, müssen fehlgeschlagene schnelle Speicherzuteilungen und eine direkte Suche nach freien Speicherseiten zusammenkommen. Dann bittet GALAXIO Linux pro Spielfokus einmal um Freigabe von Cache für drei schreibgeschützte Starterdateien. Wie viel dadurch frei wird, entscheidet Linux. GALAXIO ändert keine globalen Swap- oder Speicherregeln.
- **USB-Controller** · Bei eindeutigem USB-Endpunkt zeigt die Stickmessung das vom Gerät gemeldete Intervall an. Die Messung erfasst nur Bewegungsänderungen. Die beiden Hilfsleser für Home und Spielmodus lassen ungenutzte USB-Bewegungs- und Zusatzmeldungen vom Kernel herausfiltern, sofern das Gerät sie sendet. Der Spielclient erhält weiterhin alle Daten. Die USB-Frequenz bleibt geräteabhängig.
- Das Profil nutzt die [vom System erlaubte CPU-Leistung](https://docs.kernel.org/admin-guide/pm/cpufreq.html). Es ändert weder Taktgrenzen noch Spannung oder Lüftersteuerung. Mehr Wärme und Stromverbrauch sind möglich. Achte auf gute Kühlung und ein geeignetes Netzteil. Bei 75 °C, aktueller Unterspannung, Drosselung oder fehlenden Sensordaten nimmt GALAXIO seine Anforderung zurück. Nach einer Pause müssen die Warnungen verschwunden und höchstens 67 °C erreicht sein. Diese beiden Schwellen gelten für den GALAXIO-Boost. Die Schutzfunktionen des Pi bleiben aktiv.
- **Installation im Hintergrund** · Wenn Linux es erlaubt, erhalten der Import aus dem Downloadordner und die Installation lokaler Spiele eine niedrigere CPU-Priorität. Das gilt auch für das Entpacken. Beim späteren Start erhält das Spiel die normale Priorität.
- **Große Downloadordner** · Ab 48 Einträgen prüft GALAXIO bei ruhendem Ordner die Änderungsmeldungen von Linux. Nach spätestens 30 Sekunden erfolgt wieder eine vollständige Prüfung. Laufende Transfers und noch ausstehende Importe behalten die kurzen Prüfintervalle. Die Anzeige bereitet höchstens 48 Einträge auf.
- **Beim Fensterwechsel** · Das Menü pausiert die passive Bluetooth-Anzeige, die Uhr und die Abfrage der Systemlast, sobald ein anderes Fenster den Fokus erhält. Eine begonnene Kopplung läuft weiter. Die Home-Taste und die automatische Rückkehr nach einem HDMI-Test bleiben verfügbar.
- **Verbindung zum Router** zeigt, was der Treiber meldet. Bei LAN siehst du die ausgehandelte Geschwindigkeit, bei WLAN nach Möglichkeit Funkrate, Frequenz und Empfang. Die Pfeile zeigen den aktuellen Datenverkehr zwischen zwei Messungen. Bei parallelen Verbindungen markiert **Standardroute** den üblicherweise verwendeten Weg.
- **Internet testen** lädt nach Bestätigung bis zu 10 MB Testdaten über HTTPS von [Cloudflare](https://speed.cloudflare.com). Cloudflare sieht deine öffentliche IP-Adresse. Das Ergebnis enthält eine Schätzung der Downloadgeschwindigkeit, die mittlere der fünf nach Größe sortierten Antwortzeiten und die durchschnittliche Änderung aufeinanderfolgender Antwortzeiten. Die Messung läuft höchstens 25 Sekunden. Eine neue Messung ist nach einer Minute möglich. Die angezeigten Werte gelten für den Testdienst. Der Weg zum Luna-Spielserver kann abweichen.

**Controller vergleichen** · Öffne **System → Hilfe → Systemdiagnose → Stickmessung**. Kreise den linken Stick von Spieler 1 drei Sekunden lang gleichmäßig. Wiederhole die Messung mit einem USB-Datenkabel und über Funk. Die Anzeige nennt lokale Stickmeldungen pro Sekunde, den Median der Abstände und die längste Pause. Sie erfasst nur Änderungen. Auch eine ruhende Hand erzeugt Pausen. Die Werte zeigen weder die Netzwerklaufzeit noch die Zeit bis zur Bildreaktion im Spiel.

**Kamera dreht nach** · Wähle in der Stickmessung **Rechter Stick**. Kreise nur diesen Stick zwei Sekunden lang weit in alle Richtungen und lasse ihn beim Signal eine Sekunde lang los. X und Y zeigen den Endwert je Achse in Prozent des Wegs von der Mitte zum Anschlag. Wiederhole die Messung. Bei einem wiederholt deutlichen Ausschlag in dieselbe Richtung vergleiche die Rohwerte unter **Controller testen**. Der Test ändert die Totzone und die Belegung im Spiel nicht. Ein Endwert nahe null verrät noch nicht, wie schnell der Stick zurückgekehrt ist. Bei unklarer Achsenbelegung entfällt die Messung.

**Bei Rucklern** verbinde den Pi möglichst über LAN und pausiere größere Übertragungen. Teste das Spiel bei gleicher Auflösung erneut. Bei WLAN und gutem Empfang lässt sich unter **Netzwerk → Nur 5 GHz** ein Zugang gezielt auf 5 GHz einrichten, wenn derselbe Netzwerkname mit passender Sicherheit auf beiden Bändern erkannt wurde. Das bisherige Profil bleibt erhalten. Für die automatische Bandwahl wähle das Netz regulär. GALAXIO deaktiviert bei seinen WLAN-Profilen den Energiesparmodus. Weder der CPU-Boost noch die Anzeige erhöhen die verfügbare Internetbandbreite oder garantieren eine bestimmte Bildrate.

## Grafik und Spielprofile

Das Systemmenü hat vier Bereiche. **Konsole** enthält Softwareupdate, Grafik, Speicher, Netzwerk und Downloads. **Spiele** bündelt Spielprofile, Steam und Emulatoren. **Geräte** enthält Controller, Ton und Displaytests. Unter **Hilfe** findest du die Systemdiagnose. Mit dem Steuerkreuz wechselst du nach links zur Bereichsauswahl und nach rechts zu den Einstellungen. Der Leistungstest läuft nur auf Wunsch.

- **System → Konsole → Grafik & Leistung** zeigt das Gerät, den OpenGL-Renderer, das erkannte Vulkan-Gerät samt Treiber, CPU-Last, Temperatur sowie belegten und verfügbaren Arbeitsspeicher. Bei 30 Hz prüfe, ob der Bildschirm über den verwendeten Eingang auch 60 Hz unterstützt. Die angezeigte Bildwiederholrate beschreibt das Display. Ein Strich steht für einen fehlenden Messwert. Die CPU-Last erscheint nach der zweiten Messung. Beim Schließen endet die laufende Abfrage. Die Grafikabfrage verwendet lokal `glxinfo -B` und `vulkaninfo --summary` und speichert das Ergebnis kurz im Arbeitsspeicher.
- **720p-Test** zeichnet nach einer Sekunde Aufwärmzeit acht Sekunden lang dieselbe 2D-Szene im Menü. Die Anzeige nennt die mittlere Bildrate und die Bildzeit, die 95 Prozent der gemessenen Abstände zwischen Bildern einhalten. Display und Browser können die Bildrate begrenzen. Der Test misst weder die Vulkan-Leistung noch die Bildrate anderer Spiele. Mit **B** kannst du abbrechen.
- **Bibliothek → Lokal** filtert nach erkannten Startmöglichkeiten. Mit **R3** (rechten Stick drücken) oder **F1** öffnest du das Profil des gewählten Spiels. **Select** öffnet bei löschbaren Spielen die Löschabfrage. Dort siehst du Hinweise auf fehlende Emulatoren, benötigtes BIOS oder Installationsoptionen. Ein gefundener Startweg garantiert keinen erfolgreichen Start oder eine bestimmte Bildrate. Unter **System → Spiele → Gameplay** schaltest du die FPS-Anzeige für unterstützte integrierte Spiele ein. Eigene Bewertungen bleiben von den Messwerten getrennt.
- Auf dem Pi 5 ist der Broadcom-Vulkan-Treiber V3DV enthalten. Auf x86-64 prüft GALAXIO unter anderem die erkannten Mesa-Treiber. Das Spielprofil trennt den möglichen Startweg, den eigenen Test und gemessene Leistung.

## Lokal spielen

Öffne **Bibliothek → Lokal spielen** oder **System → Spiele → Lokal spielen**. Die Auswahl richtet sich nach dem laufenden System. Für Downloads brauchst du Internet. Prüfe den freien Platz unter **System → Speicherplatz**. Die Spiele landen im persönlichen Bereich des Startmediums und bleiben beim Systemwechsel erhalten. Linux-Spiele und PortMaster brauchen weder ein Steam-Konto noch einen zweiten Computer. Unter **Weitere Optionen** findest du Spielprofile, Free-to-Play, Steam-Konto und Spielprüfung. Auf dem Pi kommen Android und Windows mit Proton hinzu.

| Auswahl | Funktion |
| --- | --- |
| GALAXIO-Spiele | [Kipu & Taro installieren](#kipu-und-taro-installieren) oder [ASCHORBIT vom USB-Stick installieren](#aschorbit-vom-usb-stick-installieren). |
| Linux-Spiele | SuperTux, SuperTuxKart, OpenTTD, Pingus, The Battle for Wesnoth und Luanti mit passenden Paketen für ARM64 oder x86-64. Bei Luanti wählst du nach dem Start unter **Inhalte** ein Spiel aus. |
| PortMaster | Durchsuche den [Katalog vom 19.12.2026](https://github.com/PortsMaster/PortMaster-New/releases/tag/2026-12-19_2234) nach Name oder Genre. Falls er im Abbild fehlt, wähle **Gesamtkatalog laden**. Der [Filter **Mit GALAXIO-Startweg**](menu/PORTMASTER.md) zeigt geprüfte Installationswege für 25 LÖVE-Titel sowie zugeordnete Linux-Alternativen. Der CPU-Filter zeigt nur die Architekturangaben des Anbieters. Die Katalogsuche läuft lokal. GALAXIO führt keine fremden Startskripte aus. |
| Weitere Optionen → Android auf dem Pi 5 | Experimenteller [Einmalstart von USB](android/README.md) mit einem eigenen Android-Laufwerk und GALAXIO auf microSD. Der Pi startet neu. Android benötigt ein separates Abbild. |
| Steam für ARM64 | Experimentell auf dem Pi 5. Wähle **Steam herunterladen** und danach **Steam starten**. Für Sonderfälle gibt es **Details**. [Steam, FEX und ARM64-Proton einrichten](steam/ARM64.md) |
| Steam und Proton | [Anleitung für Steam Deck und x86-64-PC](steam/README.md). Über die aktualisierte Bibliothek kannst du installierte Steam-Spiele starten. |
| Windows mit Wine | Auf x86-64 lädt GALAXIO nach Bestätigung das [Wine-Community-Paket von Flathub](https://flathub.org/apps/org.winehq.Wine). Plane mindestens 4 GiB frei ein. Lege jedes eigene, portable Spiel entpackt in einem eigenen Ordner unter `~/ZOCKO/Windows/` oder `~/ZOCKO/Downloads/Windows/` auf der Datenpartition ab. Wähle **Neu suchen** und bestätige den Dateinamen vor dem Start. |
| Weitere Optionen → Windows mit Proton | Auf dem Pi kann Steam ein eigenes Windows-Spiel über **Steam-fremdes Spiel hinzufügen** öffnen, sofern die benötigte ARM64-Proton-Version verfügbar ist. |
| Retro-Emulatoren | Vorhandene und optionale Kerne für eigene Spieldateien prüfen. |

Wähle einen Titel, prüfe die Steuerung und bestätige die Installation. Das Menü nennt den benötigten freien Platz. Über denselben Eintrag kannst du die Installation entfernen. Achte auf Spielstände im Installationsordner und sichere wichtige Daten vorher. Starte ausschließlich vertrauenswürdige Spiele. Die Einrichtung läuft im Benutzerprofil. Die Laufzeiten anderer Anbieter haben eigene Aktualisierungen.

### Grafik und Anforderungen pro Spiel

**Bibliothek → R3 → Grafik für dieses Spiel** oder **System → Spiele → Weitere Optionen → Spielprofile** zeigt, was der Launcher beim nächsten Start einstellen kann. Unter **Automatisch** berücksichtigt GALAXIO unter anderem CPU, Grafiktreiber, RAM und Bildschirm. **Leistung**, **Ausgewogen**, **Qualität** und **Spielvorgabe** gelten je Titel. Bei nicht erkannten Steam-Spielen siehst du eine Empfehlung. Die Spiele können einzelne Vorgaben ignorieren. [Details zu den Startparametern und Grenzen](menu/GRAPHICS.md)

Für die 22 mitgelieferten Steam-Einträge gibt es einen Offline-Vergleich von RAM und, soweit bekannt, freiem Platz anhand der [Steam-Seiten](https://store.steampowered.com/) vom 28.12.2026. **Steam-Anforderungen** im Titel oder **System → Spiele → Weitere Optionen → Steam-Spiel prüfen** ruft nach deiner Bestätigung auch für weitere App-IDs die Steam-Daten ab. Gib die Zahl aus der Adresse des Spiels ein. An Steam gehen die App-ID und die übliche IP-Adresse. Das funktioniert ohne Steam-Anmeldung. GALAXIO speichert nur die ausgewerteten Felder unter `~/.local/share/zocko/compatibility/`. Der Abruf setzt öffentlich verfügbare Angaben voraus. Fehlende Daten bleiben offen. Bei einer Störung bleibt die letzte erfolgreiche Abfrage erhalten.

GALAXIO bevorzugt die Linux-Angaben, sonst die Windows-Angaben. Der Vergleich nutzt den für Linux sichtbaren RAM und die freie Datenpartition. Reservierter Grafikspeicher und weitere Steam-Laufwerke können das Ergebnis beeinflussen. Bei installierten Spielen wird der Platzbedarf nicht ein zweites Mal abgezogen. Valves Deck-Bewertung bezieht sich auf SteamOS. DRM, Anti-Cheat, Konten und Lizenzen bleiben spielabhängig. **Test eintragen** speichert deine eigene Einschätzung zum Spiel lokal. Nur integrierte Spiele mit Messfunktion liefern eigene Bildraten.

<a id="openttd-auf-zocko-os-installieren"></a>

### OpenTTD auf GALAXIO OS installieren

1. Wähle **Apps → Linux-Spiele → OpenTTD** oder öffne **OpenTTD** in der Bibliothek und wähle **Auf GALAXIO installieren**.
2. Wähle **Installation prüfen**. Für die Linux-Fassung von OpenTTD benötigst du mindestens 480 MiB freien Speicher. Die Steuerung erfolgt mit Maus und Tastatur.
3. Bestätige **Installieren**. GALAXIO lädt die Pakete von Alpine Linux. Nach Abschluss kannst du **Jetzt spielen** wählen. Später findest du das Spiel in der Bibliothek.

### Android und Streaming

Auf dem Pi 5 kannst du ein [separates Android-Laufwerk per USB starten](android/README.md). Falls du die Android-Umgebung aus 0.12.22 oder 0.12.23 verwendet hast, sichere vor dem Update deine Android-Spielstände. Die bisherige Umgebung lässt sich danach in GALAXIO OS nicht mehr öffnen. Das Update löscht ihre Daten nicht.

**Apps → Streaming** öffnet die Webangebote von YouTube, Prime Video, Netflix und Disney+. Die Wiedergabe geschützter Inhalte hängt vom Browser und den jeweiligen Anbietern ab. Die eigenständige Android-App zeigt nach Freigabe [installierte Apps](../SYSTEM.md#installierte-apps-auf-android) an.

Aktuelle Konsolenlizenzen lassen sich nicht pauschal in lokale PC- oder Pi-Spiele umwandeln.

## Mini-PC mit Intel J3455

**Menü** · Beim AK1 mit J3455 und ausgewählten Celeron-Modellen der gleichen Leistungsklasse prüft GALAXIO beim Navigieren zuerst die benachbarten Kacheln. Es behält unveränderte Startkacheln bei der Rückkehr, lädt Cover nach Bedarf und wartet mit Vorschauen, bis die Auswahl kurz ruht. Aktualisierungen der Cloud-Kataloge und Nachrichten teilen sich zwei Hintergrundplätze. Solange das Menü keinen Fokus hat, pausiert es die Abfragen für Neuheiten.

**Cloud** · Öffne **Cloud → Dienste → Stream einstellen → Spielvideo**. Die Voreinstellungen sind **720p bevorzugen** und **Intel-Optimierung · Automatisch**. Das Profil **Direkt** hält den Puffer bei stabiler Verbindung klein. GALAXIO lässt das HDMI-Signal unverändert. Kontrolliere beim Anbieter die tatsächlich gewählte Auflösung. Falls das Bild schwarz bleibt oder flackert, speichere den Spielstand, schalte die Intel-Optimierung aus, schließe das Cloud-Fenster und starte es erneut. Anmeldungen bleiben im normalen Profil.

**Treiber** · Bei einem einzelnen zugänglichen Intel-Grafikgerät mit i915 optimiert GALAXIO die Bildausgabe im Streaming-Fenster. Vor der Anforderung von H.264-Videobeschleunigung prüft es mit `vainfo`, ob der Treiber H.264 dekodieren kann. Unter **System → Konsole → Grafik & Leistung** zeigt **Intel · VA-API** die Fähigkeit des Treibers. Chromium wählt während des Spiels den tatsächlichen Decoder. Der private Zwischenspeicher im RAM ist bei geeigneter temporärer Partition ab 2 GiB verfügbarem RAM auf 16 MiB, ab 4 GiB auf 32 MiB begrenzt. Intel nutzt den bestehenden Mesa-Cache weiter, damit Shader beim nächsten Start verfügbar bleiben. Gespeicherte Browserprofile bleiben auf dem Laufwerk.

**Vergleich am Gerät** · Spiele bei Luna oder Xbox Cloud eine bewegte Szene. Drücke Home und öffne innerhalb einer Minute **Cloud → Dienste → Stream einstellen → Messwerte & Tests**. Vergleiche bei gleicher LAN-Verbindung, gleichem Spiel und 60-Hz-Ausgabe die empfangene Auflösung, wiedergegebenen FPS, verworfenen Bilder, Dekodierzeit und Netzlaufzeit. Ziel sind 1280 × 720 mit 60 FPS, abhängig von Anbieter, Spiel und Gerät. „Decoder unbekannt“ bedeutet, dass der Browser die Angabe nicht bereitstellt. „Intel-Videoeinheit im Cloud-Browser aktiv“ erscheint nur bei messbarer Videoaktivität im zugehörigen Chromium-Grafikprozess. Der Hinweis allein benennt keinen Codec.

**3D-Test am PC** · Wähle **System → Konsole → Grafikeinstellungen → 3D-Test → Spielelast · 30 s**. Prüfe zuerst die Kühlung. Beginne mit 1080p. Wenn die Bildrate in einzelnen Szenen einbricht, kannst du dieselben Szenen mit 720p vergleichen. Die höheren Stufen rendern intern in 2560 × 1440 oder 3840 × 2160. Der Bildschirm behält seine Auflösung und Bildfrequenz. Der Test läuft im Hintergrund, während du die Messwerte siehst. Er nutzt je zehn Sekunden für Schlucht, Industriehafen und Nachtfahrt. Der Kurztest mit Würfeln bleibt separat verfügbar.

**Ergebnis lesen** · Die Kurve zählt fertig gerenderte Bilder pro Sekunde. Für 60 FPS darf ein Bild rund 16,7 ms benötigen, für 30 FPS rund 33,3 ms. Die Anteile neben den Bildzahlen geben an, wie oft das jeweilige Zeitbudget überschritten wurde. Die Empfehlung berücksichtigt die schwächste Szene, 1 % Low und P99. Sie ändert keine Einstellungen. Ab 100 Bildern zeigt GALAXIO die Bildrate des langsamsten Prozents (1 % Low) und die Zeit, in der 99 % der Bilder fertig waren (P99). Ab 75 °C CPU-Temperatur, bei fehlender Temperatur oder weniger als 768 MiB verfügbarem RAM stoppt die Messung. Vergleiche abgeschlossene Läufe und ändere jeweils nur eine Einstellung. Der Test bewertet weder die Kompatibilität noch die Bildrate eines bestimmten Spiels.

**FPS im Spiel** · Wähle unter **Grafikeinstellungen → FPS im Spiel → Einschalten** die Anzeige für lokale Starts von Kipu & Taro, ASCHORBIT und KARDYRON. Starte das Spiel neu. Kompatible Mesa-OpenGL-Treiber zeigen Bildrate, Bildzeit und CPU-Auslastung. Spiele dieselbe Stelle mit verschiedenen Grafikeinstellungen, etwa einen Bosskampf. Die Anzeige benötigt selbst etwas Rechenzeit. Bei Vulkan, Cloud-Streams oder fehlender Treiberunterstützung erscheint sie nicht. Die Wahl bleibt gespeichert und lässt sich im selben Menü ausschalten. Für weitere Spiele findest du unter **System → Spiele → Weitere Optionen → Steam-Spiel prüfen** die veröffentlichten Anforderungen, soweit verfügbar.

Auf dem AK1 und anderen x86-64-PCs erhalten bei einer Neuinstallation ab 0.12.43 die **Startpartition, System A und System B je 5 GiB**. A startet zuerst. Das erste Update schreibt nach B und erhält A für den Rückwechsel. Danach wechseln sich die Systeme ab. ROMs, installierte Spiele, Spielstände und Einstellungen teilen sich den übrigen Platz auf **ZOCKODATA**. Der AK1-Installer erweitert die Datenpartition bei der Installation automatisch.

Bestehende PC-Installationen behalten beim Update ihre Aufteilung. Für die größeren Systembereiche ist nach externer Datensicherung eine Neuinstallation erforderlich. **Speicher erweitern** nutzt den freien Platz für Daten und verschiebt keine Systembereiche. Die 5 GiB pro System bieten Reserve. Für das übertragene Updatepaket gilt weiterhin die Grenze von 1.153 MiB.

Verwende das PC-Abbild für x86-64 auf einem separaten USB-Laufwerk. Bei erkanntem Intel Celeron J3455 mit HD Graphics 500 wählt die Grafikautomatik für PC-Spiele das Profil **Leistung**. Für N64, PSP, DeSmuME und melonDS ist bei ausreichender Reserve **Ausgewogen** möglich. Das bedeutet für unterstützte 16:9-Starts bis 1280 × 720 und bei unterstützter Bildratensteuerung ein Ziel von 30 FPS. Die Bildrate von Emulatoren bleibt an das jeweilige Spiel gebunden. Bei Spielen ohne sichere Startoptionen stelle die Grafik im Spiel selbst ein.

**CPU-Lüfter im PC** · Öffne **System → Konsole → Spiele-Boost → CPU-Lüfter**. Eine fehlende Drehzahlanzeige kann bedeuten, dass dein Board keinen Messwert an Linux liefert. Gemessene 0 U/min werden gesondert angezeigt. Bei unklarer Zuordnung oder fehlender Steuerung bleibt die Geräteautomatik zuständig. Die Modellbezeichnung allein reicht zur Freigabe nicht aus.

**Zusatzkühlung** · Du kannst die Unterstützung unabhängig vom Spiele-Boost einschalten. Die Einstellung bleibt auf dem erkannten System gespeichert. Bei 60 °C oder mehr kann GALAXIO eine mittlere Stufe anfordern, wenn die ACPI-Thermozone noch ausreichend Abstand zu ihren eigenen Schaltpunkten hat. Ab 70 °C fordert GALAXIO bei einer eindeutig zugeordneten und unterstützten ACPI-Lüftersteuerung die höchste Stufe an. Nach dem Abkühlen auf 65 °C oder weniger endet die Anforderung der höchsten Stufe. Die Wahl der Stufe ist keine Messung der tatsächlichen Drehzahl. Die Geräteautomatik kann die Anforderung übersteuern oder die gewählte Stufe bis zum Neustart beibehalten. GALAXIO schreibt keine niedrigere Stufe zum Abschalten. Die Temperaturschutzfunktionen bleiben aktiv. Bei einer Warnung über fehlende Drehzahl das Spiel beenden und die Kühlung prüfen.

**Weniger Arbeit im PC-Menü** · Ohne sichtbares Gamepad wartet GALAXIO auf die Verbindungsnachricht und prüft zusätzlich fünfmal pro Sekunde, ob ein Gerät dazugekommen ist. Bei angeschlossenem Pad bleibt die schnelle Abfrage aktiv. Unveränderte ruhende Standard-Controller benötigen weniger Verarbeitung.

**Spiele-Boost für Intel und AMD ab 0.12.45** · Unter **System → Konsole → Spiele-Boost → Boost einschalten** bestätigst du das Leistungsprofil einmal. GALAXIO speichert die Wahl und fordert beim erkannten Spiel für alle regelbaren CPU-Gruppen das Linux-Profil `performance` an. Beim Wechsel mit Home oder nach Spielende stellt GALAXIO die bisherigen Profile wieder her. Fehlt das Signal eines Spiels, läuft die Anforderung nach neun Sekunden aus. Die Taktgrenzen bleiben erhalten. Die angezeigte aktuelle Frequenz stammt von der ersten CPU-Gruppe.

Der Boost benötigt einen unterstützten CPU-Treiber mit mehreren Taktstufen und messbarer CPU-Temperatur. Bei fehlender Messung oder ab 75 °C pausiert er. Er darf bei höchstens 67 °C wieder einsetzen. Auf dem PC regelt der Grafiktreiber den GPU-Takt. Die Pi-Einstellungen für Festtakt und Übertaktung gelten ausschließlich für den Pi 5.

**Praxistest** · Starte mit ausgeschaltetem, zuvor gekoppeltem und freigegebenem Controller neu. Schalte ihn erst im Startmenü ein. Prüfe ohne manuelles Verbinden den Spielerplatz und die Bedienung. Wiederhole das Aus- und Einschalten im laufenden Spiel. Vergleiche bei gleicher Auflösung und Szene Bildrate, Bildzeiten und Temperatur mit und ohne Boost. Prüfe nach Home, ob der Boost wieder in Bereitschaft ist.

Öffne **System → Konsole → Grafik & Leistung**. Prüfe, ob die Intel-Grafik erkannt wird. Starte den 720p-Test. Ein bestandener Test belegt die Grafikfunktion, garantiert aber keine bestimmte Bildrate für ein PC-Spiel. Für lokales Steam und Spiele empfiehlt sich ein größeres, schnelles USB-Laufwerk. Nach dem Start lässt sich der freie Platz unter **System → Speicherplatz → Speicher erweitern** nutzen.

## Aufspielen

1. Sichere vorhandene Daten. Wähle für den PC einen separaten USB-Stick ab 32 GB. Für den Pi 5 brauchst du eine microSD ab 8 GB oder ab 64 GB für das große Abbild. Das Schreiben ersetzt alle Partitionen auf dem gewählten Medium.
2. Prüfe den Dateinamen und die SHA-256-Prüfsumme der heruntergeladenen Datei. Im [Raspberry Pi Imager](https://www.raspberrypi.com/documentation/computers/imager.html) kannst du unter Betriebssystem ein eigenes Image auswählen. Wähle die passende `.img.xz` oder `.img.zst` direkt aus. Überspringe die Anpassung für Raspberry Pi OS. Falls dein Schreibprogramm das Format nicht erkennt, entpacke die Datei zuerst und schreibe das enthaltene `.img` als Datenträgerabbild.
3. Wähle den Zieldatenträger anhand von Name und Kapazität aus. Gib keine interne Festplatte als Ziel an. Lass den Schreibvorgang überprüfen. Lehne nachträgliche Formatierungsangebote für unbekannte Partitionen ab.
4. Stecke den Datenträger ins ausgeschaltete Gerät. Schließe für den ersten Test möglichst HDMI, Netzwerkkabel und eine USB-Tastatur oder ein USB-Gamepad an. Wähle am PC im einmaligen Startmenü den USB-Stick. Die interne Festplatte wird vom Startskript weder partitioniert noch als Spielelaufwerk eingebunden.
5. Richte deinen Controller ein oder wähle **Weiter zu GALAXIO**. Starte zuerst ein mitgeliefertes Offline-Spiel. Über **System → Netzwerk** richtest du ein unterstütztes WLAN mit Passwort ein. Der **Powerbutton neben der Uhr** öffnet das Energiemenü. Wähle **Neu starten** oder **Ausschalten** und bestätige im zweiten Dialog. Voreingestellt ist **Abbrechen**. Du erreichst das Menü auch über **System → Energie**. Während einer laufenden Updateprüfung oder Installation sind beide Aktionen gesperrt. Warte vor dem Entfernen des Datenträgers, bis das Gerät ausgeschaltet ist. Anschließend startet der PC wieder vom üblichen Laufwerk.

## USB-Spielespeicher

1. Verwende ein USB-Laufwerk mit **exFAT** oder **FAT32**. Für Dateien ab 4 GiB brauchst du exFAT. GALAXIO sucht schreibgeschützt auf bis zu 16 freien USB-Partitionen nach genau einem geeigneten Spieleordner. Die Startplatte und bereits belegte Laufwerke bleiben außen vor. Zusätzliche Partitionen musst du weder löschen noch formatieren.
2. Lege oben den Ordner `ROMs` an. Beispiele für Einzeldateien sind `ROMs/snes/Spiel.sfc`, `ROMs/n64/Spiel.z64`, `ROMs/psx/Spiel.chd` und `ROMs/ps2/Spiel.iso`. Verwende nur eigene, vertrauenswürdige Spiele. Programme, Verweislisten und mehrteilige Disc-Formate wie CUE/BIN sind beim Direktstart ausgenommen.
3. Beende offene Spiele und Apps. Wähle **System → Konsole → Speicherplatz → USB-Spielespeicher → Als Spielespeicher nutzen**. Gibt es mehrere geeignete Laufwerke mit `ROMs`, schließe nur den gewünschten Spielestick an. Bei zwei passenden Partitionen auf demselben Stick nutze für den Test einen Stick mit nur einem Spieleordner. Unter **USB-Spiele öffnen** siehst du die erkannten Retro-Spiele.
4. Über **Beim Start verbinden** kannst du das erkannte Laufwerk für den nächsten Systemstart vormerken. Schließe es vor dem Einschalten an. GALAXIO prüft eine Kennung aus Dateisystem, Partitionsgröße und verfügbaren Hardwaremerkmalen. Bei fehlender eindeutiger Kennung ist manuelles Verbinden möglich. Verwende keine identisch geklonten Laufwerke mit der Automatik.
5. Beende das Spiel, wähle **Sicher auswerfen** und warte auf die Bestätigung. Dabei wird die Automatik ausgeschaltet. **Automatik ausschalten** allein entfernt die Zuordnung und lässt ein verbundenes Laufwerk benutzbar.

GALAXIO liest den externen Spieleordner schreibgeschützt. Die Platzanzeige gilt nur für dieses Laufwerk. Downloads, Spielstände und Updates nutzen weiter den internen Datenbereich. Kopiere neue Spiele am PC auf das Laufwerk. Nutze für das System und für USB-Updates getrennte Datenträger. Ein Update der vorhandenen Systemkarte erfordert keine neue Partition.

### ASCHORBIT-Messungen auf dem Spielestick

Die Gratis-Ausgabe ab 0.3.15 kann mit dieser Systemfunktion ihre fertigen Testberichte auf denselben Spielestick kopieren. Der Ordner `ROMs` bleibt schreibgeschützt. Die Funktion ist freiwillig und gilt bis zum Ausschalten der USB-Kopie, zum Auswerfen oder zum nächsten Neustart.

1. Beende offene Spiele und verbinde den Spielestick unter **System → Konsole → Speicherplatz → USB-Spielespeicher**. Bei Bedarf wähle **Als Spielespeicher nutzen**.
2. Wähle **ASCHORBIT-Messungen → Für diese Sitzung einschalten**. GALAXIO prüft den Stick und kopiert bis zu 32 der jüngsten Messberichte vom Gerät. Der Systemstart aktiviert die USB-Kopie auch bei einem vorgemerkten Stick nicht automatisch.
3. Starte ASCHORBIT. Wähle in **Einstellungen** zuerst **Gerätevergleich**, danach **Boss-Stresstest**. Warte jeweils auf das Ergebnis. Im Gerätevergleich nutzen Pi 5 und PC dieselben 24 Gegner und dieselbe interne Auflösung. Der Boss-Stresstest nutzt dein gewähltes Grafikprofil.
4. Beende das Spiel. Unter **USB-Spielespeicher → ASCHORBIT-Messungen** siehst du den Kopierstatus. Bei Problemen kannst du mit **Jetzt kopieren** oder **Erneut kopieren** nachholen, was noch fehlt. Warte nach **Sicher auswerfen** auf die Bestätigung. Wiederhole die Schritte auf dem anderen Gerät.

| System | Ordner oben auf dem Stick |
| --- | --- |
| Raspberry Pi 5 | `ZOCKO-MESSUNGEN/ASCHORBIT/Pi5-ARM64/` |
| AK1 und andere x86-64-PCs | `ZOCKO-MESSUNGEN/ASCHORBIT/AK1-PC-x86_64/` |

Jede JSON-Datei enthält einen Testlauf mit Bildzeiten, Auflösung, Grafikprofil, Geräteangaben und verfügbaren Sensordaten. Du kannst beide Ordner zusammen als ZIP für den Vergleich weitergeben. Es gibt keinen automatischen Upload. Die Originalberichte und Spielstände bleiben lokal. Bei fehlendem Stick kannst du später die Übertragung einschalten. Gleichnamige Dateien mit anderem Inhalt werden nicht überschrieben.

### Grafik und Bildrate vergleichen

Öffne **Retro → Optionen → Grafik für dieses Spiel**. Beginne mit **Automatisch**. In RetroArch kannst du **RetroArch-FPS anzeigen** wählen. Starte das Spiel neu und vergleiche dieselbe Szene mit **Leistung**. Achte auch auf Ruckler sowie Ton und Steuerung. Wiederholte Bilder zählen in dieser Anzeige mit. Die Auswahl der FPS-Anzeige gilt für einen Titel bis zum Neustart. [Details zu den Profilen und den einzelnen Emulatoren](menu/GRAPHICS.md)

### Nintendo 64 bei stockendem Ton

Beende das Spiel. Wähle unter **Retro → Optionen → N64 · Bild und Ton** für dieses Spiel **Ton stabilisieren**. Auf dem Pi verwendet das Profil 320 × 240, einen eigenen Renderthread und 80 ms Audiopuffer. Ein größerer Puffer kann kurze Aussetzer abfangen und den Ton etwas verzögern. Das Spieltempo bleibt unverändert. **Standard starten** verwendet das gewählte Grafikprofil. **Automatisch** versucht auf einem Pi 5 mit V3D oder einem J3455 mit HD Graphics 500 bei ausreichender Reserve 640 × 480. Bei wenig verfügbarem RAM oder hoher CPU-Temperatur wählt es 320 × 240. **Qualität** fordert 960 × 720 an. Das N64-Spezialprofil **Schärfer · 640 × 480** gibt eine feste Auflösung vor. Eine neue Auswahl unter **Grafik für dieses Spiel** setzt das N64-Spezialprofil zurück.

Die HDMI-Auflösung bleibt erhalten. Bildhilfe und CPU-Test sind für die Diagnose gedacht. Der CPU-Test ist langsamer. Die Profile wurden mit einem eigenen Testmodul unter ARM64 geprüft. Ton und Bildrate am echten Pi hängen vom Spiel und Gerät ab.

### Nintendo 64 bei schwarzem Bild

Lege das Spiel am PC in `ROMs/n64/` ab. Verwende vorzugsweise die einzelne **.z64**, **.v64** oder **.n64**. Ein ZIP- oder 7z-Archiv darf genau ein solches Spiel und kleine Begleittexte enthalten. Bei mehreren Versionen, einem Passwort oder unbekannten Dateien entpacke genau die gewünschte Variante am PC. Einfaches Umbenennen ändert das Format nicht. Ein bereits im GALAXIO-Browser geladener, noch nicht zugeordneter Download lässt sich unter **Retro → Downloads → N64-Archive** prüfen und einbinden.

GALAXIO legt die Spieldatenbank von Mupen64Plus-Next beim Start in einem privaten, beschreibbaren Ordner an. So kann der Emulator auch auf einer schreibgeschützten Karte die passenden Zeit- und Speichereinstellungen laden. Die Speicherorte deiner Spielstände bleiben gleich. Eigene Zusatzdateien unter `BIOS/Mupen64plus/` lädt der Kern bei diesen Modulstarts nicht. Andere Emulatoren behalten ihr BIOS-Verzeichnis.

Bei **Mario Party 3** starte zuerst mit **Standard starten**. Die Dateiprüfung erkennt die europäische, amerikanische und japanische Fassung anhand der Kennung und vergleicht die normalisierte Datei mit bekannten Prüfsummen. Eine abweichende Prüfsumme kann auch von einer bewussten Änderung stammen. Bei einem sofortigen Abbruch siehst du den Fehlercode und gelangst zurück zu **N64 · Bild und Ton**.

1. Beende den laufenden Emulator und öffne bei dem Spiel unter **Retro → Optionen → N64 · Bild und Ton** die Dateiprüfung. GALAXIO erkennt die Bytefolge und verwendet bei Bedarf eine vorübergehende Kopie im Arbeitsspeicher. Das Original bleibt erhalten. Der Dateikopf allein bestätigt keine vollständige oder fehlerfreie Kopie.
2. **Testbild anzeigen** startet ein eigenes Testprogramm mit drei Farbbalken für etwa fünf Sekunden. Der Test läuft ohne Ton. Bleibt auch er schwarz, prüfe **System → Systemdiagnose → Letzter Emulator** und notiere den Status oder den Fehlercode.
3. Sind die Balken sichtbar, wähle **Mit Bildhilfe starten**. Das vereinfachte Bildprofil verwendet eine Auflösung von 320 × 240 und eine synchrone Übertragung. Probiere bei Bedarf **CPU-Test starten**. Dieser Modus kann deutlich langsamer sein. **Standard starten** stellt die regulären Einstellungen für diesen Titel wieder her.

Der Test bestätigt die grundlegende Bildausgabe. Eine bestimmte 3D-Szene und die Geschwindigkeit eines Spiels auf dem Pi lassen sich daraus nicht ableiten.

### Einzelne Spiele löschen

Markiere in der **Bibliothek** eine lokale Spieldatei. Drücke **Select** (bei Standardbelegung **Share** auf PlayStation oder **View** auf Xbox). Das Fenster zeigt die Datei und gegebenenfalls zugehörige Downloads. **Abbrechen** ist vorausgewählt. Mit **B** kehrst du zur Kachel zurück. Zum Löschen wähle bewusst **Endgültig löschen** und bestätige mit **A**. Ein erneuter Druck auf Select bestätigt nichts.

Bei importierten internen Kopien bleibt der Spielstand gespeichert. Von GALAXIO verwaltete Linux- und PortMaster-Spiele haben eine eigene Bestätigung zum Deinstallieren. USB-Spiele bleiben schreibgeschützt. Bei Cloud-Titeln und fest eingebauten Spielen gibt es keine lokal löschbare Spieldatei.

Wähle **System → Speicherplatz → Spiele löschen** oder in **Retro** die Optionen des Titels und **Vom Gerät löschen**. Prüfe Dateiname, Gesamtgröße und alle aufgeführten Downloads. Die Übersicht enthält auch abgeschlossene Spieledownloads, die der Import keiner Konsole zuordnen konnte. Bei einem Archiv wird die ganze Datei entfernt. **Endgültig löschen** entfernt diese Dateien ohne Papierkorb. So werden identische Downloads beim Neustart nicht wieder eingelesen. **Abbrechen** ist vorausgewählt und die Bestätigung gilt 90 Sekunden. Spielstände, externe Originale und der sichtbare ROMs-Ordner der Startpartition bleiben erhalten. Beende vorher alle Spiele und externen Apps. Mehrteilige Spiele und unklare Zuordnungen sind gesperrt.

## Cover für eigene Spiele

GALAXIO erkennt Spiele anhand ihres Systemordners und der Dateiendung. Das gilt auch für eigene Downloads, sobald sie in der Bibliothek stehen. Bei einem unterstützten Einzel-ZIP zählt der Name der enthaltenen ROM. Downloadseite, Browserverlauf und Downloadadresse spielen für die Bildsuche keine Rolle. Beim Suchen startet GALAXIO keine Spiele.

- **Offline** Lege zum Beispiel `Spiel.png` neben `ROMs/snes/Spiel.sfc`. Auch JPG, JPEG und WebP bis 2 MiB sind möglich. Weitere Orte im gleichen Spielordner sind `covers/`, `images/`, `Named_Boxarts/` und `Named_Snaps/`. Wähle **Bibliothek → Neu suchen** nach Änderungen.
- **Automatisch aus dem Netz** Wähle **Bibliothek → Cover → Online-Suche einschalten**. Das ist freiwillig und zunächst ausgeschaltet. GALAXIO fragt beim Anzeigen sichtbarer Spiele ohne eigenes Bild den [Libretro-Bildbestand auf GitHub](https://github.com/libretro-thumbnails/libretro-thumbnails) nach einem passenden Cover ab. GitHub erhält deine IP-Adresse, den Systemnamen und einen Titel aus dem Dateinamen. Das Spiel und sein Speicherpfad bleiben lokal. Keine Anmeldung nötig.
- **Zuordnung** Die Suche unterscheidet die Konsole, beachtet Regionsangaben und erkennt auch Kürzel wie `(E)` oder `(U)`. Ohne Regionsangabe prüft GALAXIO bei Konsolen zusätzlich Europa und USA. Nicht jeder Name ist verzeichnet. Bei abweichenden Namen oder fehlenden Bildern bleibt ein vorhandenes Spielbild oder das Symbol sichtbar. Über **Retro → Spiele → Optionen → Cover auswählen** kannst du ein Bild selbst auswählen. Diese Auswahl hat Vorrang.
- **Speicher** Bis zu 384 verkleinerte Online-Bilder bleiben nach dem Ausschalten der Suche lokal verfügbar. Unter **Bibliothek → Cover → Online-Bilder löschen** kannst du die gespeicherten Online-Bilder entfernen. Eigene Bilddateien, ROMs und Spielstände bleiben erhalten.

## Startlogo und Ton

Beim Start erscheint das animierte Logo. In der bisherigen Beta ist noch das gelbe Z zu sehen. Die Animation nutzt die Auflösung des Bildschirms bis Full HD (1920 × 1080).
Bei 4K skaliert GALAXIO das Full-HD-Motiv hoch. Das anschließende Standbild hat
ebenfalls 1920 × 1080 Pixel. Dein gewählter HDMI-Modus bleibt erhalten.

Ab 0.11.6 wartet GALAXIO nach dem Einrichten der Bildausgabe zwei Sekunden auf
das HDMI-Signal. Danach spielt das System die dreisekündige Animation und hält
das fertige Logo kurz sichtbar. Openbox öffnet das Konsolenfenster direkt im
Vollbild. Das Startbild bleibt während des ersten Layouts sichtbar. GALAXIO
wartet auf die lokalen Schriften und zwei gleich große Ansichten. Bei einer
verzögerten Geräteabfrage gibt die Webseite das Menü nach 1,5 Sekunden frei.
Bleibt die Rückmeldung des Fensters aus, endet die Startabdeckung nach zwölf
Sekunden. Sie läuft während des Spielens nicht weiter. Wenn die
Animation fehlschlägt, wechselt das System nach einer Zeitbegrenzung zum
Standbild. Eine Fehlermeldung des Pi-Bootloaders erscheint noch vor diesem Ablauf.

Unter **System → Geräte → Startlogo & Ton** wählst du **Animation mit Ton** (Standard),
**Animation ohne Ton** oder **Standbild ohne Ton**. Die Auswahl gilt ab dem
nächsten Systemstart. Sie bleibt im Benutzerprofil auf der Datenpartition
erhalten. Das Öffnen des Menüs und ein Neustart der Oberfläche lösen keinen
erneuten Ton aus.

### Tonausgabe am Fernseher

1. Schalte den Fernseher vor der Konsole ein und wähle den richtigen HDMI-Eingang. Am Pi empfiehlt sich HDMI 0 neben der USB-C-Strombuchse.
2. Öffne **System → Geräte → Tonausgabe**. Wähle den zum Kabel passenden HDMI-Ausgang. Falls ein USB-Controller zusätzlich als Audiogerät auftaucht, kannst du den Fernseher als bevorzugten Ausgang speichern.
3. Hebe bei Bedarf die Stummschaltung auf und stelle eine niedrige Lautstärke ein. Wähle **Testton**. Du hörst die kurze Startsequenz. Der Test funktioniert auch bei deaktiviertem Startton.
4. Bei einem fehlenden Ausgang wähle **Neu suchen**. Wenn am Fernseher nichts ankommt, prüfe die Lautstärke am TV und starte mit eingestecktem HDMI-Kabel neu. Bereits laufende Spiele können beim alten Ausgang bleiben. Beende sie vollständig und öffne sie erneut.

Am PC kann GALAXIO auch ein inaktives HDMI-Stereoprofil der internen Soundkarte anbieten. Ist genau ein Fernseher erkannt und kein anderer Ausgang gespeichert, kann GALAXIO von der ungenutzten internen Lautsprecherausgabe auf HDMI wechseln. Wähle bei mehreren Ausgängen den Fernseher unter **System → Geräte → Tonausgabe** und dann **Testton**. So speicherst du den Anschluss auch für den nächsten Start. Das frühe Standbild bleibt stumm. Bei **Animation mit Ton** gibt ein stiller Vorlauf dem Fernseher Zeit zum Aufwachen.

Beim PC erscheint das Standbild beim Start der grafischen Oberfläche bereits während der Audiovorbereitung. Die Wartezeit im BIOS oder UEFI vor dem ersten Startbild bleibt davon unabhängig. Ziehe einen nicht mehr benötigten Installationsstick bei ausgeschaltetem PC ab.

Das PC-Menü reagiert sofort auf einen Richtungsdruck. Hältst du die Richtung, wiederholt sich die Bewegung nach 290 Millisekunden und dann alle 90 Millisekunden. Im aktiven Konsolenmenü fragt GALAXIO bei langsamer Bildfolge ein angeschlossenes Pad zusätzlich zwischen zwei Bildern ab. Diese Abfrage pausiert bei Spielen und bei Fokusverlust.

Der Pi bevorzugt beim Start die gespeicherte Ausgabe und sonst einen angeschlossenen HDMI-Ausgang. GALAXIO hebt eine Stummschaltung nie automatisch auf. Die Meldung nach dem Testton bestätigt die Wiedergabe durch den Audiodienst. Sie kann weder das Kabel noch die Lautsprecher prüfen.

Der interne Spieler startet Spiele mit Ton und merkt sich die letzte manuelle Wahl bei **Ton an / Ton aus**. Die aktualisierten NES-Module **Prismapuls** und **Nebelwacht** erzeugen Toneffekte bei Aktionen und Treffern. Bereits gespeicherte ältere ROM-Dateien bleiben unverändert. Öffne die neue Fassung im Game Center. Bei **Tiefenlot** kannst du mit A einen Toneffekt auslösen.

## WLAN und Update von 0.11.3

**Einmaliger Umstieg von 0.11.3 oder 0.11.4** · Sichere wichtige Spielstände und lass die SD-Karte im Pi. Wenn das WLAN ausfällt, kannst du ein Android-Telefon mit Internet per USB-Datenkabel an eine USB-A-Buchse des eingeschalteten Pi anschließen. Aktiviere am Telefon **USB-Tethering**. Öffne **System → Netzwerk** erneut. Bei einem kompatiblen Telefon zeigt GALAXIO **LAN verbunden**. Die Übertragung kann mobile Daten verbrauchen. Alternativ eignen sich LAN oder WLAN.

Öffne **System → Softwareupdate**, wechsle von **Stabil** auf **Beta**, wähle **Jetzt prüfen** und installiere 0.12.55. Ein Zwischenschritt über 0.11.4 oder 0.11.5 ist nicht nötig. Wähle **Neustart zum Testen**, lass die Stromversorgung angeschlossen und prüfe die Versionsnummer in **System**. Nach dem Wechsel kannst du [neuere Versionen offline vom USB-Stick installieren](#update-vom-usb-stick).

Trenne nach dem erfolgreichen Update die USB- oder LAN-Verbindung. Wähle **System → Netzwerk** und dein privates WLAN. Über **Anzeigen** und **Verbergen** kannst du deine Eingabe kontrollieren. Verdecke das Passwort vor Bildschirmfotos. Bei einem zweiten Versuch ist das Feld wieder leer. GALAXIO speichert das WLAN-Profil auf der unverschlüsselten Datenpartition.

GALAXIO wartet bis zu 90 Sekunden auf die Anmeldung und die Adressvergabe. Eine angezeigte IP-Adresse bestätigt den lokalen Netzwerkzugang. Prüfe danach mit **Jetzt prüfen** den Zugriff auf den Update-Server. Falls die Verbindung fehlschlägt, notiere den WLAN-Code. Teile keine Zugangsdaten.

- **WLAN 02** · Netzwerk oder Adapter nicht gefunden. Suche erneut.
- **WLAN 03** · Die Anmeldung ist fehlgeschlagen. Prüfe das Passwort und die Einstellung WPA2 oder WPA3.
- **WLAN 04** · Keine nutzbare IP-Adresse. Prüfe die automatische Adressvergabe (DHCP) am Router.
- **WLAN 05 oder 06** · Zeitüberschreitung oder Abbruch. Prüfe Empfang und Routerzugriff.
- **WLAN 07 bis 09** · Profil, Statusabfrage oder Speicherung prüfen. Bei 09 bleibt die aktuelle Verbindung bestehen.

Wenn beim selben WLAN mehrere Frequenzen erkannt werden, kannst du nach einem Fehler **2,4 GHz versuchen** wählen. Das gewählte Profil bleibt dann auf diesem Frequenzband. Bei einem gemischten WPA2/WPA3-Netz gibt es zusätzlich **Mit WPA2 versuchen**. Dieser ausdrücklich gewählte Modus nutzt WPA2 ohne geschützte Management-Frames. Er ändert keine Routereinstellungen und steht bei reinen WPA3-Netzen nicht zur Verfügung. Beim nächsten Einrichten kannst du wieder den Standard wählen.

## Controller zwischen AK1 und Pi 5 wechseln

GALAXIO merkt sich die Kopplung auf jeder Konsole auch nach einem Update. Wenn ein Pad nach dem Wechsel auf eine andere Konsole die frühere Verbindung nicht mehr akzeptiert, kann es in der Suche erscheinen und trotzdem die Kopplung ablehnen.

1. Trenne das Pad auf der bisher verwendeten Konsole unter **System → Geräte → Controller & Bluetooth** oder schalte diese Konsole aus. Lass andere gleichnamige Pads ausgeschaltet. Nimm eine USB-Maus, Tastatur oder einen zweiten Controller für die Bestätigung.
2. Öffne auf der Zielkonsole **System → Geräte → Controller & Bluetooth**. Ist dein Pad dort gespeichert, versuche zuerst **Verbinden**. Scheitert das nach dem Wechsel, wähle nur für dieses Pad **Kopplung entfernen → Entfernen und suchen**. Bei einem neuen Gerät genügt **Geräte suchen**.
3. Ziehe das USB-Kabel vom ACEGAMER ab. Halte am ausgeschalteten Pad **SHARE + PS** gedrückt, bis die Leiste schnell blinkt. Wähle den passenden **Wireless Controller** und **Koppeln**. Bestätige eine Rückfrage nur für dein eigenes Pad.
4. Prüfe **Kopplung gespeichert** und den Spielerplatz. Falls die Eingabe aussteht, öffne **Spielerplätze** und wähle je nach Anzeige **Eingabe verbinden** oder **Pad neu verbinden**. Bei einem Fehler findest du unter **System → Hilfe → Systemdiagnose → Treiber & Fehlerbericht** Hinweise zur Kopplung.

Beim erneuten Wechsel kann je nach Controller wieder eine Kopplung nötig sein. GALAXIO entfernt keine gespeicherten Geräte ohne Bestätigung.

## Controller und Bluetooth

Für die erste Auswahl brauchst du eine Eingabe am Gerät. Schließe eine USB-Maus, eine Tastatur oder ein kabelgebundenes Gamepad an oder nutze einen erkannten Touchscreen. Der Assistent erscheint einmal pro Profil. Unter **System → Geräte → Controller & Bluetooth** kannst du ihn jederzeit erneut öffnen. Die Auswahl funktioniert mit Pfeiltasten und Enter, mit dem Steuerkreuz und A oder per Klick und Berührung. B oder Esc überspringt die Einrichtung.

Der Assistent und die Geräteübersicht passen sich an die Bildschirmgröße an. Auch bei WQHD und 4K wachsen Gerätenamen, Spielerplätze und Kopplungscodes mit dem Systemmenü. Die Titelleiste und die Zurück-Taste bleiben beim Scrollen sichtbar.

| Gerät | Schritt im Assistenten |
|---|---|
| USB-Gamepad, Maus oder Tastatur | Direkt anschließen und eine Taste drücken oder die Maus bewegen. Ein reines Ladekabel überträgt keine Eingaben. |
| Unterstützte Sixaxis-, DualShock-3- und DualShock-4-Modelle | **USB-Kopplung starten** wählen. Über ein USB-Datenkabel verbinden, bei Bedarf erneut anstecken und die Anfrage für den eigenen Controller bestätigen. Nach der Erfolgsmeldung das Kabel abziehen und PS drücken. Dies kann die bisherige Konsolenzuordnung ersetzen. |
| PS4-kompatibles Bluetooth-Pad, etwa ein „Wireless Controller“ | USB abziehen. Am ausgeschalteten Pad **SHARE + PS** bzw. **SHARE + Home** gedrückt halten, bis die Leiste schnell blinkt. Je nach Modell kann die Tastenkombination abweichen. **Geräte suchen** wählen, das eigene Pad auswählen und **Koppeln** bestätigen. |
| DualSense | USB abziehen, am ausgeschalteten Controller Create und PS halten, bis die Lichtleiste blinkt. **Geräte suchen** wählen, Controller auswählen und **Koppeln** bestätigen. |
| Xbox mit Bluetooth | Controller einschalten, Kopplungstaste halten, bis das Logo schnell blinkt, dann suchen und koppeln. Manche Xbox-Controller haben keinen Bluetooth-Modus. |
| Pro Controller für Switch oder PC, etwa das GGiking-Zweierset | **Pro Controller** wählen. Zum ersten Koppeln beim GGiking **Home drei Sekunden** gedrückt halten, bis die LEDs nacheinander blinken. **Geräte suchen** öffnen und das eigene Pad koppeln. Bei gleichen Namen die Adresse prüfen. Dann das zweite Gerät einzeln koppeln. Bei umschaltbaren Pads kann der Name je nach Xbox- oder Nintendo-Modus abweichen. Zum Wiederverbinden denselben Modus wählen. |
| Original-Joy-Con der ersten Switch | **Joy-Con** wählen. An der Innenschiene SYNC halten, bis die LEDs laufen. Unter **Geräte suchen** L und R nacheinander koppeln. Eine Seite wird quer mit SL und SR oben verwendet. Beide Seiten bilden zusammen ein Gamepad. Unterstützt wird ein Paar. |
| Wii Remote und Wii Remote Plus | **Wii Remote + Nunchuk** wählen. Die rote SYNC-Taste unter dem Batteriedeckel drücken, suchen und koppeln. Im Menü bestätigen A oder 2, zurück führen B oder 1. Den Nunchuk an der Wii Remote einstecken. |
| Bluetooth-Tastatur oder -Maus, weitere Gamepads | In den Kopplungsmodus versetzen, suchen und das Gerät auswählen. Angezeigte Codes vergleichen. Bei der Aufforderung zur Eingabe an der neuen Tastatur die Ziffern einschließlich führender Nullen und Enter tippen. |

**Wii-Spiele in Dolphin** haben einen eigenen Modus. Unter **Wii Remote + Nunchuk → Real Wii Remote** kannst du für Spieler 1 eine echte Fernbedienung suchen lassen. Standardmäßig bleibt das ausgeschaltet. Die Fernbedienung kann vom Linux-Treiber belegt sein. Für den direkten Dolphin-Betrieb gegebenenfalls die Menüverbindung lösen, Dolphin starten und die Fernbedienung mit SYNC suchen lassen. Für Zeigerfunktionen wird eine Infrarotleiste benötigt. Je nach Spiel brauchst du MotionPlus oder Nunchuk. Der Schalter betrifft nur Wii. Ein GameCube-Spiel behält seine eigenen Einstellungen. Joy-Con 2, Aufwecken eines stromlosen Pi und mehrere gleichzeitig zusammengefasste Paare sind nicht vorgesehen.

Bluetooth wird beim Start aktiviert. Die Suche läuft 30 Sekunden, die separate USB-Kopplung 60 Sekunden. GALAXIO sendet keine Tastatureingaben an einen Server. Nur bestätigte Geräte erhalten eine dauerhafte Zuordnung in der privaten Bluetooth-Ablage auf dem Startmedium. Das System behält sie bei A/B-Updates. Bei einem neuen Image oder anderen Bluetooth-Adapter muss man gegebenenfalls neu koppeln.

**Kopplung starten** · Die Bluetooth-Sichtbarkeit der Konsole bleibt bei der Suche ausgeschaltet. Erst wenn du für ein Gerät **Koppeln** oder **Jetzt koppeln** wählst, lässt GALAXIO die dauerhafte Kopplung am ausgewählten Funkadapter zu. Die Freigabe endet automatisch nach Abschluss, Abbruch oder Zeitüberschreitung. Du kannst den laufenden Versuch mit **Kopplung abbrechen** beenden. Bestätige eine Rückfrage nur für dein eigenes Gerät.

**Kopplung fehlt oder ist nur vorübergehend** · Versetze das Pad wieder in den Kopplungsmodus. Öffne unter **Controller & Bluetooth → Spielerplätze** den wartenden Controller und wähle **Jetzt koppeln**. Falls er dort fehlt, öffne **Geräte suchen** und wähle ihn erneut aus. Bei einer vorübergehenden Verbindung ohne Eingabe kann GALAXIO dabei das ausgewählte PS4-kompatible Pad kurz trennen. Der Dialog weist darauf hin. Bleibt die Kopplung erfolglos, achte auf den Hinweis im Menü. Für die Fehlersuche helfen der genaue Wortlaut und die angezeigte GALAXIO-OS-Version.

**Kopplung prüfen** · **Kopplung gespeichert** bestätigt, dass der Bluetooth-Dienst eine dauerhafte Kopplung meldet. Bei **Freigabe fehlt** wähle für dein eigenes verbundenes Pad **Pad freigeben**. Die Spielernummer erscheint, sobald Linux die Spieltasten bereitstellt. Prüfe danach, ob das Pad nach dem Aus- und Einschalten wieder Eingaben liefert.

**Koop mit zwei Pads prüfen** · Verbinde beide Controller vor dem Spielstart und prüfe die beiden Spielerplätze. Halte die linken Sticks erst einzeln und dann gleichzeitig deutlich zur Seite. Unter **Controller & Bluetooth → Spielerplätze** steht bei jedem eindeutig zugeordneten Gamepad während der Bewegung **Aktiv**. Das zeigt, was im Menü ankommt. Bei mehreren Pads ohne eindeutige Gerätekennung bleibt diese Anzeige aus. Für den Vergleich mit USB steckt das Kabel nur im ersten Pad. Bewege in Kipu & Taro beide Figuren gleichzeitig in verschiedene Richtungen und springe abwechselnd. Halte mit einem Pad die Richtung, während du am zweiten mehrmals springst. Tausche anschließend die Rollen. Bleibt eine Figur stehen, prüfe die Pads jeweils einzeln unter **System → Geräte → Controller testen**. Wichtig sind dabei der betroffene Spieler, der Funkmodus und ob das Pad dabei blinkt. Kipu & Taro 1.7.0 ordnet die Eingaben über SDL selbst zu. Die Spielernummer im GALAXIO-Menü allein beweist die Zuordnung im Spiel nicht.

**Nach einem Neustart** · Schalte das gespeicherte Pad ganz normal ein. Beim DualShock 4 reicht ein kurzer Druck auf **PS**. Zum Wiederverbinden ist keine Gerätesuche nötig. GALAXIO versucht die Verbindung auch bei geschlossenem Menü und wenn du den Controller erst später einschaltest. Auf dem Pi 5 und auf PCs ohne erkannten Akku nutzt GALAXIO bei geeigneten Funkadaptern die schnellere Verbindungsannahme von BlueZ. Das kann etwas mehr Strom kosten.

Schalte ein einmal gekoppeltes und freigegebenes Gamepad beim nächsten Start normal ein. Lass die Kopplungstasten los. Ab 0.12.46 versucht GALAXIO bereits während des Startlogos, einen bekannten Controller zu erreichen. Die Suche nach freigegebenen Pads läuft anschließend auch im Menü weiter. Ein kurz verlorener Spieleranschluss kann erneut verbunden werden. Eine bewusst getrennte Verbindung bleibt zunächst pausiert. Prüfe unter **System → Geräte → Controller testen**, ob die Eingaben ankommen.

**Ab 0.12.47** · Wenn der Bluetooth-Dienst beim Startlogo noch hochfährt, prüft GALAXIO bis zu zwei Sekunden lang, ob der Adapter und die gespeicherten Controller bereit sind. Ein gerade verlorener Spieler bekommt während der kurzen Trennphase Vorrang vor schlafenden Pads. Ein einzelnes Pad bedient das Menü vorübergehend als Spieler 1. Seine manuelle Zuordnung bleibt für das nächste gemeinsame Spiel gespeichert. USB hat weiterhin Vorrang.

**Zusätzliche Adapter** · PC und Pi 5 enthalten Firmware für weitere Atheros-Bluetooth- und WLAN-Sticks. Auf dem Pi kommen unter anderem Intel-, MediaTek- und Qualcomm-Funkadapter sowie Realtek-USB-Netzwerkadapter hinzu. Der PC unterstützt weitere Intel-WLAN-Generationen, Qualcomm ath12k, ältere Radeon-Grafikkarten und Cirrus-Verstärker. Realtek-Kartenleser werden auf dem PC früher geladen. Ob ein bestimmtes Gerät funktioniert, hängt von der genauen Chipversion und den verfügbaren Linux-Treibern ab.

Ab 0.12.45 wartet GALAXIO auch auf einen verspäteten Systembus. Bei einem kurzen Verbindungsabbruch kann ein bekanntes Pad einen zweiten Versuch bekommen. Bei der Neuanmeldung verwirft GALAXIO alte Tastenzustände. Mehrere Eingabeschnittstellen desselben Bluetooth-Geräts sollen nur einen Platz belegen. Bei Emulatoren mit virtuellen Spieleranschlüssen prüft GALAXIO alle 350 ms auf Geräte- und Platzwechsel. Bleiben die Geräte unverändert, genügt eine vollständige Kontrolle etwa alle drei Sekunden. Die laufende Tasten- und Stickverarbeitung ist davon unabhängig.

**Automatik prüfen** · Öffne **System → Geräte → Controller & Bluetooth**. Bei **Freigabe fehlt** wähle für dein eigenes gespeichertes Pad **Verbinden**. Bei bereits verbundenen Pads heißt die Auswahl **Pad freigeben**. **Trennen** pausiert die eigenen Versuche für dieses Gerät bis zum manuellen Verbinden oder zum Neustart. **Kopplung entfernen** löscht die Zuordnung. Prüfe bei abgewiesener Kopplung, ob der Controller im richtigen Modus läuft oder sich mit einer anderen Konsole verbindet.

**Wann verbindet sich das Pad?** Bei freiem Funk versucht GALAXIO bekannte PS4-, Pro- und Xbox-Controller und geeignete klassische Gamepads in kürzeren Abständen wieder zu erreichen. Parallele Verbindungsversuche, eine Gerätesuche und weitere gespeicherte Pads können das verzögern. Wenn schon ein Funkpad spielt, haben dessen Eingaben Vorrang. Dann steigen die Abstände je nach Gerät auf bis zu 24 oder 60 Sekunden. Manche Pads bauen die Verbindung selbst auf.

**Nur kurz verbunden** · Verschwindet die Spielernummer gleich wieder, öffne innerhalb einer Minute **Controller & Bluetooth**. Je nach Meldung von Linux zeigt GALAXIO an, ob das Pad oder die Konsole die Verbindung getrennt hat oder ob eine Funkantwort fehlt. Das grenzt die Fehlerstelle ein. Der Grund für das Ausschalten des Controllers kann dabei offenbleiben. Wenn das Pad aus ist, drücke einmal kurz **PS** oder **Home**. Die gespeicherte Kopplung bleibt erhalten.

### Spielerplätze

1. Schalte die bereits gekoppelten Controller nacheinander ein. **System → Controller & Bluetooth → Spielerplätze** zeigt die aktuelle Reihenfolge. Die Zuteilung funktioniert auch bei geschlossenem Menü.
2. **USB hat Vorrang.** Ohne USB bekommt der erste einsatzbereite Funkcontroller Platz 1, der zweite Platz 2. Steckst du ein USB-Gamepad ein, übernimmt es Platz 1 und beide Funkcontroller rücken auf 2 und 3. Wenn du das Kabel ziehst, rücken sie wieder auf. Ab dem fünften Controller wartet das nächste Gerät auf einen freien Platz.
3. **Controller 1** steuert das Menü und die Browsernavigation. PS oder Home holt GALAXIO zurück. Halte die Taste im Notfall zwei Sekunden allein gedrückt und lasse sie los. Diese Notfallfunktion bleibt auf allen unterstützten Gamepads aktiv.
4. Zum **Tauschen** wählst du einen Controller und dann eine verfügbare Nummer. USB behält Vorrang. **Automatisch zuordnen** hebt den manuellen Tausch auf. Kopplung, Kalibrierung und Belegung bleiben erhalten.

**Pro Controller** · Bei unterstützten Geräten mit dem Linux-Treiber hid-nintendo zeigt die Anzahl der leuchtenden Spieler-LEDs die Nummer an. Für Spieler 2 leuchten die ersten beiden LEDs. Die Anzeige im Menü funktioniert auch ohne steuerbare LEDs. Jedes unterstützte Pro-Pad liefert seine Eingaben getrennt. Ein Joy-Con-Paar zählt als ein Controller. Bei einer **Wii Remote** markiert eine einzelne blaue LED den Spielerplatz, sofern der Treiber sie steuern kann. Ein Nunchuk belegt keinen weiteren Platz.

**Eingabe ausstehend** bedeutet, dass die Bluetooth-Verbindung steht und Linux noch keine Gamepad-Eingabe bereitstellt. Der angezeigte Platz ist vorläufig. GALAXIO zählt das Pad erst, wenn es einsatzbereit ist. Ein funktionierendes Pad bleibt bedienbar.

Bei bereits gekoppelten und vertrauenswürdigen klassischen Bluetooth-Gamepads fordert GALAXIO das fehlende Eingabeprofil automatisch an. Bei erkannten PS4-kompatiblen Pads wie **Wireless Controller** beginnt die Prüfung direkt nach der Verbindung. Meldet ein solches Pad oder ein erkannter Pro Controller eine blockierte oder unvollständige Verbindung, kann GALAXIO sie einmal pro Gerät und Systemstart gezielt neu aufbauen. Die Kopplung bleibt erhalten. Bei unterstützten Pro Controllern sendet GALAXIO die Spieler-LEDs nach der Zuordnung erneut.

**PS4 am Pi 5 ab 0.12.53** · Bei den Kennungen 054C:09CC und 054C:05C4 wartet GALAXIO eine laufende Verbindungsanfrage ab. Lass den Controller eingeschaltet. Meldet der Bluetooth-Dienst, dass er noch beschäftigt ist, wartet GALAXIO kurz und versucht es erneut. Bei einem festhängenden Eingabekanal kann GALAXIO die Verbindung dieses Pads einmal pro Systemstart neu aufbauen. Das setzt eine gespeicherte, freigegebene Kopplung und einen eindeutig erkannten Controller voraus. Ein aktives Gamepad oder ein USB-Anschluss desselben Pads hat Vorrang.

**Test am Pi 5** · Drücke am bereits gekoppelten Pad kurz **PS**. Prüfe unter **System → Geräte → Controller & Bluetooth → Spielerplätze** die Spielernummer. Teste Steuerkreuz und Kreuz unter **System → Geräte → Controller testen**. Bleibt die Eingabe aus, wähle mit einer Tastatur oder einem zweiten Controller **Pad neu verbinden**. Falls das Pad dabei ausgeht, drücke kurz **PS**. Bei **Kopplung abgewiesen** prüfe den [Wechsel zwischen AK1 und Pi 5](#controller-zwischen-ak1-und-pi-5-wechseln). Bei anderen Meldungen hilft für die Diagnose die genaue Statuszeile einschließlich der Gerätekennung. Die Bluetooth-Adresse kannst du auf Fotos abdecken.

**Pad neu verbinden** · Bei ausstehender Eingabe zeigen die Spielerplätze, sofern gemeldet, die Gerätekennung und die letzte Antwort zum Eingabeprofil. „Profil bestätigt“ bedeutet, dass der Bluetooth-Dienst die Anfrage angenommen hat. Bei einem weiterhin blockierten, eindeutig identifizierten PS4-kompatiblen Controller kannst du die Funkverbindung gezielt neu aufbauen. GALAXIO prüft vorher noch einmal den Spielerplatz und verbundene USB-Geräte. Die Kopplung bleibt erhalten.

**Keine Eingabe erkannt** · Wähle auf der Seite **Spielerplätze** mit einem anderen Eingabegerät den betroffenen Platz und dann **Eingabe verbinden**. Alternativ schalte nur das betroffene Pad aus und wieder ein. Für einen Einzeltest ziehe andere USB-Gamepads ab und schalte nur das gewünschte Funkpad ein. Sobald es als Controller 1 erscheint, bewege das Menü mit dem Steuerkreuz. Prüfe einen zweiten Controller unter **System → Controller testen** oder im Mehrspielermodus. Eine LED allein bestätigt keine Tastenfunktion.

**Zwei gleiche Pads** · Auf der Seite **Spielerplätze** steht bei gleichen Gerätenamen ein lokales Kürzel. So kannst du beide Einträge beim Platztausch verfolgen. Unter **System → Controller testen** siehst du die Nummer des gerade verwendeten Browser-Pads. Der Browser vergibt diese Nummer selbst. Sie kann von der Spielernummer abweichen und sich nach einer neuen Verbindung ändern. Melden sich beide Geräte im Browser mit demselben Profil, gelten Belegung und Stickeinstellungen für beide. Der Test weist darauf hin.

**Für den ersten Funktionstest** · Schalte Turbo aus. Bewege die Sticks einzeln, drücke die Schultertasten und prüfe unten und rechts am Tastenfeld die Funktionen Bestätigen und Zurück. Die aufgedruckten Buchstaben können je nach Modus abweichen. Falls der Controller es unterstützt, vergleiche Bluetooth und PC-Modus über ein USB-Datenkabel. Nach einem Moduswechsel können Gerätekennung und Spielerplatz wechseln. Cloud-Dienste ordnen Pads selbst zu. Die beiden GGiking-Controller wurden bisher nur durch simulierte Eingabegeräte mit gleichem Namen und gleicher Kennung abgebildet. Gyroskop, Vibration, Screenshot und Aufwecken am Pi sind ungeprüft.

Geht Controller 1 aus, übernimmt ein anderer verfügbarer Controller. Bei automatischer Zuordnung reiht sich ein zurückkehrender Funkcontroller wieder hinten ein. Manuelle Platzwünsche berücksichtigt GALAXIO, sobald die entsprechenden Geräte wieder verfügbar sind. Ohne Seriennummer kann die Wiedererkennung vom USB-Port abhängen. Gleiche Geräte ohne eindeutiges Merkmal können die Plätze tauschen. Wenn nur ein Controller verbunden ist, bedient er das Menü auch dann, wenn für ihn eine andere Nummer gespeichert ist.

**Im Spiel** · Mit den [Standardprofilen für lokale Emulatoren](#gamepads-im-emulator) kannst du weitere Controller im laufenden Spiel einschalten. Ein neues USB-Gamepad hat auch dabei Vorrang vor Funk. Innerhalb derselben Gruppe bleibt die Reihenfolge der Anmeldung erhalten, solange du keine eigene Reihenfolge gewählt hast. Cloud- und Remote-Clients verwalten ihre Anschlüsse selbst.


**Belegung im Spiel** · Beim integrierten Einzelspieler steuert der Master das Spiel. Halte die Wii-Fernbedienung quer mit dem Steuerkreuz links. Die Tasten **2 / 1** übernehmen A / B, **+ / −** Start / Select. Die B-Taste auf der Rückseite öffnet die Pause. Halte die Fernbedienung im Menü und in der Pause aufrecht. Bei RetroArch gelten die Profile des ausgewählten Systems. Spiele mit zusätzlichen Tasten oder zwei Analogsticks benötigen ein entsprechend ausgestattetes Gamepad.

**Super Nintendo** · Bei automatischer Auswahl für SFC und SMC startet GALAXIO OS mit **RetroArch · bsnes**. Wenn du bereits einen festen Kern gewählt hast, gilt diese Wahl weiterhin. Unter **Retro → Systeme → Super Nintendo** kannst du den Standard ändern. Bei einer Einstellung für ein einzelnes Spiel hat diese Vorrang. Speicherstände aus dem Emulator sind zwischen verschiedenen Kernen nicht immer austauschbar. Sichere sie vor einem Wechsel. FIG-Dateien nutzen den alten Kern mednafen_snes. Dieser konnte im Test beim Beenden abstürzen. Für Lynx-Dateien mit der Endung LYX wählt GALAXIO mednafen_lynx. Für PlayStation-CDs öffne die passende CUE-Datei mit den vollständigen zugehörigen Tracks oder ein unterstütztes CHD-Abbild. Eine einzelne BIN-Datei reicht für die mitgelieferten PS1-Kerne häufig nicht aus.

**Wenn der Emulator einen Controller nicht erkennt** · Verbinde zuerst den Controller, prüfe seinen Platz, beende den Emulator vollständig und starte das Spiel erneut. Bei neuer Hardware werden die Profile beim Start erstellt. Persönliche Konfigurationen bleiben erhalten. Unter **System → Systemdiagnose** siehst du, wie viele Geräte ein Profil erhalten haben. Dort steht auch, welcher native Emulator zuletzt gestartet wurde und ob er noch läuft, normal beendet wurde oder einen Fehler gemeldet hat. GALAXIO speichert dafür weder Spielnamen noch Pfade. Beim Neustart geht diese Anzeige verloren.

**Zurück ins Menü** holt dich ein kurzer Druck auf die unterstützte Guide-, PS- oder Home-Taste. Alternativ nutze L1 + R1 + Start oder Super + Z. Das Spiel kann im Hintergrund weiterlaufen. Ein vollständig ausgeschalteter Pi 5 empfängt keine Bluetooth-Tastendrücke. Schalte ihn über die Einschalttaste oder die Stromversorgung ein. Am PC hängen Start und Aufwecken von der Gerätefirmware ab.

### Erster Test am Raspberry Pi 5

1. Starte mit HDMI 0, USB-Tastatur oder USB-Gamepad und ohne zusätzliche USB-Funkadapter. Prüfe, ob die Eingabe im Assistenten angezeigt wird. Bei fehlendem Funkadapter bleibt die USB-Bedienung verfügbar.
2. Kopple das Gamepad. Teste nach dem Abziehen des Kabels Pfeile, A und B, ein Offline-Spiel, Ton und die Rückkehr zum Menü. Prüfe Maus und Tastatur auch bei verbundenem Gamepad.
3. Wähle **System → Energie → Neu starten**. Schalte das Gamepad wieder ein. Prüfe, dass es ohne erneute Kopplung funktioniert und die Spieleauswahl erscheint.
4. Prüfe danach WLAN oder LAN, **System → Softwareupdate** und die gewünschte Remote-Verbindung. Für ein erstes Streaming-Ergebnis empfiehlt sich ein LAN-Kabel. Bei einem Fehler notiere Modell, Controller, Verbindung, betroffene Aktion und die angezeigte Meldung.

## Spiele und Bedienung

- Die Oberfläche unterstützt Touch, Maus, Tastatur und Gamepad. In einem externen Spielfenster holt **Super + Z** die Oberfläche nach vorn. Ein unterstützter Controller kann dafür **L1 + R1 + Start** verwenden. **Alt + F4** schließt das Vordergrundfenster. Speichere zuerst deinen Fortschritt.
- **Spiele und Systeme suchen** · Klicke oder tippe in die Suchzeile. Mit dem Controller drückst du **Y** oder vom ersten Treffer aus **↑** und **A**. Wähle die Buchstaben mit Steuerkreuz und **A**. **X** löscht ein Zeichen, **Y** setzt ein Leerzeichen. **Start**, **Suchen** oder die Eingabetaste übernehmen den Text. Der erste Treffer wird markiert. **B** verwirft die Eingabe. Über **Leeren → Suchen** siehst du wieder alle Einträge. Die Suche bleibt innerhalb des aktiven Filters in Bibliothek, Retro, Game Center, Store und Cloud. Unter Retro findest du auch die mitgelieferten Spiele. Den vollständigen Online-Katalog eines Cloud-Dienstes erreichst du beim Anbieter.
- Öffne **Cloud → Dienste → Amazon Luna** oder einen anderen Cloud-Dienst. Das eigene Chromium-Fenster startet im Vollbild. Mit dem Controller hältst du **Share + Options** (PlayStation) oder **View + Menü** (Xbox) mindestens 1,2 Sekunden gleichzeitig und lässt los, um die Websteuerung zu erreichen. Nutze für Anmeldungen die offiziellen Einstiege unter **Cloud → Dienste**. **Guide / PS / Home** oder **Super + Z** holt GALAXIO nach vorn. Die Website kann für ihren eigenen Videoplayer eine zusätzliche Bestätigung verlangen.
- **Xbox Cloud und Cookies** · Bei erkannten Microsoft-Cookiebannern schaltet GALAXIO die Zeigersteuerung ein. Wähle mit dem linken Stick und **A/Kreuz** selbst eine Schaltfläche. Bleibt ein anderer Dialog stehen, halte **View + Menü** oder **Share + Options** gemeinsam etwa zwei Sekunden gedrückt und lasse beide los. **R3** wechselt zurück ins Spiel.
- **Microsoft-Anmeldecode** · Wähle das erste Codefeld aus. Die Bildschirmtastatur bleibt bei erkannten zusammengehörigen Feldern geöffnet. Wähle jede Ziffer mit dem Steuerkreuz und bestätige mit **A/Kreuz**. Der Fokus springt auf der Microsoft-Seite weiter. Mit **B/Kreis** schließt du die Bildschirmtastatur. Du kannst auch direkt eine USB-Tastatur verwenden.
- **Xbox Cloud und Google-Anmeldung** · Gib deine E-Mail-Adresse über die Bildschirmtastatur ein. Bei erkanntem Google-E-Mail-Feld schließt **Start** die Tastatur und blendet einen möglichen Vorschlag aus. Bewege den Zeiger mit dem linken Stick auf **Weiter** und drücke **A**. Du entscheidest selbst über die Anmeldung. Falls ein Xbox-Hinweis erscheint, drücke **B**. Bei einem eindeutig erkannten Zusatzfenster schließt **B** dieses Fenster. Über **Home → Verbindung beenden** kannst du den lokalen Stream verlassen.
- **Nach der Anmeldung** · Beim ersten erkannten Live-Spiel in einem Luna- oder Xbox-Hauptfenster wechselt GALAXIO von der Websteuerung zurück zur Spielsteuerung. Die Erkennung braucht einige Sekunden. Anmeldefenster, aktive Textfelder, Bildschirmtastatur und geöffnete Werkzeugmenüs haben Vorrang. Bleibt der Mauszeiger am Stick hängen oder scrollt die Seite, schließe die Tastatur mit **B / Kreis**, lasse alle Tasten los und drücke **R3** einmal. Auch das Spiel kann auf R3 reagieren. Du kannst die Websteuerung später wieder manuell einschalten.
- **Späte Steuerung bei flüssigem Video** · Vergleiche beide Sticks unter **System → Controller testen** mit den Bewegungen im Spiel. Lass die Sticks los und beobachte **Roh**. Das ist der Ausschlag vor der GALAXIO-Korrektur. Wenn X und Y null anzeigen und der Rohwert schwankt, gleicht die lokale Totzone kleine Ausschläge aus. Luna und Xbox haben eigene Einstellungen. Vergleiche bei unveränderter Verbindung zunächst Bluetooth und USB-Datenkabel. Probiere danach LAN und den Spielmodus des Fernsehers einzeln aus.
- **Spielvideo auf Pi 5, AK1 mit unterstütztem Celeron und Steam Deck LCD/OLED** · Unter **Cloud → Dienste → Stream einstellen → Spielvideo** ist **720p bevorzugen** voreingestellt. **Anbieter steuert** schaltet die Einrichtung für neue Browserstarts ab. Eine bereits gespeicherte Auflösung änderst du beim Anbieter. Schließe ein laufendes Cloud-Fenster vor dem Wechsel. HDMI und die Größe der GALAXIO-Oberfläche bleiben unverändert. Andere PCs behalten die Einstellungen des Dienstes.
- **Xbox Cloud Gaming und GeForce NOW** · Öffne bei Xbox **Cloud Gaming → Auflösung** oder bei GeForce NOW **Streaming-Qualität → Benutzerdefiniert**. Der Helfer sucht in den ersten zwei Minuten nach einem eindeutig beschrifteten, sichtbaren Auswahlfeld mit 720p. Er speichert die Bestätigung pro Dienst einmalig, damit deine spätere Wahl erhalten bleibt. Prüfe den Wert beim Anbieter. Bei abweichenden Menüs, Boosteroid, Shadow und Antstream wählst du 720p selbst, soweit verfügbar. Die Einstellung gilt nicht für Xbox Remote Play.
- **Luna** · GALAXIO versucht im regulären Luna-Profil einmalig **720p** für das Spielvideo einzustellen. Die GALAXIO-Oberfläche bleibt in ihrer bisherigen Auflösung, zum Beispiel 1920 × 1080. Die Automatik verändert weder HDMI-Modus noch Skalierung. Bei einer erkannten Anmeldung kann sich beim ersten Öffnen kurz **Einstellungen → Audio und Video** zeigen. GALAXIO prüft die Auswahl nach einer Änderung durch erneutes Laden und kehrt zur Startseite oder zum gewählten Spiel zurück. Bei eigener Bedienung hat deine Eingabe Vorrang. Die Automatik bedient keine Anmeldeformulare, laufenden Streams oder den Kompatibilitätsmodus.
- **60 FPS als Ziel** · Die Bildrate bestimmt Luna zusammen mit dem Spiel und der Verbindung. Die Luna-Seite bietet für die Videoauflösung 720p und bis zu 1080p an. Die erreichten Werte siehst du nach **Home → Cloud → Dienste → Stream einstellen → Messwerte & Tests**. Vergleiche die empfangene Auflösung und die Wiedergabe in FPS mit der Bildfrequenz des Fernsehers. Der HDMI-Test „720p testen“ betrifft die gesamte Ausgabe und ist für die Luna-Voreinstellung unnötig.
- **1080p vergleichen** · Nach bestätigter Einrichtung bleibt eine spätere Änderung in Luna erhalten. Wähle zum Vergleich in Luna unter **Einstellungen → Audio und Video → Videoauflösung** die Option **Bis zu 1080p**. Bei Nachlauf wechsle dort zurück auf **720p**. Bei einem geänderten oder nicht erkannten Menü unternimmt GALAXIO während derselben Browsersitzung keinen weiteren automatischen Einstellversuch. Die Erweiterung speichert dauerhaft nur die Bestätigung pro Luna-Domain. Für die Rückkehr hält sie kurzzeitig einen öffentlichen Spielpfad oder die Startseite im Arbeitsspeicher.
- **HDMI am Pi 5** · Unter **System → Grafik & Leistung → HDMI** kannst du bei einem einzelnen passenden Bildschirm 1080p oder 720p mit 60 oder 59,94 Hz testen. Beende vorher das Spiel. Bestätige das Bild mit **Übernehmen**. Ohne Bestätigung versucht GALAXIO nach rund zwölf Sekunden, den vorherigen Modus wiederherzustellen. Die Wahl gilt bis zum Neustart. **Zurücksetzen** stellt den vorherigen Modus am selben Bildschirm wieder her. Fehlt das Bild nach der Wartezeit weiterhin, starte die Konsole neu.
- **Cloud → Dienste → Stream einstellen** · Auf dem Pi 5 und auf x86-64-PCs ist **Direkt** voreingestellt. Bereits gespeicherte Einstellungen bleiben erhalten. Das Profil begrenzt die Bildrate nicht. **Ruhiges Bild** kann Aussetzer verringern, aber Reaktionen verzögern. Das Häkchen zeigt die Wahl für den nächsten Start. Das Menü nennt nach Möglichkeit auch das Startprofil des offenen Fensters. Speichere die Partie, beende das Cloud-Fenster und warte Downloads ab. Eine laufende Sitzung behält ihr Profil. Der Luna-Kompatibilitätsmodus bleibt unverändert.
- **Bei ruckelnden Kameraschwenks** · Probiere am Pi 5 zuerst **1080p testen**, bei Bedarf **720p testen**. Beende vorher die Partie. Die Auswahl erscheint nur bei passenden HDMI-Modi. 720p reduziert die Pixelzahl der Ausgabe, kann aber weniger scharf aussehen. Die Auflösung des Videostreams bestimmt der Anbieter. Wenn du bereits 1080p bestätigt hast, kehrst du nach einem abgebrochenen 720p-Test zunächst zu 1080p zurück.
- **Direkt** · Bei zwei stabilen WebRTC-Messintervallen ohne Paketverlust und mit weniger als 8 ms Schwankung fordert GALAXIO das kleinste Videopufferziel an. Ist das Ziel bereits aktiv, toleriert GALAXIO nach zwei stabilen Intervallen einmalig 8 bis unter 12 ms Schwankung, sofern kein Bild verworfen und kein Standbild gemeldet wurde und beide Zähler vorliegen. Bei erneutem Anstieg vor zwei weiteren stabilen Intervallen, ab 12 ms, bei Paketverlust, einem gemeldeten Standbild oder einer Häufung verworfener Bilder übernimmt wieder der Browser. GALAXIO prüft nach einer Pause dieselbe Videospur erneut. **Ruhiges Bild** fordert bei anhaltenden Schwankungen 32 oder 48 ms Puffer an. Beide Profile respektieren eigene Puffervorgaben des Anbieters. Übernimmt der Anbieter die Puffersteuerung, fragt GALAXIO die Statistik der Videospur nur noch alle zwei Sekunden ab. Der Browser bestimmt den tatsächlichen Wert.
- **Messwerte & Tests** · Kehre bei einer erkannten Luna- oder Xbox-Partie mit Home zurück. Öffne innerhalb einer Minute **Cloud → Dienste → Stream einstellen**. „Browser“ schätzt aus fünf Bildern die mittlere Zeit (Median) vom Empfang des letzten Bildpakets bis zur geplanten Anzeige. Das funktioniert je nach Videoplayer auch im Browserstandard. Unter **Messwerte & Tests** ist **Spitze** der höchste Wert dieser fünf Stichproben. Kurze Verzögerungen zwischen den Stichproben können unentdeckt bleiben. **Wiedergabe** zeigt die im Browser ausgegebenen Bilder pro Sekunde und den Anteil verworfener Bilder im letzten erkannten Spielintervall. Die Zusatzprofile können außerdem Auflösung, Bildrate, Videoformat, Netzlaufzeit hin und zurück (RTT), Pufferzeit, Dekodierzeit pro Bild, Schwankung und Paketverlust zeigen. Die Zeiten überlappen sich. Addiere sie nicht. Die Verarbeitung des Tastendrucks, die Spielberechnung und der Fernseher sind damit nicht gemessen. Die Werte bleiben im Arbeitsspeicher. Bei unbekannten Titeln oder fehlenden Browserdaten können sie fehlen.
- **Ausgabe** · Auf dem Pi 5 und im Intel-Profil fragt **Messwerte & Tests** einmalig die aktuelle Auflösung und Bildfrequenz des primären X11-Ausgangs ab. Bei 30 Hz liegen rund 33 ms zwischen zwei Ausgaben, bei 60 Hz rund 17 ms. Diese Zeit beschreibt den Bildabstand, die Verzögerung des Fernsehers lässt sich daraus nicht ablesen. Auch wenn der Stream 60 FPS liefert, kann die Ausgabe mit 30 Hz laufen. Prüfe den Spielemodus des Fernsehers und teste nach dem Speichern und Beenden der Partie bei Bedarf **1080p** mit 60 Hz.
- **Luna-Test und Xbox-Test auf dem Pi 5** · Wenn sich das Spiel mit **Direkt** noch träge anfühlt, beende es und warte alle Downloads ab. Öffne **Cloud → Dienste → Stream einstellen → Messwerte & Tests**. Wähle **Luna-Test** oder **Xbox-Test** und bestätige den Start. Der Test verwendet das normale Konto und fordert für diesen Browserprozess eine feste WebRTC-Videowiedergabespanne von 0 bis 40 ms an. Sie kann die Vorgabe des Anbieters übersteuern. Das ist keine Garantie für eine bestimmte Verzögerung. Bei schlechter Verbindung können Bilder ausfallen und Ton und Bild auseinanderlaufen. Zum Beenden speichere und wähle **Home → Aktive Sitzung → Verbindung beenden**. Warte offene Downloads ab. Beim nächsten normalen Start gilt wieder dein gewähltes Profil.
- **Pi 5 · Wartezeiten & GPU** · Unter **Messwerte & Tests** erscheint diese Seite, wenn für das letzte Spiel Messdaten vorliegen. Die Prozentwerte zeigen den Zeitanteil, in dem mindestens ein Prozess des Pi auf CPU, Arbeitsspeicher oder Datenträger gewartet hat. Mehrere Werte können sich zeitlich überschneiden. Der V3D-Takt und seine Obergrenze werden am Ende des Intervalls abgelesen, sofern der Kernel sie bereitstellt. Ein Strich steht für einen fehlenden Wert. Aus einer niedrigen Frequenz allein lässt sich kein Grafikproblem ableiten.
- **CPU je Kern** · Auf dem Pi 5 zeigt **Messwerte & Tests** nach zwei bestätigten Spielmessungen die prozentuale Auslastung aller vier Kerne im letzten Messintervall von rund vier Sekunden. Öffne das Menü innerhalb einer Minute über **Home**. Die Werte umfassen das gesamte System. Ein ausgelasteter Kern allein verrät noch nicht, welches Programm ihn beansprucht. Vergleiche dazu die Dekodierzeit und die verworfenen Bilder.
- **USB-Controller** · Im Spielmodus überspringen GALAXIOs Hilfsdienste auf unterstützten Linux-Systemen reine Achsenereignisse. Die Browserhilfe wartet dort auf Tasten und Tastaturanfragen. Der Browser liest die unveränderten Controllerdaten selbst. Beim Wechsel zur Websteuerung liest GALAXIO Sticks und Tasten neu ein. Das verdeckte Menü pausiert seine Controllerabfrage bis zur Rückkehr.
- **Luna meldet einen inkompatiblen Browser** · Speichere zuerst und beende das Luna-Fenster über **Home → Aktive Sitzung → Verbindung beenden**. Öffne **Cloud → Dienste → Luna-Browser prüfen**. Die Anzeige prüft lokal, ob der Browser des Menüs H.264 für das Bild und Opus für den Ton in WebRTC anbietet. Sie misst weder die Bildrate noch den Zugang bei Amazon.
- **Kompatibilitätsmodus** öffnet die deutsche Luna-Startseite mit einem getrennten Chromium-Profil. Anmeldung und Cookies bleiben getrennt und können in diesem Profil gespeichert bleiben. Für die erneute Anmeldung kann eine USB-Tastatur nötig sein. Die Bildschirmtastatur, die Titelerkennung und die Videostatistik über Browsererweiterungen entfallen. **Home**, **Weiterspielen** und **Verbindung beenden** bleiben verfügbar. Melde dich auf gemeinsam genutzten Geräten in beiden Profilen ab.
- Die acht mitgelieferten Luna-Spielkacheln und die normale Luna-Schaltfläche verwenden die deutsche Website und das reguläre Luna-Profil. Im Kompatibilitätsmodus wählst du den Titel direkt bei Amazon. Falls die Meldung in beiden Profilen bleibt, prüfe die [von Amazon unterstützten Geräte und Browser](https://www.amazon.de/gp/help/customer/display.html?nodeId=GP729A5ZM48TLPAJ). Chromium auf dem Pi 5 ist dort nicht ausdrücklich freigegeben.
- **Zurück ins Spiel** · Drücke kurz PS, Guide oder Home und öffne später denselben Dienst in **Cloud → Dienste**. GALAXIO aktiviert dessen vorhandenes Fenster im Vollbild. Bei Luna und Xbox Cloud holt die Erweiterung den bisherigen Tab zurück. GALAXIO lädt die Startseite dabei nicht erneut. Die Anbieter können eine Sitzung bei Inaktivität beenden. Ein anderes Spiel im selben Tab kann das bisherige Spiel beenden. Speichere vorher.
- **Pause** · Die internen Spiele pausieren beim Fokuswechsel. Bei RetroArch und Dolphin fordert GALAXIO für lokal gestartete Spiele ebenfalls die Pause bei Fokusverlust an. Manche Spiele, Netzwerkmodi und andere Programme unterstützen das nicht. Bei Cloud-Spielen und Remote Play läuft das Spiel auf dem entfernten Gerät. Pausiere vor dem Wechsel im Spiel, soweit es das erlaubt.
- GALAXIO OS öffnet nach dem Einschalten die Seite **Start**. Mit **Retro** erreichst du alle Emulatoren und ihre Spiele. Bei langen Titeln zeigt die Fußzeile den Namen der ausgewählten Kachel.
- **Zuletzt gespielt** zeigt die letzten drei erkannten Starts auf diesem Gerät. Mit der Seitenzahl kannst du bis zu 30 Einträge durchblättern. Lokale Spiele, ROMs, installierte PC-Titel, Ports und Remote-Clients übernehmen den Namen aus GALAXIO. Bei externen Diensten kann nur der Client oder eine Spielseite bekannt sein. Für Luna und Xbox versucht GALAXIO, eine erkannte Spielseite mit einem laufenden Videostream im selben Tab zu verbinden. Ein erneuter Start nach dem Schließen öffnet die Spielseite. Den Spielstand verwaltet der Anbieter.
- **Neu & empfohlen** zeigt neu erkannte lokale Spiele und öffentliche Spielseiten aus sichtbaren deutschen und englischen Neuheiten-Rubriken von Luna und Xbox. Die Auswahl aktualisiert sich beim Besuch der Anbieter, sobald GALAXIO passende Überschriften und Links erkennt. Empfehlungen ergänzen die Reihe. Gerät, Darstellung der Website, Abo und Region beeinflussen die Auswahl. Es gibt keinen vollständigen Abgleich von Käufen oder Berechtigungen.
- **Cloud → Spiele** enthält acht Luna-Empfehlungen und weitere Xbox-Titel. Ein lokaler Anmeldehinweis wie eine sichtbare Abmeldefunktion oder ein erkanntes Luna-Video mit Spielseite blendet Luna auf der Startseite ein. Falls der Hinweis fehlt, wähle **Cloud → Meine Cloud → Luna auf Startseite → Immer anzeigen**. Dort kannst du Luna auch ausblenden.
- **Cloud → Meine Cloud** enthält bis zu 24 zuletzt erkannte Spielseiten je offenem Dienst. Ein Eintrag öffnet die Seite im bisherigen Tab. Wähle dort gegebenenfalls **Spielen**. Eine Spielseite bestätigt keinen Besitz und keine Spielberechtigung. Die offenen Seiten bleiben im Arbeitsspeicher. Bestätigte Starts und Neuheiten speichert GALAXIO getrennt im lokalen Geräteprofil unter `~/.config/zocko/stream-recent.json` mit öffentlichen Spielpfaden und Zeitangaben. Diese Datei enthält weder Anmeldedaten noch URL-Parameter. Neuheiten erscheinen bis zu 21 Tage ab Erkennung. Die Historie ist auf dem Gerät für andere Nutzer sichtbar. **Liste leeren** löscht die Cloud-Einträge. Leere sie vor einem Kontowechsel.
- **Wenn es ruckelt** · Wechsle nach einigen Sekunden Spielzeit zu **Meine Cloud**. Wenn der Videoplayer Messwerte anbietet, zeigt GALAXIO die zuletzt dargestellten Bilder pro Sekunde und den Anteil verworfener Bilder über etwa vier Sekunden. Diese Werte betreffen das Video im Browser. Sie messen weder Netzwerkverzögerung noch die Reaktionszeit des Spiels. Prüfe bei hohen Verlusten auch mit 720p, falls der Anbieter dies anbietet. Vergleiche unter **System → Spiele-Boost** Temperatur, Auslastung und Verbindung. Teste die Leitung außerhalb der laufenden Partie. Die Pi-5-Anpassung für den Bildaufbau greift nur im Streamingfenster bei erkanntem V3D-Treiber.
- Websites und Shops öffnen weiterhin mit Browserleiste. **← GALAXIO** holt das Menü nach vorn. Der Zurück-Pfeil im Browser führt innerhalb der Website zurück. **Alt + Tab** wechselt das Fenster.
- **System → Konsole → Spiele übertragen** kopiert eigene Spiele vom PC im Heimnetz oder vom USB-Stick nach `/home/zocko/ZOCKO/ROMs` auf **ZOCKODATA**. Bei einer [Pi-Karte](card/README.md) und älteren PC-Installationen mit einem sichtbaren Ordner ROMs kannst du auch von dort importieren.
- Eigene Spiele kopierst du bei ausgeschaltetem Gerät am Computer auf die sichtbare Partition **ZOCKO** unter **ROMs** in den Systemordner, beispielsweise `ROMs/nes`, `ROMs/gb` oder `ROMs/psx`. Verwende nur eigene, vertrauenswürdige Dateien. Die Ordnerliste enthält auch Profile ohne installierten Emulator.

### Gamepads im Emulator

Ab 0.12.4 bleibt das grüne RetroArch-Menü bei Spielen aus GALAXIO OS geschlossen. Das gilt auch bei alten Tastenbelegungen und beim Trennen eines Controllers. Drücke kurz **PS**, **Guide** oder **Home**, um zu GALAXIO zurückzukehren. Alternativ geht **L1 + R1 + Start**. Stelle die Grafik im jeweiligen Spiel unter **Retro → Spieloptionen** ein.

Die Sperre gilt nur für den Spielstart. GALAXIO überspringt dabei automatisch geladene RetroArch-Konfigurationsdateien für einzelne Kerne, Ordner oder Spiele (Overrides). Eigene Dateien bleiben unverändert. Beim separaten Öffnen von RetroArch ohne Spiel bleibt das Menü verfügbar.

Kopple Bluetooth-Geräte einmal unter **System → Controller & Bluetooth**. In GALAXIO OS auf dem Pi 5 und PC kannst du die Controller bei unterstützten lokalen Emulatoren danach auch während des Spiels einschalten, trennen oder ersetzen. GALAXIO hält bis zu vier Anschlüsse bereit. Die verfügbaren Tasten und Achsen hängen vom Gerät und seinem Linux-Treiber ab.

**Zu zweit am N64** · Ziehe weitere USB-Gamepads ab, wenn du zwei Pro Controller als Spieler 1 und 2 nutzen möchtest. Starte das Spiel mit dem ersten Pad und schalte das zweite ein. Bei der Spielerauswahl wählst du zwei menschliche Spieler und bestätigst mit dem jeweiligen Pad. Das Spiel entscheidet, ob jemand noch in eine begonnene Runde einsteigen darf. Ein bereits gewählter Computergegner wechselt nicht automatisch zum Menschen.

| Emulator | Spielerplätze in GALAXIO OS |
|---|---|
| RetroArch und Zusatzkerne | Bei automatischer udev-Belegung stehen vier feste Anschlüsse auch für später verbundene Pads bereit. Eigene Anschlussbelegungen und abgeschaltete Automatik bleiben erhalten. |
| Dolphin für GameCube und Wii | Bis zu vier Plätze für Standard-Gamepads und emulierte Wii-Fernbedienungen. Eigene Profile, Hardware-Adapter und der direkte Modus für echte Wii-Fernbedienungen haben Vorrang. |
| Mednafen | Die unterstützten Standardprofile erhalten feste Anschlüsse bis zur Spielerzahl des Moduls. Eigene Belegungen bleiben erhalten. |
| PPSSPPQt | Ein lokaler Spieler. SDL verwaltet die Gamepads. Vorhandene controls.ini bleiben erhalten. |

Die Position zählt. Bei einem DualShock 4 entspricht die untere Taste Kreuz dem A auf einem Xbox-Pad. Im RetroPad-Layout heißt diese Position B. Die linke Taste ist Quadrat bzw. Xbox X. **PS / Guide** holt GALAXIO zurück. Bei fehlender Home-Taste drücke **L1 + R1 + Start**.

Für eine emulierte Wii-Fernbedienung steuern linker Stick und L1/L2 den Nunchuk. Der rechte Stick bewegt den Zeiger, R1 löst Schütteln aus. Manche Spiele erfordern originalgetreue Bewegungen oder Spezialzubehör. Für Spezialzubehör, eigene Belegungen und andere Emulatoren gilt die Geräteerkennung des jeweiligen Programms. Ist die virtuelle Eingabe nicht verfügbar, verwendet GALAXIO die beim Start erkannten Controller.

Unter **System → Systemdiagnose** zählt GALAXIO die aktuell erkannten Eingabegeräte und passende RetroArch-Profile. Die Zahl der Treffer bestätigt keine Eingabe im laufenden Spiel. Sofern der Kernel die Daten liefert, zeigt GALAXIO zusätzlich an, wie viel Zeit in den letzten zehn Sekunden mindestens ein Prozess auf CPU, Arbeitsspeicher oder Datenträger gewartet hat. Die Werte sind keine CPU-Auslastung und keine Bildrate. Solange der Browser im Hintergrund bleibt, pausiert die schnelle Abfrage für Mauszeiger und Bildschirmtastatur. Die Überwachung der Browserleiste und die Rückkehrtasten bleiben aktiv.

<a id="zocko-web"></a>

### GALAXIO Web

- Öffne **Apps → GALAXIO Web**. Trage eine öffentliche HTTPS-Adresse ein oder speichere deine Startseite. **Weiter surfen** holt das letzte offene Webfenster in den Vordergrund. Bei einer neuen Adresse im selben Profil nutzt GALAXIO die vorhandene Seite. Eine identische Adresse bleibt ohne Neuladen geöffnet. Mit **Zurück** kommst du zur vorherigen Seite.
- **TV-Ansicht** · Beim ersten Öffnen des Profils liest GALAXIO die X11-Auflösung. Bei HD, Full HD und 4K steht im Vollbild jeweils eine Seitenbreite von etwa 1280 CSS-Pixeln zur Verfügung. 4K verwendet dreifache Größe. Die HDMI-Auflösung bleibt erhalten. Nach einem Bildschirmwechsel bei laufendem Browser diesen mit **Alt + F4** schließen und neu öffnen. Bei aktiven Downloads kann das Profil weiterlaufen. Die Stream-Auflösung bestimmt der Dienst.
- Normale Links und neue Adressen bleiben in derselben Seite. Für Anmeldungen mit Rückmeldung an die ursprüngliche Seite kann ein vorübergehendes Fenster nötig sein. Shop, freie Webadressen und Cloud-Anbieter behalten ihre getrennten Profile. Eine andere Adresse kann die aktuelle Seite ersetzen. Speichere zuerst deinen Fortschritt.
- Chromium zeigt im Vollbild keine eigene Adresszeile. **Adresse** führt zum GALAXIO-Eingabefeld für die nächste Adresse. Es zeigt keine verifizierte Adresse der gerade sichtbaren Seite. Öffne Anmeldungen über bekannte Einstiege und bestätige nur selbst angeforderte Vorgänge. Die automatische Browserübersetzung bleibt ausgeschaltet.
- **Web** ist beim normalen Surfen vorausgewählt. Cloud-Fenster starten im Spielmodus. Bewege mit dem linken Stick den Mauszeiger und klicke mit **Kreuz / A**. Der rechte Stick scrollt vertikal. Mit **Steuerkreuz rechts / links** oder **R1 / L1** wechselst du zwischen Feldern und Links. **Kreuz / A** aktiviert jetzt die Auswahl. Bewege den linken Stick, um wieder zu klicken. **Kreis / B** geht eine Seite zurück, **Quadrat** lädt neu.
- **Steuerkreuz hoch**, **Y / Dreieck**, **F10** oder die Maus am oberen Rand blendet die Leiste über der Seite ein. Wähle mit Links und Rechts, bestätige mit **A / Kreuz**. **−** und **+** ändern den Zoom. Unter **Mehr** findest du **Zoom zurück**, die GALAXIO-Downloads und die Steuerkreuz-Maus. **Kreis / B** schließt die Auswahl. Die Leiste verschwindet nach acht Sekunden ohne Bedienung.
- **Spielmodus** schaltet die Übersetzung von Tasten in Mausklicks und Webseitenbefehle ab. Drücke **R3** (rechten Stick drücken) oder wähle **Spielmodus** in der Leiste. Für den Webmodus **Share + Options** (PS5 **Create + Options**) oder **View + Menü** (Xbox 360 **Back + Start**) 1,2 Sekunden zusammen halten und loslassen. Mit **R3** vor dem Spielen wieder in den Spielmodus wechseln. Einzelne lange Tastendrücke, Änderungen am Browser-Vollbild und USB-Neuverbindungen lösen die Eingabesperre bei diesen Controllern nicht. Die Webseite kann das Gamepad in beiden Modi selbst erkennen. Bei manchen Spielen lösen Tasten auch im Webmodus Spielaktionen aus.
- **PS4 und Xbox 360** · Verwende ein USB-Datenkabel für den DualShock 4 oder einen kabelgebundenen Xbox-360-Controller. Die folgenden Tasten entsprechen sich jeweils auf PS4 und Xbox 360. Kreuz und A bestätigen, Kreis und B gehen zurück, Share und Back öffnen die Tastatur. Für den Webmodus beide mittleren Tasten gemeinsam halten und loslassen. PS und Guide holen GALAXIO zurück.
- **Ohne Analogsticks** · Markiere mit dem Steuerkreuz nach oben die Leiste und wähle **Mehr → D-Pad als Maus**. Das Steuerkreuz bewegt den Zeiger. Die dritte Aktionstaste (Quadrat oder X) zusammen mit oben oder unten scrollt. Mit der vierten (Dreieck oder Y) gelangst du wieder zur Leiste. Über **D-Pad als Tasten** stellst du die Navigation zurück. Fehlt Start, halte die vierte Taste etwa eine Sekunde und lasse sie los, um den Spielmodus zu verlassen. Die Belegung hängt vom Gerät ab.
- **Wenn die Leiste hängt**, startet sie nach etwa 15 Sekunden ohne Lebenszeichen neu, sofern der Überwachungsprozess weiterläuft. Das setzt den Webmodus zurück. Aktiviere beim Spielen gegebenenfalls wieder den Spielmodus. Für die manuelle Rückkehr halte **PS / Home** zwei Sekunden allein gedrückt und lasse los. Die Steuerung startet die Leiste neu und versucht, GALAXIO nach vorn zu holen. Geöffnete Spiele und Downloads bleiben offen. Bei Controllern ohne Home wähle über das Steuerkreuz die Schaltfläche **← GALAXIO**. Bei einem blockierten Grafiksystem oder Kernel kann diese Funktion ausfallen.
- **System → Systemdiagnose** zeigt, ob die Leiste zuletzt reagiert hat, wie viele Gamepad-Eingabegeräte sie erkennt und wie viel Arbeitsspeicher verfügbar ist. Wenn das System die Zahlen meldet, siehst du die CPU-Temperatur und wie viele Prozesse Linux seit dem Start wegen Speichermangel beendet hat. Die Anzeige ist eine Momentaufnahme. Sie speichert weder Eingaben noch Adressen und kann einen früheren Stillstand nach einem Neustart nicht rekonstruieren.
- **USB-Gamepads ohne Home-Taste** mit vier üblichen Aktionstasten werden für die Browsersteuerung ebenfalls erkannt. Bei älteren USB-Gamepads kann die Belegung abweichen. Bei der Wii Remote führen **Steuerkreuz links/rechts** und **A** durch die anklickbaren Elemente, **Plus** lang wechselt den Modus.
- **Xbox Cloud ab 0.12.24** · Bei der Kontoauswahl auf einer erkannten Google- oder Microsoft-Anmeldeseite aktiviert GALAXIO die Websteuerung. Lass nach dem Seitenwechsel die Tasten kurz los. Wechsle mit **L1 / R1** zwischen Einträgen und bestätige mit **A / Kreuz**. Alternativ kannst du mit dem linken Stick auf das Konto zeigen und klicken. Bei einem fokussierten E-Mail-, Passwort- oder Codefeld öffnet sich die Tastatur. **Start / Options** bestätigt. Wenn die Tastatur das Feld verdeckt, verschiebe sie mit **R3**. Die Erkennung gilt für Webseiten und Anmeldefenster. Bei einem Systemdialog kann eine physische Eingabe nötig sein.
- **Falls der Zeiger fehlt** · Halte **View + Menü** oder **Share + Options** 1,2 Sekunden und lasse beide Tasten los. Beim erkannten Spielstart übernimmt das Spiel die Steuerung. Falls der Mauszeiger im Spiel aktiv bleibt, schließe die Tastatur und drücke einmal **R3**.
- **Schreiben mit dem Controller** · Steuerkreuz oder Stick kurz drücken bewegt die Markierung um eine Taste. Halten wiederholt nur die Richtung. **A / Kreuz** übernimmt ein Zeichen. **X / Quadrat** löscht, **Y / Dreieck** schaltet einmal die Großschreibung um. **ABC / abc** schaltet die dauerhafte Großschreibung bis zum Feldwechsel um. Mit **← / →** in der unteren Tastenreihe kannst du innerhalb des Feldes korrigieren. **L1 / R1** wechselt das Feld. **Fertig** oder **B / Kreis** schließt die Tastatur ohne Enter.
- **E-Mail und Sonderzeichen** · Bei unterstützten Controllern schreibt **L2 / LT** ein **@**. **R2 / RT** wechselt zwischen Buchstaben und Sonderzeichen. Ohne diese Tasten nutze **@** in der Zahlenreihe und **#+=** unten. Die Tastatur speichert keine Zeichenfolge und verwendet keine Zwischenablage. Die Eingaben gehen direkt an das aktive Fenster.
- **Anmeldung bei Xbox und Ubisoft** · Eigene Anmeldefenster im Cloud-Browser starten mit Websteuerung. Wähle das Feld mit **R1 / L1** oder bewege den linken Stick und klicke mit **A / Kreuz**. Die Bildschirmtastatur erscheint auch bei einem Klick auf ein bereits gewähltes Feld und bei üblichen Eingabefeldern in eingebetteten Formularen. Im Hauptfenster kannst du mit **View + Menü** oder **Share + Options** (1,2 Sekunden halten und loslassen) die Maus einschalten. **R3** schaltet zurück ins Spiel.
- **Tastatur direkt im Spielmodus** · Wähle zuerst ein Textfeld. Halte **View + Y** oder **Share + Dreieck** (PS5 **Create + Dreieck**) zusammen 0,8 Sekunden und lass los. **B / Kreis**, **Fertig** oder **Enter** schließen die Tastatur. Die manuell geöffnete Tastatur bleibt beim Feldwechsel sichtbar. Die Tasten des Controllers können auch das Spiel erreichen. Nutze das Kürzel daher im Anmeldeformular.
- Die Erweiterung prüft den Fokus im sichtbaren Dokument. Bei ausgewählten Google-, Microsoft-, Ubisoft- und Amazon-Anmeldungen kann ein bereits fokussiertes Konto-, Passwort- oder Codefeld die Tastatur direkt anfordern. Feldinhalte werden dafür nicht gelesen. Für eigene Eingabefelder und im Luna-Kompatibilitätsmodus nutze bei Bedarf den manuellen Weg.
- **Share / Select** kurz drücken oder **Tastatur** antippen. Beim DualShock 4 wechselt **R1** ins nächste Feld, **L1** ins vorige. Wähle die Buchstaben mit dem Steuerkreuz oder Stick und bestätige mit **Kreuz**. **Dreieck** schaltet für einen Buchstaben auf Großschrift, **Quadrat** löscht, **Start / Options** sendet Enter. Über **#+=** gelangst du zu den Sonderzeichen. **Kreis** schließt die Tastatur. **PS / Home** kurz drücken, um zu GALAXIO zurückzukehren. Auf der Wii Remote öffnet **Minus** die Tastatur.
- Unter **Retro → Downloads** oder **System → Downloads** siehst du Übertragungen und freien Speicher. Du siehst die empfangenen Bytes und bei fortlaufender Übertragung die Geschwindigkeit. Bei bekannter Gesamtgröße erscheint zusätzlich ein Prozentwert. Solange Chromium die Datei prüft oder seine Downloadliste sperrt, können der endgültige Name und die Gesamtgröße fehlen. Über **Downloads** in der Browserleiste siehst du die native Downloadliste mit den Details des aktuellen Profils. Ein Abbruch oder eine Pause kann je nach Browser erst nach einiger Zeit erkennbar sein.
- **Hintergrunddownloads** · Wenn der Browser die Übertragung begonnen hat, kannst du mit **PS / Home** zu GALAXIO wechseln oder das letzte Webfenster schließen. Die mitgelieferte Erweiterung hält im selben Browserprofil ein minimiertes Fenster offen, bis der letzte Download endet. Der Browser bleibt für Anmeldung und Dateiübertragung zuständig. Die Erweiterung speichert weder Links noch Zugangsdaten.
- Bei vorübergehenden Netzwerkfehlern versucht die Erweiterung bis zu zweimal, die Übertragung fortzusetzen, sofern Chromium das erlaubt. Du kannst im ursprünglichen Browserprofil unter **Downloads** prüfen, ob du manuell fortsetzen kannst. Pausen, bewusste Abbrüche und Sicherheitswarnungen bleiben bestehen. Warte vor dem vollständigen Beenden von Chromium oder einem Neustart, bis die Übertragung abgeschlossen ist. Downloads, die eine Webseite selbst vorbereitet, beginnen erst mit der Übergabe an den Browser.
- Normale Browserdownloads landen automatisch im persönlichen Ordner `/home/zocko/ZOCKO/Downloads`. Dieser liegt auf **ZOCKODATA**, der beschreibbaren vierten Partition des Startmediums. Bei einem größeren Datenträger kannst du unter **System → Speicherplatz → Speicher erweitern** den ungenutzten Platz nach Bestätigung freigeben. Spiele, Speicherstände und Updates teilen sich diesen Platz. Kopiere wichtige Dateien vor dem Erweitern auf ein anderes Medium.
- Eindeutige Spielformate erscheinen nach Abschluss automatisch unter **Bibliothek** und **Retro**. Das Original bleibt erhalten. Bei einer direkten Datei teilt sich der Bibliothekseintrag den Speicherplatz mit dem Download. Ein ZIP muss genau eine geeignete Datei ohne Unterordner enthalten und darf entpackt höchstens 128 MiB groß sein. Dafür ist zusätzlicher Platz erforderlich. Mehrdeutige Abbilder wie ISO, BIN und CHD, mehrteilige Archive und Programme werden nicht automatisch importiert. Verwende für unterstützte Formate den passenden ROMs-Ordner auf einem separaten Spielestick. Ein Bibliothekseintrag bestätigt weder Spielbarkeit noch Emulator- oder BIOS-Verfügbarkeit. GALAXIO startet heruntergeladene Dateien nie automatisch.
- Beide Images enthalten unter anderem 31 RetroArch-Kerne für NES, Famicom Disk System, SNES, Game Boy/Color/Advance, Nintendo DS, Virtual Boy, Pokémon Mini, PS1, Atari 2600/7800/ST, Lynx, Jaguar, Neo Geo Pocket/Color, WonderSwan/Color, Vectrex, Odyssey² und Channel F. Unter **Retro → Systeme** kannst du bei mehreren Kernen den Standard ändern. Beide Abbilder enthalten außerdem Mupen64Plus-Next für N64, a5200, Gearcoleco und DOSBox Pure. Auf dem Pi 5 starten der mitgelieferte N64-Kern und eine passende RetroArch-Version gemeinsam mit OpenGL ES 3. Probiere bei einem Startproblem zuerst eine einzelne, entpackte Datei mit der Endung `.z64`, `.v64` oder `.n64`. Die Geschwindigkeit hängt vom Spiel ab.
- **Dolphin** öffnet GameCube- und Wii-Abbilder. **PPSSPP** öffnet PSP-Spiele. **Mednafen** startet Mega Drive, Master System, Game Gear, Saturn, PC Engine, PC Engine CD und PC-FX. Zur Konfiguration öffnet GALAXIO dafür Mednaffe. Für CD-Spiele in Mednafen verwende CUE-Dateien mit den zugehörigen Tracks im selben Ordner. CHD wird dort nicht unterstützt.
- Kopiere bei Bedarf deine eigenen BIOS-Dateien in `BIOS/`, etwa für PlayStation 1, Saturn oder PC Engine CD. Die Spieledateien, Controllerbelegung, Grafiktreiber und Geräteleistung bestimmen, ob ein Spiel läuft. Besonders auf dem Pi 5 müssen Dolphin und die anspruchsvolleren Kerne noch im Spielbetrieb geprüft werden.
- Auf dem PC gibt es zusätzlich die [Einrichtung für Steam und Proton](steam/README.md). Steam wird nach deiner Zustimmung von Flathub bezogen. Proton lädt über Steam. Die Android-Windows-Laufzeit und proprietäre Konsolenclients sind separat.
- Cloud-Angebote brauchen Internet, ein passendes Konto und einen vom Dienst unterstützten Browser. Die Verfügbarkeit von Streams, Anmeldungen, DRM und den Spielcovern hängt vom jeweiligen Anbieter ab.
- Die aktive Systempartition ist schreibgeschützt. GALAXIO liest die FAT32-Startpartition im Betrieb und öffnet sie für Aktualisierungen kurzzeitig zum Schreiben. Profil, Spielstände und WLAN-Daten bleiben auf der separaten ext4-Partition des Startmediums. Behandle den Datenträger wie ein Gerät mit angemeldeten Konten. Es gibt keine Verschlüsselung oder Benutzertrennung für mehrere Spieler.
- Das PC-Abbild belegt ab 0.12.43 entpackt 17 GiB. Die Pi-Abbilder belegen weiterhin 7 bzw. 44 GiB. Nach direktem Schreiben des Abbilds vergrößert **System → Konsole → Speicherplatz → Speicher erweitern** nach Bestätigung nur die letzte Partition auf dem GALAXIO-Startmedium. Nutze dafür einen ausschließlich für GALAXIO vorgesehenen Datenträger mit 512 Byte logischer Sektorgröße und ohne weitere Daten am Ende. Maximal werden knapp 2 TiB adressiert. Für Steam empfehlen wir eine externe SSD ab 128 GB.

## PlayStation und Xbox

**System → Spiele → PlayStation und Xbox** zeigt die Konsolen und die auf diesem Gerät erkannten Startmöglichkeiten. Du findest die Auswahl auch unter **Retro → Emulatoren**. Wähle **Retro → Systeme** für ein bestimmtes System. Über **System → Spiele übertragen** gelangen große Dateien in den persönlichen Speicher. Liegen ältere Versionen auf deiner Karte, kannst du fehlende Ordner in der sichtbaren Partition selbst anlegen. Spiele und Firmware müssen dir gehören und zur Verwendung freigegeben sein.

| Konsole | Einrichtung | Eigene Spiele |
| --- | --- | --- |
| PlayStation | PCSX ReARMed ist enthalten und kann viele Spiele mit emulierten BIOS-Funktionen starten. Beetle PSX bleibt als Alternative mit eigenem passendem BIOS unter `BIOS/` verfügbar. | `ROMs/psx/`, z. B. CHD oder CUE mit allen Tracks. |
| PlayStation 2 | Play! ist enthalten und experimentell. Auf dem Pi startet es automatisch mit einfacher Auflösung und Zink über Vulkan. Die Ausgabe und Geschwindigkeit hängen von Spiel und Treiber ab. | `ROMs/ps2/`, z. B. ISO oder CHD. |
| Xbox | Auf dem Pi 5 ist xemu mit Vulkan integriert. Auf dem PC über Flathub mit beschleunigtem OpenGL 4. Eigene Systemdateien erforderlich. | `ROMs/xbox/`, XISO mit Endung .iso. |
| Xbox 360 | Auf dem Pi 5 ist Xenia Edge mit Vulkan integriert. Xenia Canary für Linux auf x86-64 mit AVX und Vulkan. Der PC bezieht die Laufzeit von Flathub und den geprüften Build von GitHub. | `ROMs/xbox360/`, unterstützte ISO-Disc. |

**Erste Xbox einrichten** · Lege deine eigenen, zur Nutzung freigegebenen Dateien **mcpx_1.0.bin** und **bios.bin** in **BIOS/xbox/** auf der GALAXIO-Karte. Auf dem PC gehört auch **xbox_hdd.qcow2** dazu. Verwende ein eigenständiges Festplattenabbild ohne externe Verweise. Auf dem Pi kann der [geprüfte xemu-Kern](https://github.com/WizzardSK/xemu-libretro/tree/ba39f0c272d970ffe3b82b47f65e2673fca9cd1f) bei der ersten Verwendung stattdessen eine Festplatte mit dem freien xemu-Dashboard anlegen. Er erwartet ein BIOS mit 256 oder 1024 KiB. GALAXIO legt die Dateien unter den vom Kern erwarteten Namen im persönlichen Speicher ab und erhält die Festplatte bei erneuter Einrichtung. **Xbox ohne Disc starten** startet die eingerichtete Xbox. Die Anzeige hängt vom BIOS und der Festplatte ab. Andere enthaltene Konsolenkerne benötigen zum Start ein Spiel. [Anforderungen von xemu](https://xemu.app/docs/required-files/)

**Pi 5** · PCSX ReARMed, Play!, xemu und Xenia Edge kommen mit dem System und dem normalen A/B-Update. Wähle dein Spiel direkt in der Bibliothek. Der Pi braucht dafür keinen Emulator-Download. GALAXIO prüft den jeweiligen Kern und bei Xbox den Grafikkartentreiber. Für die erste Xbox übernimmt GALAXIO die eigenen Systemdateien beim Start eines geprüften Spiels oder über **Xbox ohne Disc starten**. Das Öffnen des Menüs kopiert keine Dateien. Ein vorhandenes privates Profil mit Spielständen bleibt erhalten. Bei einem fehlenden oder beschädigten Systemkern prüfe das Softwareupdate.

Die beiden [Xbox-Kerne](extra-cores/NOTICE.md#mitgelieferte-xbox-kerne-für-den-raspberry-pi-5) und Play! bleiben experimentell. Einzelne Titel können langsam laufen oder scheitern. Die Lizenzsimulation von Xenia bleibt aus. Für PS4, PS5, Xbox One und Series bleiben die vorhandenen Store-, Remote- und Cloud-Wege. Spiele, Kaufrechte und proprietäre Konsolensysteme sind nicht enthalten.

**Große Dateien** · Nutze **Vom PC im Heimnetz** oder **Von USB kopieren** mit exFAT und dem passenden ROMs-Ordner. GALAXIO prüft bei Xbox-ISOs das Dateisystem und die Konsolengeneration. Einzelne Dateien ab 4 GiB passen nicht auf die FAT32-Startpartition. Bei PS1-CDs mit CUE und BIN kopiere alle Tracks zusammen unter Windows oder verwende für den Import eine einzelne CHD-Datei.

### Store, Download und Remote Play

- **PS4 / PS5 → Store und Bibliothek** führt in den [PlayStation Store](https://store.playstation.com/de-de/) und zur [Spielebibliothek](https://library.playstation.com/recently-purchased). Wähle bei Sony unter **Gekauft** das Spiel und die verknüpfte Konsole für den [Download](https://www.playstation.com/de-de/support/games/find-download-games-ps-store/). Zum Spielen auf dem GALAXIO-Bildschirm koppelst du die eigene Konsole unter **Remote → PlayStation**. Das Spiel läuft auf deiner PS4 oder PS5. Die [PS5-Systemsoftware](https://www.playstation.com/de-de/legal/ps5-ssla/) ist für die PS5 lizenziert.
- **Xbox One / Series → Store und Cloud** führt zum [Xbox Store](https://www.xbox.com/de-DE/games/browse), zu den [streambaren Käufen](https://play.xbox.com/de-de/gallery/buy-and-stream), zu Cloud Gaming und zu deiner eigenen Xbox per Remote Play. Microsoft hat den [Xbox-360-Store geschlossen](https://news.xbox.com/en-us/2023/08/17/xbox-360-store-will-close-july-2024/). Prüfe Edition, Gerät, Land, Abo und Cloud-Verfügbarkeit vor dem Kauf.
- Melde dich ausschließlich beim jeweiligen Anbieter an. Das Konsolenmenü liest weder Passwörter noch Käufe aus. Browser und Cloud verwenden getrennte Sitzungen. Auf einem geteilten Gerät nach dem Spielen beim Anbieter abmelden. Ein Kauf erzeugt keine lokale ROM-Datei und schaltet keine andere Plattform frei.

**Praxistest** · Für PS1 kannst du mit Sternwache und für PS2 mit Funkfeuer beginnen. GALAXIO prüft den Startweg. Eine sichtbare Konsole bestätigt weder die Kompatibilität aller Spiele noch die Bildrate. Die neuen Startwege sind auf realer Pi-5- und Steam-Deck-Hardware noch ungeprüft.

## Die 56 Systemprofile

Die öffentliche Beta enthält lokale Startwege für **40 Systeme**. Für die restlichen **16 Systeme** gibt es **12 Zusatzkerne**, die du direkt vom Libretro-Buildbot beziehen kannst. Mehrere Systeme nutzen denselben Emulator. Die Liste beschreibt den Startweg. Je nach Spiel fehlen ohne eigene Systemdateien, passende Versionen des Spiels oder ausreichend schnelle Hardware Funktionen.

**Ein einziges Abbild für eine persönliche Offline-Karte**

Der aktuelle Abbildhelfer im Hauptzweig installiert die 12 Kerne beim Erstellen des privaten Abbilds. Damit sind die Emulatoren für alle 56 Profile vor dem ersten Start eingerichtet. Die Kerne liegen auf der gemeinsamen Datenpartition und bleiben bei einem Wechsel zwischen A und B verfügbar, solange das Update dieselben Kernversionen erwartet. Die FAT-Partition enthält zusätzlich die geprüften Archive zur Offline-Reparatur.

**Installation** · Sichere vorhandene Daten. Schreibe das fertige Abbild auf eine leere Karte oder ein eigenes Laufwerk. Das Schreiben ersetzt alle Partitionen auf dem Ziel. Unter **System → Retro-Emulatoren** kannst du **12 von 12** kontrollieren. Für die Kerne ist kein Download nötig. Spiele und gegebenenfalls benötigte BIOS- oder Systemdateien kommen separat hinzu.

**Ein privates Abbild erstellen** · Die öffentlichen Basisabbilder und OTA-Pakete enthalten die 12 zusätzlichen Archive nicht. Verwende den Helfer aus dem Hauptzweig mit derselben OS-Versionsnummer wie das Originalabbild. Du brauchst das unveränderte Original mit der gleichnamigen .sig daneben und die 12 passenden ZIP-Dateien. Beachte [die Bedingungen der Kernprojekte](extra-cores/NOTICE.md). Unter Linux benötigst du Python 3.11+, OpenSSL, mtools, e2fsprogs mit debugfs und e2fsck sowie xz für den Pi oder zstd für PC. Führe für dein Gerät eine der beiden Zeilen im Projektverzeichnis aus.

```sh
python3 -B os/extra-cores/prepare_image.py ZOCKO-OS-0.12.55-RPi5-arm64.img.xz Retro/aarch64 ZOCKO-OS-0.12.55-Pi5-56.img.xz
python3 -B os/extra-cores/prepare_image.py ZOCKO-OS-0.12.55-PC-x86_64.img.zst Retro/x86_64 ZOCKO-OS-0.12.55-PC-56.img.zst
```

Der Helfer arbeitet lokal ohne Root-Rechte. Er prüft die Signatur des Basisabbilds, den Aufbau, die Startdateien und die Prüfsummen aller ZIPs und Kerne. Er liest die vorinstallierten Dateien zurück, kontrolliert ihre Zugriffsrechte und prüft das Dateisystem. Beide Systempartitionen bleiben unverändert. Das persönliche Abbild hat eine eigene SHA-256-Prüfsumme und keine GitHub-Signatur. Bewahre es privat auf. Die Prüfung signierter OS-Updates bleibt aktiv.

Mit `--archives-only` oder dem älteren Helfer aus dem Tag v0.11.13 landen nur die Reparaturarchive auf der Karte. In diesem Fall entpackt GALAXIO die Kerne beim Erststart automatisch. Bei beiden Varianten kann GALAXIO beschädigte Kerne aus passenden Archiven reparieren. Ist die erwartete Version nach einem späteren Update eine andere, genügen die alten Archive dafür nicht mehr.

**Alternative für das öffentliche Basisabbild ohne vorhandene Archive**

1. Schreibe das offizielle Image auf die Karte oder den USB-Stick. Stecke das Medium noch einmal am Computer ein. Öffne nur die sichtbare Partition **ZOCKO**. Weitere Partitionen nicht formatieren.
2. Öffne **Retro** und lies `NOTICE.md`. Unter Windows mit installiertem Python 3.11 oder neuer starte `Start.cmd`. Unter Linux oder macOS öffne in diesem Ordner ein Terminal und starte `python3 zocko_cores.py`. Bestätige den privaten Bezug mit `ja`. Der Helfer nutzt die Zielarchitektur der Karte. Der Computer braucht Internet.
3. Warte auf **Vollständig**, wirf die Karte sicher aus und starte GALAXIO. Beim Start prüft GALAXIO die Archive erneut und kopiert die Kerne in deinen persönlichen Bereich. Unter **System → Retro-Emulatoren** sollten **12 von 12** erscheinen. Wähle **Retro → Spiele** für den Start.

**Direkt in GALAXIO** kannst du alternativ **System → Retro-Emulatoren → Online ergänzen** wählen. Die Kerne bleiben über Neustarts und Systemupdates im persönlichen Speicher. Veränderte Versionen werden nur akzeptiert, wenn die Prüfsumme der Version im System entspricht. Hat ein Anbieter seine laufenden Builds ersetzt, kann die Installation einzelner Kerne scheitern. In diesem Fall nach einem GALAXIO-Update suchen. Vorhandene geprüfte Archive aufheben. Das System lädt keine Spiele oder Hersteller-Firmware herunter und führt auf der Startpartition abgelegte Programme nicht direkt aus.

| Zusätzliche Systeme | Kern | Was du beachten solltest |
|---|---|---|
| Nintendo 3DS | Citra | Eigene unverschlüsselte 3DS- oder 3DSX-Dateien. Die Grafiktreiber des Pi können Einschränkungen verursachen. |
| Sega 32X und Mega-CD | PicoDrive | Für CD-Spiele kann regional passende Firmware erforderlich sein. |
| Dreamcast, Naomi und Atomiswave | Flycast | Je nach Spiel sind das passende Archiv und eigene Systemdateien nötig. |
| Arcade und Neo Geo | FinalBurn Neo | Passendes ROM-Set verwenden. Lizenzbedingungen des Projekts beachten. |
| 3DO | Opera | Benötigt ein unterstütztes BIOS. |
| Intellivision | FreeIntv | EXEC und GROM separat bereitstellen. |
| C64 | VICE x64 | Unterstützt unter anderem D64 und PRG. |
| Amiga | PUAE | Je nach Rechner und Spiel wird Kickstart benötigt. |
| Amstrad CPC | Caprice32 | DSK, SNA und CDT. |
| MSX | blueMSX | Die passenden Ordner Machines und Databases unter BIOS bereitstellen. |
| ZX Spectrum | Fuse | Unterstützt unter anderem TAP und Z80. |
| ScummVM | ScummVM | Die Startdatei mit Endung .scummvm und die zugehörigen Daten zusammen ablegen. |

Die [Lizenz- und Quellenhinweise](extra-cores/NOTICE.md) gelten für die einzelnen Projekte. Die Anleitung zur privaten Einrichtung ist keine Freigabe zur Weitergabe einer vorbereiteten Karte oder zum Verkauf. Die SD-Vorbereitung gilt für das vollständige OS-Abbild. Der Browser, die APK und der Desktop-Launcher nutzen eigene Laufzeiten.

## Fernseher und Spielauflösung

Bei einem Wechsel von HD auf Full HD, WQHD oder 4K passen sich Navigation, Kacheln und Dialoge der sichtbaren Fläche an. Auf der Startseite steht ein markierter Titel auch in der Fußzeile. Die kurze Update-Meldung belegt dort vorübergehend den Platz des Titels. Du musst die HDMI-Auflösung dafür nicht herabsetzen.

Unter **Retro → Systeme** wählst du die Konsole. Bei unterstützten Spielen öffnet **Grafik und Spieloptionen** die Titelauswahl. **Grafik für dieses Spiel → Automatisch** hält auf dem Pi 5 die interne Auflösung von Play!, xemu und Xenia Edge bei 1×. Die Oberfläche kann in 4K laufen, auch wenn ein Spiel intern weniger Bildpunkte berechnet. Das Seitenverhältnis bleibt erhalten, bei 4∶3 können schwarze Ränder sichtbar sein. In **Controller** und **Ton** prüfst du deine Eingabe und Ausgabe. Für GameCube und Wii startet GALAXIO das gewählte Spiel über Dolphin direkt im Vollbild. Die Nutzungsstatistik bleibt für den Start ausgeschaltet.

## Remote Play

Auf PC und Raspberry Pi 5 sind die Programme für Remote Play bereits in GALAXIO OS enthalten. Verbinde beide Geräte mit demselben Heimnetz.

### PlayStation mit PSN-Namen und PIN koppeln

1. Schalte deine PS5 ein und melde dich mit deinem Profil an. Aktiviere **Einstellungen → System → Remote Play → Remote Play aktivieren**.
2. Öffne in GALAXIO **Remote → PlayStation → PS5 koppeln**. GALAXIO sucht eingeschaltete Konsolen im Heimnetz. Bei mehreren Treffern wählst du die passende Konsole. Bleibt die Suche leer, prüfe das Netzwerk oder trage die private IPv4-Adresse der PS5 ein.
3. Gib deinen **PSN-Namen** ein. Das ist die Online-ID im PlayStation-Profil. Öffne auf der PS5 **Gerät koppeln** und gib die achtstellige PIN in GALAXIO ein. **A/Kreuz** öffnet die Bildschirmtastatur, **B/Kreis** geht zurück. Eine USB-Tastatur funktioniert ebenfalls.
4. Wähle **Jetzt koppeln** und nach dem Erfolg **Vollbild starten**. GALAXIO merkt sich die Konsole und ihre Adresse. Die Kopplung bleibt bei Systemupdates erhalten. Eine erneute Kopplung derselben Konsole aktualisiert deren Zugang. Ändert sich die Adresse, kannst du sie unter **IPv4 im Heimnetz** neu eintragen und **Ziel merken** wählen.

Für die **PS4 ab Systemsoftware 8.00** wählst du **PS4 koppeln** und auf der Konsole **Einstellungen → Remote-Play-Verbindungseinstellungen → Gerät hinzufügen**.

**Anmelde-PIN beim Spielstart** · Falls dein Konsolenprofil mit einer vierstelligen PIN geschützt ist, fragt die PlayStation beim Start gesondert danach. Öffne in diesem Dialog mit **View/Share** die Bildschirmtastatur. **L1/R1** wechselt das Feld und **Start/Options** bestätigt die Eingabe. Die achtstellige PIN brauchst du nur zum Koppeln.

**Datenschutz** · Erst bei **Jetzt koppeln** sendet GALAXIO deinen PSN-Namen über HTTPS an [FlipScreen](https://psn.flipscreen.games/). Der unabhängige Dienst sieht dabei auch die öffentliche IP-Adresse deiner Internetverbindung. Dein Profil muss über die PSN-Suche auffindbar sein. Die PIN und die lokale Konsolenadresse bleiben im Heimnetz. GALAXIO fragt kein PSN-Passwort ab. Ist die Suche gesperrt oder dein Profil privat, kannst du über **Manuelle Konto-ID** deine bereits bekannte Base64-ID eingeben. Dieser Weg funktioniert ohne Namensabfrage. Wenn die Kopplung scheitert, prüfe dein Profil und hole eine frische PIN. Die Kompatibilität kann von der Systemsoftware der Konsole abhängen.

### Gaming-PC und Xbox

- **PC über Moonlight** · Richte Sunshine auf dem Spiele-PC ein. Öffne **Remote → Gaming-PC**, trage die lokale IPv4-Adresse des PCs ein und wähle **PC koppeln**. Trage die in Moonlight angezeigte PIN in Sunshine ein. Gib bei **Programm** den dort angezeigten Namen ein, zum Beispiel **Desktop**. Auf dem Pi ist anfangs **720p · 30 FPS · 5 Mbit/s** ausgewählt. **Übertragung** wechselt zu **Automatisch**. Das sparsame Profil verringert die Datenmenge. Hardwaredecodierung hängt weiter von Client und Treiber ab.
- **Xbox** · Die vorhandene Browserfunktion benötigt eine geeignete eigene Konsole mit aktivierten Remotefunktionen, ein Konto und einen unterstützten Browser. Schließe eine offene Xbox-Cloud-Sitzung vor dem Wechsel. Auf der erkannten Remote-Play-Seite steuerst du den Zeiger mit dem Stick. **A/Kreuz** klickt, **View/Share** öffnet die Tastatur. Nach dem Start eines erkannten Videostreams erhält das Spiel die Steuerung. Für einen manuellen Wechsel zwischen Web und Spiel halte **View + Menü** oder **Share + Options** 1,2 Sekunden. Für **Steam Remote Play** auf x86-64 richte zuerst Steam ein.

**4K-Fernseher** · Auf einem 3840 × 2160 großen Hauptbildschirm passt sich die PlayStation-Einrichtung an die Bildschirmgröße an. Das Moonlight-Fenster startet unter X11 mit doppelter Skalierung, sofern keine eigene Qt-Skalierung gesetzt ist. Schließe ein bereits offenes Fenster und starte die Kopplung neu. Die Auflösung eines separat gestarteten Spiels bleibt gleich.

**Ziel merken** speichert das gewählte Ziel lokal. **Vollbild starten** öffnet das Spiel oder den Stream. Mit **PS** oder **Guide** kehrst du zu GALAXIO zurück. Wähle im Remote-Menü **Fortsetzen** oder **Fenster schließen**. Auf dem anderen Gerät kann das Spiel weiterlaufen. **Ziel vergessen** löscht die gespeicherte Adresse und Auswahl, die Kopplung bleibt bestehen.

Die Programme speichern ihre Kopplungen und Einstellungen im persönlichen Bereich auf dem Startmedium. Diese Daten bleiben bei einem regulären Systemupdate erhalten. Vor der Weitergabe des Geräts musst du die Konten und Kopplungen entfernen. Bei Problemen mit dem Controller teste zuerst einen USB-Anschluss. Als Ausgangspunkt für den Pi 5 eignen sich 720p und H.264. Auf dem PC enthält das Abbild zusätzliche VA-API-Treiber für Intel- und AMD-Grafik. Die nutzbare Beschleunigung hängt von Hardware, Treiber und Client ab.

Mit **Super + Z** oder **L1 + R1 + Start** bringst du GALAXIO wieder nach vorn. Die Clients können im Hintergrund weiterlaufen. Beende die Übertragung im jeweiligen Client. Die tatsächliche Kopplung, Ton, Controller und Bildrate sind am Zielgerät zu prüfen.

## Free-to-Play

1. Wähle **Store → Free-to-Play** oder **System → Spiele → Weitere Optionen → Free-to-Play**. Für weitere Titel öffne **Mehr bei Steam**. Auf einer Steam-Produktseite führt **In GALAXIO öffnen** zum Spiel. Alternativ gib die Zahl nach `/app/` über **App-ID eingeben** ein.
2. **Asphalt Legends** hat die Steam-ID **1815780**. [Xbox Cloud](https://play.xbox.com/de-de/products/9NZQPT0MWTD0/asphalt-legends) öffnet den offiziellen Stream. Controller, Konto, Region und verfügbares Angebot prüfen. Der Zugang zu Xbox Cloud ist unabhängig vom Steam-Konto. Die [Steam-Version](https://store.steampowered.com/app/1815780/) verlangt unter Windows mindestens 8 GB RAM, 10 GB freien Speicher und DirectX 12. Der lokale Start mit ARM64-Proton auf dem Pi ist unbestätigt.
3. Für Steam auf dem Gerät öffne **Steam für ARM64** auf dem Pi oder **Steam und Proton** auf dem PC. Richte den Client ein und melde dich dort an. Im Webshop angemeldet zu sein genügt für den Client nicht. Bei **Battle for Wesnoth** und **OpenTTD** kannst du alternativ die separate Linux-Version direkt in GALAXIO einrichten. Sie verwendet eigene Spielstände und benötigt kein Steam-Konto.
4. **Bei Steam prüfen** ruft die öffentlichen Angaben zum Spiel ab. Bestätigt Steam ein kostenloses Spiel, kannst du bei eingerichtetem Client und ausreichend freiem Speicher **In Steam installieren → An Steam senden** wählen. Prüfe Titel und Preis im Client. Bei fehlenden Angaben öffne **Im Steam-Client ansehen**. Erst der Client verwaltet Lizenzen und Downloads. Spiele können Käufe enthalten.
5. Kehre mit **PS / Guide** zu GALAXIO zurück und wähle nach dem Download **Installation prüfen → Lokal spielen**. Vollständig installierte Titel erscheinen auch nach **Bibliothek neu laden**. Ein bereits laufender ARM-Client empfängt den Aufruf über seine lokale Steam-Verbindung. Für diesen Start bleiben die Grafikoptionen im Client maßgeblich.

GALAXIO nimmt von der Steam-Webseite nur eine numerische App-ID zur Anzeige entgegen. Es übernimmt keine Passwörter, Kontositzungen oder Startargumente der Webseite. Das Öffnen des Dialogs startet keinen Download.

## Steam in der Bibliothek

Mit **Start → Steam** oder **Apps → Steam** öffnest du die Steam-Übersicht in GALAXIO. Hier siehst du die Zahl der lokal installierten Spiele und bis zu zwei Direktstarts. Zuletzt gespielte Titel stehen vorn. **Installierte Spiele** zeigt die gesamte lokale Liste. Unter **Einstellungen** findest du die Einrichtung für dein Gerät, Spielprofile, Controller-Hilfe und das Webkonto. Mit **B** oder **Kreis** gehst du aus der Hilfe zu den Einstellungen und weiter zur Übersicht.

Mit **Spiel per App-ID suchen** gibst du die Zahl aus der Shopadresse am Controller ein und wählst **OK**. **Bei Steam prüfen** ruft die öffentlichen Angaben ab. **Shop im Steam-Client öffnen** fordert nur die Produktseite an und startet keinen Download.

Für die erste Anmeldung, die vollständige Sammlung deines Kontos und Steam Input wählst du **Steam-Client öffnen**. Steam verwaltet Lizenzen und Downloads und kann auch beim Direktstart eines Spiels ein Fenster anzeigen. Mit **Home** oder **PS** kehrst du zu GALAXIO zurück. GALAXIO prüft dann die lokalen Installationen erneut. Auf dem Pi bleibt der [ARM64-Client](steam/ARM64.md) experimentell.

In einem kleinen Steam-Dialog ohne Controllerbedienung halte **View + Menü** oder **Share + Options** 1,2 Sekunden und lasse los. Der linke Stick bewegt den Mauszeiger, **A / Kreuz** klickt und **L1 / R1** wechseln das Feld. **View + Y** oder **Share + Dreieck** für 0,8 Sekunden öffnet die Bildschirmtastatur. Die Maussteuerung endet mit derselben Tastenkombination wie beim Einschalten oder bei einem Fensterwechsel. In Big Picture und im Spiel übernimmt Steam die Eingabe. GALAXIO schaltet die Hilfe nur frei, wenn es das aktive Steam-Fenster und dessen Prozess eindeutig erkennt.

## Steam-Konto

1. Öffne **System → Spiele → Weitere Optionen → Steam-Konto → Mit Steam anmelden**. Du erreichst dasselbe Menü über **Apps → Konten → Steam** und über die Steam-Angebote im Store.
2. Prüfe, dass die Anmeldeseite zu Steam gehört. Melde dich auf der offiziellen Seite per QR-Code mit der Steam-Mobile-App oder über die Tastatur an. Bestätige die von dir gestartete Verknüpfung für die lokale Adresse `127.0.0.1` dieser Konsole. Die Anfrage läuft nach fünf Minuten ab. Mit **PS** oder **← GALAXIO** kommst du zurück.
3. Sobald die verifizierte Steam-ID erscheint, öffnet **Meine Steam-Spiele** die Spieleliste dieses Profils bei Steam. Privatsphäre-Einstellungen gelten weiterhin. Bei Problemen prüfe zuerst Internet und Uhrzeit. Über **Shop-Anmeldung** kommst du auch unabhängig von der Verknüpfung zur direkten Steam-Anmeldung.

Die [OpenID-Anmeldung bei Valve](https://partner.steamgames.com/doc/features/auth) bestätigt die Identität. GALAXIO speichert dafür nur die Steam-ID im lokalen Profil. **Verknüpfung entfernen** löscht die Zuordnung. Wenn du das Gerät teilst, melde dich zusätzlich bei Steam im Browser und gegebenenfalls im Client ab. Der Browser kann angemeldet bleiben.

Das Konto überträgt keine Lizenzen und importiert keine privaten Käufe. Für eine lokale Installation auf dem Pi gibt es die [experimentelle ARM64-Einrichtung](steam/ARM64.md). Der Pi kann vom eigenen Spiele-PC über Moonlight und Sunshine streamen. Bei einem Cloud-Dienst musst du dich separat anmelden und die Steam-Fassung des Titels prüfen. Auf einem x86-64-PC kannst du [Steam und Proton einrichten](steam/README.md). Der Client verlangt eine eigene Anmeldung. GALAXIO erkennt lokal installierte Spiele. In der Browser-Vorschau, der Linux-Desktop-App und auf Android führen die Kontoschaltflächen zur offiziellen Steam-Webseite oder zum verfügbaren PC-Client. Die lokale ID-Verknüpfung ist eine Funktion der beiden OS-Abbilder.

## Pi 5 nach einem fehlgeschlagenen Teststart

Wenn der Pi beim Teststart eine Datei wie `B/bcm2712-rpi-5-b.dtb` vermisst,
kann die Firmware das neue System nicht starten. Bei stehendem Bootloader
ohne Schreibvorgang die Stromversorgung einmal vollständig trennen und
ohne Update-Stick wieder einschalten. Ein Teststart gilt nur einmal.
Die bisherige Version sollte über die unveränderte `config.txt` starten.
Kontrolliere unter **System → Softwareupdate** die aktive Version und A oder B.

Zum Prüfen den Pi regulär ausschalten und die Karte am PC mit dem
[GALAXIO-Startcheck](https://nexowatt.github.io/ZOCKO/pi-check.html) in Edge oder
Chrome prüfen. Das Werkzeug liest Startdateien lokal und ändert nichts.
Formatierungsangebote abbrechen. Die Geräteprüfung des Pi eingeschaltet lassen.
Kopiere keine Dateien aus anderen Systemen in die beiden Startbereiche.

Auf neu geschriebenen 0.12.55-Karten zeigen beide Startdateien zuerst auf A.
Im reservierten B-Verzeichnis liegen bereits die drei Modell-Dateien.
Der installierte 0.12.55-Updater prüft die Pi-Dateien nach der Installation
und unmittelbar vor der Neustartfreigabe. Bei beschädigten Dateien bleibt
das aktive System ausgewählt. Für den ersten Wechsel **auf** diese Version
ist noch der bisherige Updater zuständig. Ist der Teststart dort bereits
fehlgeschlagen, verwende zum sicheren Vergleich das volle Pi-Abbild auf einer
separaten leeren Karte. Hebe deine bisherige SD-Karte mit den Spielständen auf.

## Zur Vorversion

Das Image für Pi 5 und PC legt alle vier Partitionen an. Du musst nichts von Hand partitionieren.

| Bereich | PC ab 0.12.43 | Pi 5 | Zweck |
|---|---:|---:|---|
| 1 · GALAXIO | 5 GiB | 3 oder 40 GiB | Startauswahl und Startdateien, auf dem Pi auch ROMs |
| 2 · System A | 5 GiB | 1 GiB | Erste Installation |
| 3 · System B | 5 GiB | 1 GiB | Reserviert für das erste Update |
| 4 · ZOCKODATA | zunächst 2.047 MiB | zunächst 2.047 MiB | Nach Erweiterung der gesamte Rest für ROMs, installierte Spiele, Spielstände, Downloads und Einstellungen |

**Die erste Aktualisierung** schreibt von A nach B. Während der Vorbereitung bleibt A das Startsystem. Erst nach **Neustart zum Testen** und erfolgreicher Bestätigung der Oberfläche wird B zum Standard. Die nächste Aktualisierung schreibt von B nach A. Bei normalen Neustarts bleibt das zuletzt bestätigte System aktiv.

**Zurück nach einem erfolgreichen Update** · Nach dem Wechsel von 0.12.40 auf 0.12.55 öffne **System → Softwareupdate → Zur Vorversion**. Prüfe Version und Zielbereich und bestätige erst, wenn alle Spiele geschlossen sind. GALAXIO prüft die vorhandene Systempartition und die dazugehörigen Startdateien. Ein erfolgreicher Teststart macht den Vorgänger wieder zum normalen System. Um später wieder auf 0.12.55 zu wechseln, verwende erneut das signierte Update.

**Grenzen** · Auf einer frisch geschriebenen SD-Karte ist B noch leer. Es gibt nur einen Vorgänger. Bei der nächsten Installation wird der inaktive Systembereich überschrieben und die dortige Version geht verloren. Während ein Update vorbereitet ist, steht die Rückkehr nicht zur Verfügung. Beliebige ältere Pakete über USB bleiben gesperrt. Die erste Version mit manueller Rückkehr erkennt den geprüften Vorgänger 0.11.7. Eine vorhandene 0.11.4 wird dadurch nicht zum auswählbaren Vorgänger.

Die beiden Systeme verwenden denselben persönlichen Speicher. Spielstände, Einstellungen, WLAN und Bluetooth werden dabei nicht auf einen früheren Stand zurückgesetzt. Sichere wichtige Dateien separat. Bei beschädigter Karte oder beschädigten gemeinsamen Startdateien kann auch das zweite System ausfallen.

## Update im Hintergrund

Ab installiertem 0.11.6 schließt sich der Dialog nach bestätigtem Start automatisch. In 0.11.5 kannst du ihn während des Updates mit **Schließen** ausblenden. Bei der Aktualisierung auf 0.11.6 gilt noch das Verhalten der bisherigen Version.

Unter **System → Softwareupdate** siehst du den Stand. Ab 0.11.6 zeigen auch **Retro → Downloads** und die Anzeige bei der Uhr den Fortschritt. Die Prozentzahl gilt jeweils für den aktuellen Schritt, etwa Download, Schreiben oder Prüfen. Sobald das Update bereit ist, erscheint ein Hinweis in GALAXIO. Bist du gerade im Spiel, siehst du ihn nach der Rückkehr. Die Anzeige **Bereit** bleibt auswählbar. Der Dienst installiert auf der zweiten Systempartition. Mit **Neustart zum Testen** und der anschließenden Bestätigung bestimmst du selbst den Zeitpunkt des Neustarts. Speichere vorher deine Spiele. Lass Stromversorgung und gegebenenfalls den Stick bis **Update bereit** angeschlossen. Gleichzeitige Downloads und Spiele können langsamer laufen.

### Update bei wenig Speicher

**System → Speicherplatz** zeigt die freie Kapazität für Spiele und Downloads, den Platz für die Startdateien und das nächste Updateziel. Bei aktivem A ersetzt das nächste Update System B. Danach ersetzt das folgende Update wieder A. Die beiden Bereiche sind fest reserviert. Beim Aktualisieren wird kein weiterer Versionsordner angelegt.

**Noch auf einer Version von 0.11.0 bis 0.11.14?** Plane für den ersten Umstieg auf dem Pi 5 rund 1 GiB freien Platz auf der Datenpartition ein, auf dem PC oder Steam Deck 1,2 GiB. Das gilt auch bei USB. Diese Versionen verlangen mehr als die Größe der ZIP-Datei plus 128 MiB. Beim Fortsetzen unter 0.11.14 zählt nur der noch fehlende Teil plus 128 MiB. Bei einer größeren Karte kann **System → Speicherplatz → Speicher erweitern** den ungenutzten Platz der Datenpartition hinzufügen. Sichere vorher deine Daten, verwende ein ausschließlich für GALAXIO genutztes Medium und lasse das Netzteil angeschlossen. Sobald ausreichend Platz verfügbar ist, prüfe das Update erneut.

**Ab installiertem 0.11.15** verwendet GALAXIO bei Platzmangel und ausreichend freiem Arbeitsspeicher automatisch eine private Zwischenkopie im RAM. Die Datenpartition braucht dafür mindestens 16 MiB freien Platz. Für den Start der Übertragung müssen neben dem Paket noch mehr als 1 GiB Arbeitsspeicher verfügbar sein. Schließe bei Bedarf Browser und Spiele. Die Signatur und der Inhalt werden vor dem Schreiben des inaktiven Systems geprüft. Auf der Startpartition muss weiterhin genug Platz für die neuen Startdateien plus 16 MiB Reserve sein.

Über **System → Speicherplatz → Teil-Download löschen** kannst du einen abgebrochenen Update-Download nach Bestätigung verwerfen. Die Option erscheint nur bei einem passenden Zwischenstand. Das nächste Update beginnt dann wieder bei null. Die aktive Version und das zweite System bleiben erhalten.

Nach dem Schreiben entfernt der Dienst seine Paketkopie. Nach einer Unterbrechung bleibt höchstens ein fortsetzbarer Download auf der Datenpartition. Flüchtige Kopien im RAM enden mit dem Vorgang oder dem Neustart. Der Dienst räumt seine eigenen temporären Dateien beim nächsten Dienststart auf. Selbst heruntergeladene ZIP-Dateien, die Dateien auf dem USB-Stick, Spiele und Spielstände bleiben erhalten.

### Download nach einer Unterbrechung fortsetzen

Ab **installiertem 0.11.14** wiederholt GALAXIO unterbrochene Übertragungen bis zu fünfmal mit kurzen Pausen. Nach einem längeren Ausfall wähle unter **System → Softwareupdate** die angebotene Version und **Fortsetzen**. Nach einem Neustart zuerst den gleichen Kanal und **Jetzt prüfen** wählen. Bereits gespeicherte Teile bleiben für dasselbe Paket nutzbar. Liefert der Server das gesamte Paket, lädt GALAXIO es von vorn. Ein anderes Paket oder ein bestätigtes USB-Update ersetzt den Zwischenstand. GALAXIO prüft das vollständige Paket und die Signatur vor der Installation.

**Falls 0.11.13 beim Download abbricht**, kannst du ab installiertem 0.11.5 direkt per USB zur neueren Beta wechseln. Die alte Version steuert noch den ersten Download. Du brauchst 0.11.13 dafür nicht vorab zu installieren. Halte auf dem Pi etwa 1 GiB unter **System → Speicherplatz** frei und sichere wichtige Spielstände. Die microSD bleibt im Pi.

## Update vom USB-Stick

Ab **ZOCKO OS 0.11.5** kannst du neuere Versionen auf dem Raspberry Pi 5 und auf x86-64-PCs ohne Internet installieren. Ältere Systeme kennen diese Funktion noch nicht. Für die [erste Aktualisierung](#wlan-und-update-von-0113) brauchen sie einmal Internet. Ohne Netzwerk kannst du das vollständige Image auf ein **separates leeres Startmedium** schreiben. Das aktualisiert die alte Karte nicht. Schließe beim Start nur ein GALAXIO-Startmedium an.

1. Sichere wichtige Daten. Wähle auf der [Downloadseite](https://nexowatt.github.io/ZOCKO/#usb) die gewünschte neuere Version. Beim USB-Import entscheidest du selbst über die Version. Die Einstellung **Stabil** für die Onlinesuche schließt dabei eine manuell gewählte Beta nicht aus.
2. Lade die beiden zusammengehörigen Dateien für dein Gerät. Kopiere sie direkt ins Hauptverzeichnis eines **separaten FAT32- oder exFAT-Sticks**. Die ZIP-Datei bleibt gepackt. Behalte beide Dateinamen unverändert und verwende nur ein passendes Paar. Für den Platzbedarf der installierten Version siehe [Update bei wenig Speicher](#update-bei-wenig-speicher).
3. Starte GALAXIO wie gewohnt. Stecke den Update-Stick ein. Im Hauptmenü erscheint bei erkanntem USB-Speicher ein Hinweis. Entferne vorab andere USB-Speicher, die du jetzt nicht brauchst. Lass das GALAXIO-Startmedium angeschlossen.
4. Öffne **System → Softwareupdate → Update vom USB-Stick → USB-Stick prüfen**. Prüfe Gerät und Version. Wähle die angezeigte USB-Version und bestätige mit **Installieren**. Du brauchst keinen eigenen Schlüssel.
5. Lass Stick und Netzteil angeschlossen. GALAXIO kopiert das Paket, prüft die Signatur und schreibt die neue Version in den zweiten Systembereich. Sobald **Update bereit** erscheint, entferne nur den Update-Stick. Wähle **Neustart zum Testen → Jetzt neu starten**. Kontrolliere anschließend die Versionsnummer unter **System**.

| Ziel | Paket und Signatur für die gewählte Versionsnummer |
| --- | --- |
| Raspberry Pi 5 | `ZOCKO-OS-<Version>-RPi5-arm64.ota.zip` und `ZOCKO-OS-<Version>-RPi5-arm64.ota.zip.sig` |
| PC und Steam Deck | `ZOCKO-OS-<Version>-PC-x86_64.ota.zip` und `ZOCKO-OS-<Version>-PC-x86_64.ota.zip.sig` |

Die automatische Erkennung liest Geräteinformationen. Erst **USB-Stick prüfen** durchsucht die Hauptverzeichnisse lesend. Der Dienst ignoriert das Startlaufwerk, interne Laufwerke und bereits eingebundene Datenträger. Ein fehlendes, falsch benanntes oder ungültig signiertes Paket kann kein Systemupdate starten. Lade bei Signaturfehlern beide Dateien derselben Version erneut von der offiziellen Downloadseite. Bei einem abgezogenen Stick stecke ihn wieder ein und starte die Suche erneut.

## Softwareupdate

**Wechsel von 0.10.0** · Das alte Format besitzt nur eine Systempartition. Sichere das alte Medium vollständig und verwende für 0.12.55 eine neue Karte oder SSD. Beim Neuschreiben gehen alle Daten auf dem gewählten Ziel verloren. Es gibt keine automatische Migration von Spielständen, Profilen oder WLAN.

1. Wähle **System → Softwareupdate**. Die automatische Suche prüft beim Start und ungefähr alle sechs Stunden, solange die Oberfläche aktiv ist. Du kannst sie abschalten oder **Jetzt prüfen** wählen. Stabil berücksichtigt reguläre Versionen, Beta auch Vorabversionen. Die öffentliche GitHub-API erhält die IP-Adresse. Ohne Netz kannst du lokal weiterspielen.
2. Installiere nur bei stabiler Stromversorgung. GALAXIO lädt ein passendes, neueres OTA-Archiv und die Signatur. Es prüft die Signatur gegen den eingebauten Veröffentlichungsschlüssel, Zielarchitektur, Version, Größen und Layout. Der Systemdienst schreibt nur in den inaktiven Systembereich und das zugehörige Startverzeichnis. Für die Zwischenkopie und die neuen Startdateien gelten die [Speicheranforderungen](#update-bei-wenig-speicher).
3. Beende alle Spiele und wähle **Neustart zum Testen**. Die PC-Ausgabe verwendet einen einmaligen GRUB-Eintrag, die Pi-Ausgabe die [tryboot-Funktion](https://www.raspberrypi.com/documentation/computers/raspberry-pi.html#tryboot) des Bootloaders. Nach dem Laden der Spieleauswahl wird die neue Auswahl dauerhaft übernommen. Die Nutzerdaten bleiben auf Partition 4. Das ist keine Datensicherung.
4. Bleibt die Bestätigung aus, gilt beim nächsten Start wieder das alte System. Der Startdienst fordert bei einem erkannten Teststart nach vier Minuten ohne Bestätigung einen Neustart an. Bei einem früheren Hänger kann ein Aus- und Einschalten nötig sein. Bei Schäden an gemeinsam genutzten Bootdateien, der Partitionstabelle oder am Medium hilft nur eine separate Sicherung. Kein Schutz vor lokal ausgetauschten Startdateien.
5. Updates enthalten System, Kernel, passende Treiber, GALAXIO und die im Abbild enthaltenen Emulatoren. EEPROM, UEFI, GRUB selbst, Benutzerdateien und separat geladene Inhalte sind ausgenommen. Unter **Steam und Proton** kannst du das Steam-Paket aktualisieren. Proton und Spiele verwaltet der Client.

Dateien mit `.ota.zip` und `.sig` sind für den Updater. Für den ersten Start brauchst du das jeweilige `.img.xz` oder `.img.zst`. Für 0.12.55 sind die Hardwaretests auf Pi 5 und Steam Deck einschließlich realer Bluetooth-Kopplung und Streaming sowie ein echter Versionswechsel mit Serverkontakt noch offen. Die Tests im Projekt simulieren auch einen gescheiterten Teststart.

## Entwickler

Als Basis dient der GALAXIO-Launcher 0.12.55. Der Build verändert ausschließlich die Kopie in der Image-Staging-Umgebung. Der Nutzerprozess läuft als UID 1000. Ein eigener Dienst akzeptiert über einen lokalen Unix-Socket Statusabfragen, die Einrichtung einer WLAN-Verbindung, bestätigte Speicher- und Updateaktionen, den bestätigten Android-Einmalstart und bestätigte Energieaktionen. Die App prüft Sitzung und Herkunft. Die Browser-Sandbox bleibt aktiv.

Die [Bauanleitung für Remote Play](ps-pair/README.md) beschreibt den zusätzlichen Kopplungshelfer, den GALAXIO-Stil und die Lizenzhinweise.

Der [CI-Build](../packaging-tools/ci-build-os.Dockerfile) enthält die vollständige Paketliste einschließlich Clang 19, LLD 19, pkgconf, patch, sqv, binutils und debian-archive-keyring. Für den Build auf Debian 13 x86-64 benötigst du Python 3, GNU tar, curl, GNU make, Bash, xz-utils, zstd, cpio, squashfs-tools, e2fsprogs, dosfstools, mtools, grub-common, grub-efi-amd64-bin, grub-pc-bin und device-tree-compiler. Nutze ein neues, leeres Arbeitsverzeichnis außerhalb des Projekts auf einem Dateisystem mit Unterstützung für Sparse-Dateien. Plane mindestens 20 GB freien Platz ein. Die Skripte nutzen keine Loop-Geräte und benötigen keine Root-Shell.

```sh
export PATH="/usr/sbin:/sbin:$PATH"
bash os/build.sh ../zocko-images
```

Der Paketmanager prüft die signierten Alpine-Indizes und Pakete. Die verwendeten Bootstrap-Dateien sind über SHA-256 festgelegt. Die Pakete des Zweigs v3.25 können sich ändern. Die Datei `Alpine.tsv` auf dem Startmedium nennt die tatsächlich verwendeten Versionen, Lizenzangaben und Revisionen der Paketrezepte. Für einen gleichen Paketstand auch das lokale Paketarchiv mit den zugehörigen Indizes aufbewahren. Die im Test verwendete GRUB-Quelle ist Debian grub2 2.12-9+deb13u4. Die Änderungen an drei BIOS-Statusmeldungen stehen in `pc/brand-bios.py`. Das Startlogo kann mit `os/pc/make-splash.sh design os/pc/splash.png` aus den Projektdateien erzeugt werden. Die Testabbilder sind für den eigenen Hardwaretest bestimmt. Das Paket ZOCKO-OS-Quellen.zip enthält Lizenzhinweise, Paketrezepte, Patches und einen Downloader für die externen Quellen mit Prüfsummen.

```sh
make test
python3 -B os/menu/check.py . --chromium /usr/bin/chromium
python3 -B os/menu/check_bluetooth.py . --chromium /usr/bin/chromium
DISK_MODE=usb os/pc/capture.py uefi ../zocko-images/ZOCKO-OS-0.12.55-PC-x86_64.img boot-test 20 90 200 300
```

Für den Oberflächentest wird Python Playwright benötigt, für den Boot-Test QEMU mit OVMF und SeaBIOS. Das Skript arbeitet im Snapshot-Modus. Die Pi-Prüfung validiert das Kernel-Format, die drei unterstützten Gerätebäume und deren KMS-Overlays. Der ARM64-Emulationstest einzelner Programme kann den echten Bootvorgang auf dem Pi 5 nicht prüfen.

<a id="zocko-game-engine-11-für-pc-und-pi-5"></a>

## GALAXIO Game Engine 1.1 für PC und Pi 5

Die Spiele verwenden auf dem PC die x86-64-Ausgabe und auf dem Pi 5 die ARM64-Ausgabe derselben zentralen Engine. Ein Systemslot enthält eine Godot-4.8-Laufzeit für beide Titel. Die OS-Installation enthält keine der separat verteilten Spielwelten. Andere Spiele mit eigener Laufzeit, Emulatoren und Streaming behalten ihren bisherigen Startweg.

1. Installiere zuerst das Systemupdate und starte neu. Für die neuen PC-Pakete benötigst du GALAXIO OS für **PC x86-64** mit Game Engine 1.1. Die normale Desktop-App enthält diese Systemlaufzeit nicht.
2. Kopiere die signierten Dateien der gewünschten Plattform nach `ROMs/ZOCKO-Spiele` auf einem USB-Spielestick. Du kannst beide Plattformen auf demselben Stick aufbewahren. GALAXIO prüft die Architektur und Signatur jedes Pakets.
3. Öffne **USB-Spielespeicher → GALAXIO-Spiele öffnen** und installiere oder aktualisiere das jeweilige Spiel. Beim Start unter **Bibliothek → Lokal** lädt es die zentrale Laufzeit. Nach einem Rückwechsel auf eine OS-Version ohne passende Engine benötigen diese Pakete wieder das neuere System.

Die PC-Fassungen fragen die aktive Grafikeinheit beim Start ab. Das erspart einen zusätzlichen Treiber-Test beim Start und berücksichtigt beim Wechsel zwischen integrierter und separater Grafik den tatsächlich verwendeten Adapter. Das Profil ist ein Startwert. Die Engine wertet anschließend die Bildzeiten aus. Bei anhaltender Last können die Spiele Details und die interne Auflösung reduzieren. Wenn sich die Bildzeiten erholen, steigen die Einstellungen schrittweise.

| System | Empfohlener erster Test |
| --- | --- |
| Intel Celeron J3455 mit HD Graphics 500 | 1920 × 1080 bei 60 Hz einstellen. ASCHORBIT auf **Auto** und KARDYRON auf **Ausgewogen** starten bei dieser Ausgabe mit 1280 × 720 intern. |
| Andere PCs mit Intel- oder AMD-Grafik | Mit **Auto** oder **Ausgewogen** starten. Bei stärkerer GPU sind mehr Details und bis zu 1920 × 1080 intern vorgesehen. |
| Raspberry Pi 5 | Die Pi-Profile bleiben separat. Für einen Test mit fester Auflösung **Pi 5 · 1080p** in ASCHORBIT wählen. Für KARDYRON steht **Ausgewogen** kostenlos zur Verfügung. |

Das KARDYRON-Profil **Qualität** erfordert auf beiden Plattformen weiterhin Premium oder einen gültigen Entwicklertest. Die Messung im Spiel zeigt die tatsächliche 3D-Auflösung. Eine Full-HD-Ausgabe mit 60 Hz bedeutet nicht automatisch 60 gerenderte Bilder pro Sekunde. Für einen Vergleich dieselbe Szene nach dem Aufwärmen auf beiden Geräten spielen. [Bau und Prüfsummen](zge/game/BAU.md)
