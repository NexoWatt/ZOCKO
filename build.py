"""One offline frontend for Android, the standalone document and Linux."""
import base64
import hashlib
import html as markup
import json
import os
import sys
import tempfile
from pathlib import Path
from design.art import poster
from retro.homebrew import games
from retro.gbhome import game
from retro.build_cores import script as cores_script

os.chdir(Path(__file__).parent)


def read(file):
    return Path(file).read_text(encoding="utf-8").strip()


def fonts():
    for path in sorted(Path('fonts').glob('*.woff2')):
        family = 'Race' if 'racing' in path.name else 'Space'
        weight = path.name.split('-')[-2]
        data = base64.b64encode(path.read_bytes()).decode('ascii')
        yield f'@font-face{{font-family:{family};font-weight:{weight};src:url(data:font/woff2;base64,{data}) format("woff2")}}'


def script_json(obj):
    return json.dumps(obj, ensure_ascii=True, separators=(',', ':')).replace('<', r'\u003c')


sys.path.insert(0, str(Path('packaging-tools').resolve()))
import sd_pack

with tempfile.TemporaryDirectory() as work:
    sd_bytes = sd_pack.build(Path(work)).read_bytes()
catalog = json.loads(read('linux/catalog.json'))
for group in ('apps', 'systems'):
    assert len({a['id'] for a in catalog[group]}) == len(catalog[group])
apps = {a['id'] for a in catalog['apps']}
for system in catalog['systems']:
    assert set(system['emulators']) <= apps and system['ext']
assert len(apps) == len(catalog['apps'])
for app in catalog['apps']:
    if app.get('steamId'):
        assert app['steamId'].isascii() and app['steamId'].isdecimal() and 'shopfor_'+app['id'] in apps
    assert set(app.get('links', [])) <= apps
    assert set(app.get('routes', [])) <= apps
    if app.get('group') == 'Shops':
        assert set(app['clients']) <= apps and app['url'].startswith('https://')
    if app.get('target'):
        assert app['target'] in {s['id'] for s in catalog['systems']} and app['kind'] == 'Tipp'
    for url in (app.get('url'), app.get('setup'), app.get('linux', {}).get('setup')):
        assert not url or url.startswith('https://')
cartridges = []
for system, titles in [('nes', games()), ('gb', [game()])]:
    for row in titles:
        encoded = base64.b64encode(row['data']).decode('ascii')
        cartridges.append(dict(row, system=system, data=encoded))
center = []
for key, title, description, data in sd_pack.center_modules():
    center.append(dict(id="cart:" + hashlib.sha256(data).hexdigest(), name=title,
                       system="nes", description=description, size=len(data),
                       data=base64.b64encode(data).decode("ascii")))
shots = json.loads(read('retro/screens.json'))
discs = [dict(id=row["id"], name=row["name"], description=row["description"], system=system,
              ext=filename.split(".")[-1], shot=shots[row["id"]])
         for system, row, filename, magic in sd_pack.programs()]
local_shots = json.loads(read('design/games.json'))
preview = read('design/static-preview.html')
for key, data in {**shots, **local_shots}.items():
    preview = preview.replace('{{SHOT_' + key.upper() + '}}', data)
# Artwork may be cached for a private offline build. The source distribution
# contains only catalog product IDs and publisher URLs, never a scraped ROM list.
covers = {}
links = json.loads(read('design/cover-links.json'))
for app in catalog['apps']:
    if app['kind'] == 'Stream':
        pid = app['url'].split('/products/')[1].split('/')[0]
        link,ext = links[pid],'.img'
        assert link.startswith('https://store-images.s-microsoft.com/image/')
    elif app.get('steamId'):
        pid = app['steamId']
        link,ext = f'https://shared.fastly.steamstatic.com/store_item_assets/steam/apps/{pid}/header.jpg','.jpg'
    else:
        continue
    cache = Path('build/covers') / (pid + ext)
    if cache.exists():
        jpg = cache.read_bytes()
        assert len(jpg) < 400000 and jpg.startswith(b'\xff\xd8')
        link = 'data:image/jpeg;base64,' + base64.b64encode(jpg).decode('ascii')
    covers[pid] = link
