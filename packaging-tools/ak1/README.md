# AK1-Installationsmedium für die Beta 0.12.43

Das Offline-Medium für x86-64 enthält das unveränderte, signierte PC-Abbild
aus [v0.12.43](https://github.com/NexoWatt/ZOCKO/releases/tag/v0.12.43).
Die öffentlich signierte Fassung ist erst verfügbar, wenn sowohl die ISO
als auch ihre separate Signatur im Release vorhanden sind. Ältere Dateien
aus dem fünfteiligen Testdownload haben einen anderen Hash.

## Vor dem Schreiben

Prüfe die ISO aus dem Release gegen den bereits vertrauten öffentlichen
[ZOCKO-Schlüssel](../../linux/update-public.pem). Die Signatur betrifft
die gesamte ISO. UEFI Secure Boot muss für den verwendeten Startlader
deaktiviert sein. Vor Änderungen an der Firmware den BitLocker-Schlüssel
sichern. In einem verifizierten ZOCKO-Checkout funktioniert die Prüfung mit

```sh
openssl dgst -sha256 -verify linux/update-public.pem \
  -signature ZOCKO-OS-0.12.43-AK1-Installer.iso.sig \
  ZOCKO-OS-0.12.43-AK1-Installer.iso
```

[Anleitung für Rufus und die Installation](live/ZOCKO.txt). Die Installation
ersetzt **alle Partitionen einschließlich Windows und Wiederherstellung** auf
dem ausgewählten internen Laufwerk. Vorher sichern und die Sicherungsplatte
abziehen. Keine Vorformatierung. Der Installer verlangt eine geeignete
Windows-Partitionierung und zwei Bestätigungen auf der lokalen Konsole.
Diese Beta ist für die Neuinstallation, keine Aktualisierung einer bereits
installierten ZOCKO-Version. Anwendungen und Spiele werden separat installiert.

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
Push des ISO-Plans im Vorbereitungszweig ohne Signaturschlüssel. Nach der
Übernahme in main ermöglicht nur die geschützte Umgebung zocko-release
die Signierung. Vor Freigabe den Quellstand und den SHA-256-Wert aus
[release.json](release.json) mit der lokal getesteten ISO vergleichen.
Der finale Job ergänzt erst die Signatur und dann die ISO. Er ersetzt keine
bestehenden Dateien und prüft beide öffentlichen Downloads erneut. Die
ursprüngliche signierte SHA256SUMS bleibt unverändert.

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

Für den ursprünglichen Lauf 53169845224 gibt es eine [gezielte Wiederaufnahme](../../.github/workflows/ak1-iso-resume.yml).
Sie verwendet ausschließlich die beiden geprüften Artefakte des ersten
Versuchs und prüft erneut die Signatur mit dem öffentlichen Schlüssel.
Nach Ablauf der Artefakte ist ein regulärer Neubau erforderlich.
