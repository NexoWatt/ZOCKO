"""OS overlay with synthetic hardware responses in Chromium. No device or network access."""
from pathlib import Path
from datetime import datetime, timedelta, timezone
import os

from playwright.sync_api import sync_playwright
from install import frontend

SOURCE = Path(__file__).resolve().parents[2] / "web/index.html"
PAGE = frontend(SOURCE.read_text())
URL = 'http://127.0.0.1/' + 'a' * 30 + '/'


def check_startup(browser):
    """The OS opens a small window before X11 maps it to the TV."""
    assert 'id="file-preview"' in SOURCE.read_text() and 'file-preview' not in PAGE
    tv=dict(width=1280,height=720)
    for stalled in (False,True):
        page=browser.new_page(viewport=dict(width=640,height=360),screen=tv)
        errors=[]
        page.on('pageerror',lambda e: errors.append(str(e)))
        start=datetime(2026,1,1,tzinfo=timezone.utc)
        page.clock.install(time=start)
        page.clock.pause_at(start+timedelta(seconds=1))
        page.add_init_script("localStorage.setItem('zocko.osPadReady','true')")
        if stalled:
            page.add_init_script("window.fetch=()=>new Promise(()=>{});window.requestAnimationFrame=()=>1")
        def fake(route):
            url=route.request.url
            if url==URL:
                return route.fulfill(content_type='text/html',body=PAGE)
            if url==URL+'api/apps':
                return route.fulfill(json=dict(platform='linux',apps=[],games=[],
                                               hardware=dict(model='Raspberry Pi 5',arch='arm64')))
            if url.startswith(URL+'api/'):
                return route.fulfill(json=dict(ok=True,ready=True,sessions=[]))
            return route.abort()
        page.route('**/*',fake)
        page.goto(URL)
        if stalled:
            page.clock.run_for(250)
        else:
            with page.expect_response('**/api/apps',timeout=4000) as response:
                page.clock.run_for(150)
            assert response.value.json()['platform']=='linux'
            page.clock.run_for(100)
        assert page.title()=='GALAXIO · Start'
        assert page.evaluate("""() => getComputedStyle(document.documentElement).backgroundColor==='rgb(7, 11, 19)'
            && getComputedStyle(document.body).visibility==='hidden'""")
        page.set_viewport_size(tv)
        page.evaluate("document.fonts.ready.then(()=>true)")
        page.clock.run_for(1600 if stalled else 300)
        assert page.title()=='GALAXIO' and page.locator('html[data-menu-ready] .play-hub').is_visible()
        assert page.evaluate("""() => {
            const box=document.getElementById('frame').getBoundingClientRect();
            const font=parseFloat(getComputedStyle(document.querySelector('header nav button')).fontSize);
            return box.width===1280 && box.height===720 && Math.abs(font-1.4*12.8)<.1;
        }""")
        assert not errors,errors
        page.close()
    print('OK · Dark OS startup, full-screen TV layout and fallback without frames or platform response')


