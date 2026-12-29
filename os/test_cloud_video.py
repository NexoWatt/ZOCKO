"""Offline simulations of visible Xbox Cloud and GeForce NOW settings.

ZOCKO_CHROMIUM points to Chromium for an MV3 run. With --shell the same
content script runs with a local storage fixture in Chromium headless shell.
These synthetic pages do not establish which controls a live provider offers.
"""
import argparse
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import sync_playwright


EXT = Path(__file__).resolve().parent / "cloud-video"
XBOX = "https://www.xbox.com/de-DE/play"
PLAY = "https://play.xbox.com/"
GFN = "https://play.geforcenow.com/"
RADIOS = """<section><h2>Cloud-Gaming</h2><fieldset><legend>Auflösung</legend>
<label><input type=radio name=resolution value=720>720p</label>
<label><input type=radio name=resolution value=1080 checked>1080p</label>
</fieldset></section>"""
ARIA = """<section><h2>Cloud Gaming</h2><div role=radiogroup aria-label="Resolution">
<button role=radio aria-checked=false value=720>720p</button>
<button role=radio aria-checked=true value=1080>1080p</button>
</div></section>"""
SELECT = """<section><h2>Streaming Quality</h2><select aria-label="Resolution">
<option value=720>1280 x 720 (16:9)</option>
<option value=1080 selected>1920 x 1080 (16:9)</option>
</select></section>"""
SELECT_DE = SELECT.replace("Streaming Quality", "Streaming-Qualität").replace("Resolution", "Auflösung")
PRESET_RADIO = """<fieldset id=profile><legend>Profil</legend>
<label><input type=radio name=preset value=balanced checked>Ausgeglichen</label>
<input type=radio name=preset value=custom id=custom><label for=custom>Benutzerdefiniert</label>
</fieldset>"""
PRESET_SELECT = """<select id=profile aria-label="Profil">
<option value=balanced>Ausgeglichen</option><option value=custom>Benutzerdefiniert</option>
</select>"""
EXTERNAL_LABEL = RADIOS.replace('<label><input type=radio name=resolution value=1080 checked>1080p</label>',
    '<input type=radio name=resolution value=1080 id=original checked>') + '<label for=original>1080p</label>'


def custom_profile(preset):
    return SELECT_DE.replace('<select aria-label="Auflösung">', preset + """
    <select hidden id=resolution aria-label="Auflösung">""") + """
    <script>
      document.querySelector('#profile').addEventListener('change', event => {
        document.querySelector('#resolution').hidden = event.target.value !== 'custom';
      });
    </script>"""


PLAYING = """<video autoplay muted></video><script>
window.addEventListener("load", () => {
  const canvas = document.createElement("canvas");
  document.querySelector("video").srcObject = canvas.captureStream(1);
  canvas.getContext("2d").fillRect(0,0,20,20);
});
</script>"""

# Record provider-visible changes. No page needs a Save click or navigation.
PAGE = """<!doctype html><meta charset=utf-8><main>{controls}</main>
<button>Save</button><button>Upgrade</button>
<script>
document.addEventListener('change', event => console.log('choice-' + event.target.value));
document.addEventListener('click', event => {{
  const radio = event.target.closest('[role=radio]');
  if (radio) {{
    document.querySelectorAll('[role=radio]').forEach(r => r.setAttribute('aria-checked', r === radio));
    console.log('choice-' + radio.value);
  }} else if (event.target.closest('button,a')) console.log('choice-unexpected');
}});
</script>"""


