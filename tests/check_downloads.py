"""Public download page. Simulated GitHub responses, no downloads or credentials."""
import json
import os
import re
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from retro.center_games import games

URL = (ROOT / 'docs/index.html').as_uri()
API = 'https://api.github.com/repos/NexoWatt/ZOCKO/releases'
REPO = 'https://github.com/NexoWatt/ZOCKO/releases'
CORS = {'Access-Control-Allow-Origin': '*'}
AK1 = json.loads((ROOT / 'packaging-tools/ak1/release.json').read_text())
assert AK1['tag'] == 'v0.12.53' and AK1['file'] == 'ZOCKO-OS-0.12.53-PC-AK1-Installer-r4.iso'
assert isinstance(AK1['bytes'], int) and AK1['bytes'] > 0, 'PC/AK1 R4 size not approved'
assert re.fullmatch(r'[0-9a-f]{64}', AK1['sha256'] or ''), 'PC/AK1 R4 SHA-256 not approved'
AK1_SIZE = f"{(AK1['bytes'] + 500_000) // 1_000_000:,} MB".replace(',', '.')
FALLBACK_SIZES = ['1.073 MB', AK1_SIZE, '981 MB', '986 MB', '262 MB', '806 kB', '1,1 MB', '999 MB', '384 B', '1.073 MB', '384 B']


def release(version, beta=False):
    base = f'ZOCKO-OS-{version}-'
    files = [f'zocko_{version}_all.deb', f'ZOCKO-{version}.zip',
             f'ZOCKO-SD-{version}.zip', 'SHA256SUMS']
    for platform, extension in [('PC-x86_64', 'zst'), ('RPi5-arm64', 'xz')]:
        files.extend([base + platform + '.img.' + extension, base + platform + '.ota.zip'])
    if tuple(map(int,version.split('.'))) >= (0,12,1):
        files.append(base + 'RPi5-arm64-ROMs-40GiB.img.xz')
    files += [file + '.sig' for file in files]
    files += ['ZOCKO-Android-Kerne.zip', 'ZOCKO-Android-Quellen.zip',
              'ZOCKO-OS-Quellen.zip', f'ZOCKO-{version}.apk']
    assets = [dict(name=name, state='uploaded', size=384 if name.endswith('.sig') else 260014286,
                   browser_download_url=f'{REPO}/download/v{version}/{name}') for name in files]
    return dict(tag_name='v'+version, prerelease=beta, draft=False, assets=assets)


