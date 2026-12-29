"""Simulate two local PCs, stopping at their real Steam launcher boundaries."""
import os

from playwright.sync_api import sync_playwright
from check_premium import PACK
from check_system import PAGE, URL


def check(browser):
    launches, errors = [], []
    # Only the test page can refresh its virtual licence or remove installations.
    marker = "const premiumPCParty=(()=>{"
    assert PAGE.count(marker)==1
    staged = PAGE.replace(marker, """
      window.probeParty={
        run:key=>premiumPCParty.action(key),
        check:()=>premium.boot(),
        remove:()=>book.syncSteam([])
      };
    """ + marker)

    def target(page, key):
        return page.locator('#popup [data-action="premium:'+key+'"]').first

    def pad(page, key):
        page.evaluate("k=>{padKey(k);padKeyUp(k)}",key)

    def choose(page, key):
        item=target(page,key)
        item.wait_for()
        assert item.evaluate("""b=>{
          const el=b.closest('.dialog'),buttons=[...el.querySelectorAll('button')];
          const delta=buttons.indexOf(b)-buttons.findIndex(x=>x.matches('.sel'));
          const dir=delta>0?'right':'left';
          for(let i=0;i<Math.abs(delta);i++){padKey(dir);padKeyUp(dir)}
          return b.matches('.sel')&&el.scrollWidth<=el.clientWidth+1;
        }"""),key
        pad(page,"a")

    games=[dict(id="steam:98765",name="A <img> & friends")]
    games.extend(dict(id="steam:"+str(90000+i),name="B "+str(i)) for i in range(6))
    games.extend(dict(id=x,name="Invalid") for x in ["steam:0","steam:4294967295","steam:4/5","wine:45"])
    licensed={"host","missing","child"}

    def device(name):
        page=browser.new_page(viewport=dict(width=960,height=540))
        page.set_default_timeout(6000)
        page.add_init_script("localStorage.setItem('zocko.osPadReady','true')")
        if name=="child":
            page.add_init_script("""localStorage.setItem("zocko.family.v1",JSON.stringify({
              pin:{},child:1,rules:{1:{minutes:30,allow:["demo:lichtspur"]}}
            }))""")
        page.on("pageerror",lambda e: errors.append(str(e)))

        def serve(route):
            url=route.request.url
            if url==URL:
                return route.fulfill(content_type="text/html",body=staged)
            if url==URL+"api/apps":
                apps=[] if name=="missing" else [dict(id="app_steam",native=True,available=True,name="Steam")]
                return route.fulfill(json=dict(platform="linux",apps=apps,games=[],
                    steamGames=games if name=="host" else [],
                    hardware=dict(model="Gaming PC",arch="x86_64")))
            if url==URL+"api/premium":
                return route.fulfill(json=dict(ok=True,enabled=True,active=name in licensed,pack=PACK))
            if url==URL+"api/steam-library":
                return route.fulfill(json=dict(ok=True,steamGames=games))
            if url==URL+"api/launch":
                launches.append((name,route.request.post_data_json))
            if url.startswith(URL+"api/"):
                return route.fulfill(json=dict(ok=True,ready=True,sessions=[]))
            return route.abort()

        page.route("**/*",serve)
        page.goto(URL)
        if name!="child":
            page.locator('html[data-menu-ready] .play-hub').wait_for()
            page.locator('[data-action="page:6"]').first.click()
            page.locator('.zp-entry').first.click()
            choose(page,"share")
            choose(page,"pcparty")
        return page

    host=device("host")
    choose(host,"pcparty:list:0")
    assert "A <img> & friends" in host.locator("#popup").inner_text()
    assert not host.locator("#popup img").count()
    choose(host,"pcparty:list:1")
    assert host.locator("#popup .zp-list button").count()==1
    choose(host,"pcparty:pick:0")
    pad(host,"b")
    assert "2 / 2" in host.locator("#popup h2").inner_text()
    choose(host,"pcparty:list:0")
    choose(host,"pcparty:pick:0")
    assert "Guide-Taste" in host.locator("#popup").inner_text()
    host.evaluate("probeParty.remove()")
    choose(host,"pcparty:play")
    assert "nicht mehr installiert" in host.locator("#popup").inner_text()
    choose(host,"pcparty:refresh")
    choose(host,"pcparty:pick:0")
    licensed.remove("host")
    host.evaluate("probeParty.check()")
    choose(host,"pcparty:play")
    assert not target(host,"pcparty:list:0").count()
    licensed.add("host")
    host.evaluate("probeParty.check()")
    pad(host,"b")
    choose(host,"pcparty")
    choose(host,"pcparty:list:0")
    choose(host,"pcparty:pick:0")

    guest=device("guest")
    assert not target(guest,"pcparty:list:0").count()
    guest.evaluate("probeParty.run('pcparty:list:0');probeParty.run('pcparty:play')")
    choose(guest,"pcparty:guest")
    assert "Einladung" in guest.locator("#popup").inner_text()
    assert not launches
    host.bring_to_front()
    with host.expect_response("**/api/launch"):
        choose(host,"pcparty:play")
    guest.bring_to_front()
    with guest.expect_response("**/api/launch"):
        choose(guest,"pcparty:client")
    assert launches==[("host",{"id":"steam:98765"}),("guest",{"id":"app_steam"})],launches
    host.close()
    guest.close()

    missing=device("missing")
    choose(missing,"pcparty:guest")
    assert not target(missing,"pcparty:client").count()
    assert "Steam einrichten" in missing.locator("#popup").inner_text()
    missing.close()
    child=device("child")
    child.locator(".zf-room").wait_for()
    child.evaluate("""()=>['pcparty','pcparty:guest','pcparty:client'].forEach(probeParty.run)""")
    assert child.locator(".zf-room").is_visible() and len(launches)==2
    child.close()
    assert not errors,errors
    print("OK · PC-Party, Steam game and guest launches, paging, missing client, stale title, Family and licence guards")


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.environ.get("ZOCKO_CHROMIUM"))
        check(browser)
        browser.close()
