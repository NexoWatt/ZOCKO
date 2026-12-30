"""Media websites and the optional, local Android inventory on each host."""
import json
import os
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

root = Path(__file__).resolve().parents[1]
file = root / 'web/index.html'
game = 'feac7c11-88bc-4ac7-a2db-5a611552d521'
movie = '449f53f4-5c45-47bc-bbe9-02917f6a96ee'
with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=os.getenv('ZOCKO_CHROMIUM'))
    p = browser.new_page(viewport={'width': 1280, 'height': 720}, has_touch=True)
    p.set_default_timeout(3900)
    errors = []
    p.on('pageerror', lambda e: errors.append(e.stack))

    def button(key):
        return p.locator('[data-action="'+key+'"]').first

    def tap(key):
        button(key).tap()

    def pad(key):
        p.evaluate('k=>{padKey(k);padKeyUp(k)}', key)

    def verify_layout():
        for w, h in [(320,640),(568,320),(800,360),(1280,720),(3840,2160),(1280,720)]:
            p.set_viewport_size(dict(width=w,height=h))
            assert p.evaluate("""() => [...document.querySelectorAll('.hub-item,.hub-heading button,.hub-filters button')].every(b=>{
                const r=b.getBoundingClientRect();return r.width>0&&r.left>=-1&&r.right<=innerWidth+1;
            })"""), (w,h)

    p.add_init_script("""if(location.protocol==='file:'){
      window.active=false;window.calls=[];window.present=false;
      window.Pad={
        status:()=>JSON.stringify({online:true}),
        apps:()=>JSON.stringify({platform:'android',hardware:{arch:'arm64',model:'TV'},apps:[]}),
        playStoreAvailable:()=>{calls.push(['unexpected']);return true},
        openPlayStore:id=>{calls.push(['unexpected',id]);return true},
        browser:url=>{calls.push(['browser',url]);return true},
        launch:id=>{calls.push(['web',id]);return true},
        androidApps:()=>JSON.stringify({enabled:active,apps:[
          {id:'GAME_ID',name:'A <svg onload=bad()>',game:true},
          {id:'GAME_ID',name:'Duplicate'},
          {id:'https://example.test',name:'Invalid'},
          ...(present?[{id:'MOVIE_ID',name:'Netflix',stream:true,service:'media_netflix'}]:[])]}),
        showAndroidApps:v=>{active=v;return true},
        launchAndroidApp:id=>{calls.push(['app',id]);return id==='GAME_ID'||present}
      }
    }""".replace('GAME_ID', game).replace('MOVIE_ID', movie))
    p.goto(file.as_uri())
    tap('page:7')
    expect(button('hub:filter:4')).to_be_visible()
    assert not p.evaluate('calls')
    assert not p.locator('[data-action^="play:"]').count()
    tap('media:open')
    verify_layout()
    tap('media:details:media_netflix')
    tap('media:consent')
    pad('b')
    assert not p.evaluate('active')
    pad('b')
    tap('hub:filter:4')
    assert not p.locator('[data-action^="media:launch:"]').count()
    pad('a')
    expect(button('media:enable')).to_be_visible()
    pad('b')
    assert not p.evaluate('active')
    tap('media:consent')
    pad('a')
    expect(button('media:launch:'+game)).to_be_visible()
    assert p.locator('[data-action^="media:launch:"]').count() == 1
    assert not p.locator('.hub-grid svg[onload]').count()
    verify_layout()
    pad('a')
    assert p.evaluate('calls.pop()') == ['app',game]
    tap('hub:filter:0')
    tap('media:open')
    tap('media:details:media_netflix')
    assert not button('media:launch:'+movie).count()
    tap('media:web:media_netflix')
    assert p.evaluate('calls.splice(0)') == [['web','web:media_netflix']]
    p.evaluate('present=true')
    tap('hub:refresh')
    expect(button('media:details:media_netflix')).to_contain_text('App oder Website')
    tap('media:details:media_netflix')
    tap('media:launch:'+movie)
    assert p.evaluate('calls.pop()') == ['app',movie]
    pad('b')
    tap('hub:filter:4')
    tiles = p.locator('.hub-grid .hub-item strong')
    assert tiles.all_text_contents() == ['A <svg onload=bad()>','Netflix']
    tap('hub:sort')
    assert tiles.first.text_content() == 'Netflix'
    # Reload keeps the device-side preference and installed app, as on Android.
    p.reload()
    p.evaluate('active=true;present=true;padResume()')
    tap('page:7')
    tap('hub:filter:4')
    expect(tiles.first).to_have_text('Netflix')
    tap('hub:sort')
    expect(button('hub:sort')).to_contain_text('Kategorie')
    tap('hub:sort')
    expect(tiles.first).to_have_text('A <svg onload=bad()>')
    p.evaluate('present=false')
    tap('media:launch:'+movie)
    expect(button('media:launch:'+movie)).to_have_count(0)
    tap('media:disable')
    expect(button('media:launch:'+game)).to_have_count(0)
    assert p.evaluate('!active && !JSON.stringify(localStorage).includes("GAME_ID")'.replace("GAME_ID",game))
    tap('hub:filter:0')
    tap('media:open')
    tap('media:details:media_prime')
    tap('media:web:media_prime')
    assert p.evaluate('calls.pop()') == ['web','web:media_prime']
    p.close()
    # A fresh document without the Android bridge.
    p = browser.new_page(viewport={'width':1280,'height':720},has_touch=True)
    p.set_default_timeout(4000)
    p.on('pageerror', lambda e: errors.append(e.stack))
    p.goto(file.as_uri()+'#apps/pc')
    tap('media:open')
    assert p.locator('[data-action^="media:details:"]').count()==4
    tap('media:details:media_disney')
    assert not button('media:consent').count()
    tap('media:web:media_disney')
    expect(p.locator('#popup')).to_contain_text('www.disneyplus.com')
    tap('dismiss')
    url = 'http://127.0.0.1:38764/'+'t'*30+'/'
    data = {'platform':'linux','hardware':{'arch':'arm64','model':'Raspberry Pi 5'},'apps':[]}
    actions = []

    def launch(r):
        actions.append(json.loads(r.request.post_data)['id'])
        r.fulfill(json={'ok':True})

    def apps(r):
        body = json.loads(r.request.post_data)
        data['androidAppsEnabled']=body.get('enabled',data.get('androidAppsEnabled',False))
        items = [dict(id=game,name='Linux-App'),dict(id=movie,name='Netflix',stream=True,service='media_netflix')]
        r.fulfill(json={'ok':True,'enabled':data['androidAppsEnabled'],'apps':items})

    p.route(url,lambda r:r.fulfill(path=file,content_type='text/html'))
    p.route(url+'api/apps',lambda r:r.fulfill(json=data))
    p.route(url+'api/update',lambda r:r.fulfill(json={'state':'none'}))
    p.route(url+'api/launch',launch)
    p.route(url+'api/android-apps',apps)
    p.goto(url)
    p.wait_for_timeout(360)
    tap('page:7')
    expect(p.locator('.hub-heading')).to_contain_text('Raspberry Pi 5')
    tap('media:open')
    tap('media:details:media_youtube')
    assert not button('media:consent').count()
    with p.expect_response(url+'api/launch'):
        tap('media:web:media_youtube')
    assert actions==['web:media_youtube'],actions

    # A manually installed Linux Android runtime offers only opt-in access by ID.
    data.update(androidRuntime=True,hardware={'arch':'x86_64','model':'Linux-PC'})
    tap('media:back')
    tap('hub:refresh')
    expect(p.locator('.hub-heading')).to_contain_text('Linux-PC')
    tap('hub:filter:4')
    tap('media:consent')
    with p.expect_response(url+'api/android-apps'):
        tap('media:enable')
    with p.expect_response(url+'api/launch'):
        tap('media:launch:'+game)
    tap('hub:filter:0')
    tap('media:open')
    tap('media:details:media_netflix')
    with p.expect_response(url+'api/launch'):
        tap('media:launch:'+movie)
    with p.expect_response(url+'api/android-apps'):
        tap('media:disable')
    tap('media:back')
    tap('hub:filter:4')
    expect(button('media:launch:'+game)).to_have_count(0)
    assert actions==['web:media_youtube','wayapp:'+game,'wayapp:'+movie],actions
    assert not data['androidAppsEnabled']
    assert not errors,errors
    browser.close()
    print('OK · local apps, consent and revocation, sorting, pad, return, streaming, browser, Pi and Linux')
