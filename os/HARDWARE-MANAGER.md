# Hardware Manager in GALAXIO OS

Der Hardware Manager ist seit ZOCKO OS 0.12.52 verfügbar.

Unter **System → Konsole → Hardware Manager** siehst du die Grundeinstellung für aufwendige 3D-Spiele, das Cloud-Ziel und die erkannten Geräte. Die erste Seite zeigt die Gruppen mit Hinweisen. Mit dem Steuerkreuz und **A** blätterst du durch die Liste. **Neu prüfen** liest den aktuellen Zustand ein, etwa nach dem Anschließen eines USB-Adapters. **Update** öffnet die Softwareaktualisierung.

## Was bedeutet die Anzeige?

| Anzeige | Bedeutung und nächster Schritt |
| --- | --- |
| Gebunden | Linux hat dem Gerät einen Treiber zugeordnet. Prüfe Bild, Ton oder Eingabe separat, wenn etwas nicht funktioniert. |
| Nicht gebunden | GALAXIO hat die Gerätefunktion erkannt. Bei USB das Gerät direkt anschließen und erneut prüfen. Bei interner Hardware auf Systemupdates prüfen. |
| Paket fehlt | Mindestens ein dem Treiber zugeordnetes Paket fehlt im aktuellen Systemabbild. Ein Treiber kann trotzdem funktionieren. |
| Paketliste nicht lesbar | Der Vergleich mit dem installierten System war nicht möglich. Die angezeigte Treiberbindung kommt weiterhin vom Kernel. |
| H.264 verfügbar | Der Videotreiber meldet Unterstützung für die Dekodierung. Die tatsächliche Wiedergabe siehst du unter **Cloud → Dienste → Stream einstellen → Messwerte & Tests**. |

Linux lädt die zum Gerät passenden mitgelieferten Module beim Systemstart und beim Anstecken über udev. Die beiden Abbilder enthalten unterschiedliche Kernel, Firmware und Grafikbibliotheken. Der Paketbau prüft die Modultabellen, die Laderegel und die Paketliste im komprimierten System. Jedes signierte Systemupdate bringt seine eigene Liste mit. Ein Rückwechsel auf den vorigen Systembereich stellt auch dessen Treiberstand wieder her.

Auf dem PC berücksichtigt der Manager unter anderem Intel i915 und Xe, AMD amdgpu und Radeon sowie den freien Nouveau-Treiber. Auf dem Raspberry Pi 5 prüft er V3D, VC4, HDMI-Audio und die integrierten Netzwerk- und Funkschnittstellen. Bei USB-Geräten kann eine einzige Hardware mehrere Funktionen bereitstellen. Gleiche Einträge werden gezählt. Der Manager kann nur zugeordnete Pakete vergleichen. Ob ein bestimmter Chip oder ein einzelnes Firmwareabbild tatsächlich funktioniert, muss am Gerät geprüft werden. Fehlt die Unterstützung im Abbild, ist ein neues, geprüftes Systemupdate erforderlich.

## Wie die Automatik entscheidet

- Die Startautomatik berücksichtigt GPU, CPU-Threads, Arbeitsspeicher und CPU-Temperatur. Bei mindestens 70 °C oder weniger als 1 GiB freiem RAM sinkt das Ziel für unterstützte lokale Spiele. Bei mindestens 75 °C oder weniger als 768 MiB kann die angeforderte Breite auf 960 Pixel sinken. HDMI bleibt unverändert. Die Entscheidung gilt für den jeweiligen Spielstart.
- Ein PC mit genau einem zugänglichen Intel- oder AMD-Rendergerät nutzt das kompakte Profil bei weniger als 6 GiB erkanntem RAM oder bei höchstens 8 GiB und bis zu vier CPU-Threads. Der AK1 mit J3455 und HD Graphics 500 behält sein eigenes Profil. Stärkere PCs können bei einer erkannten leistungsfähigen GPU, ausreichendem Speicher und mindestens sechs Threads automatisch „Qualität“ wählen. Bei mehreren Rendergeräten entfällt diese automatische Höherstufung.
- Für kompatible Spiele sind Zielauflösung und Bildrate vom jeweiligen Spiel abhängig. Emulatoren behalten ihr Originaltempo. Ein ausdrücklich gesetztes Spielprofil hat Vorrang. Unbekannte Startbefehle bleiben unverändert.
- Bei **ASCHORBIT und KARDYRON** wechselt das FPS-Limit im Spielprofil zwischen Automatik, 30, 60 und Spielvorgabe. In der Automatik liegt die Obergrenze auf kompakten PCs und bei hoher Temperatur oder knappem RAM bei 30 FPS. Ein Pi 5 ab 4 GiB erkanntem RAM nutzt bei ausreichenden Reserven eine Obergrenze von 60 FPS. Bei anderen PCs bestimmt in der Regel das Spiel die Grenze. Ein ausgeschalteter Boost behält die bisherige 30-FPS-Vorgabe, sofern kein manuelles Limit gewählt wurde. Die interne Auflösung steuert das Spiel. Kipu & Taro startet auf dem Pi 5 weiter mit 1920 × 1080.
- Beim Cloud-Start bevorzugen kompakte PCs, Pi 5 und Steam Deck in unterstützten Diensten 720p. 60 FPS sind ein Ziel. Mit **Spielvideo → Anbieter steuert** überlässt du die Auflösung dem Anbieter. Die PC-Optimierung lässt sich unabhängig davon ausschalten. Der Browser fordert H.264-Beschleunigung erst bei bestätigter Unterstützung an. Bei mehreren GPUs wird kein Decoder ausgewählt.