def exercise(browser, shell, case, url, controls, *, apply=False):
    with TemporaryDirectory() as profile:
        args = ["--host-resolver-rules=MAP * ~NOTFOUND", "--disable-background-networking"]
        if not shell:
            args += [f"--load-extension={EXT}", f"--disable-extensions-except={EXT}"]
        ctx = browser.launch_persistent_context(profile, headless=True,
            executable_path=os.getenv("ZOCKO_CHROMIUM"), args=args,
            ignore_default_args=["--disable-extensions"], viewport={"width":1920, "height":1080})
        try:
            if shell:
                # The extension normally runs at document_idle.
                ctx.add_init_script(script="""window.addEventListener('load', () => {
                    const chrome = {storage: {local: {
                      get: async key => ({[key]: JSON.parse(localStorage.getItem(key))}),
                      set: async obj => Object.entries(obj).forEach(([k,v]) => localStorage.setItem(k, JSON.stringify(v)))
                    }}};
                    """ + (EXT / "video.js").read_text() + "\n}, {once:true});")
            page = ctx.pages[0]
            visits, choices, errors = [], [], []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on("console", lambda m: choices.append(m.text) if m.text.startswith("choice-") else None)
            ctx.on("page", lambda p: errors.append("unexpected tab"))

            def serve(route):
                request = route.request
                if request.resource_type != "document":
                    return route.abort()
                visits.append(request.url)
                if request.url not in (url, PLAY):
                    return route.abort()
                # On returning to the site, the previously selected custom
                # profile is already open and only the resolution is shown.
                body = SELECT_DE if case.startswith("gfn-profile") and len(visits)>1 else controls
                if case == "subframe" and request.url == url:
                    body = f'<iframe src="{PLAY}" width=800 height=600></iframe>'
                route.fulfill(content_type="text/html; charset=utf-8", body=PAGE.format(controls=body))

            ctx.route("**/*", serve)
            page.goto(url)
            frame = page.main_frame
            if case == "subframe":
                frame = page.frame(url=PLAY)
                assert frame and frame.parent_frame == page.main_frame
                frame.evaluate("window.focus()")
            if case in ("keyboard", "focus"):
                # During the grace period between finding and changing a control.
                page.wait_for_timeout(350)
            if case == "keyboard":
                page.keyboard.press("ArrowRight")
            if case == "focus":
                page.locator("input[type=text]").focus()
            if case == "playing":
                assert page.evaluate("document.querySelector('video').srcObject.active")
            if case == "user-label":
                page.locator("label[for=original]").click()
                page.evaluate("document.activeElement.blur()")
            if case.startswith("gfn-profile"):
                page.wait_for_timeout(300)
                assert page.locator("#resolution").is_hidden()
                if case == "gfn-profile-radio":
                    page.locator("label[for=custom]").click()
                else:
                    page.locator("#profile").press("ArrowDown")
                assert page.locator("#resolution").is_visible()
                assert page.evaluate("document.activeElement.matches('#profile, #custom')")
                assert choices == ["choice-custom"]
                choices.clear()
            selected = "input:checked,[role=radio][aria-checked=true],option:checked"
            if apply:
                page.wait_for_function("s => [...document.querySelectorAll(s)].some(n=>n.value==='720')",
                                       arg=selected, timeout=5000)
                page.wait_for_timeout(750)
                assert choices == ["choice-720"], (case, choices)
                if "<select" in controls:
                    page.locator("select:not(#profile)").select_option("1080")
                else:
                    page.locator('[value="1080"]').click()
                page.reload()
            page.wait_for_timeout(1500)
            assert frame.locator(selected).evaluate_all("nodes => nodes.map(n => n.value)") == ["1080"], case
            assert choices == (["choice-720", "choice-1080"] if apply else []), (case, choices)
            assert visits == ([url, url] if apply else [url, PLAY] if case == "subframe" else [url]), (case, visits)
            assert page.url == url and page.evaluate("[innerWidth,innerHeight]") == [1920,1080], case
            assert not errors, (case, errors)
            print("OK", case, choices, flush=True)
        finally:
            ctx.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--shell", action="store_true")
    shell = parser.parse_args().shell
    matches = json.loads((EXT/"manifest.json").read_text())["content_scripts"][0]["matches"]
    assert {"https://www.xbox.com/*/play?*", "https://www.xbox.com/play?*"} <= set(matches)
    with sync_playwright() as pw:
        for case, url, controls in (
            ("xbox", XBOX, RADIOS),
            ("xbox-query", XBOX+"?source=cloud", RADIOS),
            ("xbox-query-root", "https://www.xbox.com/play?source=cloud", RADIOS),
            ("xbox-aria", PLAY, ARIA),
            ("xbox-standard", PLAY, ARIA.replace("720p", "720p<br>3 GB/hr").replace("</div>",
                '<button role=radio aria-checked=false aria-disabled=true value=hq>720p High Quality</button></div>')),
            ("gfn", GFN, SELECT),
            ("gfn-de", GFN+"settings", SELECT_DE),
            ("gfn-profile-radio", GFN+"settings", custom_profile(PRESET_RADIO)),
            ("gfn-profile-select", GFN+"settings", custom_profile(PRESET_SELECT)),
        ):
            exercise(pw.chromium, shell, case, url, controls, apply=True)
        for case, url, controls in (
            ("keyboard", XBOX, RADIOS),
            ("user-label", XBOX, EXTERNAL_LABEL),
            ("focus", GFN, SELECT+"<input type=text>"),
            ("playing", PLAY, PLAYING+ARIA),
            ("login", XBOX, RADIOS+"<input type=password>"),
            ("unrelated", XBOX, RADIOS.replace("Cloud-Gaming", "Bildschirm")),
            ("unrelated-gfn", GFN, SELECT.replace("Streaming Quality", "Game Settings")),
            ("upgrade", PLAY, ARIA.replace("720p", "720p High Quality Upgrade")),
            ("auto", PLAY, ARIA.replace("720p", "Auto (720p)")),
            ("duplicate", XBOX, RADIOS.replace("</fieldset>",
                "<label><input type=radio name=resolution value=second>720p</label></fieldset>")),
            ("disabled", XBOX, RADIOS.replace("value=720", "value=720 disabled")),
            ("disabled-aria", PLAY, ARIA.replace("value=720", "value=720 aria-disabled=true")),
            ("mismatched", XBOX, RADIOS.replace("name=resolution", "name=display", 1)),
            ("hidden", PLAY, ARIA.replace("<section>", "<section hidden>")),
            ("disabled-gfn", GFN, SELECT.replace("value=720", "value=720 disabled")),
            ("disabled-group", GFN, SELECT.replace("<option value=720>", '<optgroup label="Closed" disabled><option value=720>')
                .replace("</option>", "</option></optgroup>", 1)),
            ("gfn-auth", GFN+"auth", SELECT),
            ("store", "https://www.xbox.com/de-DE/games", RADIOS),
            ("launch", PLAY+"launch/title", ARIA),
            ("remoteplay", PLAY+"remoteplay", ARIA),
            ("remoteplay-www", XBOX+"/remoteplay", RADIOS),
            ("foreign", "https://play.xbox.com.example.invalid/", ARIA),
            ("subframe", "https://example.invalid/", ARIA),
        ):
            exercise(pw.chromium, shell, case, url, controls)
