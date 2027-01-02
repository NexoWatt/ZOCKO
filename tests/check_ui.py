"""Integration with Chromium, the real local Linux HTTP service and a mocked Android bridge."""
import sys, threading, os
from pathlib import Path
from unittest.mock import patch
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'linux'))
import launcher
from threading import Thread
mock = """
window.lastStart=[]; window.connected=true;window.Pad={
 apps(){return JSON.stringify({platform:'android',apps:[{id:'pkg:org.test.local',name:'Beispiel'},{id:'pkg:com.limelight',name:'Moonlight'},{name:'<script>bad()</script>',id:'pkg:org.test.untrusted'}]})},
 launch(id){window.lastStart.push(id);return id!=='retroarch'},
 status(){return JSON.stringify({battery:82,online:connected,charging:false})}, exit(){window.closedByTest=true}
};
"""
def test():
    with sync_playwright() as pw:
        browser=pw.chromium.launch(**({'executable_path':os.environ['ZOCKO_CHROMIUM']} if 'ZOCKO_CHROMIUM' in os.environ else {}))
        p=browser.new_page(viewport={'width':800,'height':360},has_touch=True,device_scale_factor=3)
        p.set_default_timeout(3900)
        err=[]
        p.on('pageerror',lambda e:err.append(str(e)))
        p.on('console',lambda msg:err.append(msg.text) if msg.type=='error' else None)
        # The launcher must work without a live game-cover service. This test
        # validates UI actions only. check_artwork.py checks catalog associations.
        def artwork(route):
            if route.request.resource_type == 'image':
                return route.fulfill(content_type='image/svg+xml',
                    body='<svg xmlns="http://www.w3.org/2000/svg" width="460" height="215"/>')
            route.continue_()
        p.route('https://store-images.s-microsoft.com/image/**', artwork)
        p.route('https://shared.fastly.steamstatic.com/store_item_assets/**', artwork)
        def tap(action):p.locator('[data-action="'+action+'"]').first.tap()
        def key(k):p.evaluate('(k)=>{window.padKey(k);window.padKeyUp(k)}',k)
        url=(ROOT/'web/index.html').as_uri()
        p.goto(url);p.wait_for_timeout(300)
        library = p.locator('.hero .main[data-action="page:1"]')
        remote = p.locator('.hero [data-action="page:5"]')
        jet = p.locator('#book-grid [data-item="jet"]')
        assert library.is_visible() and 'Bibliothek' in library.inner_text()
        assert remote.is_visible() and 'Remote Play' in remote.inner_text()
        assert not p.locator('.console-top [data-item="jet"], .hero .fav').count()
        assert 'jetstrom' not in p.locator('.hero').inner_text().casefold()
        assert library.evaluate("b=>b.classList.contains('sel')")
        key('right')
        assert remote.evaluate("b=>b.classList.contains('sel')")
        # The top navigation and the home banner have identical page actions.
        # Refreshing the device must preserve the selected button in the banner.
        previous = remote.element_handle()
        p.evaluate('padResume()')
        previous.wait_for_element_state('hidden')
        assert remote.evaluate("b=>b.classList.contains('sel')")
        key('a')
        assert p.locator('#tabs .active[data-action="page:5"]').is_visible()
        key('b')
        library.tap()
        assert p.locator('#tabs .active[data-action="page:1"]').is_visible()
        assert jet.count()==1
        jet.tap()
        assert p.locator('#jetstrom-flight').get_attribute('data-mode')=='ready'
        p.touchscreen.tap(482,298)
        p.wait_for_timeout(90)
        assert p.locator('#jetstrom-flight').get_attribute('data-mode')=='flight'
        p.touchscreen.tap(195,202)
        key('b')
        assert p.locator('#jetstrom-flight').get_attribute('data-mode')=='pause'
        key('b');assert not p.locator('canvas').count()
        assert 'Bibliothek' in p.inner_text('.section h2')
        assert jet.evaluate("b=>b.classList.contains('sel')")
        key('x')
        assert jet.locator('.star').is_visible()
        p.get_by_text('Lokal',exact=True).first.tap()
        assert p.locator('.grid .tile').count()==19
        assert p.locator('.grid [data-item^="demo:"]').count()==18
        key('b')
        p.reload();p.wait_for_timeout(300)
        assert not p.locator('.console-top [data-item="jet"], .hero .fav').count()
        assert 'jetstrom' not in p.locator('.hero').inner_text().casefold()
        key('y')
        assert jet.locator('.star').is_visible()
        p.add_init_script("if (location.protocol==='file:'){ "+mock+" }");p.reload();p.evaluate('padResume()');p.wait_for_timeout(240)
        assert '82%' in p.inner_text('#battery')
        tap('page:2');tap('cloud:0')
        p.locator('[data-item="luna"]').first.tap()
        assert p.evaluate('lastStart')==['luna']
        p.evaluate('window.connected=false');p.locator('[data-item="luna"]').first.tap()
        assert 'Keine Verbindung' in p.inner_text('#popup');key('b')
        p.evaluate('window.connected=true')
        tap('page:1')
        assert not p.locator('[data-item^="pkg:"]').count()
        assert p.locator('.grid script').count()==0
        assert p.locator('[data-item="moonlight"]').count()==0
        assert p.locator('[data-item="retroarch"]').count()==0
        tap('page:3');tap('device');assert 'Android' in p.inner_text('.facts');tap('dismiss')
        tap('test');key('left');assert 'Links' in p.inner_text('.testkey');key('b')
        tap('reset');tap('clear');key('y');assert p.locator('.empty').is_visible()
        key('b');key('down');key('x');assert p.evaluate('JSON.parse(localStorage.getItem("zocko.favorites")).length')==1
        for w,h in [(800,360),(960,432),(1280,720),(864,389),(640,360),(390,844)]:
            p.set_viewport_size(dict(width=w,height=h))
            assert p.evaluate("document.documentElement.scrollWidth <= innerWidth+1")
            if w>h:
                # The TV row fills the first view. Provider recommendations
                # are reached by scrolling the stage, never the outer screen.
                assert p.evaluate("""() => {
                    const stage=document.querySelector('#stage'), tiles=stage.querySelector('.tiles');
                    stage.scrollTop=0;
                    const first=[...stage.querySelectorAll('.console-top button')].every(b=>{
                        const r=b.getBoundingClientRect();
                        return r.height>0 && r.bottom<=innerHeight+1 && r.top>=-1;
                    });
                    stage.scrollTop=stage.scrollHeight;
                    const r=tiles.getBoundingClientRect();
                    stage.scrollTop=0;
                    return first && r.top>=0 && r.height>0 && r.bottom<=innerHeight+1;
                }"""), (w,h)
            assert p.locator('h1').is_visible()
            assert library.is_visible() and remote.is_visible()
        print('OK · touch/game, pause, controls, favorites, persistence, screen sizes and simulated Android bridge')
        with launcher.Server(port=0) as s,patch.object(launcher,'command',return_value=['test']),patch.object(launcher,'launch') as launch:
            th=Thread(target=s.serve_forever,daemon=True);th.start()
            s.update.check=lambda beta=False:dict(ok=True,state="none",version="",format="")
            p.goto(s.origin+s.session);p.wait_for_timeout(300)
            tap('page:3'); assert 'Linux' in p.inner_text('.section')
            tap('page:3');tap('screen');tap('screen-web')
            tap('page:2');tap('cloud:0');p.locator('[data-item="xbox"]').tap()
            p.wait_for_timeout(200)
            launch.assert_called_once_with(['test'])
            tap('page:3');tap('leave');tap('quit');p.wait_for_timeout(180)
            assert s.stop_requested.is_set()
            s.shutdown();th.join()
        assert not err,err
        print('OK · Linux kiosk, HTTP routing, simulated command execution, shutdown and browser console')
        browser.close()
if __name__=='__main__':test()
