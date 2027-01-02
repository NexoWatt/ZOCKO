"""Exercise the generated OS kiosk. No real device, Stripe or network required."""
import json
import os
from pathlib import Path

from playwright.sync_api import sync_playwright
from check_system import PAGE, URL


PACK = json.loads((Path(__file__).resolve().parents[2] / "commerce/demo-pack.json").read_text())
PIXEL = ("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk"
         "+A8AAQUBAScY42YAAAAASUVORK5CYII=")


def pad_to(target):
    """Reach the requested dialog button using real directional presses only."""
    trace = target.evaluate("""target=>{
      const dialog=target.closest('#popup .dialog'), path=[], tried=new Map();
      const limit=dialog.querySelectorAll('button').length*6;
      for(let i=0;i<limit;i++){
        const current=dialog.querySelector('button.sel');
        if(!current)throw Error('Missing selection');
        const t=target.getBoundingClientRect(), r=current.getBoundingClientRect();
        if(current===target){
          if(t.width>0&&t.height>0&&t.top>=-1&&t.left>=-1&&t.bottom<=innerHeight+1&&
             t.right<=innerWidth+1&&dialog.scrollWidth<=dialog.clientWidth+1&&
             target.contains(document.elementFromPoint(t.x+t.width/2,t.y+t.height/2)))return null;
          throw Error('Selected button is clipped: '+target.dataset.action);
        }
        // Approach the target row, then the column. At irregular edges,
        // try another direction rather than alternating between two buttons.
        const dx=t.x+t.width/2-r.x-r.width/2, dy=t.y+t.height/2-r.y-r.height/2;
        const x=dx>0?'right':'left', y=dy>0?'down':'up';
        const options=t.bottom<=r.top+1||r.bottom<=t.top+1?[y,x]:[x,y];
        const attempts=tried.get(current)||0;
        tried.set(current,attempts+1);
        const dir=[...new Set([...options,'down','up','right','left'])][attempts%4];
        path.push(dir);
        window.padKey(dir);window.padKeyUp(dir);
      }
      return {target:target.dataset.action,path};
    }""")
    assert trace is None, trace


