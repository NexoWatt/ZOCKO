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
        assert not popup.locator('[data-boost-toggle]').count()
        assert calls==[dict(action='link-speed')]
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
        assert not any(c['action']=='boost-off' for c in calls)
        tap('os:boost-confirm-off')
        expect(popup).to_contain_text('Nicht verfügbar')
        assert calls.count(dict(action='boost-off',confirm='yes'))==1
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


def test(browser, pc):
    page=browser.new_page(viewport=dict(width=800,height=480),has_touch=True)
    page.add_init_script("localStorage.setItem('zocko.osPadReady','true')")
    errors, requests=[], []
    page.on('pageerror',lambda e: errors.append(str(e)))
    game=dict(id='mrrescue',name='Mr. Rescue',installed=False,source='PortMaster',detail='LÖVE',available=True,mb=320)
    steam=dict(id='app_steam',name='Steam',available=True,native=False)
    device=dict(arch='x86_64' if pc else 'arm64',model='Steam Deck' if pc else 'Raspberry Pi 5',ramMiB=3900,freeMB=20)
    data=dict(platform='linux',hardware=device,apps=[steam],games=[],localTitles=[])
    arm=dict(pagesize=16384,ready=False,canInstall=False,fex=False,proton=False,message='16 KiB · <img src=x>')
    exe=dict(id='a'*32,name='Windows <svg>',source='Wine',detail='Test.exe')
    state=dict(ok=True,busy=False,stage='idle',message='',source='',count=0,bytes=0,verified=0,skipped=0)
    sessions, operations=[], []
    live, polls={}, []
    steam_calls=[]
    steam_page={}
    boost_calls=[]
    boost=dict(enabled=False,available=True,traffic='2 Mbit/s',fail=False)
    def network(route):
        req=route.request
        if req.url==URL:return route.fulfill(content_type='text/html',body=PAGE)
        if not req.url.startswith(URL+'api/'):return route.abort()
        if req.url.endswith('/apps'):return route.fulfill(json=data)
        if req.url.endswith(('/steam-game','/launch','/browser')):
            steam_calls.append(req.post_data_json)
            return route.fulfill(json=dict(ok=True))
        if req.url.endswith('/os'):
            body=req.post_data_json
            action=body['action']
            if action=='stream-library':return route.fulfill(json=dict(ok=True,**live))
            if action=='sessions':
                polls.append(True)
                return route.fulfill(json=dict(ok=True,sessions=sessions))
            if action in ('session-end','session-resume'):
                operations.append(body)
                if action=='session-end':
                    late = any(s.get('game')=='screen:luna' for s in sessions)
                    sessions.clear()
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
                if action=='boost-on':boost.update(enabled=True,available=False)
                if action=='boost-off':boost.update(enabled=False)
                return route.fulfill(json=dict(ok=True,enabled=boost['enabled'],active=boost['enabled'],
                                   available=boost['available'],mhz=2400,temp=54,message='Temperatur prüfen'))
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
                return route.fulfill(json=dict(ok=True,arm=arm,free=14,minimum=4 if pc else 10,wine=True,games=[exe]))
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
    check_boost(page,tap,pc,boost_calls,boost)
    closed_calls=list(boost_calls)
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
        assert not page.locator('#popup [data-action="games:android"]').count()
        tap('games:windows')
        tap('games:exe:'+exe['id'])
        expect(page.locator('#popup')).to_contain_text('Windows <svg>')
        tap('games:run:'+exe['id'])
        expect(page.locator('#popup')).to_be_hidden()
        assert dict(action='games-exe',id=exe['id'],confirm='yes') in requests
    else:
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
        tap('games:home','main')
        tap('games:arm')
        expect(page.locator('#popup')).to_contain_text('16 KiB')
        assert not page.locator('#popup img,[data-action="games:setup:arm"]').count()
        arm.update(pagesize=4096,canInstall=True)
        tap('games:arm')
        tap('games:setup:arm')
        assert not any(r['action']=='games-arm' for r in requests)
        tap('games:home')
        arm.update(ready=True,canInstall=False)
        device.update(steamArm=True,armFex=False,armProton=False)
        steam['native']=True
        tap('games:arm')
        expect(page.locator('[data-action="games:setup:fex"]')).to_be_visible()
        tap('dismiss')
        tap('book:refresh','main')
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
    assert steam_calls==[dict(id='screen:pick-asphalt')]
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
    expect(hub.locator('.main.sel')).to_have_text('Weiterspielen')
    expect(hub.locator('h1')).to_have_text('Jetstrom')
    expect(hub).to_contain_text('Pausiert')
    expect(page.locator('#os-playing')).to_be_hidden()
    page.keyboard.press('ArrowRight')
    page.keyboard.press('Enter')
    check_tv_dialog(page,'Spiel beenden?')
    expect(page.locator('#popup button.sel')).to_have_text('Abbrechen')
    page.keyboard.press('Enter')
    expect(page.locator('#popup')).to_be_hidden()
    tap('session:play:internal','main')
    expect(flight).to_be_visible()
    assert flight.evaluate('el=>el===window.firstCanvas')
    page.keyboard.press('F9')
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
    page.keyboard.press('F9')
    tap('session:play:internal')
    assert console.evaluate('e=>e.querySelector("canvas")===window.firstCanvas')
    expect(console).to_be_visible()
    page.keyboard.press('F9')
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
    expect(hub.locator('.plain')).to_have_text('Verbindung beenden')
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
    # A provider that never mapped a game window must not trap Home in a
    # refresh-only loop. Exercise both the manual and automatic recovery.
    sessions.append(dict(id=game_id,kind='stream',game='screen:xbox',starting=True,remaining=15))
    page.evaluate("window.dispatchEvent(new Event('focus'))")
    expect(hub.locator('.plain')).to_have_text('Start freigeben')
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
    expect(hub.locator('.plain')).to_have_text('Start freigeben')
    hub.locator('.main').click()
    expect(page.locator('#popup')).to_contain_text('15 Sekunden')
    sessions.clear()
    tap('session:show')
    expect(page.locator('#popup')).to_be_hidden()
    expect(hub.locator('.main')).to_have_text('Bibliothek')
    tap('page:2','body')
    tap('cloud:0','main')
    live['networkHealth']=dict(luna=[4,5,7,1920,1080,60,13,1,37],xbox=[6,0,9,1280,720,60,-1,2])
    for key,prefix in [('direct','direct:'),('buffer','buffer:'),('default','')]:
        tap('cloud:buffer','main')
        expect(page.locator('#popup')).to_contain_text('H.264 · RTT 37 ms · Puffer 13 ms')
        expect(page.locator('#popup')).to_contain_text('HEVC · Dekodierung 9 ms/Bild')
        expect(page.locator('#popup')).not_to_contain_text('Puffer -1')
        expect(page.locator('#popup')).to_contain_text('Verlust 0,5 %')
        expect(page.locator('#popup')).to_contain_text('Xbox · 1280')
        check_tv_dialog(page,'Stream einstellen')
        tap('cloud:buffer-'+key)
        for profile in ('luna','luna-compat'):
            tap('cloud:luna-check','main')
            with page.expect_response('**/api/launch'):
                tap('cloud:'+profile)
            assert steam_calls[-1]==dict(id='screen:'+('' if profile.endswith('compat') else prefix)+profile),steam_calls[-1]
    tap('cloud:buffer','main')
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
    for pc in (True,False):test(browser,pc)
    browser.close()
    print('OK · boost, LAN/WLAN, speed test consent, local games, ARM gates, Steam, requirements, Windows, installed ports')
