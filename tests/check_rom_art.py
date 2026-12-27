"""Exercise the built ROM shelves through the Linux launcher API, entirely offline."""
import base64
import os
import struct
import zlib
from pathlib import Path
from urllib.parse import unquote, urlsplit

from playwright.sync_api import expect, sync_playwright


UI = Path(__file__).resolve().parents[1] / 'web/index.html'
HOST = 'http://127.0.0.1:38764/' + 't' * 30 + '/'
LOCAL, MATCH, OTHER = ('rom:' + c * 32 for c in 'abc')
TITLE = 'Super Mario Kart (Europe)'
GAMES = [
    dict(id=LOCAL, name='Zocko Teststrecke', system='snes', source='sd', ext='sfc', internal=False),
    dict(id=MATCH, name=TITLE, system='snes', source='sd', ext='sfc', internal=False),
    # The same basename on another system must never inherit the SNES cover.
    dict(id=OTHER, name=TITLE, system='nes', source='sd', ext='nes', internal=True),
]
RAW = 'https://raw.githubusercontent.com/libretro-thumbnails/'
BOX = '/master/Named_Boxarts/' + TITLE + '.png'
HIT = RAW + 'Nintendo_-_Super_Nintendo_Entertainment_System' + BOX
MISS = RAW + 'Nintendo_-_Nintendo_Entertainment_System' + BOX


def png(width, height, rgb):
    """Create a decodable RGB fixture without Pillow or external artwork."""
    def chunk(kind, data):
        return (struct.pack('>I', len(data)) + kind + data
                + struct.pack('>I', zlib.crc32(kind + data)))

    header = struct.pack('>IIBBBBB', width, height, 8, 2, 0, 0, 0)
    pixels = (b'\0' + bytes(rgb) * width) * height
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', header)
            + chunk(b'IDAT', zlib.compress(pixels)) + chunk(b'IEND', b''))


LIME, CYAN, PINK = (192, 248, 56), (32, 184, 232), (240, 56, 144)
LOCAL_IMAGE = 'data:image/png;base64,' + base64.b64encode(png(96, 128, LIME)).decode()
ONLINE_IMAGE = png(160, 112, CYAN)


