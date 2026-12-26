"""Simulate the Android bridge and exercise the real offline UI without installing anything."""
from pathlib import Path
import os
from playwright.sync_api import sync_playwright, expect

url=(Path(__file__).resolve().parents[1]/'web/index.html').as_uri()
with sync_playwright() as pw:
    path=os.getenv('ZOCKO_CHROMIUM')
    b=pw.chromium.launch(**({'executable_path':path} if path else {}))
    p=b.new_page(viewport={'width':880,'height':390},has_touch=True)
    p.set_default_timeout(3700)
    errors=[]
    p.on('pageerror',lambda error:errors.append(str(error)))
    def button(key):
        return p.locator('[data-action="'+key+'"]').first
    def tap(key):
        button(key).tap()
    def last():
        return p.evaluate('calls.at(-1)')
    def size():
        for w,h in [(320,640),(390,844),(568,320),(800,360),(896,414),(1366,936)]:
            p.set_viewport_size({'width':w,'height':h})
            clipped=p.evaluate("""()=>[...document.querySelectorAll('#stage button,.pc-card,.pc-owned')].filter(el=>{
                 const r=el.getBoundingClientRect();return r.left < -1 || r.right > innerWidth+1 ||
                 el.scrollWidth>el.clientWidth+1 || r.height<=0 || r.width<=0}).map(el=>el.innerText)""")
            assert not clipped,(w,h,clipped)
    p.goto(url+'#windows')
    expect(p.locator('.apc')).to_contain_text('Simulation')
    size()
    tap('apc:install:gamenative')
    tap('apc:install:winlator')
    size()
    tap('apc:add')
    p.fill('#apc-name','Test')
    p.fill('#apc-id','123')
    tap('apc:save')
    tap('apc:play:gn:STEAM:123')
    assert 'Simulation' in p.inner_text('#toast')
    assert p.evaluate("localStorage.getItem('zocko.pcLinks')") is None
    tap('apc:refresh')
    p.evaluate("window.padKey('b')")
    expect(p.locator('.apc')).to_have_count(0)
    p.goto(url+'#apps/pi')
    assert not button('apc:open').count()
    p.add_init_script("""window.calls=[];window.ps={};window.pc={home:false,sdk:33,pins:[],
        gamenative:{supported:true,installed:false,bundled:true},
        winlator:{supported:true,installed:false,bundled:false}};
      window.Pad={launch:k=>{calls.push(k);return true},status:()=>JSON.stringify({online:false,battery:53}),
        apps:()=>JSON.stringify({platform:'android',hardware:{arch:'arm64',model:'Mi 10T Lite',ramMiB:6144},apps:[],pc}),
        pcStatus:()=>JSON.stringify(ps),pcAction:k=>{calls.push(k);return true},pcGame:k=>{calls.push(k);return true}};""")
    p.set_viewport_size({'width':850,'height':390})
    p.reload()
    p.wait_for_timeout(300)
    tap('page:7')
    tap('apc:open')
    assert 'In der APK' in p.inner_text('.apc') and 'Download' in p.inner_text('.apc')
    tap('apc:install:gamenative')
    assert last()=='install-gamenative'
    p.evaluate("ps.installer={busy:true,message:'Testlauf',percent:45};window.padResume()")
    expect(p.locator('.apc progress')).to_have_attribute('value','45')
    tap('apc:cancel-install')
    assert last()=='cancel-install'
    p.evaluate("""ps={};pc.gamenative.installed=true;pc.winlator.installed=true;window.padResume()""")
    tap('apc:files')
    tap('apc:copy')
    assert last()=='files'
    p.evaluate("ps.files={message:'Datei bereit',folder:'D:'};window.padResume()")
    expect(p.locator('.apc')).to_contain_text('Datei bereit')
    tap('apc:use:winlator')
    assert last()=='winlator'
    tap('apc:add')
    p.fill('#apc-name','<b>Spiel</b>')
    for bad in ['0','01','2147483648','-7','123a','https://bad.example/app/153','123:arg']:
        p.fill('#apc-id',bad)
        tap('apc:save')
        expect(p.locator('#apc-error')).to_contain_text('gültige')
    p.fill('#apc-id','https://store.steampowered.com/app/504230/Celeste/')
    tap('apc:save')
    assert not p.locator('.pc-game strong b').count()
    tap('apc:play:gn:STEAM:504230')
    assert last()=='gn:STEAM:504230'
    tap('apc:pin')
    tap('apc:home')
    assert last()=='home'
    pin='pin:'+'e'*32
    p.evaluate("""id=>{pc.home=true;pc.pins=[{id,name:'Pinned',runtime:'gamenative'},{id:'invalid',name:'Oops',runtime:'winlator'}];window.padResume()}""",pin)
    expect(p.locator('.pc-game')).to_have_count(2)
    tap('apc:play:'+pin)
    assert last()==pin
    tap('apc:unlink:'+pin)
    tap('apc:remove:'+pin)
    assert last()=='unpin:'+pin
    tap('page:1')
    p.locator('[data-item="gn:STEAM:504230"]').first.tap()
    assert last()=='gn:STEAM:504230'
    p.fill('#book-search','Stardew')
    p.locator('[data-item="game_stardew"]').first.tap()
    tap('apc:title:game_stardew')
    tap('apc:use:gamenative')
    assert last()=='gamenative'
    p.locator('[data-item="game_stardew"]').first.tap()
    tap('apc:title:game_stardew')
    tap('apc:play:gn:STEAM:413150')
    assert last()=='gn:STEAM:413150'
    p.reload()
    p.wait_for_timeout(260)
    tap('page:3');tap('apc:open')
    tap('apc:unlink:gn:STEAM:504230')
    tap('apc:remove:gn:STEAM:504230')
    assert not button('apc:play:gn:STEAM:504230').count()
    p.evaluate("pc.gamenative.supported=false;pc.winlator.supported=false;window.padResume()")
    expect(button('apc:install:winlator')).to_have_count(0)
    assert not errors,errors
    b.close()
    print('OK · GameNative, Winlator, six layouts, controller, import, shortcuts, validation, storage and Steam handoff')
