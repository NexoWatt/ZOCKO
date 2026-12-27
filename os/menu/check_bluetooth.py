"""OS-only first boot and controller settings with simulated USB and BlueZ."""
import argparse
import os
from pathlib import Path
from playwright.sync_api import sync_playwright
import install

URL = "http://127.0.0.1:38764/" + "a" * 32 + "/"
PAD = "01:23:45:67:89:AB"
KEYS = "40:01:02:03:04:05"


def check(browser, source):
    page = browser.new_page(viewport=dict(width=960, height=540), has_touch=True)
    page.set_default_timeout(6000)
    calls, errors = [], []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    pad = dict(id=PAD, name="<img src=x> Controller", kind="pad", paired=False, connected=False)
    keyboard = dict(id=KEYS, name="Tastatur" + "W"*52, kind="keyboard", paired=False, connected=False)
    failed_scan = False
    state = dict(ok=True, available=True, powered=True, scanning=False, usbReady=False,
                 inputs=[dict(name="DualShock 4", kind="pad", bus="usb")], devices=[],
                 busy=False, message="", prompt=None)

    def serve(route):
        req = route.request
        if req.url == URL:
            return route.fulfill(content_type="text/html; charset=utf-8", body=source)
        if req.url == URL + "api/apps":
            return route.fulfill(json={"platform": "linux", "apps": [], "games": []})
        if req.url != URL + "api/os":
            return route.abort()
        payload = req.post_data_json
        action = payload["action"]
        if action.startswith("ota-"):
            return route.fulfill(json={"ok": True})
        calls.append(payload)
        if action == "bt-status":
            state["devices"].reverse()
        elif action == "bt-usb":
            state.update(usbReady=True, prompt=dict(token="usb", name="DualShock 4", code="", mode="usb"))
        elif action in ("bt-reject", "bt-accept"):
            assert payload["token"] == state["prompt"]["token"]
            if action == "bt-accept" and payload["token"] == "number":
                pad.update(paired=True, connected=True)
            state.update(prompt=None, usbReady=False, busy=False)
        elif action == "bt-enable":
            state.update(powered=True)
        elif action == "bt-scan":
            if failed_scan:
                return route.fulfill(json={"ok": False, "error": "Testfehler <img src=x>"})
            state.update(scanning=True, devices=[pad, keyboard])
        elif action == "bt-stop":
            state.update(scanning=False, usbReady=False, busy=False, prompt=None)
        elif action == "bt-pair":
            display = payload["id"] == KEYS
            state.update(scanning=False, busy=True, prompt=dict(name="<img src=x> Test",
                         token="display" if display else "number", code="012345",
                         mode="display" if display else "confirm"))
        elif action == "bt-forget":
            pad.update(paired=False, connected=False)
        elif action in ("bt-connect", "bt-disconnect"):
            pad.update(connected=action == "bt-connect")
        else:
            errors.append(str(payload))
        route.fulfill(json=state)

    page.route("**/*", serve)
    panel = page.locator("#bt-panel")
    page.goto(URL)
    def button(key):
        return page.locator('[data-action="os:bt:' + key + '"]')

    def system():
        page.locator('[data-action="page:3"]').first.tap()
        page.locator('[data-action="os:bt"]').tap()
        panel.wait_for()

    def gamepad(key):
        page.evaluate("k=>{padKey(k,'test');padKeyUp(k,'test')}", key)

    button("usb").wait_for()
    assert "DualShock 4" in panel.inner_text()
    assert button("done").evaluate("b=>b.classList.contains('sel')")
    assert calls and all(p["action"] == "bt-status" for p in calls)
    for width, height in ((320, 568), (390, 844), (640, 320), (854, 390),
                          (1280, 720), (1920, 1080), (960, 540)):
        page.set_viewport_size(dict(width=width, height=height))
        assert panel.evaluate("""p=>[p,p.querySelector('#bt-body')].every(
           el=>el.scrollWidth<=el.clientWidth+1)&&p.getBoundingClientRect().bottom<=innerHeight+1"""), width
        assert button("done").evaluate("b=>b.getBoundingClientRect().bottom<=innerHeight"), width
    gamepad("b")
    panel.wait_for(state="detached")
    page.wait_for_timeout(200)
    assert calls[-1] == {"action": "bt-stop"}
    page.reload()
    page.locator('[data-action="page:3"]').first.wait_for()
    assert not panel.count()
    assert page.evaluate("localStorage.getItem('zocko.osPadReady')") == "true"
    page.evaluate("localStorage.removeItem('zocko.osPadReady')")
    page.reload()
    button("done").click()
    panel.wait_for(state="detached")
    print("OK · erster Start, sieben Bildschirmgrößen, Überspringen per B und Maus, lokales Profil")

    system()
    button("usb").tap()
    button("reject").wait_for()
    assert button("reject").evaluate("b=>b.classList.contains('sel')")
    assert not any(c["action"] == "bt-accept" for c in calls)
    page.keyboard.press("ArrowRight")
    page.keyboard.press("Enter")
    button("scan").wait_for()
    assert {"action": "bt-accept", "token": "usb"} in calls
    button("scan").tap()
    device = button("device:" + PAD)
    device.focus()
    for width, height in ((320, 568), (640, 320), (960, 540)):
        page.set_viewport_size(dict(width=width, height=height))
        assert page.locator("#bt-body").evaluate("el=>el.scrollWidth<=el.clientWidth+1"), width
    state["inputs"].append(dict(name="Maus 2", kind="mouse", bus="usb"))
    page.get_by_text("Maus 2", exact=True).wait_for()
    assert device.evaluate("b=>b.classList.contains('sel')&&b===document.activeElement")
    assert not panel.locator("img").count()
    gamepad("a")
    button("pair").tap()
    page.get_by_text("012345", exact=True).wait_for()
    assert not panel.locator("img").count()
    button("accept").click()
    device.wait_for()
    assert "Verbunden" in device.inner_text()
    assert {"action": "bt-pair", "id": PAD} in calls
    assert {"action": "bt-accept", "token": "number"} in calls
    print("OK · USB-Bestätigung, Bluetooth-Suche, Fokus bei neuen Geräten, Vergleichscode mit führender Null")

    for action in ("disconnect", "connect"):
        device.click()
        button(action).click()
        device.wait_for()
        assert {"action": "bt-" + action, "id": PAD} in calls
    device.click()
    button("ask").tap()
    page.keyboard.press("Escape")
    assert not any(c["action"] == "bt-forget" for c in calls)
    button("ask").tap()
    button("forget").tap()
    device.wait_for()
    assert {"action": "bt-forget", "id": PAD} in calls
    button("device:" + KEYS).click()
    button("pair").tap()
    page.get_by_text("012345", exact=True).wait_for()
    assert not button("accept").count()
    assert "Enter" in panel.inner_text()
    gamepad("b")
    button("scan").wait_for()
    assert {"action": "bt-reject", "token": "display"} in calls
    page.keyboard.press("Escape")
    panel.wait_for(state="detached")
    state.update(powered=False)
    system()
    button("enable").click()
    button("scan").wait_for()
    failed_scan = True
    button("scan").click()
    error = panel.locator(".bt-error")
    error.wait_for()
    page.wait_for_timeout(2250)
    assert calls[-1] == {"action": "bt-status"}
    assert "Testfehler" in error.inner_text() and not panel.locator("img").count()
    button("done").tap()
    page.wait_for_timeout(200)
    count = len(calls)
    page.wait_for_timeout(1650)
    assert len(calls) == count and calls[-1] == {"action": "bt-stop"}
    assert not errors, errors
    print("OK · Trennen, Verbinden, Entfernen mit Bestätigung, Tastaturcode, Radio und Ende aller Abfragen")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("zocko", type=Path, nargs="?", default=Path(__file__).resolve().parents[2])
    parser.add_argument("--chromium", default=os.environ.get("ZOCKO_CHROMIUM"))
    args = parser.parse_args()
    source = install.frontend((args.zocko / "web/index.html").read_text(encoding="utf-8"))
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=args.chromium)
        check(browser, source)
        browser.close()
