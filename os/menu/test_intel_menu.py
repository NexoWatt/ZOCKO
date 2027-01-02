"""Offline geometry and focus checks against the staged kiosk in Chromium."""
import os

from playwright.sync_api import expect, sync_playwright


def exercise(browser, compact):
    from check_system import PAGE, URL

    page = browser.new_page(viewport=dict(width=1920, height=1080))
    page.set_default_timeout(12000)
    errors, launches = [], []
    page.on("pageerror", lambda e: errors.append(str(e)))
    games = [dict(id=f"rom:{i:032x}", name=f"Test {i}", system="snes", ext="sfc", source="sd")
             for i in range(500)]

    def serve(route):
        req = route.request
        if req.url == URL:
            return route.fulfill(content_type="text/html", body=PAGE)
        if not req.url.startswith(URL+"api/"):
            return route.abort()
        endpoint = req.url[len(URL+"api/"):]
        if endpoint == "apps":
            return route.fulfill(json=dict(platform="linux", apps=[], games=games,
                                           hardware=dict(arch="x86_64", model="PC", intelCompact=compact)))
        if endpoint in ("launch", "rom", "browser"):
            launches.append(endpoint)
        if endpoint == "os" and req.post_data_json.get("action") in ("sessions", "stream-library"):
            return route.fulfill(json=dict(ok=True, games=[], sessions=[]))
        return route.fulfill(json=dict(ok=False, items=[], players=[], sessions=[], games=[]))

    page.add_init_script("""
        localStorage.setItem('zocko.osPadReady','true');
        localStorage.setItem('zocko.recent',JSON.stringify(['demo:kurvenwind','demo:bogenbucht','demo:wolkensaat']));
        window.pad=key=>{window.padKey(key);window.padKeyUp(key)};
    """)
    page.route("**/*", serve)
    page.goto(URL)
    expect(page.locator("html[data-menu-ready] .play-hub")).to_be_visible()
    expect(page.locator("html[data-intel-compact]")).to_have_count(int(compact))

    def moves(steps):
        # Count geometry queries instead of asserting hardware-dependent wall times.
        return page.evaluate("""keys=>{
          const proto=Element.prototype,original=proto.getBoundingClientRect;
          let reads=0;
          proto.getBoundingClientRect=function(){reads++;return original.call(this)};
          try{
            const ids=keys.map(key=>{
              pad(key);
              return document.querySelector('#stage .sel').dataset.item;
            });
            return {reads,ids};
          }finally{proto.getBoundingClientRect=original}
        }""", steps.split())

    cover = page.evaluate("""() => ZArt.image(
        {id:'stream_test',kind:'Stream',productId:'9ZZZZZZZZZZZ'},
        'https://store-images.s-microsoft.com/image/apps.test0000?w=480&h=270&q=85')""")
    assert 'official-cover' in cover and ('loading="lazy"' in cover) == compact
    if compact:
        # Unchanged app scans keep the actual decoded cover nodes. A new ROM
        # must still appear immediately when another scan reports it.
        page.evaluate("window.originalShelf=document.querySelector('.console-tiles')")
        # Querying the streaming history is queued by Home after the app
        # scan and the synchronous DOM update, so no timed sleep is needed.
        def history(r):
            return r.url == URL+"api/os" and r.request.post_data_json.get("action") == "stream-library"

        with page.expect_response("**/api/apps"), page.expect_response(history):
            page.evaluate("window.padResume()")
        assert page.evaluate("originalShelf.isConnected")
        new_id = "rom:"+"b"*32
        new_tile = page.locator(f'.console-tiles [data-item="{new_id}"]')
        games.append(dict(games[0], id=new_id, name="Neuer Titel"))
        page.evaluate("window.padResume()")
        expect(new_tile).to_be_visible()
        games.pop()
        page.evaluate("window.padResume()")
        expect(new_tile).to_have_count(0)
        page.locator('.console-quick[data-item="demo:kurvenwind"]').focus()
        assert moves("right left")["ids"] == ["demo:bogenbucht", "demo:kurvenwind"]
        expect(page.locator(".spot-art canvas")).to_be_visible(timeout=9000)
        page.evaluate("window.dispatchEvent(new Event('blur'))")
        expect(page.locator(".spot-art")).to_have_count(0)
        with page.expect_response("**/api/apps"):
            page.evaluate("window.dispatchEvent(new Event('focus'))")

    page.locator(".console-tiles button").first.focus()
    home = moves("right "*5+"left "*5)
    page.evaluate("pad('r')")
    expect(page.locator("#book-grid button.sel")).to_be_visible()
    total = page.locator("#book-grid button").count()
    assert total >= len(games)
    library = moves("right "*4+"left "*4+"down "*5+"up "*5)
    assert library["ids"][-1] == games[0]["id"]
    # Ordinary spatial fallback still reaches search and survives a column change.
    page.evaluate("pad('up')")
    expect(page.locator("#book-search.sel")).to_be_visible()
    page.set_viewport_size(dict(width=900, height=540))
    page.evaluate("pad('down')")
    cols = page.locator("#book-grid").evaluate("el=>getComputedStyle(el).gridTemplateColumns.split(' ').length")
    assert moves("down up")["ids"] == [games[cols]["id"], games[0]["id"]]
    if compact:
        assert home["reads"] <= 20 and library["reads"] <= 18*7
        assert page.locator("#book-grid img.official-cover:not([loading=lazy])").count() == 0
    assert not errors and not launches, (errors, launches)
    print("Intel compact", compact, "·", total, "library tiles · geometry queries",
          home["reads"], "home,", library["reads"], "library")
    page.close()
    return home["ids"], library["ids"]


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.environ.get("ZOCKO_CHROMIUM"))
        normal = exercise(browser, False)
        optimized = exercise(browser, True)
        assert normal == optimized, (normal, optimized)
        browser.close()
