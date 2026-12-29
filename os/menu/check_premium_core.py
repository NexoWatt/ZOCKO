"""Frame a private software core on the host. Game data never reaches the guest."""
from contextlib import ExitStack
import os
from pathlib import Path
from playwright.sync_api import sync_playwright
from test_premium_core import setup,ID
from check_system import URL


def check(pw, stack):
    session,handle,_=setup(stack)
    browser=pw.chromium.launch(executable_path=os.environ.get('ZOCKO_CHROMIUM'),
                              args=["--autoplay-policy=no-user-gesture-required"])
    stack.callback(browser.close)
    page=browser.new_page()
    seen,errors=[],[]
    page.on('pageerror',lambda e: errors.append(str(e)))
    def serve(route):
        if route.request.url==URL:
            return route.fulfill(content_type="text/html",body="<main></main>")
        if route.request.url==URL+'api/premium-core':
            data=route.request.post_data_json
            seen.append(data.get("action"))
            return route.fulfill(json=handle(data))
        return route.abort()
    page.route("**/*",serve)
    page.goto(URL)
    page.add_script_tag(content=Path(__file__).with_name('premium_core.js').read_text())
    page.evaluate("""async id=>{
       window.hostAPI=async(endpoint,body)=>(await fetch('./api/'+endpoint,{method:'POST',
         headers:{'Content-Type':'application/json'},body:JSON.stringify(body)})).json();
       window.failures=[];
       window.item={id,system:'snes',ext:'sfc'};
       window.core=await premiumCore.start(item,err=>failures.push(err));
       document.body.appendChild(core.canvas);
    }""",ID)
    assert page.evaluate("""()=>{
      const check=(system,ext)=>premiumCore.matches({...item,system,ext});
      return check('psx','chd')&&check('n64','z64')&&!check('n64','zip')&&!check('psx','cue')&&
        core.paused()&&core.audio()?.kind==='audio'&&core.canvas.width===640;
    }""")
    # Fixture draws P1 and P2 masks as the upper-left and upper-right RGB565 pixels.
    page.evaluate("""()=>{
       window.imageAt=x=>[...core.canvas.getContext('2d').getImageData(x,50,1,1).data];
       core.pause(false);core.keys(31,1);core.keys(2016,2);
    }""")
    page.wait_for_function("()=>imageAt(20)[2]===255&&imageAt(520)[1]===255",timeout=6000)
    page.evaluate("core.release(2)")
    page.wait_for_function("()=>imageAt(520)[1]===0&&imageAt(20)[2]===255",timeout=6000)
    page.evaluate("core.pause(true)")
    page.wait_for_timeout(150)
    count=len(seen)
    page.wait_for_timeout(150)
    assert count==len(seen) and page.evaluate("core.paused()")
    with page.expect_response('**/api/premium-core'):
        page.evaluate("core.stop()")
    assert session.running is None and seen[-1]=="stop" and not errors and not page.evaluate("failures")
    print("OK · private staging, local game frames, stereo bus, two pads, pause, release and exit")


if __name__=="__main__":
    with sync_playwright() as pw, ExitStack() as stack:
        check(pw,stack)
