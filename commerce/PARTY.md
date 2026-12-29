# ZOCKO Internet-Party für eine private Gruppe

Die Internet-Party ist optional. Ohne Gerätekonfiguration bleibt sie aus. LAN-Party und lokales Spielen funktionieren unabhängig davon. Die Gruppe braucht einen eigenen HTTPS-Dienst für den Verbindungsaufbau und einen eigenen TURN-Server für die Übertragung. Der Kassenserver ist daran nicht beteiligt.

## Was die Spieler tun

1. Der Gruppenbetreiber richtet jedes beteiligte Gerät einzeln ein. Der Gastgeber braucht die Gruppenrolle `host` und auf seinem Gerät aktives Premium. Ein registrierter Gast kann auch ohne Premium beitreten.
2. Der Gastgeber öffnet im unterstützten Spiel eine Online-Einladung für einen Platz. Er gibt die zwölf Ziffern nur an den gewünschten Gast weiter.
3. Der Gast wählt den Online-Beitritt, gibt die Ziffern mit dem Controller ein und bestätigt. Beide Geräte müssen denselben Gruppendienst verwenden. Ab Erstellung bleiben höchstens drei Minuten. Ein Code gilt für genau einen Gast.
4. Für drei Gäste nacheinander drei eigene Einladungen erstellen. Die laufende Übertragung bleibt beim Schließen der jeweils abgeschlossenen Vermittlung bestehen. Jedes weitere Gerät benötigt einen zusätzlichen Stream des Gastgebers.

Die Konsole des Gastgebers führt das Spiel aus. Welche Spiele und Plätze ZOCKO unterstützt, bestimmt der Spieler auf der Konsole. Ein Internet-Code überträgt keine Spielinstallation, Cloud-Anmeldung oder Lizenz. Für den eigenen Online-Modus eines gekauften PC-Spiels gelten die Konten und Voraussetzungen des Spiels.

## Architektur und Kosten

Der Vermittlungsdienst in `commerce/party.mjs` läuft als einzelner Node-Prozess auf `127.0.0.1:8795`. Der HTTPS-Proxy leitet nur `POST /v1/party` weiter. Die Konsolen senden die technischen Verbindungsbeschreibungen über HTTPS. Sie dürfen ausschließlich die eingerichtete öffentliche TURN-IPv4-Adresse als Verbindungskandidaten anbieten. Die Vermittlung hält Raum, Einladung und diese Beschreibungen höchstens 180 Sekunden im RAM. Nach dem Abmelden des Gastgebers wird der Raum gelöscht. Bei einem Neustart verfallen alle offenen Einladungen.

Beide Konsolen benutzen WebRTC über den gleichen TURN-Server mit TLS auf TCP-Port 5349. Spielbild, optionaler Spielton und Eingaben laufen über dieses Relay. Bei einem Ausfall gibt es keinen automatischen Wechsel auf eine direkte Internetverbindung. Der Betreiber sieht unter anderem die Verbindungsadressen, technische Sitzungsdaten und das Datenvolumen. Für jeden Gast entstehen zusätzliche Bandbreite und laufende Kosten. Bei beispielhaft 4 Mbit/s pro Stream ergeben sich pro Stunde und Gast rund 1,8 GB je Richtung am Relay zuzüglich Protokollaufwand. Drei solche Gäste benötigen beim Gastgeber rund 12 Mbit/s Upload plus Reserve.

## Bereitschaft des Betreibers

- Für diese Variante einen eigenen Server mit einer direkt zugewiesenen, festen öffentlichen IPv4-Adresse verwenden. Beide Dienste brauchen DNS-Namen und gültige TLS-Zertifikate. Die TURN-Adresse muss mit dem eingerichteten DNS-Ziel und der Adresse in den Gerätekonfigurationen übereinstimmen. Diese Ausführung unterstützt ein einzelnes IPv4-Relay.
- Node.js 24 mit Unterstützung für `import.meta.main`, einen HTTPS-Proxy und coturn bereitstellen. Die Uhren der Konsolen und Server synchronisieren. Keine weiteren npm-Pakete erforderlich.
- Eine eigene Instanz je Vertrauensgruppe verwenden. Der Betreiber vergibt das Gastgeberrecht nur an berechtigte Geräte. Die lokale Premium-Prüfung ergänzt die serverseitige Rollenliste. Der Vermittlungsdienst hat keine Verbindung zu einer Lizenzdatenbank und prüft selbst keine Kaufbelege. Der Zugang ist ein Gerätezugang der Gruppe. Es gibt keine öffentliche Registrierung.

