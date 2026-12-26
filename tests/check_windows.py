"""Launcher behavior with a simulated Android file picker and inventory."""
import os
from pathlib import Path
from playwright.sync_api import sync_playwright

root = Path(__file__).resolve().parents[1]
src = root / 'android/src/org/zocko/launcher'
host = (src / 'WinActivity.java').read_text()
for blocked in ('addJavascriptInterface', 'ACTION_VIEW', 'startActivity(', 'setAllowFileAccess(true)'):
    assert blocked not in host
for required in ('setBlockNetworkLoads(true)', 'getEncodedAuthority()', 'application/wasm',
                 'setAllowContentAccess(false)', 'flushState', 'eraseState', 'updateInstalled', 'PixelCopy.request'):
    assert required in host
with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=os.getenv('ZOCKO_CHROMIUM'))
    p = browser.new_page(viewport={'width':886, 'height':390}, has_touch=True)
    p.set_default_timeout(3700)
    errors = []
    p.on('pageerror', lambda e: errors.append(e.stack))
    ident = '0a' * 16
    p.add_init_script("""window.calls=[];window.Pad={
        status:()=>JSON.stringify({online:false,battery:65}),
        apps:()=>JSON.stringify({platform:'android',hardware:{arch:'arm64',model:'Handheld',ramMiB:11444},apps:[]}),
        windows:()=>JSON.stringify({games:[{id:'0a'.repeat(16),name:'Test <svg onload=bad()>',
          files:['disk/install.exe','<b>test</b>.exe'],installed:['C:/Games/My Game/game.exe']},
          {id:'broken',name:'invalid',files:[],installed:[]}]}),
        winAction:(...args)=>{calls.push(args);return true}
    };""")
    p.goto((root/'web/index.html').as_uri())
    def tap(key):
        p.locator('[data-action="'+key+'"]').first.tap()
    tap('page:3')
    tap('apc:open')
    tap('apc:add')
    assert not p.evaluate('calls')
    tap('apc:pick')
    assert p.evaluate('calls') == [['add','',0]]
    assert p.locator('.win-tile').count() == 1
    assert not p.locator('.win-tile strong svg').count()
    for where, index in [('files',1),('installed',0),('desktop',0)]:
        tap('apc:game:'+ident)
        assert not p.locator('#popup .actions b').count()
        tap('apc:run:'+ident+':'+where+':'+str(index))
        assert p.evaluate('calls.at(-1)') == [where,ident,index]
    tap('page:1')
    p.locator('[data-item="win32:'+ident+'"]').first.tap()
    tap('apc:delete:'+ident)
    tap('dismiss')
    assert len(p.evaluate('calls')) == 4
    p.locator('[data-item="win32:'+ident+'"]').first.tap()
    tap('apc:delete:'+ident)
    tap('apc:remove:'+ident)
    assert p.evaluate('calls.at(-1)') == ['remove',ident,0]
    assert not errors,errors
    browser.close()
    print('OK · local Win32 import, library, launch choices, desktop, trusted labels and confirmed removal')
