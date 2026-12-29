"""Offline PlayStation pairing through the staged ZOCKO OS launcher."""
import os
from playwright.sync_api import sync_playwright, expect
from check_system import PAGE, URL  # install.frontend with the packaged JS and CSS


def exercise(browser):
    page = browser.new_page(viewport=dict(width=1280, height=720))
    page.set_default_timeout(6000)
    errors, requests = [], []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.add_init_script("localStorage.setItem('zocko.osPadReady','true')")
    device = {"name": "PS5-Test", "host": "192.168.10.15"}

    def network(route):
        req = route.request
        if req.url == URL:
            return route.fulfill(content_type="text/html", body=PAGE)
        if req.url == URL+"api/apps":
            app = dict(id="chiaki", name="PlayStation", available=True, native=True)
            return route.fulfill(json=dict(platform="linux", apps=[app], games=[],
                                           hardware=dict(model="Raspberry Pi 5", arch="arm64")))
        if req.url == URL+"api/os":
            body = req.post_data_json
            action = body["action"]
            if action.startswith("remote-"):
                requests.append(body)
            if action == "remote-status":
                return route.fulfill(json=dict(ok=True, devices=[], profile={}))
            if action == "remote-ps-discover":
                return route.fulfill(json=dict(ok=True, devices=[device]))
            if action == "remote-ps-pair":
                if body["pin"] == "01234567":
                    return route.fulfill(json=dict(ok=False, error="PIN abgelaufen. Bitte erneut versuchen."))
                return route.fulfill(json=dict(ok=True, **device))
        if req.url.startswith(URL+"api/"):
            return route.fulfill(json=dict(ok=True, ready=True, players=[], sessions=[], items=[]))
        return route.abort()

    def pad(*keys):
        assert all(k in ("a", "b", "up", "down", "left", "right") for k in keys)
        return page.evaluate("""keys=>keys.map(k=>{
          window.padKey(k); window.padKeyUp(k);
          return document.querySelector('#popup:not([hidden]) button.sel,#frame:not([inert]) button.sel')?.dataset.action;
        })""", keys)

    def selected(action):
        expect(page.locator('#popup button.sel')).to_have_attribute('data-action', 'room:'+action)

    def enter(field, value):
        """Walk the real grid by direction. Never focus or click a DOM node."""
        selected("ps-edit:"+field)
        pad("a")
        selected("ps-key:49")
        columns = 5 if field == "pin" else 10
        keys = page.locator(".ps-pad .room-keys button")
        row = col = 0

        def bottom():
            # Walk down the first column to the row with Accept and Shift.
            rows = (keys.count()+columns-1)//columns
            pad(*(["left"]*col + ["down"]*(rows-row)))
            selected("ps-accept")

        for char in value:
            labels = keys.all_text_contents()
            if char not in labels:
                assert char.swapcase() in labels, char
                bottom()
                pad("right", "a")
                row = col = 0
                labels = keys.all_text_contents()
            y, x = divmod(labels.index(char), columns)
            # The final row is shorter. Move up before moving right.
            pad(*(["up"]*max(0, row-y) + ["right" if x>col else "left"]*abs(x-col) +
                  ["down"]*max(0, y-row)))
            selected("ps-key:"+str(ord(char)))
            pad("a")
            row, col = y, x
        bottom()
        pad("a")
        expect(page.locator("#room-"+field)).to_have_value(value)

    def start():
        pad("a")
        selected("register")
        pad("a")
        selected("ps-edit:online")
        expect(page.locator("#popup input")).to_have_count(2)
        expect(page.locator("#room-pin")).to_have_attribute("type", "password")
        assert "chiaki" not in page.locator("#popup").inner_text().lower()

    def submit(name, account, pin, success=True):
        selected("ps-submit")
        assert pin not in page.locator("#popup").inner_text()
        pad("a")
        selected("start" if success else "ps-edit:pin")
        assert requests[-1] == dict(action="remote-ps-pair", generation="PS5", host=device["host"],
                                    online_id=name, account_id=account, pin=pin)
        stored = page.evaluate("JSON.stringify([localStorage,sessionStorage])")
        assert not any(v and v in stored for v in (name, account, pin))

    page.route("**/*", network)
    page.goto(URL)
    page.locator('#tabs .active[data-action="page:0"]').wait_for()
    page.evaluate("document.fonts.ready")
    # Reach Remote from the launcher's initial selection with only the D-pad.
    pad("up", "up", "up", *(["left"]*8))
    for _ in range(12):
        if pad("right")[-1] == "page:5":
            break
    else:
        raise AssertionError("Remote tab unreachable")
    assert pad("a")[-1] == "remote:start:chiaki"

    start()
    pad("a", "a", "b")
    selected("ps-edit:online")
    expect(page.locator("#room-online")).to_have_value("")
    enter("online", "Zocko_1")
    enter("pin", "01234567")
    submit("Zocko_1", "", "01234567", success=False)
    expect(page.locator(".ps-error")).to_contain_text("PIN abgelaufen")
    expect(page.locator("#room-pin")).to_have_value("")
    expect(page.locator("#room-online")).to_have_value("Zocko_1")
    enter("pin", "01896743")
    submit("Zocko_1", "", "01896743")

    # Manual account ID on UHD. Include symbols and mixed case.
    pad("b")
    page.set_viewport_size(dict(width=3840, height=2160))
    start()
    pad("down", "down", "right")
    selected("ps-mode")
    pad("a")
    enter("account", "+/ABcdEFgH8=")
    enter("pin", "98765432")
    submit("", "+/ABcdEFgH8=", "98765432")

    # Chromium hardware-key events. Include launcher shortcuts and backspace.
    pad("b")
    page.set_viewport_size(dict(width=1280, height=720))
    start()
    page.keyboard.press("Enter")
    expect(page.locator("#room-online")).to_be_focused()
    page.keyboard.type("abx_7q")
    page.keyboard.press("Backspace")
    page.keyboard.press("Enter")
    selected("ps-edit:pin")
    page.keyboard.press("Enter")
    expect(page.locator("#room-pin")).to_be_focused()
    page.keyboard.type("00452673")
    page.keyboard.press("Enter")
    selected("ps-submit")
    page.keyboard.press("Enter")
    selected("start")
    assert requests[-1] == dict(action="remote-ps-pair", generation="PS5", host=device["host"],
                                online_id="abx_7", account_id="", pin="00452673")
    assert [r["action"] for r in requests] == (
        ["remote-status", "remote-ps-discover", "remote-ps-pair", "remote-ps-pair"] +
        ["remote-status", "remote-ps-discover", "remote-ps-pair"]*2)
    assert not errors, errors
    print("OK · PS5 with D-pad only, retry, manual account ID, 720p, UHD and keyboard")
    page.close()


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("ZOCKO_CHROMIUM"))
        exercise(browser)
        browser.close()
