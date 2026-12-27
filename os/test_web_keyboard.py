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
                self.assertTrue(keyboard.requested(fd, before, time.monotonic()))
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
                window.chrome.runtime = {sendMessage: async msg => calls.push(msg)};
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
            page.set_viewport_size({"width":1280, "height":320})
            page.wait_for_function("low.getBoundingClientRect().bottom <= innerHeight")
            self.assertTrue(page.evaluate("document.activeElement===low"))
            page.evaluate("""() => {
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
                window.call = () => new Promise(resolve => {
                    if(!listener("show",{id:"test",tab},resolve))resolve(false);
                });
            }""")
            page.add_script_tag(content=(EXT / "worker.js").read_text())
            self.assertFalse(page.evaluate("win.focused=false;call()"))
            self.assertFalse(page.evaluate("win.focused=true;tab.active=false;call()"))
            self.assertTrue(page.evaluate("tab.active=true;call()"))
            self.assertEqual(page.evaluate("output"), [["org.zocko.keyboard",keyboard.SHOW.decode("ascii")]])
            self.assertEqual(errors, [])
            browser.close()


if __name__ == "__main__":
    unittest.main()