def check(browser):
    context = browser.new_context(viewport={'width': 1024, 'height': 600},
                                  has_touch=True, service_workers='block')
    context.set_default_timeout(6000)
    errors, local, external = [], [], []
    offline = False

    def respond(route):
        req = route.request
        url = unquote(req.url)
        if url == HOST:
            return route.fulfill(path=UI, content_type='text/html')
        if url == HOST + 'api/apps' and req.method == 'GET':
            return route.fulfill(json=dict(platform='linux', games=GAMES, apps=[],
                                           hardware=dict(model='Raspberry Pi 5', arch='arm64')))
        if url == HOST + 'api/update':
            return route.fulfill(json={'state': 'none'})
        if url == HOST + 'api/rom-cover':
            data = req.post_data_json if req.method == 'POST' else None
            if not isinstance(data, dict) or set(data) != {'id'} or data['id'] not in (LOCAL, MATCH, OTHER):
                errors.append(('invalid cover lookup', req.method, data))
                return route.fulfill(status=400, json={'ok': False})
            local.append(data['id'])
            return route.fulfill(json={'ok': True, 'image': LOCAL_IMAGE if data['id'] == LOCAL else ''})
        # Builds without bundled Steam/Xbox artwork may request those unrelated images.
        if req.resource_type == 'image' and urlsplit(url).hostname in (
                'shared.fastly.steamstatic.com', 'store-images.s-microsoft.com'):
            return route.abort()
        if url.startswith(HOST):
            return route.abort()
        external.append((req.method, url))
        if offline:
            return route.abort()
        cors = {'Access-Control-Allow-Origin': '*', 'Cache-Control': 'no-store'}
        if url == HIT and req.method == 'GET':
            return route.fulfill(content_type='image/png', body=ONLINE_IMAGE, headers=cors)
        return route.fulfill(status=404, content_type='text/plain', body='Not found', headers=cors)

    context.route('**/*', respond)
    page = context.new_page()
    page.on('pageerror', lambda e: errors.append(str(e)))

    def tap(action):
        page.locator(f'[data-action="{action}"]').first.tap()

    def card(scope, key):
        return page.locator(f'{scope} [data-item="{key}"]')

    def photo(scope, key, color):
        image = card(scope, key).locator('img.game-photo.rom-art')
        expect(image).to_be_visible()
        # Check the displayed pixels too. A fallback or swapped image must not pass.
        actual = image.evaluate("""async img => {
            await img.decode();
            const ctx = document.createElement('canvas').getContext('2d');
            ctx.drawImage(img, 0, 0, 1, 1);
            return [...ctx.getImageData(0, 0, 1, 1).data];
        }""")
        assert actual[3] == 255 and max(abs(a - b) for a, b in zip(actual, color)) <= 4, (key, actual)

    def icon(scope, key):
        tile = card(scope, key)
        expect(tile.locator('img')).to_have_count(0)
        expect(tile.locator('svg.ico').first).to_be_visible()

    def pin(key):
        tile = card('#book-grid', key)
        tile.focus()
        page.keyboard.press('x')
        expect(tile.locator('.star')).to_be_visible()

    def customize(key):
        tap('retro:options:' + key)
        tap('art:game:' + key)

    page.goto(HOST)
    tap('page:1')
    photo('#book-grid', LOCAL, LIME)
    for key in MATCH, OTHER:
        icon('#book-grid', key)
    pin(LOCAL)
    tap('filter:1')
    photo('#book-grid', LOCAL, LIME)
    page.locator('#book-search').fill('teststrecke')
    photo('#book-grid', LOCAL, LIME)
    tap('page:4')
    photo('#rom-grid', LOCAL, LIME)
    icon('#rom-grid', MATCH)
    page.locator('#retro-search').fill('teststrecke')
    photo('#rom-grid', LOCAL, LIME)
    # In portrait, a filtered row can contain only a single imported game.
    # Its absolutely positioned cover cannot provide the row's intrinsic height.
    page.set_viewport_size({'width': 390, 'height': 844})
    photo('#rom-grid', LOCAL, LIME)
    image = card('#rom-grid', LOCAL).locator('img.rom-art')
    assert image.bounding_box()['height'] >= 64
    page.set_viewport_size({'width': 1024, 'height': 600})
    tap('page:0')
    photo('.console-side', LOCAL, LIME)
    assert set(local) == {LOCAL, MATCH, OTHER}, local
    tap('page:1')
    tap('art:settings')
    expect(page.locator('[data-action="art:enable"]')).to_be_visible()
    assert not external, external
    print('OK · local SD artwork, search, favourites and quick launch without online lookup')

    tap('art:enable')
    if page.locator('#popup [data-action="dismiss"]').is_visible():
        tap('dismiss')
    photo('#book-grid', MATCH, CYAN)
    photo('#book-grid', LOCAL, LIME)
    page.wait_for_load_state('networkidle')
    icon('#book-grid', OTHER)
    assert set(external) == {('GET', HIT), ('GET', MISS)}, external
    pin(MATCH)
    tap('filter:1')
    photo('#book-grid', MATCH, CYAN)
    photo('#book-grid', LOCAL, LIME)
    tap('page:4')
    page.locator('#retro-search').fill('kart')
    photo('#rom-grid', MATCH, CYAN)
    icon('#rom-grid', OTHER)
    print('OK · explicit opt-in, exact edition, local priority and missing cross-system cover')

    # Keep the loopback launcher available, but take the image service offline.
    # Playwright routing disables the HTTP cache and the response also used no-store.
    before_offline = list(external)
    offline = True
    context.set_offline(True)
    page.reload()
    photo('#rom-grid', MATCH, CYAN)
    tap('page:0')
    photo('.console-side', MATCH, CYAN)
    photo('.console-side', LOCAL, LIME)
    tap('page:1')
    photo('#book-grid', MATCH, CYAN)
    icon('#book-grid', OTHER)
    tap('page:4')
    photo('#rom-grid', MATCH, CYAN)
    icon('#rom-grid', OTHER)
    print('OK · cached cover survives offline reload and stays bound to its own game')

    customize(LOCAL)
    with page.expect_file_chooser() as picker:
        tap('art:pick:' + LOCAL)
    picker.value.set_files({'name': 'cover.png', 'mimeType': 'image/png',
                            'buffer': png(768, 512, PINK)})
    expect(page.locator('#popup')).to_be_hidden()
    photo('#rom-grid', LOCAL, PINK)
    assert card('#rom-grid', LOCAL).locator('img.rom-art').evaluate(
        'img => [img.naturalWidth, img.naturalHeight]') == [384, 256]
    tap('page:1')
    tap('art:settings')
    tap('art:disable')
    photo('#book-grid', MATCH, CYAN)
    tap('art:settings')
    tap('art:confirm')
    tap('art:clear')
    expect(page.locator('#popup')).to_be_hidden()
    page.reload()
    photo('#rom-grid', LOCAL, PINK)
    icon('#rom-grid', MATCH)
    assert external == before_offline, external
    offline = False
    context.set_offline(False)
    customize(LOCAL)
    tap('art:revert:' + LOCAL)
    expect(page.locator('#popup')).to_be_hidden()
    photo('#rom-grid', LOCAL, LIME)
    icon('#rom-grid', MATCH)
    tap('page:1')
    tap('art:settings')
    expect(page.locator('[data-action="art:enable"]')).to_be_visible()
    assert external == before_offline, external
    assert not errors, errors
    print('OK · custom image, resize, reset and separate online cache removal')
    context.close()


if __name__ == '__main__':
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv('ZOCKO_CHROMIUM'))
        check(browser)
        browser.close()
