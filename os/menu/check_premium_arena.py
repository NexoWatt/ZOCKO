"""Drive the actual four-camera game through its Party Stream controller API."""
import os
from pathlib import Path

from playwright.sync_api import sync_playwright


def check(browser):
    page = browser.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.add_script_tag(content=Path(__file__).with_name("premium_arena.js").read_text())
    # Capture the on-screen readouts, without inspecting or changing the
    # simulation. Drive the browser animation clock at deterministic intervals.
    page.evaluate("""()=>{
      const callbacks=new Map();
      let serial=0,now=0;
      window.pending=()=>callbacks.size;
      window.requestAnimationFrame=fn=>{callbacks.set(++serial,fn);return serial};
      window.cancelAnimationFrame=id=>callbacks.delete(id);
      window.advance=(n=1,ms=100)=>{
        while(n-->0&&callbacks.size){
          const batch=[...callbacks.values()];callbacks.clear();now+=ms;
          batch.forEach(fn=>fn(now));
        }
      };
      window.game=premiumArena.start();
      const ctx=game.canvas.getContext('2d');
      const fill=ctx.fillText,draw=ctx.drawImage;
      window.hud=[[],[],[],[]];
      window.center=[];
      ctx.fillText=function(label,x,y,...rest){
        const {e,f}=this.getTransform(),i=e/640+f/180;
        if(x===45||x===34&&y===48)hud[i]=[];
        hud[i].push(String(label));
        return fill.call(this,label,x,y,...rest);
      };
      ctx.drawImage=function(image,x,y,w,h){
        if(w===134&&h===75){
          const {e,f}=this.getTransform();
          center[Math.floor(e/640)+2*Math.floor(f/360)]=e%640;
        }
        return draw.apply(this,arguments);
      };
      game.players([1,2]);
      window.boards=hud[2].includes("STRECKE")&&hud[3].includes("SCHUBENERGIE");
      game.players([4,1,2,2,3,7]);
    }""")
    assert page.evaluate("boards&&game.paused()&&!pending()&&!document.body.children.length")
    assert page.evaluate("[game.canvas.width,game.canvas.height,game.audio()]")==[1280,720,None]
    assert page.evaluate("hud.every((a,i)=>a[0]==='P'+(i+1)&&a.includes('NEONPASS'))")
    assert page.evaluate("""()=>{
      const ctx=game.canvas.getContext('2d');
      const pixels=hud.map((_,i)=>ctx.getImageData(i%2*640+26,i>1?380:20,1,1).data.join());
      return new Set(pixels).size;
    }""")==4
    page.evaluate("game.keys(1,1);game.pause(false);advance(32)")
    assert page.evaluate("hud.every(a=>a[2]===hud[0][2])")
    # Two short taps on separate controllers in the same event-loop turn.
    before = page.evaluate("center")
    page.evaluate("game.keys(128,2);game.keys(0,2);game.keys(64,3);game.keys(0,3);advance(2)")
    after = page.evaluate("center")
    assert before[0]==after[0] and before[3]==after[3]
    assert before[1]<after[1] and before[2]>after[2]
    page.evaluate("game.keys(1,1);game.keys(2,2);game.keys(32,3);game.keys(1,4);advance(13)")
    assert page.evaluate("hud[0].includes('TREFFER')&&hud[3].includes('ENERGIE +')"),page.evaluate("hud")
    page.evaluate("game.release(1);game.players([1,2,4]);advance()")
    assert page.evaluate("hud[2].some(s=>s.includes('Platz frei'))")
    page.evaluate("game.players([1,2,3,4]);game.pause(true);advance(50)")
    assert page.evaluate("!pending()&&hud.every(a=>a.includes('PAUSE'))")
    page.evaluate("game.pause(false);game.keys(1,4);game.keys(2,1);game.keys(32,2);game.keys(2,3);advance(400,200)")
    assert page.evaluate("!pending()&&hud[3].includes('GEWONNEN')&&hud.slice(0,3).every(a=>a.includes('P4 GEWINNT'))")
    page.evaluate("game.keys(8,4);game.keys(0,4)")
    assert page.evaluate("!pending()&&hud[3].includes('GEWONNEN')")
    page.evaluate("game.keys(8,1);game.keys(0,1)")
    assert page.evaluate("pending()===1&&hud.every(a=>a.includes('3')&&a.includes('2400 m'))")
    page.evaluate("game.stop();game.stop();game.pause(false);game.keys(8,1);game.players([1,2])")
    assert page.evaluate("!pending()&&game.paused()")
    assert not errors,errors
    page.close()
    print("OK · Neonpass, four views, independent controls, hits, boost, rejoin, pause, winner and rematch")


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.environ.get("ZOCKO_CHROMIUM"))
        check(browser)
        browser.close()
