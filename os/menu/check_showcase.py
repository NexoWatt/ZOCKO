"""Controller home presentation on both OS architectures, without real accounts or network."""
import os
import re

from playwright.sync_api import expect, sync_playwright
from check_system import PAGE, URL


def check(browser, arch, model, width, height):
    page = browser.new_page(viewport=dict(width=width, height=height), reduced_motion="no-preference")
    page.set_default_timeout(9000)
    errors, news, starts = [], [], []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.add_init_script("""localStorage.setItem('zocko.osPadReady','true');
        localStorage.setItem('zocko.recent',JSON.stringify(['demo:kurvenwind','demo:bogenbucht','demo:wolkensaat']))""")
    token = "b" * 24

    def serve(route):
        req = route.request
        if req.url == URL:
            return route.fulfill(content_type="text/html", body=PAGE)
        if req.url == URL+"api/apps":
            return route.fulfill(json=dict(platform="linux", apps=[], games=[], hardware=dict(arch=arch, model=model)))
        if req.url == URL+"api/os":
            action = req.post_data_json.get("action")
            if action == "cloud-news":
                news.append(req.post_data_json)
                item = dict(provider="xbox", id=token, productId="9ZZZZZZZZZZZ", name="Neu <b>Nord</b>")
                return route.fulfill(json=dict(ok=True, providers=[], catalogues=[dict(id="xbox", items=[item])]))
            if action in ("sessions", "stream-library"):
                return route.fulfill(json=dict(ok=True, games=[], sessions=[]))
        if req.url in (URL+"api/launch", URL+"api/browser"):
            starts.append(req.post_data_json)
        if req.url.startswith(URL+"api/"):
            return route.fulfill(json=dict(ok=False, items=[], players=[], sessions=[], games=[]))
        return route.abort()

    def select(target):
        target.dispatch_event("pointerdown")
        target.dispatch_event("pointerup")
        expect(target).to_have_class(re.compile(r"\bsel\b"))

    page.route("**/*", serve)
    page.goto(URL)
    hero = page.locator("html[data-menu-ready] .play-hub")
    expect(hero).to_be_visible()
    for name in ("Kurvenwind", "Bogenbucht", "Wolkensaat"):
        tile = page.locator('.console-quick[data-item="demo:'+name.lower()+'"]')
        select(tile)
        expect(hero.locator("h1")).to_have_text(name)
        expect(hero.locator(".spot-info")).to_contain_text("Offline spielbar")
        expect(hero.locator(".spot-art canvas")).to_be_visible()
        assert not page.evaluate("!!window.Retro.active")
        assert hero.evaluate("""h=>{
            const b=h.getBoundingClientRect(), a=h.querySelector('.actions').getBoundingClientRect();
            const p=h.querySelector('.pill').getBoundingClientRect();
            return a.bottom<=b.bottom&&a.right<=b.right&&p.top>=b.top;
        }""")
    assert not starts and not news, (starts, news)
    page.emulate_media(reduced_motion="reduce")
    select(page.locator('.console-quick[data-item="demo:kurvenwind"]'))
    expect(hero.locator(".spot-art")).to_be_visible()
    page.wait_for_timeout(900)
    expect(hero.locator(".spot-art canvas,.spot-art video")).to_have_count(0)
    hero.locator('.zp-guest').click()
    expect(page.locator('.zp-avatar-picker button')).to_have_count(8)
    page.locator('#popup [data-action="premium:profiles:portrait:0:5"]').click()
    expect(page.locator('#popup')).to_be_hidden()
    assert page.evaluate("localStorage.getItem('zocko.player.0.avatar')") == "5"
    assert not news
    with page.expect_response(lambda r:r.url == URL+"api/os" and r.request.post_data_json == dict(action="cloud-news")):
        page.locator('nav [data-action="page:2"]').click()
    page.locator('nav [data-action="page:0"]').click()
    page.reload()
    expect(hero.locator('.zp-guest .zp-face')).to_have_css('color', 'rgb(255, 228, 249)')
    fresh = page.locator('.console-tiles [data-item="new-'+token+'"]')
    expect(fresh).to_be_visible(timeout=9000)
    select(fresh)
    expect(hero.locator("h1")).to_have_text("Neu <b>Nord</b>")
    expect(hero.locator("h1 b")).to_have_count(0)
    expect(hero.locator(".spot-info")).to_contain_text("Xbox")
    assert news == [dict(action="cloud-news")]*2, news
    page.evaluate("localStorage.setItem('zocko.cloudNews.auto','false')")
    page.reload()
    expect(hero).to_be_visible()
    page.wait_for_timeout(3100)
    assert len(news) == 2 and not starts and not errors, (news, starts, errors)
    page.close()
    print("OK ·", model, "· home previews, avatar, reduced motion and opt-out")


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.environ.get("ZOCKO_CHROMIUM"))
        check(browser, "x86_64", "AK1", 1280, 720)
        check(browser, "arm64", "Raspberry Pi 5", 800, 480)
        browser.close()
