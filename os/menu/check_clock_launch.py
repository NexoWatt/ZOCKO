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
    warning:()=>dialog('Sicherheitswarnung','Bitte prüfen.'),
    notice:()=>show('Temperatur prüfen'),
    sessionTest:()=>osGameClock.offer({kind:'benchmark'}),
    benchmark:()=>osGameClock.offer({kind:'benchmark',id:'720'})};""")
ROM=dict(kind='rom',id='rom:'+'a'*32,key='retroarch@mupen64plus_next',n64='smooth')
GAME=dict(kind='native',id='kipu')
TEST=dict(kind='benchmark',id='720')


def check(browser, plan, mode):
    calls,errors=[],[]
    supervise=mode in ('delayed','offline')
    recap=mode in ('returned','warning','notice','playing')
    saved=dict(ok=True,restored=True,running=False,stress=False,height='1080',
               lines=['P95 in ms · Werk / Basis / ZGE · kürzer ist besser',
                      'OpenGL ES 10.00 / 9.00 / 7.00 ms · ZGE -30.0 % zu Werk',
                      'Render-FPS 100 / 111 / 143', 'Vulkan · Kein Ergebnis',
                      'Max. · 55 °C','3 Runden · 15 s · Schutzwerte erfasst'])
    fixed=mode.startswith('fixed-')
    reload=fixed or mode in ('session','invalid-session','maintenance')
    active=supervise or reload or mode in ('resume','lost','missing','slow','unreadable','late')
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
            rom=dict(id=ROM['id'],system='n64',name='Rennspiel',source='usb' if mode.startswith('usb') else 'sd',available=mode!='missing',ext='z64')
            game=dict(id='native:kipu',name='Kipu',installed=True,source='GALAXIO',available=True,freeGame=True,
                      usbPlayable=mode.startswith('usb'),premiumRequired=mode=='locked')
            return route.fulfill(json=dict(platform='linux',hardware=dict(arch='arm64',model='Raspberry Pi 5'),
                apps=[dict(id='retroarch',name='RetroArch',native=True,available=True,cores=['mupen64plus_next'])],
                games=[rom],localTitles=[game]))
        out=dict(ok=True,items=[],players=[],sessions=[],running=False,games=[])
        if req.url.endswith('/os'):
            data=req.post_data_json
            action=data.get('action')
            calls.append(data)
            if action=='oc-status':
                enabled=mode!='off'
                out.update(gameOnly=True,supported=True,enabled=enabled,active=active,canDisable=enabled,
                           continuous=reload or mode=='continuous',
                           canEnable=not enabled,verified=active,bootProfile='cpu2800-v3d1050' if active else 'werk')
                if mode=='blocked':out.update(canDisable=False,message='Softwareupdate läuft.')
                if mode=='dynamic':out.update(dynamicGames=True)
                if mode=='invalid':out.update(enabled='true')
                if mode=='unknown':return route.abort()
                if mode=='staged':out.update(bootProfile='unbekannt')
                if mode=='active':out.update(active=True)
                if fixed:out.update(fixed=True,bootProfile='fixed2800-v3d1050')
                if mode=='fixed-no-flag':out.update(fixed=False)
                if mode=='fixed-mismatch':out.update(bootProfile='cpu2800-v3d1050')
                if mode=='fixed-transient':out.update(continuous=False)
                if mode in ('invalid-session','fixed-unverified'):out.update(verified=False)
                if mode in ('maintenance','fixed-maintenance'):out.update(active=False,verified=False,bootProfile='werk')
            elif action=='oc-startup':
                out.update(active=active,plan=None if mode=='lost' else plan)
                if reload:out.update(plan=None,session=True)
                if recap:out.update(plan=None,result=saved)
            elif action=='sessions' and mode in ('playing','busy'):
                out.update(sessions=[dict(id='b'*32,game=ROM['id'],kind='local')])
            elif action=='video-driver-status':
                out.update(supported=True,available=True,mode='stock')
            elif action=='oc-attached':out.update(attached=mode in ('resume','slow'))
            elif action in ('oc-stage','oc-return'):
                if mode=='refused':out.update(ok=False,error='Temperatur prüfen.')
                elif mode=='lostreply':return route.abort()
                else:out.update(reboot=True)
            elif action=='rom-usb-status':out.update(ok=mode!='usb-error',active=True,remembered=mode!='usb')
            elif action=='video-driver-benchmark':
                out.update(height='1080' if reload else plan['id'],lines=['Bericht'])
                if recap:out.update(saved)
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
    if mode in ('concurrent','interrupted'):
        # A repeat press or changed menu while the first status request
        # is outstanding must never result in a second automatic reboot.
        page.add_init_script("""{
          const send=window.fetch;
          let first=true;
          window.fetch=async(...args)=>{
            if(first&&String(args[0]).endsWith('/os')&&JSON.parse(args[1].body).action==='oc-status'){
              first=false;
              await window.__clockTest."""+('native' if mode=='concurrent' else 'warning')+"""();
            }
            return send(...args);
          };
        }""")
    if supervise or recap or reload:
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
        assert [x['action'] for x in calls if x['action'] in ('oc-startup','oc-return','oc-stage','rom')]==['oc-startup'],calls[-10:]
        assert page.locator('[data-action="os:gameclock:return"]').count()==1
        assert not errors,errors
        page.close()
        print(plan['kind'],mode,'OK',flush=True)
        return
    for _ in range(80):
        if page.evaluate('window.__clockTest?.ready()'):break
        page.wait_for_timeout(80)
    else:raise AssertionError(errors or 'Katalog fehlt')
    # The inventory can arrive before fonts and the first visible frame.
    # During that interval the kiosk hides the body, so innerText can be
    # empty even with a complete dialog. Keep the early boot probes above.
    page.locator('html[data-menu-ready] #frame').wait_for(state='visible')
    count=lambda act:sum(row.get('action')==act for row in calls)
    play='native-play' if plan==GAME else 'rom' if plan==ROM else 'video-driver-benchmark'
    if recap:
        if mode in ('warning','notice'):page.evaluate('window.__clockTest.'+mode+'()')
        page.evaluate('window.__clockTest.boot()')
        if mode=='returned':
            page.locator('#zge-result .zge-restored').wait_for()
            assert 'Ergebnis vom Spieltakt · jetzt Werkstakt' in page.inner_text('#popup')
            assert '30 % kürzer' in page.inner_text('#zge-result')
            assert page.locator('#popup button').all_text_contents()==['Schließen']
            assert 'Neustart' not in page.inner_text('#popup')
        else:
            assert not page.locator('#zge-result').count()
            if mode=='warning':assert 'Sicherheitswarnung' in page.inner_text('#popup')
        page.wait_for_timeout(450)
        assert not page.evaluate('window.clockResult')
        assert not count('oc-return') and not count('oc-stage') and not count(play)
        if mode in ('warning','returned'):
            page.evaluate("window.padKey('b');window.padKeyUp('b')")
            page.locator('[data-action="page:3"]').first.click()
            page.locator('[data-action="os:video-driver"]').first.click()
            page.locator('[data-action="os:video-driver:check"]').click()
            page.locator('#zge-result .zge-restored').wait_for()
            assert page.locator('#popup [data-action="os:video-driver:test:1080"]').count()==1
            assert [r['task'] for r in calls if r['action']==play]==['status']
    elif supervise:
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
    elif reload:
        page.evaluate('window.__clockTest.boot()')
        assert count('oc-startup')==1 and not count('oc-attached')
        assert not count('rom') and not count('native-play') and not count('video-driver-benchmark')
        assert not page.locator('[data-action="os:gameclock:return"]').count()
        page.evaluate('window.__clockTest.native()')
        assert count('ota-status'),calls[-10:]
        if mode in ('session','fixed-session'):
            assert count('native-play')==1
            if fixed:
                page.evaluate('window.__clockTest.rom()')
                assert count('rom')==1 and count('native-play')==1
            page.evaluate('window.__clockTest.sessionTest()')
            assert 'ohne Neustart' in page.inner_text('#popup')
            assert ('Festtaktprofil' if fixed else 'Ausschalten') in page.inner_text('#popup')
            page.locator('[data-action="os:gameclock:1080"]').click()
            page.locator('#zge-result').wait_for()
            assert [r['task'] for r in calls if r['action']=='video-driver-benchmark']==['1080']
            assert not page.locator('[data-action="os:gameclock:return"]').count()
            assert not page.evaluate('window.clockResult')
        elif mode in ('maintenance','fixed-maintenance'):
            name='Festtakt' if fixed else 'Dauerboost'
            assert count('native-play')==1 and name in page.text_content('#toast')
            page.evaluate('window.__clockTest.sessionTest()')
            assert name+' nicht aktiv' in page.inner_text('#popup')
            assert not page.locator('[data-action^="os:gameclock:"]').count()
        else:
            assert not count('native-play') and page.locator('[data-action="os:gameclock:return"]').count()==1
        assert not count('oc-stage') and not count('oc-return')
    elif active:
        if not early:page.evaluate('window.__clockTest.boot()')
        assert count('oc-startup')==1 and not count('oc-stage') and not count('oc-return'),calls[-10:]
        if mode in ('slow','resume'):
            assert count(play)==1,calls[-10:]
            if plan==ROM:assert next(row for row in calls if row['action']=='rom')['n64']=='smooth'
            if plan!=TEST:
                # The first game closed. Switch titles without a second
                # firmware request, replaying the first plan or forcing a reboot.
                page.evaluate('window.__clockTest.rom()' if plan==GAME else 'window.__clockTest.native()')
                assert count('ota-status'),calls[-10:]
                assert count('rom')==count('native-play')==count('oc-attached')==1,calls[-10:]
                assert not count('oc-return') and not count('oc-stage')
        else:
            assert not count(play) and page.locator('[data-action="os:gameclock:return"]').count()==1,calls[-10:]
            if mode=='lost':
                page.locator('[data-action="os:gameclock:return"]').click()
                page.wait_for_timeout(200)
                assert count('oc-return')==1
    elif plan==TEST and mode=='continuous':
        page.evaluate('window.__clockTest.sessionTest()')
        page.locator('#popup [data-action="os:oc-status"]').wait_for(state='visible')
        assert 'Dauerboost nicht aktiv' in page.inner_text('#popup')
        assert page.locator('[data-action="os:oc-status"]').count()==1
        assert not page.locator('[data-action^="os:gameclock:"]').count()
        assert not count(play) and not count('oc-stage') and not count('oc-return')
    elif plan==TEST:
        page.evaluate('window.__clockTest.benchmark()')
        assert not count(play) and not count('oc-stage'),calls[-10:]
        page.locator('[data-action="os:gameclock:'+mode+'"]').click()
        page.wait_for_timeout(200)
        if mode=='stock':assert count(play)==1 and not count('oc-stage'),calls[-12:]
        else:assert [row for row in calls if row['action']=='oc-stage']==[dict(plan,action='oc-stage',confirm='yes')],calls[-12:]
    else:
        page.evaluate('window.__clockTest.'+plan['kind']+'()')
        assert not page.locator('[data-action="os:gameclock:boost"]').count()
        if mode in ('off','dynamic','usb','usb-error','blocked','unknown','invalid','staged','continuous'):
            assert count(play)==1 and not count('oc-stage'),calls[-10:]
            if mode!='off':assert 'ohne Neustart' in page.text_content('#toast')
            if mode=='blocked':assert 'Softwareupdate' in page.text_content('#toast')
            if mode=='continuous':assert 'Dauerboost' in page.text_content('#toast')
        elif mode in ('active','busy','locked','interrupted'):
            assert not count(play) and not count('oc-stage'),calls[-10:]
            if mode=='active':assert 'Spieltakt ist nicht bestätigt' in page.inner_text('#popup')
            if mode=='interrupted':assert 'Sicherheitswarnung' in page.inner_text('#popup')
        elif mode=='refused':
            assert not count(play) and count('oc-stage')==1
            assert 'Temperatur prüfen' in page.inner_text('#popup')
            page.locator('[data-action="os:gameclock:stock"]').click()
            page.wait_for_timeout(200)
            assert count(play)==1 and count('oc-stage')==1 and count('oc-status')==1,calls[-12:]
        else:
            if mode=='lostreply':assert 'Neustart nicht bestätigt' in page.inner_text('#popup')
            else:assert 'GALAXIO startet neu' in page.inner_text('#popup') and 'Ausschalten' in page.inner_text('#popup'),calls[-10:]
            # Repeated input, even for another title, must not stage again.
            page.evaluate('window.__clockTest.rom()')
            page.evaluate('window.__clockTest.native()')
            assert not count('rom') and not count('native-play') and count('oc-status')==1,calls[-10:]
            assert [row for row in calls if row['action']=='oc-stage']==[dict(plan,action='oc-stage',confirm='yes')],calls[-12:]
        if mode.startswith('usb'):assert count('rom-usb-status')==1
    assert not errors,errors
    page.close()
    print(plan['kind'],mode,'OK',flush=True)


if __name__=='__main__':
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.environ.get('ZOCKO_CHROMIUM'))
        for m in ('session','maintenance','no-flag','mismatch','transient','unverified'):check(browser,ROM,'fixed-'+m)
        for p in (GAME,ROM,TEST):check(browser,p,'continuous')
        for m in ('session','invalid-session','maintenance','lost','missing','slow','unreadable','late'):check(browser,ROM,m)
        for p in (GAME,ROM):
            for m in ('boost','resume','off','dynamic','blocked','usb','usb-ready'):check(browser,p,m)
        for m in ('boost','resume','stock'):check(browser,TEST,m)
        check(browser,GAME,'locked')
        for m in ('unknown','invalid','staged','active','busy','usb-error','refused','lostreply',
                  'concurrent','interrupted'):check(browser,ROM,m)
        for m in ('delayed','offline','returned','warning','notice','playing'):
            check(browser,dict(TEST,id='1080'),m)
        browser.close()
