"""Actual staged OS UI with local fixtures. No Google account, purchases or installs."""
import os
from pathlib import Path
from playwright.sync_api import sync_playwright, expect
import install

BASE = "http://127.0.0.1:38764/" + "p" * 32 + "/"
PAGE = install.frontend((Path(__file__).resolve().parents[2] / "web/index.html").read_text())


def test(browser, arch, model):
    page = browser.new_page(viewport={"width":1280, "height":720}, has_touch=True)
    page.add_init_script("localStorage.setItem('zocko.osPadReady','true')")
    page.set_default_timeout(6500)
    errors, calls, opened, pending = [], [], [], []
    page.on("pageerror", lambda exc: errors.append(exc.stack))
    game = dict(id="openttd", name="OpenTTD", source="Alpine Linux", mb=480,
                installed=False, available=True, detail="Maus und Tastatur")
    data = dict(platform="linux", hardware=dict(arch=arch, model=model), apps=[], localTitles=[], games=[])

    def serve(route):
        req = route.request
        if req.url == BASE:
            return route.fulfill(content_type="text/html", body=PAGE)
        if not req.url.startswith(BASE + "api/"):
            return route.abort()
        if req.url.endswith("/apps"):
            return route.fulfill(json=data)
        if req.url.endswith("/launch"):
            opened.append(req.post_data_json)
        if req.url.endswith("/os"):
            body = req.post_data_json
            action = body["action"]
            if action == "web-action":
                return route.fulfill(json=dict(ok=True, menu=pending.pop() if pending else ""))
            if action.startswith("native-"):
                calls.append(body)
                if action == "native-install":
                    assert body == dict(action="native-install", id="openttd", confirm="yes")
                    game["installed"] = True
                    data["localTitles"] = [dict(game, id="native:openttd")]
                return route.fulfill(json=dict(ok=True, games=[game], free=1000, arch=arch, busy=False,
                                               current="openttd", progress=100 if game["installed"] else 0,
                                               message="OpenTTD ist installiert." if game["installed"] else ""))
        return route.fulfill(json=dict(ok=True, items=[], players=[], sessions=[], running=0, ready=True))

    def item(key, area="#popup"):
        return page.locator(area + ' [data-action="' + key + '"]').first

    def pad(key):
        page.evaluate("k=>{padKey(k);padKeyUp(k)}", key)

    page.route("**/*", serve)
    page.goto(BASE)
    item("page:1","body").tap()
    tile = page.locator('#book-grid [data-item="game_openttd"]')
    expect(tile).to_contain_text("Auf ZOCKO installieren")
    tile.tap()
    expect(item("games:native:openttd")).to_be_visible()
    pad("b")
    item("page:7","body").tap()
    item("play:open","main").tap()
    expect(page.locator(".hub-heading")).to_contain_text(model)
    item("play:devices","main").tap()
    expect(page.locator("#popup")).to_contain_text("In Menüs anzeigen")
    expect(item("games:android")).to_have_count(1 if arch=="arm64" else 0)
    with page.expect_response("**/api/launch"):
        item("play:web:play_devices").tap()
    assert opened == [{"id":"web:play_devices"}]
    item("play:games","main").tap()
    item("play:details:game_brawl","main").tap()
    expect(page.locator("#popup")).to_contain_text("keine direkte Linux-Installation")
    assert not page.locator('#popup [data-action^="games:native"]').count()
    pad("b")
    item("play:details:game_openttd","main").tap()
    expect(item("games:native:openttd")).to_have_text("Auf ZOCKO installieren")
    for w,h in ((960,540),(1280,720),(3840,2160),(1280,720)):
        page.set_viewport_size({"width":w,"height":h})
        assert page.locator("#popup .dialog").evaluate("d=>d.scrollWidth<=d.clientWidth+1")
    pad("a")
    expect(item("games:install:openttd")).to_be_visible()
    pad("b")
    # Browser handoff may only open the status screen. Cancel must be harmless.
    game.update(available=False, reason="480 MiB freier Speicher erforderlich.")
    pending.append("play-openttd")
    page.evaluate("window.dispatchEvent(new Event('focus'))")
    expect(item("os:ota-storage")).to_be_visible()
    assert not item("games:install:openttd").count()
    pad("b")
    game.update(available=True, reason="")
    pending.append("play-openttd")
    page.evaluate("window.dispatchEvent(new Event('focus'))")
    item("games:install:openttd").tap()
    expect(page.locator("#popup")).to_contain_text("480 MiB")
    assert page.locator("#popup .sel").inner_text() == "Zurück"
    assert calls and all(c=={"action":"native-status"} for c in calls)
    assert len(opened)==1
    item("games:yes-install:openttd").tap()
    expect(item("games:play:openttd")).to_have_text("Jetzt spielen", timeout=10000)
    assert [c for c in calls if c["action"]!="native-status"] == [
        dict(action="native-install",id="openttd",confirm="yes")]
    item("dismiss").tap()
    item("play:details:game_openttd","main").tap()
    expect(item("games:play:openttd")).to_have_text("Auf ZOCKO spielen")
    item("games:play:openttd").tap()
    expect(page.locator("#popup")).to_be_hidden()
    assert calls[-1] == dict(action="native-play",id="openttd")
    item("page:1","body").tap()
    item("filter:2","main").tap()
    expect(page.locator('#book-grid [data-item="zlocal:native:openttd"]')).to_have_count(1)
    expect(tile).to_have_count(0)
    assert not errors, errors
    page.close()
    print("OK", arch, "Play devices, local Linux edition, space, confirmation, launch")


with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=os.environ.get("ZOCKO_CHROMIUM"))
    test(browser, "arm64", "Raspberry Pi 5")
    test(browser, "x86_64", "Steam Deck")
    browser.close()
