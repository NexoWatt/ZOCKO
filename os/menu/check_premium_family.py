"""Exercise the Family gate using only pad events after store entry."""
import os

from playwright.sync_api import sync_playwright
from check_system import PAGE, URL
from check_premium import pad_to, PACK


def exercise(browser):
    page = browser.new_page(viewport=dict(width=960, height=540))
    page.set_default_timeout(6000)
    errors, unexpected = [], []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.add_init_script("localStorage.setItem('zocko.osPadReady','true')")
    owned = True

    def fake(route):
        url = route.request.url
        if url == URL:
            return route.fulfill(content_type="text/html", body=PAGE)
        if url == URL+"api/apps":
            return route.fulfill(json=dict(platform="linux", apps=[], games=[],
                                           hardware=dict(model="Raspberry Pi 5", arch="arm64")))
        if url == URL+"api/premium":
            return route.fulfill(json=dict(ok=True, active=owned, enabled=True, pack=PACK))
        if url in (URL+"api/launch", URL+"api/premium-backup"):
            unexpected.append(url)
        if url.startswith(URL+"api/"):
            return route.fulfill(json=dict(ok=True, ready=True, sessions=[]))
        return route.abort()

    def pad(key):
        page.evaluate("k=>{window.padKey(k);window.padKeyUp(k)}", key)

    def choose(key, pause=False):
        scope, selected = ("#console .pausepanel", ".chosen") if pause else ("#popup", ".sel")
        selector = '[data-fn="'+key+'"]' if pause else '[data-action="premium:'+key+'"]'
        target = page.locator(scope+" "+selector)
        if scope == "#popup":
            pad_to(target)
            return pad("a")
        target.wait_for()
        step = target.evaluate("""(b,args)=>{
          const all=[...document.querySelectorAll(args[0]+' button')];
          return all.indexOf(b)-all.findIndex(e=>e.matches(args[1]))
        }""", [scope, selected])
        for _ in range(abs(step)):
            pad("right" if step > 0 else "left")
        assert target.evaluate("(b,q)=>b.matches(q)", selected), key
        pad("a")

    def pin(value="123456"):
        for digit in value:
            choose("family:key:"+digit)

    def state():
        return page.evaluate("JSON.parse(localStorage.getItem('zocko.family.v1'))")

    def store():
        page.locator('[data-action="page:6"]').first.click()
        page.locator('.zp-entry').click()
        choose("family")
        choose("family:gate")

    page.route("**/*", fake)
    page.goto(URL)
    store()
    pin()
    pin("123450")
    assert state() is None
    pin()
    pin()
    choose("family:change")
    pad("b")
    choose("family:edit:1")
    assert "123456" not in str(state())
    choose("family:limit:1:15")
    choose("family:list:1")
    cmd = page.locator('.zf-admin .zp-list button', has_text="Lichtspur").first.get_attribute("data-action")
    choose(cmd.removeprefix('premium:'))
    pad("b")
    assert state()["rules"]["1"]["allow"] == ["demo:lichtspur"]
    choose("family:enter:1")
    for key in ["b", "start", "select", "x", "y", "l", "r"]:
        pad(key)
    assert page.locator('#frame').is_hidden()
    assert page.locator('.zf-room .zp-list button').count() == 1
    assert "Lichtspur" in page.locator('.zf-room').inner_text()
    choose("family:play:0")
    page.locator("#console").wait_for()
    page.keyboard.press("F9")
    page.locator("#console .pausepanel").wait_for()
    assert not page.locator('#console [data-fn=cover],#console [data-fn=import],#console [data-fn=export],#console [data-fn=capture-shot]').count()
    page.wait_for_timeout(2250)
    assert state()["rules"]["1"]["spent"] < 1600
    choose("quit", True)
    choose("family:leave")
    pin("111111")
    page.locator('.zf-room', has_text="Falsche PIN").wait_for()
    assert state()["child"] == 1
    # Leave only one real second on today's clock. Reload must keep the lock.
    page.evaluate("""() => {
        const id='zocko.family.v1',cfg=JSON.parse(localStorage.getItem(id));
        cfg.rules[1].spent=899000;
        localStorage.setItem(id,JSON.stringify(cfg));
    }""")
    page.reload()
    page.locator(".zf-room").wait_for()
    pad("right")
    assert page.locator(".zf-room .sel").evaluate("b=>getComputedStyle(b).boxShadow!=='none'")
    choose("family:play:0")
    page.locator("#console .pausepanel", has_text="verbraucht").wait_for()
    for key in ["b", "l", "a"]:
        pad(key)
        assert page.locator("#console .pausepanel").is_visible()
    choose("save", True)
    page.locator("#console small", has_text="gespeichert").wait_for()
    choose("quit", True)
    page.locator(".zf-room", has_text="aufgebraucht").wait_for()
    assert not page.locator('.zf-room .zp-list button').count()
    assert state()["rules"]["1"]["spent"] == 900000
    owned = False
    page.reload()
    page.locator('html[data-menu-ready] .zf-room [data-action="premium:family:leave"]').wait_for(state="visible")
    choose("family:leave")
    pin()
    page.locator('#frame').wait_for()
    assert state()["child"] == 0
    store()
    pin()
    choose("family:reset")
    pad("b")
    assert state()["pin"]
    choose("family:reset")
    choose("family:clear:0")
    assert state() == dict(child=0, rules={}, pin=None)
    assert not errors and not unexpected, (errors, unexpected)
    print("OK · Family PIN, allowlist, Home, pause, quota, save at expiry, reload and offline exit")
    page.close()


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.environ.get("ZOCKO_CHROMIUM"))
        exercise(browser)
        browser.close()
