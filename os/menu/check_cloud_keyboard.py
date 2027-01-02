"""Use the kiosk controller API throughout a Cloud search in Chromium."""
import os
from pathlib import Path

from playwright.sync_api import sync_playwright

from install import frontend


ROOT = Path(__file__).resolve().parents[2]
BASE = "http://127.0.0.1/" + "c" * 32 + "/"


def check(page):
    ui = frontend((ROOT / "web/index.html").read_text())
    errors, launches = [], []

    def serve(route):
        req = route.request
        if req.url == BASE:
            return route.fulfill(content_type="text/html", body=ui)
        if not req.url.startswith(BASE + "api/"):
            return route.abort()
        if req.url == BASE + "api/apps":
            return route.fulfill(json=dict(platform="linux", apps=[], games=[],
                                           hardware=dict(arch="arm64", model="Raspberry Pi 5")))
        if req.url == BASE + "api/launch":
            launches.append(req.post_data_json)
        if req.url == BASE + "api/os" and req.post_data_json.get("action") == "stream-library":
            return route.fulfill(json=dict(ok=True, games=[
                dict(id="1" * 24, name="Fortnite", provider="xbox"),
                dict(id="2" * 24, name="Fallout 4", provider="luna")]))
        return route.fulfill(json=dict(ok=False, items=[], players=[], sessions=[], games=[]))

    def pad(keys):
        page.evaluate("keys=>{for(const k of keys){window.padKey(k);window.padKeyUp(k)}}",
                      keys.split())
        assert not errors, errors
        assert not launches, launches

    def selected(selector):
        target = page.locator(selector).first
        assert target.is_visible() and target.evaluate("e=>e.classList.contains('sel')"), (
            selector, page.locator(".sel").all_text_contents())

    def draft(text):
        assert page.locator("#cloud-keyboard").is_visible()
        assert page.locator("#cloud-draft").text_content() == text

    def applied(text):
        assert not page.locator("#cloud-keyboard").is_visible()
        assert page.input_value("#cloud-search") == text
        assert not errors, errors

    def fit():
        for width, height in ((800, 480), (1920, 1080), (3840, 2160), (1280, 720)):
            page.set_viewport_size(dict(width=width, height=height))
            overflow = page.evaluate("""() => [...document.querySelectorAll(
                '#popup .dialog, #popup button, #cloud-keyboard')]
                .filter(e=>e.scrollWidth>e.clientWidth+1 || e.scrollHeight>e.clientHeight+1)
                .map(e=>[e.className,e.scrollWidth-e.clientWidth,e.scrollHeight-e.clientHeight])""")
            assert not overflow, ((width, height), overflow)

    page.route("**/*", serve)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.add_init_script("localStorage.setItem('zocko.osPadReady','true')")
    page.set_default_timeout(6000)
    with page.expect_response(BASE + "api/apps"):
        page.goto(BASE)

    # Reach Cloud from the console start screen with the shoulder buttons.
    pad("r r r r")
    grid = page.locator("#cloud-grid button")
    initial = grid.count()
    assert initial > 1
    selected("#cloud-grid button")
    pad("up")
    selected("#cloud-search")
    pad("up")
    selected('[data-action="cloud:1"]')
    pad("down")
    selected("#cloud-search")
    pad("a")
    selected('[data-action="cloud:key:q"]')
    fit()
    pad("a y")
    draft("q ")
    pad("x")
    draft("q")
    pad("b")
    applied("")
    selected("#cloud-search")
    assert grid.count() == initial

    # A query without hits must leave a reachable way to edit it.
    pad("a a a a start")
    applied("qqq")
    selected("#cloud-search")
    assert grid.count() == 0
    pad("a x x x")
    selected('[data-action="cloud:key:q"]')
    pad("right right right down a up right right right right right a")
    draft("fo")
    pad("left left left left left a right a")
    draft("fort")
    pad("start")
    applied("fort")
    selected("#cloud-grid button")
    assert grid.first.get_attribute("data-item") == "stream_fortnite"
    assert grid.count() < initial

    pad("y")
    draft("fort")
    pad("x b")
    applied("fort")
    selected("#cloud-grid button")

    # Type every character by traversing alternate rows in opposite directions.
    pad("up a x x x x up")
    typed = ""
    for i, row in enumerate(("1234567890-+", "qwertzuiopüß", "asdfghjklöä!", "yxcvbnm.,_?&")):
        if i:
            pad("down")
        direction = "left" if i % 2 else "right"
        pad("a" + (" " + direction + " a") * (len(row) - 1))
        typed += row[::-1] if i % 2 else row
        draft(typed)
    pad("down")
    selected('[data-action="cloud:apply"]')
    pad("right a")
    draft(typed + " ")
    pad("right a")
    draft(typed)
    pad("right a")
    draft("")
    pad("right")
    selected('#popup [data-action="dismiss"]')
    pad("a")
    applied("fort")
    pad("a down down down right right right a left left left a")
    applied("")
    assert grid.count() == initial
    selected("#cloud-grid button")
    pad("y a")
    page.keyboard.press("Escape")
    applied("")
    selected("#cloud-grid button")

    # All five kiosk tabs must accept the shortcut, including the live shelf.
    for tab in (4, 0, 3, 2, 1):
        pad("rt")
        assert page.locator(f'[data-action="cloud:{tab}"].active').is_visible()
        if tab == 3:
            page.locator('[data-action="cloud:recent-' + "1" * 24 + '"]').wait_for()
        pad("y")
        selected('[data-action="cloud:key:q"]')
        pad("a b")
        applied("")
        if tab == 3:
            pad("y right right right down a up right right right right right a start")
            applied("fo")
            selected('[data-action="cloud:recent-' + "1" * 24 + '"]')
            assert page.locator('#cloud-grid [data-action^="cloud:recent-"]').count() == 1
    pad("lt")
    assert page.locator('[data-action="cloud:2"].active').is_visible()


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.environ.get("ZOCKO_CHROMIUM"))
        check(browser.new_page(viewport=dict(width=1280, height=720)))
        browser.close()
    print("OK · Cloud-Suche mit Steuerkreuz, Bildschirmtastatur und Controller-Kürzeln")
