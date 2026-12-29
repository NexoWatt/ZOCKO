"""Check the staged OS menu with simulated local hardware and launch inventories."""
import os
import sys
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'os/menu'))
import install

SOURCE = install.frontend((ROOT / 'web/index.html').read_text())
PREFIX = 'http://127.0.0.1:38764/' + 't' * 32 + '/'


def check(page):
    errors, requests = [], []
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.set_default_timeout(6500)
    cores = ['mednafen_psx', 'play']
    steam = dict(id='app_steam', name='Steam', available=True, native=False)
    data = dict(platform='linux', hardware=dict(model='Raspberry Pi 5', arch='arm64'),
                apps=[steam, dict(id='retroarch', name='RetroArch', native=True, available=True, cores=cores)],
                games=[dict(id='rom:aa', system='snes', ext='sfc', name='Test SNES'),
                       dict(id='rom:bb', system='gb', ext='gb', name='Test GB'),
                       dict(id='rom:cc', system='psx', ext='chd', name='Test PSX'),
                       dict(id='rom:dd', system='ps2', ext='iso', name='Test PS2')],
                steamGames=[dict(id='steam:105600', name='Terraria')])

    def api(route):
        endpoint = route.request.url.split('/')[-1]
        if endpoint == 'apps':
            return route.fulfill(json=data)
        if endpoint=='os' and route.request.post_data_json=={'action':'sessions'}:
            return route.fulfill(json=dict(ok=True,sessions=[]))
        if endpoint=='os' and route.request.post_data_json=={'action':'hardware'}:
            pc=data['hardware']['arch']=='x86_64'
            return route.fulfill(json=dict(ok=True, model=data['hardware']['model'], accelerated=not pc,
                                           vulkan=None if pc else 'V3D', vulkanVersion='1.3.0'))
        if endpoint in ('launch', 'rom', 'pc', 'wine', 'deck'):
            requests.append((endpoint, route.request.post_data_json))
        ready = endpoint == 'os' and route.request.post_data_json.get('action') == 'input-status'
        route.fulfill(json=dict(ok=True, ready=ready, items=[], players=[]))

    page.route('https://**', lambda r: r.abort())
    page.route(PREFIX, lambda r: r.fulfill(body=SOURCE, content_type='text/html'))
    page.route(PREFIX + 'api/**', api)
    page.goto(PREFIX)
    expect(page.locator('#tabs .active[data-action="page:0"]')).to_be_visible()
    page.locator('[data-action="page:4"]').first.tap()
    page.wait_for_selector('[data-item="rom:aa"]')

    def button(name):
        return page.locator('[data-action="' + name + '"]').first

    def card(key):
        return page.locator('#book-grid [data-item="' + key + '"]')

    def pad(key):
        page.evaluate('key=>{padKey(key);padKeyUp(key)}', key)

    def profile(key):
        card(key).focus()
        pad('select')
        expect(page.locator('#popup')).to_be_visible()

    button('page:1').tap()
    expect(button('filter:4')).to_have_count(0)
    expect(card('game_terraria')).to_contain_text('Kein lokaler Start')
    expect(card('stream_forza')).to_contain_text('Nur Cloud')
    expect(card('rom:aa')).to_contain_text('Einrichtung fehlt')
    expect(card('rom:bb')).to_contain_text('Integriert')
    expect(card('rom:cc')).to_contain_text('BIOS prüfen')
    expect(card('rom:dd')).to_contain_text('Experimentell')
    profile('rom:aa')
    expect(page.locator('#popup')).to_contain_text('Raspberry Pi 5')
    expect(button('quality:play:rom:aa')).to_have_count(0)
    button('dismiss').tap()
    button('filter:2').tap()
    expect(card('rom:aa')).to_have_count(0)
    expect(card('rom:bb')).to_have_count(1)
    expect(card('game_terraria')).to_have_count(0)
    pad('rt')
    expect(button('filter:5')).to_have_class('active')
    button('filter:2').tap()
    cores.append('bsnes')
    button('book:refresh').tap()
    expect(card('rom:aa')).to_contain_text('Bereit')
    profile('rom:aa')
    expect(page.locator('#popup')).to_contain_text('Super Nintendo')
    expect(page.locator('#popup')).not_to_contain_text('RetroArch')
    expect(button('quality:play:rom:aa')).to_be_visible()
    expect(page.locator('#game-gpu')).to_contain_text('Vulkan 1.3.0 · V3D')
    button('dismiss').tap()
    assert not requests, requests

    data['hardware'] = dict(model='Steam Deck', arch='x86_64')
    button('book:refresh').tap()
    expect(button('filter:4')).to_be_visible()
    pad('rt')
    expect(button('filter:4')).to_have_class('active')
    expect(card('game_terraria')).to_contain_text('Steam einrichten')
    card('game_terraria').tap()
    expect(button('deck:status')).to_be_visible()
    expect(button('book:install:game_terraria')).to_have_count(0)
    button('dismiss').tap()
    steam['native'] = True
    button('book:refresh').tap()
    expect(card('game_terraria')).to_have_count(0)
    expect(card('game_stardew')).to_contain_text('Über Steam installieren')
    button('filter:2').tap()
    expect(card('game_terraria')).to_contain_text('Steam · installiert')
    profile('game_terraria')
    popup = page.locator('#popup')
    for label in ('Steam Deck', 'Softwaregrafik erkannt', 'Ungetestet'):
        expect(popup).to_contain_text(label)
    assert popup.inner_text().count('Softwaregrafik erkannt') == 1
    assert 'FPS' not in popup.inner_text()
    assert not requests, requests
    with page.expect_response(PREFIX + 'api/launch'):
        button('quality:play:game_terraria').tap()
    assert requests == [('launch', {'id': 'steam:105600'})], requests
    assert not errors, errors
    print('OK · OS local filter and controller, Pi core changes, Deck Steam setup, measured vs untested titles')


if __name__ == '__main__':
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.environ.get('ZOCKO_CHROMIUM'))
        check(browser.new_page(viewport={'width': 800, 'height': 480}, has_touch=True))
        browser.close()