## Schlüssel ohne Ausgabe im Terminal erzeugen

Im folgenden Beispiel zuerst die beiden Domainnamen und die Beispiel-IP ersetzen. Der Adressbereich `203.0.113.0/24` dient der Dokumentation und wird von der Anwendung abgelehnt. In einem leeren privaten Ordner außerhalb des Projekts arbeiten. Die Dateien werden nur neu angelegt. Bei vorhandenen Dateinamen bricht das Beispiel ab.

```sh
umask 077
node --input-type=module <<'JS'
import {randomBytes, createHash} from 'node:crypto'
import {writeFileSync} from 'node:fs'
const origin = 'https://party.example.org'
const turnHost = 'turn.example.org'
const turnIPv4 = '203.0.113.20'
const save = (name,data) => writeFileSync(name,data,{mode:0o600,flag:'wx'})
const secret = randomBytes(32).toString('hex')
const members = {}
for (const name of ['host','gast1','gast2','gast3']) {
  const token = randomBytes(32).toString('hex')
  members[createHash('sha256').update(token).digest('hex')] = name === 'host' ? 'host' : 'guest'
  save(name+'.json',JSON.stringify({origin,turnHost,turnIPv4,token})+'\n')
}
save('party.env',[
  'ZOCKO_PARTY_TURN_HOST='+turnHost,
  'ZOCKO_PARTY_TURN_IPV4='+turnIPv4,
  'ZOCKO_PARTY_TURN_SECRET='+secret,
  "ZOCKO_PARTY_MEMBERS='"+JSON.stringify(members)+"'",
  ''
].join('\n'))
save('coturn-secret.conf','static-auth-secret='+secret+'\n')
JS
```

- **Server** — `party.env` gehört nur dem Dienstkonto. Die Rollenliste enthält SHA-256-Prüfwerte der gerätespezifischen Zugangsschlüssel. Die Datei enthält zusätzlich das TURN-Geheimnis. Die Zeile aus `coturn-secret.conf` einmal in die zugriffsgeschützte coturn-Konfiguration übernehmen.
- **Konsole** — Pro Gerät genau die zugehörige JSON-Datei als `/etc/zocko-party.json` bereitstellen. Eigentümer ist root. Nur die dedizierte Gruppe des Kiosk-Benutzers mit UID 1000 erhält Leserechte, Dateimodus 0640. Echte Datei verwenden, keine Links. Dauerhafte Bereitstellung bei Image- oder Slotwechseln separat sicherstellen. Keine Schlüssel in gemeinsam verteilte Images einbauen. Wer den Geräteschlüssel ausliest, kann die Berechtigungen dieses Geräts nutzen.
- Die Dateien über geschützte Admin-Wege verteilen. Keine Schlüssel, Einladungen, TURN-Zugänge oder Sitzungsbeschreibungen in Git, öffentliche Downloads, Telemetrie oder Protokolle übernehmen. Lokale Erzeugungskopien nach der Verteilung schützen oder entfernen.

## Node und HTTPS

Den Dienst mit eigenem, unprivilegiertem Betriebssystemkonto aus dem Projektverzeichnis starten. Beispiel für eine bereits geschützte Umgebung mit der Serverdatei unter `/etc/zocko-party/party.env` und Node.js 24.12 oder neuer.

```sh
node --env-file=/etc/zocko-party/party.env commerce/party.mjs
```

Den Prozess per Dienstverwaltung beaufsichtigen. Ein einzelner Prozess hält den Zustand aller offenen Kopplungen der Gruppe. Keine Verteilung auf mehrere unabhängige Prozesse. Der Port 8795 bleibt an der Loopback-Schnittstelle. Nur den DNS-Namen für HTTPS auf TCP 443 öffentlich erreichbar machen. Einen Zugriffsschutz gegen übermäßige Verbindungsversuche vorsehen. Keine Request-Bodies, Authorization-Header oder Einladungen protokollieren.

Ein Beispiel für einen vorhandenen, TLS-gesicherten nginx-Serverblock des Gruppendienstes folgt. Die Anwendung akzeptiert ausschließlich POST mit `application/json` und höchstens 24 KiB. Der Proxy muss die Inhaltslänge und den Autorisierungsheader erhalten.

