"""Simulated platforms through the actual staged kiosk. No external traffic."""
from pathlib import Path
import json
import os
from playwright.sync_api import sync_playwright, expect
import install

ROOT=Path(__file__).resolve().parents[2]
PAGE=install.frontend((ROOT/'web/index.html').read_text())
URL='http://127.0.0.1:38760/'+'a'*32+'/'


def check_tv_dialog(page, title):
    """Keep the live Pi session open while switching between HD and UHD displays."""
    previous=page.viewport_size
    dialog=page.locator('#popup .dialog')
    expect(dialog.locator('h2')).to_have_text(title)
    for w,h in ((1280,720),(1920,1080),(2560,1440),(3840,2160)):
        page.set_viewport_size(dict(width=w,height=h))
        issues=dialog.evaluate("""async d=>{
            await document.fonts.ready;
            const issues=[], buttons=[...d.querySelectorAll('.actions button')];
            if(innerWidth>=2400 && getComputedStyle(d.closest('#popup')).backdropFilter!=='none')issues.push('UHD blur');
            if(d.clientWidth<innerWidth*.44)issues.push('narrow dialog: '+d.clientWidth);
            if(!buttons.length)issues.push('missing actions');
            for(const e of [d,...buttons]){
                if(e.scrollWidth>e.clientWidth+1 || e.scrollHeight>e.clientHeight+1)
                    issues.push('overflow: '+(e===d?'dialog':e.textContent));
            }
            const boxes=buttons.map(b=>b.getBoundingClientRect());
            boxes.forEach((b,i)=>{
                const font=parseFloat(getComputedStyle(buttons[i]).fontSize);
                if(font<innerWidth*.011)issues.push('small label: '+buttons[i].textContent);
                if(b.height<1.8*font)issues.push('short button: '+buttons[i].textContent);
                if(boxes.slice(0,i).some(a=>a.left<b.right && a.right>b.left && a.top<b.bottom && a.bottom>b.top))
                    issues.push('overlap: '+buttons[i].textContent);
            });
            return issues;
        }""")
        assert not issues,(title,w,h,issues)
    page.set_viewport_size(previous)


def check_boost(page, tap, pc, calls, state):
    tap('page:3','body')
    tap('os:boost','body')
    popup=page.locator('#popup')
    expect(popup).to_contain_text('1000 Mbit/s')
    expect(popup).to_contain_text('LAN · Standardroute')
    expect(popup).to_contain_text('WLAN · Verbunden')
    expect(popup).to_contain_text('5 GHz · <img src=x>')
    expect(popup).to_contain_text('2 Mbit/s')
    assert not popup.locator('img,svg').count()
    assert not any(c['action'].startswith('net-') for c in calls)
    if pc:
        expect(popup).to_contain_text('PC · CPU-Boost')
        expect(popup.locator('[data-boost-toggle]')).to_be_visible()
        expect(popup.locator('[data-boost-cloud]')).to_be_hidden()
        expect(popup.locator('[data-boost-mode]')).to_be_hidden()
        assert not any(c['action']=='boost-on' for c in calls)
        tap('os:boost-on')
        expect(popup).to_contain_text('75 °C')
        assert not any(c['action']=='boost-on' for c in calls)
        tap('os:boost-confirm-on')
        expect(popup).to_contain_text('Aktiv')
        tap('os:boost-off')
        tap('os:boost-confirm-off')
        expect(popup).to_contain_text('Nicht verfügbar')
        assert calls.count(dict(action='boost-on',confirm='yes'))==1
        assert calls.count(dict(action='boost-off',confirm='yes'))==1
        assert not any(c['action'].startswith(('oc-', 'boost-cloud', 'boost-dynamic')) for c in calls)
    else:
        expect(popup).to_contain_text('2400 MHz')
        expect(popup).to_contain_text('54 °C')
        state['traffic']='9 Mbit/s'
        page.evaluate('window.savedBoostChoice=document.querySelector("#popup button.sel")')
        expect(popup).to_contain_text('9 Mbit/s',timeout=6500)
        assert page.evaluate('savedBoostChoice && savedBoostChoice===document.querySelector("#popup button.sel")')
        assert not any(c['action'] in ('boost-on','net-test') for c in calls)
    for w,h in ((320,640),(568,320),(800,480)):
        page.set_viewport_size(dict(width=w,height=h))
        assert page.evaluate("""() => [...document.querySelectorAll('#popup button,#popup .dialog')].every(e=>e.scrollWidth<=e.clientWidth+1)""")
    if not pc:
        tap('os:boost-dynamic')
        expect(popup).to_contain_text('nach Last')
        assert not any(c['action']=='boost-dynamic' for c in calls)
        tap('os:boost-confirm-dynamic')
        expect(popup).to_contain_text('Dynamisch')
        expect(popup).to_contain_text('1500–2400 MHz erlaubt')
        expect(popup).to_contain_text('Maximal …')
        assert calls.count(dict(action='boost-dynamic',confirm='yes'))==1
        assert not any(c['action'].startswith('oc-') for c in calls)
        tap('os:boost-cloud')
        expect(popup).to_contain_text('Cloud-Boost einschalten?')
        expect(popup).to_contain_text('Home')
        expect(popup).to_contain_text('Anmeldungen')
        tap('os:boost')
        assert not any(c['action']=='boost-cloud-on' for c in calls)
        tap('os:boost-cloud')
        tap('os:boost-cloud-on')
        expect(popup).to_contain_text('Cloud-Boost · An')
        assert calls.count(dict(action='boost-cloud-on',confirm='yes'))==1
        tap('os:boost-cloud')
        expect(popup).to_contain_text('Letzter Stream')
        expect(popup).to_contain_text('CPU priorisiert')
        expect(popup).to_contain_text('V3D · 100 ms bis zur Ruhephase')
        expect(popup).to_contain_text('806 MHz')
        expect(popup).to_contain_text('Taktprüfung alle 16 ms')
        expect(popup).to_contain_text('Cache-Freigabe angefordert')
        tap('os:boost-cloud-off')
        expect(popup).to_contain_text('Cloud-Boost · Aus')
        assert calls.count(dict(action='boost-cloud-off',confirm='yes'))==1
        tap('os:boost-off')
        tap('os:boost-confirm-off')
        expect(popup).to_contain_text('Boost einschalten')
        assert calls.count(dict(action='boost-off',confirm='yes'))==1
        tap('os:boost-on')
        expect(popup).to_contain_text('nicht übertaktet')
        expect(popup).to_contain_text('Stromversorgung')
        tap('os:boost')
        assert not any(c['action']=='boost-on' for c in calls)
        tap('os:boost-on')
        tap('os:boost-confirm-on')
        expect(popup).to_contain_text('Aktiv')
        assert calls.count(dict(action='boost-on',confirm='yes'))==1
        # A previously enabled mode must remain switchable even if unavailable now.
        assert not state['available']
        tap('os:boost-off')
        assert calls.count(dict(action='boost-off',confirm='yes'))==1
        tap('os:boost-confirm-off')
        expect(popup).to_contain_text('Nicht verfügbar')
        assert calls.count(dict(action='boost-off',confirm='yes'))==2
        assert not popup.locator('[data-boost-toggle]').is_visible()
    tap('os:boost-test')
    for notice in ('10 MB','HTTPS','speed.cloudflare.com','IP-Adresse','keinen Upload'):
        expect(popup).to_contain_text(notice)
    assert not any(c['action'].startswith('net-') for c in calls)
    tap('os:boost-download')
    expect(popup).to_contain_text('Messung läuft')
    expect(popup).to_contain_text('121 Mbit/s')
    assert calls.count(dict(action='net-test',confirm='yes'))==1
    assert calls.count(dict(action='net-result'))==1
    tap('os:boost-test')
    expect(popup).to_contain_text('speed.cloudflare.com')
    assert calls.count(dict(action='net-test',confirm='yes'))==1
    state['fail']=True
    tap('os:boost-download')
    expect(popup).to_contain_text('Offline <img>')
    assert not popup.locator('img').count()
    assert calls.count(dict(action='net-test',confirm='yes'))==2
    assert calls.count(dict(action='net-result'))==1
    tap('os:wifi')
    expect(popup).to_contain_text('LAN verbunden')
    tap('os:boost')
    expect(popup).to_contain_text('1000 Mbit/s')
    tap('dismiss')
    expect(popup).to_be_hidden()


