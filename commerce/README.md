# ZOCKO Premium im Stripe-Testbetrieb

Unter **Store → Premium** zeigt ZOCKO OS eine kostenlose Vorschau. Auf einer eingerichteten Testkonsole lässt sich per QR-Code am Smartphone einmalig **19,99 €** über Stripe Checkout mit Karte oder PayPal simulieren. Es gibt kein Abo. Cloud-Abos und Spiele sind davon unabhängig.

Der signierte Testbeleg schaltet drei Designs mit optionaler Bewegung, drei Schnellstartleisten mit je drei Plätzen und ein freiwilliges lokales Spieltagebuch frei. Das Tagebuch zeigt bis zu 14 Tage und schätzt Spielzeiten inklusive möglicher Pausen. Alle Personen an der Konsole können die Daten sehen. Über das Tagebuch lassen sie sich pausieren und löschen. Die bestehenden Funktionen einschließlich Remote Play und Cloud-Zugang sind ohne Kauf nutzbar.

Die freie Oberfläche und der Testserver stehen im Repository. Eine veränderte Open-Source-Version kann die lokale Abfrage auslassen. Der Beleg bestätigt die Herkunft des Pakets und bietet keinen Kopierschutz.

**Nur für Tests.** Der Dienst akzeptiert ausschließlich Stripe-Testschlüssel und Testsitzungen. Verwende Testdaten. Die drei Muster in [demo-pack.json](demo-pack.json) sind öffentlich. Das spätere Verkaufspaket, Schlüssel und Sitzungsdateien gehören weder ins Repository noch ins Systemabbild. Der Server läuft separat vom Gerät.

## Lokal prüfen

Die Servertests im Projektordner mit Node.js ab 22 unter Linux ausführen. Sie brauchen keine npm-Pakete, Stripe-Zugänge oder externen Netzwerkverbindungen. Für die Oberflächentests werden zusätzlich die reguläre ZOCKO-Buildumgebung mit Python, Playwright und Chromium sowie OpenSSL 3 benötigt.

```sh
node --test commerce/test.mjs
# Zusätzlich die Antwort mit dem OS-Client, Python 3 und OpenSSL 3 prüfen
ZOCKO_TEST_OS=1 node --test commerce/test.mjs
# Alle Store-Tests inklusive Benutzeroberfläche mit Playwright und Chromium
make test-store
```

Der lokale HTTP-Test simuliert die Stripe-API inklusive Karte und PayPal, Prüfung des Artikels, Ausfall und Wiederholung, abgelaufener Sitzung, Erstattung und unzulässigen Eingaben. Der zweite Befehl überprüft auch die echte Ed25519-Signatur mit dem Python-Client. Der Test ersetzt keinen Durchlauf in einer Stripe-Sandbox.

## Sandbox einrichten

