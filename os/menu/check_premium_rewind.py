"""Rewind the bundled games with their real engines and IndexedDB, in an isolated browser."""
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path

from playwright.sync_api import sync_playwright
from check_system import PAGE, URL


PACK = json.loads((Path(__file__).resolve().parents[2] / "commerce/demo-pack.json").read_text())


def check(browser):
    page = browser.new_page(viewport=dict(width=1280, height=720))
    page.set_default_timeout(7000)
    errors, unexpected = [], []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.add_init_script("localStorage.setItem('zocko.osPadReady','true')")
    start = datetime(2026, 12, 1, tzinfo=timezone.utc)
    page.clock.install(time=start)
    page.clock.pause_at(start + timedelta(seconds=1))

    def fake(route):
        url = route.request.url
        if url == URL:
            return route.fulfill(content_type="text/html", body=PAGE)
        if url == URL+"api/apps":
            return route.fulfill(json=dict(platform="linux", apps=[], games=[],
                                           hardware=dict(model="Raspberry Pi 5", arch="arm64")))
        if url == URL+"api/premium":
            assert route.request.post_data_json == dict(action="premium-status")
            return route.fulfill(json=dict(ok=True, active=True, enabled=True, pack=PACK))
        if url == URL+"api/premium-backup":
            unexpected.append(url)
        if url.startswith(URL+"api/"):
            return route.fulfill(json=dict(ok=True, ready=True, sessions=[]))
        return route.abort()

    def pad(key):
        page.evaluate("k=>{window.padKey(k);window.padKeyUp(k)}", key)

    def toggle(mode):
        for key in ["page:6", "premium:home"]:
            page.locator('[data-action="'+key+'"]').first.evaluate("b=>b.click()")
        for key in ["premium:rewind", "premium:rewind:"+mode]:
            target = page.locator('#popup [data-action="'+key+'"]')
            delta = target.evaluate("""b=>{
                const buttons=[...document.querySelectorAll('#popup button')];
                return buttons.indexOf(b)-buttons.findIndex(x=>x.classList.contains('sel'));
            }""")
            for _ in range(abs(delta)):
                pad("right" if delta > 0 else "left")
            assert target.evaluate("b=>b.classList.contains('sel')")
            pad("a")
        pad("b")
        page.locator(".zp-landing").wait_for()
        pad("b")
        assert page.locator("#popup").is_hidden()

    def launch(name):
        # Start the shipped ROM through the normal player. Supply no fabricated save state.
        page.evaluate("""async n=>{
          const a={...window.ZGames.find(g=>g.id===n),id:'demo:'+n};
          Retro.start(a,await Retro.unpack(a),error=>{if(error)throw Error(error)});
        }""", name)
        page.clock.run_for(350)
        pad("l")
        assert paused()

    def saved(name):
        # Hash the actual persisted save and check the complete list of state keys.
        return page.evaluate("""async n=>{
          const db=await Retro.premiumDB(), store=db.transaction('states').objectStore('states');
          const read=req=>new Promise((ok,fail)=>{
            req.onsuccess=()=>ok(req.result);req.onerror=()=>fail(req.error)
          });
          const [state,keys]=await Promise.all([read(store.get('demo:'+n)),read(store.getAllKeys())]);
          if(!state)throw Error('Missing normal save');
          const bytes=new TextEncoder().encode(JSON.stringify(state));
          return [keys,Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)))];
        }""", name)

    def paused():
        return page.locator("#console .pausepanel").is_visible()

    def button(fn):
        return page.locator('#console .pausepanel [data-fn="'+fn+'"]')

    def choose(fn):
        delta = button(fn).evaluate("""b=>{
          const buttons=Array.from(document.querySelectorAll('#console .pausepanel button'));
          return buttons.indexOf(b)-buttons.findIndex(x=>x.classList.contains('chosen'));
        }""")
        for _ in range(abs(delta)):
            pad("right" if delta > 0 else "left")
        assert button(fn).evaluate("b=>b.classList.contains('chosen')")
        pad("a")

    def ready(fn):
        return button(fn).get_attribute("aria-disabled") == "false"

    def moves(expected):
        assert page.evaluate("window.gameForCheck.memory.memoryBytes[0xc004]") == 2*expected

    page.route("**/*", fake)
    page.goto(URL)
    # The OS has a 1.5 s splash fallback when font loading or apps are slow.
    # Its timer cannot advance while Playwright has the simulated clock paused.
    page.clock.run_for(1700)
    page.locator("html[data-menu-ready] .zp-badge").wait_for()
    launch("mondkurier")
    assert not button("rewind5").count()
    choose("quit")
    toggle("on")
    page.evaluate("""()=>{
      const makeGB=window.zGameBoy;
      window.zGameBoy=sink=>{
        const engine=makeGB(sink);
        if(sink)window.gameForCheck=engine;
        return engine;
      };
    }""")

    for game in ["mondkurier", "lichtspur"]:
        launch(game)
        page.clock.run_for(11000)  # Paused wall time must not fill the ring.
        assert not ready("rewind5") and not ready("rewind10")
        choose("rewind5")
        assert paused()
        choose("save")
        page.locator("#console small", has_text="gespeichert").wait_for()
        baseline = saved(game)
        pad("b")
        page.clock.run_for(3000)
        if game == "lichtspur":
            pad("right")
        page.clock.run_for(5000)
        if game == "lichtspur":
            moves(1)
            pad("right")
        page.clock.run_for(3000)
        pad("l")
        if game == "lichtspur":
            moves(2)
        assert ready("rewind5") and ready("rewind10")
        choose("rewind5")
        assert not paused()
        pad("l")
        if game == "lichtspur":
            moves(1)
        assert ready("rewind5") and not ready("rewind10")
        choose("rewind5")
        assert not paused()
        pad("l")
        if game == "lichtspur":
            moves(0)
        assert not ready("rewind5")
        pad("b")
        page.clock.run_for(5500)
        pad("l")
        assert ready("rewind5")
        choose("load")
        page.locator("#console .pausepanel").wait_for(state="hidden")
        pad("l")
        assert not ready("rewind5") and not ready("rewind10")
        pad("b")
        page.clock.run_for(4500)
        if game == "lichtspur":
            pad("right")
        page.clock.run_for(6100)
        pad("l")
        if game == "lichtspur":
            moves(1)
        assert ready("rewind10")
        choose("rewind10")
        assert not paused()
        pad("l")
        if game == "lichtspur":
            moves(0)
        assert not ready("rewind5")
        choose("quit")
        assert saved(game) == baseline
        print("OK ·", game, "· controller, 5 s twice, 10 s, timeline reset and untouched save")

    toggle("off")
    launch("lichtspur")
    assert not button("rewind5").count() and not button("rewind10").count()
    choose("quit")
    assert not unexpected, unexpected
    assert not errors, errors
    page.close()


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.environ.get("ZOCKO_CHROMIUM"))
        check(browser)
        browser.close()
