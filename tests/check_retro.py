"""Integration checks with the real local UI, bundled cartridges and Linux server."""
from pathlib import Path
import hashlib
import os
import sys
import tempfile
import threading
from unittest.mock import patch
from zipfile import ZipFile
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'linux'), str(ROOT / 'packaging-tools')]
import launcher
import sd_pack

ANDROID = """
window.lastStart=[];
window.Pad={
 status:()=>JSON.stringify({online:true,battery:54}),
 apps:()=>JSON.stringify({platform:'android',apps:[
   {id:'pkg:com.nintendo.zara',name:'Super Mario Run'},
   {id:'pkg:com.playstation.remoteplay',name:'PS Remote Play'},
   {id:'pkg:com.github.stenzek.duckstation',name:'DuckStation'},
   {id:'pkg:org.mupen64plusae.v3.fzurita',name:'M64Plus FZ'},
   {id:'pkg:com.virtualapplications.play',name:'Play!'}],
   games:[{id:'rom:01',name:'<b>Disc</b>',system:'psx',source:'sd'},
     {id:'rom:02',name:'N64 Datei',system:'n64',source:'sd'},
     {id:'rom:03',name:'PS2 Datei',system:'ps2',source:'sd'},
     {id:'rom:04',name:'NES Datei',system:'nes',source:'sd'}],
   sd:{connected:true,count:4,busy:false}}),
 launch:id=>{lastStart.push(id);return true},
 cart:id=>id==='rom:04'?ZGames[0].data:'',
 play:(id,app)=>{lastStart.push(id+'/'+app);return true}
};
"""

