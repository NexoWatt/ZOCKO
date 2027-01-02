"""Use Chromium, real retro frame timings and synthetic Linux counters. No external traffic."""
from pathlib import Path
import json
import os
from unittest.mock import patch

from playwright.sync_api import sync_playwright
from check_premium import pad_to
from check_system import PAGE, URL
import premium_monitor as monitor

PACK = json.loads((Path(__file__).resolve().parents[2] / "commerce/demo-pack.json").read_text())


def check(browser):
    page = browser.new_page(viewport=dict(width=960, height=540))
    page.set_default_timeout(10000)
    page.add_init_script("localStorage.setItem('zocko.osPadReady','true')")
    errors, calls, probes = [], [], []
    page.on("pageerror", lambda e: errors.append(str(e)))
    owned = False

    def serve(route):
        url = route.request.url
        if url == URL:
            return route.fulfill(content_type="text/html", body=PAGE)
        if url == URL+"api/apps":
            return route.fulfill(json=dict(platform="linux", apps=[], games=[],
                                           hardware=dict(model="Gaming-PC", arch="x86_64")))
        if url == URL+"api/premium":
            return route.fulfill(json=dict(ok=True, active=owned, enabled=True, pack=PACK))
        if url == URL+"api/premium-monitor":
            assert owned
            data = route.request.post_data_json
            calls.append(data["action"])
            # No real worker thread or hardware access in this test.
            with patch.object(monitor.os, "getuid", return_value=1000), \
                    patch.object(monitor.os, "geteuid", return_value=1000), \
                    patch.object(monitor, "_sample", return_value=reading), \
                    patch.object(monitor.threading, "Thread"):
                result = monitor.handle(data)
            assert result["ok"], result
            if data["action"] == "monitor-start":
                monitor._runs[-1].points.append(reading.copy())
            return route.fulfill(json=result)
        if url == URL+"api/os":
            data = route.request.post_data_json
            if data.get("action") in ("net-test", "net-result"):
                probes.append(data)
                return route.fulfill(json=dict(ok=True, message="HTTPS-Median 32 ms", busy=False))
        if url.startswith(URL+"api/"):
            return route.fulfill(json=dict(ok=True, ready=True, sessions=[]))
        return route.abort()

    def pad(key):
        page.evaluate("k=>{window.padKey(k);window.padKeyUp(k)}", key)

    def choose(key, pause=False):
        scope, sel = ("#console .pausepanel", ".chosen") if pause else ("#popup", ".sel")
        selector = '[data-fn="'+key+'"]' if pause else '[data-action="premium:'+key+'"]'
        button = page.locator(scope+" "+selector)
        if scope == "#popup":
            pad_to(button)
            return pad("a")
        button.wait_for()
        step = button.evaluate("""(b,args)=>{
          const all=[...document.querySelectorAll(args[0]+' button')];
          return all.indexOf(b)-all.findIndex(e=>e.matches(args[1]))
        }""", [scope, sel])
        for _ in range(abs(step)):
            pad("right" if step > 0 else "left")
        assert button.evaluate("(b,q)=>b.matches(q)", sel), key
        pad("a")

    def enter():
        page.locator('[data-action="page:6"]').first.click()
        page.locator('.zp-entry').click()
        choose("monitor")

    def option(key):
        choose("monitor:"+key)

    def fits():
        assert page.locator("#popup .zp-performance").evaluate("d=>d.scrollWidth<=d.clientWidth+1")

    reading = dict(cpu=37, temp=63, ram=16384, capacity=32768, route=True, devices=[
        dict(name="AMD 1", load=88, temp=70, watts=186.5, vram=8192, capacity=16384),
        dict(name="Intel 0", load=7, temp=None, watts=None, vram=None, capacity=None)])
    page.route("**/*", serve)
    page.goto(URL)
    enter()
    assert "Vorschau" in page.locator("#modal-title").inner_text() and not calls
    assert page.locator(".zp-performance button").count() == 1
    owned = True
    page.reload()
    page.locator('.zp-badge').wait_for()
    enter()
    assert not calls and not probes
    option("live")
    page.locator(".pm-live", has_text="88 %").wait_for()
    assert "16,0 / 32,0 GiB" in page.locator(".pm-live").inner_text()
    fits()
    pad("b")
    option("net")
    pad("b")
    assert not probes
    option("net")
    option("net-start")
    page.locator(".zp-performance", has_text="HTTPS-Median 32 ms").wait_for()
    assert probes == [dict(action="net-test", confirm="yes")]
    pad("b")
    option("plan")
    option("start:180")
    option("report")
    page.locator(".pm-results", has_text="88,0").wait_for()
    first = monitor._runs[0]
    option("stop:"+first.id)
    reading.update(cpu=51)
    option("plan")
    option("start:600")
    option("report")
    page.locator(".pm-results", has_text="+14,0").wait_for()
    fits()
    option("gpu:1")
    page.locator(".pm-results", has_text="Intel 0").wait_for()
    assert "AMD 1" not in page.locator(".pm-results").inner_text()
    option("gpu:0")
    page.locator(".pm-results", has_text="AMD 1").wait_for()
    second = monitor._runs[1]
    option("stop:"+second.id)
    option("ask:"+first.id)
    pad("b")
    option("ask:"+first.id)
    assert len(monitor._runs) == 2
    option("clear:"+first.id)
    page.locator(".pm-results", has_text="51,0").wait_for()
    assert monitor._runs == [second]
    pad("b")
    option("hud")
    option("mode:2")
    pad("b")
    pad("b")
    page.locator(".zp-landing").wait_for()
    pad("b")
    page.evaluate("""() => Retro.start({id:'demo:kurvenwind',port:'kurvenwind',
                     name:'Kurvenwind'},null,()=>{})""")
    page.locator("#console .pm-hud", has_text="AMD 1").wait_for()
    text = page.locator("#console .pm-hud").inner_text()
    assert "FPS" in text and "P95" in text and "CPU 51 %" in text
    pad("l")
    assert not page.locator("#console .pm-hud").is_visible()
    choose("perf-hud", True)
    assert "Aus" in page.locator('[data-fn="perf-hud"]').inner_text()
    pad("b")
    assert not page.locator("#console .pm-hud").is_visible()
    pad("l")
    choose("quit", True)
    assert not page.locator(".pm-hud").count()
    assert not errors, errors
    page.close()
    print("OK · Monitor consent, hardware view, network confirmation, background A/B, delete and retro HUD")


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.environ.get("ZOCKO_CHROMIUM"))
        check(browser)
        browser.close()
