"""Earn achievements with a real Bogenbucht shot in the generated offline kiosk."""
from datetime import datetime, timedelta, timezone
import os

from playwright.sync_api import sync_playwright
from check_premium import PACK
from check_system import PAGE, URL


def check(browser):
    page = browser.new_page(viewport=dict(width=960, height=540))
    page.set_default_timeout(7000)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.add_init_script("localStorage.setItem('zocko.osPadReady','true')")
    start = datetime(2026, 12, 1, tzinfo=timezone.utc)
    page.clock.install(time=start)
    page.clock.pause_at(start + timedelta(seconds=1))
    owned = True

    def serve(route):
        url = route.request.url
        if url == URL:
            return route.fulfill(content_type="text/html", body=PAGE)
        if url == URL+"api/apps":
            return route.fulfill(json=dict(platform="linux", apps=[], games=[],
                                           hardware=dict(model="Gaming PC", arch="x86_64")))
        if url == URL+"api/premium":
            assert route.request.post_data_json == dict(action="premium-status")
            return route.fulfill(json=dict(ok=True, active=owned, enabled=True, pack=PACK))
        if url.startswith(URL+"api/"):
            return route.fulfill(json=dict(ok=True, ready=True, sessions=[]))
        return route.abort()

    def pad(key):
        page.evaluate("k=>{window.padKey(k);window.padKeyUp(k)}", key)

    def select(cmd):
        b = page.locator('#popup [data-action="premium:awards'+cmd+'"]')
        delta = b.evaluate("""b=>{
            const all=[...document.querySelectorAll('#popup button')];
            return all.indexOf(b)-all.findIndex(e=>e.classList.contains('sel'));
        }""")
        for _ in range(abs(delta)):
            pad("right" if delta > 0 else "left")
        assert b.evaluate("b=>b.classList.contains('sel')")
        pad("a")

    def click(selector):
        page.locator(selector).first.evaluate("b=>b.click()")

    def awards():
        click('[data-action="page:6"]')
        click('.zp-entry')
        select('')
        assert page.locator('.za-goal').count() == 4

    def play(title):
        pad("b")
        page.locator(".zp-landing").wait_for()
        pad("b")
        click('[data-action="page:1"]')
        click('main [data-item="demo:'+title+'"]')
        page.locator('#console>canvas').wait_for()

    def leave():
        for key in ["l", "left", "a"]:
            pad(key)
        page.locator("#console").wait_for(state="hidden")

    def state():
        return page.evaluate("JSON.parse(localStorage.getItem('zocko.achievements'))")

    def ace():
        # The first green aims at the cup. Charge to 100 %, then hit the ball.
        page.evaluate("window.padKey('up')")
        page.clock.run_for(750)
        page.evaluate("window.padKeyUp('up')")
        pad("a")
        page.clock.run_for(1450)
        # Verify the yellow ASS! lettering on the result panel, including
        # when tracking is off and the achievement badge must not exist.
        assert page.locator('#console>canvas').evaluate("""c=>{
            const p=c.getContext('2d').getImageData(166,74,52,14).data;
            let gold=0;
            for(let i=0;i<p.length;i+=4)if(p[i]===255&&p[i+1]===212&&p[i+2]===92)gold++;
            return gold>80;
        }""")

    page.route("**/*", serve)
    page.goto(URL)
    page.clock.run_for(1700)
    page.locator(".zp-badge").wait_for()
    awards()
    play("bogenbucht")
    ace()
    assert state() is None and not page.locator('.za-award').count()
    leave()
    awards()
    select(':on')
    assert state()['enabled'] and not state()['done']
    play("bogenbucht")
    assert state()['done'] == ['first']
    ace()
    assert '175 XP' in page.locator('.za-award').inner_text()
    earned = state()
    assert earned['done'] == ['first', 'putt', 'ace']
    pad("start")
    page.clock.run_for(100)
    ace()
    assert state() == earned
    leave()
    awards()
    score = page.locator('.za-score').inner_text()
    assert 'Level 2 / 5' in score and '200 / 1.000 XP' in score
    select(':1')
    assert 'Eingelocht' in page.locator('.za-goal.earned').inner_text()
    select(':2')
    assert 'Hole-in-one' in page.locator('.za-goal.earned').inner_text()
    select(':1')
    select(':off')
    play("kurvenwind")
    leave()
    assert state() == {**earned, "enabled": False}
    awards()
    select(':on')
    owned = False
    play("kurvenwind")
    leave()
    assert state() == earned
    awards()
    assert not page.locator('[data-action="premium:awards:on"]').count()
    select(':erase')
    pad("b")
    assert state() == earned
    select(':erase')
    select(':clear')
    assert state() is None and not errors, errors
    page.close()
    print("OK · Bogenbucht hole-in-one, consent, XP, no double credit, paused tracking and receipt loss")


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.environ.get("ZOCKO_CHROMIUM"))
        check(browser)
        browser.close()
