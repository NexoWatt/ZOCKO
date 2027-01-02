"""Static Android guardrails alongside the Java URL and download tests."""
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET

root = Path(__file__).resolve().parents[1]
src = root / 'src/org/zocko/launcher'
# Keep the mobile media packages in sync with their local tiles. TV variants share the same IDs.
catalog = json.loads((root.parent / 'linux/catalog.json').read_text(encoding='utf-8'))['apps']
policy = (src / 'AndroidAppPolicy.java').read_text(encoding='utf-8')
services = policy.split('static String service(', 1)[1].split('\n    }', 1)[0]
assert sorted(re.findall(r'case "([^"]+)": .*?return "([^"]+)";', services)) == sorted(
    (app['mediaPackage'], app['id']) for app in catalog if app.get('mediaPackage'))
assert all('playId' not in app for app in catalog)
android = '{http://schemas.android.com/apk/res/android}'
manifest = ET.parse(root / 'AndroidManifest.xml')
activities = {node.get(android+'name'): node for node in manifest.findall('.//activity')}
launcher_categories = {node.get(android+'name') for node in activities['.MainActivity'].findall('intent-filter/category')}
assert {'android.intent.category.LAUNCHER', 'android.intent.category.LEANBACK_LAUNCHER'} <= launcher_categories
assert manifest.find('application').get(android+'banner') == '@drawable/tv_banner'
banner = ET.parse(root / 'res/drawable/tv_banner.xml').getroot()
assert (banner.get(android+'width'), banner.get(android+'height')) == ('160dp', '90dp')
assert len(banner.findall('group/path')) == 2
assert all(tag.get(android+'required') == 'false' for tag in manifest.findall('uses-feature')
           if tag.get(android+'name') in ('android.software.leanback', 'android.hardware.touchscreen'))
theme = ET.parse(root / 'res/values/styles.xml').find(".//style[@name='WebScreenTheme']")
assert theme.find("item[@name='android:windowFullscreen']").text == 'false'
for name in ('.BrowserActivity', '.BrowserActivity$Legacy', '.StreamActivity'):
    assert activities[name].get(android+'exported') == 'false'
    assert activities[name].get(android+'theme') == '@style/WebScreenTheme'
    assert activities[name].get(android+'windowSoftInputMode') == 'adjustResize'

screen = (src / 'WebScreen.java').read_text()
assert 'Zurück zu GALAXIO OS' in screen and 'home.setOnClickListener(v -> onBackPressed())' in screen
assert 'onCustomViewHidden()' in screen and 'addView(view' not in screen
for key in ('BACK', 'F10', 'BUTTON_L1', 'BUTTON_R1', 'BUTTON_START'):
    assert 'KEYCODE_' + key in screen
for name in ('BrowserActivity', 'StreamActivity', 'WinActivity'):
    code = (src / (name + '.java')).read_text()
    assert 'extends WebScreen' in code and 'toolbar(layout)' in code
    assert code.index('toolbar(layout)') < code.index('layout.addView(')
    assert 'setDownloadListener(' in code
    for forbidden in ('addJavascriptInterface(', 'View.INVISIBLE', 'setAllowFileAccess(true)', 'ACTION_VIEW'):
        assert forbidden not in code + screen, (name, forbidden)
    for forbidden in ('View.GONE', 'setSystemUiVisibility(', 'FLAG_FULLSCREEN', 'IMMERSIVE_STICKY',
                      'WindowInsetsController'):
        assert forbidden not in screen and (name == 'StreamActivity' or forbidden not in code), (name, forbidden)
pad = (src / 'Pad.java').read_text()
assert 'playStoreAvailable' not in pad and 'openPlayStore' not in pad
for method in ('androidApps', 'showAndroidApps', 'launchAndroidApp'):
    bridge = pad.split(' ' + method + '(', 1)[1].split('\n    }', 1)[0]
    assert 'host.foregroundLauncher()' in bridge, method
