"""Exercise the kiosk's real search fields, filters and controller focus offline."""
import os
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

from install import frontend


ROOT = Path(__file__).resolve().parents[2]
BASE = "http://127.0.0.1/" + "s" * 32 + "/"
ROM = "rom:" + "a" * 32


def check(page):
    ui = frontend((ROOT / "web/index.html").read_text())
    errors, launches = [], []
    games = [dict(id=ROM, name="Teststrecke 4", system="snes", source="sd", ext="sfc"),
             dict(id="rom:" + "b" * 32, name="Park", system="n64", source="sd", ext="z64")]

    def serve(route):
        req = route.request
        if req.url == BASE:
            return route.fulfill(content_type="text/html", body=ui)
        if not req.url.startswith(BASE + "api/"):
            return route.abort()
        endpoint = req.url[len(BASE + "api/"):]
        if endpoint == "apps":
            return route.fulfill(json=dict(platform="linux", apps=[], games=games,
                                           hardware=dict(arch="arm64", model="Raspberry Pi 5")))
        if endpoint in ("launch", "rom") or (endpoint == "os" and
                req.post_data_json.get("action") in ("native-play", "oc-stage")):
            launches.append(endpoint)
        return route.fulfill(json=dict(ok=False, items=[], players=[], sessions=[], games=[]))

    def pad(keys):
        page.evaluate("keys=>{for(const k of keys){window.padKey(k);window.padKeyUp(k)}}",
                      keys.split())

    def action(name):
        return page.locator(f'[data-action="{name}"]').first

    def tab(number):
        page.locator(f'#tabs [data-action="page:{number}"]').click()

    def selected(selector):
        expect(page.locator(selector + ".sel")).to_be_visible()

    def closed():
        expect(page.locator("#popup")).to_be_hidden()
        expect(page.locator("#console")).to_be_hidden()
        assert not errors, errors
        assert not launches, launches
        assert not page.evaluate("!!window.jetInput")

    def search(field, text, result, *, touch=False):
        # A single tap/click must open the keyboard, even after changing tabs.
        box = page.locator(field)
        expect(box).to_have_value("")
        if touch:
            box.tap()
        else:
            box.click()
        expect(keys).to_be_visible()
        # Spaces and letters mapped to controller actions must remain literal.
        page.keyboard.type(text + "x")
        expect(draft).to_have_text(text + "x")
        page.keyboard.press("Backspace")
        expect(draft).to_have_text(text)
        page.keyboard.press("Enter")
        closed()
        expect(box).to_have_value(text)
        selected(result)

    page.route("**/*", serve)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.add_init_script("localStorage.setItem('zocko.osPadReady','true')")
    page.set_default_timeout(6000)
    keys, draft = page.locator("#cloud-keyboard"), page.locator("#cloud-draft")
    with page.expect_response(BASE + "api/apps"):
        page.goto(BASE)

    tab(1)
    action("filter:5").click()
    stream = '#book-grid [data-item="stream_fortnite"]'
    search("#book-search", "fortnite", stream)
    expect(page.locator('#book-grid [data-item]')).to_have_count(1)
    pad("up")
    selected("#book-search")
    pad("a")
    expect(draft).to_have_text("fortnite")
    pad("x x")
    expect(draft).to_have_text("fortni")
    pad("b")
    closed()
    expect(page.locator("#book-search")).to_have_value("fortnite")
    selected("#book-search")
    pad("y")
    expect(keys).to_be_visible()
    action("cloud:reset").click()
    action("cloud:key:q").click()
    pad("a a start")
    closed()
    expect(page.locator("#book-search")).to_have_value("qqq")
    selected("#book-search")
    expect(page.locator("#book-grid .empty")).to_be_visible()
    pad("a")
    action("cloud:reset").click()
    action("cloud:apply").click()
    closed()
    expect(page.locator("#book-search")).to_have_value("")
    expect(page.locator('[data-action="filter:5"].active')).to_be_visible()
    expect(page.locator(stream)).to_be_visible()

    tab(4)
    search("#retro-search", "teststrecke 4", f'#rom-grid [data-item="{ROM}"]', touch=True)
    expect(page.locator("#rom-grid .game-entry")).to_have_count(1)
    pad("y")
    expect(draft).to_have_text("teststrecke 4")
    page.keyboard.press("Escape")
    closed()
    selected(f'#rom-grid [data-item="{ROM}"]')
    action("retro:tab:1").click()
    search("#retro-search", "n64", '#rom-grid [data-action="retro:system:n64"]')
    expect(page.locator('[data-action="retro:tab:1"].active')).to_be_visible()
    action("retro:tab:0").click()
    action("retro:tab:4").click()
    action("retro:group:Inklusive").click()
    search("#retro-search", "jetstrom", '#rom-grid [data-item="jet"]')
    expect(page.locator('[data-action="retro:group:Inklusive"].active')).to_be_visible()

    tab(6)
    action("retro:group:Shops").click()
    search("#retro-search", "steam", '#rom-grid [data-item="shop_steam"]')
    expect(page.locator('[data-action="retro:group:Shops"].active')).to_be_visible()
    pad("y")
    expect(draft).to_have_text("steam")
    pad("x b")
    closed()
    expect(page.locator("#retro-search")).to_have_value("steam")
    selected('#rom-grid [data-item="shop_steam"]')

    # Cloud already has exhaustive gamepad coverage. Verify the pointer path.
    tab(2)
    search("#cloud-search", "fortnite", '#cloud-grid [data-item="stream_fortnite"]')
    expect(page.locator('[data-action="cloud:1"].active')).to_be_visible()

    # Bundled games must remain searchable without user-installed ROMs.
    tab(4)
    games.clear()
    action("retro:rescan").click()
    expect(page.locator("#rom-grid .game-entry")).to_have_count(0)
    search("#retro-search", "leuchtfang", '#rom-grid [data-item="demo:schip"]')
    cover = '.retro-scroll [data-cover="0"]'
    expect(page.locator(cover)).to_be_hidden()

    # Hardware Tab enters the field without invoking the on-screen keyboard.
    action("retro:rescan").focus()
    page.keyboard.press("Tab")
    expect(page.locator("#retro-search")).to_be_focused()
    expect(keys).to_be_hidden()
    page.keyboard.press("Control+a")
    page.keyboard.press("Backspace")
    page.keyboard.press("Enter")
    closed()
    expect(page.locator("#retro-search")).to_have_value("")
    selected(cover)


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.environ.get("ZOCKO_CHROMIUM"))
        try:
            check(browser.new_page(viewport=dict(width=1280, height=720), has_touch=True))
        finally:
            browser.close()
    print("OK · Suche in Bibliothek, Retro, Game Center, Store und Cloud mit Maus, Touch und Controller")
