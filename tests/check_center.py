"""Offline catalog, emulator bootstrap, install, integrity and controller checks."""
import base64
import hashlib
import os
from pathlib import Path
import time
from zipfile import ZipFile

from playwright.sync_api import sync_playwright

root = Path(__file__).resolve().parents[1]
url = (root / "web/index.html").as_uri()
with sync_playwright() as pw:
    path = os.getenv("ZOCKO_CHROMIUM")
    browser = pw.chromium.launch(**({"executable_path": path} if path else {}))
    for mobile in (False, True):
        ctx = browser.new_context(has_touch=True, viewport={"width": 860, "height": 390})
        p = ctx.new_page()
        p.set_default_timeout(7000)
        p.route('https://**/*', lambda route: route.abort())
        errors = []
        p.on("pageerror", lambda e: errors.append(str(e)))
        if mobile:
            p.add_init_script("""window.Pad={status:()=>JSON.stringify({online:false,battery:80}),
                apps:()=>JSON.stringify({platform:'android',apps:[],games:[]})}""")
        p.goto(url)
        def wait_until(js, arg=None):
            start = time.monotonic()
            while time.monotonic()-start<7:
                if p.evaluate(js, arg):
                    return
                p.wait_for_timeout(40)
            raise AssertionError((js, errors, p.locator('#popup').inner_text()[:250]))
        def click(action):
            p.locator('[data-action="'+action+'"]').first.tap()
        click("page:4")
        click("retro:tab:4")
        assert p.locator('.center-card').count() >= 21
        p.evaluate("padKey('rt');padKeyUp('rt')")
        assert p.locator('.center-card').count() == 2
        for width, height in [(360, 750), (568, 320), (1280, 800)]:
            p.set_viewport_size(dict(width=width, height=height))
            assert p.evaluate("""[...document.querySelectorAll('.center-card,.center-heading button')].every(b=>{
                const r=b.getBoundingClientRect();return r.width>0&&r.left>=-1&&r.right<=innerWidth+1;})"""), width
        p.locator('#retro-search').fill('prisma')
        assert p.locator('.center-card').count() == 1
        p.locator('#retro-search').fill('')
        for offer in p.evaluate("ZCenterGames"):
            uid, name = offer['id'], offer['name']
            binary = base64.b64decode(offer['data'])
            with ZipFile(root/'web/starter.zip') as archive:
                assert binary == archive.read('ZOCKO/ROMs/nes/'+name.lower()+'.nes')
            assert uid == 'cart:'+hashlib.sha256(binary).hexdigest()
            click('center:info:'+uid)
            if mobile:
                assert not p.locator('[data-action^="center:download:"]').count()
            else:
                with p.expect_download() as downloaded:
                    click('center:download:'+uid)
                assert downloaded.value.path().read_bytes()==binary
            click('center:install:'+uid)
            p.locator('[data-action="center:play:'+uid+'"]').wait_for()
            assert p.evaluate("async id=>(await Retro.list()).filter(x=>x.id===id).length",uid)==1
            click('center:play:'+uid)
            wait_until('!!Retro.active')
            wait_until("""()=>{const c=document.querySelector('#console>canvas');return c&&
                new Set(new Uint32Array(c.getContext('2d').getImageData(0,0,c.width,c.height).data.buffer)).size>=3}""")
            p.reload()
            click('page:6')
            click('retro:tab:4')
            click('center:info:'+uid)
            click('retro:forget:'+uid)
            click('retro:confirm:'+uid)
            wait_until("async id=>!(await Retro.list()).some(x=>x.id===id)",arg=uid)
            p.locator('#popup').wait_for(state="hidden")
        assert p.evaluate("""async()=>{let file=new File([Retro.unpack(ZCenterGames[0])],'Test.nes');
          try{await Retro.add(file,ZCenterGames[1].id);return false}catch{return !(await Retro.list()).length}}""")
        assert not errors, errors
        ctx.close()
        print('OK · Game Center ·', 'Android bridge' if mobile else 'Browser', '· offline, touch, controller, export, storage, launch, removal, integrity')
    browser.close()
