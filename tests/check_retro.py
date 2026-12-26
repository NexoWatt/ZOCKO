"""Integration checks with the real local UI, bundled cartridges and Linux server."""
from pathlib import Path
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
    with ZipFile(archive) as z:
        assert len([n for n in z.namelist() if n.endswith('/')]) == 54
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
        p.goto(url)
        p.wait_for_timeout(350)
        pad('r'); pad('r')
        p.wait_for_selector('.cover canvas')
        assert p.locator('.cover').count() == 4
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
        action('retro:tab:1')
        assert p.locator('.system-card').count() == 54
        p.locator('#retro-search').fill('z64')
        assert p.locator('.system-card').count() == 1
        action('retro:system:n64')
        assert 'M64Plus FZ' in p.inner_text('#popup')
        action('dismiss'); action('retro:tab:0')
        action('retro:add')
        with p.expect_file_chooser() as picker:
            action('retro:import:all')
        picker.value.set_files([str(card/'nes/mondkurier.nes'), str(card/'gb/lichtspur.gb')])
        p.wait_for_selector('[data-item^="cart:"]')
        assert p.locator('[data-item^="cart:"]').count()==2
        p.reload(); p.wait_for_timeout(320); action('page:4')
        tap('[data-item^="cart:"]')
        tap('[data-action^="retro:play:"]')
        visible();tap('[data-fn="quit"]')
        tap('[data-item^="cart:"]')
        tap('[data-action^="retro:forget:"]');tap('[data-action^="retro:confirm:"]')
        until("""document.querySelectorAll('[data-item^="cart:"]').length===1""")
        action('retro:add')
        with p.expect_file_chooser() as picker:
            action('retro:import:all')
        picker.value.set_files({'name':'test.nes','mimeType':'application/octet-stream','buffer':b'INVALID'})
        p.wait_for_selector('#popup .dialog')
        assert '0 von 1' in p.inner_text('#popup')
        action('dismiss')
        print('OK · system library, search, import, persistence, invalid cartridge and removal')
        p.add_init_script("if(location.protocol==='file:'){"+ANDROID+"}")
        p.reload();p.wait_for_timeout(320)
        action('page:5')
        for name in ['chiaki','xboxremote']:
            item(name)
        action('page:2')
        for name in ['xbox','geforcenow','luna','boosteroid','shadow','antstream']:
            item(name)
        assert p.evaluate('lastStart') == ['chiaki','xboxremote','xbox','geforcenow','luna','boosteroid','shadow','antstream']
        action('page:4')
        for i,em in enumerate(['duckstation','m64plus','playps2'],1):
            uid='rom:0'+str(i)
            item(uid)
            assert not p.locator('#popup b').count()
            action('retro:via:'+em+':'+uid)
            assert p.evaluate('lastStart.at(-1)') == uid+'/'+em
        item('rom:04');action('retro:play:rom:04');visible();tap('[data-fn="quit"]')
        action('page:3');action('mapping');action('pad:start')
        pad('x');pad('y');action('pad:finish');action('pad:save')
        action('page:0');pad('x')
        assert p.locator('#jetstrom-flight').count()==1
        pad('y')
        assert not p.locator('#jetstrom-flight').count()
        print('OK · Android mock, PS1/2, N64, SD game, cloud and remote dispatch, remapping')
        with patch.object(launcher,'ROM_HOME',tmp/'no-local'),launcher.Server(port=0,config=config) as server:
            th=threading.Thread(target=server.serve_forever,daemon=True);th.start()
            try:
                p.goto(server.origin+server.session)
                p.wait_for_timeout(300);action('page:4')
                until("""document.querySelectorAll('[data-item^="rom:"]').length===4""")
                for i in range(4):
                    p.locator('[data-item^="rom:"]').nth(i).tap()
                    tap('[data-action^="retro:play:"]');visible();tap('[data-fn="quit"]')
                action('retro:card');action('retro:sd:unlink');action('retro:sd:disconnect')
                until("""document.querySelectorAll('[data-item^="rom:"]').length===0""")
                assert (card/'gb/lichtspur.gb').is_file()
                print('OK · all four cartridges played via Linux SD service, linked folder safely removed')
            finally:
                server.shutdown();th.join()
        assert not tests,tests
        browser.close()


if __name__=='__main__':
    with tempfile.TemporaryDirectory() as work:
        check(Path(work))
