"""Exercise the staged kiosk's actual controller path with an offline game shelf."""
import os

from playwright.sync_api import sync_playwright

from check_system import PAGE, URL


def check(browser, arch, model, compact):
    page = browser.new_page(viewport=dict(width=1280, height=720))
    page.set_default_timeout(7000)
    errors, launches = [], []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    games = [dict(id=f"rom:{i:032x}", name=f"Test {i:02d}", system="snes", ext="sfc", source="sd")
             for i in range(23)]

    def serve(route):
        req = route.request
        if req.url == URL:
            return route.fulfill(content_type="text/html", body=PAGE)
        if req.url == URL+"api/apps":
            return route.fulfill(json=dict(platform="linux", apps=[], games=games,
                                           hardware=dict(arch=arch, model=model, intelCompact=compact)))
        if not req.url.startswith(URL+"api/"):
            return route.abort()
        if req.url == URL+"api/os":
            action = req.post_data_json["action"]
            if action in ("sessions", "stream-library"):
                return route.fulfill(json=dict(ok=True, sessions=[], games=[]))
            if action == "hardware":
                return route.fulfill(json=dict(ok=True, model=model, accelerated=True, renderer="Mesa"))
        if req.url in (URL+"api/launch", URL+"api/rom", URL+"api/browser"):
            launches.append(req.url)
        return route.fulfill(json=dict(ok=False, items=[], players=[], sessions=[], games=[]))

    page.route("**/*", serve)
    page.add_init_script("""
        localStorage.setItem('zocko.osPadReady','true');
        localStorage.setItem('zocko.recent',JSON.stringify(
          ['demo:kurvenwind','demo:bogenbucht','demo:wolkensaat']));
    """)
    page.goto(URL)
    page.locator("html[data-menu-ready] .play-hub").wait_for()
    assert page.locator("html[data-intel-compact]").count() == int(compact)

    def move(keys, selector):
        # A dialog can overlay a selected tile. Only its own controls are eligible.
        actual = page.evaluate("""([keys,selector])=>{
            for(const k of keys.split(' ')){window.padKey(k);window.padKeyUp(k)}
            const scope=document.querySelector('#popup').hidden?'#frame':'#popup';
            const chosen=document.querySelectorAll(scope+' .sel');
            if(chosen.length===1 && chosen[0].matches(selector))return null;
            return [...chosen].map(b=>[b.dataset.action,b.dataset.item,b.className]);
        }""", [keys, selector])
        assert actual is None, (model, page.viewport_size, keys, selector, actual)

    for w,h in ((1280,720), (1920,1080)):
        page.set_viewport_size(dict(width=w, height=h))
        page.locator("#tabs [data-action='page:0']").click()
        page.locator(".play-hub .main").focus()
        move("left", ".play-hub .main")
        move("right", ".play-hub .plain")
        move("right", ".console-quick")
        move("down up", ".console-quick")
        move("left", ".play-hub .plain")
        move("down", ".console-tiles .tile")
        move("right left up", ".play-hub .plain")

        page.locator("#tabs [data-action='page:3']").focus()
        move("right", "header [data-action='os:power']")
        move("left", "#tabs [data-action='page:3']")
        move("a", "#os-system .row")
        move("left", ".os-category[data-action='os:section:0']")
        move("left", ".os-category[data-action='os:section:0']")
        move("down right", "[data-action='session:show']")
        move("left up right down", "[data-action='os:hardware']")
        move("right", "[data-action='os:hardware']")
        page.evaluate("window.padKey('a');window.padKeyUp('a')")
        page.locator("#os-hardware").wait_for()
        move("right", "#popup [data-action='os:pc-3d']" if arch == "x86_64"
             else "#popup [data-action='os:hdmi-status']")
        move("right right", "#popup [data-action='dismiss']")
        move("b", "#os-system [data-action='os:hardware']")

        page.locator("#tabs [data-action='page:1']").focus()
        move("a", "#book-grid .tile")
        cols = page.locator("#book-grid").evaluate("e=>getComputedStyle(e).gridTemplateColumns.split(' ').length")
        tile = lambda i: f"#book-grid [data-item='{games[i]['id']}']"
        move("left", tile(0))
        move("right down", tile(cols+1))
        move("up", tile(1))
        move("up", "#book-search")
        move("down", tile(1))
        move("up", "#book-search")
        move("right", "[data-action='book:add']")
        move("left down", tile(0))
        move(" ".join(["right"]*cols), tile(cols-1))
        move("down up", tile(cols-1))
        print("OK ·", model, w, h, "· spatial navigation, edges, dialog focus and mixed grids")
    assert not errors and not launches, (errors, launches)
    page.close()


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.environ.get("ZOCKO_CHROMIUM"))
        check(browser, "x86_64", "ZOCKO PC", True)
        check(browser, "arm64", "Raspberry Pi 5", False)
        check(browser, "x86_64", "Steam Deck OLED", False)
        browser.close()
