"""One-APK navigation. Android bridge mocked here. See nativecores/ for emulator tests."""
from pathlib import Path
import os
from playwright.sync_api import sync_playwright

root=Path(__file__).resolve().parents[1]
url=(root/'web/index.html').as_uri()
with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path=os.getenv('ZOCKO_CHROMIUM'))
    p=browser.new_page(viewport={'width':916,'height':414},has_touch=True)
    p.set_default_timeout(4300)
    errors=[]
    p.on('pageerror',lambda e: errors.append(e.stack))
    def tap(key):
        p.locator('[data-action="'+key+'"]').first.tap()
    def item(key):
        p.locator('[data-item="'+key+'"]').first.tap()
    p.context.route('https://**/*',lambda r:r.fulfill(status=200,content_type='text/html',body='<p id="stream">Test</p>') if r.request.is_navigation_request() else r.abort())
    p.goto(url+'#cloud/rp6')
    item('stream_forza')
    assert p.url == url+'#cloud/rp6'
    with p.context.expect_page() as tab:
        tap('portal:tab')
    child=tab.value
    child.wait_for_selector('#stream')
    assert len(p.context.pages)==2 and 'xbox.com/' in child.url
    assert child.evaluate('!opener && !document.referrer')
    child.close()
    tap('dismiss')
    p.wait_for_selector('#cloud-grid')
    assert len(p.context.pages)==1
    print('OK · Cloud leaves the ZOCKO tab open, without window.opener')
    p.add_init_script("""if(location.protocol==='file:'){
    window.calls=[];window.Pad={
       apps:()=>JSON.stringify({platform:'android',nativeSystems:['psx','ps2','n64'],
         hardware:{arch:'arm64',model:'Handheld',ramMiB:11444},apps:[],games:[
           {id:'rom:aa',name:'Probe',system:'n64',source:'sd',ext:'z64',internal:true},
           {id:'rom:bb',name:'Image',system:'ps2',source:'sd',ext:'iso',internal:true},
           {id:'rom:cc',name:'Playlist',system:'psx',source:'sd',ext:'m3u',internal:false}]}),
       windows:()=>JSON.stringify({x64Available:true,games:[{id:'ab'.repeat(16),name:'Check 64',
             nativeMode:true,x64:true,bytes:3221225472,files:['Setup64.exe'],installed:['C:/Test64.exe']}]}),
       playNative:id=>{calls.push(id);return true},
       winAction:(...args)=>{calls.push(args);return true},
       status:()=>JSON.stringify({online:true,battery:65}),
       launch:id=>{calls.push(id);return true},
       pick:s=>{calls.push(s);return true},
       cart:()=>{throw Error('Large binary forwarded to WebView')}
    }}""")
    p.reload()
    p.wait_for_selector('#rom-grid [data-item="rom:aa"]')
    assert p.locator('[data-action="retro:tab:0"].active').is_visible()
    for game in ('sternwache','schaltwerk','funkfeuer','blitzlicht'):
        item('pack:'+game)
        assert p.evaluate('calls.at(-1)')=='pack:'+game
    for key in ('rom:aa','rom:bb'):
        item(key)
        assert p.locator('#popup').is_hidden()
        assert p.evaluate('calls.at(-1)')==key
    before = p.evaluate('calls')
    item('rom:cc')
    assert 'Nur Katalog' in p.inner_text('#popup')
    assert p.evaluate('calls') == before
    assert not p.locator('[data-action^="retro:play:"]').count()
    tap('dismiss')
    tap('retro:tab:2')
    assert p.locator('.system-card').count()==12
    tap('retro:system:psx');tap('retro:pick:psx')
    assert p.evaluate('calls.at(-1)')=='psx'
    tap('page:3');tap('apc:open')
    assert 'x64' in p.inner_text('.pc-head') and '3.0 GiB' in p.inner_text('.win-tile')
    tap('apc:add');tap('apc:pick64')
    assert p.evaluate('calls.at(-1)')==['add64','',0]
    key='ab'*16
    tap('apc:game:'+key);tap('apc:run:'+key+':installed:0')
    assert p.evaluate('calls.at(-1)')==['installed',key,0]
    tap('page:0');item('stream_forza')
    assert p.evaluate('calls.at(-1)')=='stream_forza' and p.url.startswith('file:') and len(p.context.pages)==1
    assert not errors,errors
    browser.close()
    print('OK · private ARM64 actions, PS1/PS2 starter games, SD, 12 cores, x64, Android cloud routing')
