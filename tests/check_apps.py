"""Client selection on the standalone page, fake Android bridge and simulated Linux host."""
from pathlib import Path
import os
from playwright.sync_api import sync_playwright

root = Path(__file__).resolve().parents[1]
url = (root / 'web/index.html').as_uri()
with sync_playwright() as pw:
    path = os.environ.get('ZOCKO_CHROMIUM')
    browser = pw.chromium.launch(**({'executable_path':path} if path else {}))
    p = browser.new_page(viewport={'width':880,'height':390},has_touch=True)
    p.set_default_timeout(3900)
    errors=[]
    p.on('pageerror',lambda e:errors.append(str(e)))
    def tap(key):
        p.locator('[data-action="'+key+'"]').first.tap()
    def has(key):
        return p.locator('[data-action="'+key+'"]').count()>0
    def grid():
        return p.inner_text('.hub-grid')
    def panel():
        return p.inner_text('#popup')
    p.goto(url+'#apps/pi')
    assert 'Raspberry Pi 5' in p.inner_text('.hub-heading')
    p.goto(url+'#apps/android')
    p.wait_for_function("document.querySelector('.hub-heading').textContent.includes('Mi 10T Lite')")
    tap('page:0')
    tap('page:7')
    assert 'Mi 10T Lite' in p.inner_text('.hub-heading')
    assert 'PlayStation Store' in grid() and 'Heroic' not in grid()
    for w,h in [(320,640),(390,844),(568,320),(800,360),(896,414),(1366,936)]:
        p.set_viewport_size({'width':w,'height':h})
        assert p.evaluate("""() => {
          const edges=Array.from(document.querySelectorAll('nav button,.hub-item,.hub-heading button,.hub-filters button')).map(b=>b.getBoundingClientRect());
          const nav=Array.from(document.querySelectorAll('nav button')).map(b=>b.getBoundingClientRect());
          return edges.every(b=>b.left>=-1&&b.right<=innerWidth+1)&&nav.every((b,i)=>!i||b.left>=nav[i-1].right-1);
        }"""),(w,h)
    tap('hub:details:app_xbox')
    assert not has('hub:setup:app_xbox') and has('hub:web:app_xbox') and not has('hub:launch:app_xbox')
    tap('hub:details:xbox')
    assert has('hub:web:xbox') and 'Xbox Cloud' in panel()
    tap('dismiss')
    tap('hub:sample:pc')
    assert 'Heroic' in grid() and 'Streaming' in grid()
    tap('hub:details:app_steam')
    assert has('hub:setup:app_steam')
    tap('dismiss')
    tap('hub:sample:pi')
    assert 'Heroic' not in grid()
    tap('hub:details:app_steam')
    assert not has('hub:setup:app_steam')
    tap('book:steam')
    assert not has('hub:launch:app_steam') and has('retro:launch:steam_account')
    tap('retro:launch:steam_login')
    assert 'store.steampowered.com' in panel() and has('portal:tab')
    tap('dismiss')
    tap('hub:details:app_steam')
    tap('hub:details:steam')
    assert has('hub:setup:steam')
    tap('dismiss')
    tap('hub:filter:3')
    assert 'PCSX2' not in grid()
    tap('hub:sample:pc')
    assert 'PlayStation 2' in grid() and 'PCSX2' not in grid() and 'RetroArch' not in grid()
    tap('hub:sample:web')
    tap('retro:system:n64')
    assert has('retro:launch:retroarch') and not has('retro:launch:m64plus')
    tap('retro:launch:retroarch')
    tap('retro:setup:retroarch')
    assert 'www.retroarch.com' in panel() and has('portal:tab')
    tap('dismiss')
    tap('hub:filter:0')
    for sample in ['web', 'pc', 'pi', 'rp6', 'android']:
        tap('hub:sample:'+sample)
        assert has('media:open') and not p.locator('[data-action^="play:"]').count()
        assert 'Google Play' not in grid() and 'Nintendo' not in grid()
        tap('book:accounts')
        assert has('book:account:app_ps') and has('book:account:app_xbox')
        assert 'Google Play' not in panel() and 'Nintendo' not in panel()
        tap('dismiss')
    p.add_init_script("""if(location.protocol==='file:'){
      window.calls=[];window.Pad={
        status:()=>JSON.stringify({online:true,battery:65}),
        apps:()=>JSON.stringify({platform:'android',hardware:{arch:'arm64',model:'<b>Xiaomi</b>',ramMiB:6144},
           apps:[{id:'pkg:com.microsoft.xboxone.smartglass',name:'Xbox'},{id:'pkg:com.nvidia.geforcenow',name:'GeForce NOW'}]}),
        launch:id=>{calls.push(id);return true}
      }
    }""")
    p.reload()
    p.wait_for_timeout(330)
    tap('page:7')
    assert '6 GiB' in p.inner_text('.hub-heading') and not p.locator('.hub-heading b').count()
    assert not has('hub:sample:pc')
    assert not has('hub:filter:4')
    tap('hub:details:app_xbox')
    assert not has('hub:setup:app_xbox') and not has('hub:launch:app_xbox')
    tap('hub:web:app_xbox')
    tap('hub:filter:1')
    tap('hub:details:geforcenow')
    tap('hub:web:geforcenow')
    tap('hub:filter:0')
    tap('hub:details:app_ps')
    assert not has('hub:setup:app_ps')
    tap('hub:web:app_ps')
    assert p.evaluate('calls')==['web:app_xbox','web:geforcenow','web:app_ps']
    prefix='http://127.0.0.1:38764/'+'t'*30+'/'
    p.route(prefix,lambda r:r.fulfill(path=root/'web/index.html',content_type='text/html'))
    p.route(prefix+'api/apps',lambda r:r.fulfill(json={'platform':'linux','hardware':{'model':'Raspberry Pi 5','arch':'arm64','ramMiB':7544},
              'apps':[{'id':'xbox','name':'Xbox Cloud','available':True,'native':False},{'id':'moonlight','name':'Moonlight','available':True,'native':True}]}))
    p.route(prefix+'api/update',lambda r:r.fulfill(json={'state':'none'}))
    p.goto(prefix)
    p.wait_for_timeout(350)
    tap('page:7')
    assert 'Raspberry Pi 5' in p.inner_text('.hub-heading') and not has('hub:sample:pc')
    tap('hub:filter:4')
    assert 'Moonlight' in grid() and 'Xbox' not in grid()
    assert not errors,errors
    browser.close()
    print('OK · App profiles, six sizes, explicit client, browser and store, Android and Linux inventory')
