"""Staged Pi launcher with a simulated local Android runtime. No downloads."""
from datetime import datetime, timedelta, timezone
import os
from playwright.sync_api import sync_playwright, expect
from check_system import PAGE, URL


def exercise(browser, arch, model, pi):
    page = browser.new_page(viewport=dict(width=1280, height=720))
    page.set_default_timeout(4000)
    page.add_init_script("localStorage.setItem('zocko.osPadReady','true')")
    start = datetime(2026, 12, 1, tzinfo=timezone.utc)
    page.clock.install(time=start)
    page.clock.pause_at(start + timedelta(seconds=1))
    errors, requests, inventory, launches = [], [], [], []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    device = dict(platform="linux", hardware=dict(arch=arch, model=model), apps=[], games=[])
    state = dict(ok=True, available=True, state="missing", installed=False, session=False, store=False,
                 message="", freeMiB=300, requiredMiB=6144, progress=0)
    sample = dict(id="01234567-abcd-ef01-2345-6789abcdef01", name="Eigenes Spiel", game=True)
    gsf = "01234567890123456789"
    registration = "www.google.com/android/uncertified"
    reads, pending, leaks = [], [], []
    # A tiny local PNG stands in for the backend's fixed registration QR.
    png = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="

    def serve(route):
        req = route.request
        if any(value in req.url+(req.post_data or "") for value in (gsf, registration)):
            leaks.append(req.url)
        if req.url == URL:
            return route.fulfill(content_type="text/html", body=PAGE)
        if not req.url.startswith(URL+"api/"):
            return route.abort()
        if req.url == URL+"api/apps":
            clients = [dict(id="waydroid:com.android.vending")] if state["store"] else []
            return route.fulfill(json=dict(device, androidRuntime=state["session"], androidClients=clients))
        if req.url == URL+"api/android-apps":
            inventory.append(req.post_data_json)
            device["androidAppsEnabled"] = req.post_data_json.get("enabled", device.get("androidAppsEnabled"))
            return route.fulfill(json=dict(ok=True, enabled=device["androidAppsEnabled"], apps=[sample]))
        if req.url == URL+"api/launch":
            launches.append(req.post_data_json)
        if req.url == URL+"api/os":
            body = req.post_data_json
            action = body["action"]
            if action == "sessions" and state["session"]:
                # The launcher must be able to switch Android apps inside the same window.
                active = dict(id="a"*32, kind="local", game="waydroid:home")
                return route.fulfill(json=dict(ok=True, sessions=[active]))
            if action == "droid-gsf":
                reads.append(body)
                if len(reads) == 1:
                    return route.fulfill(json=dict(ok=False, error=gsf))
                if len(reads) == 2:
                    return route.fulfill(json=dict(ok=True, gsfId=gsf+"1"))
                if len(reads) == 3:
                    return route.fulfill(json=dict(ok=True, gsfId=gsf, qr=png))
                if len(reads) == 4:
                    return route.fulfill(json=dict(ok=True, gsfId=gsf))
                pending.append(route)
                return
            if action.startswith(("droid-", "android-")):
                requests.append(body)
                if action == "droid-status":
                    return route.fulfill(json=state)
                if action in ("droid-install", "droid-stop", "droid-start"):
                    state.update(state={"droid-install":"installing", "droid-start":"starting",
                                        "droid-stop":"stopping"}[action])
                return route.fulfill(json=dict(ok=True))
        return route.fulfill(json=dict(ok=True, ready=True, items=[], players=[], sessions=[]))

    modal = page.locator("#popup")

    def item(action, scope="#popup"):
        return page.locator(f'{scope} [data-action="{action}"]').first

    def tap(action, scope="#popup"):
        button = item(action, scope)
        expect(button).to_be_visible()
        button.dispatch_event("click")

    def pad(*keys):
        page.evaluate("keys=>keys.forEach(k=>{padKey(k);padKeyUp(k)})", keys)

    def effects():
        return [r for r in requests if r["action"] != "droid-status"]

    def check_screen():
        for width, height in ((3840, 2160), (1280, 720)):
            page.set_viewport_size(dict(width=width, height=height))
            assert modal.evaluate("""m=>[...m.querySelectorAll('.dialog,button')].every(e=>
                e.scrollWidth<=e.clientWidth+1&&e.scrollHeight<=e.clientHeight+1)"""), modal.inner_text()
        expect(modal.locator("button.sel")).to_have_count(1)

    def check_google():
        # A direct action cannot skip consent, even with Android already running.
        page.evaluate("window.zockoGames.action('droid:gsf')")
        tap("games:droid:google")
        for text in (registration, "keine Google-Zertifizierung", "nur lokal", "speichert sie nicht"):
            expect(modal).to_contain_text(text)
        expect(modal.locator("button.sel")).to_have_text("Zurück")
        before = len(requests)
        page.clock.fast_forward(6500)
        assert not reads and len(requests) == before
        pad("right", "a")
        expect(modal).to_contain_text("Geräte-ID nicht verfügbar")
        expect(modal).not_to_contain_text(gsf)
        tap("games:droid:gsf")
        expect(modal).to_contain_text("Geräte-ID nicht verfügbar")
        expect(modal).not_to_contain_text(gsf)
        tap("games:droid:gsf")
        expect(modal.locator("strong")).to_have_text(gsf)
        expect(modal.locator("img")).to_have_attribute("src", "data:image/png;base64,"+png)
        expect(modal).to_contain_text(registration)
        expect(modal).to_contain_text("ein paar Minuten")
        assert not modal.locator("a").count()
        check_screen()
        for width, height in ((320, 640), (568, 320), (800, 480), (1280, 720)):
            page.set_viewport_size(dict(width=width, height=height))
            assert modal.evaluate("""m=>[...m.querySelectorAll('.dialog,button,.zp-check')].every(e=>
                e.scrollWidth<=e.clientWidth+1)""")
        tap("games:droid")
        expect(modal).not_to_contain_text(gsf)
        tap("games:droid:google")
        tap("games:droid:gsf")
        expect(modal.locator("strong")).to_have_text(gsf)
        expect(modal.locator("img")).to_have_count(0)
        expect(modal).to_contain_text(registration)
        tap("games:droid")
        tap("games:droid:google")
        tap("games:droid:gsf")
        expect(modal).to_contain_text("lokal gelesen")
        pad("b")
        with page.expect_response(lambda r: r.url == URL+"api/os" and r.request.post_data_json["action"] == "droid-gsf"):
            pending.pop().fulfill(json=dict(ok=True, gsfId=gsf))
        expect(modal).to_be_hidden()
        assert reads == [dict(action="droid-gsf", confirm="yes")]*5
        assert gsf not in page.evaluate("JSON.stringify([localStorage,sessionStorage,document.body.innerText,location.href])")
        assert not leaks

    page.route("**/*", serve)
    page.goto(URL)
    page.clock.run_for(1500)
    tap("page:7", "body")
    tap("play:open", "main")
    assert not requests
    entry = item("games:droid", "main")
    if not pi:
        expect(entry).to_have_count(0)
        page.evaluate("window.zockoGames.action('droid')")
        assert not requests and not errors
        page.close()
        return
    expect(entry).to_contain_text("Android auf dem Pi 5")
    tap("games:android", "main")
    expect(item("games:android:check")).to_be_visible()
    tap("games:droid")
    expect(item("os:ota-storage")).to_be_visible()
    expect(item("games:droid:install")).to_have_count(0)
    expect(item("games:droid:google")).to_have_count(0)
    expect(modal).to_contain_text("300 MiB")
    check_screen()
    pad("b")
    expect(modal).to_be_hidden()
    before = len(requests)
    page.clock.fast_forward(6500)
    assert len(requests) == before
    state.update(freeMiB=16000)
    tap("games:droid", "main")
    tap("games:droid:install")
    for text in ("Waydroid", "SourceForge", "1,47 GB", "Google", "DRM", "Controller", "Datenpartition"):
        expect(modal).to_contain_text(text)
    expect(modal.locator("button.sel")).to_have_text("Zurück")
    check_screen()
    pad("a")
    tap("games:droid:install")
    assert not effects()
    pad("right", "a")
    expect(modal.locator("progress")).to_be_visible()
    assert effects() == [dict(action="droid-install", confirm="yes")]
    state.update(progress=54, message="Laden <img src=x>")
    page.clock.fast_forward(1600)
    expect(modal).to_contain_text("54 %")
    expect(modal.locator("img")).to_have_count(0)
    state.update(state="ready", installed=True, message="")
    page.clock.fast_forward(1600)
    expect(item("games:droid:start")).to_be_visible()
    assert len(effects()) == 1
    tap("games:droid:start")
    expect(modal).to_contain_text("startet im Hintergrund")
    state.update(state="running", session=True)
    page.clock.fast_forward(1600)
    expect(modal).to_contain_text("Kein Play Store erkannt")
    expect(item("games:droid:store")).to_have_count(0)
    check_screen()
    check_google()
    tap("games:droid", "main")
    tap("games:droid:show")
    expect(modal).to_be_hidden()
    expect(item("play:installed", "main")).to_be_visible()
    state.update(store=True)
    tap("games:droid", "main")
    tap("games:droid:store")
    expect(modal).to_be_hidden()
    assert effects()[1:] == [dict(action="droid-"+a) for a in ("start", "show", "store")]
    tap("games:droid", "main")
    tap("games:droid:apps")
    tap("play:consent", "main")
    assert not inventory
    tap("play:enable")
    with page.expect_response("**/api/launch"):
        tap("play:launch:"+sample["id"], "main")
    assert inventory == [dict(enabled=True)]
    assert launches == [dict(id="wayapp:"+sample["id"])]
    tap("play:open", "main")
    with page.expect_response(lambda r: r.url == URL+"api/os" and r.request.post_data_json["action"] == "droid-store"):
        tap("play:store", "main")
    expect(modal).to_be_hidden()
    assert effects()[4:] == [dict(action="droid-store")]
    tap("games:droid", "main")
    tap("games:droid:stop")
    expect(modal.locator("button.sel")).to_have_text("Zurück")
    pad("a")
    tap("games:droid:stop")
    assert len(effects()) == 5
    tap("games:droid:yes-stop")
    expect(modal).to_contain_text("wird beendet")
    assert effects()[5:] == [dict(action="droid-stop", confirm="yes")]
    state.update(state="error", session=False, store=False, message="Anhalten fehlgeschlagen.")
    page.clock.fast_forward(1600)
    expect(item("games:droid:stop")).to_be_visible()
    expect(item("games:droid:start")).to_be_visible()
    expect(item("play:installed", "main")).to_have_count(0)
    expect(item("play:store", "main")).to_have_count(0)
    state.update(available=False, installed=False, message="Nicht unterstützt")
    page.clock.fast_forward(5100)
    expect(modal).to_contain_text("Nicht unterstützt")
    expect(item("games:droid:install")).to_have_count(0)
    assert len(effects()) == 6 and not errors and not leaks, errors
    page.close()


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("ZOCKO_CHROMIUM"))
        exercise(browser, "arm64", "Raspberry Pi 5 Model B Rev 1.0", True)
        exercise(browser, "arm64", "Raspberry Pi 4", False)
        exercise(browser, "x86_64", "Steam Deck", False)
        browser.close()
        print("OK · Pi 5 Android opt-in, local GSF consent, app list, store and shutdown")
