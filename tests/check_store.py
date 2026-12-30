"""Store integration: edition IDs, title art, handheld navigation and PC-only installs."""
import json
import os
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
PAGE = ROOT / 'web/index.html'
apps = json.loads((ROOT / 'linux/catalog.json').read_text(encoding='utf-8'))['apps']
index = {a['id']: a for a in apps}
releases = {a['id']: a['steamId'] for a in apps if a.get('classic')}
assert len(releases) == len(set(releases.values())) == 12
assert not any(k.startswith('pick_') or k in {'arcadefree', 'freegames', 'homebrew', 'shop_play'} for k in index)
assert {a['id'] for a in apps if a.get('group') == 'Shops'} == {'shop_xbox','shop_ps','shop_steam','shop_epic','shop_gog'}
assert all('playId' not in a and not a['id'].startswith(('play_', 'playfor_')) for a in apps)
assert all(a.get('steamId') for a in apps if a['kind'] == 'Titel')
for marker in ('play.google.com', 'market://', 'com.android.vending', 'com.nintendo.', 'nintendo.com',
               'Google Play', 'Nintendo Switch', 'Nintendo eShop', 'Super Mario Run'):
    assert marker not in json.dumps(apps), marker
for key, steam in releases.items():
    assert index['shopfor_' + key]['url'] == f'https://store.steampowered.com/app/{steam}/'
    assert index[key]['kind'] == 'Titel'
    gog = index[key].get('gogListing')
    if gog:
        assert index[gog]['url'].startswith('https://www.gog.com/de/game/')

with sync_playwright() as pw:
    path = os.getenv('ZOCKO_CHROMIUM')
    b = pw.chromium.launch(**({'executable_path': path} if path else {}))
    p = b.new_page(viewport={'width': 880, 'height': 390}, has_touch=True)
    p.set_default_timeout(3900)
    errors = []
    p.on('pageerror', lambda e: errors.append(str(e)))
    # An offline CI build can point to the official CDN without a local art cache.
    p.route('https://**/*', lambda r: r.fulfill(
        content_type='image/svg+xml', body='<svg xmlns="http://www.w3.org/2000/svg" width="460" height="215"/>'
    ) if r.request.resource_type == 'image' else r.abort())

    def tap(key):
        p.locator('[data-action="' + key + '"]').first.tap()

    def title(key):
        p.locator('[data-item="' + key + '"]').first.tap()

    def count():
        return p.locator('.store-release').count()

    def search(value):
        p.locator('#retro-search').fill(value)

    p.goto(PAGE.as_uri() + '#store', wait_until='networkidle')
    assert count() == len(releases)
    assert p.eval_on_selector_all('.store-release', """list => Object.fromEntries(list.map(el =>
        [el.dataset.item, el.querySelector('img.official-cover')?.dataset.release]))""") == releases
    for w, h in [(320, 640), (390, 844), (568, 320), (886, 390), (1280, 720)]:
        p.set_viewport_size({'width': w, 'height': h})
        assert p.evaluate("""() => [...document.querySelectorAll('.store-release,.store-tools button,.store-tools input,.store-heading')]
           .every(el=>{const r=el.getBoundingClientRect();return r.left>=-1 && r.right<=innerWidth+1 && r.height>0})"""), (w, h)
    p.keyboard.press('x')
    assert p.locator('.store-star').count() == 1
    p.evaluate("padKey('rt');padKeyUp('rt')")
    assert count() == 5
    tap('retro:group:8 & 16 Bit')
    assert count() == 4
    tap('retro:group:Alle')
    search('Pac Man')
    assert count() == 1 and p.locator('[data-item="classic_pacman"]').count()
    search('GOG')
    assert count() == 2
    search('"><img src=x>')
    assert not count() and p.locator('#rom-grid .empty').is_visible()
    search('')
    assert p.locator('.store-star').count() == 1
    card = p.locator('[data-item="classic_crash"]')
    card.locator('img').evaluate("el=>el.dispatchEvent(new Event('error'))")
    assert not card.locator('img').count() and card.locator('.store-lettering').is_visible()
    print('OK · exact release artwork IDs, offline fallback, handheld layouts, controller filters and search')

    p.add_init_script("""if(location.protocol==='file:'){
      window.calls=[];window.Pad={
        status:()=>JSON.stringify({online:true,battery:75}),
        apps:()=>JSON.stringify({platform:'android',hardware:{arch:'arm64'},apps:[]}),
        launch:id=>{calls.push(id);return true}
      }
    }""")
    p.reload(wait_until='networkidle')
    tap('page:6')
    for key in releases:
        title(key)
        assert 'keinen Offline-Installer' in p.inner_text('.store-detail')
        assert not p.locator('#popup [data-action^="book:install:"],#popup [data-action^="book:play:"]').count()
        tap('book:store:' + key)
    assert p.evaluate('calls') == ['shopfor_' + key for key in releases]
    tap('page:1')
    title('classic_raider')
    assert 'Offline-Installer' in p.inner_text('.store-detail')
    tap('retro:launch:gogfor_classic_raider')
    assert p.evaluate('calls.pop()') == 'gogfor_classic_raider'
    print('OK · Android single-app store and library use purchase links only, including alternate GOG listings')

    prefix = 'http://127.0.0.1:38764/' + 't' * 30 + '/'
    data = dict(platform='linux', hardware=dict(model='Linux-PC', arch='x86_64', ramMiB=8192),
                apps=[dict(id='app_steam', available=True, native=True, name='Steam')],
                steamGames=[dict(id='steam:731490', name='Crash')])
    actions = []

    def launch(r):
        actions.append(json.loads(r.request.post_data)['id'])
        r.fulfill(json={'ok': True})

    p.route(prefix, lambda r: r.fulfill(path=PAGE, content_type='text/html'))
    p.route(prefix + 'api/apps', lambda r: r.fulfill(json=data))
    p.route(prefix + 'api/update', lambda r: r.fulfill(json={'state': 'none'}))
    p.route(prefix + 'api/launch', launch)
    p.goto(prefix, wait_until='networkidle')
    tap('page:6')
    p.wait_for_selector('.store-ready')
    title('classic_crash')
    with p.expect_response(prefix + 'api/launch'):
        tap('book:play:classic_crash')
    title('classic_sonic')
    with p.expect_response(prefix + 'api/launch'):
        tap('book:install:classic_sonic')
    assert actions == ['steam:731490', 'install:classic_sonic'], actions
    assert not errors, errors
    print('OK · Linux Steam install and direct play use different IDs for uninstalled and installed PC releases')
    b.close()
