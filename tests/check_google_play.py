"""Exercise the actual launcher without opening a store, buying or installing anything."""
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
      window.active=false;window.playReady=true;window.calls=[];window.present=false;
      window.Pad={
        status:()=>JSON.stringify({online:true}),
        apps:()=>JSON.stringify({platform:'android',hardware:{arch:'arm64',model:'TV'},apps:[]}),
        playStoreAvailable:()=>playReady,
        openPlayStore:id=>{calls.push(['store',id]);return playReady&&!window.rejectStore},
        browser:url=>{calls.push(['browser',url]);return true},
        launch:id=>{calls.push(['web',id]);return true},
        androidApps:()=>JSON.stringify({enabled:active,apps:[
          {id:'GAME_ID',name:'A <svg onload=bad()>',game:true,titleId:'game_openttd'},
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
    tap('hub:filter:4')
    assert not p.locator('[data-action^="play:launch:"]').count()
    pad('a')
    expect(button('play:enable')).to_be_visible()
    pad('b')
    assert not p.evaluate('active')
    tap('play:consent')
    pad('a')
    expect(button('play:launch:'+game)).to_be_visible()
    assert p.locator('[data-action^="play:launch:"]').count() == 1
    assert not p.locator('.hub-grid svg[onload]').count()
    verify_layout()
    pad('a')
    assert p.evaluate('calls.pop()') == ['app',game]
    tap('hub:filter:0')
    tap('play:open')
    verify_layout()
    pad('a')
    assert p.evaluate('calls.pop()') == ['store','']
    tap('play:games')
    tap('play:details:game_openttd')
    expect(button('play:launch:'+game)).to_have_text('Auf diesem Gerät spielen')
    tap('play:launch:'+game)
    assert p.evaluate('calls.pop()') == ['app',game]
    tap('play:details:game_openttd')
    tap('play:devices')
    expect(p.locator('#popup')).to_contain_text('In Menüs anzeigen')
    tap('play:web:play_devices')
    assert p.evaluate('calls.pop()') == ['browser','https://play.google.com/library/devices']
    p.evaluate('window.rejectStore=true')
    tap('play:details:game_openttd')
    tap('play:store:game_openttd')
    assert p.evaluate('calls.pop()') == ['store','org.openttd.sdl']
    expect(p.locator('#popup')).to_contain_text('Play Store nicht erreichbar')
    tap('play:web:playfor_game_openttd')
    assert p.evaluate('calls.pop()') == ['browser','https://play.google.com/store/apps/details?id=org.openttd.sdl']
    p.evaluate('window.rejectStore=false')
    tap('play:details:game_unciv')
    tap('play:store:game_unciv')
    assert p.evaluate('calls.pop()') == ['store','com.unciv.app']
    tap('play:stream')
    tap('play:details:media_netflix')
    tap('play:store:media_netflix')
    assert p.evaluate('calls.pop()') == ['store','com.netflix.mediaclient']
    p.evaluate('present=true;padResume()')
    p.wait_for_timeout(240)
    tap('play:details:media_netflix')
    tap('play:launch:'+movie)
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
    tap('play:launch:'+movie)
    expect(button('play:launch:'+movie)).to_have_count(0)
    tap('play:disable')
    expect(button('play:launch:'+game)).to_have_count(0)
    assert p.evaluate('!active && !JSON.stringify(localStorage).includes("GAME_ID")'.replace("GAME_ID",game))
    p.evaluate('playReady=false;padResume()')
    tap('hub:filter:0')
    tap('play:open')
    expect(button('play:web:play_apps')).to_be_visible()
    assert not button('play:store').count()
    tap('play:games')
    tap('play:details:game_openttd')
    assert not button('play:launch:'+game).count()
    pad('b')
    tap('play:open')
    tap('play:web:play_apps')
    assert p.evaluate('calls.pop()') == ['browser','https://play.google.com/store/apps?hl=de']
    tap('play:stream')
    tap('play:details:media_prime')
    tap('play:web:media_prime')
    assert p.evaluate('calls.pop()') == ['web','web:media_prime']
    p.close()
    # A fresh document without the Android bridge.
    p = browser.new_page(viewport={'width':1280,'height':720},has_touch=True)
    p.set_default_timeout(4000)
    p.on('pageerror', lambda e: errors.append(e.stack))
    p.goto(file.as_uri()+'#apps/pc')
    tap('play:open')
    assert button('play:web:play_pc').count() == 1 and not button('play:store').count(), (errors, p.inner_text('.hub-grid'))
    url = 'http://127.0.0.1:38764/'+'t'*30+'/'
    data = {'platform':'linux','hardware':{'arch':'arm64','model':'Raspberry Pi 5'},'apps':[]}
    actions = []

    def launch(r):
        actions.append(json.loads(r.request.post_data)['id'])
        r.fulfill(json={'ok':True})

    def apps(r):
        body = json.loads(r.request.post_data)
        data['androidAppsEnabled']=body.get('enabled',data.get('androidAppsEnabled',False))
        r.fulfill(json={'ok':True,'enabled':data['androidAppsEnabled'],'apps':[dict(id=game,name='ARM-App')]})

    p.route(url,lambda r:r.fulfill(path=file,content_type='text/html'))
    p.route(url+'api/apps',lambda r:r.fulfill(json=data))
    p.route(url+'api/update',lambda r:r.fulfill(json={'state':'none'}))
    p.route(url+'api/launch',launch)
    p.route(url+'api/android-apps',apps)
    p.goto(url)
    p.wait_for_timeout(360)
    tap('page:7')
    expect(p.locator('.hub-heading')).to_contain_text('Raspberry Pi 5')
    p.evaluate('window.zockoGames={}')
    tap('play:open')
    assert button('games:android').count()==1 and not button('play:store').count(), (errors, p.inner_text('.hub-grid'))
    assert 'ohne Android-Laufzeit' in p.inner_text('.hint')
    tap('play:web:play_apps')
    tap('play:stream')
    tap('play:details:media_youtube')
    tap('play:web:media_youtube')
    p.wait_for_timeout(110)
    assert actions==['web:play_apps','web:media_youtube'],actions
    data.update(androidRuntime=True,androidClients=[{'id':'waydroid:com.android.vending'}])
    p.evaluate('window.zockoGames=null;padResume()')
    tap('play:open')
    tap('play:store')
    tap('play:back')
    tap('hub:filter:4')
    tap('play:consent')
    tap('play:enable')
    tap('play:launch:'+game)
    tap('play:disable')
    expect(button('play:launch:'+game)).to_have_count(0)
    assert actions[-2:]==['waydroid:com.android.vending','wayapp:'+game],actions
    assert not errors,errors
    browser.close()
    print('OK · Google Play, Android TV, consent and revocation, sorting, pad, return, media, Web, Pi and Waydroid')
