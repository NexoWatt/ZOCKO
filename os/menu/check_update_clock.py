"""Exercise Softwareupdate in the shipping kiosk with a simulated Pi 5 host."""
import os
from pathlib import Path

from playwright.sync_api import sync_playwright

from install import frontend


ROOT = Path(__file__).resolve().parents[2]
URL = "http://127.0.0.1:38767/" + "u" * 32 + "/"
RETURN = "os:gameclock:return"


def check(browser):
    ui = frontend((ROOT / "web/index.html").read_text())
    ui = ui.replace("setTimeout(osBoot,3500);", """window.updateTest={
        ready:()=>host==='linux'&&osVideoDriver.pi(hub.profile()),
        refresh:()=>osSessions.refresh(),action:osAction};""")
    page = browser.new_page(viewport=dict(width=1280, height=720))
    page.add_init_script("localStorage.setItem('zocko.osPadReady','true')")
    errors, calls, sessions = [], [], []
    page.on("pageerror", lambda e: errors.append(str(e)))
    update = dict(current="0.12.34", slot="A", version="0.13.0", previous="0.12.33", previousSlot="B",
                  source="online", auto=True, beta=True, busy=False, ready=False, message="Update verfügbar.")
    clock = dict(supported=True, enabled=True, active=False, verified=False)

    def serve(route):
        req = route.request
        if req.url == URL:
            return route.fulfill(content_type="text/html", body=ui)
        if not req.url.startswith(URL+"api/"):
            return route.abort()
        reply = dict(ok=True, items=[], players=[], games=[], sessions=[], running=False)
        if req.url.endswith("/apps"):
            reply.update(platform="linux", hardware=dict(arch="arm64", model="Raspberry Pi 5"), apps=[], localTitles=[])
        elif req.url.endswith("/os"):
            payload = req.post_data_json
            action = payload["action"]
            if action.startswith(("ota-", "oc-")):
                calls.append(payload)
            if action == "ota-status":
                reply.update(update)
            elif action == "oc-status":
                reply.update(clock)
            elif action == "sessions":
                reply.update(sessions=sessions)
            elif action == "oc-return":
                reply.update(reboot=True)
        elif req.url.endswith(("/premium", "/steam-library")):
            reply.update(ok=False, active=False)
        route.fulfill(json=reply)

    page.route("**/*", serve)
    page.goto(URL)
    # Poll the actual boot hook without the string eval used by Playwright's
    # wait_for_function. Keep the shipping kiosk content policy in force.
    page.evaluate("""async () => {
        const deadline = performance.now() + 30000;
        while (!window.updateTest?.ready()) {
            if (performance.now() > deadline) throw Error('Pi update host did not become ready');
            await new Promise(resolve => setTimeout(resolve, 50));
        }
    }""")
    page.locator('[data-action="page:3"]').first.click()
    popup = page.locator("#popup")

    def button(name):
        return popup.locator(f'[data-action="{name}"]')

    def open_update():
        page.locator('main [data-action="os:ota-status"]').first.click()

    open_update()
    button("os:ota-ask").wait_for()
    assert button("os:ota-rollback-ask").count() and not button(RETURN).count()
    button("dismiss").click()
    clock.update(active=True, verified=True)
    for source in ("online", "usb"):
        update.update(source=source)
        open_update()
        button(RETURN).wait_for()
        assert popup.locator(".sel").get_attribute("data-action") == "dismiss"
        assert "Einstellung bleibt erhalten" in popup.inner_text()
        assert "Version "+update["version"] in popup.inner_text()
        assert "Mit Werkstakt neu starten" in button(RETURN).inner_text()
        assert button("os:ota-check").count() and button("os:ota-usb-help").count()
        assert not any(button(cmd).count() for cmd in ("os:ota-ask", "os:ota-usb-ask", "os:ota-rollback-ask"))
        button("dismiss").click()
        page.evaluate("updateTest.action('gameclock:return')")
    game = dict(id="b"*32, kind="local", game="rom:"+"a"*32, name="Spiel")
    sessions.append(game)
    page.evaluate("updateTest.refresh()")
    open_update()
    popup.get_by_text("Beende zuerst das laufende Spiel.", exact=False).wait_for()
    assert not button(RETURN).count()
    button("dismiss").click()
    sessions.clear()
    page.evaluate("updateTest.refresh()")
    open_update()
    button(RETURN).wait_for()
    # Even a session that starts after the dialog opened must not be interrupted.
    sessions.append(game)
    page.evaluate("updateTest.refresh()")
    button(RETURN).click()
    assert button(RETURN).is_visible()
    sessions.clear()
    page.evaluate("updateTest.refresh()")
    assert all(c["action"] in ("oc-status", "ota-status") for c in calls), calls
    page.evaluate("window.padKey('b');window.padKeyUp('b')")
    open_update()
    button(RETURN).wait_for()
    page.evaluate("window.padKey('right');window.padKeyUp('right')")
    assert popup.locator(".sel").get_attribute("data-action") == RETURN
    page.evaluate("window.padKey('a');window.padKeyUp('a')")
    popup.get_by_text("Zurück zum Werkstakt", exact=True).wait_for()
    page.evaluate("updateTest.action('gameclock:return')")
    assert [c for c in calls if c["action"] not in ("oc-status", "ota-status")] == [
        {"action":"oc-return", "confirm":"yes"}], calls
    assert not errors, errors
    page.close()


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.environ.get("ZOCKO_CHROMIUM"))
        check(browser)
        browser.close()
        print("OK · Softwareupdate · manueller Neustart mit Werkstakt")
