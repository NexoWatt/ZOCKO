# ZOCKO OS 0.11.2 · Testabbilder mit A/B-Updates

Beim ersten Start öffnet ZOCKO OS die Einrichtung der Eingabegeräte. Ab dem zweiten Start erscheint direkt die Spieleauswahl. Die normale Startfolge zeigt das ZOCKO-Logo und den Spielbildschirm. Der Hersteller des Geräts kann vorher einen eigenen Startbildschirm anzeigen. Die Systeme verwenden Alpine Linux 3.25, Xorg, Openbox und Chromium im Vollbild. Es gibt keine Desktop-Leiste, Benutzeranmeldung, Netzfreigaben oder SSH-Einrichtung. Die Firmware im EEPROM oder UEFI bleibt unverändert.

| Gerät | Datei | Start |
|---|---|---|
| Raspberry Pi 5 Modell B | `ZOCKO-OS-0.11.2-RPi5-arm64.img.xz` | microSD, Bildschirm zunächst an HDMI 0 |
| PC mit Intel- oder AMD-Prozessor, x86-64 | `ZOCKO-OS-0.11.2-PC-x86_64.img.zst` | USB-Stick über einmaliges Bootmenü, UEFI oder klassisches BIOS |

Die PC-Version enthält einen unsignierten EFI-Loader. Auf einem Gerät mit erzwungenem Secure Boot ist sie nicht startfähig. Der Build zielt auf UEFI-PCs mit Intel- oder AMD-Grafik. Die Grafikausgabe und Funkchips hängen vom Treiber des Geräts ab. Proprietäre NVIDIA-Treiber sind nicht enthalten. Die kompakte PC-Ausgabe enthält passende Versionen der Intel-WLAN-Firmware und lässt Treiber für Kameras, TV-Karten, FireWire und spezielle Servergeräte aus. Wenn der WLAN-Chip nicht erkannt wird, verwende Ethernet. Für ARM-PCs und andere Pi-Modelle sind diese Abbilder nicht vorgesehen.

## Aufspielen

