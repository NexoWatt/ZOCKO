#!/usr/bin/env python3
"""Check Pi 5 clock controls against a local ZOCKO source tree. No device or reboot."""
import argparse
from pathlib import Path
import os
import shutil
import sys
import unittest
from playwright.sync_api import sync_playwright


def controls(root):
    # Reuse actual kiosk functions. Skip unrelated stores, pairing and boot flow.
    main = (root / "main.js").read_text()
    def part(start, end):
        pos = main.index(start)
        return main[pos:main.index(end, pos)]
    def line(start):
        return part(start, "\n")
    return "\n".join((
        """'use strict';
        const $=q=>document.querySelector(q), stage=$('#stage'), modal=$('#popup');
        let selection,returnTarget,prevent=false,testing=false,sdPopup=false,device;
        const portal={game:()=>false,clear(){}},controller={cancel(){}},Retro={active:null};
        const host='linux',previewsPaused=false,pausePreviews=()=>{},show=()=>{},get=()=>null;
        const hub={profile:()=>device,native:()=>false};
        window.calls=[];
        async function hostAPI(endpoint,payload){
          if(endpoint!=='os'||!(payload.action.startsWith('oc-')||payload.action.startsWith('video-driver')))return {ok:false};
          calls.push(payload);
          if(window.hold)return new Promise(resolve=>window.release=resolve);
          if(payload.action==='video-driver-status')return {ok:true,supported:true,available:true,mode:'stock',clock:'Werkstakt'};
          if(payload.action==='video-driver-benchmark')return {ok:true,running:false,lines:[]};
          return payload.action==='oc-status'?window.data:window.change;
        }
        function act(cmd){
          if(cmd==='dismiss')return close();
          if(cmd.startsWith('os:'))return osAction(cmd.slice(3));
        }""",
        part("const esc=", "const {apps:catalog"),
        line("const btn="),
        line("const searchField="),
        line("const typing="),
        part("function buttons(){", "function render("),
        part("function dialog(", "function changePage("),
        part("function back(){", "async function act("),
        part("document.addEventListener('click',e=>{", "const retroKeys=").replace(
            "function move(key){", "function move(key){if(osSystem.move(key))return;"),
        (root / "os/menu/system.js").read_text(),
        (root / "os/menu/menu.js").read_text(),
        """window.press=keyDown;
        window.dispatchOS=osAction;
        window.draw=(arch='arm64',model='Raspberry Pi 5')=>{
           device={arch,model};""",
        line("const row=(id,ic,title,detail)=>"),
        """stage.innerHTML=osSystem.view(row);osSystem.sync(false);
           choose(stage.querySelector('.os-category'));
        };draw();"""))


def screen(root):
    css = "\n".join((root / file).read_text() for file in (
        "design/theme.css", "os/menu/menu.css", "os/menu/system.css"))
    return ("""<!doctype html><html lang="de" data-menu-ready><meta charset="utf-8"><style>"""
            + css + """</style><body><div id="frame"><header><b>ZOCKO</b><nav id="tabs">
            <button>Start</button><button>Bibliothek</button><button>Retro</button><button>Store</button>
            <button>Cloud</button><button>Remote</button><button>Apps</button><button class="active">System</button>
            </nav><button id="os-power">⏻</button></header><main id="stage"></main>
            <footer><div class="mini">ZOCKO · 0.12.30</div><div class="legend">
            <button><kbd>B</kbd>Zurück</button><button><kbd class="yes">A</kbd>Auswählen</button>
            </div></footer></div><div id="popup" hidden></div></body></html>""")


ROW = "os:oc-status"
STATUS = {"action":"oc-status"}
NORMAL = dict(ok=True, supported=True, gameOnly=True, enabled=False, active=False,
              verified=False, canEnable=True, canDisable=False, fixed=False,
              cpuMHz=2400, v3dMHz=960, cpuNowMHz=1500, v3dNowMHz=500, tempC=47.5, message="")