Die bisherigen Boost-, FPS- und Anzeigeeinstellungen werden beim ersten Speichern in eine neue Profildatei übernommen. Bei einer Rückkehr auf 0.12.51 liest die ältere Version weiterhin die ursprüngliche Datei.

## Wenn am AK1 das Bild da ist und der Ton fehlt

Lass den Fernseher beim Start eingeschaltet. GALAXIO prüft den Tonausgang nach dem Bildschirmwechsel rund 15 Sekunden lang erneut. Eine eindeutige Rückmeldung des Fernsehers über die unterstützten Audioformate hilft bei einer unklaren HDMI-Buchse. Gespeicherte Ausgänge, laufende Wiedergabe und Stummschaltung werden berücksichtigt.

Auf dem AK1 mit Intel Apollo Lake kann der Fernseher ein Bild zeigen, obwohl der HDMI-Testton ausbleibt. Ab 0.12.54 prüft GALAXIO bei diesem Intel-Controller zusätzlich die Tondaten des Fernsehers am jeweiligen Anschluss. Bestätigt der Fernseher Stereo mit 48 kHz und 16 Bit, kann GALAXIO einen weiteren Ausgang **Intel Stereo (48 kHz)** anbieten. Bei der automatischen Auswahl hat ein verfügbarer regulärer HDMI-Ausgang Vorrang.

1. Wähle am Fernseher den richtigen HDMI-Eingang. Öffne in GALAXIO **System → Geräte → Tonausgabe → Neu suchen**.
2. Wähle den HDMI-Ausgang des Fernsehers. Ist er bereits aktiv und bleibt stumm, beende laufende Spiele und Streams. Wähle beim passenden Anschluss **Intel Stereo (48 kHz)**, sofern angeboten.
3. Prüfe die Lautstärke am Fernseher und in GALAXIO. Hebe bei Bedarf die Stummschaltung auf und wähle **Testton**. Du solltest den Ton zuerst auf beiden Lautsprechern, dann links, rechts und erneut auf beiden hören. „HDMI-Test gesendet“ bestätigt nur die Übergabe an den Audiodienst. Prüfe danach die Wiedergabe in einem neu gestarteten Spiel.
4. Fehlt die Bestätigung für Stereo, verbinde den AK1 testweise direkt mit dem Fernseher und wähle erneut **Neu suchen**. Ein Adapter oder AV-Receiver kann die gemeldeten Tonformate verändern.

Unter **System → Hilfe → Systemdiagnose → Treiber & Fehlerbericht** findest du die USB-Ausgabe. Sie enthält Gerätegruppen, Bindungszahlen und bekannte fehlende Pakete. Seriennummern, MAC-Adressen, persönliche Gerätenamen und vollständige Protokolle werden dafür nicht übernommen.

## Tests am Gerät

Am AK1 und Pi 5 jeweils Kaltstart, Fernseher mit später Bereitschaft, HDMI-Testton, USB-Audio und Bluetooth-Controller prüfen. Nach einem Gerätewechsel die Anzeige mit **Neu prüfen** vergleichen. Ein lokales Spiel mit Automatik und einem ausdrücklich gewählten Profil starten. Einen Stream mit der Anbieterauflösung und 720p vergleichen. Temperatur, Bildzeiten und Fehlerbericht prüfen. Auf Testmedien anschließend den Rückwechsel zum vorigen Systembereich kontrollieren.
