"""Exercise the kiosk Cloud view with provider snapshots and no external network."""
import os
from pathlib import Path
import time
from unittest.mock import patch

from playwright.sync_api import expect, sync_playwright

import cloud_news
import cloud_titles
from install import frontend


ROOT = Path(__file__).resolve().parents[2]
BASE = "http://127.0.0.1/" + "n" * 32 + "/"
ACTION = {"action": "cloud-news"}
GAME = "https://play.xbox.com/de-de/products/9NZKZZZZZZZ3/aurora"
ARTICLE = "https://news.xbox.com/en-us/2026/12/15/some-game/"


def snapshot(refreshing):
    # Keep the actual service response format, including its URL redaction.
    now = int(time.time()) - (cloud_news.TTL + 1 if refreshing else 0)
    games = cloud_titles._items("xbox", [dict(name="Aurora", url=GAME)], now)
    posts = cloud_news._items("xbox", [dict(title="Winterspiele und ein langer Titel, der auf einem Fernsehbildschirm mehrere Zeilen beansprucht", url=ARTICLE, date=now)], now)

    def result(items):
        return dict(ok=True, refreshing=refreshing, providers=[
            dict(id="xbox", items=items, updated=now, failed=False)])

    with patch.object(os, "getuid", return_value=1000), patch.object(os, "geteuid", return_value=1000), \
            patch.object(cloud_news._snapshots, "snapshot", return_value=result(posts)), \
            patch.object(cloud_titles._snapshot, "snapshot", return_value=result(games)):
        payload = cloud_titles.request(ACTION)
    game, = payload["catalogues"][0]["items"]
    assert "url" not in game
    # Simulate untrusted text reaching the renderer even if the host filters it.
    game["name"] += ' <i data-probe>Nord</i>' if refreshing else " II"
    posts.append(dict(posts[0], title="Invalid", url=ARTICLE.replace(".com/", ".com.invalid/")))
    return payload


