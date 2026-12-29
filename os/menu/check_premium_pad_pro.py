"""Per-title controls through the kiosk and the real ZPad browser polling loop."""
import os

from playwright.sync_api import sync_playwright
from check_premium import PACK
from check_system import PAGE, URL


def check(browser):
    page = browser.new_page(viewport=dict(width=960, height=540))
    page.set_default_timeout(7000)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.add_init_script("""
        localStorage.setItem('zocko.osPadReady','true');
        window.unit={index:0,id:'Portable',mapping:'standard',connected:true,
          buttons:Array.from({length:17},()=>({pressed:false,value:0})),axes:[0,0,0,0]};
        Object.defineProperty(navigator,'getGamepads',{value:()=>[unit]});
    """)

    def serve(route):
        url = route.request.url
        if url == URL:
            return route.fulfill(content_type="text/html", body=PAGE)
        if url == URL+"api/apps":
            return route.fulfill(json=dict(platform="linux", apps=[], games=[],
                                           hardware=dict(model="Gaming PC", arch="x86_64")))
        if url == URL+"api/premium":
            return route.fulfill(json=dict(ok=True, active=True, enabled=True, pack=PACK))
        if url.startswith(URL+"api/"):
            return route.fulfill(json=dict(ok=True, ready=True, sessions=[]))
        return route.abort()

    def pad(key):
        page.evaluate("k=>{window.padKey(k);window.padKeyUp(k)}", key)

    def button(i, pressed):
        page.evaluate("""([i,pressed])=>{
            unit.buttons[i]={pressed,value:pressed?1:0};
            return new Promise(ok=>requestAnimationFrame(()=>requestAnimationFrame(()=>ok(true))));
        }""", [i, pressed])

    def axis(value):
        page.evaluate("""v=>{
            unit.axes[0]=v;
            return new Promise(ok=>requestAnimationFrame(()=>requestAnimationFrame(()=>ok(true))));
        }""", value)

    def select(cmd):
        b = page.locator('#popup [data-action="premium:'+cmd+'"]')
        b.wait_for()
        step = b.evaluate("""b=>{
          const all=[...document.querySelectorAll('#popup button')];
          return all.indexOf(b)-all.findIndex(e=>e.classList.contains('sel'));
        }""")
        for _ in range(abs(step)):
            pad('right' if step > 0 else 'left')
        assert b.evaluate("b=>b.classList.contains('sel')"), cmd
        assert b.evaluate("""b=>{
            const d=b.closest('.dialog');
            return d.scrollWidth<=d.clientWidth+1;
        }"""), cmd
        pad("a")

    def edit():
        page.goto(URL)
        page.locator(".zp-badge").wait_for()
        for key in ["r", "r", "r", "up", "up", "a"]:
            pad(key)
        select('padpro')
        item = page.locator('#popup .zp-list button', has_text='Lichtspur')
        select(item.get_attribute('data-action').removeprefix('premium:'))

    def start(game):
        page.evaluate("""async n=>{
          const a={...window.ZGames.find(g=>g.id===n),id:'demo:'+n};
          Retro.start(a,await Retro.unpack(a),error=>{if(error)throw Error(error)});
        }""", game)
        page.locator('#console>canvas').wait_for()

    def lit(key):
        return page.locator('#console [data-key="'+key+'"]').evaluate("b=>b.classList.contains('lit')")

    page.route("**/*", serve)
    edit()
    select("padpro:button:0")
    select("padpro:assign:b")
    select("padpro:stick")
    select("padpro:dead-plus")
    select("padpro:sens-plus")
    assert "14 %" in page.locator(".zp-name").inner_text()
    assert "105 %" in page.locator(".zp-name").inner_text()
    pad("b")
    select("padpro:save")
    assert page.evaluate("JSON.parse(localStorage['zocko.padPro'])['demo:lichtspur'].keys[0]") == "b"

    # A full reload must restore only this game's layer, never global calibration.
    page.reload()
    page.locator(".zp-badge").wait_for()
    start('lichtspur')
    page.keyboard.down('z')
    assert lit('a') and not lit('b')
    page.keyboard.up('z')
    button(0, True)
    assert lit('b') and not lit('a')
    button(0, False)
    assert not lit('b')
    button(1, True)
    assert lit('a') and not lit('b')
    button(1, False)
    axis(.62)
    value = page.evaluate("ZPad.read(0).lx")
    assert abs(value - ((.62-.14)/.86)**(100/105)) < 1e-6
    assert not lit('right')
    axis(.8)
    assert lit('right')
    axis(.1)
    assert page.evaluate("ZPad.read(0).lx") == 0 and not lit('right')
    axis(0)
    button(4, True)  # L is reserved for Pause.
    button(4, False)
    page.locator("#console .pausepanel").wait_for()
    assert page.evaluate("Retro.active.padProfile===null")
    button(0, True)
    button(0, False)
    assert page.locator("#console .pausepanel").is_hidden()
    page.evaluate("Retro.active.end()")

    start("mondkurier")
    button(0, True)
    assert lit('a') and not lit('b')
    button(0, False)
    axis(.62)
    assert lit('right')
    assert abs(page.evaluate("ZPad.read(0).lx") - (.62-.12)/.88) < 1e-6
    axis(0)
    page.evaluate("Retro.active.end()")
    # The per-title action follows the user's existing device mapping, e.g.
    # a pad set up so its physical X button is the launcher's A button.
    page.evaluate("""() => {
      localStorage.setItem('zocko.pad.v1.web/Portable/standard/17/4',JSON.stringify([['btn2','a']]));
      localStorage.setItem('zocko.sticks.v1.web/Portable/standard/17/4',JSON.stringify({dead:20,sens:50}));
    }""")
    page.reload()
    page.locator(".zp-badge").wait_for()
    start('lichtspur')
    button(2, True)
    assert lit('b') and not lit('a')
    button(2, False)
    axis(.62)
    assert abs(page.evaluate("ZPad.read(0).lx") - value) < 1e-6
    axis(0)
    page.evaluate("Retro.active.end()")
    start("mondkurier")
    button(2, True)
    assert lit('a') and not lit('b')
    button(2, False)
    axis(.62)
    assert abs(page.evaluate("ZPad.read(0).lx") - ((.62-.20)/.8)**2) < 1e-6
    axis(0)
    page.evaluate("Retro.active.end()")
    edit()
    select("padpro:reset")
    pad("b")
    assert page.evaluate("!!localStorage['zocko.padPro']")
    select("padpro:reset")
    select("padpro:clear")
    assert not page.evaluate("localStorage['zocko.padPro']")
    assert page.evaluate("JSON.parse(localStorage['zocko.sticks.v1.web/Portable/standard/17/4'])") == {"dead":20,"sens":50}
    assert page.evaluate("JSON.parse(localStorage['zocko.pad.v1.web/Portable/standard/17/4'])") == [["btn2","a"]]
    assert not errors, errors
    page.close()
    print("OK · Controller Pro, simulated Web Gamepad, per-game keys, stick curves, digital threshold and reset")


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.environ.get("ZOCKO_CHROMIUM"))
        check(browser)
        browser.close()
