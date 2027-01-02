"""PC and Pi kiosk maintenance flows. Fake device replies, no external traffic."""
import os
from playwright.sync_api import expect, sync_playwright
from check_system import PAGE, URL


def check(browser, arch, model, width, height):
    page=browser.new_page(viewport=dict(width=width,height=height),has_touch=True)
    page.set_default_timeout(7000)
    errors, writes, updates=[], [], []
    page.on("pageerror",lambda e: errors.append(str(e)))
    page.add_init_script("localStorage.setItem('zocko.osPadReady','true')")
    report=dict(messwerte=dict(pads=1,cpu=53),gpu=True,bild=dict(width=1920,height=1080,hz=60),
                luefter=800,bluetooth=1,hdmiTon=True,tonAktiv=True,start=dict(anzeige_s=4.5,logoAngefordert_s=5),
                treiber=dict(Audio=[1,1]),hinweise=[],ereignisse=[dict(sekunde=22,ereignis="Bluetooth fehlgeschlagen")])

    def serve(route):
        req=route.request
        if req.url==URL:
            return route.fulfill(content_type="text/html",body=PAGE)
        if req.url==URL+"api/apps":
            return route.fulfill(json=dict(platform="linux",apps=[],games=[],hardware=dict(arch=arch,model=model)))
        if req.url==URL+"api/download-status":
            return route.fulfill(json=dict(ok=True,running=0))
        if req.url==URL+"api/os":
            payload=req.post_data_json
            action=payload.get("action")
            if action=="console-report":
                return route.fulfill(json=dict(ok=True,report=report))
            if action=="console-export":
                writes.append(payload)
                return route.fulfill(json=dict(ok=True,file="ZOCKO-Diagnose-Test.json",restored=True))
            if action=="native-update-next":
                updates.append(payload)
                return route.fulfill(json=dict(ok=True,started=False,pending=0))
            if action=="native-status":
                return route.fulfill(json=dict(ok=True,games=[dict(id="kipu",source="ZOCKO",name="Kipu & Taro",
                     installed=True,updateAvailable=True,version="1.7.0",installedVersion="1.6.0")]))
            if action in ("sessions","diagnostics","stream-library","ota-status"):
                return route.fulfill(json=dict(ok=True,dock=True,pads=1,sessions=[],games=[]))
        if req.url.startswith(URL+"api/"):
            return route.fulfill(json=dict(ok=False,items=[],players=[],sessions=[],games=[]))
        return route.abort()

    def tap(key):
        page.locator('[data-action="'+key+'"]').first.tap()

    page.route("**/*",serve)
    page.goto(URL)
    popup=page.locator("#popup")
    expect(page.locator("html[data-menu-ready] .play-hub")).to_be_visible()
    tap("page:3")
    tap("os:section:3")
    tap("os:diagnostics")
    tap("os:care-check")
    expect(popup).to_contain_text("HDMI-Ton ausgewählt")
    expect(popup).to_contain_text("Audio 1/1")
    tap("os:care-log")
    expect(popup).to_contain_text("Bluetooth fehlgeschlagen")
    tap("os:care-export")
    assert not writes
    tap("os:care-write")
    expect(popup).to_contain_text("ZOCKO-Diagnose-Test.json")
    assert writes==[dict(action="console-export",confirm="yes")]
    tap("dismiss")
    tap("os:section:1")
    tap("os:care-games")
    expect(popup).to_contain_text("✓ Aus")
    tap("os:care-scan")
    expect(popup).to_contain_text("1.6.0 → 1.7.0")
    tap("os:care-games")
    tap("os:care-set-local")
    expect(popup).to_contain_text("✓ Nur lokale Pakete")
    assert not updates
    tap("dismiss")
    tap("page:0")
    page.bring_to_front()
    with page.expect_response(lambda r:r.url==URL+"api/os" and r.request.post_data_json.get("action")=="native-update-next",
                              timeout=13000):
        page.wait_for_timeout(5500)
    assert updates==[dict(action="native-update-next",confirm="local")]
    assert not errors,errors
    page.close()
    print("OK",model,"diagnostics, USB opt-in and automatic local game updates")


if __name__=="__main__":
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.environ.get("ZOCKO_CHROMIUM"))
        check(browser,"x86_64","AK1",1280,720)
        check(browser,"arm64","Raspberry Pi 5",800,480)
        browser.close()
