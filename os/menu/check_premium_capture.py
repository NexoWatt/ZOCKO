"""Use the staged OS kiosk, Chromium's real Canvas, MediaRecorder and IndexedDB."""
import json
import os
from pathlib import Path

from playwright.sync_api import sync_playwright
from check_premium import pad_to
from check_system import PAGE, URL
from ui_probe import configure_waits


PACK = json.loads((Path(__file__).resolve().parents[2] / "commerce/demo-pack.json").read_text())


def check(browser):
    page = browser.new_page(viewport=dict(width=1280, height=720))
    probe = configure_waits(page, timeout=6500)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.add_init_script("localStorage.setItem('zocko.osPadReady','true')")
    owned = True

    def serve(route):
        url = route.request.url
        if url == URL:
            return route.fulfill(content_type="text/html", body=PAGE,
                                 headers={"Content-Security-Policy": "media-src 'self' blob:"})
        if url == URL+"api/apps":
            return route.fulfill(json=dict(platform="linux", apps=[], games=[],
                                           hardware=dict(model="Raspberry Pi 5", arch="arm64")))
        if url == URL+"api/premium":
            assert route.request.post_data_json == dict(action="premium-status")
            return route.fulfill(json=dict(ok=True, active=owned, enabled=True, pack=PACK))
        if url.startswith(URL+"api/"):
            return route.fulfill(json=dict(ok=True, ready=True, sessions=[]))
        return route.abort()

    def game():
        page.evaluate("""() => Retro.start({id:'demo:kurvenwind',port:'kurvenwind',
                         name:'Kurvenwind'},null,()=>{})""")
        page.wait_for_timeout(200)
        pad("l")
        page.locator("#console .pausepanel").wait_for()

    def pad(key):
        page.evaluate("k=>{window.padKey(k);window.padKeyUp(k)}", key)

    def choose(selector, scope="#popup", selected=".sel"):
        button = page.locator(scope+" "+selector)
        if scope == "#popup":
            pad_to(button)
            return pad("a")
        button.wait_for()
        step = button.evaluate("""(b,args)=>{
          const all=[...document.querySelectorAll(args[0]+' button')];
          return all.indexOf(b)-all.findIndex(e=>e.matches(args[1]))
        }""", [scope, selected])
        for _ in range(abs(step)):
            pad("right" if step > 0 else "left")
        assert button.evaluate("(b,q)=>b.matches(q)", selected), selector
        pad("a")

    def option(key):
        choose('[data-fn="'+key+'"]', '#console .pausepanel', '.chosen')

    def gallery():
        page.locator('[data-action="page:6"]').first.click()
        page.locator('.zp-entry').click()
        choose('[data-action="premium:capture"]')

    def select(cmd):
        choose('[data-action="premium:capture:'+cmd+'"]')

    page.route("**/*", serve)
    page.goto(URL)
    page.locator('[data-action="page:6"]').first.wait_for()
    game()
    option('capture-shot')
    page.locator('#console small', has_text='Screenshot in der Galerie').wait_for()
    option('capture-clip')
    page.locator('.pcap-badge', has_text='Aufnahme').wait_for()
    page.wait_for_timeout(1300)
    pad("l")
    page.locator('#console small', has_text='Clip in der Galerie').wait_for()
    option('quit')
    gallery()
    page.locator('.pcap-tile').first.wait_for()
    assert page.locator('.pcap-tile').count() == 2
    select('view:2')
    select('play')
    probe("""() => {
        const video=document.querySelector('.pcap video');
        return video.muted && video.currentTime>0 && video.videoWidth>0
    }""")
    select('pause')
    assert page.locator('.pcap video').evaluate('v=>v.paused')
    select('stop')
    probe("() => document.querySelector('.pcap video').currentTime===0")
    assert not page.evaluate("async()=>!!await ZCapture.preview('demo:kurvenwind')")
    select('feature:2')
    assert page.evaluate("async()=>(await ZCapture.preview('demo:kurvenwind')).type==='video/webm'")
    assert not page.evaluate("async()=>!!await ZCapture.preview('demo:bogenbucht')")
    select('feature:2')
    assert not page.evaluate("async()=>!!await ZCapture.preview('demo:kurvenwind')")
    select('feature:2')
    select('ask:2')
    page.locator('[data-action="premium:capture:erase:2"]').wait_for()
    pad('b')
    page.locator('.pcap video').wait_for()
    select('ask:2')
    page.locator('[data-action="premium:capture:erase:2"]').wait_for()
    select('erase:2')
    assert not page.evaluate("async()=>!!await ZCapture.preview('demo:kurvenwind')")
    select('view:1')
    probe("() => document.querySelector('.pcap-media img')?.naturalWidth>0")
    owned = False
    page.reload()
    gallery()
    assert 'Vorschau' in page.locator('#modal-title').inner_text()
    select('list:0')
    page.locator('.pcap-tile').wait_for()
    select('view:1')
    select('ask:1')
    select('erase:1')
    page.locator('.pcap', has_text='Noch keine Aufnahmen').wait_for()
    pad('b')
    page.locator('.zp-landing').wait_for()
    pad('b')
    game()
    assert not page.locator('#console [data-fn^="capture-"]').count()
    option('quit')
    assert not errors, errors
    page.close()
    print("OK · Real canvas screenshot, silent WebM recording, replay, stop, deletion and licence loss")


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.environ.get("ZOCKO_CHROMIUM"))
        check(browser)
        browser.close()