```nginx
location = /v1/party {
    access_log off;
    client_max_body_size 24k;
    client_body_buffer_size 24k;
    client_body_timeout 8s;
    proxy_http_version 1.1;
    proxy_pass http://127.0.0.1:8795;
    proxy_read_timeout 8s;
    proxy_buffering off;
}
location / { return 404; }
```

## TURN einrichten

Eine dedizierte coturn-Instanz mit [TURN-REST-Authentifizierung](https://github.com/coturn/coturn/blob/master/README.turnserver) verwenden. Die [coturn-Beispielkonfiguration](https://github.com/coturn/coturn/blob/master/examples/etc/turnserver.conf) erläutert die Optionen. Die folgenden Werte sind ein Ausgangspunkt für einen isolierten Test. IP, Domain und Zertifikatspfade ersetzen. Die zuvor generierte Geheimniszeile vor dem Start einfügen.

```ini
realm=turn.example.org
listening-ip=203.0.113.20
relay-ip=203.0.113.20
tls-listening-port=5349
cert=/etc/coturn/fullchain.pem
pkey=/etc/coturn/privkey.pem
use-auth-secret
# Hier die erzeugte static-auth-secret-Zeile einsetzen
fingerprint
no-tcp
no-udp
no-dtls
no-tcp-relay
no-cli
no-multicast-peers
min-port=49152
max-port=65535
denied-peer-ip=0.0.0.0-255.255.255.255
allowed-peer-ip=203.0.113.20
user-quota=4
total-quota=32
max-bps=2000000
bps-capacity=32000000
```

Der TLS-Zugang zum TURN-Server läuft über TCP. Die internen Relay-Ziele verwenden UDP. Deshalb den UDP-Relaybetrieb eingeschaltet lassen. Den externen Zugriff auf coturn auf TLS-Port 5349 beschränken. Die öffentliche Relay-IP muss auf demselben Server als Ziel des UDP-Verkehrs erreichbar sein. Per Firewall nur Verkehr zwischen den eigenen Relay-Ports dieser IPv4-Adresse zulassen. Beliebige Ziele, private Netze und IPv6 als Weiterleitungsziele sperren. Keine anonymen TURN-Zugänge oder zusätzlichen allgemeinen Weiterleitungsregeln aktivieren. Vor Freigabe prüfen, dass ein registriertes Gerät ausschließlich die vorgesehenen Relay-Ziele erreichen kann.

coturn und Proxy ohne Debug-Ausgabe und ohne Speicherung von Zugangsdaten betreiben. Der Dienst erstellt je Kopplungsseite einen eigenen kurzlebigen TURN-Zugang für zwei Stunden ab Ausgabe. Damit gibt es keine Garantie auf genau zwei Stunden Spielzeit. Bereits bestehende Reservierungen folgen den Erneuerungsregeln des Relay-Servers. Für späteres Weiterspielen neu koppeln.

## Grenzen und Prüfung

Die Gruppe umfasst 2 bis 256 Geräte mit mindestens einem Gastgeber. Pro Gerät gelten höchstens vier offene Kopplungen, zehn Vorbereitungsversuche je Minute, zwölf ausgestellte Relay-Zugänge in zwei Stunden und 240 API-Anfragen pro Minute. Insgesamt sind 64 Räume gleichzeitig möglich. Die Quoten zählen pro Prozess im Arbeitsspeicher. Die TURN-Begrenzungen für Reservierungen und Datenmenge gelten zusätzlich.

Bei Verlust eines Geräts dessen Eintrag aus der Rollenliste entfernen und den Vermittlungsdienst neu starten. Die übrigen Geräte behalten ihre Schlüssel. Bereits ausgestellte TURN-Zugänge können bis zum Ablauf weiterarbeiten. Bei Verlust des TURN-Geheimnisses das Geheimnis auf beiden Serverdiensten wechseln und offene Relay-Sitzungen separat beenden.

```sh
node --test commerce/party.test.mjs
python3 -B os/menu/test_premium_online.py
```

Die automatisierten Tests verwenden lokale HTTP-Anfragen und simulierte HTTPS- und TURN-Daten. Vor einer tatsächlichen Freischaltung zwei getrennte Internetanschlüsse, Zertifikate, DNS, das gewählte Relay, Verbindungsabbruch und Wiederanmeldung prüfen. Danach mit drei Gästen Bild, Ton, Controller und verfügbare Uploadrate testen.