def check_arm_setup(page, tap, arm, job, requests, data, steam_calls):
    """Run both user-confirmed attempts and an independent FEX opt-in."""
    popup=page.locator('#popup')
    device,steam=data['hardware'],data['apps'][0]
    def button(action):
        return popup.locator(f'[data-action="{action}"]')
    def downloads():
        return [r for r in requests if r['action'] in ('games-arm','games-fex')]
    def status(primary, label):
        expect(button(primary)).to_have_text(label)
        expect(button('games:arm-details')).to_have_text('Details')
        expect(button('dismiss')).to_be_visible()
        expect(popup.locator('.actions button')).to_have_count(4 if arm['ready'] else 3)
        expect(popup.locator('button.sel')).to_have_count(1)
        assert not popup.locator('img').count()
        check_tv_dialog(page,'Steam für ARM64')

    tap('games:home','main')
    tap('games:arm')
    status('games:arm','Neu prüfen')
    expect(page.locator('main [data-action="filter:6"]')).to_have_count(0)
    expect(popup).to_contain_text('16 KiB')
    assert not downloads()

    arm.update(pagesize=4096,canInstall=True,message='Laufzeit fehlt.')
    job.update(free=9)
    tap('games:arm')
    status('os:ota-storage','Speicherplatz prüfen')
    expect(popup).to_contain_text('9 GiB')
    tap('games:arm-details')
    expect(button('games:arm')).to_have_text('Zurück')
    expect(button('games:setup:fex')).to_have_count(0)
    assert not downloads()
    job.update(free=14)
    tap('games:arm')
    status('games:confirm:arm','Steam herunterladen')
    expect(popup).to_contain_text('Valve')
    expect(popup).to_contain_text('10 GiB')
    assert not downloads()
    install=dict(action='games-arm', confirm='yes')
    tap('games:confirm:arm')
    expect(popup).to_contain_text('Valve-Paket')
    assert downloads()==[install]
    job.update(message='32 MiB geladen')
    expect(popup).to_contain_text('32 MiB geladen')
    tap('dismiss')
    expect(popup).to_be_hidden()

    # The worker may finish after the progress dialog was closed. Its error
    # must survive the next hardware probe and must not trigger another job.
    job.update(busy=False,failed=True,message='Prüfsumme falsch. <img src=x>')
    tap('games:home','main')
    tap('games:arm')
    status('games:confirm:arm','Erneut herunterladen')
    expect(popup.get_by_role('alert')).to_contain_text('Prüfsumme falsch.')
    assert downloads()==[install]
    tap('games:confirm:arm')
    expect(popup).to_contain_text('Valve-Paket')
    assert downloads()==[install,install]
    arm.update(ready=True,installed=True,canInstall=False,message='Steam ARM64 erkannt.')
    device.update(steamArm=True,armFex=False,armProton=False)
    steam['native']=True
    job.update(busy=False,failed=False,message='Steam für ARM64 wurde eingerichtet.')
    status('games:steam','Steam starten')
    expect(page.locator('main [data-action="filter:6"]')).to_have_text('Steam')
    expect(popup).not_to_contain_text('Prüfsumme falsch.')
    assert not steam_calls
    with page.expect_response('**/api/launch'):
        tap('games:steam')
    expect(popup).to_be_hidden()
    assert steam_calls==[dict(id='app_steam')]
    steam_calls.clear()

    # Repeat with stale inventory, closing the search while the scan is in flight.
    steam['native']=device['steamArm']=False
    with page.expect_response('**/api/apps'):
        tap('book:refresh','main')
    tap('games:home','main')
    tap('games:arm')
    steam['native']=device['steamArm']=True
    pending=[]
    page.route('**/api/apps',lambda route: pending.append(route),times=1)
    with page.expect_request('**/api/apps'):
        tap('games:steam')
    expect(popup).to_contain_text('Steam wird gesucht')
    tap('dismiss')
    expect(popup).to_be_hidden()
    with page.expect_event('requestfinished',predicate=lambda req: req.url==URL+'api/apps'):
        pending.pop().fulfill(json=data)
    tap('games:home','main')
    tap('games:arm')
    expect(button('games:steam')).to_be_visible()
    assert not steam_calls
    tap('games:arm-details')
    tap('games:setup:fex')
    expect(button('games:confirm:fex')).to_be_visible()
    assert downloads()==[install,install]
    tap('games:confirm:fex')
    expect(popup).to_contain_text('Arch-Linux-Abbild')
    assert downloads()==[install,install,dict(action='games-fex',confirm='yes')]
    with page.expect_response('**/api/apps',timeout=8000):
        tap('dismiss')
        expect(popup).to_be_hidden()
        arm.update(fex=True)
        device.update(armFex=True)
        job.update(busy=False,failed=False,message='FEX-Gastsystem ist eingerichtet.')
    expect(popup).to_be_hidden()
    assert not steam_calls
    print('OK · ARM64 Steam consent, background failure, retry, first launch, cancelled search and separate FEX setup')


