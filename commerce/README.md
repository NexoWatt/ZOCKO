# ZOCKO Premium im Stripe-Testbetrieb

Unter **Store → Premium** zeigt ZOCKO OS eine kostenlose Vorschau. Auf einer eingerichteten Testkonsole lässt sich per QR-Code am Smartphone einmalig **19,99 €** über Stripe Checkout mit Karte oder PayPal simulieren. Es gibt kein Abo. Cloud-Abos und Spiele sind davon unabhängig.

Die bisherigen Funktionen einschließlich aller bisherigen [Grafikprofile](../os/menu/GRAPHICS.md), der TV-Oberfläche, Remote Play und Cloud-Zugang bleiben kostenlos. Die Vorschau enthält Beispiele zum Ausprobieren. Sie ändert keine Spielstände und legt keine Spieltagebücher an.

## Das Paket auf der Konsole

| Funktion | So nutzt du sie |
| --- | --- |
| Grafik Pro | Wähle im Store oder im Spielprofil die gewünschte Startauflösung für ein unterstütztes lokales Spiel. Das TV-Bild im eingebauten Spieler lässt sich separat einstellen. |
| Spielstandverlauf | Sichere vor einer schwierigen Stelle einen Stand auf einem von fünf Zusatzplätzen. Beim Wiederherstellen lässt sich der Wechsel rückgängig machen. |
| Spielerprofile | Neben dem gemeinsamen Profil gibt es vier persönliche Startseiten. Wähle auf der Startseite den Profilnamen zum Wechseln. Beende vorher das laufende Spiel. |
| Sofa-Turnier | Zwei bis acht Personen spielen alle einmal gegeneinander. Tragt Sieg oder Unentschieden selbst ein. Die Konsole speichert Spielplan und Tabelle lokal, auch wenn ihr das Spiel wechselt. Ergebnisse lassen sich korrigieren. |
| Designs | Wähle eine von drei Farbwelten. Bewegung ist optional. |
| Schnellstart | Lege drei Leisten mit je drei Plätzen an. Eine davon ersetzt auf Wunsch die automatische Auswahl. |
| Spieltagebuch | Nur nach Zustimmung des jeweiligen Profils. Sieh die letzten beiden Wochen und deine meistgespielten Titel, pausiere oder lösche die Aufzeichnung. Externe Pausen können in den geschätzten Spielzeiten enthalten sein. |

### Grafik und TV-Bild

Wähle **Grafik Pro → Spiel → Full HD, QHD oder 4K UHD** und speichere. Die Vorschau zeigt die tatsächliche Zielgröße für das aktive Display. ZOCKO erhält die Proportionen und fordert maximal 3.840 × 2.160 Pixel an. Starte das Spiel anschließend neu über ZOCKO. Ein Wechsel zu einem Standardprofil hebt die Pro-Auswahl auf. Mit **Pro ausschalten** gilt wieder das vorherige freie Profil.

Das funktioniert mit ausgewählten Steam-Titeln mit bekannten Startparametern, etwa mit Source, Unity und Unreal, sowie mit unterstützten Linux-Spielen und dem virtuellen Wine-Desktop. Für Source, Pingus, Wesnoth und kompatibles DXVK stehen zusätzlich 30, 60 und 120 FPS als Ziel zur Wahl. ZOCKO begrenzt das Ziel auf die erkannte Bildwiederholrate. Die Hardware und das Spiel bestimmen die erreichbare Bildrate. Bei Rucklern zuerst eine kleinere Auflösung probieren. Cloud- und Remote-Streams sowie externe Emulatoren bleiben davon unberührt.

Wähle für den eingebauten Spieler **Grafik Pro → TV-Bild für Retro-Spiele** oder **Pause → Bild**. Im TV-Vollbild, mit Röhrenoptik oder mit LCD-Raster verschwinden die Bildschirmtasten. Spiele mit Controller oder Tastatur. Drücke die linke Schultertaste oder Esc, oder tippe ins Bild. Wähle im Pausemenü wieder **Standard** für Touch-Steuerung. Die Modi vergrößern die Darstellung bei gleicher interner Auflösung. Der separate 16-Tasten-Modus von CHIP-8 bleibt unverändert.

### Gemeinsame und persönliche Daten

Jedes Profil hat eigene Favoriten, einen lokalen Verlauf, sein Design, die TV-Bild-Einstellung, Schnellstarts und ein eigenes optionales Tagebuch. Profile sind frei wechselbar. Sie bieten keine Zugriffssperre. Spiele, Spielstände, lokale Startparameter, externe Konten, Cloud-Daten und das aktuelle Turnier teilen sich alle. Zurücksetzen eines Zusatzprofils löscht nur dessen Einstellungen und Verlauf.

Für den **Spielstandverlauf** im eingebauten Spieler zuerst **Pause → Speichern** wählen und das Spiel vollständig beenden. Im Store oder über das Spielprofil den Titel und dann einen Platz auswählen. Nach dem Wiederherstellen das Spiel starten und **Pause → Laden** wählen. Das funktioniert bei eingebauten NES- und Game-Boy-Titeln mit Speicherfunktion sowie passenden lokal importierten Modulen. Der zuletzt ersetzte Archivplatz und die Sicherung vor der letzten Wiederherstellung bleiben getrennt verfügbar. Die bisherige Funktion **Vorheriger** bleibt bestehen. Alle Kopien liegen auf demselben Gerät. Ein Export auf einen anderen Datenträger schützt zusätzlich vor einem Kartenausfall. Die Lizenzsicherung enthält keine Spielstände.

## Quellcode und Testbeleg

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
