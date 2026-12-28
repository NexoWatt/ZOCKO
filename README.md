<p align="center"><img src="design/ZOCKO.png" alt="ZOCKO" width="216"></p>

# ZOCKO

**[♥ ZOCKO über PayPal unterstützen](https://paypal.me/dManteufel)**

Wenn dir ZOCKO gefällt, hilfst du mit einer freiwilligen Spende bei der Weiterentwicklung der Oberfläche und bei Tests auf verschiedenen Geräten. Du bestimmst den Betrag selbst. Alle Funktionen von ZOCKO bleiben auch ohne Spende zugänglich. Vielen Dank!

## [ZOCKO im Browser spielen](https://nexowatt.github.io/ZOCKO/spielen/)

[Spieleauswahl](https://nexowatt.github.io/ZOCKO/spielen/) · [Emulatoren](https://nexowatt.github.io/ZOCKO/spielen/#emulatoren) · [Game Center](https://nexowatt.github.io/ZOCKO/spielen/#game-center) · [Webbrowser](https://nexowatt.github.io/ZOCKO/spielen/#webbrowser)

Wähle unter **Retro → Emulatoren** ein System und dann eine eigene Datei vom Gerät oder der SD-Karte. Ohne eigene Dateien kannst du direkt [Prismapuls für NES](https://nexowatt.github.io/ZOCKO/spielen/#spiel/prismapuls), [Sternwache für PS1](https://nexowatt.github.io/ZOCKO/spielen/#spiel/sternwache) oder [Funkfeuer für PS2](https://nexowatt.github.io/ZOCKO/spielen/#spiel/funkfeuer) ausprobieren. Für den [N64-Bildtest](https://nexowatt.github.io/ZOCKO/spielen/#system/n64) auf **Farbtest ohne eigene Datei** tippen.

### 30 Systeme in der gehosteten Webfassung

- Neun Systeme laufen schon im gemeinsamen Offline-Launcher. Das sind NES, Game Boy, Game Boy Color, Game Boy Advance, Master System, Game Gear, SG-1000, CHIP-8 und SUPER-CHIP.
- Der Web-Player ergänzt 20 Systeme über EmulatorJS. Dazu gehören SNES, N64, DS, Virtual Boy, Famicom Disk System, PS1, Mega Drive, 32X, Mega-CD, Atari 2600/5200/7800, Neo Geo Pocket und Pocket Color, PC Engine und PC Engine CD, WonderSwan und WonderSwan Color, ColecoVision und C64.
- Die PS2-Ansicht mit Play! ist experimentell. Sie braucht WebGL 2, WebAssembly-Threads und bei GitHub Pages einen aktiven Service Worker. Er wirkt nur unter `spielen/ps2/`. Beim ersten Start lädt diese Unterseite einmal neu. Starte sie bei Problemen direkt im aktuellen Chrome oder Firefox.

Die Webfassung lädt weitere Emulatoren bei Bedarf von der ZOCKO-Website. Die Spieldateien und ein optionales eigenes BIOS bleiben auf deinem Gerät. Verwende einzelne, unkomprimierte Dateien mit der angezeigten Endung. Die Dateiauswahl für die zusätzlichen Systeme gilt für diese Sitzung. Prüfe bei größeren Abbildern den verfügbaren Arbeitsspeicher. [Lizenzen und Quellen](https://nexowatt.github.io/ZOCKO/spielen/cores/licenses.html) beachten. Snes9x und PicoDrive sind nur für nichtkommerzielle Nutzung vorgesehen.

Die Webfassung folgt dem Entwicklungsstand auf main. Geräteprofile sind Vorschauen. Android, Linux und ZOCKO OS haben eine eigene Auswahl an lokalen Emulatoren. Unter Linux und ZOCKO OS öffnet **Retro → Emulatoren → Web-Emulatoren** zusätzlich die gehostete Version. Windows-Laufzeiten benötigen die installierte Ausgabe.

## [ZOCKO herunterladen](https://nexowatt.github.io/ZOCKO/)

| Ausgabe | Für dein Gerät |
|---|---|
| [ZOCKO OS](https://nexowatt.github.io/ZOCKO/#os) | Steam Deck, PC oder Raspberry Pi 5 mit eigenem Startmedium |
| [USB-Updates für ZOCKO OS](https://nexowatt.github.io/ZOCKO/#usb) | Updatepaket und Signatur für Raspberry Pi 5 oder PC und Steam Deck ab ZOCKO OS 0.11.5 |
| [ZOCKO Mobile](https://nexowatt.github.io/ZOCKO/#mobile) | Android-Handheld oder Smartphone mit ARM64 |
| [ZOCKO Desktop](https://nexowatt.github.io/ZOCKO/#desktop) | Bestehender Linux-Desktop, als DEB oder ZIP |

[Installation und Updates](https://nexowatt.github.io/ZOCKO/#installation) · [Alle Versionen](https://github.com/NexoWatt/ZOCKO/releases) · [Lizenzen](LICENSE)

## Spiele auswählen und starten

Die installierten Versionen starten unter **Retro → Spiele**. Wähle ein Spiel mit A oder durch Antippen. ZOCKO verwendet den gespeicherten oder einen passenden verfügbaren Emulator. Das Reglersymbol an eigenen Spielen öffnet die Optionen. Unter Linux kannst du dort den bevorzugten Emulator pro Titel ändern. Bei fehlender Unterstützung zeigt ZOCKO die verfügbaren Möglichkeiten. **Start** führt weiter zum bisherigen Hauptbildschirm.

## ZOCKO OS für Pi 5 und PC

**Cloud-Gaming** · Die Cloud-Kacheln öffnen in ZOCKO OS im Vollbild. Halte für die Anmeldung **Share + Options** oder **View + Menü** 1,2 Sekunden und lasse los. **R3** schaltet zurück ins Spiel. Unter **System → Spiele-Boost** kannst du auf dem Pi 5 das CPU-Leistungsprofil für Spiele aktivieren und [LAN, WLAN und Internet prüfen](os/README.md#spiele-boost-und-verbindung).

**Spiele auf der Systemkarte** · Wenn Windows unter `ROMs` nur wenige GiB zeigt, nutze in ZOCKO OS **System → Spiele übertragen**. Damit gelangen Spiele vom PC, vom USB-Stick oder aus dem ROMs-Ordner auf die große Datenpartition. Für neue Pi-5-Karten ab 64 GB gibt es zusätzlich [40 GiB zum Kopieren im Windows-Explorer](os/card/README.md). Das Schreiben des Abbilds löscht das Ziel. Das Softwareupdate erhält die Aufteilung.

**Neu in 0.12.6** · Auf der Startseite von ZOCKO OS siehst du nach Home das laufende Spiel und kannst direkt [weiterspielen oder beenden](os/README.md#weiterspielen). Für den Raspberry Pi 5 gibt es ein sparsameres N64-Profil.

**Seit 0.12.5** · [ZOCKO Web](os/README.md#zocko-web) zeigt die Seite im Vollbild mit TV-Skalierung und ausblendbarer Leiste. **Store → Free-to-Play → Asphalt Legends** bietet die Steam- und Xbox-Cloud-Wege gemeinsam an. Steam für ARM64 ist auf dem Raspberry Pi 5 experimentell. [Client einrichten und Spiele öffnen](os/README.md#free-to-play)

**Seit 0.12.4** · [TV-Ansicht und Spielauflösung](os/README.md#fernseher-und-spielauflösung) von HD bis 4K, eigene Dialoge für PlayStation und Gaming-PC unter **Remote** sowie direkter Spielstart im Vollbild. In der Bibliothek öffnet **Select** bei löschbaren lokalen Spielen die [Löschabfrage](os/README.md#einzelne-spiele-löschen). Beim Spielen in ZOCKO OS bleibt das grüne RetroArch-Menü geschlossen. Mit **PS** oder **Guide** kommst du zurück zu ZOCKO. [Controller und Einstellungen](os/README.md#gamepads-im-emulator)

**Seit 0.12.3** · **System → Speicherplatz → USB-Spielespeicher** liest eigene Spiele direkt von einem separaten USB-Stick oder einer Festplatte. Über **Spiele löschen** kannst du lokale Einzeldateien und passende Downloads nach Prüfung entfernen. [Ordner, Automatik und Auswerfen](os/README.md#usb-spielespeicher). Für N64 stehen ein eigenes Testbild und zwei alternative Startmodi über die [N64-Bildhilfe](os/README.md#nintendo-64-bei-schwarzem-bild) bereit.

**Cloud seit 0.12.2** · Auf der Startseite stehen **Zuletzt gespielt** und **Neu & empfohlen**. Über **Cloud → Meine Cloud → Luna auf Startseite** bestimmst du die Sichtbarkeit. Leere den Cloud-Verlauf vor einem Kontowechsel. Öffne Luna nach der Rückkehr zu ZOCKO erneut, um dein laufendes Fenster zurückzuholen. **Cloud → Meine Cloud** zeigt in dieser Sitzung erkannte Luna- und Xbox-Spielseiten und verfügbare Videomesswerte. Bei Cloud-Spielen vor dem Wechsel im Spiel pausieren. Die integrierten Spiele, RetroArch und Dolphin unterstützen die automatische Fokus-Pause.

**Seit 0.12.2** · Auf ZOCKO OS unter **System → Spiele → PlayStation und Xbox** siehst du die verfügbaren Emulatoren. PS1 mit PCSX ReARMed und PS2 mit Play! sind im Systemabbild und im Update enthalten. Die [Xbox-Einrichtung](os/README.md#playstation-und-xbox) prüft zuerst das Gerät. Auf dem Pi 5 kannst du xemu und Xenia Edge mit Vulkan als experimentelle ARM64-Kerne einrichten. Auf einem geeigneten PC laufen die Einrichtung für xemu und Xenia Canary. Über die offiziellen Store- und Bibliotheksseiten lassen sich Konsolenkäufe verwalten. Für PlayStation Remote Play brauchst du eine eigene PS4 oder PS5. Store-Käufe liefern keine lokalen Spieldateien für die Emulatoren.

**Seit 0.12.1** · Mit **Spielprofil → Grafik für dieses Spiel** siehst du die [automatischen Grafikeinstellungen](os/menu/GRAPHICS.md) und kannst sie für jeden unterstützten Titel ändern. **System → Spiele → Steam-Spiel prüfen** ruft auf Wunsch die Systemanforderungen für eine Steam-App-ID ab. Im PortMaster-Katalog findest du mit dem Filter **Mit ZOCKO-Startweg** die unterstützten Titel. Auf einem Pi 5 mit ZOCKO auf der microSD kannst du [Android einmalig von einem eigenen USB-Laufwerk starten](os/android/README.md). Der Wechsel startet den Pi neu und ist experimentell.

**Seit 0.12.0** · Unter [Lokal spielen](os/README.md#lokal-spielen) findest du Linux-Spiele, ausgewählte PortMaster-Titel, Steam und die Windows-Optionen für dein Gerät. Steam für ARM64 und FEX auf dem Pi sind experimentell. Unter **System → Spiele → Spielprofile** stehen Startmöglichkeiten, Speicherhinweise und eigene Testergebnisse. Für 0.11-Versionen wähle **System → Softwareupdate → Beta → Jetzt prüfen**. Mit **Neustart zum Testen** wechselst du nach abgeschlossener Prüfung auf das neue System.

**Seit 0.11.15** · ZOCKO OS für Pi 5 und PC nutzt zwei feste Systembereiche. Das nächste Update ersetzt die ältere Installation. Bei knappem Speicher kann der neue Updater Pakete im freien Arbeitsspeicher prüfen. Unter **System → Speicherplatz** siehst du den aktiven Bereich, das nächste Ziel und die freien MiB. [Update bei wenig Speicher](os/README.md#update-bei-wenig-speicher)

Die Bildschirmtastatur öffnet sich beim Klick in ein Textfeld. Web-Downloads laufen nach der Rückkehr zur Spieleauswahl weiter. Der Pi nutzt für N64 eine passende OpenGL-ES-3-Laufzeit. Der Praxistest auf dem Pi steht aus.

Falls der Download auf einem älteren System abbricht, verwende ab installiertem 0.11.5 das [Update vom USB-Stick](os/README.md#update-vom-usb-stick). Die neue Wiederaufnahme greift erst nach dem Wechsel.

**Seit 0.11.13** · [Cover für eigene ROMs](os/README.md#cover-für-eigene-spiele) erscheinen in der Bibliothek, unter Retro und im Schnellstart. Unter Linux und ZOCKO OS liest ZOCKO ein gleichnamiges Bild neben dem Spiel. Die optionale Online-Suche unter **Bibliothek → Cover** ist auch im Browser verfügbar. Android liest lokale Bilder beim erneuten SD-Scan. Manuell wählst du ein Bild unter **Retro → Spiele → Optionen → Cover auswählen**.

**Seit der Beta 0.11.12** · Unter [System → Controller & Bluetooth → Spielerplätze](os/README.md#spielerplätze) kannst du bis zu vier Controller zuordnen. Controller 1 steuert das Menü und den Browser. Bei unterstützten Wii-Fernbedienungen zeigt eine blaue LED den Spielerplatz an.

**Seit der Beta 0.11.11** · ZOCKO OS liest beim Spielstart die angeschlossenen Gamepads aus und [belegt die Tasten für die lokalen Emulatoren](os/README.md#gamepads-im-emulator). Die schnelle Browserabfrage pausiert außerhalb des Browsers. Unter **System → Systemdiagnose** siehst du die verfügbaren RetroArch-Profile für angeschlossene Geräte und, wenn das System sie liefert, die Wartezeiten für CPU, Speicher und Datenträger.

**Seit der Beta 0.11.10** · Auf dem Pi 5 und PC bündelt [ZOCKO Web](os/README.md#zocko-web) Zoom, Downloads und Bildschirmtastatur in einem Menü für Controller und Touch. Auch ohne Analogsticks kannst du den Mauszeiger steuern. Chromium stellt die Seiten dar. Die Übersetzung ist in ZOCKO OS abgeschaltet. Eine Überwachung startet die Browserleiste bei einem Stillstand neu.

**Seit der Beta 0.11.9** · Der Browser lässt sich [mit dem Controller bedienen](os/README.md). Der linke Stick bewegt den Mauszeiger, der rechte scrollt. Mit dem Steuerkreuz nach oben erreichst du die Leiste. Drücke R3 vor dem Cloud-Spiel und halte zum Zurückwechseln Share + Options oder View + Menü 1,2 Sekunden. Hängt die Leiste, halte PS oder Home zwei Sekunden allein gedrückt und lasse los.

**Seit der Beta 0.11.8** · Auf dem Pi 5 und dem PC kannst du unter **System → Softwareupdate → Zur Vorversion** zum vorherigen System zurückkehren, wenn ein geprüfter Vorgänger vorhanden ist. Eine neue Karte hat zwei Systempartitionen. Updates wechseln zwischen A und B, normale Neustarts bleiben auf dem zuletzt bestätigten System. [Wie die Rückkehr funktioniert](os/README.md#zur-vorversion)

**Persönliches Offline-Abbild mit 56 Systemprofilen** · Der [Abbildhelfer](os/README.md#die-56-systemprofile) installiert die 12 lokal vorliegenden Zusatzkerne schon vor dem Schreiben der Karte. Die zusätzliche Sicherung auf der Startpartition ermöglicht Reparaturen ohne Internet. Beim WLAN-Scan bleiben gleichnamige WPA3- und WPA2/WPA3-Zugangspunkte getrennt auswählbar.

**Seit 0.11.6** · ZOCKO Web hat eine eigene Leiste mit Zoom. Mit **Share / Select** öffnest du die Tastatur für Webanmeldungen. **R1 / L1** wechselt das Eingabefeld. Drücke die PS-Taste kurz, um zu ZOCKO zurückzukehren. Unter **Retro → Downloads** siehst du den Fortschritt. Der Browser speichert auf dem Startmedium. Eindeutige Spieledateien gelangen automatisch in die Bibliothek. [Bedienung und unterstützte Downloads](os/README.md#spiele-und-bedienung)

Gekoppelte Controller können sich auch beim späteren Einschalten wieder verbinden. ZOCKO merkt sich den abgeschlossenen Assistenten im Profil. Nach der Bestätigung läuft das Update automatisch im Hintergrund. Neben der Uhr siehst du den Fortschritt und später **Bereit**. Starte erst nach dem Speichern deiner Spiele neu.

Unter **System → Spiele → Steam-Konto** kannst du deine Steam-ID mit dem Gerät verknüpfen und deine Spieleliste bei Steam öffnen. Zum lokalen Spielen meldest du dich im separat installierten Steam-Client an. Auf dem Pi ist [Steam für ARM64](os/steam/ARM64.md) experimentell. [Anmeldung und Grenzen](os/README.md#steam-konto)

**Seit 0.11.5** · Über den Powerbutton neben der Uhr kannst du ZOCKO OS neu starten und ausschalten. Beide Aktionen brauchen eine Bestätigung. Unter **System → Softwareupdate** kannst du [neuere Versionen vom USB-Stick installieren](os/README.md#update-vom-usb-stick). Dazu brauchst du das passende OTA-Paket und die Signatur auf einem FAT32- oder exFAT-Stick. Für den Umstieg von 0.11.3 oder 0.11.4 auf 0.11.6 ist einmal Internet erforderlich, etwa per USB-Tethering mit Android.

Bei fehlendem Ton öffne **System → Tonausgabe**, wähle den HDMI-Ausgang, stelle eine niedrige Lautstärke ein und starte **Testton**. Der eingebaute Spieler startet mit Ton und merkt sich die manuelle Stummschaltung. Alte, lautlose Kopien von Prismapuls oder Nebelwacht werden nicht überschrieben. Die aktualisierten Versionen gibt es im Game Center.

Beim Einschalten erscheint das animierte ZOCKO-Logo. Unter **System → Startlogo & Ton** kannst du die Animation oder den Ton abschalten. Die WLAN-Einrichtung bietet eine einblendbare Passwortkontrolle, mehr Zeit für die Adressvergabe und gezielte Wiederholungen. [WLAN einrichten und ältere Versionen aktualisieren](os/README.md#wlan-und-update-von-0113).

Das Basisabbild 0.12.6 enthält lokale Emulatoren für **40 der 56 Systemprofile**. Dazu gehören N64 auf beiden Geräten, DOSBox Pure, Atari 5200 und ColecoVision. Weitere 16 Systeme teilen sich 12 optionale Kerne. Du kannst sie [auf der SD-Karte für den ersten Start vorbereiten](os/README.md#die-56-systemprofile) oder in **System → Retro-Emulatoren** direkt vom jeweiligen Anbieter beziehen. Die Verfügbarkeit einzelner Spieletitel hängt von den eigenen Dateien, der Firmware und der Hardware ab.

## Controller beim ersten Start

ZOCKO OS für Raspberry Pi 5 und PC startet beim ersten Mal mit **Controller & Bluetooth**. Schließe ein USB-Gamepad, eine Maus oder eine Tastatur an. Bei geeigneten PS3- und PS4-Controllern kannst du **USB-Kopplung starten** wählen. Für andere Funkgeräte wähle **Geräte suchen**. Nach der Einrichtung startet ZOCKO direkt in die Spieleauswahl. **System → Controller & Bluetooth** öffnet den Assistenten erneut. Ein kurzer Druck auf Guide, PS oder Home holt das Menü bei unterstützten Controllern zurück. Zum Einschalten des ausgeschalteten Pi 5 brauchst du den Netzschalter oder die Stromversorgung.

Im Assistenten stehen Anleitungen für die originalen Joy-Con der ersten Switch und die Wii Remote bereit. Die Joy-Con lassen sich einzeln quer oder zusammen als ein Gamepad verwenden. Für Wii-Spiele gibt es einen eigenen optionalen Dolphin-Modus. Die Tests mit physischen Controllern am Pi 5 stehen aus.

[Anleitung zur Kopplung und zum ersten Pi-Test](os/README.md#controller-und-bluetooth)

## Remote Play in ZOCKO OS

[Remote-Menü im Browser ansehen](https://nexowatt.github.io/ZOCKO/spielen/#remote/os) · [Kopplung und Voraussetzungen](os/README.md#remote-play)

Wähle **Remote → PlayStation** oder **Remote → Gaming-PC**. Kopple das Gerät und wähle **Ziel merken** und **Vollbild starten**. ZOCKO OS für PC und Raspberry Pi 5 bringt Chiaki für PS4 und PS5 sowie Moonlight für deinen Spiele-PC mit. Für PlayStation brauchst du den Kopplungscode und je nach System die PSN-Account-ID in Base64. Auf dem Spiele-PC richtest du Sunshine ein. Xbox Remote Play nutzt den Webzugang von Microsoft. Auf dem PC und Steam Deck kannst du zusätzlich Steam einrichten. Für Remote Play muss das jeweilige Gerät erreichbar sein. Die Browser-Vorschau zeigt die Einrichtung. Die beiden lokalen Clients laufen im installierten OS.

## Browser und Speicherort

Unter **Apps → Plattformen → Webbrowser** öffnest du eine öffentliche HTTPS-Adresse. **Startseite speichern** merkt sie sich auf diesem Gerät. **Entfernen** löscht die gespeicherte Adresse. Speichere keine persönlichen Anmeldelinks. Mit **Tastatur** kannst du einfache Adressen auch am Controller eingeben.

- **Android** öffnet die Seite in einer getrennten Webansicht ohne Zugriff auf die Steuerung des Launchers. Ab Android 9 hat sie ein eigenes WebView-Profil. Der Systemdialog bietet für öffentliche HTTPS-Downloads die verfügbaren Zielordner einschließlich freigegebener SD-Karten an. Nach der Speicherortwahl arbeitet ein interner Download-Dienst die Aufträge nacheinander ab, auch wenn du die Webansicht verlässt. Unter **System → Web-Downloads** siehst du den Fortschritt und kannst abbrechen. Android-Benachrichtigungen sind optional. Verknüpfte Spieleordner werden nach erfolgreichem Speichern erneut eingelesen. Beenden der App über Android oder ein Neustart unterbrechen die Übertragung. Downloads mit Anmeldung, lokale Blob-Links und die Installation weiterer APKs werden hier nicht unterstützt.
- **ZOCKO OS** enthält Chromium. Laufende Übertragungen findest du unter **Retro → Downloads**. ZOCKO speichert in **ZOCKO → Downloads** und übernimmt eindeutig erkannte, vollständige Spiele in die Bibliothek. Mit **PS / Home** kehrst du währenddessen zur Spieleauswahl zurück. Dieser Bereich liegt auf dem ZOCKO-Startmedium. Das bestehende FAT32-Spieleverzeichnis bleibt im Betrieb schreibgeschützt. **Super + Z** holt ZOCKO nach vorn.
- **Linux Desktop** verwendet installiertes Chromium mit einem eigenen Browserprofil und einer Abfrage zum Speicherort. Unter **Retro → SD-Karte** kannst du einen externen ROMs-Ordner einbinden.
- **Webfassung** zeigt eigene HTTPS-Adressen in einer abgeschirmten Vorschau mit **Zurück zu ZOCKO**. Manche Websites sperren die Einbettung. Verwende dann **Im Tab öffnen** und schließe den Anbieter-Tab zur Rückkehr. In der lokalen HTML-Datei steht nur die Tab-Variante zur Verfügung. Die Download-Einstellungen des Browsers gelten.

Das externe Lesezeichen ROMsGames ruft die Seite erst auf deinen Wunsch auf. Die [Bedingungen des Betreibers](https://www.romsgames.net/terms-of-service/) verlangen eine eigene Lizenz für jede heruntergeladene ROM und schließen die gewinnorientierte Nutzung dieser Dateien aus. Der Katalog der Website gehört nicht zum Lieferumfang von ZOCKO.

Lege die Datei im passenden Unterordner ab. Verknüpfe auf Android oder Linux bei Bedarf den übergeordneten Ordner **ROMs** unter **Retro → SD-Karte**. **Neu laden** aktualisiert die Spieleauswahl. Downloads starten nie automatisch.

## Game Center ab Version 0.11.1

Öffne **Retro → Game Center** und wähle **Module**, um Prismapuls oder Nebelwacht zu installieren. Für ältere Versionen kannst du [beide Spiele herunterladen](https://nexowatt.github.io/ZOCKO/#game-center) und als eigene NES-Dateien importieren.

Die Bibliothek enthält **19 direkt startbare Offline-Spiele, zwei installierbare NES-Module und vier PlayStation-Programme**. Nutze dein Handheld für Remote Play oder ergänze deine Bibliothek über eine SD-Karte. ZOCKO ist ein Launcher für ein vorhandenes Android oder einen Linux-Desktop. Die Bibliothek und die Tastenbelegung bleiben auf dem jeweiligen Gerät.

| Bereich | Was du dort findest |
|---|---|
| Start | Bibliothek und Remote Play, in ZOCKO OS die aktive Sitzung, dazu Schnellstarts und Empfehlungen |
| Bibliothek | Eigene Spiele, Favoriten, Verlauf, Apps und Dienste |
| Retro | 12 in Android integrierte Systeme, SD-Karte, 56 Systemprofile |
| Store | Zwölf ausgewählte Retro-Neuauflagen für PC, Original-Cover und sechs offizielle Shops |
| Cloud | 21 Xbox-Spielseiten und weitere Webdienste, abhängig von Konto, Land und Browserfreigabe |
| Remote | Android mit Xbox-Webzugang und eigenem HTTPS-Streaming-Server. Linux unterstützt auch separate Clients. |
| Apps | Webbrowser, Webangebote, integrierte Emulatoren und Geräteprofile |
| System | Gameplay, Updates, Tastenbelegung, Kalibrierung, Gerätetest und Hilfe |

## ZOCKO OS für microSD und USB

Die [Startabbilder für Raspberry Pi 5 und x86-64-PCs](os/README.md) starten vom Wechseldatenträger direkt in die Spieleauswahl. Auf dem [Steam Deck](os/steam/README.md) und anderen x86-64-PCs richtet **System → Steam und Proton** den Steam-Client im eigenen Benutzerprofil ein. Gehe zuvor auf **System → Speicherplatz → Speicher erweitern**. Für den Umstieg von OS 0.10.0 verwende ein separates Medium. Ab 0.11.0 gibt es zwei Systempartitionen für Updates. Die Android-APK und das Debian-Paket bleiben separat nutzbar.

## ZOCKO als Konsole nutzen

Auf einem Linux-PC mit x86-64 kannst du die [optionale ZOCKO-Sitzung](linux/console/README.md) ausprobieren. Installiere das Debian-Paket mit den empfohlenen Paketen auf einem vorhandenen X11-Desktop und wähle beim nächsten Anmelden **ZOCKO**. Das startet die Spieleoberfläche mit einem eigenen Fenstermanager. **Super + Z** holt das Menü nach vorne. Speichere offene Spiele, bevor du dich abmeldest. Dein anderer Desktop bleibt auswählbar. Auf Android wählst du unter **System → Start-App auswählen** die ZOCKO-App. Es handelt sich um eine App und eine experimentelle Linux-Sitzung. Ein bootfähiges Systemabbild ist nicht enthalten.

Die Startseite bietet direkten Zugriff auf die Bibliothek und Remote Play. Jetstrom findest du unter **Bibliothek → Lokal**. Eine laufende Partie rückt in ZOCKO OS auf die große Fläche der Startseite. Die Cloud-Kacheln öffnen direkt die Seite des ausgewählten Spiels. Das Cloud-Menü beginnt mit der Spieleliste. Unter **Dienste** erreichst du die weiteren Anbieter. Empfehlungen und zuletzt gespielte Titel sind von der aktiven Sitzung getrennt. Ob du ein Spiel nutzen kannst, prüft der Anbieter.

## Android mit einer einzigen APK

Installiere **ZOCKO-0.12.6.apk**. ZOCKO installiert keine zusätzlichen Apps. Beim Wechsel von 0.7.0 bleiben bereits separat installierte Programme und ihre Daten auf dem Gerät. Über **System → Android-Spiele** kannst du die Suche nach installierten Spielen im eigenen Profil aktivieren und wieder ausschalten. Android muss die App als Spiel erkennen und einen Startbildschirm dafür bereitstellen. Die Berechtigung für Paketinstallationen ist für bestätigte Updates von ZOCKO selbst vorgesehen.

**System → Handheld-Modus** zeigt freien Speicher, den Status als Startbildschirm und die Verfügbarkeit von Windows x64. Mit **Als Start-App wählen** legst du ZOCKO über die Android-Systemauswahl als Startbildschirm fest. Die APK ist für ARM64. Ein Geräte-Image muss getrennt für das jeweilige Board gebaut und getestet werden. [Startbildschirm und Systemintegration](SYSTEM.md)

**Retro → Emulatoren** enthält neben den neun bisherigen Systemen jetzt PCSX-ReARMed für PS1, Play! für PS2 und ParaLLEl für N64. Starte die vier PlayStation-Programme unter **Retro → Spiele** oder verknüpfe eigene Dateien über das gewünschte System. Für PS1 und N64 ist OpenGL ES 3.0 vorgesehen. Play! braucht OpenGL ES 3.2 und JIT-Unterstützung. [Steuerung und Spielstände](android/native/README.md)

**Apps → PC-Spiele → Windows lokal** erkennt EXE-Dateien für x86 und x64. Kleine x86-Importe verwenden weiterhin Boxedwine. x64, gemischte Pakete und größere Importe nutzen experimentell Box64 und Proton Wine 11. Die bisherige Importgrenze von 128 MiB entfällt. Der Import ist durch den freien Speicher, 100.000 Einträge und 256 GiB entpackte Daten begrenzt. Die x64-Laufzeit benötigt Android ab 12, ARM64 und 4-KiB-Speicherseiten. Getestet wurden die Dateiverarbeitung und das Starten des Wine-Laders. Es gibt noch keinen vollständigen x64-Spieltest auf einem Android-Gerät. [Installation und Grenzen](android/WINDOWS.md)

**Cloud** lässt ZOCKO im Browser geöffnet. Nach **Im Tab öffnen** schließt du zur Rückkehr den Anbieter-Tab. In der Android-App öffnen unterstützte Cloud-Spielseiten im Vollbild. Tippe auf **‹ ZOCKO** zum Beenden oder halte die Taste für die Webleiste. Android-Zurück, L1 + R1 + Start oder F10 beenden die Webansicht. Die Linux-Ausgabe öffnet Cloud-Spiele im eigenen Chromium-Fenster mit Vollbild und getrenntem Profil. F11 wechselt die Ansicht. In ZOCKO OS hältst du für die Websteuerung Share + Options oder View + Menü 1,2 Sekunden und lässt los. Guide oder Super + Z führt zurück ins Menü. Für **Remote → Eigener Gaming-PC** brauchst du einen kompatiblen HTTPS-Streaming-Server. Einen nativen PS4/PS5-Client enthält die APK noch nicht.

## Titelbilder und Retro Store

Der Store zeigt PC-Neuauflagen und Sammlungen. Die Produktnummer legt für jede Ausgabe das Bild fest. Die Bibliothek führt Überschneidungen bei Xbox und Steam zusammen. Eine Shop-Verknüpfung enthält weder das Spiel noch einen Offline-Installer. Die mitgelieferten Spiele haben eigene Motive oder eine Aufnahme ihrer Bildausgabe.

Bei eigenen ROMs erzeugt ZOCKO nach mindestens 120 Bildern beim Verlassen eine erste lokale Aufnahme, sofern das Bild nicht leer ist. Mit **Pause → Titelbild setzen** wählst du selbst eine Szene. Bei Windows-Spielen gibt es dafür **Titelbild setzen** oder **Cover** direkt in der oberen Leiste. Die Aufnahmen bleiben auf deinem Gerät. Unbekannte Titel ohne Bild erhalten ein neutrales Symbol.

## Gameplay und Spielprofile

- Unter **System → Gameplay** wählst du Automatik, Akku, Ausgewogen oder Leistung. Jetstrom begrenzt Auflösung und Bildrate je nach Profil auf maximal 960, 1600 oder 2160 Pixel an der langen Seite und 30, 60 oder 120 Bilder pro Sekunde. Das sind Obergrenzen. Die tatsächliche Leistung hängt vom Gerät ab.
- Die Automatik berücksichtigt gemeldete Displayfrequenz, RAM, Energiesparmodus, Ladestatus und Wärmelast. Bei hoher Wärmelast oder niedrigem Akkustand ohne Ladekabel schaltet sie auf Akku. Die integrierten Retro-Spiele berechnen weiterhin ihr ursprüngliches Spieltempo und zeichnen im Akkumodus normalerweise jedes zweite Bild. Einstellungen externer Linux-Programme und Webstreams bleiben beim jeweiligen Anbieter.
- **Bibliothek → Spielprofile** oder im OS **R3** auf einem Spiel zeigt dessen Einstellungen und deine lokale Bewertung pro Geräteprofil. Bei mehreren verfügbaren Wegen bevorzugt die Automatik installierte Spiele. Ein ausdrücklicher Start aus der Cloud-Ansicht führt zur Spielseite. Fehlt bei der Wahl „Cloud“ die Verbindung, kann die lokale Version übernehmen.
- **FPS-Anzeige** misst die von den integrierten Spielen gezeichneten Bilder. Im Profil steht nach dem Beenden der Mittelwert der Messintervalle und der höchste P95-Wert. In dessen Intervall lagen 95 Prozent der Bildabstände höchstens bei diesem Wert. Ein kurzer Test ist kein Nachweis dauerhaft flüssiger Wiedergabe.
- **Streaming testen** sendet auf Wunsch sechs HTTPS-Anfragen an www.xbox.com. Die Web-Antwortzeit und ihre Schwankung sind Anhaltspunkte. Damit lassen sich weder der Paketverlust noch die Verzögerung am Spielserver bestimmen.
- **System → Controller testen** zeigt beide Analogsticks und Trigger. Passe Totzone und Empfindlichkeit je Controller an. In **Kurvenwind** lenkst du mit dem linken Stick, gibst mit RT Gas und bremst mit LT.

## Windows-Spiele unter Linux

1. Wähle **Apps → PC einrichten**. ZOCKO erkennt auf x86-64 vorhandene Clients und zeigt RAM und, sofern prüfbar, Vulkan an. Im Browser öffnet `#linux` eine lokale Simulation mit Beispieldaten.
2. Wähle eine Komponente oder **Fehlende einrichten**. Lies die Schritte vor dem Start. [Details zu Paketen und Berechtigungen](linux/README.md) findest du im Linux-Handbuch.
3. **Steam** öffnet die Spielinstallation. [Proton](https://github.com/ValveSoftware/Proton) wird über Steam angefordert. Bestätige den Download im Client und prüfe anschließend die Erkennung. Die Kompatibilität kann pro Spiel eine Einstellung in Steam erfordern. Für die ausgewählten Steam-Angebote gibt es Berichte bei [ProtonDB](https://www.protondb.com/). Treiber, Kopierschutz, fehlende 32-Bit-Bibliotheken oder [Anti-Cheat](https://partner.steamgames.com/doc/steamhardware/proton) können einen Start verhindern.
4. **[Heroic](https://heroicgameslauncher.com/)** verwaltet deine Konten und Spiele von Epic, GOG und Amazon. Melde dich dort an, installiere das Spiel und kehre zu **Bibliothek → Lokal** zurück. ZOCKO liest lokale Spieleinträge und prüft beim Start erneut den Installationsordner.
5. **Wine** startet eigene vertrauenswürdige Windows-Dateien. Nutze **Installer wählen**, installiere auf Laufwerk C und wähle danach die eigentliche Spiel-EXE. Bei portablen Spielen reicht **Portable EXE wählen**. Wine hat Zugriff auf persönliche Dateien. Die getrennten Spielordner ersetzen keine Sandbox.

## Spielebibliothek und Konten

Die **Bibliothek** bündelt integrierte und importierte Spiele, Favoriten, Verlauf und Streaming-Angebote.

- **Android** nutzt die integrierten Spiele und Webansichten. Kontodaten gibst du ausschließlich auf der Seite des Anbieters ein. Kontrolliere die angezeigte Domain.
- **Linux** liest lokale Steam-Bibliotheken einschließlich Flatpak und zusätzlicher Laufwerke. ZOCKO erkennt vollständig installierte Titel anhand der Manifestdateien. Über **Steam installieren** öffnet sich die Installationsanfrage im eingerichteten [Steam-Client](https://store.steampowered.com/about/linux). Prüfe vor dem Kauf Linux-Unterstützung, Proton und Systemanforderungen. Ein PC-Spiel kann auch an fehlendem Anti-Cheat-Support scheitern.
- **Linux** unterstützt je nach Installation Steam Link, Moonlight und chiaki-ng. Kopple das Gerät einmal im jeweiligen Client. Einzelheiten stehen im [Linux-Handbuch](linux/README.md).
- **Browser** simuliert Geräteprofile. Mit `#gameplay/rp6` öffnest du das Beispielprofil für den Retroid Pocket 6, mit `#gameplay/android` das Xiaomi. Das sind Beispielwerte und keine Messungen.

Ein Kauf im verlinkten Store garantiert keine Kompatibilität mit ZOCKO. Die Lizenz- und Geräteprüfung bleibt beim Anbieter. Die Spielebibliothek eines Online-Kontos wird nicht synchronisiert.

## Gleich spielen

Unter **Retro → Game Center** und im **Store** kannst du Prismapuls und Nebelwacht direkt aus dem mitgelieferten Paket installieren. ZOCKO prüft den Inhalt vor dem Speichern. Beide Spiele erscheinen in deiner lokalen Bibliothek und laufen mit dem eingebauten NES-Emulator. Die Installation benötigt weder ein Konto noch Internet. Für die Speicherkarte stehen die Originaldateien im [Game Center](https://nexowatt.github.io/ZOCKO/#game-center). Du kannst dieselben Dateien in älteren Versionen als eigene NES-Spiele importieren.

Öffne **Retro → Spiele**. Das [Spieleverzeichnis](SPIELE.md) nennt alle Titel und ihre Herkunft. 19 Spiele einschließlich Jetstrom sind direkt nutzbar. Für vier weitere Homebrew-Spiele enthält die ARM64-APK die Emulatoren. Unter Linux brauchst du dafür einen passenden externen Emulator.

| Spiel | So geht es los |
|---|---|
| Wolkensaat | Laufe zu den Windblumen. A springt, ein zweiter Druck löst den Luftsprung aus. Halte B zum Gleiten. |
| Bogenbucht | Ziele mit links und rechts. Stelle mit hoch und runter die Stärke ein. A schlägt, B nimmt den Schlag zurück. |
| Kurvenwind | Lenke mit links und rechts. A beschleunigt, B bremst. Auf drei Strecken zählt die Zeit. |
| SUPER-CHIP | Leuchtfang ist ein neues, in ZOCKO enthaltenes Programm. Lenke das Boot nach links und rechts und fange neun Kristalle. |
| CHIP-8 | Zehn Spiele aus dem [CHIP-8 Community Archive](https://github.com/JohnEarnest/chip8Archive) laufen mit einem eigenen Interpreter ohne Ton. Die Pause zeigt die Steuerung. Start beginnt neu. |
| PS1 | [Sternwache](retro/PSX.md) und [Schaltwerk](retro/PSXMAZE.md) als PS-X EXE im externen Emulator öffnen. |
| PS2 | [Funkfeuer](retro/PS2.md) und [Blitzlicht](retro/PS2ZIEL.md) als ELF in Play! oder PCSX2 öffnen. |

Die vier PlayStation-Programme sind im SD-Paket enthalten. Unter Linux kannst du einen erkannten Emulator verwenden. Eine PS-X EXE ist ein Programm für die erste PlayStation. Das Paket enthält kein BIOS.

Touch, Tastatur und Controller lassen sich kombinieren. L bzw. Esc öffnet die Emulatorpause. Z/X entsprechen A/B, Enter ist Start, die Leertaste Select. Die GBA-Schultertasten sind LT/RT bzw. Q/E. Die integrierten Konsolen unterstützen Ton. Einzelne Titel wie Lichtspur erzeugen selbst keinen Ton.

**Pause → Speichern** schreibt den aktuellen Stand. Beim nächsten Speichern bleibt der frühere unter **Vorheriger** erhalten. Mit **Exportieren** sicherst du den aktuellen Zustand als `.zsave`. Öffne zum Import das gleiche Spiel und wähle in der Pause die gesicherte Datei. Importiere nur eigene Sicherungen. Der Import verändert zunächst die laufende Sitzung. **Speichern** übernimmt den Stand dauerhaft. Die Sicherung enthält keine vollständige Spieldatei.

## Eigene Spiele und SD-Karte

1. **Retro → Spiel hinzufügen** kopiert eigene unkomprimierte Dateien lokal in die Bibliothek. NES und klassische Game-Boy-Module werden bis 4 MiB geprüft. Hinzu kommen Game Boy Color (.gbc, 8 MiB), Game Boy Advance (.gba, 32 MiB), Master System (.sms, 1 MiB), Game Gear (.gg, 1 MiB) und SG-1000 (.sg, 64 KiB). CHIP-8 und SUPER-CHIP nutzen .ch8 und .sc8 bis 3584 Byte. Die Dateiendung allein garantiert keine Kompatibilität.
2. Speichere das enthaltene Paket über **Retro → SD-Starterpaket → ZIP speichern** oder baue es mit `make sd` selbst. Entpacke es auf der Karte, behalte vorhandene Dateien und wähle in ZOCKO **Retro → SD-Karte → Ordner wählen**. Wähle genau `ZOCKO/ROMs` mit seinen Unterordnern. Über **Neu suchen** liest ZOCKO die Karte wieder ein. **Trennen** entfernt die Verknüpfung. Die Spiele auf der Karte bleiben erhalten.
3. Der [Katalog](linux/catalog.json) umfasst 56 Systemordner. Die ARM64-APK bietet für alle 20 Titel des SD-Pakets interne Startwege. Auf Linux laufen davon 16 ohne weitere Emulatoren. Eigene N64-Dateien können .z64, .v64 oder .n64 sein, PS1 akzeptiert .chd, .iso, Einzelspur-.bin, .pbp oder PS-X EXE und PS2 .iso, .chd, .cso, .isz oder .elf. CUE und M3U werden auf Android nicht als eigenständige Spiele gestartet. Beim Start einer Konsolendatei liest ZOCKO sie in einen lokalen Arbeitsordner. Die App behält maximal eine solche Arbeitskopie gleichzeitig. Spielstände liegen getrennt. Weitere Plattformen sind unter Android als **Nur Katalog** gekennzeichnet. Die Dateiauswahl gewährt Zugriff auf die ausgewählten Ordner. Trennen löscht keine Dateien.

Unter **Linux** kannst du für jedes System und einzelne Spiele einen erkannten Emulator oder RetroArch-Core wählen. Ist die gespeicherte Wahl nicht mehr verfügbar, prüft ZOCKO andere nutzbare Optionen. Beispiele sind DuckStation für PS1, PCSX2 für PS2, RetroArch mit geeignetem Core für N64, PPSSPP für PSP und Dolphin für GameCube und Wii. Die [Linux-Anleitung](linux/RETRO.md) erklärt Ordner und Core-Suche. Nutze ausschließlich Spiele und Firmware, für die du die erforderlichen Rechte hast.

## Updates

Für Maintainer erklärt die [Anleitung zur Freigabe](packaging-tools/PUBLISH.md), wie ein Probelauf oder eine neue Version über GitHub Actions gestartet und geprüft wird.

Unter **System → Updates** bzw. **System → Softwareupdate** kannst du automatisch suchen lassen oder selbst prüfen. **Stabil** berücksichtigt reguläre [GitHub Releases](https://github.com/NexoWatt/ZOCKO/releases). **Beta** berücksichtigt auch Vorabversionen. Es muss eine höhere Versionsnummer und ein geeignetes Paket veröffentlicht sein. Der Beta-Kanal führt bei der Rückkehr zu Stabil keinen Downgrade durch. Ein Commit, ein Tag oder ein Entwurf startet kein Update.

- **ZOCKO OS** überprüft das signierte Paket für PC oder Pi 5 und schreibt es in das jeweils inaktive System. Die Umstellung erfolgt nach Bestätigung mit einem Teststart. Details und Grenzen stehen in der [OS-Anleitung](os/README.md).
- **Browser** prüft nur auf Wunsch. Die gehostete Vorschau lässt sich über **Live-Version neu laden** aktualisieren. Sie installiert nichts. Eine lokale HTML-Datei bleibt beim Neuladen auf ihrem Dateistand.
- **Android und Linux** fragen beim Start und anschließend etwa alle sechs Stunden im Vordergrund die öffentliche GitHub-API ab. Während eines Spiels wartet die Prüfung. **Automatisch prüfen** schaltet die Suche aus oder ein. Das Angebot erscheint unter **System**. Erst deine Auswahl startet den Download.
- **Android** prüft Dateigröße, Prüfsumme, Paketname, Versionsnummer, Versionscode und Signatur. Die [Android-Installation](android/UPDATES.md) muss bestätigt werden. Eine lokal signierte APK kann nur mit demselben Zertifikat aktualisiert werden.
- **Linux** überprüft die separate RSA-Signatur von DEB und ZIP und startet die passende Installation. Das DEB benötigt eine Systembestätigung über Polkit. Bei einer Benutzerinstallation bleibt die Autostart-Einstellung erhalten. Quellinstallationen zeigen den Versionshinweis.

Beim ersten Wechsel von einer anders signierten Android-Testversion sichere deine Daten. Android akzeptiert nur Updates mit passendem Schlüssel. Das Freigabezertifikat von 0.11.0 hat den SHA-256-Fingerabdruck `4fe3c2c29ab18386ae959e61b7c50baff637a6898fec5d9d5cf3ca3ede6118f8`.

Für Maintainer gibt es eine [Anleitung zur Paketprüfung und Veröffentlichung](packaging-tools/PUBLISH.md).

## Schnellstart aus dem Quellcode

Nach dem Klonen im Projektordner mit Python ab Version 3.9 ausführen.

```sh
python3 -B build.py
```

Für die erweiterte Webfassung mit 7z, curl und Python ab 3.10 baust du die Player separat. Öffne anschließend `http://localhost:8000/spielen/`. Die festgelegten Laufzeitpakete werden beim Build anhand ihrer SHA-256-Prüfsummen kontrolliert.

```sh
make web-player
python3 -m http.server 8000 --bind 127.0.0.1 --directory build/site
```

Der Chromium-Test `python3 tests/check_web_cores.py build/site/spielen` prüft die Spielbilder für PS1 sowie eigene Testprogramme für SNES und N64. Für die reine Offline-Oberfläche kannst du `web/index.html` lokal im Browser öffnen. Die generierten HTML-Dateien sind vom Git-Verlauf ausgenommen. Das GitHub-Quellarchiv enthält keine APK und kein DEB. Die [Installationsanleitung](LIESMICH.txt) bezieht sich auf das gebaute Installationspaket. Hinweise für Entwickler stehen in [CONTRIBUTING.md](CONTRIBUTING.md).

## Kurze Build-Befehle

Mit GNU Make kannst du unter Linux die folgenden Ziele verwenden. Die einzelnen Befehle und Abhängigkeiten findest du weiter unten.

| Befehl | Ergebnis |
|---|---|
| `make preview` | Linux-Fenster |
| `make test` | Linux-Tests und Vergleich der Oberflächen |
| `make test-ui` | Browser- und Integrationstests |
| `make covers` | Optionaler privater Bildcache für den anschließenden Build |
| `make android` | Lokal signierte Test-APK |
| `make deb` | Debian-Paket |
| `make sd` | Starterpaket für eine eigene SD-Karte |
| `make release` | Android, Linux-DEB und Linux-ZIP, SD-Starterpaket und ZIP-Prüfung |

## Architektur

| Teil | Aufgabe |
|---|---|
| `design/layout.html`, `theme.css`, `art.py`, Logo und Schriften | Offline-Oberfläche mit ZOCKO-Symbol und Jetstrom-Illustration |
| `main.js` | Bibliothek, Schnellstart, Gerätestatus, Tasten, Dienstaufrufe und lokaler Speicher |
| `game.js` | Eigenständiges Offline-Spiel Jetstrom |
| `retro/` | NES, Game Boy und CHIP-8, Touch, Tastenbelegung, eigene Programme und Archivspiele |
| `linux/catalog.json` | Gemeinsame Quelle für Dienste, Programme und Systemprofile |
| `build.py` | Erstellt aus denselben Quelldateien genau eine HTML-Datei und schreibt sie für beide Systeme |
| `android/` | Offline-Oberfläche, Webdienste, Dateiauswahl, Updates und Controller |
| `linux/` | Chromium im App-Modus, lokaler Dienst, Einrichtung und optionale Integration in pi-gen |
| `packaging-tools/` | Gemeinsames ZIP, Überprüfung der Versionen und Debian-Paket |
| `design/ZOCKO.png` | Quadratisches Motiv mit Schriftzug für die Marke |
| `design/mark.svg` und `design/type.svg` | Skalierbare Bestandteile für die Benutzeroberfläche |

## Ändern und bauen

Im Projektordner arbeiten. Die generierten Dateien in `web/` und `android/assets/` werden beim Build ersetzt. Bei einem anderen Signaturschlüssel musst du die bisherige Test-App vor der Installation entfernen. Lokale App-Daten gehen dabei verloren.

```sh
python3 -B build.py
python3 linux/launcher.py --windowed
```

Die Emulatoren werden aus geprüften lokalen Modulen eingebettet. Für einen Neubau aus den Quellen siehe `retro/build_cores.py --rebuild`. Der Android-Build lädt beim ersten Mal die festgelegten Laufzeitdateien und prüft Größe und SHA-256. Die [Anleitung zur 32-Bit-Laufzeit](windows/README.md) beschreibt den Offline-Cache und die Tests.

Optional lädt `make covers` vor `make ui` bzw. `make release` die passenden Bilder für die private Offline-Nutzung in `build/covers/`. Ohne Cache fordert die Browseransicht die Bilder von den jeweiligen Microsoft- und Steam-Servern an, die dabei die IP-Adresse erhalten. Die Android-Startseite sperrt Netzwerkzugriffe und zeigt bei fehlenden Bildern Text. Die Originalbilder und die Rechte daran gehören den jeweiligen Rechteinhabern. Prüfe vor öffentlicher Verteilung die Bildrechte sowie die vollständigen Quellpakete und Lizenzpflichten der Laufzeitkomponenten.

Zusätzlich werden für den ARM64-Build das Android NDK r27d (`ANDROID_NDK_HOME`), zstd und ein Linux-x86-64-Buildrechner benötigt. [Kerne und Offline-Cache](nativecores/README.md) und [Box64-Build](windows64/README.md) nennen geprüfte Paketstände. Der Build lädt die Abhängigkeiten und prüft ihre Prüfsummen. Falls der Libretro-Buildbot die Version gewechselt hat, verwende das zu diesem Stand gehörige Archiv `ZOCKO-Android-Kerne.zip`.

Android benötigt Bash, zip, ein JDK ab 17 mit javac und keytool sowie das Android SDK mit Plattform 35 und Build Tools 35.0.0. ANDROID_HOME muss auf den lokalen SDK-Ordner zeigen. Standardmäßig signiert das Skript mit einem lokalen Entwicklungsschlüssel unter ~/.android/zocko-local. Keine Signaturschlüssel, Passwörter oder Nutzerdaten in ein Auslieferungspaket kopieren.

```sh
bash android/build.sh ./dist/ZOCKO-0.12.6.apk
python3 -B packaging-tools/build_deb.py ./dist/zocko_0.12.6_all.deb
python3 -B packaging-tools/sd_pack.py ./dist
python3 -B packaging-tools/linux_zip.py ./dist
python3 dist/ZOCKO-0.12.6.zip --verify
```

Das DEB-Skript verwendet dpkg-deb. Der ZIP-Build prüft, dass alle drei Ausgaben dieselbe Oberfläche enthalten. Siehe auch [Linux-Anleitung](linux/README.md). Der Zusatz für pi-gen ist experimentell. Für den MANGMI Air X wird hier Android als Basis verwendet. Das Debian-Paket ist kein Installationsweg für das Handheld unter ROCKNIX.

## Prüfen

```sh
make test
make test-java
make test-ui
```

Die Prüfungen benötigen Python, Node.js ab 18, ein JDK und Playwright für Python mit Chromium. Optional legt ZOCKO_CHROMIUM die Browserdatei fest. Die Suite prüft die Linux-HTTP-Anbindung, Spiele, Speicherstände, Bildausgabe, Controller, Netzwerklogik und den Installationsumfang. Android-Aufrufe und externe Programme werden simuliert. Vor einer Gerätefreigabe müssen echte Sitzungen mit Eingaben, Ton, Speichern, Wiedereinstieg und mindestens 30 Minuten Spielzeit geprüft werden. Persönliche Bewertungen sind keine allgemeine Zertifizierung.

## Datenschutz und Grenzen

Kein ZOCKO-Konto, keine Analyse- oder Werbeintegration. Die optionale automatische Updatesuche kontaktiert api.github.com ohne Anmeldung. GitHub erhält dabei die IP-Adresse. Die Android-App fragt den Netzstatus lokal ab. Nur nach Aktivierung von **Android-Spiele** liest ZOCKO die sichtbaren Spiele im eigenen Android-Profil aus. Bei Aufruf eines Dienstes wird dessen Website geladen. Sitzungsdaten und Cookies können in der Webansicht erhalten bleiben. Melde dich auf gemeinsam genutzten Geräten ab. Die Oberfläche speichert Favoriten, Verlauf und Rekord lokal. Die Liste installierter Programme und lokale Steam-Manifestdaten werden nicht hochgeladen. Linux bindet ausschließlich an die Loopback-Adresse. Fremde Dienste haben ihre eigenen Bedingungen. Dienstnamen dienen der Orientierung. ZOCKO ist ein unabhängiges Projekt. Markenrechte wurden nicht geprüft. Eigener Launcher-Code steht unter MIT. Ausnahmen und abweichende Lizenzen für mGBA, TotalSMS, die Libretro-Kerne, Box64, Boxedwine und Wine stehen unter [Lizenzhinweise](LICENSE). Das [Spieleverzeichnis](SPIELE.md) nennt auch die abweichenden Lizenzen für CHIP-8 und PS2SDK. Für die [Emulatoren für NES und Game Boy](retro/vendor/README.md) gelten Apache-2.0 bzw. ISC. Die beiden Schriften werden mit ihren OFL-Texten ausgeliefert.
