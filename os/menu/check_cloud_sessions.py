"""Cloud sessions in the staged kiosk. No provider, X server or real browser session."""
import os
from playwright.sync_api import expect, sync_playwright

from check_system import PAGE, URL


def check(browser, pc):
    profile = (dict(model="ZOCKO PC", arch="x86_64", intelCompact=True) if pc else
               dict(model="Raspberry Pi 5", arch="arm64"))
    page = browser.new_page(viewport=dict(width=1280, height=720))
    page.set_default_timeout(8000)
    errors, requests, ended = [], [], []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.add_init_script("localStorage.setItem('zocko.osPadReady','true')")
    browser_row = dict(kind="web", id="b"*32, game="browser")
    stream = dict(kind="stream", id="a"*32, game="screen:xbox")
    rows = [browser_row]
    title = dict(id="c"*24, provider="xbox", name="Live <img> Rennen")
    live = dict(games=[title], played=[title], playing={})
    scans, delayed = [], []

    def serve(route):
        req = route.request
        if req.url == URL:
            return route.fulfill(content_type="text/html", body=PAGE)
        if req.url == URL+"api/apps":
            return route.fulfill(json=dict(platform="linux", hardware=profile, apps=[], games=[]))
        if req.url == URL+"api/launch":
            assert req.post_data_json["id"].startswith("screen:")
            requests.append(req.post_data_json)
            return route.fulfill(json=dict(ok=True))
        if req.url == URL+"api/os":
            body = req.post_data_json
            action = body["action"]
            if action == "sessions":
                if delayed:
                    return route.fulfill(json=dict(ok=True, sessions=delayed.pop()))
                if requests and len(scans) < 2:
                    scans.append(True)
                    if len(scans) == 2:
                        rows.append(stream)
                return route.fulfill(json=dict(ok=True, sessions=rows))
            if action == "stream-library":
                return route.fulfill(json=dict(ok=True, **live))
            if action == "session-end":
                ended.append(body)
                assert body["id"] == rows[-1]["id"] and rows[-1]["kind"] == "stream"
                rows.pop()
                return route.fulfill(json=dict(ok=True))
        if req.url.startswith(URL+"api/"):
            return route.fulfill(json=dict(ok=False, items=[], games=[], sessions=[], players=[]))
        return route.abort()

    page.route("**/*", serve)
    page.goto(URL)
    hero = page.locator("html[data-menu-ready] .play-hub")
    popup = page.locator("#popup")
    expect(hero.locator(".main")).to_have_text("Bibliothek")
    # No new window focus event. The first snapshot after launching only sees
    # the general browser; a historical game link must not count as active.
    page.locator(".console-tiles [data-action^='cloud:pick-']").first.click()
    expect(hero.locator("h1")).to_have_text("Xbox Cloud", timeout=9000)
    assert len(requests) == 1 and len(scans) == 2
    expect(hero.locator(".main")).to_have_text("Weiterspielen")
    live["playing"] = dict(xbox=title["id"])
    page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
    expect(hero.locator("h1")).to_have_text(title["name"])
    assert not hero.locator("h1 img").count()
    page.locator("#tabs [data-action='page:2']").click()
    page.keyboard.press("F9")
    expect(popup.locator(".session-panel")).to_be_visible()
    expect(hero.locator(".main")).to_have_text("Weiterspielen")
    page.keyboard.press("Escape")
    hero.locator("[data-action^='session:ask:']").click()
    expect(popup.locator(".sel")).to_have_text("Abbrechen")
    page.keyboard.press("Enter")
    assert not ended
    hero.locator("[data-action^='session:ask:']").click()
    page.keyboard.press("ArrowRight")
    page.keyboard.press("Enter")
    expect(hero.locator(".main")).to_have_text("Bibliothek")
    assert ended == [dict(action="session-end", id=stream["id"], confirm="yes")]
    assert rows == [browser_row]

    # A browser with a protected download has no force-stop action. When
    # the server later permits stopping its private child, re-confirm by ID.
    background = dict(stream, id="f"*32, closing=True, windowMissing=True, background=True)
    rows.append(background)
    page.evaluate("window.dispatchEvent(new Event('focus'))")
    expect(hero).to_contain_text("Cloud-Browser läuft noch")
    assert not hero.locator("[data-action^='session:stopAsk:']").count()
    background["canStop"] = True
    page.evaluate("window.dispatchEvent(new Event('focus'))")
    hero.locator("[data-action^='session:stopAsk:']").click()
    expect(popup.locator(".sel")).to_have_text("Abbrechen")
    assert len(ended) == 1
    popup.locator("[data-action^='session:stop:']").click()
    expect(hero.locator(".main")).to_have_text("Bibliothek")
    assert ended[-1] == dict(action="session-end", id=background["id"], confirm="stop-stream")
    # Focus may precede the restored X11 window. A previously selected Xbox
    # game cannot become a title for another provider, even after a retry.
    page.locator("#tabs [data-action='page:2']").click()
    rows.append(dict(stream, id="d"*32, game="screen:luna"))
    delayed.append([browser_row])
    page.evaluate("window.dispatchEvent(new Event('blur'));window.dispatchEvent(new Event('focus'))")
    expect(hero.locator("h1")).to_have_text("Amazon Luna", timeout=9000)
    assert not delayed
    expect(hero.locator(".main.sel")).to_have_text("Weiterspielen")
    page.keyboard.press("ArrowRight")
    page.keyboard.press("Enter")
    expect(popup.locator(".sel")).to_have_text("Abbrechen")
    popup.locator("[data-action^='session:end:']").click()
    expect(hero.locator(".main")).to_have_text("Bibliothek")
    assert ended[-1] == dict(action="session-end", id="d"*32, confirm="yes")
    assert rows == [browser_row] and not errors, errors
    print("OK ·", profile["model"], "· delayed cloud window, live title, Home, confirmed close, protected downloads")
    page.close()


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.environ.get("ZOCKO_CHROMIUM"))
        for pc in (True, False):
            check(browser, pc)
        browser.close()