def check(page, version, beta, *, fallback=False):
    if fallback:
        assert page.locator(".downloads a small").all_text_contents() == FALLBACK_SIZES
    assert page.inner_text('#channel') == ('Beta' if beta else 'Stabil')
    assert page.inner_text('#version') == version
    assert page.get_attribute('#notes', 'href') == f'{REPO}/tag/v{version}'
    assert page.text_content('#command') == f'python3 ZOCKO-{version}.zip'
    assert page.locator('article').count() == 3
    buttons = page.locator('[data-asset]')
    assert buttons.count() == 5
    # The installer has its own release cycle, independent of OS updates.
    iso = f"{REPO}/download/{AK1['tag']}/{AK1['file']}"
    assert page.is_visible('#os #ak1') and page.get_attribute('#ak1', 'href') == iso
    assert page.get_attribute('#ak1-signature', 'href') == iso + '.sig'
    assert 'PC & AK1' in page.text_content('#ak1') and 'R4 · 0.12.53 Beta' in page.text_content('#ak1')
    assert page.text_content('#ak1 small') == AK1_SIZE
    help_text = page.text_content('#ak1-hilfe')
    assert all(term in help_text for term in ('DD-Abbild-Modus', 'ext4', 'weder Windows',
               'x86-64', 'UEFI', 'BIOS', 'SATA', 'NVMe', 'eMMC', '2 TiB',
               'alle Partitionen und Daten', 'keine sichere Datenlöschung',
               '0.12.53 Beta direkt und offline', 'Ja, JA, ja oder jA', 'leere Eingabe', 'Nein'))
    assert page.locator('#ak1-hilfe li code').all_text_contents() == ['Ja', 'Ja', 'Enter']
    assert not any(term in help_text for term in ('BACKUP', 'LOESCHEN', 'AUS', '0.12.43'))
    assert page.locator('#ak1-hilfe a[href="https://github.com/NexoWatt/ZOCKO/blob/main/packaging-tools/ak1/release.json"]').count() == 1
    card = page.locator('[data-card]')
    if tuple(map(int,version.split('.'))) >= (0,12,1):
        url = f'{REPO}/download/v{version}/ZOCKO-OS-{version}-RPi5-arm64-ROMs-40GiB.img.xz'
        assert card.is_visible() and card.get_attribute('href') == url
        assert page.get_attribute('#card-signature a','href') == url+'.sig'
    else:
        assert not card.is_visible() and not card.get_attribute('href')
        assert not page.get_attribute('#card-signature a','href')
    for name in (f'ZOCKO-OS-{version}-PC-x86_64.img.zst', f'ZOCKO-OS-{version}-RPi5-arm64.img.xz',
                 f'ZOCKO-{version}.apk', f'zocko_{version}_all.deb', f'ZOCKO-{version}.zip'):
        anchor = page.locator(f'[href="{REPO}/download/v{version}/{name}"]')
        assert anchor.is_visible(), name
    usb = page.locator('#usb a[data-usb][href]')
    if tuple(map(int,version.split('.'))) < (0,11,5):
        assert usb.count() == 0 and page.is_hidden('#usb-files')
        return
    assert usb.count() == 4
    assert page.locator('#usb-files a:visible').count() == 4
    assert not page.locator('#usb-files').evaluate('(box) => box.inert')
    brand = 'GALAXIO OS' if tuple(map(int,version.split('.'))) >= (0,12,55) else 'ZOCKO OS'
    assert brand + ' ' + version in page.text_content('#usb-state')
    assert ('Beta' if beta else 'Stabil') in page.text_content('#usb-state')
    for model, platform in [('pc','PC-x86_64'), ('pi','RPi5-arm64')]:
        files = page.locator(f'#usb [data-usb="{model}Update"]')
        package = f'{REPO}/download/v{version}/ZOCKO-OS-{version}-{platform}.ota.zip'
        assert files.evaluate_all('(links)=>links.map(a=>a.href)') == [package, package+'.sig']
        if not fallback:
            assert files.nth(1).locator('small').inner_text() == '384 B'
        for item in files.all():
            assert item.get_attribute('href').rsplit('/', 1)[1] in item.get_attribute('aria-label')


