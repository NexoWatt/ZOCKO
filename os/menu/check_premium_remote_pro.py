"""Remote Play Pro through the OS menu with simulated PC and no LAN traffic."""
from datetime import datetime, timedelta, timezone
import os
from unittest.mock import patch

from playwright.sync_api import sync_playwright
from check_premium import PACK
from check_system import PAGE, URL
import premium_remote_pro


def check(browser):
    page = browser.new_page(viewport=dict(width=960, height=540))
    page.set_default_timeout(9000)
    errors, wakes, streams = [], [], []
    active = ""
    licensed = True
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.add_init_script("localStorage.setItem('zocko.osPadReady','true')")
    start = datetime(2026, 12, 1, tzinfo=timezone.utc)
    page.clock.install(time=start)
    page.clock.pause_at(start + timedelta(seconds=1))

    def serve(route):
        url = route.request.url
        if url == URL:
            return route.fulfill(content_type="text/html", body=PAGE)
        if url == URL+"api/apps":
            return route.fulfill(json=dict(platform="linux", apps=[], games=[],
                                           hardware=dict(model="Raspberry Pi 5", arch="arm64")))
        if url == URL+"api/premium":
            return route.fulfill(json=dict(ok=True, active=licensed, enabled=True, pack=PACK))
        if url == URL+"api/premium-remote-pro":
            assert licensed
            data = route.request.post_data_json
            with patch.object(premium_remote_pro, "USER", os.getuid()), \
                    patch("os.access", return_value=True), patch.object(premium_remote_pro, "_wake") as wake:
                result = premium_remote_pro.handle(data)
                if wake.called:
                    wakes.append(wake.call_args.args)
            return route.fulfill(json=result)
        if url == URL+"api/os":
            data = route.request.post_data_json
            if data["action"] == "remote-status":
                return route.fulfill(json=dict(ok=True, active=active,
                                               profile=dict(host="192.168.10.45", app="Steam", profile="auto")))
            if data["action"] == "remote-stream":
                assert licensed
                streams.append(data)
        if url.startswith(URL+"api/"):
            return route.fulfill(json=dict(ok=True, ready=True, sessions=[]))
        return route.abort()

    def pad(key):
        page.evaluate("k=>{window.padKey(k);window.padKeyUp(k)}", key)

    def target(key):
        return page.locator('#popup [data-action="premium:remotepro:'+key+'"]')

    def choose(b):
        b.wait_for()
        assert b.evaluate("""b=>{
          const el=b.closest('.dialog');
          return el.scrollWidth<=el.clientWidth+1;
        }""")
        b.evaluate("""b=>{
          const controls=[...document.querySelectorAll('#popup button')];
          const delta=controls.indexOf(b)-controls.findIndex(x=>x.classList.contains('sel'));
          const dir=delta>0?'right':'left';
          for(let i=0;i<Math.abs(delta);i++){window.padKey(dir);window.padKeyUp(dir)}
        }""")
        assert b.evaluate("b=>b.classList.contains('sel')")
        pad("a")

    def select(key):
        choose(target(key))

    def open_store():
        page.goto(URL)
        page.clock.run_for(1800)
        page.locator('[data-action="page:6"]').first.evaluate("b=>b.click()")
        page.locator('.zp-entry').first.evaluate("b=>b.click()")
        choose(page.locator('#popup [data-action="premium:remotepro"]'))

    def signal():
        select("ask-wake")
        target("confirm").wait_for()
        assert "Abbrechen" in page.locator("#popup .sel").inner_text()
        select("confirm")

    page.route("**/*", serve)
    open_store()
    select("new")
    select("host")
    select("erase")
    # Change the last digit of the existing private IPv4 address.
    select("letter:5")
    select("accept")
    select("app")
    select("space")
    select("letter:0")
    select("accept")
    select("mac")
    for value in "02AABBCCDDEE":
        select("letter:"+str(int(value, 16)))
    select("accept")
    select("profile")
    for _ in range(3):
        select("wait")
    select("save")
    target("pick:0").wait_for()
    expected = dict(host="192.168.10.46", app="Steam 1", profile="eco")
    row = page.evaluate("JSON.parse(localStorage.getItem('zocko.player.0.remotePro'))[0]")
    assert row == dict(expected, mac="02AABBCCDDEE", wait=15)
    assert not wakes and not streams

    open_store()
    select("pick:0")
    select("ask-wake")
    pad("b")
    assert not wakes and not streams
    active = "chiaki"
    signal()
    target("ask-wake").wait_for()
    assert not wakes and not streams
    active = ""
    signal()
    target("now").wait_for()
    assert wakes == [("192.168.10.46", bytes.fromhex("ff"*6 + "02AABBCCDDEE"*16))]
    pad("b")
    page.clock.fast_forward(16000)
    assert not streams
    signal()
    target("now").wait_for()
    page.clock.fast_forward(15000)
    page.locator("#popup").wait_for(state="hidden")
    assert streams == [dict(expected, action="remote-stream")] and len(wakes) == 2

    open_store()
    select("pick:0")
    select("ask-now")
    select("confirm")
    page.locator("#popup").wait_for(state="hidden")
    assert streams == [dict(expected, action="remote-stream")]*2 and len(wakes) == 2
    licensed = False
    open_store()
    assert target("pick:0").count() == 0
    select("clear")
    select("confirm")
    assert page.evaluate("JSON.parse(localStorage.getItem('zocko.player.0.remotePro')).length") == 0
    assert not errors, errors
    page.close()
    print("OK · PC shortcut with controller, confirmation, busy guard, cancel, timed wake and direct start")


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.environ.get("ZOCKO_CHROMIUM"))
        check(browser)
        browser.close()
