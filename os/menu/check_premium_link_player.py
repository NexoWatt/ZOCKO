"""Use the bundled NES and its actual JSNES ports with a simulated guest bridge."""
from datetime import datetime, timedelta, timezone
import os

from playwright.sync_api import sync_playwright
from check_premium import PACK
from check_system import PAGE, URL


def check_duel(page):
    """The guest wins through controller input alone. Only P1 may restart."""
    # Read the cartridge's ship and score registers without writing game state.
    # A press and release in the same event turn must last exactly two steps.
    x = "()=>testNES.cpu.mem[12]"
    state = "()=>[3,5,6].map(i=>testNES.cpu.mem[i])"
    page.clock.run_for(100)
    before = page.evaluate(x)
    page.evaluate("links[1].keys(128);links[1].keys(0)")
    page.clock.run_for(160)
    assert page.evaluate(x)==before+2
    page.evaluate("links[1].keys(128);links[1].keys(0);links[1].release()")
    page.clock.run_for(100)
    page.evaluate("links[1].keys(128);links[1].pause(true);links[1].pause(false)")
    page.clock.run_for(100)
    assert page.evaluate(x)==before+2
    assert page.evaluate(state)==[0,0,0]
    page.evaluate("""()=>{
      const m=testNES.cpu.mem,pad=links[1];
      window.scores=[0];
      // Fly P2 toward the crystal on each animation frame. Keep the two
      // coordinates and the score entirely under the cartridge's control.
      function steer(){
        if(scores.at(-1)!==m[6])scores.push(m[6]);
        if(m[3])return pad.release();
        const dx=m[14]-m[12],dy=m[15]-m[13];
        pad.keys(1|(dx>3?128:dx<-3?64:0)|(dy>3?32:dy<-3?16:0));
        requestAnimationFrame(steer);
      }
      steer();
    }""")
    page.clock.run_for(9500)
    assert page.evaluate("scores")==list(range(9)), page.evaluate("scores")
    assert page.evaluate(state)==[2,0,8]
    # Guest Start does not reset a finished race. Host Start resets the
    # winner, score counters and both ships, ready for another round.
    page.evaluate("links[1].keys(8);links[1].keys(0)")
    page.clock.run_for(120)
    assert page.evaluate(state)==[2,0,8]
    page.evaluate("padKey('start');padKeyUp('start')")
    page.clock.run_for(160)
    assert page.evaluate(state)==[0,0,0]
    assert page.evaluate("()=>[8,9,12,13].map(i=>testNES.cpu.mem[i])")==[28,54,28,174]


