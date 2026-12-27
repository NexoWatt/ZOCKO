# ZOCKO OS 0.10.0 · Testabbilder 1

ZOCKO OS startet nach dem Einschalten automatisch in der Spieleauswahl. Die normale Startfolge zeigt das ZOCKO-Logo und den Spielbildschirm. Der Hersteller des Geräts kann vorher einen eigenen Startbildschirm anzeigen. Die Systeme verwenden Alpine Linux 3.25, Xorg, Openbox und Chromium im Vollbild. Es gibt keine Desktop-Leiste, Benutzeranmeldung, Netzfreigaben oder SSH-Einrichtung. Die Firmware im EEPROM oder UEFI bleibt unverändert.

| Gerät | Datei | Start |
|---|---|---|
| Raspberry Pi 5 Modell B | `ZOCKO-OS-0.10.0-RPi5-arm64.img.xz` | microSD, Bildschirm zunächst an HDMI 0 |
| PC mit Intel- oder AMD-Prozessor, x86-64 | `ZOCKO-OS-0.10.0-PC-x86_64.img.zst` | USB-Stick über einmaliges Bootmenü, UEFI oder klassisches BIOS |

Die PC-Version enthält einen unsignierten EFI-Loader. Auf einem Gerät mit erzwungenem Secure Boot ist sie nicht startfähig. Der Build zielt auf UEFI-PCs mit Intel- oder AMD-Grafik. Die Grafikausgabe und Funkchips hängen vom Treiber des Geräts ab. Proprietäre NVIDIA-Treiber sind nicht enthalten. Die kompakte PC-Ausgabe enthält passende Versionen der Intel-WLAN-Firmware und lässt Treiber für Kameras, TV-Karten, FireWire und spezielle Servergeräte aus. Wenn der WLAN-Chip nicht erkannt wird, verwende Ethernet. Für ARM-PCs und andere Pi-Modelle sind diese Abbilder nicht vorgesehen.

## Aufspielen

