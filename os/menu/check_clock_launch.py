"""Test the actual kiosk's local start and reboot flow with an isolated fake host."""
import os
from pathlib import Path
from playwright.sync_api import sync_playwright
import install

BASE="http://127.0.0.1:38767/"+"q"*32+"/"
ROOT=Path(__file__).resolve().parents[2]
ui=install.frontend((ROOT/"web/index.html").read_text())
assert ui.count("const osGameClock=")==1
ui=ui.replace("setTimeout(osBoot,3500);", """window.__clockTest={boot:osBoot,ready:()=>host==='linux'&&!!get('rom:'+'a'.repeat(32)),
    rom:()=>via(get('rom:'+'a'.repeat(32)),'retroarch@mupen64plus_next','smooth'),
    native:()=>window.zockoGames.action('play:kipu'),
    benchmark:()=>osGameClock.offer({kind:'benchmark',id:'720'})};""")
ROM=dict(kind='rom',id='rom:'+'a'*32,key='retroarch@mupen64plus_next',n64='smooth')
GAME=dict(kind='native',id='kipu')
TEST=dict(kind='benchmark',id='720')


def check(browser, plan, mode):
    calls,errors=[],[]
    supervise=mode in ('delayed','offline')
    active=supervise or mode in ('resume','lost','missing','slow','unreadable','late')
    page=browser.new_page(viewport=dict(width=1280,height=720))
    page.set_default_timeout(6500)
    page.add_init_script("localStorage.setItem('zocko.osPadReady','true')")
    page.on('pageerror',lambda e: errors.append(str(e)))
    def serve(route):
        req=route.request
        if req.url==BASE:return route.fulfill(content_type='text/html',body=ui)
        if not req.url.startswith(BASE+'api/'):return route.abort()
        if req.url.endswith('/apps'):
            if mode=='unreadable':return route.abort()
            rom=dict(id=ROM['id'],system='n64',name='Rennspiel',source='usb' if mode=='usb' else 'sd',available=mode!='missing',ext='z64')
            game=dict(id='native:kipu',name='Kipu',installed=True,source='ZOCKO',available=True,freeGame=True)
            return route.fulfill(json=dict(platform='linux',hardware=dict(arch='arm64',model='Raspberry Pi 5'),
                apps=[dict(id='retroarch',name='RetroArch',native=True,available=True,cores=['mupen64plus_next'])],
                games=[rom],localTitles=[game]))
        out=dict(ok=True,items=[],players=[],sessions=[],running=False,games=[])
        if req.url.endswith('/os'):
            data=req.post_data_json
            action=data.get('action')
            calls.append(data)
            if action=='oc-status':
                out.update(gameOnly=True,supported=True,enabled=mode!='off',active=active,canDisable=True)
            elif action=='oc-startup':
                out.update(active=active,plan=None if mode=='lost' else plan)
            elif action=='oc-attached':out.update(attached=mode in ('resume','slow'))
            elif action in ('oc-stage','oc-return'):out.update(reboot=True)
            elif action=='rom-usb-status':out.update(active=True,remembered=False)
            elif action=='video-driver-benchmark':
                out.update(height=plan['id'],lines=['Bericht'])
                if supervise:
                    if data['task']=='status':
                        if mode=='offline' or calls.count(data)<3:
                            return route.abort()
                        out.update(lines=['P95 in ms · Werk / Basis / ZGE · kürzer ist besser',
                                          'OpenGL ES 10.00 / 9.00 / 7.00 ms · ZGE -30.0 % zu Werk',
                                          'Render-FPS 100 / 111 / 143', 'Vulkan · Kein Ergebnis',
                                          'Max. · 55 °C','3 Runden · 15 s · Schutzwerte erfasst'])
                    elif data['task']!='stop':
                        out.update(running=True, lines=[], step=1, phase='Runde 1 · Vulkan · Basis')
        elif req.url.endswith('/rom'):calls.append(dict(req.post_data_json,action='rom'))
        elif req.url.endswith(('/premium','/steam-library')):out.update(ok=False,active=False)
        return route.fulfill(json=out)
    page.route('**/*',serve)
    if supervise:
        page.add_init_script("""{
          const schedule=window.setTimeout;
          window.setTimeout=(fn,ms,...a)=>{
            if(ms===45000)window.clockResult=document.querySelector('#popup')?.innerText;
            return schedule(fn,[1600,10000,45000].includes(ms)?250:ms,...a);
          };
        }""")
    if mode=='late':
        page.add_init_script("""{
          window.holdInventory=true;
          const schedule=window.setTimeout;
          window.setTimeout=(fn,ms,...args)=>schedule(fn,ms===30000?250:ms,...args);
        }""")
    if mode in ('slow','unreadable','late'):
        # Hold the first inventory until the independent boot signal has
        # arrived. No wall-clock assumptions about the browser or runner.
        page.add_init_script("""{
          const fetchNow=window.fetch;
          let release;
          const gate=new Promise(resolve=>{release=resolve});
          window.releaseInventory=release;
          window.fetch=async(...args)=>{
            const url=String(args[0]);
            if(url.endsWith('/apps'))await gate;
            if(!window.holdInventory&&url.endsWith('/os')&&JSON.parse(args[1].body).action==='oc-startup')
              release();
            return fetchNow(...args);
          };
        }""")
    page.goto(BASE)
    early=mode in ('slow','unreadable','late')
    if early:
        assert not page.evaluate('window.__clockTest.ready()')
        page.evaluate('window.__clockTest.boot()')
        page.evaluate('window.releaseInventory()')
    if mode=='late':
        for _ in range(80):
            if page.evaluate('window.__clockTest.ready()'):break
            page.wait_for_timeout(80)
        else:raise AssertionError(errors or 'Katalog verspätet')
    if mode in ('unreadable','late'):
        assert [x['action'] for x in calls if x['action'] in ('oc-startup','oc-return','rom')]==['oc-startup','oc-return'],calls[-10:]
        assert not errors,errors
        page.close()
        print(plan['kind'],mode,'OK',flush=True)
        return
    for _ in range(80):
        if page.evaluate('window.__clockTest?.ready()'):break
        page.wait_for_timeout(80)
    else:raise AssertionError(errors or 'Katalog fehlt')
    count=lambda act:sum(row.get('action')==act for row in calls)
    play='native-play' if plan==GAME else 'rom' if plan==ROM else 'video-driver-benchmark'
    if supervise:
        page.evaluate('window.__clockTest.boot()')
        # A hidden panel must not cancel supervision of the one-shot test.
        page.evaluate("window.padKey('b'); window.padKeyUp('b')")
        for _ in range(60):
            page.wait_for_timeout(80)
            if count('oc-return'):break
        assert count('oc-return')==1 and not count('oc-stage'),calls
        tasks=[r['task'] for r in calls if r['action']==play]
        assert tasks==[plan['id'],'status','status','status']+(['stop'] if mode=='offline' else []),tasks
        if mode=='delayed':
            result=page.evaluate('window.clockResult')
            assert 'Spieltakt' in result and '30 % kürzer' in result and '-30' not in result,result
    elif active:
        if not early:page.evaluate('window.__clockTest.boot()')
        assert count('oc-startup')==1 and not count('oc-stage'),calls[-10:]
        if mode in ('slow','resume'):
            assert count(play)==1 and not count('oc-return'),calls[-10:]
            if plan==ROM:assert next(row for row in calls if row['action']=='rom')['n64']=='smooth'
            if plan!=TEST:assert count('oc-attached')==1
        else:assert count('oc-return')==1 and not count(play),calls[-10:]
    else:
        page.evaluate('window.__clockTest.'+plan['kind']+'()')
        if mode=='off':assert count(play)==1 and not count('oc-stage'),calls[-10:]
        else:
            assert not count(play),calls[-10:]
            action='stock' if mode in ('stock','usb') else 'boost'
            if mode=='usb':assert page.locator('[data-action="os:gameclock:boost"]').count()==0
            page.locator('[data-action="os:gameclock:'+action+'"]').click()
            page.wait_for_timeout(200)
            if action=='stock':assert count(play)==1 and not count('oc-stage'),calls[-12:]
            else:assert [row for row in calls if row['action']=='oc-stage']==[dict(plan,action='oc-stage',confirm='yes')],calls[-12:]
    assert not errors,errors
    page.close()
    print(plan['kind'],mode,'OK',flush=True)


if __name__=='__main__':
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.environ.get('ZOCKO_CHROMIUM'))
        for p in (GAME,ROM,TEST):
            for m in ('boost','resume','stock'):check(browser,p,m)
        for m in ('lost','usb','off','missing','slow','unreadable','late'):check(browser,ROM,m)
        for m in ('delayed','offline'):check(browser,dict(TEST,id='1080'),m)
        browser.close()
