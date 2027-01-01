"""Cross-check every rendered store edition against its exact Xbox or Steam artwork."""
import base64
import json
import os
import sys
import tempfile
from email.message import Message
from io import BytesIO
from pathlib import Path
from unittest.mock import Mock, patch

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "os/menu"))
from ui_probe import configure_waits

sys.path.insert(0, str(ROOT / 'packaging-tools'))
import covers

sources = covers.manifest()
apps = json.loads((ROOT / 'linux/catalog.json').read_text(encoding='utf-8'))['apps']
xbox = {a['id']: a['url'].split('/products/')[1].split('/')[0] for a in apps if a['kind'] == 'Stream'}
steam = {a['id']: a['steamId'] for a in apps if a.get('steamId')}
store = {a['id']: a['steamId'] for a in apps if a.get('classic')}
# The cloud catalog has three games also sold on Steam. Its Xbox edition takes precedence.
library = {**steam, **xbox}
assert len(sources) == 43 and len(library) == 40
assert set(steam) & set(xbox) == {'stream_sea', 'stream_halo', 'stream_dungeons'}
assert len({asset.url for asset in sources.values()}) == len(sources)
for asset in sources.values():
    if asset.path.exists():
        asset.check()


def reject(fn, *args):
    try:
        fn(*args)
    except ValueError:
        return
    raise AssertionError('Invalid cover accepted')


def check_download(sample):
    asset = sources['731490']
    for url in [asset.url.replace('https:', 'http:'), asset.url.replace('.com/', '.com.bad/'),
                asset.url.replace('731490', '730')]:
        reject(covers.Cover, asset.key, url)
    reject(covers.Cover, '../731490', asset.url)
    reject(asset.verify, b'<html>Unavailable</html>')
    reject(asset.verify, sample[:-2])
    reject(asset.verify, sample[:-2] + bytes(covers.LIMIT) + sample[-2:])
    reject(sources[xbox['stream_forza']].verify, sample)  # wrong dimensions

    def opener(mime, dest):
        response = BytesIO(sample)
        response.geturl = lambda: dest
        response.status = 200
        response.headers = Message()
        response.headers['Content-Type'] = mime
        return Mock(open=Mock(return_value=response))

    with tempfile.TemporaryDirectory() as tmp, patch.object(covers, 'CACHE', Path(tmp)):
        asset.download(opener('image/jpeg', asset.url))
        asset.check()
        reject(asset.download, opener('text/html', asset.url))
        reject(asset.download, opener('image/jpeg', 'https://other.invalid/image.jpg'))
        assert asset.path.read_bytes() == sample


with sync_playwright() as pw:
    path = os.getenv('ZOCKO_CHROMIUM')
    b = pw.chromium.launch(**({'executable_path': path} if path else {}))
    p = b.new_page(viewport={'width': 960, 'height': 480}, has_touch=True)
    probe = configure_waits(p, timeout=3900)
    errors = []
    p.on('pageerror', lambda e: errors.append(str(e)))
    jpeg = p.evaluate("""() => {const c=document.createElement('canvas');
      c.width=460; c.height=215; return c.toDataURL('image/jpeg').split(',')[1]}""")
    check_download(base64.b64decode(jpeg))
    print('OK · JPEG dimensions, size, source, content type and atomic cache updates')

    # Source builds without the optional cache must also pass without network access.
    p.route('https://**/*', lambda r: r.fulfill(
        content_type='image/jpeg', body=base64.b64decode(jpeg)
    ) if r.request.resource_type == 'image' else r.abort())

    def check(scope, expected):
        p.wait_for_selector(scope + ' img.official-cover')
        images = p.eval_on_selector_all(scope + ' img.official-cover', """async list => Promise.all(
          list.map(async img => {await img.decode(); return [img.closest('[data-item]').dataset.item,
            img.dataset.release, img.getAttribute('src'), img.naturalWidth, img.naturalHeight]}))""")
        assert len(images) == len(expected), (scope, len(images), len(expected))
        assert {item: key for item, key, *_ in images} == expected, scope
        for item, key, src, width, height in images:
            asset = sources[key]
            if asset.path.exists():
                assert (width, height) == asset.size, item
                assert src.startswith('data:image/jpeg;base64,'), item
                assert base64.b64decode(src.split(',', 1)[1]) == asset.path.read_bytes(), item
            else:
                assert src == asset.url, item

    def select(index):
        p.locator(f'[data-action="page:{index}"]').first.tap()

    p.goto((ROOT / 'web/index.html').as_uri(), wait_until='networkidle')
    home = ['stream_forza', 'stream_fortnite', 'stream_gtav', 'stream_halo', 'stream_sea', 'stream_flight']
    check('.console-tiles', {key: xbox[key] for key in home})
    select(2)
    check('#cloud-grid', xbox)
    select(6)
    check('#rom-grid', store)
    select(1)
    check('#book-grid', library)
    probe('''() => {
        const images = [...document.querySelectorAll('#book-grid [data-item^="demo:"] img.game-photo, #book-grid [data-item="jet"] img.game-photo')];
        return images.length===19 && images.every(img => img.complete && img.naturalWidth>0)
    }''',timeout=8000)
    assert p.evaluate("""() => ZArt.image({id:'steam:731490'}).includes('data-release="731490"')
        && !ZArt.image({id:'steam:9999999999',name:'Crash Bandicoot N. Sane Trilogy'})""")
    assert not errors, errors
    print('OK · exact Xbox and Steam artwork on home, all cloud games, retro store and library')
    b.close()
