"""Simulated platforms through the actual staged kiosk. No external traffic."""
from pathlib import Path
import json
import os
from playwright.sync_api import sync_playwright, expect
import install

ROOT=Path(__file__).resolve().parents[2]
PAGE=install.frontend((ROOT/'web/index.html').read_text())
URL='http://127.0.0.1:38760/'+'a'*32+'/'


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
    def network(route):
        req=route.request
        if req.url==URL:return route.fulfill(content_type='text/html',body=PAGE)
        if not req.url.startswith(URL+'api/'):return route.abort()
        if req.url.endswith('/apps'):return route.fulfill(json=data)
        if req.url.endswith('/os'):
            body=req.post_data_json
            action=body['action']
            if action.startswith(('games-','native-')):requests.append(body)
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
    tap('page:1','body')
    tap('games:home','main')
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
    assert not errors,errors
    page.close()


with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path=os.getenv('ZOCKO_CHROMIUM'))
    for pc in (True,False):test(browser,pc)
    browser.close()
    print('OK · local games, setup and consent, ARM gates, Steam, requirements, Windows, installed ports')
