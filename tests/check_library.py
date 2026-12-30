"""Cross-platform library, official installation requests, local starts and remote pairing routes."""
import base64, json, os
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]
url=(ROOT/'web/index.html').as_uri()
with sync_playwright() as pw:
    path=os.getenv('ZOCKO_CHROMIUM')
    b=pw.chromium.launch(**({'executable_path':path} if path else {}))
    p=b.new_page(viewport={'width':880,'height':390},has_touch=True)
    p.set_default_timeout(3900)
    errors=[]
    p.on('pageerror',lambda e:errors.append(str(e)))
    def tap(key):
        p.locator('[data-action="'+key+'"]').first.tap()
    def has(key):
        return p.locator('[data-action="'+key+'"]').count()>0
    def title(key):
        p.locator('[data-item="'+key+'"]').first.tap()
    def screen(s):
        return p.inner_text(s)
    def confirm(text):
        assert text in screen('#popup'),screen('#popup')
    def find(q):
        p.locator('#book-search').fill(q)
    def visible():
        p.wait_for_selector('#console>canvas')
    p.goto(url+'#installieren/android')
    assert not has('filter:4')
    for w,h in [(320,640),(390,844),(568,320),(800,360),(896,414),(1366,936)]:
        p.set_viewport_size({'width':w,'height':h})
        assert p.evaluate("""() => [...document.querySelectorAll('.book-tools input,.book-tools button,.book-heading button,.book-tabs button,.book-title')].every(b=>{
           const r=b.getBoundingClientRect();return r.left>=-1&&r.right<=innerWidth+1&&r.height>0})"""),(w,h)
    for term in ('Google Play', 'Mario Run', 'Nintendo eShop', 'Brawl Stars', 'Clash Royale', 'Unciv'):
        find(term)
        assert not p.locator('#book-grid [data-item]').count(), term
    find('fortnite')
    assert p.locator('.book-title').count()==1
    title('stream_fortnite')
    confirm('Cloud')
    assert not has('book:install:stream_fortnite') and has('retro:cloudplay:stream_fortnite')
    tap('dismiss')
    tap('book:device');tap('book:sample:pc')
    tap('filter:4')
    assert p.locator('.book-title').count()==22
    title('game_stardew')
    assert has('book:store:game_stardew') and not has('book:install:game_stardew')
    tap('dismiss')
    tap('book:device');tap('book:sample:pi')
    assert 'kein weiterer' in screen('#book-grid')
    tap('filter:5')
    assert p.locator('.book-title').count()==21
    tap('filter:2')
    title('demo:schip');visible()
    p.locator('[data-fn="quit"]').first.tap()
    tap('page:7');tap('hub:filter:3')
    for kind in ['nes','gb','chip8','schip']:
        tap('retro:system:'+kind)
        assert has('retro:import:'+kind)
        if kind=='schip':
            tap('retro:launch:demo:schip');visible()
            p.locator('[data-fn="quit"]').first.tap()
        else:tap('dismiss')
    tap('page:1')
    tap('book:add');tap('retro:add')
    with p.expect_file_chooser() as picker:
        tap('retro:import:all')
    demo=base64.b64decode(p.evaluate('window.ZSchipDemo.data'))
    picker.value.set_files({'name':'test.sc8','mimeType':'application/octet-stream','buffer':demo})
    p.wait_for_selector('[data-item^="cart:"]')
    p.reload()
    tap('page:1')
    find('test')
    p.locator('#book-grid [data-item^="cart:"]').first.tap()
    visible()
    assert p.locator('#popup').is_hidden()
    p.locator('[data-key="select"]').tap()
    assert p.locator('.hex-pad button:visible').count()==16
    p.locator('[data-fn="quit"]').first.tap()
    print('OK · profile-aware install offers, search, Cloud, local SUPER-CHIP, import and virtual keypad')
    # Upgrades must remove defunct shortcuts without discarding disconnected games.
    retained=['stream_fortnite','game_openttd','rom:0123','droid:org.custom.game','demo:schip','other_offline']
    removed=['app_nintendo','shop_nintendo','pick_zara','app_play','shop_play','play_apps','playfor_stream_fortnite',
             'game_unciv','game_clash','game_brawl','droid:com.nintendo.zara','pkg:com.android.vending']
    p.evaluate('ids=>{for(const key of ["favorites","recent"])localStorage.setItem("zocko."+key,JSON.stringify(ids))}',retained+removed)
    p.reload()
    for i,key in [(1,'favorites'),(3,'recent')]:
        assert p.evaluate('k=>JSON.parse(localStorage.getItem("zocko."+k))',key)==retained
        tap('page:1')
        tap('filter:'+str(i))
        assert p.locator('#book-grid [data-item]').evaluate_all('items=>items.map(a=>a.dataset.item)')==[retained[n] for n in (0,1,4)]
    p.add_init_script("""if(location.protocol==='file:'){
      window.calls=[];window.owned=false;window.Pad={
        status:()=>JSON.stringify({online:true,battery:65}),
        apps:()=>JSON.stringify({platform:'android',hardware:{arch:'arm64',model:'Android',ramMiB:6144},
           apps:[{id:'pkg:org.test.play',name:'<b>Spiel</b>',isGame:true,available:true},
             {id:'pkg:com.microsoft.xboxone.smartglass',name:'Xbox'},{id:'pkg:com.playstation.remoteplay',name:'PS Remote Play'},
             {id:'pkg:com.limelight',name:'Moonlight'},{id:'pkg:com.valvesoftware.steamlink',name:'Steam Link'},
             ...(owned?[{id:'pkg:com.chucklefish.stardewvalley',name:'Stardew',isGame:true}]:[])]}),
        launch:id=>{calls.push(id);return true}
      }
    }""")
    p.reload()
    p.wait_for_timeout(400)
    tap('page:1')
    assert not has('filter:4')
    p.evaluate('owned=true')
    tap('book:refresh')
    tap('filter:2')
    assert not p.locator('[data-item="game_stardew"],[data-item^="pkg:"]').count()
    tap('filter:0')
    title('game_stardew')
    assert has('apc:open') and not has('book:install:game_stardew')
    tap('dismiss')
    tap('book:accounts');tap('book:account:app_steam')
    assert has('retro:launch:steam_games') and not has('hub:launch:app_steam')
    tap('retro:launch:steam_login')
    assert p.evaluate('calls.splice(0)')==['steam_login']
    tap('book:accounts');tap('book:account:app_xbox')
    assert p.evaluate('calls')==['web:app_xbox']
    tap('page:5')
    title('xboxremote')
    assert p.evaluate('calls')==['web:app_xbox','xboxremote']
    title('moonlight')
    assert p.locator('#remote-origin').is_visible()
    print('OK · single-package Android, no installed clients, web services and PC server configuration')
    prefix='http://127.0.0.1:38764/'+'t'*30+'/'
    def appdata():
        return dict(platform='linux',hardware=dict(model='Linux-PC',arch='x86_64',ramMiB=8192),
           apps=[dict(id='app_steam',available=True,native=True,name='Steam')],
           steamGames=[dict(id='steam:105600',name='Terraria'),dict(id='steam:777',name='Test <img>')])
    actions=[]
    p.route(prefix,lambda r:r.fulfill(path=ROOT/'web/index.html',content_type='text/html'))
    p.route(prefix+'api/apps',lambda r:r.fulfill(json=appdata()))
    p.route(prefix+'api/update',lambda r:r.fulfill(json={'state':'none'}))
    def launch(r):
        actions.append(json.loads(r.request.post_data)['id'])
        r.fulfill(json={'ok':True})
    p.route(prefix+'api/launch',launch)
    p.goto(prefix)
    p.wait_for_timeout(380)
    tap('page:1');tap('filter:2')
    tap('book:accounts');tap('book:account:app_steam')
    assert has('hub:launch:app_steam') and has('retro:launch:steam_login')
    tap('dismiss')
    assert p.locator('[data-item="steam:105600"]').count()==0
    assert p.locator('[data-item="steam:777"] img').count()==0
    title('game_terraria');title('steam:777')
    tap('filter:4');title('game_stardew');tap('book:install:game_stardew')
    p.wait_for_timeout(240)
    assert actions==['steam:105600','steam:777','install:game_stardew'],actions
    assert not errors,errors
    print('OK · Steam game detection, install request, safe labels and local launch')
    b.close()