def check(tmp):
    archive = sd_pack.build(tmp)
    assert archive.read_bytes()==(ROOT/'web/starter.zip').read_bytes()==(ROOT/'android/assets/starter.zip').read_bytes()
    with ZipFile(archive) as z:
        assert len([n for n in z.namelist() if n.endswith(('.ch8','.exe','.elf','.nes','.gb'))])==20
        for line in z.read('ZOCKO/SHA256SUMS').decode().splitlines():
            digest,name=line.split('  ',1)
            assert hashlib.sha256(z.read('ZOCKO/'+name)).hexdigest()==digest
        assert len([n for n in z.namelist() if n.endswith('/')]) == 56
        z.extractall(tmp)
    card = tmp / 'ZOCKO' / 'ROMs'
    config = tmp / 'local' / 'sd.json'
    launcher.save_folder(config, card)
    tests = []
    with sync_playwright() as pw:
        exe = os.environ.get('ZOCKO_CHROMIUM')
        browser = pw.chromium.launch(**({'executable_path': exe} if exe else {}))
        p = browser.new_page(viewport={'width': 840, 'height': 390}, has_touch=True)
        p.set_default_timeout(6000)
        p.on('pageerror', lambda e: tests.append(str(e)))
        p.on('console', lambda m: tests.append(m.text) if m.type == 'error' else None)

        # Cover CDN availability is independent of cartridge loading. Leave local
        # image requests and the real Linux API untouched, report other traffic.
        def cover(route):
            request = route.request
            if request.resource_type == 'image' and request.url.startswith((
                    'https://store-images.s-microsoft.com/image/',
                    'https://shared.fastly.steamstatic.com/store_item_assets/')):
                return route.fulfill(content_type='image/svg+xml',
                    body='<svg xmlns="http://www.w3.org/2000/svg" width="460" height="215"/>')
            tests.append('Unexpected external request: ' + request.url)
            route.abort()

        p.route('https://**/*', cover)

        def tap(selector):
            p.locator(selector).first.tap()

        def action(name):
            tap('[data-action="'+name+'"]')

        def item(name):
            tap('[data-item="'+name+'"]')

        def pad(key):
            p.evaluate('k=>{window.padKey(k,"android:1");window.padKeyUp(k,"android:1")}', key)

        def until(condition):
            for _ in range(120):
                if p.evaluate(condition):
                    return
                p.wait_for_timeout(50)
            raise AssertionError((condition,p.inner_text('body')[:600],tests))

        def visible():
            until("""()=>{
              const c=document.querySelector('#console>canvas');
              if(!c)return false;
              const a=c.getContext('2d').getImageData(0,0,c.width,c.height).data;
              return new Set(new Uint32Array(a.buffer)).size>=3;
            }""")

        url = (ROOT / 'web/index.html').as_uri()
        p.goto(url+'#start/pc')
        p.wait_for_timeout(350)
        pad('r'); pad('r')
        p.wait_for_selector('.cover canvas')
        assert p.locator('.cover').count() == 22
        pad('a')
        visible()
        # Two simultaneous sources. A touch release must not clear an active pad.
        p.evaluate('padKey("right","android:1")')
        tap('[data-key="a"]')
        assert p.locator('[data-key="right"]').evaluate("b=>b.classList.contains('lit')")
        p.evaluate('padKeyUp("right","android:1")')
        # A sliding thumb can hold two directions. Releasing it must clear both.
        zone = p.locator('.arrows').bounding_box()
        x, y = zone['x'], zone['y']
        w, h = zone['width'], zone['height']
        p.mouse.move(x+w*.16, y+h*.5); p.mouse.down()
        p.mouse.move(x+w*.19, y+h*.17)
        assert p.locator('.arrows .lit').count() == 2
        p.mouse.up()
        assert p.locator('.arrows .lit').count() == 0
        p.keyboard.press('Escape')
        tap('[data-fn="save"]')
        until("document.querySelector('.pausepanel small').textContent.includes('gespeichert')")
        tap('[data-fn="load"]')
        until("document.querySelector('.pausepanel').hidden")
        pad('l'); pad('left'); pad('a')
        assert p.locator('#console').count() == 0
        for name in ['mondkurier','tiefenlot','dachfunk','lichtspur']:
            item('demo:'+name)
            visible()
            tap('[data-key="right"]')
            p.wait_for_timeout(120)
            pad('a')
            tap('[data-fn="quit"]')
        print('OK · four emulated games, gamepad and touch together, NES save and restore')
        for name in ['wolkensaat','kurvenwind','bogenbucht']:
            item('demo:'+name)
            visible()
            assert p.locator('#console>canvas').evaluate('c=>c.width===384 && c.height===240')
            tap('[data-key="a"]')
            pad('right')
            pad('l')
            assert not p.locator('[data-fn="save"]').count()
            tap('[data-fn="resume"]')
            tap('[data-fn="quit"]')
        until("document.querySelectorAll('.c8-games canvas').length===11")
        for key in p.evaluate("window.ZChipGames.map(x=>x.id)"):
            item('demo:chip8:'+key)
            until("document.querySelector('#console>canvas')!==null")
            p.wait_for_timeout(145)
            pad('a')
            pad('right')
            pad('start')
            pad('l')
            assert 'CC0' in p.inner_text('.pausepanel p')
            tap('.pausepanel [data-fn="quit"]')
        action('retro:starter')
        with p.expect_download() as downloading:
            action('retro:export')
        assert downloading.value.path().read_bytes()==archive.read_bytes()
        print('OK · three original games, 10 CHIP-8 titles and byte-identical exported pack')
        action('page:6')
        assert 'Retro Store' in p.inner_text('.section h2')
        assert p.locator('.store-release').count() == 12
        action('retro:group:3D-Klassiker')
        assert p.locator('.store-release').count() == 3
        p.locator('#retro-search').fill('Tomb Raider')
        assert p.locator('.store-release').count() == 1
        item('classic_raider')
        assert 'Erweiterungen' in p.inner_text('#popup')
        action('dismiss')
        action('page:4')
        action('retro:tab:1')
        assert p.locator('.system-card').count() == 56
        p.locator('#retro-search').fill('z64')
        assert p.locator('.system-card').count() == 1
        action('retro:system:n64')
        assert 'Nintendo 64' in p.inner_text('#popup') and 'RetroArch' not in p.inner_text('#popup')
        action('dismiss'); action('retro:tab:0')
        action('retro:add')
        with p.expect_file_chooser() as picker:
            action('retro:import:all')
        picker.value.set_files([str(card/'nes/mondkurier.nes'), str(card/'gb/lichtspur.gb')])
        p.wait_for_selector('[data-item^="cart:"]')
        assert p.locator('[data-item^="cart:"]').count()==2
        p.reload(); p.wait_for_timeout(320); action('page:4')
        cart = p.locator('#rom-grid [data-item^="cart:"]').first.get_attribute('data-item')
        item(cart)
        visible()
        assert p.locator('#popup').is_hidden()
        tap('[data-fn="quit"]')
        action('retro:options:'+cart)
        assert p.locator('[data-action="retro:play:'+cart+'"]').is_visible()
        action('retro:forget:'+cart);action('retro:confirm:'+cart)
        until("""document.querySelectorAll('[data-item^="cart:"]').length===1""")
        assert not p.locator('[data-item="'+cart+'"]').count()
        action('retro:add')
        with p.expect_file_chooser() as picker:
            action('retro:import:all')
        picker.value.set_files({'name':'test.nes','mimeType':'application/octet-stream','buffer':b'INVALID'})
        p.wait_for_selector('#popup .dialog')
        assert '0 von 1' in p.inner_text('#popup')
        action('dismiss')
        print('OK · system library, search, import, persistence, invalid cartridge and removal')
        p.add_init_script("if(location.protocol==='file:'){"+ANDROID+"}")
        p.reload()
        p.wait_for_selector('#rom-grid [data-item="rom:04"]')
        assert p.locator('[data-action="retro:tab:0"].active').is_visible()
        action('retro:tab:3')
        action('retro:group:Shops')
        shops=['shop_'+key for key in ('ps','xbox','steam','epic','gog')]
        assert p.locator('.store-shop').count()==len(shops)
        assert 'Nintendo' not in p.inner_text('.store-grid')
        for shop in shops:
            item(shop)
            assert 'Zum Shop' in p.inner_text('#popup')
            assert 'Kauf und Anmeldung' in p.inner_text('#popup')
            action('retro:source:'+shop)
        assert p.evaluate('lastStart.splice(0)')==shops
        for game,entry in [('shop_xbox','xbox_owned'),('shop_steam','nvidia_games'),('shop_epic','nvidia_games'),('shop_gog','nvidia_games'),('shop_ps','ps_pc')]:
            item(game)
            buttons=p.locator('#popup button')
            # Steam now puts account access first. Retain the first streaming
            # destination and verify that account access doesn't launch a game.
            if game=='shop_steam':
                assert buttons.first.get_attribute('data-action')=='book:steam'
                action('book:steam')
                assert p.locator('[data-action="retro:launch:steam_login"]').is_visible()
                assert p.evaluate('lastStart.length')==0
                action('dismiss')
                item(game)
            assert buttons.nth(1 if game=='shop_steam' else 0).get_attribute('data-action')=='retro:launch:'+entry
            action('retro:launch:'+entry)
            assert p.evaluate('lastStart.splice(0)')==[entry]
        item('shop_epic')
        action('retro:launch:boosteroid')
        assert p.evaluate('lastStart.splice(0)')==['boosteroid']
        item('shop_ps')
        assert not p.locator('[data-action="retro:launch:chiaki"]').count()
        action('dismiss')
        action('retro:group:Arcade')
        item('classic_slug')
        assert 'Android' in p.inner_text('#popup')
        action('retro:launch:gogfor_classic_slug')
        assert p.evaluate('lastStart.splice(0)') == ['gogfor_classic_slug']
        action('retro:tab:0')
        action('page:5')
        assert not p.locator('[data-item="chiaki"]').count()
        item('xboxremote')
        action('page:2')
        action('cloud:1')
        p.locator('#cloud-search').fill('GTA VI')
        assert 'nicht bestätigt' in p.inner_text('#cloud-grid')
        action('cloud:gta')
        assert 'Smart-TVs' in p.inner_text('#popup')
        action('dismiss')
        p.locator('#cloud-search').fill('Forza')
        item('stream_forza')
        assert not p.locator('#popup').is_visible()
        assert p.evaluate('lastStart.pop()')=='stream_forza'
        action('cloud:2')
        item('xbox_owned')
        assert p.evaluate('lastStart.pop()')=='xbox_owned'
        action('cloud:0')
        for name in ['xbox','geforcenow','luna','boosteroid','shadow']:
            item(name)
        assert p.evaluate('lastStart') == ['xboxremote','xbox','geforcenow','luna','boosteroid','shadow']
        action('page:4')
        # Catalog-only titles never open external apps on Android, even if a legacy
        # bridge advertises compatible apps or supplies markup in a game name.
        p.evaluate("lastStart.splice(0)")
        assert not p.locator('[data-item^="pack:"]').count()
        for i in [1,2,3]:
            item('rom:0'+str(i))
            assert 'Nur Katalog' in p.inner_text('#popup')
            assert not p.locator('#popup b, #popup [data-action^="retro:via:"]').count()
            action('dismiss')
        assert not p.evaluate('lastStart')
        item('rom:04');visible();tap('[data-fn="quit"]')
        action('page:3');action('mapping');action('pad:start')
        pad('x');pad('y');action('pad:finish');action('pad:save')
        action('page:0')
        assert p.locator('.hero .main.sel[data-action="page:1"]').is_visible()
        pad('x')
        assert p.locator('#tabs .active[data-action="page:1"]').is_visible()
        assert not p.locator('#jetstrom-flight').count()
        p.locator('#book-search').fill('Jetstrom')
        p.keyboard.press('Enter')
        assert p.locator('#book-grid [data-item="jet"].sel').is_visible()
        pad('x')
        assert p.locator('#jetstrom-flight').count()==1
        pad('y')
        assert not p.locator('#jetstrom-flight').count()
        print('OK · Android mock, catalog-only PS1/2 and N64, SD game, cloud and remote dispatch, remapping')
        with patch.object(launcher,'ROM_HOME',tmp/'no-local'),launcher.Server(port=0,config=config) as server:
            th=threading.Thread(target=server.serve_forever,daemon=True);th.start()
            try:
                server.update.check=lambda beta=False:dict(ok=True,state='none',version='',format='')
                p.goto(server.origin+server.session)
                p.wait_for_selector('[data-action="retro:tab:0"].active')
                until("""document.querySelectorAll('[data-item^="rom:"]').length===20""")
                cartridges = p.locator('[data-item^="rom:"]:is([data-system="gb"],[data-system="nes"])')
                assert cartridges.count() == 6
                for i in range(6):
                    cartridges.nth(i).tap()
                    visible();tap('[data-fn="quit"]')
                for i in range(10):
                    p.locator('[data-item^="rom:"][data-system="chip8"]').nth(i).tap()
                    until("document.querySelector('#console>canvas')!==null")
                    pad('l')
                    assert 'CC0' in p.inner_text('.pausepanel p')
                    tap('.pausepanel [data-fn="quit"]')
                action('retro:card');action('retro:sd:unlink');action('retro:sd:disconnect')
                until("""document.querySelectorAll('[data-item^="rom:"]').length===0""")
                assert (card/'gb/lichtspur.gb').is_file()
                print('OK · all 16 internal cartridges via Linux SD service, linked folder safely removed')
            finally:
                server.shutdown();th.join()
        assert not tests,tests
        browser.close()


if __name__=='__main__':
    with tempfile.TemporaryDirectory() as work:
        check(Path(work))