1. Im eigenen [Stripe-Testkonto](https://docs.stripe.com/keys) die verfügbare Zahlungsmethode Karte und die Verfügbarkeit von [PayPal über Stripe](https://docs.stripe.com/payments/paypal) prüfen. Stripe nennt Deutschland und EUR als unterstützt. Für die spätere [Aktivierung von PayPal](https://docs.stripe.com/payments/paypal/activate) gelten gesonderte Kontoanforderungen. Der Testserver nutzt ein direktes Händlerkonto und fordert beide Methoden ausdrücklich an. Falls Stripe die Kombination ablehnt, bricht der Server ab. Welche Methoden Stripe anzeigt, hängt auch vom Käufer und seinem Gerät ab.
2. Einen separaten unprivilegierten Benutzer für den Server verwenden. Die folgenden Befehle einmalig als dieser Benutzer im Projektordner ausführen. Als Origin die tatsächliche, über HTTPS erreichbare Domain ohne Pfad und ohne abschließenden Schrägstrich eintragen. Das Beispiel ist ein Platzhalter.
3. Den Stripe-Testschlüssel als einzelne Zeile außerhalb des Projekts in der unten genannten Datei `stripe-test.key` mit Modus `0600` bereitstellen. Einen Secret-Manager oder einen privaten Editor verwenden. Zulässig sind `sk_test_` oder `rk_test_` mit den nötigen Rechten für Checkout und die Abfrage der verknüpften Testobjekte. Den Schlüssel nie in Shell-Befehle, Logs oder Konfigurationsdateien der Konsole eintragen.

```sh
set -eu
umask 077
export ZOCKO_PUBLIC_ORIGIN=https://testshop.example.org
server_dir="$HOME/.zocko-testshop"
export ZOCKO_STATE_DIR="$server_dir/sessions"
export ZOCKO_STRIPE_KEY_FILE="$server_dir/stripe-test.key"
export ZOCKO_SIGNING_KEY_FILE="$server_dir/signing-test.pem"
export ZOCKO_PACK_FILE="$server_dir/themes.json"
install -d -m 700 "$server_dir" "$ZOCKO_STATE_DIR"
test ! -e "$ZOCKO_SIGNING_KEY_FILE"
openssl genpkey -algorithm Ed25519 -out "$ZOCKO_SIGNING_KEY_FILE"
install -m 600 commerce/demo-pack.json "$ZOCKO_PACK_FILE"
node --input-type=module > "$server_dir/zocko-store.json" <<'JS'
import { readFileSync } from 'node:fs';
import { createPublicKey } from 'node:crypto';
const key = createPublicKey(readFileSync(process.env.ZOCKO_SIGNING_KEY_FILE));
console.log(JSON.stringify({ origin: process.env.ZOCKO_PUBLIC_ORIGIN,
  publicKey: key.export({ type: 'spki', format: 'pem' }) }));
JS
```

Nur die erzeugte **öffentliche** Datei `zocko-store.json` in das private Testimage aufnehmen. Nach dem Aufruf von `os/stage.py` und vor dem Erstellen des SquashFS die Datei im Zielbaum als `etc/zocko-store.json` mit Eigentümer root und Modus `0644` installieren. Bei jedem neuen Testimage dieselbe Konfiguration mitliefern. Ein Kopieren in das laufende `/etc` reicht nur bis zum nächsten Neustart. Ohne Konfiguration bleibt der Shop in der Vorschau.

Den privaten Signaturschlüssel auf dem Server geschützt sichern und über Neustarts beibehalten. Die privaten Dateien müssen reguläre Dateien ohne Gruppen- oder Fremdzugriff sein. Beim Neustart die fünf Umgebungsvariablen wieder setzen und den Server starten.

```sh
node commerce/server.mjs
```

Der Dienst lauscht auf `127.0.0.1:8787`. Über `PORT` lässt sich der Port ändern. Nur eine Instanz pro dauerhaftem Sitzungsverzeichnis betreiben. Einen TLS-Reverse-Proxy mit gültigem Zertifikat vor den Dienst setzen. Nur die vier angegebenen Pfade weiterleiten, Anfragen pro IP begrenzen und Caching, Aufzeichnung der Inhalte und ausführliche Zugriffsprotokolle deaktivieren. Den Testzugang auf bekannte Geräte begrenzen. DNS und Zertifikate müssen auch für das Smartphone funktionieren.

## Ablauf und Wiederherstellung

| Endpunkt | Verhalten |
| --- | --- |
| `POST /v1/checkout` | JSON mit `device` als zufälliger Kennung aus 64 kleinen Hexzeichen. Liefert `url` und `session`. Bei Wiederholung wird dieselbe Sitzung zurückgegeben. Nur nach bestätigtem Ablauf kann eine neue entstehen. |
| `POST /v1/claim` | JSON mit `device` und `session`. Fragt die Sitzung bei Stripe ab. Gibt `{"pending":true}`, nach bestätigter Testzahlung `payload` und `signature` oder bei Ablauf HTTP 410 zurück. Eine Statusabfrage legt keinen Kauf an. |
| `GET /return` und `GET /cancel` | Zeigen nur einen Hinweis auf dem Smartphone. Beide Seiten bewirken keine Freischaltung. |

Die Konsole erzeugt den QR-Code lokal. Die API vergleicht den gespeicherten Auftrag, die Bindung an die zufällige Kennung, Artikel, Stückzahl, Testmodus, Preis, Währung und Zahlungsstatus mit der authentifizierten Stripe-Antwort. Die Quittung enthält ausschließlich `sku`, `amount`, `currency`, `device`, `mode` und `pack`. Ed25519 signiert die unveränderten UTF-8-Bytes des JSON. Nutzdaten und Signatur werden separat als Base64url ohne Füllzeichen übertragen.

Im privaten Sitzungsverzeichnis liegt je Kennung eine Datei mit Stripe-Sitzungs-ID und Checkout-URL. Die Dateinamen bestehen aus dem Hash der Kennung. Verzeichnis und Backups vertraulich behandeln. Stripe verarbeitet die Eingaben auf seiner eigenen Seite. Der Server übernimmt keine Kundennamen, Mailadressen, Konten oder Zahlungsdaten in die Quittung.

Nach der Freischaltung auf der Konsole die Datei `ZOCKO-Premium.json` sichern. Nach einer Neuinstallation mit demselben öffentlichen Testschlüssel die Sicherung in `ZOCKO/Downloads` ablegen und die Wiederherstellung im Premium-Menü wählen. Sie funktioniert offline. Die Datei ist übertragbar und daher wie ein Kaufbeleg vertraulich zu behandeln. Solange die ursprüngliche Kennung und Sitzung sowie der Serverzustand vorliegen, lässt sich der Beleg erneut abrufen. Eine Wiederherstellung allein per E-Mail gibt es nicht.

## Grenzen des Tests

Der Dienst liefert nur bei Abfrage durch die Konsole aus. Rückerstattete oder strittige Zahlungen erhalten keinen neuen Beleg. Eine schon exportierte Offline-Quittung lässt sich damit nicht widerrufen. Vor einem echten Vertrieb sind insbesondere die von Stripe empfohlene [Auslieferung per verifiziertem Webhook](https://docs.stripe.com/checkout/fulfillment?ui=full-page), Rückabwicklung, Datenschutz, Aufbewahrung, Steuern, Verbraucherinformationen und die Rechte am privaten Inhalt separat zu klären. Der eingestellte Testpreis löst keine Steuerberechnung aus. Eine Umstellung auf echte Zahlungen über einen Schlüsselwechsel ist gesperrt.

Technische Referenzen sind die [Checkout-Parameter für die festgelegte API-Version](https://docs.stripe.com/api/checkout/sessions/create?api-version=2025-08-27.basil), [Statusabfragen](https://docs.stripe.com/api/checkout/sessions/retrieve) und [idempotente Wiederholungen](https://docs.stripe.com/api/idempotent_requests).
