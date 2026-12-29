"""Use the unconfigured local Premium service with a synthetic test code."""
from contextlib import ExitStack
import hashlib
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from playwright.sync_api import sync_playwright
from check_system import PAGE, URL
import premium_service as service


def check(browser):
    # Synthetic fixture for this isolated process only. Keep the leading zero
    # to verify the keypad and local transport preserve the full string.
    fixture = "012345678901234567890123"
    digest = hashlib.sha256(("zocko-sandbox-v1/" + fixture).encode("ascii")).hexdigest()
    requests, errors = [], []

    def serve(route):
        req = route.request
        if req.url == URL:
            return route.fulfill(content_type="text/html", body=PAGE)
        if req.url == URL+"api/apps":
            return route.fulfill(json=dict(platform="linux", apps=[], games=[],
                                           hardware=dict(model="Gaming PC", arch="x86_64")))
        if req.url == URL+"api/premium":
            data = req.post_data_json
            op = data["action"]
            requests.append(op)
            assert op in ("premium-status", "premium-developer", "premium-stop-test")
            if op == "premium-developer":
                assert data == dict(action=op, code=fixture)
            else:
                assert data == dict(action=op)
            result = service.handle(data)
            assert result["ok"] and not result["enabled"] and not result["pending"]
            assert not {"receipt", "qr", "device", "code"}.intersection(result)
            assert fixture not in str(result)
            return route.fulfill(json=result)
        assert fixture not in req.url and fixture not in (req.post_data or "")
        if req.url.startswith(URL+"api/"):
            return route.fulfill(json=dict(ok=True, ready=True, sessions=[]))
        return route.abort()

    def pad(key):
        page.evaluate("k=>{padKey(k);padKeyUp(k)}", key)

    def button(key):
        return page.locator('#popup [data-action="premium:'+key+'"]').first

    def choose(key):
        target = button(key)
        target.wait_for()
        assert target.evaluate("""b=>{
          const all=[...document.querySelectorAll('#popup button')];
          const start=all.findIndex(el=>el.matches('.sel'));
          const delta=all.indexOf(b)-start, key=delta>0?'right':'left';
          for(let i=0;i<Math.abs(delta);i++){padKey(key);padKeyUp(key)}
          const r=b.getBoundingClientRect();
          return start>=0&&b.matches('.sel')&&r.top>=-1&&r.bottom<=innerHeight+1;
        }"""), key
        pad("a")

    def storage_clean():
        assert fixture not in page.evaluate("JSON.stringify([localStorage,sessionStorage])")
        assert fixture not in page.locator("#popup").inner_text()

    def check_controls(active):
        page.locator(".zp-landing").wait_for()
        title = page.locator("#popup h2").inner_text()
        assert ("Premium · Entwicklertest" if active else "Premium · Vorschau") in title
        assert button("stop-test").count() == int(active)
        assert button("developer").count() == int(not active)
        assert not any(button(k).count() for k in ("backup", "checkout", "import"))
        choose("style")
        assert button("use:0").count() == int(active)
        pad("b")
        choose("share")
        for key in ("host", "arena"):
            assert button("share:"+key).count() == int(active)
        for key in ("join", "internet"):
            assert button("share:"+key).count() == 1
        if active:
            choose("share:arena")
            button("share:create").wait_for()
            pad("b")
        pad("b")
        page.locator(".zp-landing").wait_for()
        storage_clean()

    with ExitStack() as stack:
        home = Path(stack.enter_context(TemporaryDirectory()))
        stack.enter_context(patch.multiple(service, USER=os.geteuid(), HOME=home,
                                          CONFIG=home/"absent.json", DEV_CHECK=digest, _developer=False))
        transport = stack.enter_context(patch.object(service.http.client, "HTTPSConnection"))
        page = browser.new_page(viewport=dict(width=960, height=540))
        stack.callback(page.close)
        page.set_default_timeout(6000)
        page.add_init_script("localStorage.setItem('zocko.osPadReady','true')")
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.route("**/*", serve)
        page.goto(URL)
        page.locator('html[data-menu-ready] .play-hub').wait_for()
        page.locator('[data-action="page:6"]').first.click()
        page.locator(".store-release").first.wait_for()
        pad("up")
        pad("up")
        page.locator(".zp-entry.sel").wait_for()
        pad("a")
        check_controls(False)
        choose("developer")
        choose("dev:0")
        choose("dev:undo")
        assert page.locator(".zp-name").inner_text().startswith("0 / 24")
        for digit in fixture[:-1]:
            choose("dev:"+digit)
        choose("dev:accept")
        assert set(requests) == {"premium-status"}
        choose("dev:"+fixture[-1])
        masked = page.locator(".zp-name").inner_text()
        assert masked.startswith("24 / 24") and masked.count("•") == 24
        storage_clean()
        choose("dev:accept")
        check_controls(True)
        assert service.handle(dict(action="premium-status"))["developer"]
        choose("stop-test")
        check_controls(False)
        assert not service.handle(dict(action="premium-status"))["active"]
        assert [op for op in requests if op != "premium-status"] == ["premium-developer", "premium-stop-test"]
        transport.assert_not_called()
        assert not list(home.iterdir()) and not errors, errors
    print("OK · Unconfigured preview, 24-digit pad entry, local developer session, no receipt, guest-only after exit")


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.environ.get("ZOCKO_CHROMIUM"))
        check(browser)
        browser.close()