def check_arm_library(page, tap, data, calls):
    """The client is local. No input from the storefront or the account is needed."""
    data['steamGames']=[dict(id='steam:105600',name='Terraria'),dict(id='steam:98765',name='Test <img>')]
    tap('page:0','body')
    hub=page.locator('.play-hub')
    expect(hub.locator('.main.sel')).to_have_text('Bibliothek')
    page.keyboard.press('ArrowRight')
    expect(hub.locator('button.sel')).to_have_text('Steam')
    page.keyboard.press('Enter')
    popup=page.locator('#popup')
    selected=popup.locator('button.sel')
    def pad(*keys):
        for key in keys:
            page.evaluate("k=>{window.padKey(k);window.padKeyUp(k)}",key)
    def on(action):
        expect(selected).to_have_attribute('data-action',action)
    on('games:steam-library')
    expect(selected).to_have_text('Installierte Spiele · 2')
    expect(popup.locator('[data-action="free:play:98765"]')).to_have_text('Test <img>')
    assert not popup.locator('img').count()
    check_tv_dialog(page,'Steam')
    for w,h in ((1280,720),(3840,2160)):
        page.set_viewport_size(dict(width=w,height=h))
        if os.getenv('ZOCKO_CAPTURE'):
            page.screenshot(path=os.path.join(os.environ['ZOCKO_CAPTURE'],f'steam-menu-{w}.png'))
        pad('right','a')
        on('games:arm')
        pad('down','a')
        on('free:settings')
        pad('b')
        on('free:controls')
        pad('b')
        on('free:settings')
        pad('left')
        on('games:steam-library')
    assert not calls
    pad('down')
    on('free:play:105600')
    with page.expect_response('**/api/launch'):
        pad('a')
    assert calls==[dict(id='steam:105600')]
    with page.expect_response('**/api/steam-library'):
        page.evaluate("window.dispatchEvent(new Event('focus'))")
    page.set_viewport_size(dict(width=1280,height=720))
    tap('free:hub','main')
    on('games:steam-library')
    pad('right','down','down')
    on('games:lookup')
    pad('a')
    on('games:digit:1')
    pad('down','a','up','right','right','a','left','left','a','right','right','right','a',
        'down','left','a','right','a')
    expect(popup.locator('#steam-game-id')).to_have_value('731490')
    pad('right')
    on('games:find')
    pad('a')
    on('free:title:731490')
    pad('a')
    expect(popup.locator('h2')).to_contain_text('Crash Bandicoot')
    on('os:ota-storage')  # Deliberately only 20 MB free in this fixture.
    pad('down')
    on('free:store:731490')
    assert calls==[dict(id='steam:105600')]
    pad('a')
    expect(popup).to_contain_text('kein Download gestartet')
    expect(popup).not_to_contain_text('bestätige dort den Download')
    assert calls[-1]==dict(action='store',id='731490',confirm='yes')
    pad('b')
    tap('page:1','nav')
    tap('filter:6','main')
    grid=page.locator('#book-grid')
    expect(grid.locator('button')).to_have_count(3)
    expect(grid.locator('button').first).to_have_attribute('data-item','app_steam')
    expect(grid.locator('[data-item="game_terraria"]')).to_have_count(1)
    expect(grid.locator('[data-item="steam:98765"]')).to_contain_text('Test <img>')
    expect(grid.locator('[data-item="steam:98765"] img')).to_have_count(0)
    for w,h in ((800,480),(1280,720),(1920,1080),(3840,2160)):
        page.set_viewport_size(dict(width=w,height=h))
        assert page.locator('.book-tabs').evaluate('e=>e.scrollWidth<=e.clientWidth+1'),(w,h)
    page.set_viewport_size(dict(width=800,height=480))
    with page.expect_response('**/api/launch'):
        grid.locator('[data-item="game_terraria"]').tap()
    assert calls[-1]==dict(id='steam:105600')
    data['steamGames'].pop(0)
    with page.expect_response('**/api/steam-library'):
        page.evaluate("window.dispatchEvent(new Event('focus'))")
    expect(grid.locator('[data-item="game_terraria"]')).to_have_count(0)
    with page.expect_response('**/api/launch'):
        grid.locator('[data-item="steam:98765"]').tap()
    assert calls[-1]==dict(id='steam:98765')
    data['steamGames']=[]
    with page.expect_response('**/api/steam-library'):
        page.evaluate("window.dispatchEvent(new Event('focus'))")
    expect(grid.locator('button')).to_have_count(1)
    tap('page:7','nav')
    tap('hub:details:app_steam','main')
    expect(page.locator('#popup button.sel')).to_have_text('Installierte Spiele · 0')
    tap('games:steam-library')
    expect(page.locator('main [data-action="filter:6"].active')).to_be_visible()
    expect(grid.locator('button')).to_have_count(1)
    tap('filter:2','main')
    expect(grid.locator('[data-item="zlocal:native:mrrescue"]')).to_have_count(1)
    calls.clear()
    print('OK · Pi home shortcut, Steam-only collection, new and removed installs, keyboard and touch launches')


def check_intel_stream(page, tap, live, launches, display_calls):
    """Simulated AK1. Keep the stream, Intel and TV settings independent."""
    live.update(networkHealth=dict(luna=[4,0,6,1280,720,60,8,1,25],xbox=[4,0,7,1920,1080,30,9,1,38]),
                decoder=dict(luna=[1,2],xbox=[2,1]),intelVideo=dict(luna=True),
                playback=dict(luna=[60,0],xbox=[30,1]))
    popup=page.locator('#popup')
    tap('page:2','body')
    tap('cloud:0','main')
    tap('cloud:buffer','main')
    expect(popup).to_contain_text('✓ Direkt')
    expect(popup).to_contain_text('Standard 720p · Ziel 60 FPS')
    expect(popup).to_contain_text('Empfangen 1280 × 720 · 60 FPS')
    check_tv_dialog(page,'Stream einstellen')
    tap('cloud:buffer-video')
    expect(popup).to_contain_text('✓ 720p bevorzugen')
    expect(popup).to_contain_text('✓ Intel-Optimierung · Automatisch')
    check_tv_dialog(page,'Spielvideo')
    tap('cloud:buffer-intel-off')
    expect(popup).to_contain_text('✓ Intel-Optimierung · Aus')
    tap('cloud:buffer-video-native')
    expect(popup).to_contain_text('Spielvideo · Anbieter')
    assert not display_calls
    tap('cloud:buffer-details')
    expect(popup).to_contain_text('Ausgabe 3840 × 2160 · ca. 30 Hz')
    expect(popup).to_contain_text('Decoder VA-API · energieeffizient laut Browser')
    expect(popup).to_contain_text('Decoder FFmpeg · laut Browser nicht energieeffizient')
    expect(popup).to_contain_text('Intel-Videoeinheit im Cloud-Browser aktiv')
    expect(popup.locator('[data-action^="os:hdmi-"]')).to_have_count(0)
    assert display_calls==[dict(action='display-mode')]
    check_tv_dialog(page,'Messwerte & Tests')
    tap('cloud:buffer')
    tap('dismiss')
    tap('cloud:luna-check','main')
    with page.expect_response('**/api/launch'):
        tap('cloud:luna')
    assert launches[-1]==dict(id='screen:stock:native:direct:luna')
    print('OK · AK1 stream preferences, Intel opt-out, display and decoder reports')


