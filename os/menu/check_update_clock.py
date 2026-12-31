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
        refresh:()=>osSessions.refresh(),action:osAction,boot:osBoot};""")
    page = browser.new_page(viewport=dict(width=1280, height=720))
    page.add_init_script("localStorage.setItem('zocko.osPadReady','true')")
    errors, calls, sessions = [], [], []
    page.on("pageerror", lambda e: errors.append(str(e)))
    update = dict(current="0.12.36", slot="A", version="0.13.0", previous="0.12.35", previousSlot="B",
                  source="online", auto=True, beta=True, busy=False, ready=False, message="Update verfügbar.")
    target = update["version"]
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
            elif action == "ota-healthy":
                reply.update(updateResumed=True)
            elif action in ("ota-boost-stage", "ota-boost-usb-stage"):
                # The online copy is still running at the first response.
                # A fast USB copy can already be verified at this point.
                busy = action == "ota-boost-stage"
                update.update(version="", source="", prepared="" if busy else target,
                              busy=busy, installing=busy, message="Download 45 %" if busy else "USB geprüft.")
                reply.update(update)
            elif action == "ota-boost-cancel":
                update.update(prepared="", message="Vorbereitung aufgehoben.")
                reply.update(update)
            elif action == "oc-status":
                reply.update(clock)
            elif action == "sessions":
                reply.update(sessions=sessions)
            elif action in ("oc-return", "ota-boost-apply"):
                reply.update(reboot=True)
        elif req.url.endswith(("/premium", "/steam-library")):
            reply.update(ok=False, active=False)
        route.fulfill(json=reply)

    page.route("**/*", serve)
    def enter_menu():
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

    enter_menu()
    popup = page.locator("#popup")

    def button(name):
        return popup.locator(f'[data-action="{name}"]')

    def open_update():
        page.locator('main [data-action="os:ota-status"]').first.click()

    open_update()
    button("os:ota-ask").wait_for()
    assert button("os:ota-rollback-ask").count() and not button(RETURN).count()
    button("dismiss").click()
    clock.update(active=True)
    for source in ("online", "usb"):
        # Both a temporary clock and an unverified boost need the manual fallback.
        clock.update(verified=source == "online", continuous=source == "usb")
        update.update(source=source)
        open_update()
        button(RETURN).wait_for()
        assert popup.locator(".sel").get_attribute("data-action") == "dismiss"
        assert "Einstellung bleibt erhalten" in popup.inner_text()
        assert "Version "+update["version"] in popup.inner_text()
        assert "Mit Werkstakt neu starten" in button(RETURN).inner_text()
        assert button("os:ota-check").count() and button("os:ota-usb-help").count()
        assert not any(button(cmd).count() for cmd in ("os:ota-ask", "os:ota-usb-ask", "os:ota-rollback-ask"))
        assert not popup.locator('[data-action^="os:ota-boost-"]').count()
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

    def playing(active):
        sessions[:] = [game] if active else []
        page.evaluate("updateTest.refresh()")

    def writes():
        return [c for c in calls if c["action"] not in
                ("oc-status", "ota-status", "ota-healthy", "ota-usb-status", "ota-poll")]

    def stale(*actions):
        page.evaluate("actions=>actions.forEach(cmd=>updateTest.action(cmd))", actions)

    clock.update(active=True, enabled=True, verified=True, continuous=True)
    enter_menu()
    expected = []
    calls.clear()
    badge = page.locator("#os-update")
    for source in ("online", "usb"):
        usb = source == "usb"
        prefix = "ota-boost-usb-" if usb else "ota-boost-"
        ask, stage = prefix+"ask", prefix+"stage"
        update.update(source=source, version=target, message="Update verfügbar.")
        playing(True)
        open_update()
        popup.get_by_text("Beende zuerst das laufende Spiel.", exact=False).wait_for()
        assert not button("os:"+ask).count() and not button(RETURN).count()
        button("dismiss").click()
        playing(False)
        open_update()
        button("os:"+ask).wait_for()
        assert popup.locator(".sel").get_attribute("data-action") == "dismiss"
        assert target in button("os:"+ask).inner_text()
        assert button(RETURN).count() and not button("os:ota-rollback-ask").count()
        assert not button("os:ota-ask").count() and not button("os:ota-usb-ask").count()
        stale(stage, "ota-boost-apply", "ota-boost-cancel")
        button("os:"+ask).click()
        assert popup.locator(".sel").get_attribute("data-action") == "os:ota-status"
        assert ("USB-Stick" if usb else "im Hintergrund") in popup.inner_text()
        # A session starting after confirmation opened must block submission.
        playing(True)
        button("os:"+stage).click()
        assert button("os:"+stage).is_visible() and writes() == expected
        playing(False)
        button("os:"+stage).click()
        if not usb:
            page.locator('#os-update[data-phase="busy"]').wait_for()
            assert "45 %" in badge.inner_text()
            update.update(busy=False, installing=False, prepared=target, message="Download geprüft.")
        page.locator('#os-update[data-phase="ready"]').wait_for()
        assert target in badge.get_attribute("aria-label") and not popup.is_visible()
        stale(stage, "ota-boost-restart", "ota-boost-apply")
        expected.append(dict(action=stage, confirm="yes", version=target))
        assert writes() == expected, calls
        playing(True)
        badge.click()
        button("os:ota-boost-cancel").wait_for()
        assert not button("os:ota-boost-restart").count()
        assert "Beende zuerst" in popup.inner_text()
        if not usb:
            # Cancelling the preparation is safe even while a game runs.
            button("os:ota-boost-cancel").click()
            popup.get_by_text("Vorbereitung aufgehoben.", exact=False).wait_for()
            assert not badge.is_visible()
            expected.append(dict(action="ota-boost-cancel", confirm="yes", version=target))
            button("dismiss").click()
            stale("ota-boost-apply", "ota-boost-cancel")
            assert writes() == expected
            continue
        button("dismiss").click()
        playing(False)
        open_update()
        button("os:ota-boost-restart").wait_for()
        assert popup.locator(".sel").get_attribute("data-action") == "dismiss"
        stale("ota-boost-apply")
        button("os:ota-boost-restart").click()
        assert popup.locator(".sel").get_attribute("data-action") == "dismiss"
        assert "Werkstakt" in popup.inner_text() and "Signatur" in popup.inner_text()
        playing(True)
        button("os:ota-boost-apply").click()
        assert button("os:ota-boost-apply").is_visible() and writes() == expected
        playing(False)
        page.evaluate("window.padKey('right');window.padKeyUp('right')")
        assert popup.locator(".sel").get_attribute("data-action") == "os:ota-boost-apply"
        page.evaluate("window.padKey('a');window.padKeyUp('a')")
        popup.get_by_text("setzt das Update fort", exact=False).wait_for()
        stale("ota-boost-apply", "ota-boost-cancel")
        expected.append(dict(action="ota-boost-apply", confirm="yes", version=target))
        assert writes() == expected, calls

    # At maintenance boot, follow the server's status without starting another
    # download or attempting to reboot from the browser.
    clock.update(active=False, verified=False)
    update.update(prepared="", busy=True, installing=True, message="Werkstakt · Signatur wird erneut geprüft …")
    enter_menu()
    page.evaluate("updateTest.boot()")
    popup.get_by_text("Signatur wird erneut geprüft", exact=False).wait_for()
    assert not popup.locator('[data-action^="os:ota-"]').count()
    update.update(busy=False, installing=False, message="Update-Signatur ungültig.")
    popup.get_by_text("Update-Signatur ungültig.", exact=False).wait_for()
    assert not button("os:ota-test").count() and not button(RETURN).count()
    assert writes() == expected, calls
    assert not errors, errors
    page.close()


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.environ.get("ZOCKO_CHROMIUM"))
        check(browser)
        browser.close()
        print("OK · Softwareupdate · Werkstakt, Boost, USB, Abbruch und Wartungsstart")
