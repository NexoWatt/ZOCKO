"""OS overlay with synthetic hardware responses in Chromium. No device or network access."""
from pathlib import Path
import os

from playwright.sync_api import sync_playwright
from install import frontend

SOURCE = Path(__file__).resolve().parents[2] / "web/index.html"
PAGE = frontend(SOURCE.read_text())
URL = 'http://127.0.0.1/' + 'a' * 30 + '/'


def exercise(browser, arch, model):
    page = browser.new_page(viewport=dict(width=960, height=540), has_touch=True)
    page.add_init_script("localStorage.setItem('zocko.osPadReady','true')")
    errors, requests = [], []
    page.on('pageerror', lambda e: errors.append(str(e)))
    pi = model.startswith('Raspberry Pi 5')
    mini = model == 'ZOCKO PC'
    metrics = dict(ok=True, model=model, arch=arch, cpuLoad=None, ramTotal=8096, ramAvailable=7168,
                   cpuTemp=61, cores=4, renderer='V3D <img src=x>' if pi else 'Intel HD Graphics 500' if mini else 'AMD',
                   accelerated=True, vulkan='Test GPU', vulkanVersion='1.3.0',
                   cpuModel='Intel(R) Celeron(R) CPU J3455 @ 1.50GHz' if mini else 'CPU',
                   display=dict(width=3840, height=2160, hz=30 if pi or mini else 60))

    hdmi=dict(state='available',previous='3840 × 2160 · 30 Hz',targets={'1080p':60,'720p':59.94})
    def fake(route):
        req = route.request
        if req.url == URL:
            return route.fulfill(content_type='text/html', body=PAGE)
        if not req.url.startswith(URL + 'api/'):
            return route.abort()
        if req.url == URL + 'api/apps':
            return route.fulfill(json=dict(platform='linux', hardware=dict(model=model, arch=arch), apps=[], games=[]))
        if req.url == URL + 'api/os':
            action = req.post_data_json['action']
            requests.append(action)
            if action=='sessions':
                return route.fulfill(json=dict(ok=True,sessions=[]))
            if action == 'hardware':
                assert req.post_data_json == dict(action='hardware', display='current')
                return route.fulfill(json=metrics)
            if action.startswith('hdmi-'):
                assert pi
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
    page.locator('.os-title', has_text=model).wait_for()
    assert bool(page.locator('[data-action="deck:status"]').count()) == (arch == 'x86_64')
    assert page.locator('.os-category').count()==4
    assert 'hardware' not in requests
    group=page.locator('.os-options [data-section="1"]')
    assert group.locator('button').count()<=8
    group.locator('[data-action="games:more"]').tap()
    page.locator('#popup [data-action="book:steam"]').wait_for()
    assert page.locator('#popup [data-action="games:android"]').count()==(arch=='arm64')
    assert page.locator('#popup [data-action="games:lookup"]').count()==1
    pad('b')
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
        if mini:
            assert 'J3455' in info and 'Intel HD Graphics 500' in info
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
    if pi:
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
        page.locator('#popup [data-action="os:hardware"]').tap()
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
        page.clock.install()
        page.reload()
        tap('page:3')
        page.locator('.os-title', has_text=model).wait_for()
        tap('os:hardware')
        page.locator('#os-hardware').wait_for()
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
    assert not errors,errors
    page.close()
    print('OK ·',model,'· OS menus, hardware, sampler, controls and responsive layout')


if __name__ == '__main__':
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.environ.get('ZOCKO_CHROMIUM'))
        exercise(browser,'arm64','Raspberry Pi 5')
        exercise(browser,'x86_64','ZOCKO PC')
        exercise(browser,'x86_64','Steam Deck OLED')
        browser.close()
