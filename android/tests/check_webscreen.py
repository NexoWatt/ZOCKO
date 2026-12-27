"""Static Android guardrails alongside the Java URL and download tests."""
from pathlib import Path
import xml.etree.ElementTree as ET

root = Path(__file__).resolve().parents[1]
src = root / 'src/org/zocko/launcher'
android = '{http://schemas.android.com/apk/res/android}'
manifest = ET.parse(root / 'AndroidManifest.xml')
activities = {node.get(android+'name'): node for node in manifest.findall('.//activity')}
theme = ET.parse(root / 'res/values/styles.xml').find(".//style[@name='WebScreenTheme']")
assert theme.find("item[@name='android:windowFullscreen']").text == 'false'
for name in ('.BrowserActivity', '.BrowserActivity$Legacy', '.StreamActivity'):
    assert activities[name].get(android+'exported') == 'false'
    assert activities[name].get(android+'theme') == '@style/WebScreenTheme'
    assert activities[name].get(android+'windowSoftInputMode') == 'adjustResize'

screen = (src / 'WebScreen.java').read_text()
assert 'Zurück zu ZOCKO' in screen and 'home.setOnClickListener(v -> onBackPressed())' in screen
assert 'onCustomViewHidden()' in screen and 'addView(view' not in screen
for key in ('BACK', 'F10', 'BUTTON_L1', 'BUTTON_R1', 'BUTTON_START'):
    assert 'KEYCODE_' + key in screen
for name in ('BrowserActivity', 'StreamActivity', 'WinActivity'):
    code = (src / (name + '.java')).read_text()
    assert 'extends WebScreen' in code and 'toolbar(layout)' in code
    assert code.index('toolbar(layout)') < code.index('layout.addView(')
    assert 'setDownloadListener(' in code
    for forbidden in ('addJavascriptInterface(', 'View.GONE', 'View.INVISIBLE', 'setSystemUiVisibility(',
                      'FLAG_FULLSCREEN', 'IMMERSIVE_STICKY', 'setAllowFileAccess(true)', 'ACTION_VIEW'):
        assert forbidden not in code + screen, (name, forbidden)
stream = (src / 'StreamActivity.java').read_text()
assert 'new InlineVideo()' in stream and 'StreamPolicy.sameOrigin(entry, to)' in stream
assert 'setMediaPlaybackRequiresUserGesture(false)' in stream
browser = (src / 'BrowserActivity.java').read_text()
assert 'setWebChromeClient(' not in browser and 'downloads::offer' in browser
assert 'KEYCODE_BUTTON_B' in browser and 'KEYCODE_BUTTON_B' not in stream + screen
print("OK · native Android return bar, inline streams, WebView isolation and separate controls")