1. Sichere vorhandene Daten. Verwende eine separate microSD oder einen USB-Stick mit mindestens 8 GB. Das Schreiben ersetzt alle Partitionen auf dem gewählten Medium.
2. Prüfe den Dateinamen und die SHA-256-Prüfsumme der heruntergeladenen Datei. Im [Raspberry Pi Imager](https://www.raspberrypi.com/documentation/computers/imager.html) kannst du unter Betriebssystem ein eigenes Image auswählen. Wähle die passende `.img.xz` oder `.img.zst` direkt aus. Überspringe die Anpassung für Raspberry Pi OS. Falls dein Schreibprogramm das Format nicht erkennt, entpacke die Datei zuerst und schreibe das enthaltene `.img` als Datenträgerabbild.
3. Wähle den Zieldatenträger anhand von Name und Kapazität aus. Gib keine interne Festplatte als Ziel an. Lass den Schreibvorgang überprüfen. Lehne nachträgliche Formatierungsangebote für unbekannte Partitionen ab.
4. Stecke den Datenträger ins ausgeschaltete Gerät. Schließe für den ersten Test möglichst HDMI, Netzwerkkabel und eine USB-Tastatur oder ein USB-Gamepad an. Wähle am PC im einmaligen Startmenü den USB-Stick. Die interne Festplatte wird vom Startskript weder partitioniert noch als Spielelaufwerk eingebunden.
5. Starte zuerst ein mitgeliefertes Offline-Spiel. Über **System → Netzwerk** richtest du ein unterstütztes WLAN mit Passwort ein. **System → Energie** bietet Neustart und Ausschalten mit Bestätigung. Warte vor dem Entfernen des Datenträgers, bis das Gerät ausgeschaltet ist. Anschließend startet der PC wieder vom üblichen Laufwerk.

## Spiele und Bedienung

- Die Oberfläche unterstützt Touch, Maus, Tastatur und Gamepad. In einem externen Spielfenster holt **Super + Z** die Oberfläche nach vorn. Ein unterstützter Controller kann dafür **L1 + R1 + Start** verwenden. **Alt + F4** schließt das Vordergrundfenster. Speichere zuerst deinen Fortschritt.
- Eigene Spiele kopierst du bei ausgeschaltetem Gerät am Computer auf die sichtbare Partition **ZOCKO** unter **ROMs** in den Systemordner, beispielsweise `ROMs/nes`, `ROMs/gb` oder `ROMs/psx`. Verwende nur eigene, vertrauenswürdige Dateien. Die Ordnerliste enthält auch Profile ohne installierten Emulator.
- In beiden Images sind FCEUmm, Nestopia, Gambatte, mGBA, Beetle SNES und Beetle PSX enthalten. Für PlayStation 1 benötigt der Kern passende eigene BIOS-Dateien in `BIOS`. Die PC-Version enthält zusätzlich den N64-Kern Mupen64Plus-Next. PS2, die Android-Windows-Laufzeit, Steam und proprietäre Konsolenclients sind nicht Teil dieser Testabbilder.
- Cloud-Angebote brauchen Internet, ein passendes Konto und einen vom Dienst unterstützten Browser. Die Verfügbarkeit von Streams, Anmeldungen, DRM und den Spielcovern hängt vom jeweiligen Anbieter ab.
- Die Systempartition ist schreibgeschützt. Das Gerät bindet auch die FAT32-Partition mit den ROMs im Betrieb nur lesend ein. Das Profil, Spielstände und WLAN-Daten bleiben auf der separaten ext4-Partition des Startmediums. Behandle den Datenträger wie ein Gerät mit angemeldeten Konten. Es gibt keine Verschlüsselung oder Benutzertrennung für mehrere Spieler.
- Das Abbild belegt 6 GiB. Für Bootdateien und Spiele sind davon 3 GiB vorgesehen, für die Systempartition 864 MiB und für den persönlichen Bereich 2.207 MiB. Zusätzlicher Platz auf größeren Medien bleibt in dieser Ausgabe unzugeordnet. Die Updatefunktion der Android-App gilt hier nicht. Erneutes Schreiben überschreibt auch die Nutzerdaten. Vor einem Wechsel das bisherige Medium sichern oder eine zweite Karte nutzen.

## Entwickler

Als Basis dient der ZOCKO-Launcher 0.10.0. Der Build verändert ausschließlich die Kopie in der Image-Staging-Umgebung. Der Nutzerprozess läuft als UID 1000. Ein eigener Dienst akzeptiert über einen lokalen Unix-Socket Statusabfragen, die Einrichtung einer WLAN-Verbindung und bestätigte Energieaktionen. Die App prüft Sitzung und Herkunft. Die Browser-Sandbox bleibt aktiv.

Für den Build auf Debian 13 x86-64 benötigst du Python 3, GNU tar, curl, GNU make, Bash, xz-utils, zstd, cpio, squashfs-tools, e2fsprogs, dosfstools, mtools, grub-common, grub-efi-amd64-bin, grub-pc-bin und device-tree-compiler. Nutze ein neues, leeres Arbeitsverzeichnis außerhalb des Projekts auf einem Dateisystem mit Unterstützung für Sparse-Dateien. Plane mindestens 20 GB freien Platz ein. Die Skripte nutzen keine Loop-Geräte und benötigen keine Root-Shell.

```sh
export PATH="/usr/sbin:/sbin:$PATH"
bash os/build.sh ../zocko-images
```

Der Paketmanager prüft die signierten Alpine-Indizes und Pakete. Die verwendeten Bootstrap-Dateien sind über SHA-256 festgelegt. Die Pakete des Zweigs v3.25 können sich ändern. Die Datei `Alpine.tsv` auf dem Startmedium nennt die tatsächlich verwendeten Versionen, Lizenzangaben und Revisionen der Paketrezepte. Für einen gleichen Paketstand auch das lokale Paketarchiv mit den zugehörigen Indizes aufbewahren. Die im Test verwendete GRUB-Quelle ist Debian grub2 2.12-9+deb13u4. Die Änderungen an drei BIOS-Statusmeldungen stehen in `pc/brand-bios.py`. Das Startlogo kann mit `os/pc/make-splash.sh design os/pc/splash.png` aus den Projektdateien erzeugt werden. Die Testabbilder sind für den eigenen Hardwaretest bestimmt. Vor einer öffentlichen Binärveröffentlichung sind die zugehörigen Quellarchive und Lizenztexte der eingebauten Pakete bereitzustellen.

```sh
make test
python3 -B os/menu/check.py . --chromium /usr/bin/chromium
DISK_MODE=usb os/pc/capture.py uefi ../zocko-images/ZOCKO-OS-0.10.0-PC-x86_64.img boot-test 20 90 200 300
```

Für den Oberflächentest wird Python Playwright benötigt, für den Boot-Test QEMU mit OVMF und SeaBIOS. Das Skript arbeitet im Snapshot-Modus. Die Pi-Prüfung validiert das Kernel-Format, die drei unterstützten Gerätebäume und deren KMS-Overlays. Der ARM64-Emulationstest einzelner Programme kann den echten Bootvorgang auf dem Pi 5 nicht prüfen.