1. Sichere vorhandene Daten. Verwende eine separate microSD oder einen USB-Stick mit mindestens 8 GB. Das Schreiben ersetzt alle Partitionen auf dem gewählten Medium.
2. Prüfe den Dateinamen und die SHA-256-Prüfsumme der heruntergeladenen Datei. Im [Raspberry Pi Imager](https://www.raspberrypi.com/documentation/computers/imager.html) kannst du unter Betriebssystem ein eigenes Image auswählen. Wähle die passende `.img.xz` oder `.img.zst` direkt aus. Überspringe die Anpassung für Raspberry Pi OS. Falls dein Schreibprogramm das Format nicht erkennt, entpacke die Datei zuerst und schreibe das enthaltene `.img` als Datenträgerabbild.
3. Wähle den Zieldatenträger anhand von Name und Kapazität aus. Gib keine interne Festplatte als Ziel an. Lass den Schreibvorgang überprüfen. Lehne nachträgliche Formatierungsangebote für unbekannte Partitionen ab.
4. Stecke den Datenträger ins ausgeschaltete Gerät. Schließe für den ersten Test möglichst HDMI, Netzwerkkabel und eine USB-Tastatur oder ein USB-Gamepad an. Wähle am PC im einmaligen Startmenü den USB-Stick. Die interne Festplatte wird vom Startskript weder partitioniert noch als Spielelaufwerk eingebunden.
5. Richte deinen Controller ein oder wähle **Weiter zu ZOCKO**. Starte zuerst ein mitgeliefertes Offline-Spiel. Über **System → Netzwerk** richtest du ein unterstütztes WLAN mit Passwort ein. **System → Energie** bietet Neustart und Ausschalten mit Bestätigung. Warte vor dem Entfernen des Datenträgers, bis das Gerät ausgeschaltet ist. Anschließend startet der PC wieder vom üblichen Laufwerk.

## Controller und Bluetooth

Für die erste Auswahl brauchst du eine Eingabe am Gerät. Schließe eine USB-Maus, eine Tastatur oder ein kabelgebundenes Gamepad an oder nutze einen erkannten Touchscreen. Der Assistent erscheint einmal pro Profil. Unter **System → Controller & Bluetooth** kannst du ihn jederzeit erneut öffnen. Die Auswahl funktioniert mit Pfeiltasten und Enter, mit dem Steuerkreuz und A oder per Klick und Berührung. B oder Esc überspringt die Einrichtung.

| Gerät | Schritt im Assistenten |
|---|---|
| USB-Gamepad, Maus oder Tastatur | Direkt anschließen und eine Taste drücken oder die Maus bewegen. Ein reines Ladekabel überträgt keine Eingaben. |
| Unterstützte Sixaxis-, DualShock-3- und DualShock-4-Modelle | **USB-Kopplung starten** wählen. Über ein USB-Datenkabel verbinden, bei Bedarf erneut anstecken und die Anfrage für den eigenen Controller bestätigen. Nach der Erfolgsmeldung das Kabel abziehen und PS drücken. Dies kann die bisherige Konsolenzuordnung ersetzen. |
| DualSense | USB abziehen, am ausgeschalteten Controller Create und PS halten, bis die Lichtleiste blinkt. **Geräte suchen** wählen, Controller auswählen und **Koppeln** bestätigen. |
| Xbox mit Bluetooth | Controller einschalten, Kopplungstaste halten, bis das Logo schnell blinkt, dann suchen und koppeln. Manche Xbox-Controller haben keinen Bluetooth-Modus. |
| Bluetooth-Tastatur oder -Maus, weitere Gamepads | In den Kopplungsmodus versetzen, suchen und das Gerät auswählen. Angezeigte Codes vergleichen. Bei der Aufforderung zur Eingabe an der neuen Tastatur die Ziffern einschließlich führender Nullen und Enter tippen. |

Bluetooth wird beim Start aktiviert. Die Suche läuft 30 Sekunden, die separate USB-Kopplung 60 Sekunden. ZOCKO sendet keine Tastatureingaben an einen Server. Nur bestätigte Geräte erhalten eine dauerhafte Zuordnung in der privaten Bluetooth-Ablage auf dem Startmedium. Das System behält sie bei A/B-Updates. Bei einem neuen Image oder anderen Bluetooth-Adapter muss man gegebenenfalls neu koppeln.

**Nach einem Neustart** schaltest du den gekoppelten Controller mit seiner normalen Starttaste ein. Manche Geräte verbinden sich selbst, bei anderen stößt ZOCKO die Verbindung beim Start an. Falls das fehlschlägt, wähle das Gerät im Assistenten und dann **Verbinden**. Halte zum Trennen oder Entfernen eines Controllers eine zweite Eingabemöglichkeit bereit.

**Zurück ins Menü** holt dich ein kurzer Druck auf die unterstützte Guide-, PS- oder Home-Taste. Alternativ nutze L1 + R1 + Start oder Super + Z. Das Spiel kann im Hintergrund weiterlaufen. Ein vollständig ausgeschalteter Pi 5 empfängt keine Bluetooth-Tastendrücke. Schalte ihn über die Einschalttaste oder die Stromversorgung ein. Am PC hängen Start und Aufwecken von der Gerätefirmware ab.

### Erster Test am Raspberry Pi 5

1. Starte mit HDMI 0, USB-Tastatur oder USB-Gamepad und ohne zusätzliche USB-Funkadapter. Prüfe, ob die Eingabe im Assistenten angezeigt wird. Bei fehlendem Funkadapter bleibt die USB-Bedienung verfügbar.
2. Kopple das Gamepad. Teste nach dem Abziehen des Kabels Pfeile, A und B, ein Offline-Spiel, Ton und die Rückkehr zum Menü. Prüfe Maus und Tastatur auch bei verbundenem Gamepad.
3. Wähle **System → Energie → Neu starten**. Schalte das Gamepad wieder ein. Prüfe, dass es ohne erneute Kopplung funktioniert und die Spieleauswahl erscheint.
4. Prüfe danach WLAN oder LAN, **System → Softwareupdate** und die gewünschte Remote-Verbindung. Für ein erstes Streaming-Ergebnis empfiehlt sich ein LAN-Kabel. Bei einem Fehler notiere Modell, Controller, Verbindung, betroffene Aktion und die angezeigte Meldung.

## Spiele und Bedienung

- Die Oberfläche unterstützt Touch, Maus, Tastatur und Gamepad. In einem externen Spielfenster holt **Super + Z** die Oberfläche nach vorn. Ein unterstützter Controller kann dafür **L1 + R1 + Start** verwenden. **Alt + F4** schließt das Vordergrundfenster. Speichere zuerst deinen Fortschritt.
- Websites, Shops und Cloud-Dienste starten in normalen maximierten Browserfenstern. **Zurück zu ZOCKO** in der Leiste darüber holt das Menü nach vorn. Der Zurück-Pfeil im Browser führt innerhalb der Website zurück. **Alt + Tab** zeigt wieder das offene Fenster. ZOCKO OS beendet den Vollbildmodus dieser externen Browserfenster automatisch, damit die Rückkehrtaste erreichbar bleibt. Native Spiele und die Spieleauswahl behalten ihr Vollbild.
- Eigene Spiele kopierst du bei ausgeschaltetem Gerät am Computer auf die sichtbare Partition **ZOCKO** unter **ROMs** in den Systemordner, beispielsweise `ROMs/nes`, `ROMs/gb` oder `ROMs/psx`. Verwende nur eigene, vertrauenswürdige Dateien. Die Ordnerliste enthält auch Profile ohne installierten Emulator.
- Unter **Apps → Webbrowser** öffnet sich Chromium mit eigener Adressleiste. Für Downloads fragt der Speicherdialog nach dem Ziel. Wähle **Persönlicher Ordner → ZOCKO → ROMs → System**, etwa `/home/zocko/ZOCKO/ROMs/snes/` für Super Nintendo. Die Systemordner entstehen beim ersten Browserstart. Für andere Dateien steht der Ordner `Downloads` zur Verfügung. Bediene den Dialog per Maus, Tastatur oder Touch.
- Warte, bis der Download abgeschlossen ist. Wechsle mit **Super + Z** zurück und wähle **Retro → Neu laden**. ZOCKO durchsucht die Systemordner im persönlichen Bereich und auf der FAT32-Partition. Du startest das Spiel selbst. Unvollständige Downloads, unbekannte Dateiformate und Dateien direkt im Ordner `Downloads` erscheinen nicht als Spiele.
- Der persönliche Ordner liegt auf der beschreibbaren vierten Partition **ZOCKODATA** der Startkarte oder des Startlaufwerks. Spiele, Speicherstände und Updates teilen sich diesen Platz. Die erste Partition `/media/zocko` bleibt beim Herunterladen schreibgeschützt. Im Speicherdialog kannst du auch andere bereits eingebundene, beschreibbare Ordner auswählen. ZOCKO OS bindet zusätzliche USB-Laufwerke oder SD-Karten nicht automatisch ein und durchsucht keine beliebigen Downloadziele.
- Beide Images enthalten 31 RetroArch-Kerne für NES, Famicom Disk System, SNES, Game Boy/Color/Advance, Nintendo DS, Virtual Boy, Pokémon Mini, PS1, Atari 2600/7800/ST, Lynx, Jaguar, Neo Geo Pocket/Color, WonderSwan/Color, Vectrex, Odyssey² und Channel F. Unter **Retro → Systeme** kannst du bei mehreren Kernen den Standard ändern. Nur das PC-Abbild enthält zusätzlich den N64-Kern Mupen64Plus-Next.
- **Dolphin** öffnet GameCube- und Wii-Abbilder. **PPSSPP** öffnet PSP-Spiele. **Mednafen** startet Mega Drive, Master System, Game Gear, Saturn, PC Engine, PC Engine CD und PC-FX. Zur Konfiguration öffnet ZOCKO dafür Mednaffe. Für CD-Spiele in Mednafen verwende CUE-Dateien mit den zugehörigen Tracks im selben Ordner. CHD wird dort nicht unterstützt.
- Kopiere bei Bedarf deine eigenen BIOS-Dateien in `BIOS/`, etwa für PlayStation 1, Saturn oder PC Engine CD. Die Spieledateien, Controllerbelegung, Grafiktreiber und Geräteleistung bestimmen, ob ein Spiel läuft. Besonders auf dem Pi 5 müssen Dolphin und die anspruchsvolleren Kerne noch im Spielbetrieb geprüft werden.
- Auf dem PC gibt es zusätzlich die [Einrichtung für Steam und Proton](steam/README.md). Steam wird nach deiner Zustimmung von Flathub bezogen. Proton lädt über Steam. PS2, die Android-Windows-Laufzeit und proprietäre Konsolenclients sind nicht Teil dieser Testabbilder.
- Cloud-Angebote brauchen Internet, ein passendes Konto und einen vom Dienst unterstützten Browser. Die Verfügbarkeit von Streams, Anmeldungen, DRM und den Spielcovern hängt vom jeweiligen Anbieter ab.
- Die Systempartition ist schreibgeschützt. Das Gerät bindet die FAT32-Partition mit den ROMs im Betrieb lesend ein und öffnet sie zum Schreiben der Startdateien eines Updates kurzzeitig für den Systemdienst. Das Profil, Spielstände und WLAN-Daten bleiben auf der separaten ext4-Partition des Startmediums. Behandle den Datenträger wie ein Gerät mit angemeldeten Konten. Es gibt keine Verschlüsselung oder Benutzertrennung für mehrere Spieler.
- Das Abbild belegt 7 GiB. Für Bootdateien und Spiele sind 3 GiB vorgesehen, für beide Systempartitionen je 1 GiB und für den persönlichen Bereich zunächst 2.047 MiB. **System → Speicherplatz → Speicher erweitern** vergrößert nach Bestätigung nur die letzte Partition auf dem ZOCKO-Startmedium. Nutze dafür einen ausschließlich für ZOCKO vorgesehenen Datenträger mit 512 Byte logischer Sektorgröße und ohne weitere Daten am Ende. Maximal werden knapp 2 TiB adressiert. Für Steam empfehlen wir eine externe SSD ab 128 GB.

## Remote Play

Auf PC und Raspberry Pi 5 sind **Moonlight Qt** und **Chiaki** bereits installiert. Unter **Remote** öffnet ZOCKO den jeweiligen Client. Zur ersten Kopplung sollten beide Geräte im selben Heimnetz sein.

- **PC über Moonlight** · Richte Sunshine auf dem Spiele-PC ein. Wähle den Rechner in Moonlight oder trage seine lokale Adresse ein. Bestätige die angezeigte PIN auf dem PC. Danach kannst du die von Sunshine freigegebenen Programme starten.
- **PS4 oder PS5 über Chiaki** · Aktiviere Remote Play auf der eigenen Konsole. Wähle in den Remote-Play-Einstellungen der PS4 „Gerät hinzufügen“ beziehungsweise auf der PS5 „Gerät verknüpfen“. Registriere die Konsole in Chiaki mit der angezeigten PIN und deiner PSN-Konto-ID. Die Konto-ID ist bei neueren Konsolen eine Kennung im Base64-Format und unterscheidet sich vom sichtbaren Spielernamen. Die Ermittlung der Kennung gehört nicht zur ZOCKO-Anmeldung. Die mitgelieferte unabhängige Chiaki-Version kann bei neueren Firmwareständen eingeschränkt sein.
- **Xbox** · Die vorhandene Browserfunktion benötigt eine geeignete eigene Konsole mit aktivierten Remotefunktionen, ein Konto und einen unterstützten Browser. Für **Steam Remote Play** auf x86-64 richte zuerst Steam ein.

Die Clients speichern ihre Kopplungen und Einstellungen im persönlichen Bereich auf dem Startmedium. Diese Daten bleiben bei einem regulären Systemupdate erhalten. Vor der Weitergabe des Geräts musst du die Konten und Kopplungen entfernen. Bei Problemen mit dem Controller teste zuerst einen USB-Anschluss. Als Ausgangspunkt für den Pi 5 eignen sich 720p und H.264. Auf dem PC enthält das Abbild zusätzliche VA-API-Treiber für Intel- und AMD-Grafik. Die nutzbare Beschleunigung hängt von Hardware, Treiber und Client ab.

Mit **Super + Z** oder **L1 + R1 + Start** bringst du ZOCKO wieder nach vorn. Die Clients können im Hintergrund weiterlaufen. Beende die Übertragung im jeweiligen Client. Die tatsächliche Kopplung, Ton, Controller und Bildrate sind am Zielgerät zu prüfen.

## Softwareupdate

**Wechsel von 0.10.0** · Das alte Format besitzt nur eine Systempartition. Sichere das alte Medium vollständig und verwende für 0.11.2 eine neue Karte oder SSD. Beim Neuschreiben gehen alle Daten auf dem gewählten Ziel verloren. Es gibt keine automatische Migration von Spielständen, Profilen oder WLAN.

1. Wähle **System → Softwareupdate**. Die automatische Suche prüft beim Start und ungefähr alle sechs Stunden, solange die Oberfläche aktiv ist. Du kannst sie abschalten oder **Jetzt prüfen** wählen. Stabil berücksichtigt reguläre Versionen, Beta auch Vorabversionen. Die öffentliche GitHub-API erhält die IP-Adresse. Ohne Netz kannst du lokal weiterspielen.
2. Installiere nur bei stabiler Stromversorgung. ZOCKO lädt ein passendes, neueres OTA-Archiv und die Signatur. Es prüft die Signatur gegen den eingebauten Veröffentlichungsschlüssel, Zielarchitektur, Version, Größen und Layout. Der Systemdienst schreibt nur in den inaktiven Systembereich und das zugehörige Startverzeichnis. Für den Download brauchst du die Paketgröße plus mindestens 128 MiB im persönlichen Bereich und Platz für die neuen Startdateien auf der FAT-Partition.
3. Beende alle Spiele und wähle **Neustart zum Testen**. Die PC-Ausgabe verwendet einen einmaligen GRUB-Eintrag, die Pi-Ausgabe die [tryboot-Funktion](https://www.raspberrypi.com/documentation/computers/raspberry-pi.html#tryboot) des Bootloaders. Nach dem Laden der Spieleauswahl wird die neue Auswahl dauerhaft übernommen. Die Nutzerdaten bleiben auf Partition 4. Das ist keine Datensicherung.
4. Bleibt die Bestätigung aus, gilt beim nächsten Start wieder das alte System. Der Startdienst fordert bei einem erkannten Teststart nach vier Minuten ohne Bestätigung einen Neustart an. Bei einem früheren Hänger kann ein Aus- und Einschalten nötig sein. Bei Schäden an gemeinsam genutzten Bootdateien, der Partitionstabelle oder am Medium hilft nur eine separate Sicherung. Kein Schutz vor lokal ausgetauschten Startdateien.
5. Updates enthalten System, Kernel, passende Treiber, ZOCKO und die im Abbild enthaltenen Emulatoren. EEPROM, UEFI, GRUB selbst, Benutzerdateien und separat geladene Inhalte sind ausgenommen. Unter **Steam und Proton** kannst du das Steam-Paket aktualisieren. Proton und Spiele verwaltet der Client.

Dateien mit `.ota.zip` und `.sig` sind für den Updater. Für den ersten Start brauchst du das jeweilige `.img.xz` oder `.img.zst`. Für 0.11.2 sind die Hardwaretests auf Pi 5 und Steam Deck einschließlich realer Bluetooth-Kopplung und Streaming sowie ein echter Versionswechsel mit Serverkontakt noch offen. Die Tests im Projekt simulieren auch einen gescheiterten Teststart.

## Entwickler

Als Basis dient der ZOCKO-Launcher 0.11.2. Der Build verändert ausschließlich die Kopie in der Image-Staging-Umgebung. Der Nutzerprozess läuft als UID 1000. Ein eigener Dienst akzeptiert über einen lokalen Unix-Socket Statusabfragen, die Einrichtung einer WLAN-Verbindung, bestätigte Speicher- und Updateaktionen und bestätigte Energieaktionen. Die App prüft Sitzung und Herkunft. Die Browser-Sandbox bleibt aktiv.

Für den Build auf Debian 13 x86-64 benötigst du Python 3, GNU tar, curl, GNU make, Bash, xz-utils, zstd, cpio, squashfs-tools, e2fsprogs, dosfstools, mtools, grub-common, grub-efi-amd64-bin, grub-pc-bin und device-tree-compiler. Nutze ein neues, leeres Arbeitsverzeichnis außerhalb des Projekts auf einem Dateisystem mit Unterstützung für Sparse-Dateien. Plane mindestens 20 GB freien Platz ein. Die Skripte nutzen keine Loop-Geräte und benötigen keine Root-Shell.

```sh
export PATH="/usr/sbin:/sbin:$PATH"
bash os/build.sh ../zocko-images
```

Der Paketmanager prüft die signierten Alpine-Indizes und Pakete. Die verwendeten Bootstrap-Dateien sind über SHA-256 festgelegt. Die Pakete des Zweigs v3.25 können sich ändern. Die Datei `Alpine.tsv` auf dem Startmedium nennt die tatsächlich verwendeten Versionen, Lizenzangaben und Revisionen der Paketrezepte. Für einen gleichen Paketstand auch das lokale Paketarchiv mit den zugehörigen Indizes aufbewahren. Die im Test verwendete GRUB-Quelle ist Debian grub2 2.12-9+deb13u4. Die Änderungen an drei BIOS-Statusmeldungen stehen in `pc/brand-bios.py`. Das Startlogo kann mit `os/pc/make-splash.sh design os/pc/splash.png` aus den Projektdateien erzeugt werden. Die Testabbilder sind für den eigenen Hardwaretest bestimmt. Das Paket ZOCKO-OS-Quellen.zip enthält Lizenzhinweise, Paketrezepte, Patches und einen Downloader für die externen Quellen mit Prüfsummen.

```sh
make test
python3 -B os/menu/check.py . --chromium /usr/bin/chromium
python3 -B os/menu/check_bluetooth.py . --chromium /usr/bin/chromium
DISK_MODE=usb os/pc/capture.py uefi ../zocko-images/ZOCKO-OS-0.11.2-PC-x86_64.img boot-test 20 90 200 300
```

Für den Oberflächentest wird Python Playwright benötigt, für den Boot-Test QEMU mit OVMF und SeaBIOS. Das Skript arbeitet im Snapshot-Modus. Die Pi-Prüfung validiert das Kernel-Format, die drei unterstützten Gerätebäume und deren KMS-Overlays. Der ARM64-Emulationstest einzelner Programme kann den echten Bootvorgang auf dem Pi 5 nicht prüfen.
