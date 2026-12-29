"""Controller paths on an installed OS menu. All hardware and providers simulated."""
import os

from playwright.sync_api import sync_playwright
from check_premium import PACK
from check_system import PAGE, URL


def check(browser):
    page = browser.new_page(viewport=dict(width=960, height=540))
    page.set_default_timeout(6500)
    errors, requests, sessions, measurements = [], [], [], []
    licensed, handheld = True, False
    sound = dict(selected='a'*24, volume=54)
    graphics = dict(resolution='native', fps=165)
    target = dict(host='192.168.10.8', app='Asphalt', profile='auto')
    report = None
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.add_init_script("""localStorage.setItem('zocko.osPadReady','true');
      localStorage.setItem('zocko.player.0.remotePro',JSON.stringify(
      [{host:'192.168.10.8', app:'Asphalt', mac:'', wait:30, profile:'auto'}]))""")

    def serve(route):
        nonlocal report
        url = route.request.url
        if url == URL:
            return route.fulfill(content_type='text/html', body=PAGE)
        if url == URL+'api/apps':
            if handheld:
                return route.fulfill(json=dict(platform='linux', games=[], apps=[],
                    hardware=dict(model='Raspberry Pi 5', arch='arm64', ramMiB=7800)))
            return route.fulfill(json=dict(platform='linux', games=[],
                apps=[dict(id='app_steam', name='Steam', available=True, native=True)],
                hardware=dict(model='Test', arch='x86_64', ramMiB=3900),
                steamGames=[dict(id='steam:1815780', name='Asphalt Legends')],
                localTitles=[dict(id='native:wesnoth', name='Wesnoth', source='Alpine Linux')]))
        if url == URL+'api/premium':
            return route.fulfill(json=dict(ok=True, active=licensed, enabled=True, pack=PACK))
        if url == URL+'api/launch':
            requests.append(route.request.post_data_json)
        if url == URL+'api/premium-monitor':
            data = route.request.post_data_json
            op = data['action']
            measurements.append(op)
            if op == 'monitor-doctor-start':
                report = dict(id='f'*16, running=True, count=0)
            elif op == 'monitor-doctor-stop':
                assert data['id'] == 'f'*16
                report = dict(id='f'*16, running=False, count=15, window=30,
                              system=dict(gpu_load=dict(avg=99, peak=100), ram=dict(avg=89, peak=97)))
            elif op == 'monitor-doctor-clear':
                assert data['id'] == 'f'*16
                report = None
            return route.fulfill(json=dict(ok=True, report=report))
        if url == URL+'api/os':
            data = route.request.post_data_json
            op = data['action']
            if op == 'stream-library':
                return route.fulfill(json=dict(ok=True, played=[], networkHealth=dict(luna=[24, 21, 21, 1920, 1080, 60])))
            if op in ('audio-volume','audio-status'):
                if op == 'audio-volume':
                    sound['volume'] = data['volume']
                return route.fulfill(json=dict(ok=True, **sound))
            if op in ('graphics-pro-status', 'graphics-pro-set'):
                assert data['id'] == 'steam:1815780'
                if op == 'graphics-pro-set':
                    graphics.update(resolution=data['resolution'], fps=data['fps'])
                return route.fulfill(json=dict(ok=True, supported=True, fpsSupported=True, rates=[30,60,165], **graphics))
            if op in ('remote-stream','native-play'):
                requests.append(data)
        if url.startswith(URL+'api/'):
            return route.fulfill(json=dict(ok=True, ready=True, sessions=sessions))
        return route.abort()

    def pad(key):
        page.evaluate('k=>{padKey(k);padKeyUp(k)}',key)

    def popup():
        return page.locator('#popup').inner_text()

    def button(key):
        return page.locator('#popup [data-action="premium:'+key+'"]')

    def choose(key):
        item = button(key)
        try:
            item.wait_for()
            assert item.evaluate("""b=>{
              const all=[...document.querySelectorAll('#popup button')], form=b.closest('.dialog');
              const start=all.findIndex(x=>x.classList.contains('sel'));
              const delta=all.indexOf(b)-start, key=delta>0?'right':'left';
              for(let i=0;i<Math.abs(delta);i++){padKey(key);padKeyUp(key)}
              const rect=b.getBoundingClientRect();
              return b.classList.contains('sel')&&form.scrollWidth<=form.clientWidth+1&&
                rect.top>=-1&&rect.bottom<=innerHeight+1;
            }""")
        except Exception:
            print(key, errors, popup())
            raise
        pad('a')

    def store():
        page.goto(URL)
        page.locator('[data-action="page:6"]').first.click()
        page.locator('.zp-entry').first.click()
        page.locator('.zp-landing').wait_for()

    def back():
        pad('b')
        page.locator('.zp-landing').wait_for()

    page.route('**/*',serve)
    store()
    choose('smart')
    choose('smart:game-0')
    choose('smart:link-pc')
    choose('smart:target-0')
    choose('smart:link-cloud')
    choose('smart:cloud-0')
    assert not requests
    assert 'RAM prüfen' in popup() and 'Empfehlung' in button('smart:pc').inner_text(), popup()
    choose('smart:service')
    with page.expect_response('**/api/launch'):
        choose('smart:open')
    page.wait_for_function("()=>document.querySelector('#popup').hidden")
    store()
    assert requests == [dict(id='screen:direct:pick-asphalt')], requests
    choose('smart')
    choose('smart:game-0')
    choose('smart:unlink')
    assert button('smart:pc').count() == 0
    pad('b')
    choose('smart:game-1')
    choose('smart:local')
    page.locator('#popup').wait_for(state='hidden')
    assert requests[-1] == dict(action='native-play', id='wesnoth')
    handheld = True
    store()
    choose('smart')
    choose('smart:game-0')
    choose('smart:link-cloud')
    choose('smart:cloud-0')
    assert not button('smart:local').count()
    assert 'Empfehlung' in button('smart:pc').inner_text() and button('smart:service').count()
    choose('smart:pc')
    button('remotepro:ask-now').wait_for()
    assert requests[-1] == dict(action='native-play', id='wesnoth')
    handheld = False
    store()
    choose('anywhere')
    choose('anywhere:connect-0')
    choose('remotepro:confirm')
    page.locator('#popup').wait_for(state='hidden')
    assert requests[-1] == dict(action='remote-stream', **target)
    sessions.append(dict(game='moonlight',kind='remote',id='e'*32))
    store()
    choose('anywhere')
    button('anywhere:leave').wait_for()
    assert not button('anywhere:connect-0').count()
    choose('anywhere:leave')
    page.locator('#popup [data-action^="session:end:"]').wait_for()
    assert 'Abbrechen' in page.locator('#popup .sel').inner_text()
    sessions.clear()
    store()
    choose('night')
    choose('night:game')
    choose('night:game-0')
    choose('night:apply')
    button('night:sound').wait_for()
    assert graphics == dict(resolution='1080p', fps=30)
    choose('night:sound')
    choose('night:apply')
    button('night:game').wait_for()
    assert sound['volume'] == 20
    store()
    choose('night')
    choose('night:game')
    choose('night:apply')
    button('night:sound').wait_for()
    assert graphics == dict(resolution='native', fps=165)
    sound['selected']='b'*24
    choose('night:sound')
    button('night:sound').wait_for()
    assert 'geändert' in popup() and not button('night:apply').count()
    sound['selected']='a'*24
    back()
    choose('doctor')
    choose('doctor:start')
    button('doctor:stop').wait_for()
    with page.expect_response('**/api/premium-monitor'):
        page.evaluate("()=>window.dispatchEvent(new Event('focus'))")
    back()
    choose('doctor')
    choose('doctor:clear')
    choose('doctor:confirm')
    button('doctor:start').wait_for()
    assert 'monitor-doctor-stop' in measurements and report is None, measurements
    choose('doctor:start')
    choose('doctor:stop')
    button('doctor:clear').wait_for()
    assert 'Hohe GPU-Last' in popup() and 'Teste LAN' in popup() and 'RAM stark' in popup(), popup()
    licensed = False
    store()
    choose('night')
    choose('night:sound')
    choose('night:apply')
    page.locator('#popup .dialog', has_text='wiederhergestellt').wait_for()
    assert sound['volume'] == 54
    back()
    for entry in ['smart','anywhere','night','doctor']:
        choose(entry)
        assert 'Vorschau' in popup() and page.locator('#popup button').count()==1
        back()
    assert not errors, errors
    page.close()
    print('OK · Smart Play and manual stream handoff, rolling diagnosis, guarded night graphics and audio')


if __name__ == '__main__':
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.environ.get('ZOCKO_CHROMIUM'))
        check(browser)
        browser.close()
