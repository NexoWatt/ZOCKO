"""Drive real Kurvenwind sprints and check local challenge codes and ghost paths."""
from datetime import datetime, timedelta, timezone
import os
import re

from playwright.sync_api import sync_playwright
from check_premium import PACK
from check_system import PAGE, URL


def check(browser):
    page = browser.new_page(viewport=dict(width=960, height=540))
    page.set_default_timeout(7000)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.add_init_script("localStorage.setItem('zocko.osPadReady','true')")
    start = datetime(2026, 12, 1, tzinfo=timezone.utc)
    page.clock.install(time=start)
    page.clock.pause_at(start + timedelta(seconds=1))
    owned = True

    def serve(route):
        url = route.request.url
        if url == URL:
            return route.fulfill(content_type="text/html", body=PAGE)
        if url == URL + "api/apps":
            return route.fulfill(json=dict(platform="linux", apps=[], games=[],
                                           hardware=dict(model="Gaming PC", arch="x86_64")))
        if url == URL + "api/premium":
            assert route.request.post_data_json == dict(action="premium-status")
            return route.fulfill(json=dict(ok=True, active=owned, enabled=True, pack=PACK))
        if url.startswith(URL + "api/"):
            return route.fulfill(json=dict(ok=True, ready=True, sessions=[]))
        return route.abort()

    def pad(key):
        page.evaluate("k=>{padKey(k);padKeyUp(k)}", key)

    def choose(cmd):
        b = page.locator('#popup [data-action="premium:' + cmd + '"]')
        assert b.evaluate("""b=>{
          const all=[...document.querySelectorAll('#popup button')];
          const origin=all.findIndex(e=>e.classList.contains('sel'));
          if(origin<0)return false;
          const n=all.indexOf(b)-origin,key=n>0?'right':'left';
          for(let i=0;i<Math.abs(n);i++){padKey(key);padKeyUp(key)}
          const r=b.getBoundingClientRect();
          return b.classList.contains('sel')&&r.top>=-1&&r.bottom<=innerHeight+1;
        }"""), cmd
        pad('a')

    def store():
        page.locator('[data-action="page:6"]').first.evaluate("b=>b.click()")
        page.locator('.zp-entry').evaluate("b=>b.click()")
        page.locator('.zp-landing').wait_for()

    def leave():
        for key in ["l", "left", "a"]:
            pad(key)
        page.locator("#console").wait_for(state="hidden")

    def state(slot=0):
        return page.evaluate("i=>JSON.parse(localStorage.getItem('zocko.player.'+i+'.race'))", slot)

    def launch():
        page.goto(URL)
        page.clock.run_for(1500)
        page.locator(".zp-badge").wait_for()
        # Run the actual engine faster than wall time. No clocks, positions,
        # samples, times or results are fed to the race code by the test.
        page.evaluate("""()=>{
          const make=window.ZKurvenwind.create;
          window.ZKurvenwind.create=(canvas,rally)=>{
            const engine=make(canvas,rally);
            if(canvas.closest('#console'))window.sprint={engine,rally};
            return engine;
          }
        }""")

    def switch(slot):
        pad('b')
        choose('profiles')
        choose('profiles:pick:' + str(slot))
        choose('profiles:use:' + str(slot))
        store()
        choose('ghost')

    def drive(ghost=False, delay=0):
        canvas = page.locator("#console>canvas")
        canvas.wait_for()
        page.evaluate("padKey('a')")
        if delay:
            page.evaluate("""n=>{
               sprint.engine.input('b',true);
               for(let i=0;i<n;i++)sprint.engine.frame(false);
               sprint.engine.input('b',false);
            }""",delay)
        found = canvas.evaluate("""c=>{
          const ctx=c.getContext('2d');
          const draw=ctx.fillRect.bind(ctx);
          let found=false;
          ctx.fillRect=(...args)=>{
            if(ctx.fillStyle==='#52f5ff'&&ctx.globalAlpha<1)found=true;
            draw(...args);
          };
          const engine=sprint.engine;
          for(let i=0;i<25;i++)engine.frame(false);
          engine.frame();
          ctx.fillRect=draw;
          for(let i=0;i<6000;i++)engine.frame(false);
          engine.frame();
          return found;
        }""")
        assert found is ghost, found
        page.evaluate("padKeyUp('a')")

    page.route("**/*", serve)
    launch()
    # Ordinary free-library starts, even on a licensed console, stay unchanged.
    page.locator('[data-action="page:1"]').first.evaluate("b=>b.click()")
    page.locator('main [data-item="demo:kurvenwind"]').first.evaluate("b=>b.click()")
    drive()
    assert state() is None
    leave()
    store()
    choose('challenge')
    choose('challenge:start:1')
    drive()
    data = state()
    ticks = data['challenge'][1]
    assert 1350 < ticks < 6000 and data['ghost'] == [None] * 3
    assert page.evaluate("sprint.rally.index") == 1
    leave()
    store()
    choose('challenge')
    code = re.search(r'Code (\d{7})', page.locator('#popup').inner_text())[1]
    assert code[0] == '2' and int(code[1:6]) == ticks
    # Another player can reproduce the challenge offline using only the code.
    pad('b')
    choose('profiles')
    choose('profiles:pick:1')
    choose('profiles:use:1')
    store()
    choose('challenge')
    assert code not in page.locator('#popup').inner_text()
    choose('challenge:enter')
    wrong = code[:-1] + str((int(code[-1]) + 1) % 10)
    for digit in wrong:
        choose('challenge:digit:' + digit)
    choose('challenge:check')
    assert not page.locator('[data-action="premium:challenge:accept"]').count()
    choose('challenge:del')
    choose('challenge:digit:' + code[-1])
    choose('challenge:check')
    assert 'Glutpass' in page.locator('#modal-title').inner_text()
    choose('challenge:accept')
    drive()
    assert page.evaluate("sprint.rally.status("+str(ticks)+",'finish')") == 'GLEICHSTAND'
    assert state(1) == data
    leave()
    store()
    choose('ghost')
    choose('ghost:start:2')
    drive()
    trace = state(1)['ghost'][2]
    assert trace['ticks'] > 1400 and len(trace['path']) == 1 + (trace['ticks'] + 3) // 4
    assert trace['path'][0] == 192 and state() == data
    leave()
    launch()
    store()
    choose('ghost')
    choose('ghost:start:2')
    drive(ghost=True)
    assert state(1)['ghost'][2] == trace
    leave()
    store()
    choose('ghost')
    choose('ghost:share')
    pad('b')
    assert not state(1)['shared']
    switch(2)
    friend = page.locator('[data-action="premium:ghost:friend:1"]')
    assert not friend.count()
    switch(1)
    choose('ghost:share')
    choose('ghost:publish')
    assert state(1)['shared']
    switch(2)
    choose('ghost:friend:1')
    assert not page.locator('[data-action="premium:ghost:versus:1:0"]').count()
    choose('ghost:versus:1:2')
    # A slower run than the rival's still counts as our first personal best.
    drive(ghost=True,delay=20)
    personal = state(2)['ghost'][2]
    assert personal['ticks'] > trace['ticks'] and state(1)['ghost'][2] == trace
    leave()
    # A profile made child-only is excluded even if previously shared.
    page.evaluate("""localStorage.setItem('zocko.family.v1', JSON.stringify({
                     pin:true,rules:{1:{minutes:30,allow:[]}},child:0}))""")
    launch()
    store()
    choose('ghost')
    assert not friend.count()
    page.evaluate("localStorage.removeItem('zocko.family.v1')")
    launch()
    store()
    choose('ghost')
    assert friend.count()==1
    switch(1)
    choose('ghost:revoke')
    assert not state(1)['shared'] and state(1)['ghost'][2] == trace
    switch(2)
    assert not friend.count() and state(2)['ghost'][2] == personal
    switch(1)
    choose('ghost:share')
    choose('ghost:publish')
    choose('ghost:erase')
    pad('b')
    assert state(1)['ghost'][2] == trace
    choose('ghost:erase')
    choose('ghost:clear')
    assert state(1) == data and state(2)['ghost'][2] == personal
    owned = False
    pad('b')
    choose('challenge')
    assert 'Vorschau' in page.locator('#modal-title').inner_text()
    assert not page.locator('[data-action="premium:challenge:start:0"]').count()
    assert not errors, errors
    page.close()
    print("OK · Kurvenwind controller, code, ghost, local sharing, child exclusion, revoke, erase and preview")


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.environ.get("ZOCKO_CHROMIUM"))
        check(browser)
        browser.close()