def test(browser, pc, *, intel=False):
    page=browser.new_page(viewport=dict(width=800,height=480),has_touch=True)
    page.add_init_script("localStorage.setItem('zocko.osPadReady','true')")
    errors, requests=[], []
    page.on('pageerror',lambda e: errors.append(str(e)))
    game=dict(id='mrrescue',name='Mr. Rescue',installed=False,source='PortMaster',detail='LÖVE',available=True,mb=320)
    steam=dict(id='app_steam',name='Steam',available=True,native=False)
    device=dict(arch='x86_64' if pc else 'arm64',model='Steam Deck' if pc else 'Raspberry Pi 5',ramMiB=3900,freeMB=20)
    if intel:device.update(model='ZOCKO PC',intelCompact=True)
    data=dict(platform='linux',hardware=device,apps=[steam],games=[],localTitles=[])
    arm=dict(pagesize=16384,ready=False,canInstall=False,fex=False,proton=False,message='16 KiB · <img src=x>')
    job=dict(busy=False,failed=False,message='',job='',free=14,minimum=10)
    exe=dict(id='a'*32,name='Windows <svg>',source='Wine',detail='Test.exe')
    state=dict(ok=True,busy=False,stage='idle',message='',source='',count=0,bytes=0,verified=0,skipped=0)
    sessions, operations=[], []
    live, polls={}, []
    hdmi_calls=[]
    downloads=dict(ok=True,running=0)
    steam_calls=[]
    steam_page={}
    boost_calls=[]
    boost=dict(enabled=False,available=True,traffic='2 Mbit/s',fail=False)
    def network(route):
        req=route.request
        if req.url==URL:return route.fulfill(content_type='text/html',body=PAGE)
        if not req.url.startswith(URL+'api/'):return route.abort()
        if req.url.endswith('/apps'):return route.fulfill(json=data)
        if req.url.endswith('/steam-library'):
            return route.fulfill(json=dict(ok=True,steamGames=data.get('steamGames',[])))
        if req.url.endswith('/download-status'):return route.fulfill(json=downloads)
        if req.url.endswith(('/steam-game','/launch','/browser')):
            steam_calls.append(req.post_data_json)
            return route.fulfill(json=dict(ok=True))
        if req.url.endswith('/os'):
            body=req.post_data_json
            action=body['action']
            if action.startswith('hdmi-'):
                assert not pc
                hdmi_calls.append(body)
                if action=='hdmi-test':
                    target='1280 × 720 · 59,94 Hz' if body.get('preset')=='720p' else '1920 × 1080 · 60 Hz'
                    return route.fulfill(json=dict(ok=True,state='testing',seconds=12,id='abc',previous='3840 × 2160 · 30 Hz',target=target))
                return route.fulfill(json=dict(ok=True,state='available',previous='3840 × 2160 · 30 Hz',targets={'1080p':60,'720p':59.94}))
            if action=='display-mode':
                assert (not pc or intel) and body==dict(action='display-mode')
                hdmi_calls.append(body)
                return route.fulfill(json=dict(ok=True,display=dict(width=3840,height=2160,hz=30)))
            if action=='stream-library':return route.fulfill(json=dict(ok=True,**live))
            if action=='sessions':
                polls.append(True)
                return route.fulfill(json=dict(ok=True,sessions=sessions))
            if action in ('session-end','session-resume'):
                operations.append(body)
                if action=='session-end':
                    target=next(s for s in sessions if s['id']==body['id'])
                    late = target.get('game')=='screen:luna'
                    if not target.get('stalled'):sessions.remove(target)
                    if late:return route.fulfill(json=dict(ok=False,closing=True,error='Das Spiel wird beendet …'))
                return route.fulfill(json=dict(ok=True))
            if action=='web-action':
                return route.fulfill(json=dict(ok=True,menu=steam_page.pop('menu','')))
            if action=='status':
                return route.fulfill(json=dict(ok=True,ethernet=True,wifi=False,radio=True,networks=[]))
            if action.startswith(('boost-','net-')) or action=='link-speed':
                boost_calls.append(body)
                if action=='link-speed':
                    return route.fulfill(json=dict(ok=True,note='Lokale Verbindung',links=[
                        dict(label='LAN',speed='1000 Mbit/s',detail='Ethernet',traffic=boost['traffic'],active=True),
                        dict(label='WLAN',speed='433 Mbit/s',detail='5 GHz · <img src=x>',traffic='',active=False)]))
                if action=='net-test':
                    if boost['fail']:return route.fulfill(json=dict(ok=False,error='Offline <img>'))
                    return route.fulfill(json=dict(ok=True,busy=True,message='Messung läuft'))
                if action=='net-result':
                    return route.fulfill(json=dict(ok=True,busy=False,message='121 Mbit/s'))
                if action=='boost-dynamic':boost.update(enabled=True,dynamic=True)
                if action=='boost-on':boost.update(enabled=True,available=False,dynamic=False)
                if action=='boost-cloud-on':boost.update(enabled=True,cloud=True)
                if action=='boost-cloud-off':boost.update(cloud=False)
                if action=='boost-off':boost.update(enabled=False,cloud=False,dynamic=False)
                return route.fulfill(json=dict(ok=True,pc=pc,enabled=boost['enabled'],active=boost['enabled'],
                                   cloud=boost.get('cloud',False),lastCloud=dict(priority=True,gpu=True,mhz=806,gpuPollMs=16,memoryHint=True),
                                   available=boost['available'],canDynamic=not pc and boost['available'],minMHz=1500,maxMHz=2400,dynamic=boost.get('dynamic',False),mhz=2400,temp=54,message='Temperatur prüfen'))
            if action.startswith(('games-','native-')):requests.append(body)
            if action.startswith(('rom-', 'share-')):
                requests.append(body)
            if action.startswith('rom-'):
                if action in ('rom-scan','rom-card-scan'):
                    state.update(stage='ready',source='card' if 'card' in action else 'usb',
                                 token='short',count=2,bytes=5*1024**3,skipped=0,message="Bereit")
                if action=='rom-import':
                    state.update(stage='copy',busy=True,done=1024**3,message="Kopiere")
                if action=='rom-status' and state['stage']=='copy':
                    state.update(stage='done',busy=False,verified=2,allVerified=True,message='Kopien geprüft')
                if action=='rom-cancel':
                    state.update(stage='cancelled',token='',message='Import abgebrochen')
                return route.fulfill(json=state)
            if action=='share-start':
                return route.fulfill(json=dict(ok=True,active=True,code="01001001",url="http://192.168.3.8:2222/",count=0,seconds=300))
            if action.startswith('share-'):
                return route.fulfill(json=dict(ok=True,active=False,count=0,message=''))
            if action=='ota-storage':
                return route.fulfill(json=dict(ok=True,freeMiB=51500,total=54,slot='A',bootFreeMiB=2450,bootTotalMiB=3072,expand=False))
            if action=='ports-list':
                item=dict(name="Mr. Rescue",status="LÖVE",reason="Spieldaten mit LÖVE",arch=["aarch64","x86_64"],genres=["arcade"],
                          requirements=[],runtime=["LÖVE"],archiveMB=12,complete=True,game="mrrescue",installed=False)
                return route.fulfill(json=dict(ok=True,total=1,supported=1,count=1,page=0,pages=1,arch=device["arch"],
                                  free=512,release="2026-12-19",complete=True,loading=False,message="",entries=[item]))
            if action.startswith(('android-', 'graphics-', 'requirements-')):
                requests.append(body)
            if action=='android-check':
                return route.fulfill(json=dict(ok=True,token='test'))
            if action.startswith('graphics-'):
                return route.fulfill(json=dict(ok=True,mode=body.get("mode","auto"),label="Ausgewogen",device="GPU <img>",
                                  summary="Startauflösung 1280 × 720",note="Nur dieses Spiel"))
            if action.startswith('requirements-') and body['id']=='1815780':
                if action=='requirements-refresh':
                    steam_page['item']=dict(id='1815780',name='Asphalt Legends',free=True,current=True,date='2026-12-28',linux=False,ramMiB=8192,storageMB=10000)
                return route.fulfill(json=dict(ok=True,item=steam_page.get('item')))
            if action.startswith('requirements-'):
                item=None
                if action=='requirements-refresh':
                    item=dict(id='123',name="Test <img>",deck=2,source="Linux",processor="64 bit",date="2026-12-28",
                              graphics="<img src=x>",ramMiB=8192,storageMB=3000,linux=True)
                    device["requirements"]={"123":item}
                return route.fulfill(json=dict(ok=True,item=item))
            if action=='games-status':
                if pc:return route.fulfill(json=dict(ok=True,free=14,minimum=4,wine=True,games=[exe]))
                return route.fulfill(json=dict(ok=True,arm=arm,**job))
            if action in ('games-arm','games-fex') and not pc:
                job.update(busy=True,failed=False,job=action[6:],
                           message='Valve-Paket wird geladen.' if action=='games-arm' else 'Arch-Linux-Abbild wird geladen.')
                return route.fulfill(json=dict(ok=True,**job))
            if action=='native-install':
                game['installed']=True
                data['localTitles']=[dict(game,id='native:mrrescue')]
            if action.startswith('native-'):
                return route.fulfill(json=dict(ok=True,free=4200,arch=device['arch'],games=[game],message='Fertig'))
        return route.fulfill(json=dict(ok=True,ready=True,players=[],items=[]))
    page.route('**/*',network)
    page.set_default_timeout(5000)
    page.goto(URL)
    def tap(key,root='#popup'):
        page.locator(root+' [data-action="'+key+'"]').first.tap()
    if intel:
        check_intel_stream(page,tap,live,steam_calls,hdmi_calls)
        assert not errors,errors
        page.close()
        return
    check_boost(page,tap,pc,boost_calls,boost)
    closed_calls=list(boost_calls)
    if pc:
        tap('os:ota-storage','body')
        expect(page.locator('#popup')).to_contain_text('ROMs, Spiele und Daten')
        expect(page.locator('#popup')).to_contain_text('Startdateien von GALAXIO OS')
        tap('os:roms')
        expect(page.locator('#popup [data-action="os:rom-usb"]')).to_be_visible()
        expect(page.locator('#popup [data-action="os:rom-card"]')).to_have_count(0)
        tap('dismiss')
        state['cardSource']=True
        tap('os:roms','body')
        expect(page.locator('#popup [data-action="os:rom-card"]')).to_contain_text('Alte ROMs übernehmen')
        tap('dismiss')
        state.pop('cardSource')
        requests.clear()
    if not pc:
        tap('os:ota-storage','body')
        expect(page.locator('#popup')).to_contain_text('Startpartition für Windows und ROMs')
        tap('os:roms')
        tap('os:rom-drive')
        expect(page.locator('#popup [data-action="os:rom-use"]')).to_be_visible()
        check_tv_dialog(page,'USB-Spielespeicher')
        tap('os:roms')
        tap('os:rom-usb')
        tap('os:rom-scan')
        expect(page.locator('#popup')).to_contain_text('5 GiB')
        tap('os:rom-cancel')
        tap('os:roms')
        tap('os:rom-card')
        check_tv_dialog(page,'Spiele der Startkarte')
        tap('os:rom-card-scan')
        assert not any(r['action']=='rom-import' for r in requests)
        tap('os:rom-import')
        expect(page.locator('#popup')).to_contain_text('Kopien geprüft')
        assert requests.count(dict(action='rom-import',token='short',confirm='yes'))==1
        tap('os:roms')
        tap('os:share')
        assert not any(r['action']=='share-start' for r in requests)
        tap('os:share-start')
        expect(page.locator('#popup')).to_contain_text('01001001')
        assert requests.count(dict(action='share-start',confirm='yes'))==1
        tap('os:share-stop')
        tap('dismiss')
        requests.clear()
    tap('page:1','body')
    if not pc:
        tap('book:device','main')
        check_tv_dialog(page,'Gerät und Apps')
        tap('dismiss')
    tap('games:home','main')
    if not pc:
        check_tv_dialog(page,'Lokal spielen')
        print('OK · Raspberry Pi 5 kiosk dialogs from 720p to 4K')
    for w,h in ((320,640),(568,320),(800,480),(1280,800)):
        page.set_viewport_size(dict(width=w,height=h))
        assert page.evaluate("""() => [...document.querySelectorAll('#popup button,#popup .dialog')].every(e=>e.scrollWidth<=e.clientWidth+1)""")
        if os.getenv('ZOCKO_CAPTURE'):
            page.screenshot(path=os.path.join(os.environ['ZOCKO_CAPTURE'],f"local-{w}-{pc}.png"))
    tap('games:ports')
    tap('games:ports:search')
    tap('games:ports:key:m')
    assert page.locator('#ports-search').input_value()=='m'
    tap('games:ports:go')
    tap('games:ports:show:0')
    tap('games:native:mrrescue')
    tap('games:install:mrrescue')
    assert all(r['action']=='native-status' for r in requests)
    tap('games:yes-install:mrrescue')
    expect(page.locator('#popup [data-action="games:native:mrrescue"]')).to_be_visible()
    expect(page.locator('#popup')).to_contain_text('Fertig')
    assert requests.count(dict(action='native-install',id='mrrescue',confirm='yes'))==1
    tap('dismiss')
    tap('filter:2','main')
    page.locator('#book-grid [data-item="zlocal:native:mrrescue"]').focus()
    page.evaluate("()=>{window.padKey('select');window.padKeyUp('select')}")
    expect(page.locator('#popup [data-action="games:yes-remove:mrrescue"]')).to_be_visible()
    assert page.locator('#popup .sel').inner_text()=='Abbrechen'
    tap('dismiss')
    assert all(r['action']!='native-remove' for r in requests)
    page.locator('#book-grid [data-item="zlocal:native:mrrescue"]').tap()
    tap('games:graphics:zlocal:native:mrrescue')
    tap('games:profile:performance:zlocal:native:mrrescue')
    expect(page.locator('#popup')).to_contain_text('✓ Leistung')
    assert dict(action='graphics-set',id='zlocal:native:mrrescue',mode='performance') in requests
    assert not page.locator('#popup img').count()
    tap('quality:title:zlocal:native:mrrescue')
    tap('games:graphics:zlocal:native:mrrescue')
    tap('games:profile:auto:zlocal:native:mrrescue')
    expect(page.locator('#popup')).to_contain_text('✓ Automatisch')
    tap('dismiss')
    page.locator('#book-grid [data-item="zlocal:native:mrrescue"]').tap()
    tap('games:play:mrrescue')
    expect(page.locator('#popup')).to_be_hidden()
    assert dict(action='native-play',id='mrrescue') in requests
    tap('games:home','main')
    tap('games:more')
    if pc:expect(page.locator('#popup [data-action="games:android"]')).to_have_count(0)
    tap('games:lookup')
    for n in '123':tap('games:digit:'+n)
    tap('games:find')
    expect(page.locator('#popup')).to_contain_text('App-ID 123')
    assert not any(r['action']=='requirements-refresh' for r in requests)
    tap('games:fetch:123')
    expect(page.locator('#popup')).to_contain_text('Spielbar')
    expect(page.locator('#popup')).to_contain_text('RAM prüfen')
    assert dict(action='requirements-refresh',confirm='yes',id='123') in requests
    assert not page.locator('#popup img').count()
    tap('games:home')
    if pc:
        tap('games:windows')
        tap('games:exe:'+exe['id'])
        expect(page.locator('#popup')).to_contain_text('Windows <svg>')
        tap('games:run:'+exe['id'])
        expect(page.locator('#popup')).to_be_hidden()
        assert dict(action='games-exe',id=exe['id'],confirm='yes') in requests
    else:
        tap('games:more')
        tap('games:android')
        tap('games:android:guide')
        tap('games:android')
        tap('games:android:check')
        expect(page.locator('#popup')).to_contain_text('Speichere vorher')
        assert not any(r['action']=='android-boot' for r in requests)
        tap('games:android:start')
        expect(page.locator('#popup')).to_contain_text('Der Pi startet neu')
        assert dict(action='android-boot',confirm='yes',token='test') in requests
        tap('dismiss')
        check_arm_setup(page,tap,arm,job,requests,data,steam_calls)
        check_arm_library(page,tap,data,steam_calls)
    tap('filter:4','main')
    expect(page.locator('#book-grid [data-item="game_stardew"]')).to_contain_text('Platz prüfen')
    ids=[a['steamId'] for a in json.loads((ROOT/'linux/catalog.json').read_text())['apps'] if a.get('steamId')]
    assert page.evaluate("ids=>ids.every(steamId=>window.zockoCompatibility({steamId},{}).note.includes('Steam-Minimum'))",ids)
    # A Steam page may request review only, never automatic installation.
    page.set_viewport_size(dict(width=1280,height=720))
    tap('page:6','body')
    tap('free:home','main')
    check_tv_dialog(page,'Free-to-Play')
    tap('free:title:1815780')
    expect(page.locator('#popup [data-action="free:cloud:1815780"]')).to_be_visible()
    if pc:
        assert not page.locator('#popup [data-action="free:store:1815780"]').count()
        expect(page.locator('#popup [data-action="deck:status"]')).to_be_visible()
        steam['native']=True
    assert not steam_calls
    tap('free:cloud:1815780')
    expect(page.locator('#popup')).to_be_hidden()
    assert steam_calls==[dict(id='screen:direct:pick-asphalt')]
    steam_calls.clear()
    steam_page['menu']='steam:1815780'
    device['freeMB']=40000
    page.evaluate("window.dispatchEvent(new Event('focus'))")
    expect(page.locator('#popup [data-action="free:check:1815780"]')).to_be_visible()
    assert not steam_calls
    assert not page.locator('#popup [data-action="free:confirm:1815780"]').count()
    tap('free:check:1815780')
    expect(page.locator('#popup [data-action="free:confirm:1815780"]')).to_be_visible()
    check_tv_dialog(page,'Asphalt Legends')
    if not pc:
        expect(page.locator('#popup')).to_contain_text('ARM64-Proton')
        if os.getenv('ZOCKO_CAPTURE'):
            page.screenshot(path=os.path.join(os.environ['ZOCKO_CAPTURE'],'asphalt.png'))
    tap('free:confirm:1815780')
    expect(page.locator('#popup button.sel')).to_have_text('Abbrechen')
    tap('free:title:1815780')
    assert not steam_calls
    tap('free:confirm:1815780')
    tap('free:install:1815780')
    expect(page.locator('#popup')).to_contain_text('Anfrage an Steam gesendet')
    assert steam_calls==[dict(action='install',id='1815780',confirm='yes')]
    data['steamGames']=[dict(id='steam:1815780',name='Asphalt Legends',native=True,available=True)]
    tap('free:refresh:1815780')
    tap('free:play:1815780')
    expect(page.locator('#popup')).to_be_hidden()
    assert steam_calls[-1]==dict(id='steam:1815780')
    tap('free:home','main')
    tap('free:title:599390')
    expect(page.locator('#popup [data-action="games:native:wesnoth"]')).to_be_visible()
    tap('dismiss')
    assert boost_calls==closed_calls  # Live polling ended on dismissal.
    # Hold the same canvas and keep input away from a parked game.
    tap('page:0','body')
    hub=page.locator('.play-hub')
    expect(hub.locator('.main.sel')).to_have_text('Bibliothek')
    expect(page.locator('main [data-item="jet"]')).to_have_count(0)
    page.keyboard.press('Enter')
    page.locator('main [data-action="run"][data-item="jet"]').first.click()
    flight=page.locator('#jetstrom-flight')
    expect(flight).to_be_visible()
    page.evaluate('window.firstCanvas=document.querySelector("#jetstrom-flight")')
    page.keyboard.press('Enter')
    page.keyboard.press('F9')
    expect(flight).to_be_hidden()
    expect(page.locator('#popup button.sel')).to_have_text('Weiterspielen')
    expect(hub.locator('h1')).to_have_text('Jetstrom')
    expect(hub).to_contain_text('Pausiert')
    expect(page.locator('#os-playing')).to_be_hidden()
    page.keyboard.press('ArrowRight')
    page.keyboard.press('Enter')
    check_tv_dialog(page,'Spiel beenden?')
    expect(page.locator('#popup button.sel')).to_have_text('Abbrechen')
    page.keyboard.press('Enter')
    tap('dismiss')
    tap('session:play:internal','main')
    expect(flight).to_be_visible()
    assert flight.evaluate('el=>el===window.firstCanvas')
    page.keyboard.press('F9')
    tap('dismiss')
    tap('page:1','body')
    page.locator('main [data-item="demo:kurvenwind"]').first.click()
    expect(page.locator('#popup')).to_contain_text('Beende dieses Spiel')
    assert page.locator('#console').count()==0
    tap('session:ask:internal')
    tap('session:end:internal')
    expect(flight).to_have_count(0)
    expect(page.locator('#os-playing')).to_be_hidden()
    tap('page:1','body')
    page.locator('main [data-item="demo:kurvenwind"]').first.click()
    console=page.locator('#console')
    expect(console).to_be_visible()
    page.evaluate('window.firstCanvas=document.querySelector("#console canvas")')
    page.keyboard.press('F9')
    expect(console).to_be_hidden()
    expect(hub.locator('h1')).to_have_text('Kurvenwind')
    expect(page.locator('main [data-item="jet"]')).to_have_count(0)
    tap('session:play:internal')
    assert console.evaluate('e=>e.querySelector("canvas")===window.firstCanvas')
    expect(console).to_be_visible()
    page.keyboard.press('F9')
    tap('session:ask:internal')
    tap('session:end:internal')
    expect(console).to_have_count(0)
    # Home must refocus the same token. Browser windows are not games.
    game_id='a'*32
    sessions.extend([dict(id='b'*32,kind='web',game='browser'),dict(id=game_id,kind='local',game='steam:1815780')])
    page.evaluate("window.dispatchEvent(new Event('focus'))")
    expect(hub.locator('h1')).to_have_text('Asphalt Legends')
    expect(hub.locator('.main.sel')).to_have_text('Weiterspielen')
    expect(hub.locator('p')).to_have_text('Steam')
    # Focus and immediate menu activation share the same in-flight session check.
    before=len(polls)
    page.evaluate('''() => {
        for(let i=0;i<2;i++)document.dispatchEvent(new KeyboardEvent('keydown',{key:'F9'}));
    }''')
    expect(page.locator('#popup .main')).to_have_text('Weiterspielen')
    assert len(polls)==before+1
    tap('dismiss')
    if os.getenv('ZOCKO_CAPTURE') and pc:
        page.set_viewport_size(dict(width=1920,height=1080))
        page.screenshot(path=os.path.join(os.environ['ZOCKO_CAPTURE'],'active.png'))
        page.set_viewport_size(dict(width=800,height=480))
    page.keyboard.press('F9')
    tap('session:play:'+game_id)
    expect(page.locator('#popup')).to_be_hidden()
    assert operations==[dict(action='session-resume',id=game_id)]
    tap('page:1','body')
    expect(page.locator('#os-playing')).to_contain_text('Asphalt Legends')
    page.locator('main [data-action="run"][data-item="jet"]').first.click()
    expect(page.locator('#popup')).to_contain_text('Beende dieses Spiel')
    expect(flight).to_have_count(0)
    tap('session:ask:'+game_id)
    expect(page.locator('#popup button.sel')).to_have_text('Abbrechen')
    assert len(operations)==1
    tap('session:end:'+game_id)
    expect(page.locator('#popup')).to_be_hidden()
    assert operations[-1]==dict(action='session-end',id=game_id,confirm='yes')
    assert len(sessions)==1 and sessions[0]['kind']=='web'
    sessions.clear()
    expect(page.locator('#os-playing')).to_be_hidden()
    # No last-played fallback masquerades as a live cloud game.
    tap('page:0','body')
    expect(hub.locator('.main.sel')).to_have_text('Bibliothek')
    if os.getenv('ZOCKO_CAPTURE') and pc:
        page.set_viewport_size(dict(width=1920,height=1080))
        page.screenshot(path=os.path.join(os.environ['ZOCKO_CAPTURE'],'idle.png'))
    token='c'*24
    live.update(games=[dict(id=token,provider='luna',name='A long <img> adventure around the world without a break')],playing=dict(luna=token))
    sessions.append(dict(id=game_id,kind='stream',game='screen:luna'))
    page.evaluate("window.dispatchEvent(new Event('focus'))")
    expect(hub.locator('h1')).to_have_text(live['games'][0]['name'])
    expect(hub.locator('h1 img')).to_have_count(0)
    expect(hub.locator('[data-action^="session:ask:"]')).to_have_text('Verbindung beenden')
    for w,h in ((320,640),(568,320),(800,480),(1280,720),(1920,1080),(2560,1440),(3840,2160)):
        page.set_viewport_size(dict(width=w,height=h))
        boxes=page.evaluate('''async ()=>{
            await document.fonts.ready;
            await new Promise(requestAnimationFrame);
            const h=document.querySelector('.play-hub');
            const b=h.getBoundingClientRect(), act=h.querySelector('.actions').getBoundingClientRect();
            const r=h.querySelector('.pill').getBoundingClientRect();
            return [act.bottom, b.bottom, act.right, b.right, r.top, b.top, innerWidth];
        }''')
        bottom,y2,right,x2,top,y1,width=boxes
        if os.getenv('ZOCKO_CAPTURE') and w in (320,1280):
            page.screenshot(path=os.path.join(os.environ['ZOCKO_CAPTURE'],f'hub-{w}.png'))
        assert bottom<y2 and right<x2<=width and top>y1,(w,h,boxes)
    live['playing']={}
    page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
    expect(hub.locator('h1')).not_to_contain_text('adventure')
    page.keyboard.press('ArrowRight')
    page.keyboard.press('Enter')
    expect(page.locator('#popup button.sel')).to_have_text('Abbrechen')
    tap('session:end:'+game_id)
    expect(hub.locator('.main.sel')).to_have_text('Bibliothek')
    expect(page.locator('#toast')).to_have_text('Verbindung geschlossen.')
    page.set_viewport_size(dict(width=800,height=480))
    # Home returns directly to a safe choice. A second session needs its own
    # confirmation, and a still-running process must never get a success toast.
    second='e'*32
    sessions.extend([dict(id=game_id,kind='stream',game='screen:xbox'),
                     dict(id=second,kind='local',game='zlocal:native:kipu',stalled=True)])
    page.evaluate("window.dispatchEvent(new Event('blur')); window.dispatchEvent(new Event('focus'))")
    expect(page.locator('#popup button.sel')).to_have_text('Weiterspielen')
    tap('session:next:'+game_id)
    tap('session:next:'+second)
    tap('session:ask:'+game_id)
    expect(page.locator('#popup button.sel')).to_have_text('Abbrechen')
    tap('session:end:'+game_id)
    expect(page.locator('#popup')).to_be_hidden()
    expect(page.locator('#toast')).to_have_text('Verbindung geschlossen.')
    assert [s['id'] for s in sessions]==[second]
    page.keyboard.press('F9')
    tap('session:ask:'+second)
    tap('session:end:'+second)
    expect(page.locator('#popup')).to_contain_text('Die Sitzung läuft noch.')
    sessions[0].update(closing=True,windowMissing=True,canStop=True,stalled=False)
    tap('dismiss')
    page.keyboard.press('F9')
    tap('session:stopAsk:'+second)
    expect(page.locator('#popup button.sel')).to_have_text('Abbrechen')
    tap('session:stop:'+second)
    expect(page.locator('#toast')).to_have_text('Spiel beendet.')
    assert operations[-1]==dict(action='session-end',id=second,confirm='stop-local')
    sessions.append(dict(id=game_id,kind='stream',game='screen:xbox',popup=True))
    page.evaluate("window.dispatchEvent(new Event('blur')); window.dispatchEvent(new Event('focus'))")
    expect(page.locator('#popup button.sel')).to_have_text('Zum Fenster')
    tap('session:ask:'+game_id)
    expect(page.locator('#popup button.sel')).to_have_text('Abbrechen')
    tap('session:end:'+game_id)
    expect(page.locator('#toast')).to_have_text('Fenster geschlossen.')
    assert operations[-1]==dict(action='session-end',id=game_id,confirm='close-popup')
    sessions.append(dict(id=game_id,kind='stream',game='screen:xbox',closing=True,
                         background=True,windowMissing=True))
    page.keyboard.press('F9')
    expect(page.locator('#popup')).to_contain_text('Cloud-Browser läuft noch')
    assert not page.locator('#popup [data-action^="session:stopAsk:"]').count()
    sessions[0]['canStop']=True
    tap('session:stopAsk:'+game_id)
    expect(page.locator('#popup button.sel')).to_have_text('Abbrechen')
    tap('session:stop:'+game_id)
    expect(page.locator('#toast')).to_have_text('Cloud-Sitzung beendet.')
    assert operations[-1]==dict(action='session-end',id=game_id,confirm='stop-stream')
    # A provider that never mapped a game window must not trap Home in a
    # refresh-only loop. Exercise both the manual and automatic recovery.
    sessions.append(dict(id=game_id,kind='stream',game='screen:xbox',starting=True,remaining=15))
    page.evaluate("window.dispatchEvent(new Event('focus'))")
    expect(hub.locator('[data-action^="session:ask:"]')).to_have_text('Start freigeben')
    hub.locator('.main').click()
    expect(page.locator('#popup')).to_contain_text('15 Sekunden')
    sessions[0]['remaining']=12
    tap('session:show')
    expect(page.locator('#popup')).to_contain_text('12 Sekunden')
    sessions[0]['remaining']=9
    expect(page.locator('#popup')).to_contain_text('9 Sekunden')
    tap('session:ask:'+game_id)
    expect(page.locator('#popup button.sel')).to_have_text('Abbrechen')
    tap('session:end:'+game_id)
    expect(hub.locator('.main')).to_have_text('Bibliothek')
    expect(page.locator('#popup')).to_be_hidden()
    assert operations[-1]==dict(action='session-end',id=game_id,confirm='yes')
    sessions.append(dict(id=game_id,kind='stream',game='screen:luna',starting=True))
    page.evaluate("window.dispatchEvent(new Event('focus'))")
    expect(hub.locator('[data-action^="session:ask:"]')).to_have_text('Start freigeben')
    hub.locator('.main').click()
    expect(page.locator('#popup')).to_contain_text('15 Sekunden')
    sessions.clear()
    tap('session:show')
    expect(page.locator('#popup')).to_be_hidden()
    expect(hub.locator('.main')).to_have_text('Bibliothek')
    tap('page:2','body')
    tap('cloud:0','main')
    tap('cloud:luna-check','main')
    with page.expect_response('**/api/launch'):
        tap('cloud:luna')
    assert steam_calls[-1]==dict(id='screen:direct:luna'),steam_calls[-1]
    tap('cloud:buffer','main')
    expect(page.locator('#popup')).to_contain_text('✓ Direkt')
    if not pc:
        check_tv_dialog(page,'Stream einstellen')
        assert hdmi_calls==[dict(action='hdmi-status')]
        expect(page.locator('#popup [data-action="os:hdmi-test-720"]')).to_have_text('720p testen · 59,94 Hz')
        tap('os:hdmi-test')
        expect(page.locator('#popup')).to_contain_text('Ist das Bild gut zu sehen?')
        assert hdmi_calls[-1]==dict(action='hdmi-test',confirm='yes')
        tap('os:hdmi-restore')
        expect(page.locator('#popup')).to_contain_text('HDMI · Bildausgabe')
        assert hdmi_calls[-1]==dict(action='hdmi-restore',id='abc')
        page.keyboard.press('Escape')
        tap('cloud:buffer','main')
        tap('os:hdmi-test-720')
        expect(page.locator('#popup')).to_contain_text('1280 × 720 · 59,94 Hz')
        assert hdmi_calls[-1]==dict(action='hdmi-test',confirm='yes',preset='720p')
        expect(page.locator('#popup button.sel')).to_have_attribute('data-action','os:hdmi-restore')
        tap('os:hdmi-restore')
        expect(page.locator('#popup')).to_contain_text('HDMI · Bildausgabe')
        page.keyboard.press('Escape')
    else:
        tap('dismiss')
    tap('cloud:buffer','main')
    if pc:
        expect(page.locator('#popup [data-action="cloud:buffer-video"]')).to_have_count(0)
    else:
        tap('cloud:buffer-video')
        expect(page.locator('#popup')).to_contain_text('✓ 720p bevorzugen')
        check_tv_dialog(page,'Spielvideo')
        tap('cloud:buffer-video-native')
        expect(page.locator('#popup')).to_contain_text('Spielvideo · Anbieter')
        tap('dismiss')
        tap('cloud:luna-check','main')
        with page.expect_response('**/api/launch'):
            tap('cloud:luna')
        assert steam_calls[-1]==dict(id='screen:native:direct:luna')
        tap('cloud:buffer','main')
        tap('cloud:buffer-video')
        tap('cloud:buffer-video-hd')
        expect(page.locator('#popup')).to_contain_text('Spielvideo · 720p')
    tap('dismiss')
    sessions.append(dict(id=game_id,kind='stream',game='screen:luna',streamMode='buffer'))
    live['displayDelay']=dict(luna=36)
    live['displayPeak']=dict(luna=85,xbox=200)
    tap('cloud:buffer','main')
    expect(page.locator('#popup')).to_contain_text('Fenster gestartet mit Ruhiges Bild')
    expect(page.locator('#popup')).to_contain_text('Browser ca. 36 ms')
    expect(page.locator('#popup [data-action="os:hdmi-test"]')).to_have_count(0)
    expect(page.locator('#popup [data-action="os:hdmi-test-720"]')).to_have_count(0)
    tap('cloud:buffer-details')
    expect(page.locator('#popup')).to_contain_text('Browser ca. 36 ms · Spitze 85 ms')
    expect(page.locator('#popup')).not_to_contain_text('Spitze 200 ms')
    if pc:
        expect(page.locator('#popup')).not_to_contain_text('Ausgabe')
    else:
        expect(page.locator('#popup')).to_contain_text('Ausgabe 3840 × 2160 · ca. 30 Hz (33 ms/Bild)')
        expect(page.locator('#popup')).to_contain_text('Nach dem Spiel 60 Hz prüfen')
    expect(page.locator('#popup [data-action^="os:hdmi-"]')).to_have_count(0)
    expect(page.locator('#popup [data-action="cloud:buffer-trial"]')).to_have_count(0)
    tap('cloud:buffer')
    tap('session:show')
    expect(page.locator('#popup')).to_contain_text('Verbindung beenden')
    tap('dismiss')
    sessions.clear()
    live['networkHealth']=dict(luna=[4,5,7,1920,1080,60,13,1,37],xbox=[6,0,9,1280,720,60,-1,2])
    live['playback']=dict(luna=[54,10],xbox=[60,0])
    live['coreLoad']=dict(luna=[0,25,100,98],xbox=[100,100,100,100])
    live['resourceLoad']=dict(luna=[26,0,9,500,960],xbox=[-1,4,0,-1,-1])
    for key,prefix in [('direct','direct:'),('buffer','buffer:'),('default','')]:
        tap('cloud:buffer','main')
        expect(page.locator('#popup')).to_contain_text('RTT 37 ms · Browser ca. 36 ms')
        if pc:
            expect(page.locator('#popup')).not_to_contain_text('Standard 720p')
        else:
            expect(page.locator('#popup')).to_contain_text('Standard 720p · Ziel 60 FPS')
            expect(page.locator('#popup')).to_contain_text('Empfangen 1920 × 1080 · 60 FPS')
        expect(page.locator('#popup')).not_to_contain_text('CPU je Kern')
        check_tv_dialog(page,'Stream einstellen')
        tap('cloud:buffer-details')
        expect(page.locator('#popup')).to_contain_text('H.264 · RTT 37 ms · Puffer 13 ms')
        expect(page.locator('#popup')).to_contain_text('HEVC · Dekodierung 9 ms/Bild')
        expect(page.locator('#popup')).not_to_contain_text('Puffer -1')
        expect(page.locator('#popup [data-action="os:boost"]')).to_have_text('Spiele-Boost & Netzwerk')
        expect(page.locator('#popup')).to_contain_text('Verlust 0,5 %')
        expect(page.locator('#popup')).to_contain_text('Wiedergabe 54 FPS · 10 % verworfen')
        expect(page.locator('#popup')).to_contain_text('Xbox · 1280')
        if pc or key=='default':
            expect(page.locator('#popup')).not_to_contain_text('CPU je Kern')
        else:
            expect(page.locator('#popup')).to_contain_text('CPU je Kern 0 / 25 / 100 / 98 %')
            expect(page.locator('#popup')).to_contain_text('CPU je Kern 100 / 100 / 100 / 100 %')
        check_tv_dialog(page,'Messwerte & Tests')
        resources=page.locator('#popup [data-action="cloud:buffer-resources"]')
        if pc or key=='default':
            expect(resources).to_have_count(0)
        else:
            if key=='buffer':
                live.pop('resourceLoad')  # The samples expire before the next request.
            tap('cloud:buffer-resources')
            if key=='direct':
                table=page.locator('.stream-load')
                expect(table.locator('thead th')).to_have_text(['Messwert','Luna','Xbox'])
                expect(table.locator('td')).to_have_text(['26 %','–','0 %','4 %','9 %','0 %','500 MHz','–','960 MHz','–'])
            else:
                expect(page.locator('#popup')).to_contain_text('Keine aktuelle Messung')
                expect(page.locator('.stream-load')).to_have_count(0)
            check_tv_dialog(page,'Pi 5 · Wartezeiten & GPU')
            tap('cloud:buffer-details')
            expect(page.locator('#popup')).to_contain_text('CPU je Kern')
        if key=='buffer':
            live['coreLoad']=dict(luna=[0,25,101,98],xbox=[False,1,2,3])
            live['resourceLoad']=dict(luna=[101,0,0,500,960],xbox=[True,0,0,500,960])
        tap('cloud:buffer')
        tap('cloud:buffer-'+key)
        for profile in ('luna','luna-compat'):
            tap('cloud:luna-check','main')
            with page.expect_response('**/api/launch'):
                tap('cloud:'+profile)
            assert steam_calls[-1]==dict(id='screen:'+('' if profile.endswith('compat') else prefix)+profile),steam_calls[-1]
    tap('cloud:buffer','main')
    tap('cloud:buffer-details')
    if not pc:
        count=len(steam_calls)
        tap('cloud:buffer-trial')
        check_tv_dialog(page,'Luna mit kurzem Puffer testen?')
        expect(page.locator('#popup button.sel')).to_have_text('Zurück')
        tap('cloud:buffer-details')
        assert len(steam_calls)==count
        tap('cloud:buffer-trial')
        downloads['running']=1
        tap('cloud:buffer-try')
        expect(page.locator('#popup')).to_contain_text('alle Downloads abgeschlossen')
        assert len(steam_calls)==count
        downloads['running']=0
        tap('cloud:buffer-details')
        tap('cloud:buffer-trial')
        with page.expect_response('**/api/launch'):
            tap('cloud:buffer-try')
        assert steam_calls[-1]==dict(id='screen:trial:luna')
        tap('cloud:buffer','main')
        expect(page.locator('#popup')).to_contain_text('✓ Browserstandard')
        tap('cloud:buffer-details')
        tap('cloud:buffer-trial-xbox')
        check_tv_dialog(page,'Xbox mit kurzem Puffer testen?')
        expect(page.locator('#popup button.sel')).to_have_text('Zurück')
        expect(page.locator('#popup')).to_contain_text('Tonversatz')
        tap('cloud:buffer-details')
        assert len(steam_calls)==count+1
        tap('cloud:buffer-trial-xbox')
        with page.expect_response('**/api/launch'):
            tap('cloud:buffer-try-xbox')
        assert steam_calls[-1]==dict(id='screen:trial:xbox')
        sessions.append(dict(id=game_id,kind='stream',game='screen:xbox',streamMode='trial'))
        tap('cloud:buffer','main')
        expect(page.locator('#popup')).to_contain_text('✓ Browserstandard')
        expect(page.locator('#popup')).to_contain_text('Fenster gestartet mit Xbox-Test')
        tap('cloud:buffer-details')
        expect(page.locator('#popup [data-action^="cloud:buffer-trial"]')).to_have_count(0)
        sessions.clear()
    else:
        expect(page.locator('#popup [data-action^="cloud:buffer-trial"]')).to_have_count(0)
    tap('test')
    expect(page.locator('#popup')).to_contain_text('Bewege beide Sticks')
    tap('dismiss')
    tap('cloud:luna-check','main')
    check_tv_dialog(page,'Amazon Luna · Browser prüfen')
    expect(page.locator('#popup')).to_contain_text('Chromium')
    tap('dismiss')
    page.evaluate("""() => Object.defineProperty(window, 'RTCRtpReceiver', {
        configurable:true, value:{getCapabilities(kind) {
            if(kind==='audio')throw Error('not supported');
            return {codecs:[{mimeType:'video/VP9'}]};
        }}
    })""")
    tap('cloud:luna-check','main')
    expect(page.locator('#popup')).to_contain_text('H.264 nein · Opus unbekannt')
    expect(page.locator('#popup')).to_contain_text('Systemupdate')
    tap('dismiss')
    assert not errors,errors
    page.close()


with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path=os.getenv('ZOCKO_CHROMIUM'))
    test(browser,True,intel=True)
    for pc in (True,False):test(browser,pc)
    browser.close()
    print('OK · boost, LAN/WLAN, speed test consent, local games, ARM gates, Steam, requirements, Windows, installed ports')
