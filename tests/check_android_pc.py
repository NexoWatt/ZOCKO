"""One Android app. Check real packaging constraints and exercise the offline UI with a mock host."""
import os
from pathlib import Path
from xml.etree import ElementTree as ET
from playwright.sync_api import sync_playwright

root = Path(__file__).resolve().parents[1]
src = root/'android/src/org/zocko/launcher'
name = '{http://schemas.android.com/apk/res/android}'
manifest = ET.parse(root/'android/AndroidManifest.xml')
activities = {a.get(name+'name'): a.get(name+'exported') for a in manifest.findall('.//activity')}
assert activities == {'.MainActivity':'true','.StreamActivity':'false','.BrowserActivity':'false','.BrowserActivity$Legacy':'false','.WinActivity':'false','.Win64Activity':'false','.NativePlayerActivity':'false'}
# Local games and apps see launcher activities and the one explicit store only.
queries = manifest.findall('.//queries')
assert len(queries)==1 and [n.tag for n in queries[0]] == ['intent','intent','package']
for i, category in enumerate(('LAUNCHER','LEANBACK_LAUNCHER')):
    assert [(n.tag, n.attrib) for n in queries[0][i]] == [
        ('action', {name+'name':'android.intent.action.MAIN'}),
        ('category', {name+'name':'android.intent.category.'+category})]
assert queries[0][2].attrib == {name+'name':'com.android.vending'}
assert all(n.get(name+'name') != 'android.permission.QUERY_ALL_PACKAGES' for n in manifest.findall('uses-permission'))
browser = (src/'BrowserActivity.java').read_text()
assert 'addJavascriptInterface' not in browser and 'setDownloadListener' in browser
assert 'Intent.ACTION_CREATE_DOCUMENT' in (src/'BrowserDownloads.java').read_text()
assert [r.get(name+'name') for r in manifest.findall('.//receiver')]==['.ApkUpdater$Result']
assert not list((root/'android/assets').rglob('*.apk'))
for path in src.glob('*.java'):
    if path.name!='ApkUpdater.java':
        assert 'PackageInstaller' not in path.read_text(),path.name
    if path.name=='AndroidApps.java':
        code = path.read_text()
        assert code.count('ACTION_VIEW') == 1
        assert 'new Intent(Intent.ACTION_VIEW, Uri.parse(url)).setPackage(STORE)' in code
        assert 'String STORE = "com.android.vending"' in code and 'AndroidAppPolicy.details(packageName, tv(pm))' in code
    else:
        assert 'ACTION_VIEW' not in path.read_text(),path.name
assert 'addJavascriptInterface' not in (src/'StreamActivity.java').read_text()
assert 'setDownloadListener' in (src/'StreamActivity.java').read_text()
assert 'installed.packageName.equals(candidate.packageName)' in (src/'ApkUpdater.java').read_text()
url=(root/'web/index.html').as_uri()
with sync_playwright() as pw:
    path=os.getenv('ZOCKO_CHROMIUM')
    b=pw.chromium.launch(**({'executable_path':path} if path else {}))
    p=b.new_page(viewport={'width':880,'height':390},has_touch=True)
    p.set_default_timeout(3900)
    errors=[]
    p.on('pageerror',lambda e: errors.append(e.stack))
    def tap(key):
        p.locator('[data-action="'+key+'"]').first.tap()
    p.goto(url+'#windows')
    assert 'Vorschau' in p.inner_text('.pc-head')
    p.add_init_script("""if(location.protocol==='file:'){
      window.calls=[];window.Pad={
        status:()=>JSON.stringify({online:true,battery:65}),
        apps:()=>JSON.stringify({platform:'android',hardware:{arch:'arm64',model:'Handheld',ramMiB:11444},
          apps:[{id:'pkg:app.gamenative',name:'GameNative'},{id:'pkg:com.winlator',name:'Winlator'}],
          pc:{gamenative:{installed:true},winlator:{bundled:true,installed:true}}}),
        pc:()=>{throw Error('Legacy PC bridge invoked')},
        pcGame:()=>{throw Error('Legacy shortcut invoked')},
        webDownloads:()=>{calls.push("progress")},
        launch:id=>{calls.push(id);return true},
        remotePC:origin=>{calls.push(origin);return true}
      }
    }""")
    p.reload()
    p.wait_for_timeout(240)
    tap('page:3');tap('web-progress')
    assert p.evaluate('calls.pop()')=='progress'
    tap('apc:open')
    for w,h in [(390,844),(568,320),(800,360),(896,414),(1280,720)]:
        p.set_viewport_size(dict(width=w,height=h))
        assert not p.locator('[data-action^="apc:install"]').count()
        assert p.evaluate("document.documentElement.scrollWidth <= innerWidth+1")
        assert p.evaluate("[...document.querySelectorAll('.pc-wrapper button, #remote-origin')].every(b=>b.getBoundingClientRect().right<=innerWidth+1)")
    for bad in ['http://pc.example.org','https://user:test@pc.example.org','https://pc.example.org/?token=1',
                'https://pc.example.org/game.apk','https://127.0.0.1','https://play.google.com/','intent://start']:
        p.fill('#remote-origin',bad);tap('apc:save')
        assert not p.locator('[data-action="apc:connect"]').count()
    p.fill('#remote-origin','https://PC.example.org:8443/');tap('apc:save')
    tap('apc:connect')
    tap('apc:web:geforcenow')
    assert p.evaluate('calls')==['https://pc.example.org:8443','web:geforcenow']
    p.reload();tap('page:5');tap('apc:open')
    assert p.input_value('#remote-origin')=='https://pc.example.org:8443'
    tap('apc:forget');tap('apc:back')
    assert 'Remote Play' in p.inner_text('#stage')
    for i in [1,2,4,5,6,7,3]:
        tap('page:'+str(i))
        assert not p.locator('[data-action^="apc:install"],[data-action^="book:install"],[data-item^="pkg:"]').count()
    assert not errors,errors
    b.close()
    print('OK · single Android application, self-updater only, no legacy client launches, PC streaming preferences')
