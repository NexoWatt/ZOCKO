"""Exercise the actual ZOCKO UI using simulated mounts, authorizations and signed-package records."""
import os
from pathlib import Path
from playwright.sync_api import sync_playwright, expect
import install

BASE = "http://127.0.0.1:38777/" + "p" * 32 + "/"
PAGE = install.frontend((Path(__file__).resolve().parents[2] / "web/index.html").read_text())


def test(browser, arch, model):
    page = browser.new_page(viewport={"width": 1280, "height": 720}, has_touch=True)
    page.add_init_script("localStorage.setItem('zocko.osPadReady','true')")
    page.set_default_timeout(15000)
    popup = page.locator("#popup")
    active = False
    measurements, measurement_actions = dict(measurements=False), []
    errors, changes, blocked = [], [], []
    page.on("pageerror", lambda exc: errors.append(exc.stack))

    machine = "aarch64" if arch == "arm64" else arch

    def sample(slug, title, **fields):
        entry = dict(id="zg-" + slug, name=title, version="1.0.0", source="ZOCKO", usbGame=True,
                     channel="release", sourceMode="package", installed=False, installedVersion="",
                     packageName=f"{slug}-1.0.0-{machine}.zgame", entitled=True, freeGame=True, mb=90,
                     packageToken="a" * 64, packageAvailable=True, available=True, removable=False,
                     installSpace=True, updateAvailable=False, detail="Natives Spiel")
        entry.update(fields)
        return entry

    race = sample("falken", "Falkenflug")
    endless = sample("weglos", "Grenzenlos", installed=True, installedVersion="0.5.0", removable=True,
                     updateAvailable=True, version="1.2.0", packageToken="b" * 64)
    early = sample("frueh", "Nebelweg", channel="dev", developerRequired=True, entitled=False, available=False)
    paid = sample("reise", "Ausrücken", premiumRequired=True, freeGame=False, entitled=False, available=False)
    no_space = sample("platz", "Bucht", available=False, installSpace=False, mb=9999)
    hostile = sample("bad", '<img src="https://invalid.example/x" onerror="alert(1)">')
    games = [race]
    status = dict(ok=True, games=games, current="", progress=0, free=1024, busy=False,
                  message="", usbErrors=[])

    def serve(route):
        nonlocal active
        req = route.request
        if req.url == BASE:
            return route.fulfill(content_type="text/html", body=PAGE)
        if not req.url.startswith(BASE + "api/"):
            if req.url.startswith("https://invalid.example"):
                blocked.append(req.url)
            return route.abort()
        if req.url.endswith("/apps"):
            local = [dict(g, id="native:"+g["id"]) for g in games if g["installed"]]
            return route.fulfill(json=dict(platform="linux", hardware=dict(arch=arch, model=model),
                                           apps=[], games=[], localTitles=local))
        if req.url.endswith(("/steam-library", "/premium")):
            return route.fulfill(json={"ok": False, "active": False})
        if req.url.endswith("/os"):
            body = req.post_data_json
            action = body["action"]
            if action.startswith("rom-usb-"):
                if action == "rom-usb-open":
                    active = True
                if action == "rom-usb-eject":
                    active = False
                    measurements.clear()
                    measurements["measurements"] = False
                if action.startswith("rom-usb-measure-"):
                    measurement_actions.append(body)
                    if action == "rom-usb-measure-on":
                        measurements.update(measurements=True, report=dict(copied=2, existing=3, failed=0))
                    elif action == "rom-usb-measure-sync":
                        measurements.update(report=dict(copied=0, existing=5, skipped=1, failed=1, limited=True,
                                                        error='<img src="https://invalid.example/stick">'))
                    elif action == "rom-usb-measure-off":
                        measurements["measurements"] = False
                return route.fulfill(json=dict(ok=True, active=active, **measurements,
                                                storage=dict(total=8 << 30, free=3 << 30)))
            if action == "native-status":
                return route.fulfill(json=status)
            if action.startswith("native-"):
                changes.append(body)
                if action == "native-install":
                    game = next((g for g in games if body["id"] == g["id"]), None)
                    if not active or not game or body.get("token") != game.get("packageToken"):
                        return route.fulfill(json=dict(ok=False, error="Spielpaket gewechselt."))
                    game.update(installed=True, removable=True, updateAvailable=False,
                                installedVersion=game["version"])
                    status.update(current=game["id"], progress=100, message="Installation abgeschlossen.")
                return route.fulfill(json=status)
        return route.fulfill(json=dict(ok=True, items=[], players=[], sessions=[], running=0))

    def item(key, area="#popup"):
        return page.locator(area + ' [data-action="' + key + '"]').first

    def press(key="a"):
        page.evaluate("k=>{padKey(k);padKeyUp(k)}", key)

    def open_drive():
        if popup.is_visible():
            press("b")
        item("page:4", "body").tap()
        item("retro:add", "body").tap()
        item("os:rom-drive").tap()

    def check_layout():
        for width, height in ((800,480), (3840,2160), (1280,720)):
            page.set_viewport_size(dict(width=width, height=height))
            assert popup.locator(".dialog").evaluate("e => e.scrollWidth <= e.clientWidth+1")

    def snapshot(name):
        folder = os.getenv("ZOCKO_CAPTURE")
        if folder and arch == "arm64":
            page.screenshot(path=Path(folder) / ("pakete-"+name+".png"))

    page.route("**/*", serve)
    page.goto(BASE)
    open_drive()
    expect(item("os:rom-use")).to_be_visible()
    expect(item("os:rom-measure")).to_have_count(0)
    press()
    expect(item("games:install:zg-falken")).to_have_text("Falkenflug installieren")
    press()
    expect(popup.locator("button.sel")).to_have_text("Zurück")
    assert not changes
    # A different valid package for the same ID must not inherit the previous confirmation.
    race["packageToken"] = "c" * 64
    item("games:yes-install:zg-falken").tap()
    expect(popup).to_contain_text("Spielpaket gewechselt")
    assert not race["installed"] and changes == [
        dict(action="native-install", id="zg-falken", confirm="yes", token="a"*64)]
    item("os:rom-drive").tap()
    item("games:install:zg-falken").tap()
    item("games:yes-install:zg-falken").tap()
    expect(item("games:play:zg-falken")).to_be_visible()
    assert changes[-1] == dict(action="native-install", id="zg-falken", confirm="yes", token="c"*64)
    assert len(changes)==2
    # Single development game. This also covers a free title pending local authorization.
    games[:] = [early]
    open_drive()
    expect(item("premium:home")).to_have_text("Entwicklertest aktivieren")
    expect(item("games:install:zg-frueh")).to_have_count(0)
    item("games:native:zg-frueh").tap()
    expect(item("games:native:zg-frueh")).to_have_text("Freischaltung prüfen")
    early.update(entitled=True,available=True)
    item("games:native:zg-frueh").tap()
    expect(item("games:install:zg-frueh")).to_be_visible()
    early.update(entitled=False,available=False)
    # Legacy IDs must follow package rules when distributed as .zgame.
    for legacy in ("aschorbit","kipu"):
        entry = sample(legacy,legacy.upper(),id=legacy,packageToken="")
        games[:] = [entry]
        open_drive()
        item("games:native:"+legacy).tap()
        expect(popup.locator("h2")).to_have_text(legacy.upper())
        expect(item("games:play:"+legacy)).to_have_count(0)
        expect(item("games:install:"+legacy)).to_have_count(0)
        entry["packageToken"] = "d"*64
        item("os:rom-drive").tap()
        item("games:install:"+legacy).tap()
        expect(item("games:yes-install:"+legacy)).to_be_visible()
        entry["packageAvailable"] = False
        entry["packageToken"] = ""
        item("games:yes-install:"+legacy).tap()
        expect(popup).to_contain_text("Spielpaket gewechselt")
        assert changes[-1] == dict(action="native-install",id=legacy,confirm="yes",token="d"*64)
        assert not entry["installed"]
    assert len(changes)==4
    # Removal from USB before opening details leaves no command to install.
    games[:] = [endless, early, paid, no_space, race, sample("see","Seewind"), hostile,
                sample("garbage","Never display",id='zg-name" data-action="other')]
    open_drive()
    item("os:rom-packages-0").tap()
    expect(popup.locator("h2")).to_have_text("GALAXIO-Spiele auf USB")
    expect(popup).to_contain_text("7 Spiele")
    expect(item("os:rom-measure")).to_be_visible()
    expect(popup).to_contain_text("Seite 1 von 2")
    expect(item("games:native:zg-weglos")).to_contain_text("Update auf 1.2.0")
    expect(item("games:native:zg-frueh")).to_contain_text("Entwicklertest")
    expect(item("games:native:zg-reise")).to_contain_text("Premium")
    expect(item("games:native:zg-platz")).to_contain_text("Speicherplatz")
    expect(item("games:native:zg-falken")).to_contain_text("Installiert")
    check_layout()
    snapshot("auswahl")
    item("os:rom-packages-1").tap()
    expect(popup).to_contain_text("Seite 2 von 2")
    expect(popup).not_to_contain_text("Never display")
    expect(item("games:native:zg-bad")).to_contain_text("<img")
    expect(popup.locator("img")).to_have_count(0)
    games.remove(hostile)
    item("games:native:zg-bad").tap()
    expect(popup).to_contain_text("Spielpaket nicht verfügbar")
    expect(item("games:install:zg-bad")).to_have_count(0)

    def details(slug):
        item("os:rom-drive").tap()
        item("os:rom-packages-0").tap()
        item("games:native:zg-" + slug).tap()
        expect(popup.locator("h2")).not_to_have_text("Lokal spielen")
        expect(item("games:install:zg-" + slug)).to_have_count(0)

    details("frueh")
    expect(item("premium:home")).to_have_text("Entwicklertest aktivieren")
    expect(popup).not_to_contain_text("Premium")
    details("reise")
    expect(item("premium:home")).to_have_text("Premium ansehen")
    details("platz")
    expect(item("os:ota-storage")).to_be_visible()
    assert len(changes)==4
    item("os:rom-drive").tap()
    item("os:rom-packages-0").tap()
    item("games:native:zg-weglos").tap()
    expect(item("games:play:zg-weglos")).to_have_text("Mit 0.5.0 weiterspielen")
    item("games:install:zg-weglos").tap()
    expect(popup).to_contain_text("aktualisiert 0.5.0 auf 1.2.0")
    expect(popup.locator("button.sel")).to_have_text("Zurück")
    snapshot("aktualisieren")
    item("games:yes-install:zg-weglos").tap()
    expect(item("games:play:zg-weglos")).to_be_visible()
    assert changes[-1] == dict(action="native-install",id="zg-weglos",confirm="yes",token="b"*64)
    assert len(changes)==5
    # A signed beta trial needs normal install confirmation, never a Premium prompt.
    trial = sample("aschorbit", "ASCHORBIT", id="aschorbit", channel="dev", freeTest=True,
                   entitled=True, developerRequired=False, premiumRequired=False)
    games[:] = [trial]
    open_drive()
    expect(item("games:install:aschorbit")).to_have_text("ASCHORBIT installieren")
    expect(popup).to_contain_text("Kostenlose Testfassung in dieser Beta")
    expect(item("premium:home")).to_have_count(0)
    item("games:native:aschorbit").tap()
    expect(popup).to_contain_text("Kostenlos in dieser Beta")
    expect(item("premium:home")).to_have_count(0)
    press()
    expect(item("games:yes-install:aschorbit")).to_be_visible()
    expect(popup).to_contain_text("Kostenlose Testfassung für diese Beta")
    expect(popup.locator("button.sel")).to_have_text("Zurück")
    assert len(changes)==5
    press("right")
    expect(popup.locator("button.sel")).to_have_text("Installieren")
    press()
    expect(item("games:play:aschorbit")).to_be_visible()
    assert changes[5:] == [dict(action="native-install", id="aschorbit", confirm="yes", token=trial["packageToken"])]
    games[:] = [race, endless]
    for g in games:
        g.update(packageAvailable=False,packageToken="")
    status["usbErrors"]=["Anderer Prozessor",'<img src="https://invalid.example/usb">']
    open_drive()
    expect(popup).to_contain_text("Anderer Prozessor")
    item("os:rom-package-errors").tap()
    expect(popup).to_contain_text("<img")
    expect(popup.locator("img")).to_have_count(0)
    item("os:rom-drive").tap()
    # Opt-in always requires a positive action, even when a stick is already attached.
    item("os:rom-measure").tap()
    folder = "Pi5-ARM64" if arch == "arm64" else "AK1-PC-x86_64"
    expect(popup).to_contain_text("ZOCKO-MESSUNGEN/ASCHORBIT/"+folder)
    expect(popup).to_contain_text("32 aktuelle Testberichte")
    expect(popup.locator("button.sel")).to_have_text("USB-Spielespeicher")
    assert not measurement_actions
    check_layout()
    press("right")
    expect(popup.locator("button.sel")).to_have_text("Für diese Sitzung einschalten")
    press()
    expect(popup).to_contain_text("2 neu kopiert · 3 vorhanden")
    assert measurement_actions == [dict(action="rom-usb-measure-on", confirm="yes")]
    expect(popup.locator("button.sel")).to_have_text("USB-Spielespeicher")
    snapshot("messungen")
    item("os:rom-measure-sync").tap()
    expect(item("os:rom-measure-sync")).to_have_text("Erneut kopieren")
    expect(popup).to_contain_text("1 übersprungen · 1 fehlgeschlagen")
    expect(popup).to_contain_text("<img")
    expect(popup.locator("img")).to_have_count(0)
    check_layout()
    item("os:rom-measure-off").tap()
    expect(popup).to_contain_text("Speichern auf USB ausgeschaltet")
    assert measurement_actions[1:] == [dict(action="rom-usb-measure-sync"), dict(action="rom-usb-measure-off")]
    item("os:rom-eject").tap()
    expect(popup).to_contain_text("Ausgeworfen")
    expect(item("os:rom-measure")).to_have_count(0)
    press("b")
    item("page:6","body").tap()
    item("localstore:free","main").tap()
    expect(item("games:native:zg-falken")).to_contain_text("Installiert")
    item("games:native:zg-falken").tap()
    expect(item("games:play:zg-falken")).to_have_text("Spielen")
    expect(item("games:install:zg-falken")).to_have_count(0)
    item("games:play:zg-falken").tap()
    expect(popup).to_be_hidden()
    assert changes[-1] == dict(action="native-play",id="zg-falken")
    assert not errors and not blocked, (errors, blocked)
    page.close()
    print(arch,"OK · single and multi-package UI, paging, update, controller, remount, access, storage, local play")


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("ZOCKO_CHROMIUM"))
        try:
            test(browser,"arm64","Raspberry Pi 5")
            test(browser,"x86_64","PC")
        finally:
            browser.close()
