"""Offline checks for a standalone preview and simulated native GitHub release events."""
from pathlib import Path
import os
import sys
import xml.etree.ElementTree as ET
from playwright.sync_api import sync_playwright

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "os/menu"))
from ui_probe import configure_waits

url = (root / 'web/index.html').as_uri()
# Exercise the generated UI as shipped, with newer mock replies on every release.
manifest = ET.parse(root / 'android/AndroidManifest.xml').getroot()
current = manifest.attrib['{http://schemas.android.com/apk/res/android}versionName']
major, minor, micro = map(int, current.split('.'))
web_version = f'{major}.{minor}.{micro + 11}'
native_version = f'{major}.{minor}.{micro + 10}'
with sync_playwright() as pw:
    path = os.environ.get('ZOCKO_CHROMIUM')
    browser = pw.chromium.launch(**({'executable_path':path} if path else {}))
    nojs = browser.new_page(java_script_enabled=False, viewport={'width':390,'height':844})
    nojs.goto(url)
    assert nojs.locator('#file-preview').is_visible()
    assert nojs.locator('#file-preview img').count() == 7
    assert nojs.locator('#frame').is_hidden()
    assert nojs.evaluate("Array.from(document.querySelectorAll('#file-preview img')).every(i=>i.complete&&i.naturalWidth>100)")
    nojs.close()
    page = browser.new_page(viewport={'width':858,'height':390},has_touch=True)
    probe = configure_waits(page, timeout=3700)
    errors = []
    page.on('pageerror',lambda err:errors.append(str(err)))
    def tap(key):
        page.locator('[data-action="'+key+'"]').first.tap()
    def expect(phrase):
        probe("phrase=>document.querySelector('#popup').innerText.includes(phrase)",arg=phrase)
    page.goto(url)
    assert page.locator('#file-preview').count()==0
    tap('page:3')
    tap('update:show')
    expect('Vorschau')
    expect('Updates · GALAXIO ' + current)
    assert page.locator('[data-action="update:install"]').count()==0
    api='https://api.github.com/repos/NexoWatt/ZOCKO/releases/latest'
    def github_reply(handler):
        page.unroute(api)
        page.route(api,handler)
        tap('update:check')
    cors={'Access-Control-Allow-Origin':'*'}
    root='https://api.github.com/repos/NexoWatt/'
    def repo(name):
        return dict(id=1512853468,owner=dict(id=237103456),full_name='NexoWatt/'+name)
    page.route(root+'GALAXIO', lambda r:r.fulfill(status=404,headers=cors))
    page.route(root+'ZOCKO', lambda r:r.fulfill(json=repo('ZOCKO'),headers=cors))
    github_reply(lambda r:r.fulfill(status=404,headers=cors))
    expect('Noch keine stabile')
    github_reply(lambda r:r.fulfill(status=200,headers=cors,json={'tag_name':'v'+web_version,'draft':False,'prerelease':False}))
    expect(web_version + ' verfügbar')
    assert page.locator('[data-action="update:install"]').count()==0
    github_reply(lambda r:r.fulfill(status=200,headers=cors,json={'tag_name':'v'+current,'draft':False,'prerelease':True}))
    expect('nicht möglich')
    page.unroute(root+'GALAXIO')
    page.route(root+'GALAXIO',lambda r:r.fulfill(json=repo('GALAXIO'),headers=cors))
    page.route(root+'GALAXIO/releases/latest',lambda r:r.fulfill(headers=cors,json={'tag_name':'v'+web_version,'draft':False,'prerelease':False}))
    tap('update:check')
    expect(web_version + ' verfügbar')
    page.unroute(root+'GALAXIO')
    page.route(root+'GALAXIO',lambda r:r.fulfill(json=dict(repo('GALAXIO'),id=9),headers=cors))
    tap('update:check')
    expect('nicht möglich')
    page.add_init_script("""
       window.historyActions=[];
       window.Pad={
        status:()=>JSON.stringify({online:true,battery:40}),
        apps:()=>JSON.stringify({platform:'android',apps:[]}),
        update:(action,version)=>{
          historyActions.push([action,version]);
          setTimeout(()=>window.padUpdate(action.startsWith('check')?
            {state:'available',version:'__AVAILABLE__',format:'APK'}:
            {state:'installing',message:'Android bestätigt'}),80);
          return true;
        }
       }
    """.replace('__AVAILABLE__', native_version))
    page.reload()
    page.wait_for_selector('nav .has-update')
    assert page.evaluate('historyActions')==[['check','']]
    tap('page:3')
    tap('update:show')
    expect(native_version)
    tap('update:install')
    expect('Android bestätigt')
    assert page.evaluate('historyActions.at(-1)')==['install',native_version]
    for value in [current,'0.4.1','0.3.8','0.4.1-rc','../file','1x5x7']:
        page.evaluate("version=>window.padUpdate({state:'available',version})",value)
        assert not page.locator('[data-action="update:install"]').count()
    page.evaluate("window.padUpdate({state:'none'})")
    expect('Noch keine')
    tap('update:check')
    expect(native_version)
    tap('update:channel')
    expect('Kanal · Beta')
    assert page.evaluate('historyActions.at(-1)')==['check-beta','']
    tap('update:install')
    expect('Android bestätigt')
    assert page.evaluate('historyActions.at(-1)')==['install-beta',native_version]
    tap('update:toggle')
    expect('Automatisch prüfen · Aus')
    page.reload()
    page.wait_for_timeout(480)
    assert not page.evaluate('historyActions')
    assert not errors,errors
    browser.close()
    print('OK · seven-image fallback without JS, browser mode, automatic and manual checks, confirmed APK, version and opt-out')