ENABLED = dict(NORMAL, enabled=True, canEnable=False, canDisable=True)
ACTIVE = dict(ENABLED, active=True, verified=True,
              cpuMHz=2800, v3dMHz=1050, cpuNowMHz=2800, v3dNowMHz=1050)


@unittest.skipIf(__name__ != "__main__", "Run with a local ZOCKO source directory")
class ClockMenu(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        api = sync_playwright().start()
        cls.addClassCleanup(api.stop)
        binary = os.environ.get("ZOCKO_CHROMIUM") or shutil.which("chromium-headless-shell") or api.chromium.executable_path
        if not Path(binary).exists():
            binary = shutil.which("chromium")
        cls.browser = api.chromium.launch(executable_path=binary)
        cls.addClassCleanup(cls.browser.close)
        cls.html = screen(args.source)
        cls.script = controls(args.source)

    def setUp(self):
        self.errors = []
        self.page = page = self.browser.new_page(viewport={"width":1280, "height":720})
        self.addCleanup(page.close)
        page.set_default_timeout(2500)
        page.on("pageerror", lambda e:self.errors.append(str(e)))
        page.route("**/*", lambda route:route.abort())
        page.set_content(self.html)
        page.add_script_tag(content=self.script)
        self.eval = page.evaluate
        self.eval("window.change={ok:true,enabled:true,reboot:false}")

    def tearDown(self):
        self.assertFalse(self.errors, self.errors)

    def press(self, sequence):
        self.eval("keys=>keys.forEach(press)",sequence.split())
        self.assertFalse(self.errors, self.errors)

    def selected(self, action):
        self.page.wait_for_selector('button.sel[data-action="'+action+'"]')

    def select_fixed(self):
        # The fourth button can wrap even at 720p with wider system fonts.
        self.press("right")
        self.selected("os:oc-on")
        wrapped = self.eval("""document.querySelector('[data-action="os:oc-fixed-ask"]').offsetTop >
                                document.querySelector('[data-action="os:oc-on"]').offsetTop""")
        self.press("down" if wrapped else "right right")
        self.selected("os:oc-fixed-ask")

    def visit(self, status=NORMAL, portrait=False):
        self.eval("state=>{window.data=state;draw()}", status)
        self.press(("down" if portrait else "right")+" down down down")
        self.selected(ROW)
        self.press("a")
        self.selected("dismiss")
        self.assertEqual(self.eval("calls.at(-1)"), STATUS)

    def test_enable(self):
        self.visit()
        text = self.page.locator("#popup").inner_text()
        for word in ("2.800 MHz", "1.050 MHz", "Kühlung", "Stromversorgung", "Abstürzen",
                     "Ab erstem Spiel · Aus", "Werkstakt", "ohne Neustart", "erste unterstützte lokale Spiel", "ohne Rückfrage",
                     "Spielende", "Updates", "48 °C", "Aktuell 1.500 MHz", "Maximum 960 MHz"):
            self.assertIn(word, text)
        self.assertEqual(self.page.locator("#popup button").all_text_contents(),["Abbrechen","Ab erstem Spiel"])
        self.assertEqual(self.page.locator("#popup .sel").inner_text(),"Abbrechen")
        if args.preview:
            self.page.screenshot(path=str(args.preview))
        self.press("a")
        self.selected(ROW)
        self.eval("dispatchOS('oc-on')")
        self.assertEqual(self.eval("calls"), [STATUS])
        self.press("a")
        self.selected("dismiss")
        self.eval("dispatchOS('oc-off')")
        self.assertEqual(self.eval("calls"), [STATUS, STATUS])
        self.press("right")
        self.selected("os:oc-on")
        self.press("a")
        self.page.wait_for_selector("#modal-title:text('Einstellung gespeichert')")
        self.assertIn("Ab erstem Spiel · Ein",self.page.locator("#popup p").inner_text())
        self.assertIn("automatisch mit Spieltakt",self.page.locator("#popup p").inner_text())
        self.assertIn("Updates behalten",self.page.locator("#popup p").inner_text())
        self.assertEqual(self.eval("calls"), [STATUS, STATUS, {"action":"oc-on","confirm":"yes"}])

    def test_boost_requires_visible_confirmation_and_reboot(self):
        boost = dict(NORMAL,continuous=False,canBoost=True,bootProfile="werk")
        self.eval("window.change={ok:true,enabled:true,reboot:true}")
        self.visit(boost)
        self.eval("dispatchOS('oc-boost')")
        self.press("right right a")
        self.eval("dispatchOS('oc-boost-ask')")
        self.assertEqual(self.eval("calls"),[STATUS])
        self.selected("dismiss")
        self.assertIn("auch im Menü",self.page.locator("#popup p").inner_text())
        self.press("b")
        self.eval("dispatchOS('oc-boost')")
        self.assertEqual(self.eval("calls"),[STATUS])
        self.visit(boost)
        self.press("right right a right")
        self.selected("os:oc-boost")
        self.press("a")
        self.page.wait_for_selector("#modal-title:text('startet neu')")
        self.assertEqual(self.eval("calls"),[STATUS,STATUS,{"action":"oc-boost","confirm":"yes"}])

    def test_fixed_requires_its_own_confirmation(self):
        state = dict(NORMAL, continuous=False, canBoost=True, bootProfile="werk")
        self.visit(state)
        self.eval("dispatchOS('oc-fixed')")
        self.press("right right a")
        self.eval("dispatchOS('oc-fixed-ask');dispatchOS('oc-fixed')")
        self.assertIn("Dauerboost", self.page.inner_text("#modal-title"))
        self.press("b")
        self.visit(state)
        self.select_fixed()
        self.press("a")
        self.selected("dismiss")
        text = self.page.inner_text("#popup")
        for word in ("Festtakt", "2.800 MHz CPU", "1.050 MHz V3D", "Unter- und Obergrenze",
                     "drosseln", "Instabilität", "Datensicherung", "Kühlung", "Stromversorgung",
                     "Fehlstart", "Werkstakt", "Updates"):
            self.assertIn(word, text)
        self.eval("dispatchOS('oc-boost');dispatchOS('oc-on')")
        self.press("b")
        self.eval("dispatchOS('oc-fixed')")
        self.assertEqual(self.eval("calls"), [STATUS]*2)
        self.eval("window.change={ok:true,enabled:true,reboot:true}")
        self.visit(state)
        self.select_fixed()
        self.press("a right")
        self.selected("os:oc-fixed")
        self.press("a")
        self.page.wait_for_selector("#popup p:text('Festtakt wird beim Start geprüft')")
        self.assertEqual(self.eval("calls"), [STATUS]*3+[{"action":"oc-fixed","confirm":"yes"}])

    def test_fixed_status_pause_and_off(self):
        self.visit(dict(ENABLED, continuous=True, fixed=True, canBoost=True, bootProfile="werk",
                        paused=True, message="Fehlstart. Werkstakt aktiv."))
        self.assertIn("Festtakt · Ein. Fehlstart", self.page.inner_text("#popup p"))
        self.assertEqual(self.page.locator("#popup button").all_text_contents(),
                         ["Abbrechen","Ausschalten","Dauerboost …","Festtakt fortsetzen …"])
        self.press("b")
        self.visit(dict(ACTIVE, continuous=True, fixed=True, bootProfile="fixed2800-v3d1050",
                        cpuMinMHz=2800, v3dMinMHz=1050, cpuNowMHz=2750, v3dNowMHz=None))
        text = self.page.inner_text("#popup")
        for word in ("Festtakt · Ein.", "Taktgrenzen bestätigt", "Minimum 2.800 MHz",
                     "Minimum 1.050 MHz", "Aktuell 2.750 MHz", "Ist-Takt unbekannt"):
            self.assertIn(word, text)
        self.eval("dispatchOS('oc-fixed-ask');dispatchOS('oc-fixed')")
        self.assertEqual(self.eval("calls"), [STATUS]*2)
        self.eval("window.change={ok:true,enabled:false,reboot:true}")
        self.press("right a")
        self.page.wait_for_selector("#popup p:text('Werkstakt')")
        self.assertEqual(self.eval("calls.at(-1)"), {"action":"oc-off","confirm":"yes"})

    def test_no_fixed_mode_on_old_host(self):
        state = dict(NORMAL, continuous=False, canBoost=True, bootProfile="werk")
        del state["fixed"]
        self.visit(state)
        self.assertEqual(self.page.locator("#popup button").all_text_contents(),
                         ["Abbrechen","Ab erstem Spiel","Dauerboost …"])
        self.eval("dispatchOS('oc-fixed-ask');dispatchOS('oc-fixed')")
        self.assertEqual(self.eval("calls"), [STATUS])

    def test_boost_protection_pause_and_updates(self):
        for label in ("Fehlstart", "Wartung"):
            self.visit(dict(ENABLED, continuous=True, paused=label=="Fehlstart",
                            message=label, canBoost=True, bootProfile="werk"))
            self.assertIn("Dauerboost · Ein. "+label,self.page.locator("#popup p").inner_text())
            self.assertEqual(self.page.locator("#popup button").all_text_contents(),
                             ["Abbrechen","Ausschalten","Boost fortsetzen …","Festtakt …"])
            self.press("b")
        self.visit(dict(ACTIVE, continuous=True))
        self.assertIn("Dauerboost · Ein. Spieltakt aktiv.",self.page.locator("#popup p").inner_text())
        self.eval("dispatchOS('oc-boost')")
        self.assertEqual(self.eval("calls"),[STATUS]*3)

    def test_locked_status_shows_saved_choice_or_unknown(self):
        for enabled, label in ((True, "Ein."), (False, "Aus."), (None, "Einstellung nicht lesbar.")):
            self.visit(dict(NORMAL,enabled=enabled,canEnable=False,canDisable=False,
                            message="Update läuft." if enabled is not None else "Bitte erneut prüfen."))
            text = self.page.locator("#popup p").inner_text()
            self.assertIn("Ab erstem Spiel · "+label, text)
            self.assertIn("Update läuft." if enabled is not None else "Bitte erneut prüfen.", text)
            self.assertEqual(self.page.locator("#popup button").all_text_contents(), ["Zurück"])
            self.eval("dispatchOS('oc-on');dispatchOS('oc-off')")
            self.press("b")
        self.assertEqual(self.eval("calls"), [STATUS]*3)

    def test_damaged_preference_allows_only_explicit_reset(self):
        self.visit(dict(NORMAL,enabled=None,canEnable=False,canReset=True,canBoost=False))
        self.assertEqual(self.page.locator("#popup button").all_text_contents(),
                         ["Abbrechen","Taktwahl zurücksetzen"])
        self.eval("dispatchOS('oc-on'); dispatchOS('oc-fixed');dispatchOS('oc-boost')")
        self.assertEqual(self.eval("calls"),[STATUS])
        self.eval("window.change={ok:true,enabled:false,reboot:false}")
        self.press("right a")
        self.page.wait_for_selector("#modal-title:text('Einstellung gespeichert')")
        self.assertEqual(self.eval("calls"),[STATUS,{"action":"oc-off","confirm":"yes"}])

    def test_disable_preference_at_stock_speed(self):
        self.eval("window.change={ok:true,enabled:false,reboot:false}")
        self.visit(dict(ENABLED,tempC=73))
        text=self.page.locator("#popup").inner_text()
        self.assertIn("Ab erstem Spiel · Ein",text)
        self.assertIn("Werkstakt",text)
        self.assertNotIn("Spieltakt aktiv",text)
        self.assertEqual(self.page.locator("#popup button").all_text_contents(),["Abbrechen","Ausschalten"])
        self.eval("dispatchOS('oc-on')")
        self.assertEqual(self.eval("calls"),[STATUS])
        self.press("right a")
        self.page.wait_for_selector("#modal-title:text('Einstellung gespeichert')")
        self.assertIn("Übertaktung · Aus",self.page.locator("#popup p").inner_text())
        self.assertEqual(self.eval("calls"),[STATUS,{"action":"oc-off","confirm":"yes"}])
        self.press("a")
        self.selected(ROW)

    def test_blocked_boost_explains_reason_and_keeps_off_available(self):
        reason="Temperatur oder Versorgung nicht prüfbar."
        self.visit(dict(ENABLED, continuous=False, canBoost=False, bootProfile="werk", message=reason))
        popup=self.page.locator("#popup")
        for word in ("Ab erstem Spiel · Ein", "Werkstakt", "Dauerboost", reason):
            self.assertIn(word,popup.locator("p").inner_text())
        self.assertNotIn("ohne Rückfrage neu",popup.inner_text())
        self.assertEqual(popup.locator("button").all_text_contents(),["Abbrechen","Ausschalten"])
        self.eval("dispatchOS('oc-boost-ask');dispatchOS('oc-boost');dispatchOS('oc-fixed-ask');dispatchOS('oc-fixed')")
        self.assertEqual(self.eval("calls"),[STATUS])
        self.eval("window.change={ok:true,enabled:false,reboot:false}")
        self.press("right a")
        self.page.wait_for_selector("#modal-title:text('Einstellung gespeichert')")
        self.assertEqual(self.eval("calls"),[STATUS,{"action":"oc-off","confirm":"yes"}])

    def test_stock_with_game_preference_can_offer_boost(self):
        self.visit(dict(ENABLED, continuous=False, canBoost=True, bootProfile="werk",
                        message="Werkstakt. Unterstützte lokale Spiele starten automatisch mit Spieltakt."))
        popup=self.page.locator("#popup")
        self.assertIn("Ab erstem Spiel · Ein",popup.locator("p").inner_text())
        self.assertIn("Werkstakt",popup.locator("p").inner_text())
        self.assertNotIn("gesperrt",popup.inner_text())
        self.assertEqual(popup.locator("button").all_text_contents(),
                         ["Abbrechen","Ausschalten","Dauerboost …","Festtakt …"])
        self.assertEqual(self.eval("calls"),[STATUS])

    def test_disable_active_firmware_reboots(self):
        self.eval("window.change={ok:true,enabled:false,reboot:true}")
        for verified in (True, False):
            self.visit(dict(ACTIVE, verified=verified))
            text = self.page.locator("#popup").inner_text()
            self.assertIn("Spieltakt aktiv" if verified else "Takt nicht bestätigt", text)
            self.assertIn("Ausschalten & neu starten",text)
            self.assertIn("Speichere",text)
            self.assertNotIn("ohne Neustart",text)
            self.eval("dispatchOS('oc-on')")
            self.assertEqual(self.eval("calls.at(-1)"), STATUS)
            self.press("right")
            self.selected("os:oc-off")
            self.press("a")
            self.page.wait_for_selector("#modal-title:text('startet neu')")
            self.assertEqual(self.eval("calls.at(-1)"), {"action":"oc-off","confirm":"yes"})
            self.press("b")
            self.selected(ROW)

    def test_refusal_and_stale_dialog(self):
        blocked=(dict(NORMAL,canEnable=False),dict(NORMAL,supported=False),
                 dict(ACTIVE,canDisable=False),dict(NORMAL,canEnable="false"),
                 dict(NORMAL,gameOnly=False),dict(NORMAL,enabled="false"),
                 dict(NORMAL,canDisable=True),dict(ENABLED,active=None),
                 dict(NORMAL,enabled=True),dict(NORMAL,active=True))
        for status in blocked:
            self.visit(dict(status, message="Gesperrt <img src=x>"))
            self.assertIn("Gesperrt <img src=x>", self.page.locator("#popup p").inner_text())
            self.assertEqual(self.page.locator("#popup img").count(),0)
            self.assertEqual(self.page.locator("#popup button").all_text_contents(),["Zurück"])
            self.eval("dispatchOS('oc-on');dispatchOS('oc-off')")
            self.press("b")
        self.assertEqual(self.eval("calls"), [STATUS]*len(blocked))
        self.eval("window.hold=true")
        self.press("a b")
        self.eval("state=>{release(state);window.hold=false}",NORMAL)
        self.eval("dispatchOS('oc-on')")
        self.assertTrue(self.page.is_hidden("#popup"))
        self.assertEqual(self.eval("calls"), [STATUS]*(len(blocked)+1))

    def test_pending_and_failed_restart(self):
        self.visit()
        self.eval("window.hold=true")
        self.press("right a")
        self.eval("dispatchOS('oc-on'); dispatchOS('oc-status')")
        self.assertEqual(self.eval("calls.length"),2)
        self.eval("release({ok:false,error:'Neustart gesperrt'});window.hold=false")
        self.page.wait_for_selector("#popup p:text('Neustart gesperrt')")
        self.press("b")
        for status,change in ((NORMAL,dict(ok=True,reboot=False)),
                              (NORMAL,dict(ok=True,reboot=True,enabled=True)),
                              (NORMAL,dict(ok=True,reboot=False,enabled=False)),
                              (ACTIVE,dict(ok=True,reboot=False,enabled=False))):
            self.eval("data=>window.change=data",change)
            self.visit(status)
            self.press("right a")
            self.page.wait_for_selector("#popup p:text('nicht bestätigt')")
            self.press("b")

    def test_pi_only_and_video(self):
        for arch,model in [("x86_64","Linux-PC"), ("arm64","Raspberry Pi 4"), ("arm64","Raspberry Pi 500")]:
            self.eval("p=>draw(...p)",[arch,model])
            self.assertEqual(self.page.locator('[data-action="os:oc-status"]').count(),0)
            self.eval("dispatchOS('oc-status');dispatchOS('oc-on');dispatchOS('oc-off')")
        self.assertEqual(self.eval("calls"),[])
        self.eval("draw()")
        self.press("right down down a")
        self.selected("os:video-driver:stock")
        text = self.page.locator("#popup").inner_text()
        self.assertNotIn("Startprofil", text)
        self.assertNotIn("Werkstakt", text)
        self.assertIn("Werkstreiber", text)
        self.eval("dispatchOS('video-driver:check')")
        self.page.wait_for_selector("#zge-result", state="attached")
        self.assertEqual(self.eval("calls.at(-1)"), {"action":"video-driver-benchmark","task":"status"})

    def test_resolutions(self):
        def check_fit():
            self.assertFalse(self.eval("""[...document.querySelectorAll('#popup button, #popup .dialog')]
                .some(b=>b.scrollWidth>b.clientWidth+1||b.scrollHeight>b.clientHeight+1)"""),(w,h))
        for w,h in [(3840,2160),(1280,720),(800,480),(480,854)]:
            self.page.set_viewport_size({"width":w,"height":h})
            self.visit(dict(NORMAL, canBoost=True, bootProfile="werk"),portrait=w<h)
            check_fit()
            self.select_fixed()
            self.press("a")
            self.selected("dismiss")
            check_fit()
            self.press("b")
        self.visit(dict(NORMAL,tempC=None,cpuMHz=None,cpuNowMHz=None,v3dMHz=None,v3dNowMHz=None),portrait=True)
        text = self.page.locator("#popup").inner_text()
        self.assertNotIn("null",text)
        self.assertNotIn("Aktuell",text)
        self.assertNotIn("°C",text)
        self.assertEqual(self.eval("calls"),[STATUS]*5)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--preview", type=Path)
    args = parser.parse_args()
    unittest.main(argv=[sys.argv[0]],verbosity=2)