def check(page):
    ui = frontend((ROOT / "web/index.html").read_text())
    cached, fresh = snapshot(True), snapshot(False)
    token = cached["catalogues"][0]["items"][0]["id"]
    reply = cached
    errors, requests, opened, launches = [], [], [], []

    def serve(route):
        req = route.request
        if req.url == BASE:
            return route.fulfill(content_type="text/html", body=ui)
        if not req.url.startswith(BASE + "api/"):
            return route.abort()
        if req.url == BASE + "api/apps":
            return route.fulfill(json=dict(platform="linux", apps=[], games=[],
                                           hardware=dict(arch="x86_64", model="AK1")))
        if req.url == BASE + "api/os":
            action = req.post_data_json.get("action")
            if action == "cloud-news":
                requests.append(req.post_data_json)
                return route.fulfill(json=reply)
            if action == "sessions":
                return route.fulfill(json=dict(ok=True, sessions=[]))
        if req.url == BASE + "api/browser":
            opened.append(req.post_data_json)
            return route.fulfill(json=dict(ok=True))
        if req.url == BASE + "api/launch":
            launches.append(req.post_data_json)
            return route.fulfill(json=dict(ok=True))
        return route.fulfill(json=dict(ok=False, items=[], players=[], sessions=[], games=[]))

    def pad(keys):
        page.evaluate("keys=>{for(const k of keys){window.padKey(k);window.padKeyUp(k)}}",
                      keys.split())
        assert not errors, errors

    def is_news(response):
        return response.url == BASE + "api/os" and response.request.post_data_json == ACTION

    def news_tab():
        expect(page.locator('[data-action="cloud:1"].active')).to_be_visible()
        pad("rt")
        expect(page.locator('[data-action="cloud:4"].active')).to_have_text("Neuheiten")

    page.route("**/*", serve)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.add_init_script("localStorage.setItem('zocko.osPadReady','true')")
    page.set_default_timeout(6500)
    with page.expect_response(BASE + "api/apps"):
        page.goto(BASE)
    pad("r r r")
    assert not requests, requests
    with page.expect_response(is_news):
        pad("r")
    news_tab()
    status = page.locator("#news-status")
    game = page.locator(f'#cloud-grid [data-action="cloud:new-{token}"]')
    post = page.locator('#cloud-grid [data-action^="cloud:post-"]')
    search = page.locator("#cloud-search")
    auto = page.locator('[data-action="cloud:news-auto"]')
    manual = page.locator('[data-action="cloud:news-check"]')
    expect(status).to_be_visible()
    expect(game).to_contain_text("Aurora <i data-probe>Nord</i>")
    expect(page.locator("[data-probe]")).to_have_count(0)
    expect(post).to_have_count(1)
    expect(post).to_contain_text("Winterspiele")

    for w,h in ((800,480), (1280,720)):
        page.set_viewport_size(dict(width=w,height=h))
        assert post.evaluate("""b=>b.scrollWidth<=b.clientWidth+1&&
            b.querySelector('strong').scrollWidth<=b.querySelector('strong').clientWidth+1""")
    # The next automatic poll completes while the user is editing a query.
    search.focus()
    search.fill("auro")
    expect(post).to_have_count(0)
    expect(game).to_be_visible()
    reply = fresh
    expect(game).to_contain_text("Aurora II")
    expect(search).to_be_focused()
    expect(search).to_have_value("auro")
    expect(post).to_have_count(0)
    search.fill("winter")
    expect(post).to_be_visible()
    expect(game).to_have_count(0)
    search.fill("")
    expect(game).to_be_visible()

    # A failed check must leave the last successful snapshot available.
    reply = dict(ok=False)
    with page.expect_response(is_news):
        manual.click()
    expect(status).to_contain_text("Abruf fehlgeschlagen")
    expect(game).to_contain_text("Aurora II")
    expect(post).to_contain_text("Winterspiele")

    # The preference survives leaving Cloud. Explicit checks still work.
    enabled = auto.inner_text()
    auto.click()
    expect(auto).not_to_have_text(enabled)
    disabled = auto.inner_text()
    count = len(requests)
    pad("l r")
    news_tab()
    expect(auto).to_have_text(disabled)
    assert len(requests) == count, requests
    reply = cached
    with page.expect_response(is_news):
        manual.click()
    expect(game).to_contain_text("Aurora <i data-probe>Nord</i>")
    reply = fresh
    expect(game).to_contain_text("Aurora II")
    expect(auto).to_have_text(disabled)
    expect(status).to_contain_text("Automatik aus")

    # Provider filters operate on the same local game and story lists.
    filters = page.locator('[data-action="cloud:news-filter"]')
    filters.click()
    page.locator('#popup [data-action="cloud:news-show-luna"]').click()
    expect(post).to_have_count(0)
    expect(game).to_have_count(0)
    filters.click()
    page.locator('#popup [data-action="cloud:news-show-all"]').click()
    expect(game).to_be_visible()
    expect(post).to_be_visible()
    assert requests == [ACTION] * len(requests)

    # Neither displaying the feed nor opening a preview launches the browser.
    confirm = page.locator('#popup [data-action="cloud:article"]')
    post.click()
    expect(confirm).to_be_visible()
    pad("b")
    expect(confirm).to_have_count(0)
    post.click()
    expect(confirm).to_be_visible()
    assert not opened, opened
    with page.expect_response(BASE + "api/browser"):
        confirm.click()
    assert opened == [dict(url=ARTICLE)], opened
    assert not launches, launches
    with page.expect_response(BASE + "api/launch"):
        game.click()
    assert launches == [dict(id="screen:direct:new-" + token)], launches
    assert not errors, errors


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.environ.get("ZOCKO_CHROMIUM"))
        check(browser.new_page(viewport=dict(width=1280, height=720)))
        browser.close()
    print("OK · Cloud-Neuheiten, Suche, Aktualisierung und bestätigter Artikelaufruf")
