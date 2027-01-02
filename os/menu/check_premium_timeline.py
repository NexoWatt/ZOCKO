"""Time Machine with actual GB moves, IndexedDB and a simulated controller."""
import os

from playwright.sync_api import sync_playwright
from check_system import PAGE, URL
from ui_probe import configure_waits
from check_premium import pad_to, PACK


def check(browser):
    page = browser.new_page(viewport=dict(width=960, height=540))
    probe = configure_waits(page, timeout=12000)
    errors = []
    game = 'demo:lichtspur'
    owned = True
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.add_init_script("localStorage.setItem('zocko.osPadReady','true')")

    def serve(route):
        url = route.request.url
        if url == URL:
            return route.fulfill(content_type="text/html", body=PAGE)
        if url == URL+"api/apps":
            return route.fulfill(json=dict(platform="linux", apps=[], games=[],
                hardware=dict(model="Gaming PC",arch="x86_64")))
        if url == URL+"api/premium":
            return route.fulfill(json=dict(ok=True, active=owned, enabled=True, pack=PACK))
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

    def keys():
        return page.evaluate("""async()=>{
          const db=await Retro.premiumDB();
          return new Promise((ok,fail)=>{
            const r=db.transaction('states').objectStore('states').getAllKeys();
            r.onsuccess=()=>ok(r.result.filter(k=>k[0]==='zocko-timeline-v1'));
            r.onerror=()=>fail(r.error);
          });
        }""")

    page.route("**/*", serve)
    page.goto(URL)
    page.locator('.zp-badge').wait_for()
    observe()
    start()
    save()
    quit_game()
    original = read(game)
    assert original and not keys()
    store()
    choose('multi')
    choose('multi:pick:1')
    choose('multi:set:1')
    back()
    switch(1)
    store()
    choose('timeline')
    choose('timeline:on')
    page.locator('#modal-title',has_text='Time Machine · An').wait_for()
    back()
    pad('b')
    start()
    personal = 'player:1:' + game
    pad('right')
    moves(1)
    save()
    first = read(personal)
    pad('b')
    pad('right')
    moves(2)
    save()
    second = read(personal)
    assert first != second and read([personal, 'previous']) == first
    quit_game()
    store()
    choose('timeline')
    choose('timeline:game:0')
    page.locator('[data-action="premium:timeline:play:1"]').wait_for()
    entries = keys()
    assert len(entries)==2 and all(k[1:5]==[1,1,game,'gb'] for k in entries)
    page.reload()
    page.locator('.zp-badge').wait_for()
    observe()
    store()
    choose('timeline')
    choose('timeline:game:0')
    choose('timeline:play:1')
    page.locator('#console').wait_for()
    moves(1)
    assert read(personal)==second and read([personal,'previous'])==first
    assert keys()==entries and read(game)==original
    # Saving after a trip starts a new branch. No edits to the archived points.
    save()
    quit_game()
    store()
    choose('timeline')
    choose('timeline:game:0')
    assert keys()[:2]==entries and len(keys())==3
    assert read([personal,'previous'])==second
    choose('timeline:play:1')
    page.locator('#console').wait_for()
    moves(2)
    for i in range(4):
        save()
        if i!=3:
            pad('b')
    quit_game()
    manual=read(personal)
    store()
    choose('timeline')
    choose('timeline:game:0')
    assert [k[5] for k in keys()]==[2,3,4,5,6,7]
    assert page.locator('[data-action^="premium:timeline:play:"]').count()==6
    # A damaged copy is rejected, with no change to the live slot.
    page.evaluate("""async k=>{
      const db=await Retro.premiumDB();
      return new Promise((ok,fail)=>{
        const tx=db.transaction('states','readwrite'),s=tx.objectStore('states');
        tx.oncomplete=()=>ok();tx.onabort=()=>fail(tx.error);
        const r=s.get(k);
        r.onsuccess=()=>{
          const entry=r.result,file=JSON.parse(entry.file);
          file.checksum='bad';
          s.put({...entry,file:JSON.stringify(file)},k);
        }
      });
    }""",keys()[-1])
    choose('timeline:play:0')
    page.locator('#modal-title',has_text='Zeitpunkt nicht geladen').wait_for()
    assert read(personal)==manual and not page.locator('#console').count()
    pad('b')
    choose('timeline:off')
    page.locator('#modal-title',has_text='Time Machine · Aus').wait_for()
    back()
    choose('multi')
    choose('multi:pick:1')
    choose('multi:set:1')
    back()
    choose('timeline')
    page.locator('#popup',has_text='Noch keine Zeitpunkte').wait_for()
    back()
    choose('multi')
    choose('multi:pick:1')
    choose('multi:set:1')
    back()
    choose('timeline')
    choose('timeline:game:0')
    choose('timeline:erase')
    pad('b')
    assert len(keys())==6
    choose('timeline:erase')
    choose('timeline:clear')
    page.locator('#popup',has_text='Noch keine Zeitpunkte').wait_for()
    assert not keys() and read(personal)==manual and read(game)==original
    owned=False
    back()
    choose('timeline')
    page.locator('#modal-title',has_text='Vorschau').wait_for()
    assert not page.locator('[data-action="premium:timeline:on"]').count()
    assert not errors,errors
    page.close()
    print("OK · Time Machine, six points, reload, branch, corruption, bank change, erase and preview")


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.environ.get("ZOCKO_CHROMIUM"))
        check(browser)
        browser.close()
