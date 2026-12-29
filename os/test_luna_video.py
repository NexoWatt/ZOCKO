"""Offline MV3 integration check. Run with ZOCKO_CHROMIUM set to full Chromium.

No network, cookies, account or real provider preferences. A separate profile
per case, real isolated content scripts, background worker and navigations.
--shell uses the same scripts with an in-page message/storage fixture for
Chromium headless shell, which lacks the extension host.
"""
import argparse
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright

EXT = Path(__file__).resolve().parent / "luna-video"
ROOT = "https://luna.amazon.de"
GAME = "/game/007-first-light/B0ABCD1234"
SETTINGS = "/settings?subNav=audio_video_quality"
HEADER = """<header><div role="button" aria-label="Drop-down öffnen"><img width=32 height=32 alt="Spielersymbol" src="data:image/gif;base64,R0lGODlhAQABAAD/ACwAAAAAAQABAAACADs="></div></header>"""
OPTIONS = """<main><h1>Videoauflösung</h1>
<label><input type=radio id=item_av_video_option_fhd value=STANDARD>Bis zu 1080p<br>13 GB/Stunde</label>
<label><input type=radio id=item_av_video_option_hd value=LIMITED>720p<br>5 GB/Stunde</label>
<button>Leistungswarnungen deaktivieren</button></main>"""


def exercise(browser, case, shell):
    with TemporaryDirectory() as profile:
        args = [f"--load-extension={EXT}", f"--disable-extensions-except={EXT}",
                "--host-resolver-rules=MAP * ~NOTFOUND", "--disable-background-networking"]
        visits, clicks, errors = [], [], []
        def start():
            ctx = browser.launch_persistent_context(profile, headless=True, executable_path=os.getenv("ZOCKO_CHROMIUM"),
                args=args[2:] if shell else args, ignore_default_args=["--disable-extensions"], viewport={"width":1920,"height":1080})
            if shell:
                # The fixture has a single tab. Keep the two lifetimes distinct.
                ctx.add_init_script(script="""(()=>{
                    const area=store=>({
                      get:async k=>({[k]:JSON.parse(store.getItem(k))}),
                      set:async obj=>Object.entries(obj).forEach(([k,v])=>store.setItem(k,JSON.stringify(v)))
                    });
                    let receive;
                    const chrome={storage:{local:area(localStorage),session:area(sessionStorage)},
                      runtime:{id:'local',onMessage:{addListener:cb=>receive=cb},sendMessage:msg=>new Promise(
                        resolve=>receive(msg,{frameId:0,id:'local',tab:{id:5,active:true},url:location.href},resolve))}};
                    """+(EXT/"worker.js").read_text()+"\n"+(EXT/"video.js").read_text()+"\n})();")
            page = ctx.pages[0]
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on("console", lambda m: clicks.append(m.text) if m.text.startswith("choice-") else None)
            def serve(route):
                u = urlsplit(route.request.url)
                if u.hostname not in ("luna.amazon.de", "luna.amazon.com", "play.xbox.com") or route.request.resource_type!="document":
                    return route.abort()
                visits.append(u.path)
                html = "<!doctype html><meta charset=utf-8>"
                if case!="signed-out":
                    html += HEADER
                if u.path=="/settings":
                    html += OPTIONS.replace("LIMITED","UNKNOWN") if case=="changed" else OPTIONS
                    html += """<script>
                    const selected=localStorage.fixture||'STANDARD';
                    document.querySelectorAll('input').forEach(r=>r.checked=r.value===selected);
                    document.addEventListener('click',e=>{
                      console.log('choice-'+e.target.value);
                      document.querySelectorAll('input').forEach(r=>r.checked=r===e.target);
                      if (e.target.type==='radio' && window.save) localStorage.fixture=e.target.value;
                    });
                    </script>""".replace("window.save", "false" if case=="rejected" else "true").replace(
                        "||'STANDARD'", "||'LIMITED'" if case=="already" else "||'STANDARD'")
                if case=="login":
                    html += "<input type=password autofocus>"
                if case=="playing":
                    html += "<video></video><script>document.querySelector('video').srcObject=document.createElement('canvas').captureStream(1)</script>"
                return route.fulfill(content_type="text/html; charset=utf-8",body=html)
            ctx.route("**/*", serve)
            return ctx, page

        ctx,p = start()
        url = ROOT + GAME
        if case in ("home","already"):
            url = ROOT+"/"
        if case=="usa":
            url = url.replace(".de/",".com/")
        if case in ("login","playing","signed-out","query","xbox","manual","player"):
            url = {"query":url+"?unrelated=1","xbox":"https://play.xbox.com/",
                   "manual":ROOT+SETTINGS, "player":ROOT+"/play/007"}.get(case,url)
            p.goto(url, wait_until='domcontentloaded')
            p.wait_for_timeout(850)
            assert p.url==url and len(visits)==1 and not clicks,(case,visits,clicks)
        else:
            p.goto(url, wait_until='commit')
            p.wait_for_url("**/settings?subNav=audio_video_quality#zocko-hd",timeout=5500)
            if case=="cancel":
                p.keyboard.press("ArrowRight")
                p.wait_for_timeout(1400)
                assert not clicks and "/settings" in p.url, (visits,clicks)
            else:
                p.wait_for_url(url,timeout=16000)
                p.wait_for_timeout(500)
                n=1 if case in ("already","changed") else 2
                assert visits==[urlsplit(url).path]+["/settings"]*n+[urlsplit(url).path],(case,visits)
                assert clicks==([] if case in ("already","changed") else ["choice-LIMITED"]),(case,clicks)
                if case=="game":
                    assert p.evaluate("localStorage.fixture")=="LIMITED"
                    p.goto(ROOT+SETTINGS)
                    p.locator("#item_av_video_option_fhd").click()
                    ctx.close()
                    ctx,p=start()
                    p.goto(url)
                    p.wait_for_timeout(850)
                    assert p.url==url and p.evaluate("localStorage.fixture")=="STANDARD"
                    assert visits.count("/settings")==3 and len(clicks)==2,(visits,clicks)
        assert not errors,errors
        assert p.evaluate("[innerWidth,innerHeight]")==[1920,1080]
        ctx.close()
        print("OK",case,visits,clicks,flush=True)


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--shell",action="store_true")
    shell = parser.parse_args().shell
    with sync_playwright() as pw:
        for case in ("game","home","already","usa","rejected","cancel","login","signed-out","playing","manual","player","xbox","query","changed"):
            exercise(pw.chromium,case,shell)
