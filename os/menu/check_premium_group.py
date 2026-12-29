"""Neonpass on four Chromium kiosks through local signaling and actual WebRTC."""
from contextlib import ExitStack
import os
import re
import time

from playwright.sync_api import sync_playwright
from check_premium import PACK
from check_premium_peer import FLAGS, SOURCE, TEST_SOURCE
from check_system import PAGE, URL
from premium_link import Link
from test_premium_link import loopback


def check(pw, stack):
    assert SOURCE in PAGE and SOURCE != TEST_SOURCE
    fixture = PAGE.replace(SOURCE, TEST_SOURCE)
    # Observe the real game after input routing, without replacing its physics
    # or controller code. The spectator must never reach this entry point.
    marker = "function keys(mask,slot=1){"
    assert fixture.count(marker) == 1
    fixture = fixture.replace(marker, marker + "window.groupInputs.push([slot,mask]);")
    errors, calls, opened, pages = [], [], [], []
    host_link, guest_link = loopback(stack)
    links = [host_link,guest_link,Link(),Link()]
    for link in links[2:]:
        stack.callback(link.close)

    def wait(page, expression):
        for _ in range(180):
            if page.evaluate(expression):
                return
            page.wait_for_timeout(55)
        raise AssertionError(expression)

    def pad(page,*keys):
        page.evaluate("keys=>{for(const k of keys){padKey(k);padKeyUp(k)}}",list(keys))

    def choose(page, action):
        button = page.locator('#popup [data-action="premium:share'+(':'+action if action else '')+'"]')
        button.wait_for()
        assert button.evaluate("""b=>{
          const el=b.closest('.dialog'),buttons=[...el.querySelectorAll('button')];
          const delta=buttons.indexOf(b)-buttons.findIndex(x=>x.matches('.sel'));
          const dir=delta>0?'right':'left';
          for(let i=0;i<Math.abs(delta);i++){padKey(dir);padKeyUp(dir)}
          return b.matches('.sel')&&el.scrollWidth<=el.clientWidth+1;
        }"""), action
        pad(page,'a')

    def kiosk(link, index):
        licensed = index == 0
        browser = pw.chromium.launch(executable_path=os.environ.get("ZOCKO_CHROMIUM"),
            args=FLAGS+["--disable-background-timer-throttling","--disable-renderer-backgrounding"])
        stack.callback(browser.close)
        context = browser.new_context(service_workers="block",viewport=dict(width=960,height=540))
        context.grant_permissions(["camera","microphone"],origin=URL)
        page = context.new_page()
        page.set_default_timeout(16000)
        page.on("pageerror", lambda error: errors.append((index, str(error))))
        page.add_init_script("window.groupInputs=[];localStorage.setItem('zocko.osPadReady','true')")

        def serve(route):
            url = route.request.url
            if url == URL:
                return route.fulfill(content_type="text/html", body=fixture)
            if url == URL+"api/apps":
                return route.fulfill(json=dict(platform="linux",apps=[],games=[],
                    hardware=dict(model="Gaming PC",arch="x86_64")))
            if url == URL+"api/premium":
                return route.fulfill(json=dict(ok=True,active=licensed,enabled=licensed,pack=PACK if licensed else None))
            if url == URL+"api/premium-link":
                query = route.request.post_data_json
                result = link.handle(query,active=licensed)
                calls.append((index, query["action"], result["ok"]))
                if query["action"] == "host":
                    opened.append(time.monotonic())
                return route.fulfill(json=result)
            if url in (URL+"api/cart",URL+"api/premium-online",URL+"api/launch"):
                errors.append((index,"Unexpected external game, cartridge or online request"))
                return route.abort()
            if url.startswith(URL+"api/"):
                return route.fulfill(json=dict(ok=True,ready=True,sessions=[]))
            return route.abort()

        page.route("**/*", serve)
        page.goto(URL)
        page.locator('html[data-menu-ready] .play-hub').wait_for()
        page.locator('[data-action="page:6"]').first.click()
        page.locator('.zp-entry').first.click()
        choose(page,'')
        if not licensed:
            assert not page.locator('[data-action="premium:share:arena"]').count()
            assert not page.locator('[data-action="premium:share:host"]').count()
        return page

    def invite(host, guest, seat, count):
        if opened:
            # Keep the real two-second per-device pairing cooldown.
            delay = 2.1 - (time.monotonic()-opened[-1])
            if delay>0:
                host.wait_for_timeout(int(delay*1000)+1)
            pad(host,'right')
            if seat == 0:
                pad(host,'right')
            assert ("Spieler "+str(seat) if seat else "Zuschauer") in host.locator('.zshare-panel .sel').inner_text()
            pad(host,'a','right')
            assert host.locator('.zshare-panel .sel').inner_text() == "Heimnetz"
            pad(host,'a')
        host.locator('.zshare-panel h2').filter(has_text='127.0.0.1').wait_for()
        match = re.search(r'(\d{8})$',host.locator('.zshare-panel h2').inner_text())
        assert match
        choose(guest,"join")
        for value in ("127.0.0.1", match[1]):
            for k in value:
                choose(guest,"key:"+k)
            choose(guest,"next")
        choose(guest,"connect")
        host.locator('.zshare-panel h2').filter(has_text='zulassen').wait_for()
        assert not guest.locator('.zshare[data-live=yes]').count()
        assert host.locator('.zshare-panel .sel').inner_text() == 'Ablehnen'
        pad(host,'right','a')
        host.locator('.zshare[data-live=yes][data-guests="'+str(count)+'"]').wait_for()
        guest.locator('.zshare[data-live=yes][data-seat="'+str(seat)+'"]').wait_for()
        assert guest.locator('.zshare').get_attribute('data-view') == {2:"tr",3:"bl",4:"br",0:"full"}[seat]
        assert not guest.locator('.zshare canvas').count()
        wait(guest,"""()=>{
          const v=document.querySelector('.zshare video');
          return !!v&&v.videoWidth>0&&v.videoHeight>0&&!v.paused&&v.readyState>=2;
        }""")
        assert guest.locator('.zshare video').evaluate('v=>v.srcObject.getVideoTracks()[0].readyState==="live"')

    try:
        for i,link in enumerate(links):
            pages.append(kiosk(link,i))
        host, second, third, watcher = pages
        choose(host,'arena')
        choose(host,'create')
        invite(host, second, 2, 1)
        invite(host, third, 3, 2)
        invite(host, watcher, 0, 3)
        assert host.locator('.zshare').get_attribute('data-view') == 'tl'
        assert host.locator('.zshare canvas').evaluate('v=>v.width===1280&&v.height===720')
        assert not host.locator('.zshare-panel button',has_text="einladen").count()
        assert host.locator('.zshare-panel .sel').inner_text() == "Weiterspielen"
        pad(host,'a')
        host.locator('.zshare-panel').wait_for(state="detached")
        host.evaluate("window.groupInputs=[]")
        # No controller state from a viewer may reach the running game.
        watcher.evaluate("padKey('up');padKey('a');padKey('left')")
        watcher.wait_for_timeout(450)
        watcher.evaluate("padKeyUp('up');padKeyUp('a');padKeyUp('left')")
        assert host.evaluate("groupInputs.every(([i,m])=>m===0)")
        second.evaluate("padKey('right')")
        third.evaluate("padKey('left')")
        host.evaluate("padKey('a')")
        wait(host,"()=>[[1,1],[2,128],[3,64]].every(([seat,value])=>groupInputs.some(([i,m])=>i===seat&&m===value))")
        assert host.evaluate("groupInputs.every(([i,m])=>[1,2,3].includes(i)&&(m===0||m===[0,1,128,64][i]))")
        host.evaluate("padKeyUp('a')")
        second.evaluate("padKeyUp('right')")
        third.evaluate("padKeyUp('left')")
        for page in [second,third,watcher]:
            assert page.evaluate("!groupInputs.length&&!Retro.active")
            assert page.locator('.zshare video').evaluate('v=>!v.paused&&v.currentTime>0')
        pad(watcher,'l')
        assert 'Zuschauer' in watcher.locator('.zshare-panel h2').inner_text()
        pad(watcher,'right','right','a')
        watcher.locator('.zshare').wait_for(state="detached")
        host.locator('.zshare[data-guests="2"]').wait_for()
        host.locator('.zshare-panel button',has_text="Spieler 4 einladen").wait_for()
        assert second.locator('.zshare[data-live=yes]').count() == 1
        assert third.locator('.zshare[data-live=yes]').count() == 1
        # A spectator cannot promote itself. Rejoin using a new host invitation
        # and a separate admission, then prove all four seats respond at once.
        fourth = watcher
        invite(host, fourth, 4, 3)
        assert not host.locator('.zshare-panel button',has_text="einladen").count()
        assert 'Spieler 4' in host.locator('.zshare-panel p').inner_text()
        assert host.locator('.zshare-panel .sel').inner_text() == 'Weiterspielen'
        pad(host,'a')
        host.locator('.zshare-panel').wait_for(state="detached")
        host.evaluate("window.groupInputs=[]")
        controls = [(host,'a'),(second,'right'),(third,'left'),(fourth,'down')]
        for page,key in controls:
            page.evaluate("k=>padKey(k)",key)
        wait(host,"()=>[[1,1],[2,128],[3,64],[4,32]].every(([seat,value])=>groupInputs.some(([i,m])=>i===seat&&m===value))")
        assert host.evaluate("groupInputs.every(([i,m])=>[1,2,3,4].includes(i)&&(m===0||m===[0,1,128,64,32][i]))")
        for page,key in controls:
            page.evaluate("k=>padKeyUp(k)",key)
        wait(host,"()=>[1,2,3,4].every(n=>groupInputs.findLast(([i,m])=>i===n)?.[1]===0)")
        for n,page in enumerate(pages,1):
            assert page.locator('.zshare[data-live=yes]').get_attribute('data-seat')==str(n)
        pad(host,'l','right','right')
        assert host.locator('.zshare-panel .sel').inner_text() == 'Party beenden'
        pad(host,'a','right','a')
        for page in pages:
            page.locator('.zshare').wait_for(state="detached")
            # Closing the stream returns to the Party dialog. The background
            # remains inert until both this and the Store dialog are closed.
            page.locator('#popup [data-action="premium:share:join"]').wait_for()
            pad(page,'b')
            page.locator('.zp-landing').wait_for()
            pad(page,'b')
            page.locator('#popup').wait_for(state="hidden")
            assert page.evaluate("!document.getElementById('frame').inert")
        assert len(opened)==4 and all(ok for _,_,ok in calls), calls
        assert not errors,errors
    except Exception:
        print("Browser errors",errors,"LAN calls",calls)
        for page in pages:
            print(page.evaluate("document.querySelector('.zshare-panel')?.innerText.replace(/[0-9]{8}/g,'…')||document.getElementById('popup').innerText.slice(0,128)"))
        raise
    print("OK · four Neonpass kiosks, three free guests, live views, spectator, new P4 invitation, four independent pads and teardown")


if __name__ == "__main__":
    with sync_playwright() as pw, ExitStack() as stack:
        check(pw,stack)
