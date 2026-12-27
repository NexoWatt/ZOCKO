"""Apps → Webbrowser, tested against the built UI with all HTTP traffic intercepted."""
import os
from pathlib import Path

from playwright.sync_api import sync_playwright


UI = Path(__file__).resolve().parents[1] / 'web/index.html'
PREVIEW = UI.as_uri() + '#apps/pi'
HOST = 'http://127.0.0.1:38764/' + 't' * 30 + '/'
ADDRESS = 'example.org/games'
URL = 'https://' + ADDRESS
ANDROID = """
window.browserCalls = [];
window.Pad = {
  status: () => JSON.stringify({online: true, battery: 62}),
  apps: () => JSON.stringify({platform: 'android', hardware: {model: 'TestAndroid'}, apps: []}),
  browser: url => { window.browserCalls.push(url); return true; }
};
"""


def scenario(browser, platform):
    context = browser.new_context(viewport={'width': 880, 'height': 390},
                                  has_touch=True, service_workers='block')
    context.set_default_timeout(5000)
    errors, requests, posts, visits = [], [], [], []

    def respond(route):
        req = route.request
        if req.url.startswith('file:'):
            return route.continue_()
        requests.append(req.url)
        if req.url == URL:
            visits.append(req.method)
            return route.fulfill(content_type='text/html', body='<h1>Testseite</h1>')
        if req.url == HOST:
            return route.fulfill(path=UI, content_type='text/html')
        if req.url == HOST + 'api/apps':
            return route.fulfill(json={'platform': 'linux', 'hardware': {'model': 'TestLinux'}, 'apps': []})
        if req.url == HOST + 'api/update':
            return route.fulfill(json={'state': 'none'})
        if req.url == HOST + 'api/browser':
            posts.append((req.method, req.post_data_json))
            return route.fulfill(json={'ok': True})
        # The launcher can request artwork unrelated to the browser. Block it
        # along with any unexpected network traffic, including popup requests.
        return route.abort()

    context.route('**/*', respond)
    page = context.new_page()
    page.on('pageerror', lambda e: errors.append(str(e)))
    if platform == 'android':
        page.add_init_script(ANDROID)
    page.goto({'web': PREVIEW, 'android': UI.as_uri(), 'linux': HOST}[platform])

    def control(action):
        return page.locator(f'[data-action="{action}"]').first

    field = page.locator('#browser-url')
    popup = page.locator('#popup')

    def show(expected=''):
        control('browser:show').tap()
        field.wait_for(state='visible')
        assert field.input_value() == expected, (platform, field.input_value())
        assert control('browser:clear').is_visible() == bool(expected)

    if platform != 'web':
        control('page:7').tap()
        model = 'TestAndroid' if platform == 'android' else 'TestLinux'
        page.locator('.hub-heading').filter(has_text=model).wait_for(state='visible')
    assert page.locator('.hub-grid [data-action]').first.get_attribute('data-action') == 'browser:show'
    show()

    if platform == 'web':
        for w, h in [(320, 640), (390, 844), (568, 320), (800, 360), (1280, 800)]:
            page.set_viewport_size({'width': w, 'height': h})
            for widget in (field, control('browser:open'), control('browser:save')):
                widget.scroll_into_view_if_needed()
                rect = widget.bounding_box()
                assert rect and rect['x'] >= -1 and rect['x'] + rect['width'] <= w + 1, (w, h, rect)
                assert rect['y'] < h and rect['y'] + rect['height'] > 0, (w, h, rect)
        for width, height in ((568, 320), (390, 844)):
            page.set_viewport_size({'width': width, 'height': height})
            control('browser:keys').tap()
            control('browser:key:0').tap()
            control('browser:key:1').tap()
            assert field.input_value() == '12'
            control('browser:erase').tap()
            assert field.input_value() == '1'
            control('browser:empty').tap()
            assert field.input_value() == ''
            control('browser:done').tap()
            assert control('browser:key:0').is_hidden()


    # Invalid input must neither leave the dialog nor reach a native launcher.
    for value in ('javascript:alert(1)', 'data:text/plain,test', 'file:///tmp/test',
                  'https://user:pass@example.org/games', 'http://example.org/games'):
        field.fill(value)
        for action in ('browser:save', 'browser:open'):
            if control(action).is_enabled():
                control(action).tap()
            assert field.is_visible(), (platform, value, action)
            assert 'HTTPS' in popup.locator('[role="alert"]').inner_text()
            assert page.evaluate("localStorage.getItem('zocko.browserHome')") is None
    assert not visits and not posts
    if platform == 'android':
        assert page.evaluate('window.browserCalls') == []

    field.fill(ADDRESS)
    checkpoint = len(requests)
    control('browser:save').tap()
    popup.wait_for(state='hidden')
    assert requests[checkpoint:] == [], requests[checkpoint:]
    assert not visits and not posts
    if platform == 'android':
        assert page.evaluate('window.browserCalls') == []

    if platform == 'web':
        page.reload()
        show(URL)
        control('browser:clear').tap()
        popup.wait_for(state='hidden')
        page.reload()
        show()
        assert not visits
        field.fill(ADDRESS)
        control('browser:open').tap()
        assert not visits
        with context.expect_page() as tab:
            control('portal:tab').tap()
        child = tab.value
        child.wait_for_url(URL)
        assert child.locator('h1').inner_text() == 'Testseite'
        assert child.evaluate('!opener && !document.referrer')
        assert visits == ['GET']
        child.close()
        control('dismiss').tap()
        control('browser:show').wait_for(state='visible')
        assert page.url.startswith(UI.as_uri())
    elif platform == 'android':
        show(URL)
        control('browser:open').tap()
        assert page.evaluate('window.browserCalls') == [URL]
        assert page.url == UI.as_uri() and not visits and not posts
    else:
        show(URL)
        with page.expect_response(HOST + 'api/browser'):
            control('browser:open').tap()
        assert posts == [('POST', {'url': URL})]
        assert page.url == HOST and not visits

    assert len(context.pages) == 1
    assert not errors, errors
    context.close()


if __name__ == '__main__':
    with sync_playwright() as pw:
        chromium = pw.chromium.launch(executable_path=os.environ.get('ZOCKO_CHROMIUM'))
        for target in ('web', 'android', 'linux'):
            scenario(chromium, target)
            print('OK · Webbrowser ·', target)
        chromium.close()