def check_manager(page, pad, metrics, requests):
    """Navigate a single driver snapshot, then explicitly rescan after hotplug."""
    pi = metrics['arch'] == 'arm64'
    gpu = 'v3d' if pi else 'i915' if metrics['model'] == 'ZOCKO PC' else 'amdgpu'
    popup = page.locator('#popup')
    listing = popup.locator('#os-manager-list')

    def device(kind, vendor, driver, *, count=1, missing=()):
        status = 'nicht gebunden' if not driver else 'Paket fehlt' if missing else 'gebunden'
        return dict(kind=kind, vendor=vendor, driver=driver, count=count, status=status,
                    missing=list(missing), hint='Systemupdate prüfen.' if status != 'gebunden' else '')

    def check_layout():
        assert popup.evaluate("""root => [...root.querySelectorAll(
            '.dialog, #os-manager, #os-manager-list, button')].every(e => {
                const rect=e.getBoundingClientRect();
                return e.scrollWidth<=e.clientWidth+1 && rect.top>=-1 && rect.bottom<=innerHeight+1;
            })"""), (metrics['model'], page.viewport_size, popup.inner_text())
        assert not popup.locator('img').count()

    for w,h in ((1280,720), (1920,1080)):
        page.set_viewport_size(dict(width=w, height=h))
        rows = [device('Grafik', 'GPU <img src=x>', gpu),
                device('Netzwerk', 'SDIO' if pi else 'PCI', 'brcmfmac' if pi else 'r8169'),
                device('Eingabe', 'USB', 'usbhid', count=2),
                device('Netzwerk', 'USB', 'rtw88', missing=['linux-firmware-rtw88']),
                device('Audio', 'USB', None),
                device('Bluetooth/Funk', 'USB', 'btusb'),
                device('Audio', 'USB', 'snd-usb-audio')]
        manager = dict(packageInventory=True, devices=rows, issueCount=2, recommendedProfile='Leistung',
                       reason='Wenig freier RAM', cloudTarget='720p · Ziel 60 FPS',
                       updateMethod='Signiertes Systemupdate')
        metrics['hardwareManager'] = manager
        scans = requests.count('hardware')
        page.locator('[data-action="os:section:0"]').tap()
        entry = page.locator('#os-system [data-section="0"] [data-action="os:manager"]')
        assert entry.count() == 1
        for _ in range(6):
            if entry.evaluate("e => e.classList.contains('sel')"):
                break
            pad('down')
        assert page.locator('#os-system .sel[data-action="os:manager"]').count()
        pad('a')
        listing.wait_for()
        info = popup.locator('#os-manager').inner_text()
        assert all(t in info for t in ('Leistung', '720p', '60 FPS', 'Wenig freier RAM', '2 Hinweise')), info
        first = listing.inner_text()
        assert all(t in first for t in ('linux-firmware-rtw88', 'nicht gebunden', '<img src=x>', gpu)), first
        assert listing.locator('li.os-issue').count() == 2 and 'usbhid' not in first
        check_layout()
        for action, expected in (('next','usbhid'), ('next','snd-usb-audio'),
                                 ('prev','btusb'), ('prev',gpu)):
            if expected == gpu:
                pad('right')
            assert popup.locator(f'.sel[data-action="os:manager-{action}"]').count()
            pad('a')
            listing.filter(has_text=expected).wait_for()
            assert listing.locator('li').count() == (1 if expected == 'snd-usb-audio' else 3)
            check_layout()
        assert listing.inner_text() == first
        assert requests.count('hardware') == scans + 1
        manager.update(devices=[device('Eingabe', 'USB', 'xpad')], issueCount=0, packageInventory=False)
        popup.locator('[data-action="os:manager"]').tap()
        listing.filter(has_text='xpad').wait_for()
        assert 'rtw88' not in listing.inner_text() and requests.count('hardware') == scans + 2
        assert 'Paketliste nicht lesbar' in popup.inner_text()
        assert not popup.locator('[data-action="os:manager-next"]:enabled').count()
        if h == 1080:
            popup.locator('[data-action="os:ota-status"]').tap()
            popup.locator('[data-action="os:ota-check"]').wait_for()
            assert 'ota-install' not in requests
        pad('b')
        assert popup.is_hidden()
        assert page.locator('#os-system .sel[data-action="os:manager"]').count()
    metrics.pop('hardwareManager')
    page.set_viewport_size(dict(width=960, height=540))
    print('OK ·', metrics['model'], '· hardware manager, paging, hotplug and update link at 720p/1080p')


