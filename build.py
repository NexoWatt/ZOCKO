"""One offline frontend for Android, the standalone document and Linux."""
import base64
import html as markup
import json
import os
import sys
import tempfile
from pathlib import Path
from design.art import poster
from retro.homebrew import games
from retro.gbhome import game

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
    if app.get('playId'):
        assert 'playfor_'+app['id'] in apps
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
shots = json.loads(read('retro/screens.json'))
discs = [dict(id=row["id"], name=row["name"], description=row["description"], system=system,
              ext=filename.split(".")[-1], shot=shots[row["id"]])
         for system, row, filename, magic in sd_pack.programs()]
local_shots = json.loads(read('design/games.json'))
preview = read('design/static-preview.html')
for key, data in {**shots, **local_shots}.items():
    preview = preview.replace('{{SHOT_' + key.upper() + '}}', data)
tokens = {
    'STATIC_PREVIEW': preview, 'LOCAL_SHOTS': script_json(local_shots), 'UPDATE': read('updates.js'),
    'DISCS': script_json(discs),
    'CHIPGAMES': script_json([row for row, raw in sd_pack.community()]),
    'FONTS': ''.join(fonts()), 'MARK': read('design/mark.svg'), 'TYPE': read('design/type.svg'),
    'ART': poster(), 'STYLES': read('design/theme.css') + '\n' + read('retro/retro.css') + '\n' + read('design/cloud.css') + '\n' + read('design/apps.css') + '\n' + read('design/library.css') + '\n' + read('design/pc.css') + '\n' + read('design/console.css') + '\n' + read('design/controller.css') + '\n' + read('design/quality.css'),
    'CONTROL': read('retro/controller.js'), 'LOGIC': read('design/quality.js') + '\n' + read('design/console.js') + '\n' + read('design/pc.js') + '\n' + read('design/android-pc.js') + '\n' + read('design/library.js') + '\n' + read('design/apps.js') + '\n' + read('main.js'), 'GAME': read('game.js'), 'CATALOG': script_json(catalog),
    'SDPACK': script_json(dict(name=sd_pack.ARCHIVE, data=base64.b64encode(sd_bytes).decode('ascii'))),
    'PORTS': read('retro/sprung.js') + '\n;\n' + read('retro/kurvenwind.js') + '\n;\n' +
             read('retro/bogenbucht.js') + '\n;\n' + read('retro/chip8.js') + '\n;\n' + read('retro/schip-demo.js'),
    'GAMES': script_json(cartridges), 'PLAYER': read('retro/player.js'),
    'NES': '/* ZOCKO modification: source map comment removed from JSNES for offline packaging. */\n' + read('retro/vendor/jsnes.min.js').split('//# sourceMappingURL=')[0],
    'GB': read('retro/vendor/gameboy.js'),
    'LICENSES': markup.escape('\n\n'.join([read('LICENSE'), read('SPIELE.md'), sd_pack.ps2_notice(),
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
