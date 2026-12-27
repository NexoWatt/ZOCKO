"""Public download page. Simulated GitHub responses, no downloads or credentials."""
import os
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


def release(version, beta=False):
    base = f'ZOCKO-OS-{version}-'
    files = [f'zocko_{version}_all.deb', f'ZOCKO-{version}.zip',
             f'ZOCKO-SD-{version}.zip', 'SHA256SUMS']
    for platform, extension in [('PC-x86_64', 'zst'), ('RPi5-arm64', 'xz')]:
        files.extend([base + platform + '.img.' + extension, base + platform + '.ota.zip'])
    files += [file + '.sig' for file in files]
    files += ['ZOCKO-Android-Kerne.zip', 'ZOCKO-Android-Quellen.zip',
              'ZOCKO-OS-Quellen.zip', f'ZOCKO-{version}.apk']
    assets = [dict(name=name, state='uploaded', size=260014286,
                   browser_download_url=f'{REPO}/download/v{version}/{name}') for name in files]
    return dict(tag_name='v'+version, prerelease=beta, draft=False, assets=assets)


def check(page, version, beta):
    assert page.inner_text('#channel') == ('Beta' if beta else 'Stabil')
    assert page.inner_text('#version') == version
    assert page.get_attribute('#notes', 'href') == f'{REPO}/tag/v{version}'
    assert page.text_content('#command') == f'python3 ZOCKO-{version}.zip'
    assert page.locator('article').count() == 3
    buttons = page.locator('[data-asset]')
    assert buttons.count() == 5
    for name in (f'ZOCKO-OS-{version}-PC-x86_64.img.zst', f'ZOCKO-OS-{version}-RPi5-arm64.img.xz',
                 f'ZOCKO-{version}.apk', f'zocko_{version}_all.deb', f'ZOCKO-{version}.zip'):
        anchor = page.locator(f'[href="{REPO}/download/v{version}/{name}"]')
        assert anchor.is_visible(), name


with sync_playwright() as pw:
    executable = os.getenv('ZOCKO_CHROMIUM')
    browser = pw.chromium.launch(**({'executable_path': executable} if executable else {}))
    nojs = browser.new_page(java_script_enabled=False)
    nojs.goto(URL)
    check(nojs, '0.11.0', True)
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
    assert page.inner_text('#status') == ''
    for width in (320, 390, 580, 600, 760, 761, 768, 901, 921, 1024, 1280, 1536):
        page.set_viewport_size(dict(width=width, height=800))
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), width
        assert page.evaluate("""() => {
            const links = Array.from(document.querySelectorAll('a.play'));
            return links.length === 3 && links.every(a => {
                const r = a.getBoundingClientRect();
                return r.left >= 0 && r.right <= innerWidth && r.height >= 44;
            });
        }"""), width
        assert page.evaluate('Array.from(document.images).every(i => i.complete && i.naturalWidth)')
    page.tap('#switch')
    check(page, '0.11.10', True)
    page.tap('#switch')
    check(page, '0.11.9', False)
    page.tap('a[href="#android"]')
    page.wait_for_selector('details#android[open]')
    visit([beta])
    check(page, '0.11.10', True)
    assert page.is_hidden('#switch')
    for bad in ('duplicate', 'missing', 'wrong-url', 'draft', 'wrong-tag', 'zero'):
        invalid = release('1.0.0')
        assets = invalid['assets']
        if bad == 'duplicate':
            assets.append(assets[-1])
        elif bad == 'missing':
            del assets[3]
        elif bad == 'wrong-url':
            assets[0]['browser_download_url'] = 'https://example.org/package.deb'
        elif bad == 'draft':
            invalid['draft'] = True
        elif bad == 'wrong-tag':
            invalid['tag_name'] = 'v1.0.0/..'
        else:
            assets[0]['size'] = 0
        visit([invalid, stable])
        check(page, '0.11.9', False)
    visit([])
    assert page.locator('a[data-asset]:visible').count() == 0
    visit({}, 403)
    check(page, '0.11.0', True)
    assert 'nicht erreichbar' in page.inner_text('#status')
    assert not errors, errors
    browser.close()
    print('OK · Downloadseite, 5 Pakete, 2 NES-Downloads, 3 Spiel-Links, 12 Breiten, Kanäle, ungültige Releases, API-Ausfall und Betrieb ohne JS')
