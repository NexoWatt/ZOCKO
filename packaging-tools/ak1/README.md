# PC- und AK1-Installationsmedium R4 für die Beta 0.12.53

Das Offline-Medium für x86-64 enthält das unveränderte, signierte PC-Abbild
aus [v0.12.53](https://github.com/NexoWatt/ZOCKO/releases/tag/v0.12.53).
R4 installiert ZOCKO OS 0.12.53 Beta direkt. Du brauchst weder Windows noch
eine ältere ZOCKO-Version. Auch leere Laufwerke, Linux mit ext4 und bestehende
ZOCKO-Installationen kommen für eine Neuinstallation infrage.

Verwende nur die zusammengehörigen Dateien mit den Endungen `-r4.iso`
und `-r4.iso.sig`. Vergleiche den Dateinamen, die Größe in Byte und den
SHA-256-Wert der ISO mit [release.json](release.json). Frühere Prüfdaten findest du für
[R3](release-r3.json) und [R2](release-r2.json) im Archiv.

## Vor dem Schreiben

Prüfe die ISO aus dem Release gegen den bereits vertrauten öffentlichen
[ZOCKO-Schlüssel](../../linux/update-public.pem). Die Signatur betrifft
die gesamte ISO. UEFI Secure Boot muss für den verwendeten Startlader
deaktiviert sein. Vor Änderungen an der Firmware den BitLocker-Schlüssel
sichern. In einem verifizierten ZOCKO-Checkout funktioniert die Prüfung mit

```sh
openssl dgst -sha256 -verify linux/update-public.pem \
  -signature ZOCKO-OS-0.12.53-PC-AK1-Installer-r4.iso.sig \
  ZOCKO-OS-0.12.53-PC-AK1-Installer-r4.iso
```

## Internes Laufwerk neu einrichten

Desktop-PCs, Notebooks und Mini-PCs wie der AK1 mit Intel- oder AMD-Prozessor
(x86-64) können die ISO über BIOS oder 64-Bit-UEFI starten.
Das installierte System verwendet eine MBR-Partitionstabelle.
Bei UEFI muss die Firmware den Start über `EFI/BOOT/BOOTX64.EFI` auf diesem
Laufwerk unterstützen. Eine 32-Bit-Firmware oder ein ARM-PC benötigen ein
anderes Startabbild. Secure Boot und native 4-KiB-Sektoren sind nicht unterstützt.

Die Erkennung von RAID, Intel VMD und einzelnen eMMC-Controllern ist nicht
gewährleistet. Grafik, WLAN und Bluetooth hängen von den vorhandenen Treibern
ab. Trenne vor der Installation externe Laufwerke und weitere ZOCKO-Startmedien,
damit beim ersten Neustart das gewünschte System startet.

**Alle Partitionen und Daten auf dem ausgewählten Laufwerk gehen verloren.**
Das betrifft auch Wiederherstellungspartitionen, Spiele, Spielstände und
Einstellungen. Für eine Aktualisierung mit Datenerhalt verwende in ZOCKO
**System → Konsole → Softwareupdate**. Zur sicheren Datenlöschung eignet sich die
Neuinstallation nicht. In ungenutzten Bereichen können Daten zurückbleiben.

1. Sichere alle wichtigen Daten extern, prüfe die Sicherung und trenne die
   Sicherungsplatte. Formatiere das Ziellaufwerk vorher nicht.
2. Folge der [Anleitung für Rufus und den Start vom Stick](live/ZOCKO.txt).
   Der Installer bietet interne SATA-, NVMe- und eMMC-Laufwerke mit
   512 Byte logischer Sektorgröße an, die gerade von keinem Systemdienst
   genutzt werden und deren Partitionen nicht eingehängt sind.
   Sie müssen mindestens 17 GiB plus 1 MiB und höchstens 2 TiB groß sein.
   Wir empfehlen mindestens 32 GB.
3. Vergleiche Modell, Größe und die letzten Stellen der Seriennummer.
   Wähle das interne Laufwerk über seine Nummer aus. Bei Unsicherheit
   brichst du mit einer leeren Eingabe ab.
4. Bestätige die geprüfte Sicherung mit `Ja` und der Eingabetaste.
   Der Installer zeigt das gewählte Laufwerk erneut an.
5. Kontrolliere die Angaben. Erst wenn du auch die zweite Frage mit `Ja`
   und der Eingabetaste bestätigst, beginnt die Neuinstallation.
   Bei beiden Fragen akzeptiert der Installer nur `Ja`, `JA`, `ja` oder `jA`.
   Eine leere Eingabe, `Nein` oder jede andere Antwort bricht den Vorgang ab.
6. Lass Strom und USB-Stick angeschlossen. Nach erfolgreicher Installation
   und Prüfung drücke zum Ausschalten `Enter`. Ziehe den Stick erst nach dem
   Ausschalten ab und starte von der internen Platte.

## Reproduzieren und prüfen

Auf einem Linux-x86-64-Rechner mit Docker, Bash, curl und Python ab 3.11 in
einem frischen Checkout mit genügend freiem Platz (ca. 18 GB) ausführen.

```sh
bash packaging-tools/ak1/ci.sh
python3 -IB packaging-tools/ak1/promote.py check
```

Der Container baut ohne Netzwerk und ohne angeschlossene Blockgeräte. Die
Basismedien sind auf feste SHA-256-Werte beschränkt. Der Build übernimmt
Startlader und Kernel von SystemRescue 13.04, passt die Menüs an und lässt
ausgewählte grafische Programme sowie Funk-Firmware im Live-System weg.
Die vollständige Liste steht in [slim.sh](slim.sh). Die Lizenztexte des
Live-Systems bleiben erhalten. [Quellen und Bauanleitung von SystemRescue](https://www.system-rescue.org/manual/Building_SystemRescue_from_Source/).
Die Installation benötigt kein Netzwerk. Die Tests bauen mit normalen
Dateien eine 32-GB-Platte nach, lesen die 17 GiB zurück und prüfen die
Erweiterung der Datenpartition.

## Ergänzung des bestehenden Release

Der [separate Workflow](../../.github/workflows/ak1-iso.yml) baut bei einem
Push des ISO-Plans im Vorbereitungszweig ohne Signaturschlüssel. Vergleiche
die im Lauf ausgegebene Größe und den SHA-256-Wert mit der lokal getesteten
ISO. Übernimm beide Werte erst nach der Prüfung in [release.json](release.json).
Auf `main` prüft der Workflow den Neubau gegen diesen Plan. Nur die
geschützte Umgebung `zocko-release` ermöglicht die Signierung.
Der finale Job ergänzt erst die Signatur und dann die ISO. Er ersetzt keine
bestehenden Dateien und prüft beide öffentlichen Downloads erneut. Die
ursprüngliche signierte SHA256SUMS bleibt unverändert. Stelle die Downloadseite
erst auf R4 um, wenn beide öffentlichen R4-Dateien erfolgreich geprüft sind.

## Abgebrochene Übertragung

Der Upload prüft vor jedem Versuch den Release und seine Dateien. Nach einem
Verbindungsabbruch kontrolliert er, ob GitHub die Datei schon vollständig
übernommen hat. Bei vorübergehenden Fehlern versucht er die Übertragung
bis zu viermal. Eine abweichende oder unvollständige vorhandene Datei führt
zum Abbruch. Es wird nichts überschrieben oder gelöscht.

Im regulären Workflow sind die Dateien für Folgejobs über die IDs der
erfolgreichen Schritte gebunden. Solange diese Artefakte vorliegen, darf
bei einem Übertragungsfehler der Veröffentlichungsjob allein wiederholt
werden. Nur der geschützte Signierjob greift auf den Schlüssel zu.

Der frühere Wiederaufnahmelauf für 53169845224 gehört ausschließlich zur
ersten ISO. Verwende für R4 nur Artefakte des geprüften R4-Baus. Nach Ablauf
der Artefakte ist ein regulärer Neubau erforderlich.
