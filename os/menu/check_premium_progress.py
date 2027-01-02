"""Personal saves, Quick Resume and local PC routing in the staged OS menu."""
import os

from playwright.sync_api import sync_playwright
from check_system import PAGE, URL
from ui_probe import configure_waits
from check_premium import pad_to, PACK


def check(browser):
    page = browser.new_page(viewport=dict(width=1280, height=720))
    probe = configure_waits(page, timeout=12000)
    errors, requests, profiles = [], [], []
    game, pc = 'demo:lichtspur', 'zlocal:native:wesnoth'
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.add_init_script("localStorage.setItem('zocko.osPadReady','true')")

    def serve(route):
        url = route.request.url
        if url == URL:
            return route.fulfill(content_type="text/html", body=PAGE)
        if url == URL+"api/apps":
            return route.fulfill(json=dict(platform="linux", apps=[], games=[],
                localTitles=[dict(id="native:wesnoth",name="Wesnoth",source="Alpine Linux")],
                hardware=dict(model="Gaming PC",arch="x86_64")))
        if url == URL+"api/premium":
            return route.fulfill(json=dict(ok=True, active=True, enabled=True, pack=PACK))
        if url == URL+"api/os":
            body = route.request.post_data_json
            if body.get('action') == 'native-play':
                requests.append(body)
            if str(body.get("action")).startswith("graphics-pro-"):
                if body["action"] == "graphics-pro-set":
                    profiles.append(body)
                return route.fulfill(json=dict(ok=True, supported=True, fpsSupported=True, backend='source',
                    displayWidth=5120, displayHeight=1440, refresh=240, rates=[30,60,90,120,144,165,180,240,360],
                    resolution=body.get("resolution","off"), fps=body.get("fps",60), active=bool(profiles),
                    summary='Gaming-PC', targets={k:dict(width=w,height=h) for k,w,h in (
                        ("1080p",1920,540),("1440p",2560,720),("2160p",3840,1080),("native",5120,1440))}))
        if url.startswith(URL+"api/"):
            return route.fulfill(json=dict(ok=True, ready=True, sessions=[]))
        return route.abort()

    def pad(key):
        page.evaluate("k=>{window.padKey(k);window.padKeyUp(k)}",key)

    def choose(key, pause=False):
        scope, current = ('#console .pausepanel','.chosen') if pause else ('#popup','.sel')
        locator = '[data-fn="'+key+'"]' if pause else '[data-action="premium:'+key+'"]'
        target = page.locator(scope+' '+locator)
        if scope == "#popup":
            pad_to(target)
            return pad("a")
        target.wait_for()
        assert target.evaluate("""(b,args)=>{
          const list=[...document.querySelectorAll(args[0]+' button')];
          const i=list.findIndex(e=>e.matches(args[1]));
          if(i<0)return false;
          const d=list.indexOf(b)-i,k=d<0?'left':'right';
          for(let n=0;n<Math.abs(d);n++){padKey(k);padKeyUp(k)}
          return b.matches(args[1])
        }""", [scope,current]), key
        pad("a")

    def store():
        page.locator('[data-action="page:6"]').first.click()
        page.locator('.zp-entry').click()
        page.locator('.zp-landing').wait_for()

    def back():
        pad('b')
        page.locator('.zp-landing').wait_for()

    def switch(i):
        choose("profiles")
        choose("profiles:pick:"+str(i))
        choose("profiles:use:"+str(i))
        page.locator('.zp-badge').wait_for()
        assert page.evaluate("JSON.parse(localStorage['zocko.premiumPlayer'])") == i

    def observe():
        page.evaluate("""()=>{
          const makeGB=window.zGameBoy;
          window.zGameBoy=sink=>{
            const engine=makeGB(sink);
            if(sink)window.playingGB=engine;
            return engine;
          }
        }""")

    def start():
        page.locator('[data-action="page:1"]').first.click()
        page.locator('main [data-item="'+game+'"]').first.click()
        page.locator('#console').wait_for()
        probe('()=>window.playingGB.memory.memoryBytes[0xc006]>0')

    def moves(n):
        probe("""n=>{
          const m=window.playingGB.memory.memoryBytes;
          return m[0xc004]===n*2&&m[0xc005]===0;
        }""",arg=n)

    def save():
        pad("l")
        choose("save",True)
        page.locator("#console small", has_text="gespeichert").wait_for()

    def quit_game():
        choose("quit",True)
        page.locator("#console").wait_for(state="detached")

    def read(key):
        return page.evaluate("""async k=>{
          const db=await Retro.premiumDB();
          return new Promise((ok,fail)=>{
            const r=db.transaction('states').objectStore('states').get(k);
            r.onsuccess=()=>ok(r.result);r.onerror=()=>fail(r.error);
          });
        }""",key)

    page.route("**/*", serve)
    page.goto(URL)
    page.locator('.zp-badge').wait_for()
    observe()
    start()
    save()
    quit_game()
    original=read(game)
    assert original and not read(['zocko-resume-v1',0,0])
    store()
    choose('multi')
    choose('multi:pick:1')
    pad('b')
    choose('multi:pick:1')
    choose('multi:set:1')
    back()
    switch(1)
    store()
    choose('awards')
    choose('awards:on')
    back()
    choose('quick')
    choose('quick:on')
    page.locator('#modal-title',has_text='Quick Resume Pro · An').wait_for()
    back()
    pad('b')
    start()
    pad('l')
    choose('load',True)
    page.locator('#console small',has_text='Noch kein Spielstand').wait_for()
    pad('b')
    pad('right')
    moves(1)
    save()
    first=read("player:1:"+game)
    assert first and first!=original
    pad('b')
    pad('right')
    moves(2)
    pad("l")
    quit_game()
    store()
    choose("quick")
    page.locator('[data-action="premium:quick:play:'+game+'"]').wait_for()
    assert read(game)==original and read("player:1:"+game)==first
    assert len(read(['zocko-resume-v1',1,1])) == 1
    assert not read(['zocko-resume-v1',0,0])
    page.reload()
    observe()
    hero=page.locator('.play-hub [data-action="premium:quick:play:'+game+'"]')
    hero.wait_for()
    assert hero.evaluate("b=>b.classList.contains('sel')")
    pad('a')
    page.locator('#console').wait_for()
    moves(2)
    pad('l')
    quit_game()
    store()
    choose("saves")
    choose("saves:title:"+game)
    choose("saves:slot:1")
    choose("saves:save")
    choose("saves:confirm")
    page.locator('#popup',has_text='Platz 1 ist gesichert').wait_for()
    assert read(["player:1:"+game,"zocko-slots-v1","gb",1])["state"] == first
    assert not read([game,"zocko-slots-v1","gb",1])
    pad("b")
    back()
    choose("graphics")
    choose("graphics:pick:0")
    choose("graphics:size:native")
    choose("graphics:fps:360")
    assert '5120 × 1440' in page.locator('#popup').inner_text()
    assert 'Ziel 240 FPS' in page.locator('#popup').inner_text()
    choose("graphics:save")
    page.locator('[data-action="premium:graphics:off"]').wait_for()
    assert profiles==[dict(action="graphics-pro-set",id=pc,resolution='native',fps=360)]
    pad("b")
    back()
    pad("b")
    page.evaluate("id=>localStorage.setItem('zocko.player.1.recent',JSON.stringify([id]))", pc)
    page.reload()
    page.locator('.play-hub [data-action="premium:quick:pc:'+pc+'"]').wait_for()
    pad("a")
    probe("()=>JSON.parse(localStorage['zocko.player.1.achievements']).done.includes('pc')")
    assert requests == [dict(action="native-play",id="wesnoth")]
    store()
    choose("awards")
    assert "75 / 1.000 XP" in page.locator('#popup').inner_text()
    back()
    switch(0)
    assert not page.locator('.play-hub [data-action^="premium:quick:"]').count()
    assert not page.evaluate("localStorage.getItem('zocko.achievements')")
    assert read(game)==original
    # Clearing a player must not carry their external write permission to a
    # replacement player. Personal save data stays recoverable separately.
    prefs = ["zocko.backup.v1.gb."+v+game for v in ("player:1:", "player:2:", "")]
    page.evaluate("list=>list.forEach(k=>localStorage.setItem(k,'usb'))",prefs)
    store()
    choose("profiles")
    choose("profiles:pick:1")
    choose("profiles:ask:1")
    choose("profiles:clear:1")
    assert page.evaluate("list=>list.map(k=>localStorage.getItem(k))",prefs)==[None,"usb","usb"]
    assert read("player:1:"+game)==first
    assert not errors, errors
    page.close()
    print("OK · Multi-Save, real GB moves, resume after reload, native PC launch, XP and ultrawide targets")


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.environ.get("ZOCKO_CHROMIUM"))
        check(browser)
        browser.close()
