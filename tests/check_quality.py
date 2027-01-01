"""Gameplay profiles, local performance records, routing and HTTP timing UI."""
import os
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "os/menu"))
from ui_probe import configure_waits

url=(ROOT/'web/index.html').as_uri()
with sync_playwright() as pw:
    path=os.getenv('ZOCKO_CHROMIUM')
    b=pw.chromium.launch(**({'executable_path':path} if path else {}))
    p=b.new_page(viewport={'width':880,'height':390},has_touch=True)
    probe = configure_waits(p, timeout=4000)
    errors=[]
    p.on('pageerror',lambda e: errors.append(e.stack))
    def tap(key):
        p.locator('[data-action="'+key+'"]').first.tap()
    def mode(game=''):
        return p.evaluate("id=>ZockoQuality.settings(id).mode",game)
    p.add_init_script("""if(location.protocol==='file:'){
      window.batt=81;window.thermal=0;window.net=true;window.requests=[];window.Pad={
        status:()=>JSON.stringify({online:net,battery:batt,charging:false,thermal}),
        apps:()=>JSON.stringify({platform:'android',apps:[],hardware:{arch:'arm64',model:'RP6',ramMiB:11444,refresh:120}}),
        probe(){requests.push('probe');setTimeout(()=>ZockoQuality.probeResult([10,20,30,40,50,-1]),50);return true},
        launch(id){requests.push(id);return true}
      }
    }""")
    p.goto(url)
    probe("() => ZockoQuality.settings().mode==='performance'")
    p.evaluate('batt=14');assert mode()=='eco'
    p.evaluate('batt=80;thermal=3');assert mode()=='eco'
    p.evaluate('thermal=0')
    tap('page:3');tap('quality:open');tap('quality:mode:balanced')
    assert mode()=='balanced'
    tap('quality:metrics');tap('quality:list')
    tap('quality:title:jet');tap('quality:setmode:jet')
    tap('quality:persist:setmode:eco:jet');assert mode('jet')=='eco'
    tap('quality:rate:jet');tap('quality:persist:rate:ok:jet')
    p.reload()
    probe("() => ZockoQuality.settings('jet').mode==='eco'")
    assert mode()=='balanced' and mode('jet')=='eco'
    tap('page:1');tap('quality:list');tap('quality:title:jet')
    assert 'Mit Einschränkungen' in p.inner_text('#popup')
    tap('quality:play:jet')
    p.evaluate("padKey('a');padKeyUp('a')")
    p.wait_for_timeout(1320)
    p.evaluate("padKey('b');padKeyUp('b');padKey('b');padKeyUp('b')")
    tap('quality:list');tap('quality:title:jet')
    assert 'FPS · P95' in p.inner_text('#popup')
    tap('dismiss');tap('page:3');tap('quality:open');tap('quality:network')
    assert p.evaluate('requests')==[]
    tap('quality:probe')
    probe("() => document.querySelector('#popup').innerText.includes('5 von 6')")
    assert '30 ms' in p.inner_text('#popup') and '10 ms' in p.inner_text('#popup')
    assert p.evaluate("ZockoQuality.preferred({id:'s',kind:'Stream',localId:'steam:1'})")=='local'
    p.evaluate("net=false;padResume()")
    assert p.evaluate("ZockoQuality.preferred({id:'s',kind:'Stream'})")=='offline'
    assert not errors,errors
    b.close()
    print('OK · hardware and thermal profiles, per-game modes, ratings, frame times and explicit network test')
