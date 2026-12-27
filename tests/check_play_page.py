"""Use an HTTPS test origin. No external pages or player data are taken from the network."""
import os
from pathlib import Path
from playwright.sync_api import sync_playwright

root = Path(__file__).resolve().parents[1]
url = "https://nexowatt.github.io/ZOCKO/spielen/"
with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=os.getenv("ZOCKO_CHROMIUM"))
    for width, height in ((390, 844), (844, 390), (1366, 768)):
        context = browser.new_context(has_touch=True, viewport=dict(width=width, height=height))
        page = context.new_page()
        page.set_default_timeout(7000)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.route('**/*',lambda r:r.fulfill(path=root/'web/index.html',content_type='text/html')
                   if r.request.url.split('#')[0] == url else r.abort())
        page.goto(url)
        page.locator(".retro-scroll .cover canvas").first.wait_for()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth+1")
        for game in ("prismapuls","nebelwacht"):
            page.goto(url+"#spiel/"+game)
            page.wait_for_selector("#console>canvas")
            assert page.url==url+"#game-center"
            page.wait_for_timeout(250)
            assert page.evaluate("""() => {
                const c=document.querySelector('#console>canvas');
                return new Set(new Uint32Array(c.getContext('2d').getImageData(0,0,c.width,c.height).data.buffer)).size>=3;
            }""")
            page.locator('[data-fn="quit"]').first.tap()
            page.locator(".center-card").first.wait_for()
        assert not errors, errors
        print("OK · browser game links, return to game center",width,height)
        context.close()
    browser.close()
