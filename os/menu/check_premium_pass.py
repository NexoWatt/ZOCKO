"""Portable settings test in two isolated Chromium kiosks. No provider traffic."""
import json
import os

from playwright.sync_api import sync_playwright
from check_premium import PACK, PIXEL
from check_system import PAGE, URL


def check(browser):
    errors, payloads, launches, external = [], [], [], []
    unknown = "https://not-a-game.invalid/"
    marker = "fixture-only-session-token"
    shared = {"osPadReady": True}

    def kiosk(initial=None, licensed=True):
        page = browser.new_page(viewport=dict(width=960, height=540))
        page.set_default_timeout(12000)
        page.on("pageerror", lambda e: errors.append(str(e)))
        seed = json.dumps({**shared, **(initial or {})})
        page.add_init_script("""for(const [k,v] of Object.entries("""+seed+""")){
            if(!localStorage.getItem('zocko.'+k))localStorage.setItem('zocko.'+k,JSON.stringify(v))
        }""")

        def serve(route):
            url = route.request.url
            if url == URL:
                return route.fulfill(content_type="text/html", body=PAGE)
            if url == URL+"api/apps":
                return route.fulfill(json=dict(platform="linux",apps=[],games=[],
                    hardware=dict(model="Gaming PC",arch="x86_64")))
            if url == URL+"api/premium":
                return route.fulfill(json=dict(ok=True,active=licensed,enabled=True,pack=PACK))
            if url == URL+"api/premium-pass":
                payloads.append(route.request.post_data_json)
                return route.fulfill(json=dict(ok=True,qr=PIXEL))
            if url == URL+"api/launch":
                launches.append(route.request.post_data_json)
            if url.startswith(URL+"api/"):
                return route.fulfill(json=dict(ok=True,ready=True,sessions=[]))
            if url.startswith(unknown) or marker in url:
                external.append(url)
            return route.abort()

        page.route("**/*", serve)
        page.goto(URL)
        page.locator("html[data-menu-ready]").wait_for()
        return page

    def button(page, key):
        return page.locator('#popup [data-action="premium:'+key+'"]')

    def pad(page, key):
        page.evaluate("k=>{window.padKey(k);window.padKeyUp(k)}",key)

    def choose(page, key):
        element = button(page,key)
        element.wait_for()
        assert element.evaluate("""b=>{
          const el=b.closest('.dialog'),buttons=[...el.querySelectorAll('button')];
          const delta=buttons.indexOf(b)-buttons.findIndex(x=>x.matches('.sel'));
          const dir=delta>0?'right':'left';
          for(let i=0;i<Math.abs(delta);i++){padKey(dir);padKeyUp(dir)}
          return b.matches('.sel')&&el.scrollWidth<=el.clientWidth+1;
        }"""), key
        pad(page,"a")

    def read(page, key):
        return page.evaluate("k=>JSON.parse(localStorage.getItem('zocko.'+k))",key)

    def store(page):
        page.locator('[data-action="page:6"]').first.click()
        page.locator('.zp-entry').first.click()
        page.locator('.zp-landing').wait_for()

    def switch(page, slot):
        choose(page,"profiles")
        choose(page,"profiles:pick:"+str(slot))
        choose(page,"profiles:use:"+str(slot))
        page.locator('.zp-badge').wait_for()
        assert read(page,"premiumPlayer") == slot
        store(page)
        choose(page,"pass")

    def type_code(page, code):
        alphabet = "1234567890ABCDEFGHIJKLMNOPQRSTUVWXYZ -"
        for c in code:
            choose(page,"pass:type:"+str(alphabet.index(c)))

    # Explicitly selected, ordinary personal profiles only.
    preview = kiosk(licensed=False)
    store(preview)
    choose(preview,"pass")
    assert "Vorschau" in preview.locator("#popup h2").inner_text() and not button(preview,"pass:show").count()
    preview.close()
    family = {"pin": {"hash": "fixture"}, "child": 0,
              "rules": {"3": {"minutes": 15, "spent": 0, "allow": ["demo:lichtspur"]}}}
    child = kiosk({"premiumPlayer": 3,"family.v1": family})
    store(child)
    choose(child,"pass")
    assert "Kinderansicht" in child.locator("#popup").inner_text()
    assert not button(child,"pass:show").count() and not button(child,"pass:enter").count()
    child.close()
    locked = kiosk({"family.v1": dict(family,child=3)})
    locked.locator('.zf-room').wait_for()
    pad(locked,'b')
    assert locked.locator('#frame').is_hidden() and not button(locked,"pass").count()
    locked.close()

    source = kiosk({"player.1.name": "Mäx 7", "player.1.premiumLayout": {"theme":1,"motion":True,"lists":[[marker]]},
                    "player.1.favorites": ["xbox", "demo:kurvenwind", "steam:999", unknown, "app_nintendo"],
                    "player.1.recent": ["app_play", "rom:n64:offline", "game_openttd"],
                    "player.1.tvPicture": 3, "player.1.remotePro": [{"host":"192.168.10.45"}],
                    "player.1.password": marker, "player.1.passGames": [unknown]})
    store(source)
    choose(source,"pass")
    assert "gemeinsame Profil" in source.locator('#popup').inner_text()
    assert not button(source,"pass:enter").count() and not button(source,"pass:show").count()
    assert not payloads
    switch(source,1)
    # A switched profile drops retired catalog tiles but keeps offline games.
    assert read(source, "player.1.favorites") == ["xbox", "demo:kurvenwind", "steam:999", unknown]
    assert read(source, "player.1.recent") == ["rom:n64:offline", "game_openttd"]
    choose(source,"pass:games")
    choose(source,"pass:toggle:0")
    choose(source,"pass:toggle:5")
    pad(source,"b")
    assert read(source,"player.1.passGames") == ["pick-asphalt","luna-bond"]
    source.evaluate("""v=>{
      document.cookie='fixture='+v[0];
      localStorage.setItem('zocko.player.1.passGames',JSON.stringify(['pick-asphalt','luna-bond',v[1],v[0]]));
    }""", [marker, unknown])
    choose(source,"pass:show")
    image = source.locator(".zp-check img")
    image.wait_for()
    assert image.get_attribute("src") == "data:image/png;base64,"+PIXEL
    code = source.locator(".zp-code").inner_text()
    # Independently derive the only permitted v1 fields. No provider token,
    # URL, account data, Steam IDs, private address or extra layout metadata.
    bits = 1 | (1 << 2) | (1 << 5) | (1 << 10) | (2 << 17) | (3 << 19) | (1 << 21)
    expected = f"MAEX 7-1{bits:07d}"
    checksum = 0
    for char in expected:
        checksum = (31 * checksum + ord(char)) % 97
    assert code == expected + f"{checksum:02d}", code
    assert payloads == [dict(code=code)]
    pad(source,"b")
    source.close()

    previous = {"player.2.name":"Robin", "player.2.favorites":["demo:lichtspur"],
                "player.2.passGames":["luna-lego"], "player.2.tvPicture":1,
                "player.2.premiumLayout":{"theme":0,"bar":2}}
    target = kiosk(previous)
    store(target)
    switch(target,2)
    choose(target,"pass:enter")
    type_code(target,code[:-1]+str((int(code[-1])+1)%10))
    choose(target,"pass:check")
    target.locator('#toast',has_text="Prüfziffern").wait_for()
    assert not button(target,'pass:apply').count()
    choose(target,"pass:del")
    type_code(target,code[-1])
    choose(target,"pass:check")
    assert "Asphalt Legends" in target.locator("#popup").inner_text()
    assert "007 First Light" in target.locator("#popup").inner_text()
    assert target.locator("#popup .sel").get_attribute("data-action") == "premium:pass:correct"
    pad(target,"b")
    assert target.locator(".zp-name").inner_text().startswith(code)
    assert all(read(target,k)==v for k,v in previous.items())
    choose(target,"pass:check")
    # Simulate a full disk and make sure partial edits roll back.
    target.evaluate("""()=>{
      const save=Storage.prototype.setItem;
      Storage.prototype.setItem=function(k,v){
        if(k==='zocko.player.2.passGames'){
          Storage.prototype.setItem=save;
          throw new DOMException('fixture','QuotaExceededError');
        }
        return save.call(this,k,v);
      };
    }""")
    choose(target,"pass:apply")
    target.locator('#toast',has_text="Speicher prüfen").wait_for()
    assert all(read(target,k)==v for k,v in previous.items())
    choose(target,"pass:apply")
    button(target,'pass:open:0').wait_for()
    assert read(target,"player.2.name")=="MAEX 7"
    assert read(target,"player.2.favorites")==["demo:lichtspur","xbox","demo:kurvenwind"]
    assert read(target,"player.2.premiumLayout")==dict(theme=1,motion=True,bar=2)
    assert read(target,"player.2.tvPicture")==3
    assert read(target,"player.2.passGames")==["pick-asphalt","luna-bond"]
    assert not target.evaluate("""v=>v.some(item=>JSON.stringify(localStorage).includes(item))""",
                               [marker,unknown,"192.168.10.45","steam:999"])
    assert not target.evaluate('document.cookie')
    assert not launches and not external and payloads == [dict(code=code)]
    choose(target,"pass:open:0")
    assert "Konto" in target.locator("#popup").inner_text()
    pad(target,"b")
    assert not launches
    choose(target,"pass:open:5")
    with target.expect_response("**/api/launch"):
        choose(target,"pass:provider")
    assert launches == [dict(id="screen:direct:luna-bond")], launches
    assert not errors and not external, (errors, external)
    target.close()
    print("OK · Player Pass QR and pad, profiles, checksum, rollback, cloud IDs and explicit provider launch")


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.environ.get("ZOCKO_CHROMIUM"))
        check(browser)
        browser.close()
