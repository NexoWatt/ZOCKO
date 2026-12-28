"""Opt-in Android library and a simulated Waydroid provider on ARM Linux."""
import json
import os
from pathlib import Path
from playwright.sync_api import sync_playwright


page = Path(__file__).resolve().parents[1] / "web/index.html"
with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=os.getenv("ZOCKO_CHROMIUM"))
    p = browser.new_page(viewport={"width": 880, "height": 390}, has_touch=True)
    p.set_default_timeout(4500)
    errors = []
    p.on("pageerror", lambda e: errors.append(e.stack))

    def tap(key):
        p.locator('[data-action="' + key + '"]').first.tap()

    p.add_init_script("""if (location.protocol==='file:') {
      window.enabled=false; window.calls=[]; window.present=true;
      window.Pad={
        status:()=>JSON.stringify({online:false,battery:80}),
        apps:()=>JSON.stringify({platform:'android',hardware:{arch:'arm64',model:'Handheld'},apps:[]}),
        showAndroidGames:value=>{enabled=value;return true},
        androidGames:()=>JSON.stringify({enabled,games:present?[
          {id:'org.example.game',name:'Probe <svg onload=bad()>'},
          {id:'org.example.game',name:'Duplicate'},
          {id:'intent://example.org',name:'Invalid'},
          {id:'org.invalid:package',name:'Invalid'}]:[]}),
        playAndroidGame:id=>{calls.push(id);return present},
        launch:id=>{throw Error('Legacy client launch: '+id)}
      }
    }""")
    p.goto(page.as_uri())
    tap("page:1")
    tap("filter:2")
    tiles = p.locator('[data-item^="droid:"]')
    assert not tiles.count()
    tap("apc:installed")
    tap("dismiss")
    assert not p.evaluate("enabled")
    tap("apc:installed")
    tap("apc:enable")
    tiles.first.wait_for()
    assert tiles.count() == 1
    assert "Probe <svg" in tiles.inner_text() and not tiles.locator("svg[onload]").count()
    assert not p.evaluate("calls")
    for w, h in [(390, 844), (480, 320), (568, 320), (800, 360), (880, 390)]:
        p.set_viewport_size({"width": w, "height": h})
        assert p.evaluate("document.documentElement.scrollWidth <= innerWidth+1")
        assert p.locator("#book-search").bounding_box()["width"] >= 65
        assert p.evaluate("""[...document.querySelectorAll('.book-tools button')].every(b=>{
          const r=b.getBoundingClientRect();return r.left>=-1&&r.right<=innerWidth+1&&r.width>=34;
        })""")
    tiles.tap()
    assert "org.example.game" in p.inner_text("#popup")
    tap("dismiss")
    assert not p.evaluate("calls")
    tiles.tap()
    tap("apc:playandroid:org.example.game")
    assert p.evaluate("calls") == ["org.example.game"]
    tiles.tap()
    p.evaluate("present=false")
    tap("apc:playandroid:org.example.game")
    tiles.wait_for(state="detached")
    p.evaluate("present=true")
    tap("apc:installed")
    tap("apc:rescan")
    tiles.wait_for()
    tap("apc:installed")
    tap("apc:disable")
    tiles.wait_for(state="detached")
    assert not p.evaluate("enabled")

    prefix = "http://127.0.0.1:38764/" + "a" * 30 + "/"
    games = [{"id": "waydroid:com.unciv.app", "name": "Unciv"}]
    data = {"platform": "linux", "apps": [], "androidGames": games,
            "hardware": {"model": "Linux ARM64", "arch": "arm64", "ramMiB": 8192}}
    actions = []

    def launch(route):
        actions.append(json.loads(route.request.post_data)["id"])
        route.fulfill(json={"ok": True})

    p.route(prefix, lambda r: r.fulfill(path=page, content_type="text/html"))
    p.route(prefix + "api/apps", lambda r: r.fulfill(json=data))
    p.route(prefix + "api/update", lambda r: r.fulfill(json={"state": "none"}))
    p.route(prefix + "api/launch", launch)
    p.goto(prefix, wait_until="networkidle")
    tap("page:1")
    tap("filter:2")
    assert not p.locator('[data-action="apc:installed"]').count()
    with p.expect_response(prefix + "api/launch"):
        p.locator('[data-item="game_unciv"]').tap()
    assert actions == [games[0]["id"]]
    assert not errors, errors
    browser.close()
    print("OK · optional Android games, confirmation, removal, local Waydroid launch on ARM")
