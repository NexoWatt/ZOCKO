"""Private, one-way keyboard request and offline DOM checks."""
import base64
import hashlib
import io
import json
import os
from pathlib import Path
import struct
import sys
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parent
EXT = ROOT / "web-keyboard"
sys.path.insert(0, str(ROOT / "bin"))
import web_keyboard as keyboard


def message(text=b'{"show":true}'):
    return io.BytesIO(struct.pack("=I", len(text)) + text)


class KeyboardBridge(unittest.TestCase):
    def test_only_our_extension(self):
        manifest = json.loads((EXT / 'manifest.json').read_text())
        host = json.loads((EXT / 'org.zocko.keyboard.json').read_text())
        digest = hashlib.sha256(base64.b64decode(manifest['key'])).hexdigest()
        extension = ''.join(chr(ord('a')+int(c,16)) for c in digest[:32])
        self.assertEqual(keyboard.ORIGIN, f'chrome-extension://{extension}/')
        self.assertEqual(host['allowed_origins'], [keyboard.ORIGIN])
        self.assertEqual(host['path'], '/usr/lib/zocko/web_keyboard.py')
        self.assertEqual(manifest['permissions'], ['nativeMessaging'])
        self.assertTrue(manifest['content_scripts'][0]['all_frames'])
        page = manifest['content_scripts'][1]
        self.assertEqual(page['world'], 'MAIN')
        self.assertEqual(page['run_at'], 'document_start')
        self.assertFalse(page.get('all_frames'))
        self.assertEqual(page['js'], ['page.js'])
        self.assertEqual(set(page['exclude_matches']), {'https://luna.amazon.de/*','https://luna.amazon.com/*'})
        self.assertNotIn('exclude_matches', manifest['content_scripts'][0])
        self.assertNotIn('chrome.runtime', (EXT / 'page.js').read_text())

    def test_requests(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"fifo"
            fd = keyboard.listen(path)
            self.assertIsNotNone(fd)
            try:
                before = time.monotonic()
                self.assertFalse(keyboard.notify("https://example.org", message(), path))
                for payload in [b'"show"', b'"hide"', b'"text"', b'{}', b'', b'{"show":false}',
                                b'{"show":true,"text":""}']:
                    self.assertFalse(keyboard.notify(keyboard.ORIGIN, message(payload), path))
                self.assertFalse(keyboard.requested(fd, before, time.monotonic()))
                self.assertTrue(keyboard.notify(keyboard.ORIGIN, message(), path))
                self.assertEqual(keyboard.requested(fd, before, time.monotonic()), "keyboard")
                self.assertFalse(keyboard.notify("https://example.org", message(keyboard.MENU), path))
                self.assertTrue(keyboard.notify(keyboard.ORIGIN, message(keyboard.MENU), path))
                self.assertEqual(keyboard.requested(fd, before, time.monotonic()), "menu")
                self.assertFalse(keyboard.requested(fd, before, time.monotonic()))
                self.assertTrue(keyboard.notify(keyboard.ORIGIN, message(), path))
                self.assertFalse(keyboard.requested(fd, before, time.monotonic()+2))
                self.assertTrue(keyboard.notify(keyboard.ORIGIN, message(), path))
                self.assertFalse(keyboard.requested(fd, time.monotonic(), time.monotonic()))
            finally:
                os.close(fd)
            self.assertFalse(keyboard.notify(keyboard.ORIGIN, message(), path))

    def test_reject_other_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"file"
            path.write_bytes(b"untouched")
            link = Path(tmp)/"link"
            link.symlink_to(path)
            for candidate in (path,link):
                self.assertIsNone(keyboard.listen(candidate))
                self.assertFalse(keyboard.notify(keyboard.ORIGIN, message(), candidate))
            self.assertEqual(path.read_bytes(), b"untouched")

    @unittest.skipUnless(os.environ.get("ZOCKO_CHROMIUM"), "set ZOCKO_CHROMIUM for offline Chromium")
    def test_dom(self):
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=os.environ["ZOCKO_CHROMIUM"])
            page = browser.new_page(has_touch=True)
            page.set_default_timeout(3000)
            errors = []
            page.on("pageerror", lambda exc: errors.append(str(exc)))
            page.add_init_script("""
                window.calls = [];
                window.chrome = window.chrome || {};
                window.chrome.runtime = {
                    id:'test', onMessage:{addListener: f => window.receiver=f},
                    sendMessage: async msg => calls.push(msg)
                };
            """ + (EXT / "focus.js").read_text())
            def fixture(req):
                if req.request.url.startswith('https://frame.invalid/'):
                    return req.fulfill(content_type='text/html', body='<input type=password>')
                req.fulfill(content_type='text/html', body="""
                    <input id=name autofocus><input type=email id=email>
                    <textarea></textarea><div id=edit contenteditable><span>edit</span></div>
                    <input type=checkbox><input readonly><input disabled><input inputmode=none>
                    <button>action</button><div id=widget></div><iframe src="https://frame.invalid"></iframe>
                    <input id=low style="position:absolute;top:655px;left:8px">
                    <script>widget.attachShadow({mode:'open'}).innerHTML='<input type=search>';</script>""")
            page.route('**/*', fixture)
            page.goto('https://test.invalid/')
            page.evaluate("""() => {
                window.compare = (id, sameUrl) => {
                    let result;
                    receiver({sameUrl}, {id}, value => result=value);
                    return result;
                };
            }""")
            self.assertTrue(page.evaluate("compare('test', location.href)"))
            self.assertFalse(page.evaluate("compare('test', location.href + 'other')"))
            self.assertIsNone(page.evaluate("compare('other', location.href)"))
            self.assertFalse(page.frames[1].evaluate("window.receiver"))
            page.evaluate("email.focus();email.click()")
            for selector in ('[type=checkbox]','[readonly]','[inputmode=none]','button'):
                page.locator(selector).click()
            self.assertEqual(page.evaluate("calls"), [])
            for i, selector in enumerate(('#name','#name','#email','textarea','#edit span','[type=search]'),1):
                el = page.locator(selector)
                if i % 2:
                    el.click()
                else:
                    el.tap()
                page.wait_for_function('n => calls.length >= n', arg=i)
                self.assertEqual(page.evaluate("calls"), ['show'] * i)
            frame = page.frames[1]
            frame.locator("input").click()
            frame.wait_for_function("calls.length")
            self.assertEqual(frame.evaluate("calls"), ["show"])
            page.locator("#low").click()
            page.wait_for_function("calls.length === 7")
            page.wait_for_function("low.getBoundingClientRect().bottom <= innerHeight*.36")
            self.assertTrue(page.evaluate("document.activeElement===low"))
            page.evaluate("low.blur()")
            page.wait_for_function("document.documentElement.scrollHeight <= innerHeight")
            page.evaluate("dispatchEvent(new KeyboardEvent('keydown',{key:'F10'}))")
            page.keyboard.press("Control+F10")
            self.assertEqual(page.evaluate("calls"), ["show"] * 7)
            page.keyboard.press("F10")
            self.assertEqual(page.evaluate("calls"), ["show"] * 7 + ["menu"])
            page.evaluate("""() => {
                window.importScripts = () => {};
                window.output = [];
                window.tab = {active:true, windowId:1, id:2};
                window.win = {focused:true};
                window.chrome = Object.assign(window.chrome, {
                    runtime: {id:"test", onMessage:{addListener: f => window.listener=f},
                              sendNativeMessage: async (name, data) => {
                      if (!data || typeof data !== 'object' || Array.isArray(data))
                        throw new TypeError('Native messaging requires an object');
                      output.push([name,JSON.stringify(data)]);
                      return true;
                    }},
                    tabs: {get: async () => tab}, windows: {get: async () => win}
                });
                window.call = (message="show") => new Promise(resolve => {
                    if(!listener(message,{id:"test",tab},resolve))resolve(false);
                });
            }""")
            page.add_script_tag(content=(EXT / "worker.js").read_text())
            self.assertFalse(page.evaluate("win.focused=false;call()"))
            self.assertFalse(page.evaluate("win.focused=true;tab.active=false;call()"))
            self.assertTrue(page.evaluate("tab.active=true;call()"))
            self.assertTrue(page.evaluate("call('menu')"))
            self.assertFalse(page.evaluate("call({menu:true})"))
            self.assertEqual(page.evaluate("output"), [
                ["org.zocko.keyboard",keyboard.SHOW.decode("ascii")],
                ["org.zocko.keyboard",keyboard.MENU.decode("ascii")]])
            self.assertEqual(errors, [])
            browser.close()

    @unittest.skipUnless(os.environ.get("ZOCKO_CHROMIUM"), "set ZOCKO_CHROMIUM for offline Chromium")
    def test_same_page(self):
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=os.environ["ZOCKO_CHROMIUM"])
            page = browser.new_page()
            page.set_default_timeout(3000)
            page.add_init_script((EXT / 'page.js').read_text())
            origin = 'https://test.invalid/'
            errors, requests = [], []
            page.on("pageerror", lambda exc: errors.append(str(exc)))

            def fixture(req):
                requests.append((req.request.url, req.request.method, req.request.post_data))
                req.fulfill(content_type='text/html', body="""
                    <base target="_blank">
                    <a href="/news" target="_blank" rel="noopener" id=link>Link</a>
                    <a href="/base" id=base>Base</a>
                    <button id=popup onclick="window.open('/store','_blank','noopener')">Store</button>
                    <button id=named onclick="window.open('/game','game')">Game</button>
                    <button id=login onclick="window.open('/oauth/authorize','auth','popup,width=700')">Login</button>
                    <a href="/stop" id=stop target="_blank" onclick="event.preventDefault()">Cancel</a>
                    <a href="/save" download="test.html" id=save>Save</a>
                    <form method=post action="/script" target="_blank" id=direct>
                      <input name=q value="sample"><button type=button id=client onclick="this.form.submit()">Go</button>
                    </form>
                    <form method=post action="/search" target="_blank">
                      <input name=q value="sample"><button id=post>Search</button>
                      <button id=other formtarget="other" formaction="/other">Other</button>
                    </form>""")

            page.context.route('**/*', fixture)
            page.goto(origin)
            for selector, path in [('link','news'),('base','base'),('popup','store'),('named','game'),
                                   ('client','script'),('post','search'),('other','other')]:
                page.locator('#'+selector).click()
                page.wait_for_url(origin+path)
                self.assertEqual(len(page.context.pages), 1)
                self.assertEqual(len([r for r in requests if r[0] == origin+path]), 1)
            for path in ('script','search','other'):
                self.assertIn((origin+path, 'POST', 'q=sample'), requests)
            page.locator('#stop').click()
            page.wait_for_function("document.querySelector('#stop').target === '_blank'")
            with page.expect_download() as download:
                page.locator('#save').click()
            self.assertEqual(download.value.suggested_filename, 'test.html')
            self.assertEqual(page.url, origin+'other')
            with page.expect_popup() as popup:
                page.locator('#login').click()
            login = popup.value
            login.wait_for_url(origin+'oauth/authorize')
            self.assertTrue(login.evaluate('window.opener !== null'))
            login.evaluate('window.close()')
            page.wait_for_function("document.hasFocus()")
            self.assertEqual(page.url, origin+'other')
            self.assertEqual(errors, [])
            browser.close()

    @unittest.skipUnless(os.environ.get("ZOCKO_CHROMIUM"), "set ZOCKO_CHROMIUM for offline Chromium")
    def test_steam_button(self):
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=os.environ["ZOCKO_CHROMIUM"])
            page = browser.new_page(has_touch=True)
            page.set_default_timeout(3000)
            errors = []
            page.on("pageerror", lambda exc: errors.append(str(exc)))
            page.route("**/*", lambda route: route.fulfill(content_type="text/html", body="""
                <!doctype html><meta charset="utf-8">
                <div id="game_area_purchase">
                  <div class="game_purchase_action">
                    <a href="steam://run/730" id="run">Run</a>
                    <a href="steam://install/730" id="install">Install</a>
                    <a href="javascript:ShowGotSteamModal( 'steam://run/730', 'Example', 'Play' )" id="play">Play</a>
                    <button id="buy" onclick="window.cart=true">Cart</button>
                  </div>
                  <input id="login">
                </div>"""))
            page.goto("https://store.steampowered.com/app/730/Example/")
            page.evaluate("""() => {
                window.calls = [];
                window.chrome = window.chrome || {};
                window.chrome.runtime = {sendMessage: async msg => { calls.push(msg); return true; }};
            }""")
            page.add_script_tag(content=(EXT / "steam.js").read_text())
            host = page.locator("body > div").first
            rect = host.bounding_box()
            self.assertGreaterEqual(rect["height"], 44)
            self.assertLessEqual(rect["y"] + rect["height"], page.locator("#run").bounding_box()["y"])
            page.keyboard.press("Tab")
            page.keyboard.press("Enter")
            page.mouse.click(rect["x"]+60, rect["y"]+26)
            page.touchscreen.tap(rect["x"]+60, rect["y"]+26)
            self.assertEqual(page.evaluate("calls"), [{"steam":"730"}] * 3)
            for control in ("run","install","play","buy","login"):
                page.locator("#"+control).click()
            self.assertTrue(page.evaluate("window.cart"))
            self.assertTrue(page.evaluate("document.activeElement.id === 'login'"))
            self.assertEqual(page.evaluate("calls"), [{"steam":"730"}] * 6)
            page.evaluate("history.pushState(null, '', '/login/')")
            self.assertFalse(host.is_visible())
            page.evaluate("history.pushState(null, '', '/app/730/Example/')")
            self.assertTrue(host.is_visible())
            for _ in range(5):
                page.keyboard.press("Shift+Tab")
            page.keyboard.press("Enter")
            self.assertEqual(page.locator("body > div").count(), 1)
            self.assertEqual(errors, [])
            browser.close()


if __name__ == "__main__":
    unittest.main()
