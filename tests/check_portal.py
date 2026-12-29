"""Navigation without any real external download, login or third-party script."""
from pathlib import Path
import os
import runpy
import tempfile
from playwright.sync_api import sync_playwright

root = Path(__file__).resolve().parents[1]
address = 'https://nexowatt.github.io/ZOCKO/spielen/'
bookmark = 'https://www.romsgames.net/'
with tempfile.TemporaryDirectory() as work, sync_playwright() as pw:
    path = Path(work)
    runpy.run_path(str(root/'packaging-tools/web-pages.py'))['make_page'](path)
    hosted = (path/'index.html').read_text('utf-8')
    raw = (root/'android/assets/index.html').read_text('utf-8')
    assert "frame-src 'self' https:" in hosted and 'frame-src' not in raw
    assert 'window.ZWebConfig=' not in raw
    browser = pw.chromium.launch(executable_path=os.getenv('ZOCKO_CHROMIUM'))
    for width, height in ((320, 640), (844, 390), (1366, 768)):
        ctx = browser.new_context(has_touch=True, viewport=dict(width=width, height=height))
        ctx.set_default_timeout(7000)
        visits, errors = [], []

        def intercept(route):
            req = route.request
            if req.url == address:
                return route.fulfill(content_type='text/html', body=hosted)
            if req.url in (bookmark, bookmark + 'terms-of-service/'):
                visits.append(req.url)
                assert req.method == 'GET' and 'referer' not in req.headers
                return route.fulfill(content_type='text/html', body="""<body><p>Website</p><script>
                  parent.postMessage({type:'zocko-close'},'*');
                  try { top.location='https://example.org/' } catch {}
                </script>""")
            return route.abort()

        ctx.route('**/*', intercept)
        page = ctx.new_page()
        page.on('pageerror', lambda e: errors.append(str(e)))
        page.goto(address + '#webbrowser')
        page.wait_for_selector('#browser-url')
        assert visits == []
        def click(action):
            page.locator('[data-action="'+action+'"]').first.tap()
        def onscreen(item):
            pos = item.bounding_box()
            assert pos and min(pos['x'],pos['y'])>=-1 and pos['x']+pos['width']<=width+1
            assert pos['y']+pos['height']<=height+1
        for key, target in [('bookmark',bookmark), ('terms',bookmark+'terms-of-service/')]:
            click('browser:'+key)
            page.frame_locator('#webview iframe').get_by_text('Website').wait_for()
            assert page.url==address+'#webbrowser' and visits[-1]==target
            frame = page.locator('#webview iframe')
            assert 'allow-top-navigation' not in frame.get_attribute('sandbox')
            assert not page.frames[-1].evaluate('document.fullscreenEnabled')
            assert page.frames[-1].evaluate('origin')=='null'
            onscreen(page.locator('#webview [data-action="dismiss"]'))
            onscreen(page.locator('#webview [data-action="portal:tab"]'))
            click('dismiss')
            assert page.locator('iframe').count()==0 and len(ctx.pages)==1
            assert not page.locator('#frame').evaluate('e=>e.inert')
            if key=='bookmark':
                click('browser:show')
                assert page.locator('#browser-url').input_value()==''
        click('hub:filter:3')
        assert page.locator('.hub-grid [data-action^="retro:system:"]').count() == 29
        page.goto(address+'#system/n64')
        page.get_by_text('Nintendo 64', exact=True).last.wait_for()
        assert 'Nintendo 64' in page.locator('#popup').inner_text()
        assert 'Mupen64Plus' not in page.locator('#popup').inner_text()
        click('dismiss')
        click('retro:system:psx')
        assert page.locator('[data-action="retro:launch:pack:sternwache"]').is_visible()
        click('dismiss')
        page.goto(address+'#remote/os')
        assert page.locator('.os-remote .remote-card').count()==4
        for client, term in [('chiaki','Base64'),('moonlight','Sunshine'),('steam','Steam')]:
            click('remote:start:'+client)
            assert term in page.locator('.remote-steps').inner_text()
            click('dismiss')
        assert not errors, errors
        print('OK · return, explicit bookmark, isolated frame, emulator links',width,height)
        ctx.close()
    browser.close()
