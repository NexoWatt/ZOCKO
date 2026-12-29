"""Two independent kiosks, actual JSNES, local UDP signaling and WebRTC."""
from contextlib import ExitStack
import base64
import os
import premium_duel
import re

from playwright.sync_api import sync_playwright
from check_premium import PACK
from check_premium_peer import FLAGS, SOURCE, TEST_SOURCE
from check_system import PAGE, URL
from test_premium_link import loopback


def check(pw, stack, online=False):
    assert SOURCE in PAGE and SOURCE != TEST_SOURCE
    fixture = PAGE.replace(SOURCE, TEST_SOURCE).replace(
        'nes.loadROM(data);', "nes.loadROM(data); if(canvas.closest('#console'))window.playing=nes;")
    errors, calls = [], []
    # In the second run, exercise both kiosk invitation flows without deploying
    # a group server. Assert the TURN grant reaches the correct adapter, then
    # use a loopback-only browser fixture. Relay policy has separate tests.
    service = {"enabled": False, "code":"001002003004"}
    if online:
        marker = "const options=config(callbacks),relay="
        assert fixture.count(marker)==2
        fixture = fixture.replace(marker, """
            if(!callbacks.online||callbacks.iceServers?.[0]?.fixture!==true)throw Error('Missing relay');
            const options=config({}),relay=""")

    def until(page, expression):
        # Poll without requiring unsafe-eval in the kiosk's CSP.
        for _ in range(120):
            if page.evaluate(expression):
                return
            page.wait_for_timeout(60)
        raise AssertionError(expression)

    def pad(page, key):
        page.evaluate("k=>{padKey(k);padKeyUp(k)}",key)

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
        pad(page, "a")

    cart = dict(id="rom:"+"b"*32, name="Lokales Modul",system="nes",ext="nes",internal=True,source="sd")
    reads = []

    def kiosk(device, host):
        browser = pw.chromium.launch(executable_path=os.environ.get("ZOCKO_CHROMIUM"),args=FLAGS)
        stack.callback(browser.close)
        context = browser.new_context(service_workers="block",viewport=dict(width=960,height=540))
        context.grant_permissions(["camera","microphone"],origin=URL)
        page = context.new_page()
        page.set_default_timeout(12000)
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.add_init_script("localStorage.setItem('zocko.osPadReady','true')")

        def serve(route):
            url = route.request.url
            if url == URL:
                return route.fulfill(content_type="text/html", body=fixture)
            if url == URL+"api/apps":
                return route.fulfill(json=dict(platform="linux",apps=[],games=[cart] if host else [],
                    hardware=dict(model="Gaming PC",arch="x86_64")))
            if url == URL+"api/cart":
                reads.append(host)
                assert host and route.request.post_data_json==dict(id=cart["id"])
                return route.fulfill(json=dict(ok=True,data=base64.b64encode(premium_duel.cartridge()).decode()))
            if url == URL+"api/premium":
                return route.fulfill(json=dict(ok=True, active=host, enabled=host, pack=PACK if host else None))
            if url == URL+"api/premium-online":
                assert online
                data=route.request.post_data_json
                op=data["action"]
                calls.append((op,True))
                if op=="status":
                    return route.fulfill(json=dict(ok=True,enabled=service["enabled"]))
                assert service["enabled"]
                sid="host" if host else "guest"
                if op=="prepare":
                    assert data["role"]==sid and data["confirm"]=="yes"
                    if not host:
                        assert data["code"]==service["code"]
                    reply={"code":service["code"]} if host else {"offer":service["offer"]}
                    return route.fulfill(json=dict(ok=True,session=sid,iceServers=[{"fixture":True}],**reply))
                assert data["session"]==sid
                if op=="poll" and host:
                    return route.fulfill(json=dict(ok=True,answer=service.get("answer")))
                if op==("offer" if host else "answer"):
                    service[op]=data[op]
                else:
                    assert op=="leave"
                return route.fulfill(json=dict(ok=True))
            if url == URL+"api/premium-link":
                assert not online
                query = route.request.post_data_json
                result = device.handle(query,active=host)
                calls.append((query["action"],result.get("ok")))
                return route.fulfill(json=result)
            if url.startswith(URL+"api/"):
                return route.fulfill(json=dict(ok=True, ready=True, sessions=[]))
            return route.abort()

        page.route("**/*", serve)
        page.goto(URL)
        page.locator('html[data-menu-ready] .play-hub').wait_for()
        page.locator('[data-action="page:6"]').first.click()
        page.locator('.zp-entry').first.click()
        choose(page, '')
        return page

    host, guest = (kiosk(device, i==0) for i,device in enumerate(loopback(stack)))
    try:
        choose(host, "host")
        assert not guest.locator('#popup [data-action="premium:share:host"]').count()
        if online:
            choose(guest,"internet")
            guest.locator("#popup h2").filter(has_text="Online-Party einrichten").wait_for()
            pad(guest,"b")
            service["enabled"]=True
            choose(host,"pick:0")
            choose(host,"netplay")
            host.locator('.zshare-panel h2').filter(has_text=service["code"]).wait_for()
            choose(guest,"internet")
            fields=(service["code"],)
        else:
            # Select a locally discovered .nes file, cancel admission and start over.
            choose(host, "pick:1")
            choose(host, "create")
            host.locator('.zshare-panel h2').filter(has_text='127.0.0.1').wait_for()
            assert reads==[True]
            pad(host, 'b')
            host.locator('.zshare').wait_for(state="detached")
            assert not host.evaluate("!!Retro.active")
            host.wait_for_timeout(2100)  # Pairing attempts are rate limited on each kiosk.
            host.locator('.zp-entry').first.click()
            choose(host, '')
            choose(host, "host")
            choose(host, "pick:0")
            choose(host, "create")
            host.locator('.zshare-panel h2').filter(has_text='127.0.0.1').wait_for()
            title = host.locator('.zshare-panel h2').inner_text()
            match = re.search(r'(\d{8})$',title)
            assert match
            choose(guest, "join")
            fields=("127.0.0.1", match[1])
        for value in fields:
            for k in value:
                choose(guest,"key:"+k)
            choose(guest,"next")
        choose(guest,"connect")
        host.locator('.zshare-panel h2').filter(has_text='zulassen').wait_for()
        assert not guest.locator('.zshare[data-live=yes]').count()
        pad(host, 'right')
        pad(host, 'a')
        host.locator('.zshare[data-live=yes]').wait_for()
        guest.locator('.zshare[data-live=yes]').wait_for()
        assert not guest.evaluate("!!window.playing||!!Retro.active")
        assert host.locator('#console').get_attribute('data-party-view')=='top'
        until(guest, """()=>{
          const v=document.querySelector('.zshare video');
          return v&&v.videoWidth===256&&v.videoHeight===240&&!v.paused&&v.currentTime>0;
        }""")
        assert guest.locator('.zshare video').evaluate("""v=>{
          const tracks=v.srcObject.getAudioTracks();
          return tracks.length===1&&tracks[0].readyState==='live'&&!v.muted;
        }""")
        assert guest.locator('.zshare').get_attribute('data-view')=='bottom'
        for layout in ("left","right","full","top","bottom"):
            pad(guest, "r")
            assert guest.locator('.zshare').get_attribute('data-view')==layout
        assert guest.locator('.zshare video').evaluate("""v=>{
          const box=v.getBoundingClientRect();
          return Math.abs(box.left)<1&&Math.abs(box.top+box.height*.75-innerHeight*.5)<1;
        }""")
        until(host, "playing.cpu.mem[12]===28 && playing.cpu.mem[8]===28")
        guest.evaluate("padKey('right')")
        until(host, "playing.cpu.mem[12]>30")
        assert host.evaluate("playing.cpu.mem[8]===28&&playing.cpu.mem[9]===54")
        host.evaluate("padKey('up')")
        until(host, "playing.cpu.mem[9]<54 && playing.cpu.mem[6]===1")
        guest.evaluate("padKeyUp('right')")
        host.evaluate("padKeyUp('up')")
        assert host.evaluate("playing.cpu.mem[13]===174 && playing.cpu.mem[5]===0")
        host.keyboard.press("F9")
        host.locator('.zshare-panel h2').filter(has_text='zurückkehren').wait_for()
        pad(host, 'b')
        host.locator('#console .pausepanel').wait_for()
        pad(host, 'b')
        host.locator('#console .pausepanel').wait_for(state="hidden")
        pad(guest,'l')
        pad(guest,'right')
        pad(guest,'a')
        assert guest.locator('.zshare video').evaluate("v=>v.muted")
        pad(guest,'l')
        pad(guest,'right')
        pad(guest,'right')
        pad(guest,'a')
        guest.locator('.zshare').wait_for(state="detached")
        host.locator('.zshare').wait_for(state="detached")
        host.locator('#console .pausepanel').wait_for()
        assert not host.locator('#console[data-party-view]').count()
        pad(guest, 'b')
        pad(guest, 'b')
        assert not guest.evaluate("document.getElementById('frame').inert")
        assert reads==([] if online else [True])
        assert not errors,errors
    except Exception:
        print("Browser errors",errors,"LAN calls",calls)
        for page in [host,guest]:
            print(page.evaluate("document.querySelector('.zshare-panel')?.innerText.replace(/[0-9]{8}/g,'…')||document.getElementById('popup').innerText.slice(0,128)"))
        raise
    print("OK · two kiosks, admission, live NES game, separate pads, scoring and disconnect", "simulated online invitation" if online else "LAN")


if __name__ == "__main__":
    with sync_playwright() as pw:
        for online in (False,True):
            with ExitStack() as stack:
                check(pw,stack,online)