with sync_playwright() as pw:
    executable = os.getenv('ZOCKO_CHROMIUM')
    browser = pw.chromium.launch(**({'executable_path': executable} if executable else {}))
    nojs = browser.new_page(java_script_enabled=False)
    nojs.goto(URL)
    check(nojs, '0.12.54', True, fallback=True)
    assert 'Ohne JavaScript siehst du die Beta 0.12.54' in nojs.locator('noscript').text_content()
    assert nojs.locator(f'#neu a[href="{REPO}/tag/v0.12.54"]').count() == 1
    assert nojs.locator('.intro a[href="#neu"]').is_visible()
    assert nojs.locator('nav .brand').get_attribute('aria-label') == 'GALAXIO'
    assert nojs.locator('h1').inner_text() == 'GALAXIO OS'
    assert 'ZOCKO OS heißt jetzt GALAXIO OS' in nojs.locator('.transition').text_content()
    assert nojs.locator('.preview img').get_attribute('src') == 'galaxio-home.jpg'
    assert nojs.locator('.preview a[href="#downloads"]').is_visible()
    news = nojs.locator('#neu').text_content()
    assert all(term in nojs.locator('#intel-mini-pc').text_content() for term in ('Intel Stereo (48 kHz)', 'Treiber & Fehlerbericht'))
    assert 'Beta-Update 0.12.54' in nojs.locator('#ak1-hilfe').text_content()
    assert all(word in news for word in ('Videotreiber', 'Übertaktung', 'Werkstakt', '3D-Test'))
    assert 'Kipu & Taro 1.7.0' in news and 'Store → Kostenlose Spiele → Kipu & Taro → Aktualisieren' in news
    assert 'abgebrochenen Update-Download' in nojs.locator('#online').text_content()
    assert all(word in news for word in ('OpenTTD','Apps → Installiert','Streaming','Kategorie','Pi 5','Linux-Spiele','Retro → Konsolen'))
    assert nojs.locator('#neu a[href="#installed-apps"]').count()==1
    apps = nojs.locator('#installed-apps').text_content()
    assert all(word in apps for word in ('Android-Gerät','Neustart','A–Z','Z–A','Waydroid','Android-Apps ausblenden'))
    assert all(word not in nojs.content() for word in ('Google Play','Play Store','play.google.com','Nintendo eShop','Android starten'))
    assert all(name not in nojs.locator('#konsolen').text_content() for name in ('PCSX','Play!','Xenia','xemu'))
    assert nojs.locator('#neu a[href="#remote-koppeln"]').count() == 1
    assert nojs.locator('#neu a[href="#spielerplaetze"]').count() == 1
    slots = nojs.locator('#spielerplaetze').text_content()
    for word in ('Spieler 1', 'Jetzt koppeln', 'Kopplung gespeichert', 'Aktiv', 'Automatisch zuordnen', 'Kopplung', 'Spieler-LEDs', 'Eingabe ausstehend', 'Home', 'zwei menschliche Spieler', 'Zu zweit am N64',
                 'Automatik aktiv', 'Automatik pausiert', 'Freigabe fehlt', 'Pad freigeben',
                 'Kurz verbunden', 'innerhalb einer Minute', 'Eingabe verbinden', 'Pad neu verbinden',
                 'Kopplung abgewiesen', 'System → Geräte → Controller testen',
                 'kein Menü öffnen', 'unabhängig vom Hersteller', 'Platz 2, 3 und 4'):
        assert word in slots, word
    setup = nojs.locator('#remote-koppeln').text_content()
    for word in ('View/Share','Y/Dreieck','L1/R1','Sunshine','Base64','Xbox','4K','Home'):
        assert word in setup, word
    assert 'Maus und Tastatur nötig' not in setup
    for word in ('GeForce NOW','720p bevorzugen','Anbieter steuert','Benutzerdefiniert'):
        assert word in nojs.locator('#cloud-pad').text_content(), word
    pads = nojs.locator('#pro-controller').text_content()
    for term in ('GGiking', 'Geräte suchen', 'Spielerplätze', 'Kürzel', 'Browser-Pad', '2 Pads teilen dieses Profil'):
        assert term in pads, term
    assert nojs.locator('#neu a[href="#cloud-pad"]').count() >= 1
    assert 'Bibliothek → Steam' in nojs.locator('#local-games').text_content()
    assert 'Steam-Client öffnen' in nojs.locator('#local-games').text_content()
    for word in ('Installierte Spiele','App-ID','Steam-Client öffnen','View + Menü','Share + Options','View + Y','Share + Dreieck','Home','L1/R1'):
        assert word in nojs.locator('#steam-pad').text_content(), word
    assert '0x3008' in nojs.locator('#local-games').text_content()
    assert '60 FPS' in nojs.locator('#cloud-pad').text_content()
    assert 'Stickmessung' in nojs.locator('#cloud-pad').text_content()
    assert 'Cloud-Boost · Aus' in nojs.locator('#boost').text_content()
    assert 'AK1' in nojs.locator('#boost').text_content() and '75 °C' in nojs.locator('#boost').text_content()
    assert 'Freigabe fehlt' in nojs.locator('#spielerplaetze').text_content()
    assert 'Auf dem Pi 5 ist der Start mit Vulkan experimentell' in nojs.locator('#konsolen').text_content()
    cloud = nojs.locator('#cloud-pad').text_content()
    for term in ('View + Y', 'Share + Dreieck', '0,8 Sekunden', 'L1 / R1', '720p', '1080p', '60 Hz'):
        assert term in cloud, term
    assert nojs.locator('#mobile [href="android-pi.html"]').count()==1
    assert nojs.locator('#pi-android [href="android-pi.html"]').count()==1
    assert nojs.locator('#graphics').count()==1
    assert 'Asphalt Legends' in nojs.locator('#free-to-play').text_content()
    for label in ('In GALAXIO öffnen', 'In ZOCKO öffnen'):
        assert label in nojs.locator('#free-to-play').text_content()
    assert '9NZQPT0MWTD0' in nojs.locator('#free-to-play a').first.get_attribute('href')
    assert 'Weiter surfen' in nojs.locator('#zocko-web').text_content()
    assert 'F10' in nojs.locator('#zocko-web').text_content()
    assert all(term in nojs.locator('#cloud-pad').text_content() for term in ('Stream einstellen','Direkt','Luna-Browser prüfen','HDMI','Bildschirmtastatur bei der Anmeldung','Share / Select'))
    assert 'Steam herunterladen' in nojs.locator('#local-games').text_content()
    assert 'Kopplungscode' in nojs.locator('#tv-ansicht').text_content()
    assert 'Start freigeben' in nojs.locator('#weiterspielen').text_content()
    assert 'FPS anzeigen' in nojs.locator('#graphics').text_content()
    assert 'Spiel beenden' in nojs.locator('#weiterspielen').text_content()
    for word in ('Verbindung beenden', 'Fenster schließen', 'Zurück zu GALAXIO', 'Zurück zu ZOCKO'):
        assert word in nojs.locator('#weiterspielen').text_content()
    for word in ('Start / Options', 'A / Kreuz', 'Share + Options'):
        assert word in nojs.locator('#xbox-anmeldung').text_content()
    assert 'Ton stabilisieren' in nojs.locator('#n64-ton').text_content()
    assert 'Mario Party 3' in nojs.locator('#n64-ton').text_content()
    assert all(word in nojs.locator('#cloud-pad').text_content()
               for word in ('Wiedergabe', 'Luna-Test', 'Xbox-Test', 'Tonversatz', 'im selben Fenster',
                            'R3', 'Roh', 'X und Y', 'CPU je Kern', 'vier Sekunden',
                            'Pi 5 · Wartezeiten & GPU', 'V3D-Takt', 'Datenträger'))
    assert 'J3455' in nojs.locator('#intel-mini-pc').text_content()
    assert 'Select' in nojs.locator('#bibliothek-loeschen').text_content()
    assert 'Abbrechen' in nojs.locator('#bibliothek-loeschen').text_content()
    assert 'R3' in nojs.locator('#graphics').text_content()
    assert '4K' in nojs.locator('#tv-ansicht').text_content()
    assert 'Vollbild starten' in nojs.locator('#remote-koppeln').text_content()
    assert 'Guide' in nojs.locator('#retroarch').text_content()
    assert 'grüne Menü' in nojs.locator('#retroarch').text_content()
    assert 'USB-Spielespeicher' in nojs.locator('#usb-spiele').text_content()
    assert 'Spiele löschen' in nojs.locator('#usb-spiele').text_content()
    assert 'x86-64 mit AVX und Vulkan' in nojs.locator('#konsolen').text_content()
    nojs.click('nav [href="#usb"]')
    assert nojs.url.endswith('#usb') and nojs.is_visible('#usb-files')
    play = nojs.get_by_role('link', name='Jetzt im Browser spielen')
    assert play.is_visible() and play.get_attribute('href') == './spielen/'
    catalog = games()
    assert nojs.locator('#game-center a[download]').count() == len(catalog) == 2
    for slug, title, guide, data in catalog:
        name = f'{slug}.nes'
        assert (ROOT / 'docs/games' / name).read_bytes() == data
        game = nojs.get_by_role('link', name=title + ' im Browser spielen')
        assert game.is_visible() and game.get_attribute('href') == './spielen/#spiel/' + slug
        link = nojs.locator(f'#game-center a[download="{name}"]')
        assert link.get_attribute('href') == 'games/' + name
        assert title in link.get_attribute('aria-label')
        with nojs.expect_download(timeout=4000) as pending:
            link.click()
        result = pending.value
        assert result.suggested_filename == name and result.path().read_bytes() == data
    nojs.close()
    page = browser.new_page(has_touch=True)
    page.set_default_timeout(5000)
    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)))

    def visit(payload, status=200):
        page.unroute(API + '?per_page=20')
        page.route(API + '?per_page=20', lambda route: route.fulfill(status=status, headers=CORS, json=payload))
        page.goto(URL)
        page.wait_for_selector('.products[aria-busy="false"]')

    stable = release('0.11.9')
    beta = release('0.11.10', True)
    visit([beta, stable, release('0.11.1')])
    check(page, '0.11.9', False)
    for selector in ('nav', '#os'):
        page.tap(selector+' [href="#usb"]')
        page.wait_for_function("location.hash === '#usb' && Math.abs(document.getElementById('usb').getBoundingClientRect().top) < 30")
    page.tap('#usb [href="#usb-help"]')
    page.wait_for_selector('details#usb-help[open]')
    assert page.inner_text('#status') == ''
    for width in (320, 390, 580, 600, 760, 761, 768, 901, 921, 1024, 1280, 1536):
        page.set_viewport_size(dict(width=width, height=800))
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), width
        assert page.evaluate("""() => {
            const links = Array.from(document.querySelectorAll('a.play,#usb-files a'));
            return links.length === 7 && links.every(a => {
                const r = a.getBoundingClientRect();
                return r.left >= 0 && r.right <= innerWidth && r.height >= 44 && a.scrollWidth<=a.clientWidth+1;
            });
        }"""), width
        assert page.evaluate('Array.from(document.images).every(i => i.complete && i.naturalWidth)')
    page.tap('#usb-switch')
    check(page, '0.11.10', True)
    assert page.inner_text('#usb-switch') == page.inner_text('#switch') == 'Zur stabilen Version'
    page.tap('#switch')
    check(page, '0.11.9', False)
    page.tap('.intro a[href="#neu"]')
    page.wait_for_selector('details#neu[open]')
    page.tap('#neu a[href="#spielerplaetze"]')
    page.wait_for_selector('details#spielerplaetze[open]')
    page.tap('#neu a[href="#steam-pad"]')
    page.wait_for_selector('details#steam-pad[open]')
    page.tap('#neu a[href="#remote-koppeln"]')
    page.wait_for_selector('details#remote-koppeln[open]')
    page.tap('#neu a[href="#cloud-pad"] >> nth=0')
    page.wait_for_selector('details#cloud-pad[open]')
    page.tap('a[href="#android"]')
    page.wait_for_selector('details#android[open]')
    visit([beta])
    check(page, '0.11.10', True)
    assert page.is_hidden('#switch')
    assert page.is_hidden('#usb-switch')
    # Publishing the next beta must switch both USB pairs at the same time.
    # An unfinished upload must leave the last complete release available.
    previous = release('0.12.18', True)
    upcoming = release('0.12.19', True)
    missing = next(a for a in upcoming['assets'] if a['name'].endswith('RPi5-arm64.ota.zip.sig'))
    missing['state'] = 'starter'
    visit([upcoming, previous])
    check(page, '0.12.18', True)
    missing['state'] = 'uploaded'
    visit([previous, upcoming])
    check(page, '0.12.19', True)
    assert page.inner_text('[data-usb="piUpdate"]:not([data-signature]) small') == '260 MB'
    assert page.inner_text('[data-card] small') == '260 MB'
    for width in (320,390,580,600,760,761,768,901,921,1024,1280,1536):
        page.set_viewport_size(dict(width=width,height=800))
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), width
        assert page.locator('[data-card]').evaluate('a=>a.scrollWidth<=a.clientWidth+1&&a.getBoundingClientRect().height>=44'),width
    page.tap('#os [href="#ak1-hilfe"]')
    page.wait_for_selector('details#ak1-hilfe[open]')
    page.tap('#os [href="#speicher"]')
    page.wait_for_selector('details#speicher[open]')
    assert 'Formatieren' in page.inner_text('#speicher')
    assert 'Amazon Luna' in page.text_content('#cloud-pad') and 'Spiele-Boost' in page.text_content('#boost')
    visit([upcoming,release('0.12.0')])
    check(page,'0.12.0',False)
    page.tap('#switch')
    check(page,'0.12.19',True)
    page.tap('#switch')
    check(page,'0.12.0',False)
    visit([release('0.11.5',True), release('0.11.4')])
    check(page, '0.11.4', False)
    page.tap('#switch')
    check(page, '0.11.5', True)
    assert 'nächste Version' in page.text_content('#usb-state')
    page.tap('#switch')
    check(page, '0.11.4', False)
    for bad in ('card-signature','duplicate', 'missing', 'wrong-url', 'draft', 'wrong-tag', 'zero', 'usb-url',
                'usb-signature', 'oversize-package', 'oversize-signature'):
        invalid = release('1.0.0')
        assets = invalid['assets']
        if bad == 'card-signature':
            assets.remove(next(a for a in assets if a['name'].endswith('40GiB.img.xz.sig')))
        elif bad == 'duplicate':
            assets.append(assets[-1])
        elif bad == 'missing':
            del assets[3]
        elif bad == 'wrong-url':
            assets[0]['browser_download_url'] = 'https://example.org/package.deb'
        elif bad == 'usb-url':
            asset = next(a for a in assets if a['name'].endswith('.ota.zip'))
            asset['browser_download_url'] = 'https://example.org/' + asset['name']
        elif bad == 'usb-signature':
            assets.remove(next(a for a in assets if a['name'].endswith('.ota.zip.sig')))
        elif bad == 'oversize-package':
            next(a for a in assets if a['name'].endswith('.ota.zip'))['size'] = 1153 * 1024**2 + 1
        elif bad == 'oversize-signature':
            next(a for a in assets if a['name'].endswith('.ota.zip.sig'))['size'] = 4097
        elif bad == 'draft':
            invalid['draft'] = True
        elif bad == 'wrong-tag':
            invalid['tag_name'] = 'v1.0.0/..'
        else:
            assets[0]['size'] = 0
        visit([invalid, stable])
        check(page, '0.11.9', False)
    visit([])
    assert not page.is_visible('[data-card]') and not page.get_attribute('[data-card]','href')
    assert page.locator('a[data-asset]:visible').count() == 0
    assert page.locator('#usb-files a[href]').count() == 0
    visit({}, 403)
    check(page, '0.12.54', True, fallback=True)
    assert 'nicht erreichbar' in page.inner_text('#status')
    assert 'nicht erreichbar' in page.inner_text('#usb-state')
    # The hosted page must resolve release metadata and relative links on
    # either project path without following an API redirect or mixing repos.
    for project in ('ZOCKO', 'GALAXIO'):
        site = f'https://nexowatt.github.io/{project}/'
        canonical = f'https://github.com/NexoWatt/{project}/releases'
        endpoint = f'https://api.github.com/repos/NexoWatt/{project}/releases?per_page=20'
        hosted = browser.new_page()
        hosted.on('pageerror', lambda e: errors.append(str(e)))
        seen = []
        current = release('0.12.55', True)
        for asset in current['assets']:
            asset['browser_download_url'] = asset['browser_download_url'].replace(REPO, canonical)

        def serve(route):
            url = route.request.url
            if url == endpoint:
                seen.append(url)
                return route.fulfill(status=200, headers=CORS, json=[current])
            if url.startswith(site):
                resource = url[len(site):].split('?', 1)[0] or 'index.html'
                if resource in ('index.html', 'releases.js', 'style.css'):
                    return route.fulfill(path=ROOT / 'docs' / resource)
            route.abort()

        hosted.route('**/*', serve)
        hosted.goto(site)
        hosted.wait_for_selector('.products[aria-busy="false"]', timeout=5000)
        assert seen == [endpoint] and hosted.inner_text('#status') == ''
        assert hosted.locator('nav .play').evaluate('a=>a.href') == site + 'spielen/'
        assert hosted.locator('#notes').get_attribute('href') == canonical + '/tag/v0.12.55'
        assert hosted.inner_text('#usb-state') == 'GALAXIO OS 0.12.55 · Beta'
        downloads = hosted.locator('a[href*="/releases/download/"]').evaluate_all('aa=>aa.map(a=>a.href)')
        assert len(downloads) == 13 and all(url.startswith(canonical + '/download/') for url in downloads)
        assert hosted.get_attribute('#ak1', 'href') == canonical + '/download/' + AK1['tag'] + '/' + AK1['file']
        hosted.close()
    assert not errors, errors
    browser.close()
    print('OK · Downloadseite, 5 Standardpakete, großes Pi-Abbild, 2 USB-Paare, 2 NES-Downloads, 3 Spiel-Links, 12 Breiten, Kanäle, ungültige Releases, API-Ausfall und Betrieb ohne JS')
