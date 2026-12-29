"""Integration with Linux's real scan and dispatch, plus Android's in-app boundary."""
import json
import os
import sys
import tempfile
import threading
from pathlib import Path
from unittest.mock import patch

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'linux'))
import launcher


def test(p, root):
    errors = []
    p.on('pageerror', lambda error: errors.append(str(error)))
    p.set_default_timeout(4800)

    def action(name):
        p.locator('[data-action="' + name + '"]').first.tap()

    def title(key):
        p.locator('[data-item="' + key + '"]').first.tap()

    def preferred():
        return p.locator('#popup .actions button').first.get_attribute('data-action')

    def request(body):
        return p.evaluate("""async body=>(await fetch('api/rom',{method:'POST',
          headers:{'Content-Type':'application/json'},body:JSON.stringify(body)})).status""", body)

    # Real file scanner and route handling, mocked executable discovery/launch only.
    games, cores = root / 'ROMs', root / 'cores'
    cores.mkdir()
    (games / 'gb').mkdir(parents=True)
    (games / 'gb' / 'Katze.gb').write_bytes(b'fixture')
    (games / 'super-chip').mkdir()
    (games / 'super-chip' / 'Bild.sc8').write_bytes(bytes.fromhex('00ff00e01200'))
    (games / 'chip8').mkdir()
    bad = games / 'chip8' / 'gross.ch8'
    bad.write_bytes(bytes(3585))
    try:
        launcher.read_cart(games, bad.relative_to(games))
    except ValueError:
        pass
    else:
        raise AssertionError('Oversized CHIP file accepted')
    bad.unlink()
    for core in ('gambatte', 'sameboy', 'not_a_core'):
        (cores / (core + '_libretro.so')).touch()

    def fixture(app):
        return ['/fixture/' + app] if app in ('retroarch', 'mgba') else None

    with patch.object(launcher, 'ROM_HOME', games), patch.object(launcher, 'core_paths', return_value=[cores]), \
            patch.object(launcher, 'native_command', side_effect=fixture), patch.object(launcher, 'launch') as launch, \
            launcher.Server(port=0, config=root / 'sd.json') as server:
        server.update.check = lambda beta=False: dict(ok=True, state='none', version='', format='')
        th = threading.Thread(target=server.serve_forever, daemon=True)
        th.start()
        try:
            p.goto(server.origin + server.session)
            p.wait_for_selector('[data-action="retro:tab:0"].active')
            # Wait for the first native scan instead of relying on timer delays.
            card = p.locator('[data-system="gb"][data-item^="rom:"]')
            game = card.get_attribute('data-item')
            api = p.evaluate("async ()=>(await fetch('api/apps')).json()")
            reported = next(a for a in api['apps'] if a['id'] == 'retroarch')
            assert set(reported['cores']) == {'gambatte', 'sameboy'}
            assert str(cores) not in json.dumps(api)
            for core in ('../gambatte', 'gambatte_libretro.so', 'not_a_core', 'snes9x', 'mgba'):
                assert request({'id': game, 'emulator': 'retroarch', 'core': core}) == 400
            assert request({'id': game, 'emulator': 'mgba', 'core': 'gambatte'}) == 400
            launch.assert_not_called()
            # SD-style SUPER-CHIP loads inside the integrated player.
            p.locator('[data-system="schip"][data-item^="rom:"]').tap()
            p.wait_for_selector('#console>canvas')
            assert p.locator('#popup').is_hidden()
            p.locator('[data-fn="quit"]').first.tap()
            action('retro:tab:2')
            assert 'Game Boy' in p.inner_text('.sysgrid') and 'RetroArch' not in p.inner_text('.sysgrid')
            assert p.locator('[data-action="retro:system:gb"]').count()==1
            action('retro:system:gb')
            assert 'Katze' in p.inner_text('#popup') and 'Bild.sc8' not in p.inner_text('#popup')
            launch.assert_not_called()
            p.evaluate("padKey('b');padKeyUp('b')")
            action('retro:tab:1')
            action('retro:system:gb')
            assert 'Game Boy' in p.inner_text('#popup') and not any(x in p.inner_text('#popup') for x in ('gambatte','sameboy','RetroArch','mGBA'))
            action('retro:emulator:gb')
            action('retro:prefer:mgba:gb')
            action('dismiss')
            action('retro:tab:0')
            action('retro:options:' + game)
            assert preferred() == 'retro:via:mgba:' + game
            action('retro:emulator:' + game)
            action('retro:prefer:retroarch@sameboy:' + game)
            assert preferred() == 'retro:via:retroarch@sameboy:' + game
            launch.assert_not_called()
            # One tap after reload must use the game's core, even though
            # mGBA is the system default and the built-in player is available.
            p.reload()
            with p.expect_response(server.origin + server.session + 'api/rom') as started:
                title(game)
            assert started.value.status == 200
            assert started.value.request.post_data_json == {
                'id': game, 'emulator': 'retroarch', 'core': 'sameboy'}
            assert p.locator('#popup').is_hidden()
            launch.assert_called_once_with(['/fixture/retroarch', '-L', str(cores / 'sameboy_libretro.so'),
                                            str(games / 'gb' / 'Katze.gb')])
            # Removing a core disables stale choices and restores the system preference.
            (cores / 'sameboy_libretro.so').unlink()
            action('retro:tab:2')
            action('retro:scan')
            p.locator('#toast').filter(has_text='Konsolen neu geprüft').wait_for()
            action('retro:tab:0')
            action('retro:options:' + game)
            assert preferred() == 'retro:via:mgba:' + game
            assert not p.locator('[data-action*="sameboy"]').count()
            action('retro:emulator:' + game)
            action('retro:prefer:auto:' + game)
            assert preferred() == 'retro:via:mgba:' + game
            print('OK · Linux core detection, validated launch, per-game preferences, fallback and SUPER-CHIP')
        finally:
            server.shutdown()
            th.join()

    p.add_init_script("""window.dispatched=[];
       window.Pad={apps:()=>JSON.stringify({platform:'android',apps:[{id:'pkg:com.retroarch'}],
           hardware:{model:'Android',arch:'arm64'}, games:[{id:'rom:aa',name:'Retro',source:'sd',
           system:'chip8',internal:true,ext:'ch8'}]}),
       cart:id=>ZChipGames[0].data,
       launch:id=>dispatched.push(id),play:(id,app)=>dispatched.push(app),
       status:()=>JSON.stringify({online:true,battery:80})};""")
    p.goto((ROOT / 'web/index.html').as_uri())
    p.wait_for_selector('[data-action="retro:tab:0"].active')
    title('rom:aa')
    p.wait_for_selector('#console>canvas')
    p.locator('[data-fn="quit"]').first.tap()
    action('retro:tab:2')
    assert p.locator('.system-card').count() == 9
    action('retro:tab:1')
    action('retro:system:psx')
    assert 'Nur Katalog' in p.inner_text('#popup')
    assert not p.locator('#popup [data-action^="retro:launch:"]').count()
    p.locator('#popup [data-action="retro:tab:2"]').tap()
    assert p.locator('.system-card').count() == 9
    assert not p.evaluate('dispatched')
    assert not errors, errors
    print('OK · Android mock only exposes built-in emulators and plays SD CHIP-8 directly')


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as work, sync_playwright() as pw:
        exe = os.environ.get('ZOCKO_CHROMIUM')
        browser = pw.chromium.launch(**({'executable_path': exe} if exe else {}))
        test(browser.new_page(viewport={'width': 820, 'height': 380}, has_touch=True), Path(work))
        browser.close()