def exercise(browser, arch, model):
    page = browser.new_page(viewport=dict(width=960, height=540), has_touch=True)
    page.add_init_script("localStorage.setItem('zocko.osPadReady','true')")
    errors, requests, pending = [], [], []
    page.on('pageerror', lambda e: errors.append(str(e)))
    pi = model.startswith('Raspberry Pi 5')
    pc = arch == 'x86_64'
    mini = model == 'ZOCKO PC'
    metrics = dict(ok=True, model=model, arch=arch, cpuLoad=None, ramTotal=8096, ramAvailable=7168,
                   cpuTemp=61, cores=4, renderer='V3D <img src=x>' if pi else 'Intel HD Graphics 500' if mini else 'AMD',
                   accelerated=True, vulkan='Test GPU', vulkanVersion='1.3.0',
                   cpuModel='Intel(R) Celeron(R) CPU J3455 @ 1.50GHz' if mini else 'CPU',
                   startInfo=dict(current='Slot B · max. 5000 mA · PMIC 0x02 · USB-Überstrom gemeldet',
                                  previous='Slot A · Datenordner beim Abschalten noch eingebunden'),
                   display=dict(width=3840, height=2160, hz=30 if pi or mini else 60))

    if mini:
        metrics['intelH264'] = True
    hdmi=dict(state='available',previous='3840 × 2160 · 30 Hz',targets={'1080p':60,'720p':59.94})
    pc_calls=[]
    meter=dict(ok=True,enabled=False)
    fan=dict(ok=True,available=mini,enabled=False,temp=66.5,rpm=0 if mini else None,
             message="Lüftertest")
    trial=dict(ok=True,state='idle',running=False)
    games=[]
    def fake(route):
        req = route.request
        if req.url == URL:
            return route.fulfill(content_type='text/html', body=PAGE)
        if not req.url.startswith(URL + 'api/'):
            return route.abort()
        if req.url == URL + 'api/apps':
            return route.fulfill(json=dict(platform='linux', hardware=dict(model=model, arch=arch), apps=[], games=games))
        if req.url in (URL+'api/rom-cover',URL+'api/download-status'):
            requests.append(req.url.rsplit('/',1)[1])
            return route.fulfill(json=dict(ok=True,image='',revision=0,running=0))
        if req.url == URL + 'api/os':
            action = req.post_data_json['action']
            requests.append(action)
            if action=='sessions':
                return route.fulfill(json=dict(ok=True,sessions=[]))
            if action in ('fan-status','fan-on','fan-off'):
                assert pc
                if action != 'fan-status':
                    assert mini and req.post_data_json==dict(action=action,confirm='yes')
                    fan.update(enabled=action=='fan-on')
                return route.fulfill(json=fan)
            if action=='diagnostics':
                return route.fulfill(json=dict(ok=True,dock=True,pads=2))
            if action=='pad-measure':
                if requests.count(action)==1:
                    assert req.post_data_json==dict(action=action)
                    return route.fulfill(json=dict(ok=True,link='Bluetooth',rate=121,medianMs=8.24,maxMs=60))
                assert req.post_data_json==dict(action=action,stick='right')
                pending.append(route)
                return
            if action == 'hardware':
                assert req.post_data_json == dict(action='hardware', display='current')
                return route.fulfill(json=metrics)
            if action == 'ota-status':
                assert req.post_data_json == dict(action='ota-status')
                return route.fulfill(json=dict(ok=True, current='Test', slot='A', beta=True, busy=False))
            if action=='pc-3d':
                assert pc
                body=req.post_data_json
                pc_calls.append(body)
                if body['task']=='meter':
                    if 'enabled' in body:
                        assert set(body)=={'action','task','enabled'} and type(body['enabled']) is bool
                        meter.update(enabled=body['enabled'])
                    else:
                        assert body==dict(action=action,task='meter')
                    return route.fulfill(json=meter)
                if body['task']=='start':
                    assert body in [dict(action=action,task='start',preset=p) for p in ('720p','1080p','high720','high1080','high1440','high2160')]
                    trial.clear()
                    trial.update(ok=True,state='running',running=True,preset=body['preset'])
                elif body['task']=='stop':
                    assert body==dict(action=action,task='stop')
                    trial.update(state='stopped',running=False)
                else:
                    assert body==dict(action=action,task='status')
                return route.fulfill(json=trial)
            if action.startswith('hdmi-'):
                assert pi or pc
                if action=='hdmi-test':
                    assert req.post_data_json in (dict(action=action,confirm='yes'),dict(action=action,confirm='yes',preset='720p'))
                    low=req.post_data_json.get('preset')=='720p'
                    hdmi.update(state='testing',seconds=12,id='abc',
                                target='1280 × 720 · 59,94 Hz' if low else '1920 × 1080 · 60 Hz')
                if action in ('hdmi-keep','hdmi-restore'):
                    assert req.post_data_json==dict(action=action,id='abc')
                    hdmi.update(state='kept' if action=='hdmi-keep' else 'available')
                return route.fulfill(json=dict(ok=True,**hdmi))
            if action == 'performance':
                assert req.post_data_json == dict(action='performance')
                return route.fulfill(json=dict(ok=True, cpuLoad=17, cpuTemp=62, ramAvailable=4096, ramTotal=8096))
        return route.fulfill(json=dict(ok=False))

    page.route('**/*', fake)
    page.set_default_timeout(6000)
    page.goto(URL)
    def tap(key):
        page.locator('[data-action="'+key+'"]').first.tap()
    def pad(key):
        page.evaluate("k=>{window.padKey(k);window.padKeyUp(k)}",key)
    tap('page:3')
    page.locator('.os-title', has_text=model.replace('ZOCKO PC','GALAXIO PC')).wait_for()
    assert bool(page.locator('[data-action="deck:status"]').count()) == (arch == 'x86_64')
    assert bool(page.locator('[data-action="os:pc-graphics"]').count())==pc
    assert bool(page.locator('[data-action="os:video-driver"]').count())==pi
    assert bool(page.locator('[data-action="os:oc-status"]').count())==pi
    assert page.locator('.os-category').count()==4
    assert 'hardware' not in requests
    check_manager(page, pad, metrics, requests)
    tap('os:boost')
    assert bool(page.locator('#popup [data-action="os:boost-fan"]').count())==pc
    if pc:
        tap('os:boost-fan')
        page.locator('#fan-note',has_text='Lüftertest').wait_for()
        assert ('0 U/min' if mini else 'Drehzahl nicht lesbar') in page.inner_text('#popup')
        if mini:
            for mode in ('on','off'):
                tap('os:boost-fan-toggle')
                assert 'fan-'+mode not in requests
                page.locator('#popup [data-action="os:boost-fan-confirm-'+mode+'"]').wait_for()
                pad('right')
                pad('a')
                page.locator('#fan-note',has_text='Lüftertest').wait_for()
                assert requests.count('fan-'+mode)==1
        else:
            assert page.locator('#popup [data-action="os:boost-fan-toggle"]').is_hidden()
    pad('b')
    assert page.locator('#popup').is_hidden()
    group=page.locator('.os-options [data-section="1"]')
    assert group.locator('button').count()<=8
    group.locator('[data-action="games:more"]').tap()
    page.locator('#popup [data-action="book:steam"]').wait_for()
    assert page.locator('#popup [data-action="games:android"]').count()==(arch=='arm64')
    assert page.locator('#popup [data-action="games:lookup"]').count()==1
    pad('b')
    if pi:
        tap('os:section:3')
        pad('a')
        page.locator('#popup [data-action="os:pad-check"]').wait_for()
        pad('right')
        pad('a')
        assert 'linken Stick' in page.inner_text('#popup') and 'pad-measure' not in requests
        pad('a')
        page.locator('#popup',has_text='Erneut messen').wait_for()
        info=page.inner_text('#popup')
        assert all(text in info for text in ('Bluetooth','121 Stickmeldungen/s','8,24 ms','60 ms')),info
        tap('os:pad-check')
        pad('right')
        with page.expect_request(lambda r:r.url==URL+'api/os' and r.post_data_json['action']=='pad-measure'):
            pad('a')
        page.locator('#popup',has_text='Jetzt nur den rechten Stick').wait_for()
        page.locator('#popup',has_text='Jetzt loslassen').wait_for()
        pending.pop().fulfill(json=dict(ok=True,link='USB',rate=107,medianMs=8,maxMs=60,restX=-1.2,restY=0,usbIntervalMs=0.125))
        page.locator('#popup',has_text='Erneut messen').wait_for()
        info=page.inner_text('#popup')
        assert all(text in info for text in ('USB','Geräteintervall 0,125 ms','Endwert','X -1,2 %','Y 0 %','107 Stickmeldungen/s')),info
        pad('right')
        with page.expect_request(lambda r:r.url==URL+'api/os' and r.post_data_json['action']=='pad-measure'):
            pad('a')
        page.locator('#popup',has_text='Ausblenden').wait_for()
        page.keyboard.press('F9')  # Home in the foreground launcher
        page.locator('#popup').wait_for(state='hidden')
        assert len(pending)==1
        with page.expect_response(lambda r:r.url==URL+'api/os' and r.request.post_data_json['action']=='pad-measure') as done:
            pending.pop().fulfill(json=dict(ok=False,error='Controller getrennt'))
        assert done.value.json()['error']=='Controller getrennt'
        page.evaluate('()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)))')
        assert page.locator('#popup').is_hidden()
        print('OK · Passive stick measurement, controller navigation and Home during test')
    tap('os:section:0')
    pad('down')
    assert page.locator('.sel[data-action="os:hardware"]').count()
    pad('left')
    pad('down')
    pad('right')
    assert page.locator('#os-system .sel[data-action="session:show"]').count()
    pad('down')
    assert page.locator('.sel[data-action="quality:open"]').count()
    for w,h in ((320,640),(400,300),(640,360),(800,480),(1280,800),(1920,1080),(2560,1440),(3840,2160),(960,540)):
        page.set_viewport_size(dict(width=w,height=h))
        tap('os:section:3')
        assert page.locator('.sel[data-action="os:diagnostics"]').count()
        tap('os:section:0')
        assert page.locator('.sel[data-action="os:ota-status"]').count()
        assert page.evaluate("""() => [...document.querySelectorAll('#os-system,#os-system button,.os-title,.os-index,.os-options')].every(e=>e.scrollWidth<=e.clientWidth+1)"""),(model,w,h)
        tap('os:hardware')
        page.locator('#os-hardware').wait_for()
        info = page.inner_text('#popup')
        assert 'Vulkan 1.3.0' in info and not page.locator('#popup img').count()
        assert 'Hardware aktiv' in info and '7 GiB verfügbar' in info
        assert '3840 × 2160 · %d Hz' % metrics['display']['hz'] in info
        assert ('60 Hz wählen' in info) == (pi or mini)
        assert ('V3D nutzt den RAM nach Bedarf' in info) == pi
        assert ('Dieser Start' in info and metrics['startInfo']['current'] in info) == pi
        assert ('Zuletzt erfasst' in info and metrics['startInfo']['previous'] in info) == pi
        assert ('Startversuche vor dem Laden von GALAXIO' in info) == pi
        if mini:
            assert 'J3455' in info and 'Intel HD Graphics 500' in info
        assert ('H.264-Dekodierung verfügbar' in info) == mini
        assert page.evaluate("""() => [...document.querySelectorAll('#popup .dialog,#popup button')].every(e=>e.scrollWidth<=e.clientWidth+1)"""), (model,w,h)
        assert page.evaluate("""() => new Set([...document.querySelectorAll('#popup .actions button')].map(e=>e.offsetTop)).size === 1"""), (model,w,h)
        if os.getenv('ZOCKO_CAPTURE') and w in (320,800,1280):
            page.screenshot(path=os.path.join(os.environ['ZOCKO_CAPTURE'],f'hardware-{arch}-{w}.png'))
        pad('b')
        if os.getenv('ZOCKO_CAPTURE') and w in (320,800,1280):
            page.screenshot(path=os.path.join(os.environ['ZOCKO_CAPTURE'],f'system-{arch}-{w}.png'))
    assert 'hdmi-status' not in requests
    tap('os:hardware')
    page.locator('#os-hardware').wait_for()
    assert bool(page.locator('#popup [data-action="os:hdmi-status"]').count())==pi
    assert bool(page.locator('#popup [data-action="os:pc-3d"]').count())==pc
    if pc:
        pad('b')
        tap('os:section:0')
        pad('down')
        pad('down')
        assert page.locator('.sel[data-action="os:pc-graphics"]').count()
        pad('a')
        assert page.locator('#popup .sel[data-action="os:pc-3d"]').count()
        assert page.locator('#popup [data-action="quality:list"]').count()
        assert page.locator('#popup [data-action="quality:open"]').count()
        assert not pc_calls
        pad('a')
        page.locator('#popup .sel[data-action="os:pc-3d:1080p"]').wait_for()
        assert pc_calls==[dict(action='pc-3d',task='status')]
        pad('a')
        page.locator('#popup [data-action="os:pc-3d:stop"]').wait_for()
        trial.update(state='done',running=False,fps=61.25,frames=245,seconds=4,
                     accelerated=True,renderer='Intel <img src=x>')
        page.locator('#popup',has_text='61,25 Render-FPS').wait_for()
        assert '1080p' in page.inner_text('#modal-title')
        assert 'Hardwarebeschleunigung' in page.inner_text('#popup')
        assert not page.locator('#popup img').count()
        pad('right')
        assert page.locator('#popup .sel[data-action="os:pc-3d:720p"]').count()
        pad('a')
        page.locator('#popup [data-action="os:pc-3d:stop"]').wait_for()
        pad('right')
        pad('a')
        page.locator('#popup',has_text='Test gestoppt').wait_for()
        assert [c['preset'] for c in pc_calls if c['task']=='start']==['1080p','720p']
        assert sum(c['task']=='stop' for c in pc_calls)==1
        if mini:
            tap('os:pc-3d:load')
            for preset,size in [('high1080','1920 × 1080'),('high720','1280 × 720'),('high1440','2560 × 1440'),('high2160','3840 × 2160')]:
                assert size in page.inner_text('#popup')
                before=len(pc_calls)
                tap('os:pc-3d:choose-'+preset)
                assert '75 °C' in page.inner_text('#popup')
                assert page.locator('#popup .sel[data-action="os:pc-3d:load"]').count()
                assert len(pc_calls)==before
                pad('right')
                assert page.locator('#popup .sel[data-action="os:pc-3d:'+preset+'"]').count()
                pad('a')
                page.locator('#pc-load').wait_for()
                assert size in page.inner_text('#modal-title')
                assert pc_calls[before]==dict(action='pc-3d',task='start',preset=preset)
                assert 'NaN' not in page.inner_text('#pc-load')
                trial.update(seconds=12,frames=588,fps=49,liveFps=48.25,history=[55,49,48.25],
                             lowFps=None,p99Ms=None,slow30=6,slow60=121,phase=2,phaseFps=[50,48,None],
                             cpuLoad=72,cpuTemp=65,ramAvailable=3072,peakTemp=68,avgMs=20.4,
                             accelerated=True,renderer='Intel <img src=x>')
                page.locator('#pc-load svg polyline').wait_for(state='attached')
                info=page.inner_text('#pc-load')
                assert all(s in info for s in ('Industriehafen','48,25 FPS','588 Bilder','65 °C','72 %','3 GiB','P99 –')),info
                assert page.locator('#pc-load progress').get_attribute('value')=='12'
                if preset=='high1080':
                    trial.update(state='done',running=False,fps=63,frames=1890,seconds=30,lowFps=27.8,
                                 slow60=756,slow30=70,phase=3,phaseFps=[101,48,40],p99Ms=36.2)
                    page.locator('#pc-load',has_text='1 % Low 27,8 FPS').wait_for()
                    assert 'Nachtfahrt 40' in page.inner_text('#pc-load')
                    assert 'unter 30 FPS' in page.inner_text('#popup') and '720p testen' in page.inner_text('#popup')
                    assert '40 %' in ' '.join(page.inner_text('#pc-load').split())
                    assert 'P99 36,2 ms' in page.inner_text('#pc-load')
                    assert not page.locator('#popup img').count()
                elif preset=='high720':
                    trial.update(state='done',running=False,fps=85,frames=2550,seconds=30,lowFps=61,
                                 slow60=0,slow30=0,phase=3,phaseFps=[116,76,63],p99Ms=16)
                    page.locator('#popup',has_text='mindestens 60 FPS').wait_for()
                    assert 'unter 30 FPS' not in page.inner_text('#popup')
                elif preset=='high1440':
                    trial.update(state='failed',running=False,error='Temperaturgrenze erreicht')
                    page.locator('#popup',has_text='Teilmessung').wait_for()
                    assert 'Temperaturgrenze' in page.inner_text('#popup')
                else:
                    pad('right')
                    pad('a')
                    page.locator('#popup',has_text='Test gestoppt').wait_for()
                assert sum(c.get('preset')==preset for c in pc_calls)==1
                tap('os:pc-3d:load')
            print('OK · PC load profiles, confirmation, live graph, timings, thermal abort and stop')
        pad('b')
        trial.update(state='failed',error='EGL fehlt')
        tap('os:hardware')
        tap('os:pc-3d')
        page.locator('#popup',has_text='EGL fehlt').wait_for()
        assert 'Render-FPS' not in page.inner_text('#popup')
        page.locator('#popup [data-action="os:pc-graphics"]').tap()
        start=len(pc_calls)
        read=dict(action='pc-3d',task='meter')
        for enabled in (True,False):
            tap('os:pc-3d:meter')
            before,after=('Aus','Ein') if enabled else ('Ein','Aus')
            page.locator('#modal-title',has_text='FPS im Spiel · '+before).wait_for()
            assert pc_calls[-1]==read and meter['enabled'] is not enabled
            assert all(s in page.inner_text('#popup') for s in ('Kipu & Taro','ASCHORBIT','KARDYRON','Mesa','Vulkan','Cloud'))
            pad('right')
            pad('a')
            page.locator('#modal-title',has_text='FPS im Spiel · '+after).wait_for()
            assert meter['enabled'] is enabled
            pad('a')
            page.locator('#popup .sel[data-action="os:pc-3d"]').wait_for()
        assert pc_calls[start:]==[read,dict(read,enabled=True),read,dict(read,enabled=False)]
        assert 'video-driver-benchmark' not in requests and 'video-driver-status' not in requests
        print('OK · PC graphics settings, controller-only 3D runs, rendered frames and stop')
    if pi or pc:
        tap('os:hdmi-status')
        page.locator('#popup',has_text='720p testen · 59,94 Hz').wait_for()
        assert 'hdmi-test' not in requests
        tap('os:hdmi-test')
        page.locator('#hdmi-count',has_text='Bisher').wait_for()
        assert '1920 × 1080 · 60 Hz' in page.inner_text('#popup')
        assert page.locator('.sel[data-action="os:hdmi-restore"]').count()
        tap('os:hdmi-keep')
        page.locator('#popup',has_text='bis zum Neustart').wait_for()
        tap('os:hdmi-restore')
        page.locator('#popup',has_text='1080p testen').wait_for()
        assert hdmi['state']=='available'
        hdmi.update(previous='1920 × 1080 · 59,94 Hz',targets={'720p':59.94})
        back='os:pc-graphics' if pc else 'os:hardware'
        page.locator('#popup [data-action="'+back+'"]').tap()
        tap('os:hdmi-status')
        page.locator('#popup',has_text=hdmi['previous']).wait_for()
        assert not page.locator('#popup [data-action="os:hdmi-test"]').count()
        tap('os:hdmi-test-720')
        page.locator('#hdmi-count',has_text=hdmi['previous']).wait_for()
        assert page.locator('.sel[data-action="os:hdmi-restore"]').count()
        assert '1280 × 720 · 59,94 Hz' in page.inner_text('#popup')
        tap('os:hdmi-keep')
        page.locator('#popup',has_text='1280 × 720 · 59,94 Hz aktiv bis zum Neustart').wait_for()
        tap('os:hdmi-restore')
        page.locator('#popup',has_text='720p testen').wait_for()
        assert requests.count('hdmi-test')==2
    pad('b')
    metrics.update(accelerated=False,vulkan=None,renderer='llvmpipe',display=None)
    tap('os:hardware')
    page.locator('.os-cpu',has_text='17 %').wait_for()
    info = page.inner_text('#popup')
    assert 'Softwaremodus' in info and 'Keine Hardware bestätigt' in info
    assert '4 GiB verfügbar' in info and 'Nicht ermittelt' in info and '60 Hz' not in info
    tap('os:benchmark')
    page.locator('#os-bench').wait_for()
    pad('b')
    assert page.locator('#popup').is_hidden()
    if arch=='arm64':
        tap('os:hardware')
        tap('os:benchmark')
        page.locator('#popup', has_text='FPS').wait_for(timeout=15000)
        page.locator('#popup [data-action="os:hardware"]').tap()
        page.locator('#os-hardware', has_text='Letzter 720p-Test').wait_for()
        pad('b')
        before=requests.count('performance')
        page.wait_for_timeout(2400)
        assert before==requests.count('performance')
    if pi:
        # Keep the real browser clock for the benchmark and HDMI tests above.
        games.append(dict(id='rom:abcd',name='Test',system='snes',ext='sfc'))
        page.clock.install()
        page.reload()
        tap('page:3')
        page.locator('.os-title', has_text=model.replace('ZOCKO PC','GALAXIO PC')).wait_for()
        tap('os:hardware')
        page.locator('#os-hardware').wait_for()
        # A visible window with no new animation frames must finish without
        # inventing or storing a frame rate. Keep other UI timers running.
        page.evaluate("""() => {
            const raf=window.requestAnimationFrame;
            window.requestAnimationFrame=fn=>fn.name==='draw'?0:raf(fn);
            document.querySelector('#popup [data-action="os:benchmark"]').click();
            window.requestAnimationFrame=raf;
        }""")
        assert '2D-Menü' in page.inner_text('#modal-title')
        page.clock.fast_forward(15100)
        page.locator('#popup', has_text='Zu lange keine Bilder').wait_for()
        assert 'FPS' not in page.inner_text('#popup')
        page.locator('#popup [data-action="os:hardware"]').tap()
        page.locator('#os-hardware').wait_for()
        assert 'Letzter 720p-Test' not in page.inner_text('#os-hardware')
        # A fullscreen stream on X11 need not change visibilityState.
        assert page.evaluate("""() => {
            document.hasFocus=()=>false;
            window.dispatchEvent(new Event('blur'));
            document.querySelector('time').textContent='paused';
            return !document.hidden;
        }""")
        before=requests.count('performance')
        page.clock.fast_forward(21000)
        assert page.text_content('time')=='paused'
        assert before==requests.count('performance')
        page.evaluate("delete document.hasFocus; window.dispatchEvent(new Event('focus'))")
        page.locator('.os-cpu',has_text='17 %').wait_for()
        assert page.text_content('time')!='paused'
        assert requests.count('performance')>before
        print('OK · Visible unfocused OS pauses clock and performance checks, then resumes')
        pad('b')
        # Cover the window in the same task as the navigation. Even the first
        # preview must wait. A repeated focus should not start a second loop.
        page.evaluate("""() => {
            window.coverMenu=()=>{
                document.hasFocus=()=>false;
                window.dispatchEvent(new Event('blur'));
            };
            window.resumeMenu=()=>{
                delete document.hasFocus;
                window.dispatchEvent(new Event('focus'));
                document.dispatchEvent(new Event('visibilitychange'));
            };
            document.querySelector('[data-action="page:4"]').click();
            coverMenu();
        }""")
        before=(requests.count('rom-cover'),requests.count('download-status'))
        page.clock.run_for(3000)
        assert page.locator('[data-cover]').count()>0 and not page.locator('[data-cover] canvas').count()
        assert before==(requests.count('rom-cover'),requests.count('download-status'))
        page.evaluate("resumeMenu()")
        page.locator('.c8-games canvas').nth(10).wait_for(state='attached')
        assert requests.count('rom-cover')>before[0]
        assert requests.count('download-status')>before[1]
        assert page.evaluate("""() => {
            const canvases=[...document.querySelectorAll('[data-cover] canvas')];
            const complete=canvases.every(c=>c.width*c.height>0);
            document.querySelector('[data-action="page:2"]').click();
            coverMenu();
            return complete && canvases.every(c=>!c.isConnected && c.width*c.height===0);
        }""")
        page.evaluate("resumeMenu()")
        tap('page:4')
        page.locator('.c8-games canvas').nth(10).wait_for(state='attached')
        print('OK · Covered OS suspends previews and status reads, frees detached canvases and redraws')
    assert not errors,errors
    page.close()
    print('OK ·',model,'· OS menus, hardware, sampler, controls and responsive layout')


if __name__ == '__main__':
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.environ.get('ZOCKO_CHROMIUM'))
        check_startup(browser)
        exercise(browser,'arm64','Raspberry Pi 5')
        exercise(browser,'x86_64','ZOCKO PC')
        exercise(browser,'x86_64','Steam Deck OLED')
        browser.close()
