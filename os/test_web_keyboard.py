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
    def _xbox_dialog_origin(self, page, requested):
        # Chrome may upgrade HTTP to HTTPS before the offline route runs.
        # Only the exact secure origin may activate the Xbox controls.
        resolved = page.evaluate("location.origin")
        if requested == "http://www.xbox.com/play":
            self.assertIn(resolved, ("http://www.xbox.com", "https://www.xbox.com"))
            return resolved == "https://www.xbox.com"
        self.assertNotEqual(resolved, "https://www.xbox.com")
        return False

    def test_live_hint_is_local_window_bound_and_keyboard_wins(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"fifo"
            fd = keyboard.listen(path)
            self.addCleanup(os.close, fd)
            since = time.monotonic()
            self.assertFalse(keyboard.notify(keyboard.ORIGIN, message(b'{"game":true}'), path, target=8))
            self.assertFalse(keyboard.notify(keyboard.ORIGIN, message(b'{"remote":true}'), path, target=8))
            for kind,mode in ((b"g","playing"), (b"r","remote-setup")):
                for target, expected in ((None,None), (7,None), (8,mode)):
                    self.assertTrue(keyboard._post(kind, 8, path))
                    self.assertEqual(keyboard.requested(fd, since, target=target), expected)
                keyboard._post(kind, 8, path, stamp=since-2)
                self.assertIsNone(keyboard.requested(fd, since, target=8))
                for action,name in ((b"k","keyboard"),(b"m","menu"),(b"h","hide")):
                    for order in ((action,kind), (kind,action)):
                        for item in order:
                            keyboard._post(item, 8, path)
                        self.assertEqual(keyboard.requested(fd, since, target=8), name)
            keyboard._post(b"r", 8, path)
            keyboard._post(b"g", 8, path)
            self.assertEqual(keyboard.requested(fd, since, target=8), "playing")

    def test_auto_hide_preserves_fresh_mode_for_the_same_window(self):
        from browser_bar import Navigation
        read, write = os.pipe()
        self.addCleanup(os.close, read)
        self.addCleanup(os.close, write)
        nav = Navigation(main_stream=True)
        nav.automatic = True

        def batch(*items):
            os.write(write, b"".join(keyboard.STAMP.pack(*item) for item in items))
            return keyboard.requested(read, 10, 10.8, target=8, defer_mode=nav.defer_mode)

        hide = (b"h",10.7,8)
        for kind,mode in ((b"g","playing"), (b"r","remote-setup")):
            hint = (kind,10.2,8)
            for block in ((hide,hint), (hint,hide)):
                self.assertEqual(batch(*block), "hide")
                self.assertEqual(nav.after_auto_hide(8,10.9), mode)
                self.assertIsNone(nav.after_auto_hide(8,10.9))
            self.assertIsNone(batch(hint))
            self.assertEqual(batch(hide), "hide")
            self.assertEqual(nav.after_auto_hide(8,10.9), mode)
            self.assertEqual(batch(hint,hide), "hide")
            self.assertIsNone(nav.after_auto_hide(8,11.3))  # Age from hint, not hide.
            self.assertEqual(batch((kind,10.2,9),hide), "hide")
            self.assertIsNone(nav.after_auto_hide(8,10.9))
            self.assertEqual(batch(hint,(b"m",10.7,8)), "menu")
            self.assertIsNone(nav.after_auto_hide(8,10.9))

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
        origins = {'https://login.live.com/*','https://account.live.com/*',
                   'https://login.microsoftonline.com/*','https://account.xbox.com/*'}
        self.assertEqual(set(page['exclude_matches']), origins | {'https://luna.amazon.de/*','https://luna.amazon.com/*'})
        frames = next(s for s in manifest['content_scripts'] if s.get('all_frames') and 'page.js' in s['js'])
        self.assertEqual(set(frames['matches']), origins)
        self.assertEqual(frames['world'], 'MAIN')
        self.assertEqual(frames['run_at'], 'document_start')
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

    @staticmethod
    def _mock_keyboard(page):
        page.add_init_script("""
            window.calls = [];
            window.auth = 0;
            window.googleMail = [];
            window.park = [];
            for(const name of ['zocko-pad-park','zocko-pad-resume','zocko-dialog-park','zocko-dialog-resume'])
                window.addEventListener(name, () => park.push(name));
            window.hides = 0;
            window.accept = true;
            window.confirmations = [];
            window.ask = (msg, id='test') => {
                let result;
                receiver(msg, {id}, value => result=value);
                return result;
            };
            window.chrome = window.chrome || {};
            window.chrome.runtime = {
                id:'test', onMessage:{addListener: f => window.receiver=f},
                sendMessage: async msg => {
                    if(msg==='auth'){ ++window.auth; return ask('confirmLogin'); }
                    if(msg==='hide'){ ++window.hides; return true; }
                    calls.push(msg);
                    if(msg!=='show')return true;
                    window.beforeConfirm?.();
                    const confirmed=ask('confirmField');
                    googleMail.push(ask('confirmGoogleMail'));
                    confirmations.push([ask('confirmField','other'),confirmed]);
                    return confirmed && window.accept;
                }
            };
        """ + (EXT / "focus.js").read_text())

    @unittest.skipUnless(os.environ.get("ZOCKO_CHROMIUM"), "set ZOCKO_CHROMIUM for offline Chromium")
    def test_remote_play_handoff_after_login_and_return_to_setup(self):
        """Local canvas stream at an intercepted URL. No Xbox or login service."""
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=os.environ["ZOCKO_CHROMIUM"])
            page = browser.new_page(viewport={"width":960,"height":540})
            page.set_default_timeout(3500)
            page.route("**/*", lambda route: route.fulfill(content_type="text/html", body="""
                <!doctype html><body style="margin:0">
                <input type=password><video width=960 height=500 autoplay muted></video>"""))
            page.goto("https://www.xbox.com/de-DE/remoteplay?test=private")
            page.evaluate("""() => {
                window.modes=[];
                window.chrome=window.chrome||{};
                chrome.runtime={sendMessage:async msg=>{modes.push(msg.remote);return true}};
                document.querySelector('input').focus();
            }""")
            page.add_script_tag(path=ROOT / "stream-tab/quality.js")
            page.wait_for_function("modes[0]==='setup'")
            page.evaluate("""() => {
                const v=document.querySelector('video'),canvas=document.createElement('canvas');
                const ctx=canvas.getContext('2d');
                v.srcObject=canvas.captureStream(20);
                window.draw=setInterval(()=>ctx.fillRect(0,0,100,100),50);
                return v.play();
            }""")
            page.wait_for_function("document.querySelector('video').getVideoPlaybackQuality().totalVideoFrames>=8")
            self.assertEqual(page.evaluate("modes"), ["setup"])
            page.evaluate("document.querySelector('input').blur()")
            page.wait_for_function("modes[1]==='playing'")
            page.evaluate("""() => {
                clearInterval(draw);
                const v=document.querySelector('video');
                v.srcObject.getTracks().forEach(t=>t.stop());
                v.remove();
            }""")
            page.wait_for_function("modes.length>=3")
            self.assertEqual(page.evaluate("modes"), ["setup","playing","setup"])
            browser.close()

    @unittest.skipUnless(os.environ.get("ZOCKO_CHROMIUM"), "set ZOCKO_CHROMIUM for offline Chromium")
    def test_login_redirect_autofocus_and_nested_password(self):
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=os.environ["ZOCKO_CHROMIUM"])
            page = browser.new_page()
            page.set_default_timeout(3500)
            self._mock_keyboard(page)
            errors = []
            page.on("pageerror", lambda exc: errors.append(str(exc)))
            def fixture(route):
                url = route.request.url
                if url.endswith("/launch"):
                    return route.fulfill(content_type="text/html", body="""
                        <iframe src="https://connect.ubisoft.com/embedded"></iframe>""")
                if url.endswith("/embedded"):
                    return route.fulfill(content_type="text/html", body="""
                        <input type=password><input id=code autocomplete=one-time-code>""")
                route.fulfill(content_type="text/html", body="""
                    <input type=email autocomplete=webauthn autofocus>
                    <input type=password><input id=ghost type=password style="opacity:0">
                    <input id=search type=search><input id=name autocomplete="username webauthn">""")
            page.route("**/*", fixture)
            for url in ("https://login.live.com.invalid/", "http://login.live.com/",
                        "https://www.amazon.de/cart", "https://connect.ubisoft.com:8443/"):
                page.goto(url)
                # Chrome can upgrade a navigation through HSTS before
                # Playwright's offline handler sees it. Only the exact
                # secure login origin may auto-open the keyboard.
                origin = page.evaluate("location.origin")
                if url == "http://login.live.com/":
                    self.assertIn(origin, ("http://login.live.com", "https://login.live.com"))
                else:
                    self.assertNotEqual(origin, "https://login.live.com")
                page.wait_for_function("document.activeElement.type==='email'")
                if origin == "https://login.live.com":
                    page.wait_for_function("calls.length===1")
                    self.assertEqual(page.evaluate("[calls,confirmations]"), [["show"], [[None, True]]])
                else:
                    page.wait_for_timeout(140)
                    self.assertEqual(page.evaluate("calls"), [], url)
            for url in ("https://login.live.com/", "https://www.amazon.de/ap/signin",
                        "https://connect.ubisoft.com/#/login/"):
                page.goto(url)
                page.wait_for_function("calls.length===1")
                page.evaluate("document.querySelector('[type=password]').focus()")
                page.wait_for_function("calls.length===2")
                page.evaluate("ghost.focus()")
                page.wait_for_function("hides===1")
                page.evaluate("document.querySelector('#search').focus()")
                page.wait_for_timeout(80)
                self.assertEqual(page.evaluate("calls"), ["show", "show"])
                page.evaluate("document.getElementById('name').focus()")
                page.wait_for_function("calls.length===3")
                self.assertEqual(page.evaluate("confirmations"), [[None, True]] * 3)
            page.goto("https://play.xbox.com/launch")
            frame = page.frames[1]
            page.keyboard.down("Tab")
            frame.wait_for_function("document.hasFocus() && document.activeElement?.type==='password'")
            page.keyboard.up("Tab")
            frame.wait_for_function("calls.length===1")
            page.keyboard.press("Tab")
            frame.wait_for_function("calls.length===2")
            self.assertEqual(page.evaluate("calls"), [])
            self.assertEqual(frame.evaluate("confirmations"), [[None, True]] * 2)
            self.assertEqual(errors, [])
            browser.close()

    @unittest.skipUnless(os.environ.get("ZOCKO_CHROMIUM"), "set ZOCKO_CHROMIUM for offline Chromium")
    def test_xbox_info_dialog_escape_and_account_navigation(self):
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=os.environ["ZOCKO_CHROMIUM"])
            page = browser.new_page()
            page.set_default_timeout(4500)
            self._mock_keyboard(page)
            page.route("**/*", lambda route: route.fulfill(content_type="text/html", body="""
                <button id=notice onclick="info.showModal()">Hinweis</button>
                <dialog id=info><button>OK</button></dialog>
                <div id=other hidden role=alertdialog aria-modal=true><button>Zurück</button></div>
                <input type=password>"""))
            for url in ("http://www.xbox.com/play","https://www.xbox.com.invalid/play",
                        "https://play.xbox.com:444/play","https://unrelated.invalid/"):
                page.goto(url)
                page.click("#notice")
                trusted = self._xbox_dialog_origin(page, url)
                self.assertEqual(page.evaluate("ask('confirmDialog')"), trusted, page.url)
                if not trusted:
                    self.assertEqual(page.evaluate("calls"), [])
            for url in ("https://www.xbox.com/de-DE/play","https://play.xbox.com/"):
                page.goto(url)
                page.click("#notice")
                page.wait_for_function("calls.length>0")
                self.assertEqual(page.evaluate("[calls,ask('confirmDialog'),ask('confirmDismissed')]"),
                                 [["dialog"],True,False])
                page.keyboard.press("Escape")
                page.wait_for_function("calls.length===2")
                self.assertTrue(page.evaluate("ask('confirmDismissed')"))
                page.evaluate("other.hidden=false")
                page.wait_for_function("calls.length===3")
                page.evaluate("other.remove()")
                page.wait_for_function("calls.length===4")
                self.assertEqual(page.evaluate("calls"), ["dialog","dismissed"]*2)
                self.assertEqual(page.evaluate("park"), ["zocko-dialog-park","zocko-dialog-resume"]*2)
            for url in ("https://account.microsoft.com","https://support.xbox.com",
                        "https://www.microsoft.com","https://privacy.microsoft.com",
                        "https://support.microsoft.com"):
                page.goto(url + "/")
                page.wait_for_function("auth===1")
                page.locator("input").focus()
                page.wait_for_timeout(120)
                self.assertEqual(page.evaluate("calls"), [])  # No automatic keyboard.
            page.goto("https://account.microsoft.com.invalid/")
            self.assertFalse(page.evaluate("ask('confirmLogin')"))
            browser.close()

    def test_xbox_banner_pointer_and_controller_choices(self):
        from browser_bar import Navigation, Overlay
        nav = Navigation(main_stream=True)
        nav.game = True
        self.assertTrue(nav.modal(True))
        self.assertFalse(nav.locked(False))
        self.assertEqual(nav.route("ok", []), "click")
        self.assertEqual(nav.route("next", []), "Tab")
        self.assertEqual(nav.route("ok", []), "Return")
        overlay = Overlay()
        overlay.show(1)
        overlay.update(1.1, (100, 240), 80, dialog=True)
        self.assertTrue(overlay.until)
        for now in (1.2, 1.6):
            overlay.update(now, (100, 1), 80, dialog=True)
            self.assertFalse(overlay.until)
        self.assertTrue(nav.modal(False))
        self.assertTrue(nav.locked(False))
        self.assertIsNone(nav.route("ok", []))

    @unittest.skipUnless(os.environ.get("ZOCKO_CHROMIUM"), "set ZOCKO_CHROMIUM for offline Chromium")
    def test_xbox_nonmodal_cookie_banner_never_makes_a_choice(self):
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=os.environ["ZOCKO_CHROMIUM"])
            page = browser.new_page()
            page.set_default_timeout(4500)
            self._mock_keyboard(page)
            page.route("**/*", lambda route: route.fulfill(content_type="text/html", body="""
                <style>.masked{display:none}</style>
                <div id=catalogue></div><div id=holder><div id=cookie-banner></div></div>
                <div role=dialog><button>Chat</button></div>
                <script>
                  window.choices = [];
                  window.banner = document.getElementById('cookie-banner');
                  window.mount = () => {
                    for(let n=0;n<200;n++) catalogue.appendChild(document.createElement('article'));
                    banner.innerHTML = '<div id=wcpConsentBannerCtrl style="position:fixed;top:0">' +
                      '<button>Akzeptieren</button><button>Ablehnen</button></div>';
                    banner.onclick = e => { choices.push(e.target.textContent); banner.style.display='none'; };
                  };
                </script>"""))
            for url in ("https://www.xbox.com.invalid/play", "http://www.xbox.com/play"):
                page.goto(url)
                page.evaluate("mount()")
                self.assertEqual(page.evaluate("ask('confirmDialog')"),
                                 self._xbox_dialog_origin(page, url), page.url)
            for url in ("https://www.xbox.com/de-DE/play", "https://play.xbox.com/"):
                page.goto(url)
                self.assertFalse(page.evaluate("ask('confirmDialog')"))  # Empty holder, unfocused chat.
                page.evaluate("banner.hidden=true;mount()")
                self.assertFalse(page.evaluate("ask('confirmDialog')"))
                page.evaluate("banner.hidden=false")
                page.wait_for_function("calls.length===1")
                self.assertEqual(page.evaluate("[calls,choices,document.activeElement===document.body,ask('confirmDialog')]"),
                                 [["dialog"],[],True,True])
                page.get_by_text("Ablehnen").click()
                page.wait_for_function("calls.length===2")
                self.assertEqual(page.evaluate("[choices,ask('confirmDismissed')]"), [["Ablehnen"],True])
                page.evaluate("banner.style.display=''")
                page.wait_for_function("calls.length===3")
                page.evaluate("banner.replaceChildren()")
                page.wait_for_function("calls.length===4")
                self.assertEqual(page.evaluate("calls"), ["dialog","dismissed"]*2)
                self.assertEqual(page.evaluate("park"), ["zocko-dialog-park","zocko-dialog-resume"]*2)
                # The holder is outside the banner. Showing or hiding only it
                # must switch controls without a focus event or a new button.
                page.evaluate("holder.hidden=true;mount()")
                page.wait_for_timeout(220)
                self.assertEqual(page.evaluate("calls.length"), 4)
                for count, change in enumerate(("holder.hidden=false", "holder.className='masked'",
                                                "holder.className=''", "holder.style.display='none'"), 5):
                    page.evaluate(change)
                    page.wait_for_function(f"calls.length==={count}")
                self.assertEqual(page.evaluate("calls"), ["dialog","dismissed"]*4)
                self.assertEqual(page.evaluate("park"), ["zocko-dialog-park","zocko-dialog-resume"]*4)
                self.assertEqual(page.evaluate("choices"), ["Ablehnen"])
            browser.close()

    def _mock_identity_pad(self, page):
        self._mock_keyboard(page)
        page.add_init_script("""
            window.pad = {id:'Pad', index:1, connected:true, mapping:'standard',
                axes:[1,0],buttons:[{pressed:true,value:1}]};
            navigator.getGamepads = () => [null,pad,null,null];
            window.quiet = () => {
                const p = navigator.getGamepads()[1];
                return p.connected && p.index===1 && !p.buttons[0].pressed && !p.axes[0];
            };
        """ + (EXT / 'page.js').read_text())

    @unittest.skipUnless(os.environ.get("ZOCKO_CHROMIUM"), "set ZOCKO_CHROMIUM for offline Chromium")
    def test_microsoft_six_box_keyboard_focus_and_gamepad(self):
        """An offline form advances its own focus. Only count events, never collect a code."""
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=os.environ["ZOCKO_CHROMIUM"])
            page = browser.new_page()
            page.set_default_timeout(5000)
            self._mock_identity_pad(page)
            errors = []
            page.on("pageerror", lambda exc: errors.append(str(exc)))
            def fixture(route):
                if route.request.url == "https://www.xbox.com/play":
                    return route.fulfill(content_type="text/html", body="""
                        <iframe width=600 height=250 src="https://login.microsoftonline.com/step"></iframe>""")
                cell = 'type=number inputmode=numeric' if route.request.url.endswith('/step') else 'maxlength=1'
                route.fulfill(content_type="text/html", body="""
                    <form><div role=group>""" + ('<input style="width:28px" '+cell+'>' )*6 + """</div>
                    <button id=done type=button>Done</button></form>
                    <script>
                      window.reads=window.writes=window.sent=window.edits=window.leaks=0;
                      Object.defineProperty(HTMLInputElement.prototype,'value',{
                        get(){++reads;return '';},set(){++writes}
                      });
                      const form=document.querySelector('form');
                      form.onsubmit=e=>{e.preventDefault();++sent};
                      window.boxes=Array.from(document.querySelectorAll('input'));
                      form.oninput=e=>{
                        if(!quiet())++leaks;
                        const next=boxes[++edits];
                        if(!next)return;
                        if(edits===3){
                          e.target.blur();
                          setTimeout(()=>{if(!quiet())++leaks;next.focus()},120);
                        }else next.focus();
                      };
                    </script>""")
            page.route("**/*", fixture)
            for url in ("https://login.live.com/", "https://www.xbox.com/play"):
                page.goto(url)
                frame = page.frames[-1]
                self.assertTrue(frame.evaluate("boxes[0].focus(); quiet()"))
                frame.wait_for_function("park.includes('zocko-pad-park')")
                if frame != page.main_frame:
                    page.evaluate("ask('frameTyping')")
                for n in range(6):
                    frame.wait_for_function(f"document.activeElement===boxes[{n}]")
                    self.assertTrue(frame.evaluate("quiet()"))
                    self.assertTrue(page.evaluate("quiet()"))
                    page.keyboard.press("0")
                frame.wait_for_timeout(750)
                self.assertEqual(frame.evaluate("[edits,reads,writes,sent,leaks,calls,hides,quiet()]"),
                                 [6,0,0,0,0,["show"],0,True])
                frame.evaluate("done.focus()")
                frame.wait_for_function("hides===1")
                self.assertEqual(frame.evaluate("park"), ["zocko-pad-park","zocko-pad-resume"])
                self.assertTrue(frame.evaluate("quiet()"))
                frame.evaluate("pad.axes[0]=0;pad.buttons[0].pressed=false;quiet()")
                self.assertFalse(frame.evaluate("pad.axes[0]=1;pad.buttons[0].pressed=true;quiet()"))
            self.assertEqual(errors, [])
            browser.close()

    @unittest.skipUnless(os.environ.get("ZOCKO_CHROMIUM"), "set ZOCKO_CHROMIUM for offline Chromium")
    def test_microsoft_manual_keyboard_guard(self):
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=os.environ["ZOCKO_CHROMIUM"])
            page = browser.new_page()
            page.set_default_timeout(4500)
            self._mock_identity_pad(page)
            def fixture(route):
                if route.request.url == "https://www.xbox.com/play":
                    return route.fulfill(content_type="text/html", body="""
                        <iframe src="https://login.microsoftonline.com/step"></iframe>""")
                route.fulfill(content_type="text/html", body="""
                    <input id=mail type=email><input id=cell maxlength=1><button id=done>Done</button>
                    <script>window.accept=false; window.edits=0; cell.oninput=()=>++edits</script>""")
            page.route("**/*", fixture)
            page.goto("https://login.live.com.invalid/")
            self.assertFalse(page.evaluate("cell.focus();quiet()"))
            page.goto("https://account.live.com/")
            self.assertTrue(page.evaluate("mail.focus();quiet()"))
            self.assertTrue(page.evaluate("cell.focus();quiet()"))
            page.wait_for_timeout(800)
            self.assertEqual(page.evaluate("[park,quiet()]"), [[], True])
            page.keyboard.press("0")
            self.assertEqual(page.evaluate("edits"), 1)
            page.goto("https://www.xbox.com/play")
            frame = page.frames[1]
            self.assertTrue(frame.evaluate("cell.focus();quiet()"))
            frame.wait_for_function("calls.filter(c=>c==='show').length===2")
            self.assertTrue(page.evaluate("ask('frameTyping');quiet()"))
            frame.evaluate("done.focus()")
            frame.wait_for_function("calls.includes('frameDone')")
            self.assertEqual(frame.evaluate("[park,hides]"), [[], 0])
            page.evaluate("ask('frameDone');pad.axes[0]=0;pad.buttons[0].pressed=false;quiet()")
            self.assertFalse(page.evaluate("pad.axes[0]=1;pad.buttons[0].pressed=true;quiet()"))
            browser.close()

    @unittest.skipUnless(os.environ.get("ZOCKO_CHROMIUM"), "set ZOCKO_CHROMIUM for offline Chromium")
    def test_xbox_keyboard_owns_the_pad_and_keeps_its_slot(self):
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=os.environ["ZOCKO_CHROMIUM"])
            page = browser.new_page()
            page.set_default_timeout(6000)
            self._mock_keyboard(page)
            page.add_init_script("""
                window.pad = {id:'Pad', index:1, connected:true, mapping:'standard',
                    axes:[1,0],buttons:[{pressed:true,value:1}]};
                navigator.getGamepads = () => [null,pad,null,null];
                window.sample = () => {
                    const p = navigator.getGamepads()[1];
                    return [p.index,p.connected,p.axes[0],p.buttons[0].pressed];
                };
            """ + (EXT / 'page.js').read_text())
            page.route("**/*", lambda route: route.fulfill(content_type="text/html", body="""
                <input type=search><button onclick="info.showModal()">Info</button>
                <dialog id=info><button>OK</button></dialog>
                <iframe src="about:blank"></iframe>"""))
            page.goto("https://play.xbox.com/")
            active, quiet = [1,True,1,True], [1,True,0,False]
            self.assertEqual(page.evaluate("sample()"),active)
            page.locator("input").click()
            page.wait_for_function("park.includes('zocko-pad-park')")
            self.assertEqual(page.evaluate("sample()"),quiet)
            page.locator("body > button").click()
            page.wait_for_function("park.includes('zocko-dialog-park') && park.includes('zocko-pad-resume')")
            self.assertEqual(page.evaluate("sample()"),quiet)
            page.keyboard.press("Escape")
            page.wait_for_function("park.includes('zocko-dialog-resume')")
            self.assertEqual(page.evaluate("sample()"),quiet)  # dismissal is still held
            page.evaluate("pad.axes[0]=0;pad.buttons[0].pressed=false;sample()")
            self.assertEqual(page.evaluate("pad.axes[0]=1;pad.buttons[0].pressed=true;sample()"),active)
            page.evaluate("document.querySelector('iframe').focus(); ask('frameTyping')")
            self.assertEqual(page.evaluate("sample()"),quiet)
            page.evaluate("document.querySelector('iframe').remove()")
            page.wait_for_function("document.hasFocus()")
            page.wait_for_timeout(550)
            self.assertFalse(page.evaluate("sample()[3]"))
            page.evaluate("pad.axes[0]=0;pad.buttons[0].pressed=false;sample()")
            self.assertEqual(page.evaluate("pad.axes[0]=1;pad.buttons[0].pressed=true;sample()"),active)
            browser.close()

    @unittest.skipUnless(os.environ.get("ZOCKO_CHROMIUM"), "set ZOCKO_CHROMIUM for offline Chromium")
    def test_numeric_login_groups_and_single_field_are_origin_bound(self):
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=os.environ["ZOCKO_CHROMIUM"])
            page = browser.new_page()
            page.set_default_timeout(4000)
            self._mock_identity_pad(page)
            def fixture(route):
                count = 8 if route.request.url.endswith("eight") else 4
                route.fulfill(content_type="text/html", body="""
                    <fieldset>""" + '<input type=tel style="width:28px">' * count + """</fieldset>
                    <input id=single inputmode=numeric maxlength=6>
                    <input id=phone type=tel><button id=done>Done</button>
                    <script>
                      window.reads=window.writes=0;
                      Object.defineProperty(HTMLInputElement.prototype,'value',{
                        get(){++reads;return '';},set(){++writes}
                      });
                      window.cells=Array.from(document.querySelectorAll('fieldset input'));
                    </script>""")
            page.route("**/*", fixture)
            for url in ("https://login.live.com/eight", "https://www.amazon.de/ap/mfa",
                        "https://www.amazon.com/ap/cvf/eight"):
                page.goto(url)
                page.evaluate("phone.focus()")
                page.wait_for_timeout(100)
                self.assertEqual(page.evaluate("calls"), [])
                self.assertTrue(page.evaluate("cells[0].focus(); quiet()"))
                page.wait_for_function("park.includes('zocko-pad-park')")
                for n in range(1, page.evaluate("cells.length")):
                    self.assertTrue(page.evaluate(f"cells[{n}].focus();quiet()"))
                    page.wait_for_timeout(35)
                self.assertEqual(page.evaluate("[calls,hides]"), [["show"],0])
                page.evaluate("single.focus()")
                page.wait_for_function("calls.length===2")
                page.evaluate("done.focus()")
                page.wait_for_function("hides===1")
                self.assertEqual(page.evaluate("[reads,writes,calls]"), [0,0,["show","show"]])
            for url in ("https://login.live.com.invalid/eight", "https://www.amazon.de/cart",
                        "https://www.amazon.com/ap/mfa-invalid"):
                page.goto(url)
                self.assertFalse(page.evaluate("cells[0].focus();quiet()"))
                self.assertFalse(page.evaluate("single.focus();quiet()"))
                page.wait_for_timeout(120)
                self.assertEqual(page.evaluate("[calls,reads,writes]"), [[],0,0])
            browser.close()

    @unittest.skipUnless(os.environ.get("ZOCKO_CHROMIUM"), "set ZOCKO_CHROMIUM for offline Chromium")
    def test_google_on_microsoft_mail_escape_and_next_without_field_access(self):
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=os.environ["ZOCKO_CHROMIUM"])
            page = browser.new_page()
            page.set_default_timeout(4500)
            self._mock_keyboard(page.context)
            def fixture(route):
                if route.request.url.endswith("/embed"):
                    return route.fulfill(content_type="text/html", body="""
                        <iframe src="https://accounts.google.com/"></iframe>""")
                route.fulfill(content_type="text/html", body="""
                    <form><input type=email autocomplete="username webauthn">
                    <button id=next type=button>Next</button><input id=secret type=password></form>
                    <script>
                    window.reads=window.actions=0;
                    const mail=document.querySelector('input');
                    Object.defineProperty(mail,'value',{get(){++reads;return ''}});
                    next.addEventListener('click',()=>{++actions;secret.focus()});
                    document.querySelector('form').onsubmit=e=>{++actions;e.preventDefault()};
                    </script>""")
            page.route("**/*", fixture)
            for url in ("https://accounts.google.com/","https://account.microsoft.com/embed"):
                page.goto(url)
                frame = page.frames[-1]
                frame.locator("input[type=email]").focus()
                frame.wait_for_function("park.length===1")
                self.assertEqual(frame.evaluate("[googleMail,park]"), [[True],["zocko-pad-park"]])
                page.keyboard.press("Escape")
                self.assertEqual(frame.evaluate("[actions,reads,document.activeElement.type]"), [0,0,"email"])
                frame.locator("#next").click()
                frame.wait_for_function("googleMail.length===2")
                self.assertEqual(frame.evaluate("[actions,reads,googleMail]"), [1,0,[True,False]])
                frame.locator("#secret").blur()
                frame.wait_for_function("park.includes('zocko-pad-resume')")
            page.goto("https://other.invalid/embed")
            frame = page.frames[-1]
            frame.locator("input[type=email]").focus()
            frame.wait_for_function("googleMail.length===1")
            self.assertEqual(frame.evaluate("googleMail"), [False])
            browser.close()

    @unittest.skipUnless(os.environ.get("ZOCKO_CHROMIUM"), "set ZOCKO_CHROMIUM for offline Chromium")
    def test_xbox_google_chooser_redirect_and_popup(self):
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=os.environ["ZOCKO_CHROMIUM"])
            page = browser.new_page()
            ctx = page.context
            ctx.set_default_timeout(4500)
            self._mock_keyboard(ctx)
            ctx.add_init_script((EXT / 'page.js').read_text())
            def fixture(route):
                if route.request.url.endswith('/embed'):
                    return route.fulfill(content_type="text/html", body="""
                        <iframe src="https://accounts.google.com/AccountChooser"></iframe>""")
                if route.request.url == "https://login.live.com/":
                    body = """<button onclick="window.open('https://accounts.google.com/AccountChooser',
                        'signin','popup,width=700')">Login</button>"""
                else:
                    body = """<button onclick="mail.focus()">Account</button>
                        <input id=mail type=email>
                        <input id=secret type=password style="opacity:0">
                        <input id=otp autocomplete=one-time-code inputmode=numeric>"""
                route.fulfill(content_type="text/html", body=body)
            ctx.route("**/*", fixture)
            for origin in ['http://accounts.google.com','https://accounts.google.com.example.org',
                           'https://accounts.google.com:8443']:
                page.goto(origin+'/')
                page.evaluate('mail.focus()')
                page.wait_for_timeout(90)
                self.assertEqual(page.evaluate('[auth,calls,ask("confirmLogin")]'), [0,[],False])
            for origin, expected in [('https://www.xbox.com',True), ('https://unrelated.invalid',False)]:
                page.goto(origin+'/embed')
                frame = page.frames[1]
                frame.locator('button').focus()
                frame.wait_for_function('document.hasFocus()')
                self.assertEqual(frame.evaluate('ask("confirmLogin")'), expected)
                self.assertEqual(frame.evaluate('auth'), int(expected))
            def exercise(chooser):
                chooser.wait_for_function('auth===1')
                self.assertEqual(chooser.evaluate('calls'), [])
                chooser.keyboard.press('Tab')
                chooser.keyboard.press('Enter')
                chooser.wait_for_function('calls.length===1')
                chooser.evaluate("secret.focus();setTimeout(()=>secret.style.opacity='1',140)")
                chooser.wait_for_function('calls.length===2')
                chooser.keyboard.press('Tab')
                chooser.wait_for_function('calls.length===3')
                self.assertEqual(chooser.evaluate('[auth,calls,confirmations]'), [1,['show']*3,[[None,True]]*3])
            page.goto('https://accounts.google.com/AccountChooser')
            exercise(page)
            page.goto('https://login.live.com/')
            page.wait_for_function('auth===1')
            with page.expect_popup() as popup:
                page.locator('button').click()
            chooser = popup.value
            chooser.wait_for_url('https://accounts.google.com/AccountChooser')
            self.assertTrue(chooser.evaluate('window.opener !== null'))
            exercise(chooser)
            chooser.close()
            page.wait_for_function('document.hasFocus()')
            self.assertEqual(page.evaluate('calls'), [])
            browser.close()

    @unittest.skipUnless(os.environ.get("ZOCKO_CHROMIUM"), "set ZOCKO_CHROMIUM for offline Chromium")
    def test_xbox_login_steps_and_frame_handoff(self):
        """Only local empty controls. No form submission, network or credentials."""
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=os.environ["ZOCKO_CHROMIUM"])
            page = browser.new_page()
            page.set_default_timeout(3500)
            self._mock_keyboard(page)
            errors = []
            page.on("pageerror", lambda exc: errors.append(str(exc)))

            def fixture(route):
                if route.request.url == "https://www.xbox.com/play":
                    return route.fulfill(content_type="text/html", body="""
                        <button id=outside>Back</button>
                        <iframe src="https://login.microsoftonline.com/step"></iframe>""")
                route.fulfill(content_type="text/html", body="""
                    <script>
                      window.reads=0;
                      Object.defineProperty(HTMLInputElement.prototype,'value',{
                        get(){++window.reads;return '';}
                      });
                    </script>
                    <input id=mail type=email>
                    <div style="height:300px">
                      <button id=next onmousedown="event.preventDefault();secret.focus()">Next</button>
                      <input type=password id=secret style="opacity:0">
                      <input id=other inputmode=email>
                    </div>""")
            page.route("**/*", fixture)
            page.goto("https://login.live.com/step")
            page.evaluate("mail.focus()")
            page.wait_for_function("calls.length===1")
            # A transient refocus after the original gesture expires must
            # not reset the controller keyboard. A deliberate click still can.
            page.wait_for_timeout(720)
            page.evaluate("mail.blur(); mail.focus()")
            page.wait_for_timeout(150)
            self.assertEqual(page.evaluate("[calls,hides]"), [["show"], 0])
            page.locator("#mail").click()
            page.wait_for_function("calls.length===2")
            # The next step gets focus before its entrance animation finishes.
            page.locator("#next").click()
            page.wait_for_function("document.activeElement===secret")
            page.wait_for_timeout(180)
            self.assertEqual(page.evaluate("[calls.length,hides]"), [2, 0])
            page.evaluate("secret.style.opacity='1'")
            page.wait_for_function("calls.length===3")
            self.assertEqual(page.evaluate("[confirmations,reads,hides]"), [[[None, True]]*3, 0, 0])
            # A real blur followed by a fresh visit to that same control
            # must work even before the previous transition timer expires.
            page.evaluate("secret.blur()")
            page.wait_for_function("hides===1")
            page.evaluate("secret.focus()")
            page.wait_for_function("calls.length===4")
            page.evaluate("other.style.opacity='0'")
            page.keyboard.press("Tab")
            page.wait_for_function("document.activeElement===other")
            page.wait_for_timeout(160)
            self.assertEqual(page.evaluate("calls.length"), 4)
            page.evaluate("other.style.opacity='1'")
            page.wait_for_function("calls.length===5")
            self.assertEqual(page.evaluate("reads"), 0)
            page.goto("https://www.xbox.com/play")
            frame = page.frames[1]
            # An active popup can miss the first foreground check. Retry
            # only the still-focused field, once, in the same live document.
            frame.evaluate("window.beforeConfirm=()=>{window.accept=calls.length>1}; mail.focus()")
            frame.wait_for_function("calls.length===2")
            frame.evaluate("secret.focus()")
            page.locator("#outside").click()
            frame.evaluate("secret.style.opacity='1'")
            frame.wait_for_function("hides===1")
            page.wait_for_timeout(320)
            self.assertEqual(frame.evaluate("[calls,reads]"), [["show"]*2, 0])
            self.assertEqual(page.evaluate("calls"), [])
            frame.evaluate("other.focus()")
            frame.wait_for_function("calls.length===3")
            self.assertEqual(frame.evaluate("[confirmations,reads]"), [[[None, True]]*3, 0])
            self.assertFalse(frame.evaluate("ask('confirmField')"))
            frame.evaluate("window.beforeConfirm=null;window.accept=false;mail.focus()")
            frame.wait_for_function("calls.length===5")
            page.wait_for_timeout(480)
            self.assertEqual(frame.evaluate("[calls.length,reads]"), [5, 0])
            self.assertFalse(errors, errors)
            browser.close()

    @unittest.skipUnless(os.environ.get("ZOCKO_CHROMIUM"), "set ZOCKO_CHROMIUM for offline Chromium")
    def test_dom(self):
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=os.environ["ZOCKO_CHROMIUM"])
            page = browser.new_page(has_touch=True)
            page.set_default_timeout(3000)
            errors = []
            page.on("pageerror", lambda exc: errors.append(str(exc)))
            self._mock_keyboard(page)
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
            self.assertIsNone(page.frames[1].evaluate("ask({sameUrl:location.href})"))
            self.assertFalse(page.frames[1].evaluate("ask('confirmField')"))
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
            self.assertEqual(page.evaluate("confirmations"), [[None, True]] * 6)
            self.assertFalse(page.evaluate("ask('confirmField')"))
            frame.locator("input").click()
            frame.wait_for_function("calls.length")
            self.assertEqual(frame.evaluate("calls"), ["show"])
            self.assertEqual(frame.evaluate("confirmations"), [[None, True]])
            page.locator("#low").click()
            page.wait_for_function("calls.length === 7")
            page.wait_for_function("low.getBoundingClientRect().bottom <= innerHeight*.36")
            self.assertTrue(page.evaluate("document.activeElement===low"))
            count = page.evaluate("document.body.childElementCount")
            page.locator("#low").click()
            page.wait_for_function("calls.length === 8")
            self.assertEqual(page.evaluate("document.body.childElementCount"), count)
            page.evaluate("window.hides=0")
            page.evaluate("low.blur()")
            page.wait_for_function("hides===1")
            page.wait_for_function("document.documentElement.scrollHeight <= innerHeight")
            page.evaluate("dispatchEvent(new KeyboardEvent('keydown',{key:'F10'}))")
            page.keyboard.press("Control+F10")
            self.assertEqual(page.evaluate("calls"), ["show"] * 8)
            page.keyboard.press("F10")
            self.assertEqual(page.evaluate("calls"), ["show"] * 8 + ["menu"])
            page.evaluate("""() => {
                window.importScripts = () => {};
                window.output = [];
                window.checks = [];
                window.confirmed = true;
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
                    tabs: {get: async () => tab, sendMessage: async (id,msg,opts)=>{
                        checks.push([id,msg,opts]);
                        return window.confirmed;
                    }}, windows: {get: async () => win}
                });
                window.call = (message="show",documentId="doc",frameId=2) => new Promise(resolve => {
                    if(!listener(message,{id:"test",tab,documentId,frameId},resolve))resolve(false);
                });
            }""")
            page.add_script_tag(content=(EXT / "worker.js").read_text())
            self.assertFalse(page.evaluate("win.focused=false;call()"))
            self.assertFalse(page.evaluate("win.focused=true;tab.active=false;call()"))
            self.assertFalse(page.evaluate("tab.active=true;call('show','')"))
            self.assertFalse(page.evaluate("call('show','doc',-1)"))
            self.assertFalse(page.evaluate("window.confirmed=false;call()"))
            self.assertTrue(page.evaluate("window.confirmed=true;call()"))
            self.assertFalse(page.evaluate("call('hide','other')"))
            self.assertFalse(page.evaluate("call('hide','doc',0)"))
            self.assertTrue(page.evaluate("call('hide')"))
            self.assertTrue(page.evaluate("call('menu')"))
            self.assertFalse(page.evaluate("call({menu:true})"))
            self.assertEqual(page.evaluate("checks"), [
                [2,"confirmField",{"frameId":2,"documentId":"doc"}]] * 2)
            self.assertEqual(page.evaluate("output"), [
                ["org.zocko.keyboard",keyboard.SHOW.decode("ascii")],
                ["org.zocko.keyboard",'{"hide":true}'],
                ["org.zocko.keyboard",keyboard.MENU.decode("ascii")]])
            self.assertEqual(errors, [])
            browser.close()

    @unittest.skipUnless(os.environ.get("ZOCKO_CHROMIUM"), "set ZOCKO_CHROMIUM for offline Chromium")
    def test_keyboard_gestures(self):
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=os.environ["ZOCKO_CHROMIUM"])
            page = browser.new_page(has_touch=True)
            page.set_default_timeout(3000)
            self._mock_keyboard(page)
            errors = []
            page.on("pageerror", lambda exc: errors.append(str(exc)))
            page.route("**/*", lambda req: req.fulfill(content_type="text/html", body="""
                <meta name="viewport" content="width=device-width">
                <input id=first autofocus><input id=second>
                <label for=first><span>First</span></label>
                <div onclick="setTimeout(()=>later.focus(), 170)">
                  <span id=wrapper>Later</span><input id=later></div>
                <div><input id=old onmousedown="event.preventDefault()"
                    onclick="setTimeout(()=>{let next=document.createElement('input');
                       this.replaceWith(next);next.focus()}, 65)"></div>
                <input id=touch><input id=pointer>
                <input id=inactive aria-disabled=true><input id=ghost style="opacity:0">
                <input id=small style="width:2px;height:2px;padding:0">
                <div><canvas height=45 onclick="chat.focus()"></canvas><input id=chat></div>
                <button id=done>Done</button>
                <script>
                    touch.addEventListener('touchstart', e=>{
                        e.preventDefault();touch.focus()
                    },{passive:false});
                    pointer.onpointerdown=e=>{e.preventDefault();pointer.focus()};
                    window.clicks=0;
                    touch.onclick=()=>++window.clicks;
                    window.reads=0;
                    Object.defineProperty(HTMLInputElement.prototype,'value',{
                        get(){++window.reads;return '';}
                    });
                </script>"""))
            page.goto("https://test.invalid/")
            page.wait_for_function("document.activeElement===first")
            page.evaluate("""() => {
                second.focus();second.click();
                dispatchEvent(new KeyboardEvent('keydown',{key:'Tab'}));
                first.dispatchEvent(new PointerEvent('pointerdown',{isPrimary:true}));
                first.focus();
                first.dispatchEvent(new PointerEvent('pointerup',{isPrimary:true}));
            }""")
            page.wait_for_timeout(150)
            for selector in ("#inactive", "#ghost", "#small", "canvas"):
                page.locator(selector).click(force=True)
            page.wait_for_timeout(150)
            self.assertEqual(page.evaluate("[calls,hides]"), [[],0])
            page.evaluate("first.focus()")
            for i, key in enumerate(("Tab","Shift+Tab"), 1):
                page.keyboard.press(key)
                page.wait_for_function("n => calls.length===n", arg=i)
            for i, selector in enumerate(("label span","#wrapper","#old","#pointer","#touch"), 3):
                el = page.locator(selector)
                if selector == "#touch":
                    el.tap()
                else:
                    el.click()
                page.wait_for_function("n => calls.length===n", arg=i)
            page.wait_for_timeout(150)
            self.assertEqual(page.evaluate("[calls,confirmations,clicks,hides,reads]"),
                             [["show"] * 7, [[None,True]] * 7, 0, 0, 0])
            page.locator("#done").click()
            page.wait_for_function("hides===1")
            # The worker must re-confirm the original, still usable field.
            page.evaluate("() => {window.beforeConfirm=()=>second.focus()}")
            page.locator("#first").click()
            page.wait_for_function("confirmations.length===8")
            page.evaluate("() => {window.beforeConfirm=()=>{first.readOnly=true}}")
            page.locator("#first").click()
            page.wait_for_function("confirmations.length===9")
            self.assertEqual(page.evaluate("confirmations.slice(-2)"), [[None,False]] * 2)
            page.evaluate("first.readOnly=false;window.beforeConfirm=null;window.accept=1")
            page.locator("#first").click()
            page.wait_for_function("confirmations.length===10")
            page.locator("#done").click()
            page.wait_for_timeout(150)
            self.assertEqual(page.evaluate("hides"), 1)
            page.evaluate("window.accept=true")
            page.locator("#first").click()
            page.wait_for_function("confirmations.length===11")
            page.evaluate("dispatchEvent(new Event('pagehide'));first.blur()")
            page.wait_for_timeout(150)
            self.assertEqual(page.evaluate("[hides,reads]"), [2,0])
            # Only keyup arrives in the receiving frame when tabbing into
            # a sign-in form or back to its parent document.
            page.route("https://login.invalid/", lambda req: req.fulfill(
                content_type="text/html", body="<input type=password>"))
            page.route("https://main.invalid/", lambda req: req.fulfill(
                content_type="text/html", body='<input autofocus><iframe src="https://login.invalid/"></iframe>'))
            page.goto("https://main.invalid/")
            page.wait_for_function("document.activeElement===document.querySelector('input')")
            # Cross-origin frames can live in another renderer. An immediate
            # down/up pair can dispatch both events in the source renderer.
            # Wait for the browser to transfer focus, never focus by script.
            frame = page.frames[1]
            page.keyboard.down("Tab")
            frame.wait_for_function("document.hasFocus() && document.activeElement?.type==='password'")
            self.assertEqual(frame.evaluate("calls"), [])
            page.keyboard.up("Tab")
            frame.wait_for_function("calls.length===1")
            page.keyboard.down("Shift")
            page.keyboard.down("Tab")
            page.wait_for_function("document.hasFocus() && document.activeElement===document.querySelector('input')")
            self.assertEqual(page.evaluate("calls"), [])
            page.keyboard.up("Tab")
            page.keyboard.up("Shift")
            page.wait_for_function("calls.length===1")
            for frame in page.frames:
                self.assertEqual(frame.evaluate("[calls,confirmations]"), [["show"],[[None,True]]])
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