def home_style():
    """Package one background and one cover atlas for offline use on every device."""
    css = read('design/galaxio.css')
    for key in ('orbit', 'games'):
        data = Path(f'design/galaxio-{key}.jpg').read_bytes()
        assert data.startswith(b'\xff\xd8') and data.endswith(b'\xff\xd9')
        marker = f'galaxio-{key}.jpg'
        assert css.count(marker) == 1
        css = css.replace(marker, 'data:image/jpeg;base64,' + base64.b64encode(data).decode('ascii'))
    return css


tokens = {
    'STATIC_PREVIEW': preview, 'LOCAL_SHOTS': script_json(local_shots), 'UPDATE': read('updates.js'),
    'DISCS': script_json(discs),
    'CHIPGAMES': script_json([row for row, raw in sd_pack.community()]),
    'FONTS': ''.join(fonts()), 'MARK': read('design/mark.svg'), 'TYPE': read('design/type.svg'),
    'ART': poster(), 'STYLES': read('design/theme.css') + '\n' + read('retro/retro.css') + '\n' + read('design/cloud.css') + '\n' + read('design/apps.css') + '\n' + read('design/library.css') + '\n' + read('design/pc.css') + '\n' + read('design/console.css') + '\n' + read('design/controller.css') + '\n' + read('design/quality.css') + '\n' + read('design/artwork.css') + '\n' + read('design/store.css') + '\n' + home_style(),
    'CONTROL': read('retro/controller.js'), 'LOGIC': 'window.ZArtwork='+script_json(covers)+';\n'+read('design/rom-art.js') + '\n' + read('design/artwork.js') + '\n' + read('design/center.js') + '\n' + read('design/store.js') + '\n' + read('design/quality.js') + '\n' + read('design/console.js') + '\n' + read('design/pc.js') + '\n' + read('design/android-pc.js') + '\n' + read('design/library.js') + '\n' + read('design/remote.js') + '\n' + read('design/portal.js') + '\n' + read('design/webplay.js') + '\n' + read('design/browser.js') + '\n' + read('design/media-apps.js') + '\n' + read('design/apps.js') + '\n' + read('main.js'), 'GAME': read('game.js'), 'CATALOG': script_json(catalog),
    'SDPACK': script_json(dict(name=sd_pack.ARCHIVE, data=base64.b64encode(sd_bytes).decode('ascii'))),
    'PORTS': read('retro/sprung.js') + '\n;\n' + read('retro/kurvenwind.js') + '\n;\n' +
             read('retro/bogenbucht.js') + '\n;\n' + read('retro/chip8.js') + '\n;\n' + read('retro/schip-demo.js'),
    'CENTER': script_json(center), 'GAMES': script_json(cartridges), 'PLAYER': cores_script() + '\n;\n' + read('retro/player.js'),
    'NES': '/* ZOCKO modification: source map comment removed from JSNES for offline packaging. */\n' + read('retro/vendor/jsnes.min.js').split('//# sourceMappingURL=')[0],
    'GB': read('retro/vendor/gameboy.js'),
    'LICENSES': markup.escape('\n\n'.join([read('LICENSE'), read('SPIELE.md'), sd_pack.ps2_notice(),
                                           *(read(f) for f in sorted(Path('windows').glob('*.txt'))),
                                           *(read(f) for f in sorted(Path('windows64').glob('*.txt'))),
                                           *(read(f) for f in sorted(Path('third-party').glob('*.txt')))]))
}
html = read('design/layout.html')
for token, value in tokens.items():
    marker = '{{' + token + '}}'
    assert marker in html
    html = html.replace(marker, value)
assert '{{SHOT_' not in html and '{{STATIC_PREVIEW}}' not in html
for dst in ['web', 'android/assets']:
    Path(dst).mkdir(exist_ok=True, parents=True)
    Path(dst, 'index.html').write_text(html, encoding="utf-8")
Path('android/assets/catalog.json').write_bytes(Path('linux/catalog.json').read_bytes())
# Android exports only this fixed asset through the system's Save As dialog.
Path('android/assets/starter.zip').write_bytes(sd_bytes)
Path('web/starter.zip').write_bytes(sd_bytes)