assert 'StreamActivity.open(host, app.optString("url"), false, app.optString("kind"))' in pad
assert 'StreamActivity.open(host, origin, true, "")' in pad
stream = (src / 'StreamActivity.java').read_text()
assert 'new InlineVideo()' in stream and 'StreamPolicy.sameOrigin(entry, to)' in stream
assert 'setMediaPlaybackRequiresUserGesture(false)' in stream
for expected in ('kind = pc ? "" : getIntent().getStringExtra("kind")', 'onPageCommitVisible(',
                 'doUpdateVisitedHistory(', 'StreamPolicy.fullscreen(kind, entry, current)',
                 'committed && !failed', 'current.equals(target)', 'boolean hide = trusted && automatic',
                 'tools.setVisibility(hide ? View.GONE : View.VISIBLE)',
                 'exit.setVisibility(hide ? View.VISIBLE : View.GONE)', 'onReceivedHttpError(',
                 'exit = button("‹ GALAXIO", v -> onBackPressed())', 'exit.setOnLongClickListener(',
                 'KEYCODE_F11', 'KEYCODE_BUTTON_MODE', 'KEYCODE_GUIDE', 'BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE'):
    assert expected in stream, expected
assert stream.index('player.addView(web') < stream.index('player.addView(exit')
# Immediate motion is for the focused fullscreen game only. Never intercept
# raw events or change Android's touch, button or mouse dispatch.
stick = stream[stream.index('private void updateStickDispatch()'):stream.index('private void gamingPage(')]
assert 'Build.VERSION.SDK_INT < 30 || web == null || !web.isAttachedToWindow()' in stick
assert 'fullscreen && resumed && web.hasWindowFocus() && web.isFocused()' in stick
assert 'if (direct == directStick) return;' in stick
assert ('web.requestUnbufferedDispatch(direct ? InputDevice.SOURCE_CLASS_JOYSTICK '
        ': InputDevice.SOURCE_CLASS_NONE)') in ' '.join(stick.split())
assert stream.count('requestUnbufferedDispatch(') == 1
assert 'dispatchGenericMotionEvent(' not in stream + screen
assert 'web.setOnFocusChangeListener((view, focused) -> updateStickDispatch())' in stream
for method in ('gamingPage(boolean trusted)', 'onWindowFocusChanged(boolean focused)',
               'onPause()', 'onResume()'):
    body = stream.split('void ' + method + ' {', 1)[1].split('\n    }', 1)[0]
    assert 'updateStickDispatch();' in body, method
    if method in ('onPause()', 'onResume()'):
        assignment = 'resumed = ' + ('true' if method == 'onResume()' else 'false')
        assert body.index(assignment) < body.index('updateStickDispatch();')
browser = (src / 'BrowserActivity.java').read_text()
assert 'setWebChromeClient(' not in browser and 'downloads::offer' in browser
assert 'KEYCODE_BUTTON_B' in browser and 'KEYCODE_BUTTON_B' not in stream + screen
print("OK · native Android return bar, inline streams, WebView isolation and separate controls")

# Browser destruction must not cancel the user's selected download. The
# unexported service has no connection to the WebView cookie/credential store.
service = manifest.find(".//service[@"+android+"name='.BrowserDownloadService']")
assert service.get(android+'exported') == 'false' and service.get(android+'foregroundServiceType') == 'dataSync'
assert service.get(android+'process') is None
permissions = {p.get(android+'name') for p in manifest.findall('uses-permission')}
assert {'android.permission.FOREGROUND_SERVICE','android.permission.FOREGROUND_SERVICE_DATA_SYNC',
        'android.permission.POST_NOTIFICATIONS'} <= permissions
save = (src / 'BrowserDownloads.java').read_text()
assert 'startForegroundService(' in save and '.cancel()' not in save and 'ProgressDialog' not in save
jobs = (src / 'BrowserDownloadService.java').read_text()
for expected in ('START_NOT_STICKY', 'startForeground(', 'stopForeground(', 'onTimeout(',
                 'BrowserPolicy.parse(source)', 'file.getStatSize() != 0', 'job.transfer.fetch(',
                 'if (emptyTarget && !complete)', 'listener.refreshDownloads()', 'FLAG_IMMUTABLE'):
    assert expected in jobs
assert 'CookieManager' not in jobs and 'import android.webkit' not in jobs and 'Log.' not in jobs
assert 'BrowserDownloadService.writing(' in (src / 'SdLibrary.java').read_text()
print("OK · private foreground downloads, save-only document grants, incomplete file exclusion")