def check(browser):
    page = browser.new_page(viewport=dict(width=960, height=540))
    page.set_default_timeout(10000)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.add_init_script("localStorage.setItem('zocko.osPadReady','true')")
    start = datetime(2026, 12, 1, tzinfo=timezone.utc)
    page.clock.install(time=start)
    page.clock.pause_at(start + timedelta(seconds=1))
    owned = True

    # Only the isolated test page exposes the Kiosk launch call and the NES.
    # No extra operations are exposed to the shipped bridge or remote player.
    marker = 'async function startCart(a,checkpoint){'
    assert PAGE.count(marker)==1 and PAGE.count('nes.loadROM(data);')==1
    staged = PAGE.replace("const duel={id:'party:orbit'", "const duel=window.testDuel={id:'party:orbit'")
    staged = staged.replace(marker, """
      window.testLaunch=(title,host)=>startCart({
        ...(title==='orbit'?window.testDuel:get('demo:'+title)),partyHost:host});
      window.refreshLicence=()=>premium.boot();
    """+marker).replace('nes.loadROM(data);', """
      nes.loadROM(data);
      if(canvas.closest('#console'))window.testNES=nes;
    """)

    def serve(route):
        url = route.request.url
        if url == URL:
            return route.fulfill(content_type="text/html", body=staged)
        if url == URL+"api/apps":
            return route.fulfill(json=dict(platform="linux", apps=[], games=[],
                                           hardware=dict(model="Gaming PC", arch="x86_64")))
        if url == URL+"api/premium":
            return route.fulfill(json=dict(ok=True, active=owned, enabled=True, pack=PACK))
        if url.startswith(URL+"api/"):
            return route.fulfill(json=dict(ok=True, ready=True, sessions=[]))
        return route.abort()

    def pad(key):
        page.evaluate("k=>{padKey(k);padKeyUp(k)}",key)

    def port(n):
        return page.evaluate("""n=>testNES.controllers[n].state.reduce((mask,v,i)=>
                                mask|((v&1)<<i),0)""",n)

    page.route("**/*", serve)
    page.goto(URL)
    page.clock.run_for(1700)
    page.locator("html[data-menu-ready] .zp-badge").wait_for()
    page.evaluate("""()=>{
      window.links=[];window.ends=0;window.taps=[];
      window.zockoPartyHost={
        attach:link=>links.push(link),
        ended:()=>window.ends++
      };
      const connect=AudioNode.prototype.connect;
      AudioNode.prototype.connect=function(destination,...args){
        if(destination instanceof MediaStreamAudioDestinationNode){
          taps.push([this instanceof AudioBufferSourceNode,this.buffer?.sampleRate,this.buffer?.numberOfChannels]);
        }
        return connect.call(this,destination,...args);
      };
      // A game session must never request desktop, microphone or webcam access.
      window.unexpected=0;
      for(const api of ['getUserMedia','getDisplayMedia']){
        if(navigator.mediaDevices)navigator.mediaDevices[api]=()=>{unexpected++;throw Error(api)};
      }
    }""")
    page.evaluate("testLaunch('mondkurier',false)")
    assert page.evaluate("links.length===0&&!!Retro.active")
    page.evaluate("Retro.active.end()")
    page.evaluate("testLaunch('lichtspur',true)")
    assert page.evaluate("links.length===0&&!Retro.active&&ends===0")
    page.evaluate("testLaunch('mondkurier',true)")
    page.clock.run_for(120)
    assert page.evaluate("""()=>{
      window.link=links[0];
      return links.length===1&&link.canvas===document.querySelector('#console>canvas')&&
             link.canvas.width===256&&link.canvas.height===240;
    }""")
    assert page.evaluate("""async()=>{
      window.track=await link.audio();
      return track?.kind==='audio'&&track.readyState==='live'&&(await link.audio())===track;
    }""")
    page.clock.run_for(140)
    assert page.evaluate("taps.length>0&&taps.every(t=>t[0]&&t[1]===48000&&t[2]===1)")
    assert port(1)==port(2)==0
    page.evaluate("padKey('up')")
    for mask in [1,2,4,8,16,32,64,128,255,5]:
        page.evaluate("m=>link.keys(m)",mask)
        assert port(1)==16 and port(2)==mask,mask
    page.evaluate("link.release()")
    assert port(1)==16 and port(2)==0
    page.evaluate("padKeyUp('up')")
    for mask in [-1,256,1.5,"8",None]:
        page.evaluate("m=>{link.keys(8);link.keys(m)}",mask)
        assert port(2)==0
    page.evaluate("link.keys(32)")
    page.clock.run_for(1100)
    assert port(2)==32
    page.evaluate("link.keys(32)")
    page.clock.run_for(800)
    assert port(2)==32
    page.clock.run_for(800)
    assert port(2)==0
    for bounds in [dict(width=960,height=540),dict(width=1280,height=960)]:
        page.set_viewport_size(bounds)
        for layout in ['full','top','bottom','left','right']:
            assert page.evaluate("""layout=>{
              if(!link.setView(layout))return false;
              const c=link.canvas,r=c.getBoundingClientRect();
              const w=['left','right'].includes(layout)?128:256;
              const h=['top','bottom'].includes(layout)?120:240;
              const scale=Math.min(innerWidth/w,innerHeight/h);
              const x=layout==='right'?128:0,y=layout==='bottom'?120:0;
              const edge=selector=>document.querySelector('#console '+selector).getBoundingClientRect();
              return edge('.arrows').right<innerWidth*.25&&edge('.letters').left>innerWidth*.75&&
                Math.abs(r.width-256*scale)<1&&Math.abs(r.height-240*scale)<1&&
                Math.abs(r.left+(x+w/2)*scale-innerWidth/2)<1&&
                Math.abs(r.top+(y+h/2)*scale-innerHeight/2)<1&&
                c.width===256&&c.height===240&&
                (layout==='full'||getComputedStyle(c).clipPath.includes('50%'));
            }""",layout),layout
    assert not page.evaluate("link.setView('__proto__')")
    assert page.locator('#console .deck-top button[data-fn="pause"]').is_visible()
    page.evaluate("link.keys(65)")
    pad('l')
    assert page.evaluate("link.paused()") and port(2)==0
    page.evaluate("link.keys(255)")
    assert port(2)==0
    assert page.locator('#console .pausepanel .chosen').get_attribute('data-fn')=='resume'
    pad('b')
    page.evaluate("link.keys(65)")
    assert port(2)==65
    page.evaluate("link.pause(true)")
    assert page.evaluate("link.paused()") and port(2)==0
    page.evaluate("link.pause(false)")
    assert not page.evaluate("link.paused()")
    page.evaluate("link.keys(7)")
    assert page.evaluate("window.game=Retro.active;game.park()")
    page.evaluate("link.pause(false);link.keys(8)")
    assert port(2)==0 and page.evaluate("link.paused()&&!Retro.active")
    page.evaluate("game.resume();link.keys(8)")
    assert port(2)==8
    page.evaluate("link.stop();link.stop();link.keys(8)")
    assert port(2)==0 and page.evaluate("ends===1&&!Retro.active&&track.readyState==='ended'")
    assert not page.evaluate("link.setView('left')")
    page.evaluate("localStorage.setItem('zocko.cartridge.audio.v1','off')")
    page.evaluate("testLaunch('orbit',true)")
    assert page.evaluate("async()=>links.length===2&&(await links[1].audio())===null")
    # The included two-player cartridge stores P1 x/y and P2 x/y in the
    # assembler's px/py and ox/oy slots. Move the ships independently.
    page.clock.run_for(600)
    position = "()=>[8,9,12,13].map(i=>testNES.cpu.mem[i])"
    assert page.evaluate(position)==[28,54,28,174]
    page.evaluate("padKey('up');links[1].keys(128)")
    page.clock.run_for(180)
    x1,y1,x2,y2 = page.evaluate(position)
    assert x1==28 and y1<54 and x2>28 and y2==174, (x1,y1,x2,y2)
    page.evaluate("padKeyUp('up');links[1].release()")
    check_duel(page)
    page.evaluate("links[1].keys(4);link.keys(255)")
    assert port(2)==4
    owned=False
    page.evaluate("refreshLicence()")
    page.clock.run_for(100)
    assert port(2)==0 and page.evaluate("ends===2&&!!Retro.active")
    page.evaluate("Retro.active.end()")
    page.evaluate("testLaunch('mondkurier',true)")
    assert page.evaluate("links.length===2&&!Retro.active&&ends===2&&unexpected===0")
    assert not errors,errors
    page.close()
    print("OK · Orbit-Duell, short taps, scoring, victory, restart, JSNES ports, disconnect, pause, clipping and audio")


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.environ.get("ZOCKO_CHROMIUM"),
                                     args=["--autoplay-policy=no-user-gesture-required"])
        check(browser)
        browser.close()
