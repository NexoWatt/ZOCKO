"""Two controller-operated kiosks using the real LAN protocol over loopback."""
from contextlib import ExitStack
from ipaddress import IPv4Interface, IPv4Network
import os
import socket
from unittest.mock import patch

from playwright.sync_api import sync_playwright
from check_premium import PACK
from check_system import PAGE, URL
import premium_lan as lan


def check(browser, stack):
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        probe.bind(("127.0.0.1", 0))
        stack.enter_context(patch.object(lan, "PORT", probe.getsockname()[1]))
    stack.enter_context(patch.object(lan, "USER", os.getuid()))
    stack.enter_context(patch.object(lan, "LAN", (IPv4Network("127.0.0.0/8"),)))
    index = socket.if_nametoindex("lo")
    stack.enter_context(patch.object(lan, "_adapter", return_value=(index, IPv4Interface("127.0.0.1/8"))))
    stack.enter_context(patch.object(lan.adapters, "_link", return_value=(index, IPv4Interface("127.0.0.2/8"))))
    errors, launches, calls = [], [], []

    def target(page, k):
        return page.locator('#popup [data-action="premium:lan'+(':'+k if k else '')+'"]')

    def pad(page, k):
        page.evaluate("k=>{window.padKey(k);window.padKeyUp(k)}", k)

    def choose(page, k):
        b = target(page, k)
        b.wait_for()
        assert b.evaluate("""b=>{
          const el=b.closest('.dialog'),buttons=[...el.querySelectorAll('button')];
          const delta=buttons.indexOf(b)-buttons.findIndex(x=>x.matches('.sel'));
          const dir=delta>0?'right':'left';
          for(let i=0;i<Math.abs(delta);i++){padKey(dir);padKeyUp(dir)}
          return b.matches('.sel')&&el.scrollWidth<=el.clientWidth+1;
        }"""), k
        pad(page, "a")

    def device(name, licensed=True, installed=True, steam=False):
        page = browser.new_page(viewport=dict(width=960,height=540))
        page.set_default_timeout(10000)
        page.add_init_script("localStorage.setItem('zocko.osPadReady','true')")
        page.on("pageerror", lambda e: errors.append(str(e)))
        device = lan.Lobby()

        def serve(route):
            url = route.request.url
            if url == URL:
                return route.fulfill(content_type="text/html", body=PAGE)
            if url == URL+"api/apps":
                title = dict(id="native:supertuxkart",name="SuperTuxKart",source="Alpine Linux")
                apps = [dict(id="app_steam", available=True, native=True, name="Steam")] if steam else []
                steam_games = [dict(id="steam:98765", name="Original <img>")] if steam else []
                return route.fulfill(json=dict(platform="linux",apps=apps,games=[],steamGames=steam_games,
                    localTitles=[title] if installed and not steam else [],
                    hardware=dict(model="Gaming PC",arch="x86_64")))
            if url == URL+"api/premium":
                return route.fulfill(json=dict(ok=True, active=licensed, enabled=True, pack=PACK))
            if url == URL+"api/premium-lan":
                query = route.request.post_data_json
                result = device.handle(query,active=licensed)
                calls.append((name,query["action"]))
                return route.fulfill(json=result)
            if url == URL+"api/launch":
                launches.append((name,route.request.post_data_json["id"]))
            if url == URL+"api/os":
                query = route.request.post_data_json
                if query.get("action") == "native-play":
                    launches.append((name,query["id"]))
            if url.startswith(URL+"api/"):
                return route.fulfill(json=dict(ok=True, ready=True, sessions=[]))
            return route.abort()

        page.route("**/*", serve)
        page.goto(URL)
        page.locator('html[data-menu-ready] .play-hub').wait_for()
        page.locator('[data-action="page:6"]').first.click()
        page.locator('.zp-entry').first.click()
        choose(page, '')
        return page, device

    def join(page, code):
        choose(page,'address')
        for k in '127.0.0.1':
            choose(page,'key:'+k)
        choose(page,'next')
        for k in code:
            choose(page,'key:'+k)
        choose(page,'next')
        choose(page,'confirm')
        target(page,'leave').wait_for()

    preview, _ = device("preview", licensed=False)
    assert 'Kostenlos beitreten' in preview.locator('#popup h2').inner_text() and not calls
    assert not target(preview,'pick:0').count()
    preview.close()
    host, current = device("A")
    choose(host,'pick:0')
    choose(host,'select:0')
    pad(host,'b')
    assert not calls
    choose(host,'select:0')
    choose(host,'confirm')
    target(host,'ready').wait_for()
    stack.callback(current.room.close)
    code = host.locator('#popup .zp-modes strong').nth(1).inner_text()
    assert len(code)==6
    choose(host,'ready')
    host.locator('#popup [data-ready]').get_by_text('1 / 1').wait_for()
    missing, _ = device("missing",installed=False)
    join(missing,code)
    assert 'Spiel fehlt' in missing.locator('#popup').inner_text()
    assert not target(missing,'ready').count()
    with missing.expect_response('**/api/premium-lan'):
        pad(missing,'b')
    missing.close()
    guest, _ = device("B",licensed=False)
    join(guest,code)
    choose(guest,'ready')
    target(host,'start').wait_for()
    host.bring_to_front()
    choose(host,'start')
    target(guest,'play').wait_for()
    assert not launches
    choose(host,'play')
    host.locator('#popup').wait_for(state='hidden')
    assert launches == [('A','supertuxkart')]
    guest.bring_to_front()
    choose(guest,'play')
    guest.locator('#popup').wait_for(state='hidden')
    assert launches == [('A','supertuxkart'),('B','supertuxkart')]
    host.close()
    guest.close()
    current.room.close()
    # Check that a Steam lobby can only dispatch the locally installed ID via
    # the usual guarded library route. Store metadata never becomes markup.
    host, current = device("Steam", steam=True)
    choose(host,'pick:0')
    assert "Original <img>" in host.locator("#popup").inner_text() and not host.locator("#popup img").count()
    choose(host,'select:0')
    choose(host,'confirm')
    target(host,'ready').wait_for()
    stack.callback(current.room.close)
    client = lan.Guest("127.0.0.1", current.room.code)
    assert client.call("join")["game"] == "steam:98765"
    client.call("on")
    choose(host,'ready')
    target(host,'start').wait_for()
    choose(host,'start')
    target(host,'play').wait_for()
    with host.expect_response('**/api/launch'):
        choose(host,'play')
    assert launches[-1] == ('Steam', 'steam:98765')
    assert not errors, errors
    host.close()
    print("OK · LAN Party via loopback, controller, room code, missing game, ready, local launches and Steam ID")


if __name__ == "__main__":
    with sync_playwright() as pw, ExitStack() as stack:
        browser = pw.chromium.launch(executable_path=os.environ.get("ZOCKO_CHROMIUM"))
        stack.callback(browser.close)
        check(browser, stack)
