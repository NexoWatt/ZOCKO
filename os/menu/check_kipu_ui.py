"""ZOCKO Store integration test. Exercise the staged kiosk without a network or a real game process."""
import os
import time
from pathlib import Path
from playwright.sync_api import sync_playwright, expect
import install

BASE = "http://127.0.0.1:38767/" + "k" * 32 + "/"
PAGE = install.frontend((Path(__file__).resolve().parents[2] / "web/index.html").read_text())
TITLE = "Kipu & Taro – Die Windinseln"


def test(browser, arch, model, package):
    page = browser.new_page(viewport={"width": 1280, "height": 720}, has_touch=True)
    page.add_init_script("localStorage.setItem('zocko.osPadReady','true')")
    page.set_default_timeout(6500)
    errors, calls = [], []
    page.on("pageerror", lambda exc: errors.append(exc.stack))
    game = dict(id="kipu", name=TITLE, source="ZOCKO", mb=256, installed=True, removable=True,
                version="1.7.0", freeGame=True, packageName="Kipu-und-Taro-1.7.0-"+package+".zip",
                packageAvailable=True, available=True, detail="Jump ’n’ Run · 1–2 Spieler · Gamepad oder Tastatur")
    other = dict(id="openttd", name="OpenTTD", source="Alpine Linux", mb=480,
                 installed=True, available=True, detail="Maus und Tastatur")
    data = dict(platform="linux", hardware=dict(arch=arch, model=model), apps=[], games=[])
    status = dict(ok=True, games=[other, game], free=2000, arch=arch, busy=False,
                  current="kipu", progress=100, message="")
    popup = page.locator("#popup")
    tile = page.locator('#book-grid [data-item="zlocal:native:kipu"]')

    def serve(route):
        req = route.request
        if req.url == BASE:
            return route.fulfill(content_type="text/html", body=PAGE)
        if not req.url.startswith(BASE + "api/"):
            return route.abort()
        if req.url.endswith("/apps"):
            local = [dict(g, id="native:"+g["id"]) for g in status["games"] if g["installed"]]
            return route.fulfill(json=dict(data, localTitles=local))
        if req.url.endswith(("/steam-library", "/premium")):
            return route.fulfill(json={"ok": False, "active": False})
        if req.url.endswith("/os"):
            body = req.post_data_json
            action = body["action"]
            if action == "rom-usb-open":
                calls.append(body)
                game.update(packageAvailable=True, available=True, reason="")
                return route.fulfill(json={"ok": True, "active": True})
            if action.startswith("native-"):
                if action != "native-status":
                    calls.append(body)
                if action in ("native-install", "native-remove"):
                    remote = action == "native-install" and game.get("sourceMode") == "cloud"
                    assert body == dict(action=action, id="kipu", confirm="download" if remote else "yes")
                    installed = action == "native-install"
                    game.update(installed=installed, removable=installed, updateAvailable=False,
                                installedVersion=game["version"] if installed else "")
                    status["message"] = "Installiert." if installed else "Entfernt."
                return route.fulfill(json=status)
        return route.fulfill(json=dict(ok=True, items=[], players=[], sessions=[], running=0))

    def item(key, area="#popup"):
        return page.locator(area + ' [data-action="' + key + '"]').first

    def pad(key):
        page.evaluate("k=>{padKey(k);padKeyUp(k)}", key)

    artwork = None

    def cover(container):
        nonlocal artwork
        image = container.locator("img.zocko-cover")
        expect(image).to_have_count(1)
        expect(image).to_be_visible()
        src = image.get_attribute("src") or ""
        assert src.startswith("data:image/webp;base64,"), "Expected an embedded WebP cover"
        assert image.evaluate("""async img => {
            await img.decode();
            return img.currentSrc === img.src && img.naturalWidth >= 640 && img.naturalHeight > 0;
        }"""), "Cover did not load at full resolution"
        if artwork is None:
            artwork = src
        assert src == artwork, "The same title must use the same local cover in every view"

    def title():
        item("games:home", "main").tap()
        expect(popup.locator("button.sel")).to_have_text("GALAXIO-Spiele")
        pad("a")
        expect(item("games:native:kipu")).to_contain_text("Kostenlos")
        cover(item("games:native:kipu"))
        assert not item("games:native:openttd").count()
        pad("a")
        expect(popup.locator("h2")).to_have_text(TITLE)
        expect(popup).not_to_contain_text("Premium")
        cover(popup.locator(".dialog"))

    def fit():
        for w, h in ((320, 640), (800, 480), (3840, 2160), (1280, 720)):
            page.set_viewport_size({"width": w, "height": h})
            assert popup.locator(".dialog").evaluate("d=>d.scrollWidth<=d.clientWidth+1"), (w, h)
            if w >= 1280:
                assert popup.locator(".dialog").evaluate("d=>d.scrollHeight<=d.clientHeight+1"), (w, h)
                cover(popup.locator(".dialog"))

    def capture(name):
        folder = os.getenv("ZOCKO_CAPTURE")
        if folder and arch == "arm64":
            page.screenshot(path=Path(folder) / ("kipu-"+name+".png"))

    page.route("**/*", serve)
    page.goto(BASE)
    item("page:6", "body").tap()
    expect(item("localstore:free", "main")).to_have_text("Kostenlose Spiele")
    expect(item("localstore:premium", "main")).to_have_text("Premium-Spiele")
    for w, h in ((320, 640), (568, 320), (800, 480), (3840, 2160), (1280, 720)):
        page.set_viewport_size({"width": w, "height": h})
        assert page.locator(".store-heading").evaluate("d=>d.scrollWidth<=d.clientWidth+1"), (w, h)
    capture("store")
    item("localstore:free", "main").tap()
    expect(popup.locator("h2")).to_have_text("Kostenlose Spiele")
    expect(item("games:native:kipu")).to_have_text(TITLE+" · Installiert")
    cover(item("games:native:kipu"))
    capture("free")
    pad("a")
    expect(popup.locator("h2")).to_have_text(TITLE)
    expect(item("games:play:kipu")).to_be_visible()
    cover(popup.locator(".dialog"))
    pad("b")
    item("localstore:premium", "main").tap()
    expect(popup.locator("h2")).to_have_text("Premium-Spiele")
    expect(popup).to_contain_text("Noch keine Premium-Spiele")
    assert not item("games:native:kipu").count()
    pad("b")
    assert not calls
    item("page:1", "body").tap()
    expect(tile).to_have_count(1)
    expect(page.locator("#book-grid button").first).to_have_attribute("data-item", "zlocal:native:kipu")
    expect(tile).to_contain_text(TITLE)
    cover(tile)
    capture("library")
    item("filter:2", "main").tap()
    expect(tile).to_have_count(1)
    tile.focus()
    pad("a")
    # Keep the real page's CSP. Poll from Playwright without in-page eval.
    deadline = time.monotonic() + 6.5
    while not page.evaluate("() => (JSON.parse(localStorage.getItem('zocko.recent'))||[])[0]==='zlocal:native:kipu'"):
        if time.monotonic() >= deadline:
            raise AssertionError("Kipu fehlt nach dem Start in den zuletzt gespielten Titeln.")
        page.wait_for_timeout(50)
    expect(popup).to_be_hidden()
    assert calls == [dict(action="native-play", id="kipu")]
    item("filter:3", "main").tap()
    expect(tile).to_have_count(1)
    item("filter:0", "main").tap()
    title()
    expect(item("games:play:kipu")).to_be_visible()
    expect(popup).to_contain_text("Pause → Bildqualität")
    if model == "Raspberry Pi 5":
        expect(popup).to_contain_text("1080p")
        expect(popup).to_contain_text("bis zum nächsten Start")
    else:
        expect(popup).not_to_contain_text("1080p")
    assert not item("games:graphics:zlocal:native:kipu").count()
    fit()
    capture("installed")
    item("games:remove:kipu").tap()
    expect(popup).to_contain_text("Spielstände")
    expect(popup.locator(".sel")).to_have_text("Zurück")
    pad("b")
    tile.focus()
    pad("select")
    expect(popup).to_contain_text("Spielstände")
    expect(popup.locator(".sel")).to_have_text("Abbrechen")
    assert len(calls) == 1
    item("games:yes-remove:kipu").tap()
    expect(popup).to_contain_text("Entfernt.")
    pad("b")
    expect(tile).to_have_count(0)
    item("games:home", "main").tap()
    item("games:linux").tap()
    expect(item("games:native:openttd")).to_be_visible()
    assert not item("games:native:kipu").count()
    pad("b")
    game.update(available=False, reason="256 MiB erforderlich.")
    status.update(free=100)
    title()
    expect(item("os:ota-storage")).to_be_visible()
    pad("b")
    status.update(free=2000)
    game.update(packageAvailable=False, reason="Spielpaket fehlt. Bitte den USB-Spielestick verbinden.")
    title()
    expect(popup).to_contain_text("ROMs/ZOCKO-Spiele/"+game["packageName"])
    assert not item("games:install:kipu").count()
    fit()
    capture("usb")
    item("games:usb:kipu").tap()
    expect(item("games:install:kipu")).to_be_visible()
    capture("ready")
    pad("b")
    # Already staged package on the boot volume, no further USB action needed.
    title()
    item("games:install:kipu").tap()
    expect(popup).to_contain_text("Datenlaufwerk")
    expect(popup).not_to_contain_text("Internet")
    expect(popup.locator(".sel")).to_have_text("Zurück")
    assert calls == [dict(action="native-play", id="kipu"), dict(action="native-remove", id="kipu", confirm="yes"),
                     dict(action="rom-usb-open")]
    item("games:yes-install:kipu").tap()
    item("dismiss").tap()
    expect(tile).to_have_count(1, timeout=10000)
    expect(popup).to_be_hidden()
    assert calls[-1] == dict(action="native-install", id="kipu", confirm="yes")
    # A future Premium-only game must remain removable after access expires.
    extra = dict(game, name="Testspiel", id="testspiel", freeGame=False, premiumRequired=True,
                 entitled=False, available=True)
    status["games"].append(extra)
    item("book:refresh", "main").tap()
    locked = page.locator('#book-grid [data-item="zlocal:native:testspiel"]')
    expect(locked).to_have_count(1)
    locked.tap()
    expect(item("games:remove:testspiel")).to_be_visible()
    assert not item("games:play:testspiel").count()
    pad("b")
    item("games:home", "main").tap()
    item("games:zocko").tap()
    expect(item("games:native:testspiel")).to_contain_text("Premium")
    expect(item("games:native:kipu")).to_contain_text("Kostenlos")
    item("games:native:testspiel").tap()
    expect(item("games:remove:testspiel")).to_be_visible()
    assert not item("games:play:testspiel").count()
    extra.update(installed=False, removable=False)
    item("games:native:testspiel").tap()
    expect(popup).to_contain_text("Premium-Freischaltung")
    assert not item("games:install:testspiel").count()
    extra.update(entitled=True)
    item("games:native:testspiel").tap()
    expect(item("games:install:testspiel")).to_be_visible()
    pad("b")
    game.update(installed=False, removable=False, packageAvailable=False, sourceMode="cloud")
    title()
    item("games:install:kipu").tap()
    expect(popup).to_contain_text("aus dem Internet")
    expect(popup.locator(".sel")).to_have_text("Zurück")
    assert not item("games:yes-install:kipu").count()
    assert len(calls) == 4
    item("games:yes-download:kipu").tap()
    expect(item("games:play:kipu")).to_have_text("Jetzt spielen")
    assert calls[-1] == dict(action="native-install", id="kipu", confirm="download")
    pad("b")
    remote = arch == "x86_64"
    game.update(installedVersion="1.6.0", updateAvailable=True, sourceMode="cloud" if remote else "local",
                packageAvailable=True)
    item("book:refresh", "main").tap()
    expect(tile).to_contain_text("Update verfügbar")
    tile.focus()
    pad("a")
    expect(item("games:install:kipu")).to_have_text("Aktualisieren")
    expect(item("games:play:kipu")).to_have_text("Mit 1.6.0 weiterspielen")
    expect(popup).to_contain_text("1.6.0 → 1.7.0")
    fit()
    capture("upgrade")
    item("games:play:kipu").tap()
    expect(popup).to_be_hidden()
    assert calls[-1] == dict(action="native-play", id="kipu")
    item("page:6", "body").tap()
    item("localstore:free", "main").tap()
    expect(item("games:native:kipu")).to_have_text(TITLE+" · Update auf 1.7.0")
    cover(item("games:native:kipu"))
    pad("a")
    expect(popup.locator(".sel")).to_have_text("Aktualisieren")
    cover(popup.locator(".dialog"))
    pad("a")
    expect(popup).to_contain_text("Spielstände bleiben erhalten")
    expect(popup.locator(".sel")).to_have_text("Zurück")
    assert len(calls) == 6
    if remote:
        expect(popup).to_contain_text("aus dem Internet")
    else:
        expect(popup).not_to_contain_text("Internet")
    yes = item("games:yes-"+("download" if remote else "install")+":kipu")
    yes.focus()
    pad("a")
    expect(item("games:play:kipu")).to_have_text("Jetzt spielen")
    assert calls[-1] == dict(action="native-install", id="kipu", confirm="download" if remote else "yes")
    pad("a")
    expect(popup).to_be_hidden()
    assert calls[-1] == dict(action="native-play", id="kipu")
    item("page:0", "body").tap()
    quick = page.locator('.console-quick[data-item="zlocal:native:kipu"]')
    expect(quick).to_contain_text(TITLE)
    # The TV row uses the square GALAXIO atlas instead of the wide detail art.
    sleeve = quick.locator(".gal-cover.gal-kipu")
    expect(sleeve).to_be_visible()
    assert sleeve.evaluate("""async el => {
        const image = new Image();
        image.src = getComputedStyle(el).backgroundImage.slice(5,-2);
        await image.decode();
        return image.currentSrc.startsWith("data:image/jpeg;base64,") &&
            image.naturalWidth===1536 && image.naturalHeight===1024;
    }""")
    capture("quick")
    assert not errors, errors
    page.close()
    print("OK", arch, "Kipu · offline cover in Store, local list, details, library and quick start, controller, USB, Premium and 1.6 → 1.7")


with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=os.environ.get("ZOCKO_CHROMIUM"))
    test(browser, "arm64", "Raspberry Pi 5", "ARM64")
    test(browser, "x86_64", "Steam Deck", "x86_64")
    browser.close()