def exercise(browser, width, height, configured):
    page = browser.new_page(viewport=dict(width=width, height=height))
    page.set_default_timeout(5000)
    errors, requests, profiles = [], [], []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.add_init_script("localStorage.setItem('zocko.osPadReady','true')")
    pending = paid = owned = False

    def fake(route):
        nonlocal pending, owned
        url = route.request.url
        if url == URL:
            return route.fulfill(content_type="text/html", body=PAGE)
        if url == URL+"api/apps":
            return route.fulfill(json=dict(platform="linux", games=[],
                                           apps=[dict(id="retroarch", name="RetroArch", native=True,
                                                      available=True, cores=["mupen64plus_next", "play"])],
                                           localTitles=[dict(id="native:wesnoth",name="Wesnoth",source="Alpine Linux")],
                                           hardware=dict(model="Raspberry Pi 5", arch="arm64")))
        if url == URL+"api/os" and route.request.post_data_json.get("action","").startswith("graphics-pro-"):
            query = route.request.post_data_json
            assert owned and query["id"] == "zlocal:native:wesnoth"
            if query["action"] == "graphics-pro-set":
                profiles.append(query)
            targets = {f"{v}p": dict(width=v*16//9, height=v) for v in (1080,1440,2160)}
            choice = query.get("resolution", "off")
            return route.fulfill(json=dict(ok=True, supported=True, displayWidth=3840, displayHeight=2160,
                                           active=choice!="off", refresh=120, targets=targets, resolution=choice,
                                           fps=query.get("fps",60), fpsSupported=True, summary="Testanzeige"))
        if url == URL+"api/premium":
            op = route.request.post_data_json.get("action", "")
            if op.startswith("premium-"):
                assert route.request.post_data_json == dict(action=op)
                assert configured or op == "premium-status"
                requests.append(op)
                if op == "premium-checkout":
                    assert not pending and not owned
                    pending = True
                if op == "premium-claim" and paid:
                    pending, owned = False, True
                if op == "premium-restore":
                    owned = True
                if op == "premium-cancel":
                    pending = False
                reply = dict(ok=True, active=owned, enabled=configured, pending=pending)
                if pending:
                    reply["qr"] = PIXEL
                if owned:
                    reply["pack"] = PACK
                return route.fulfill(json=reply)
        if url.startswith(URL+"api/"):
            return route.fulfill(json=dict(ok=True, ready=True, sessions=[]))
        return route.abort()

    def pad(key):
        page.evaluate("k=>{window.padKey(k);window.padKeyUp(k)}", key)

    def button(action):
        return page.locator('[data-action="'+action+'"]').first

    def press(action):
        button(action).click()

    def bounds():
        assert page.locator('#popup .dialog').evaluate("""d=>{
          const r=d.getBoundingClientRect();
          return r.top>=-1 && r.left>=-1 && r.bottom<=innerHeight+1 && r.right<=innerWidth+1
                 && d.scrollWidth<=d.clientWidth+1;
        }"""), (width, page.locator('#modal-title').inner_text())

    def select(action):
        # Every premium dialog must be traversable and confirmable with just the pad.
        target = page.locator('#popup [data-action="'+action+'"]')
        target.wait_for()
        bounds()
        pad_to(target)
        pad("a")

    def back():
        pad('b')
        page.locator('.zp-landing').wait_for()

    page.route("**/*", fake)
    page.goto(URL)
    button("page:6").wait_for()
    # Exercise the current OS overlay, including Apps, before entering Premium.
    press("page:7")
    page.locator(".hub-heading").filter(has_text="Raspberry Pi 5").wait_for()
    assert button("hub:sort").is_visible()
    assert button("games:linux").is_visible()
    assert button("media:open").is_visible()
    press("hub:filter:3")
    labels = page.locator(".hub-grid").inner_text()
    assert "Nintendo 64" in labels and "RetroArch" not in labels
    assert "PlayStation 2" in labels and "PCSX2" not in labels
    press("page:6")
    page.locator(".store-release").first.wait_for()
    pad("up")
    page.locator('.store-tools #retro-search.sel').wait_for()
    pad("up")
    page.locator('.zp-entry.sel').wait_for()
    pad("a")
    page.locator('.zp-landing').wait_for()
    assert "19,99 €" in page.locator('#popup').inner_text()
    assert button("page:2").is_visible() and button("page:5").is_visible()
    assert page.locator('.zp-card').count() == 29
    # Left at the first card must not jump to the last shortcut above it.
    pad_to(page.locator('#popup [data-action="premium:graphics"]'))
    for direction, expected in (("left", "graphics"), ("right", "monitor"),
                                ("down", "multi"), ("left", "quick"), ("up", "graphics")):
        pad(direction)
        assert page.locator("#popup button.sel").get_attribute("data-action") == "premium:" + expected
    for action in ("graphics","profiles","cup","saves","rewind","capture","family","vault","monitor","padpro","remotepro","quick","multi","awards",
                   "smart","doctor","anywhere","night","pass","lan","party","roulette","challenge","ghost",
                   "timeline","comeback","share","install"):
        select("premium:"+action)
        bounds()
        if action == "graphics":
            select("premium:graphics:tv")
            select("premium:graphics:show:2")
            page.locator('.zp-tv-demo[data-zp-tv="2"] canvas').wait_for()
            assert not button('premium:graphics:use:2').count()
            select("premium:graphics")
        assert not profiles
        back()
    select("premium:style")
    select("premium:theme:2")
    assert button("premium:use:2").count() == 0
    back()
    select("premium:bars")
    select("premium:bar:1")
    assert page.locator(".zp-slot").count() == 3
    assert "Nicht verfügbar" not in page.locator("#popup").inner_text()
    back()
    select("premium:diary")
    assert page.locator(".pstats-bars>div").count() == 7
    back()
    assert page.evaluate("!Object.keys(localStorage).some(k=>/diary|premium|zocko[.]cup|zocko[.]player[.]/.test(k))")
    select("premium:info")
    assert set(requests) == {"premium-status"}
    if configured:
        select("premium:checkout")
        page.locator(".zp-check img").wait_for()
        assert requests.count("premium-checkout") == 1
        select("premium:refresh")
        page.locator(".zp-check img").wait_for()
        assert not owned
        back()
        select("premium:resume")
        select("premium:ask-cancel")
        select("premium:cancel")
        select("premium:info")
        select("premium:checkout")
        page.locator(".zp-check img").wait_for()
        paid = True
        select("premium:refresh")
        select("premium:graphics")
        select("premium:graphics:pick:0")
        select("premium:graphics:size:2160p")
        select("premium:graphics:fps:120")
        assert '3840 × 2160' in page.locator('#popup').inner_text()
        assert not profiles
        select("premium:graphics:save")
        button("premium:graphics:off").wait_for()
        assert profiles == [dict(action="graphics-pro-set",id="zlocal:native:wesnoth",resolution="2160p",fps=120)]
        select("premium:graphics:off")
        select("premium:graphics:size:1080p")
        assert profiles[-1]["resolution"] == 'off'
        select("premium:graphics:return")
        select("premium:graphics:tv")
        select("premium:graphics:show:2")
        select("premium:graphics:use:2")
        back()
        pad("b")
        press("page:1")
        page.locator('main [data-item="demo:kurvenwind"]').first.click()
        canvas = page.locator('#console[data-zp-tv="2"] > canvas')
        canvas.wait_for()
        assert canvas.evaluate("c=>c.clientWidth===innerWidth && c.clientHeight===innerHeight")
        canvas.click()
        toggle = page.locator('#console [data-fn=tv]')
        toggle.click()
        page.locator('#console[data-zp-tv="3"]').wait_for()
        toggle.click()
        page.locator('#console .pausepanel [data-fn=resume]').click()
        page.locator('#console:not([data-zp-tv]) .deck-top').wait_for()
        pad("l")
        page.locator('#console .pausepanel [data-fn=quit]').click()
        page.locator('#console').wait_for(state="hidden")
        press("page:6")
        press("premium:home")
        select("premium:saves")
        first_title = page.locator('#popup [data-action^="premium:saves:title:"]').first.get_attribute('data-action')
        select(first_title)
        button("premium:saves:slot:5").wait_for()
        select("premium:saves:slot:1")
        assert not button('premium:saves:load').count()
        select(first_title)
        select("premium:saves:page:0")
        back()
        select("premium:cup")
        select("premium:cup:count:4")
        select("premium:cup:start")
        select("premium:cup:play:0")
        select("premium:cup:result:0:1")
        assert page.evaluate("JSON.parse(localStorage['zocko.cup.v1']).scores[0]") == 1
        back()
        select("premium:cup")
        select("premium:cup:reset")
        select("premium:cup:erase")
        assert page.evaluate("!localStorage.getItem('zocko.cup.v1')")
        back()
        select("premium:diary")
        assert page.evaluate("!localStorage.getItem('zocko.diary.enabled.v1')")
        select("pstats:enable")
        select("pstats:older")
        select("pstats:recent")
        select("pstats:pause")
        back()
        select("premium:diary")
        select("pstats:enable")
        select("pstats:delete")
        select("pstats:confirm-delete")
        assert page.evaluate("!Object.keys(localStorage).some(k=>k.includes('diary'))")
        back()
        select("premium:style")
        select("premium:theme:1")
        select("premium:motion:1")
        select("premium:use:1")
        page.locator('body.zp-motion[data-zp-style="grid"]').wait_for()
        press("page:6")
        press("premium:home")
        select("premium:bars")
        select("premium:pick:0:0:0")
        select("premium:set:0:0:0")
        select("premium:apply:0")
        button("premium:bars").wait_for()
        assert "Meine Spiele" in page.locator('body').inner_text()
        page.reload()
        page.locator('body[data-zp-style="grid"]').wait_for()
        button("premium:bars").wait_for()
        press("premium:profiles")
        select("premium:profiles:pick:1")
        select("premium:profiles:edit:1")
        select("premium:profiles:letter:0")
        select("premium:profiles:save")
        select("premium:profiles:pick:1")
        select("premium:profiles:use:1")
        assert not page.locator("body[data-zp-style]").count()
        assert not button("premium:bars").count()
        assert page.locator('.zp-badge').inner_text().strip() == 'Q'
        press("page:6")
        pad("x")
        assert page.evaluate("JSON.parse(localStorage['zocko.player.1.favorites']).length===1 && !localStorage['zocko.favorites']")
        press("premium:home")
        select("premium:diary")
        select("pstats:enable")
        assert page.evaluate("localStorage['zocko.diary.enabled.v1.1']==='1' && !localStorage['zocko.diary.enabled.v1']")
        page.reload()
        page.locator('.zp-badge',has_text="Q").wait_for()
        press("premium:profiles")
        select("premium:profiles:pick:0")
        select("premium:profiles:use:0")
        page.locator('body[data-zp-style="grid"]').wait_for()
        press("premium:profiles")
        select("premium:profiles:pick:1")
        select("premium:profiles:ask:1")
        select("premium:profiles:clear:1")
        assert page.evaluate("!localStorage['zocko.diary.enabled.v1.1'] && !localStorage['zocko.player.1.favorites']")
        back()
        pad("b")
        press("premium:bars")
        select("premium:default")
        button("premium:bars").wait_for(state="hidden")
        press("page:6")
        press("premium:home")
        select("premium:backup")
        select("premium:export")
        page.locator('.zp-landing').wait_for()
        assert requests[-1] == "premium-export"
        owned = False
        page.reload()
        press("page:6")
        press("premium:home")
        select("premium:import")
        assert page.locator('body[data-zp-style]').count() == 0
        select("premium:restore")
        page.locator('body[data-zp-style="grid"]').wait_for()
        assert requests.count("premium-checkout") == 2
    else:
        assert not button("premium:checkout").count()
        back()
    pad("b")
    page.locator('#popup').wait_for(state='hidden')
    assert not errors, errors
    page.close()
    print("OK · Store", width, height, "·", "simulated checkout and extras" if configured else "offline preview")


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.environ.get("ZOCKO_CHROMIUM"))
        for size in [(1280, 720, True), (960, 540, False), (3840, 2160, True)]:
            exercise(browser, *size)
        browser.close()
