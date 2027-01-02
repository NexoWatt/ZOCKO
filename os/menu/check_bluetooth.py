"""OS-only first boot and controller settings with simulated USB and BlueZ."""
import argparse
import os
import sys
import tempfile
from unittest.mock import patch
import zocko_os
from pathlib import Path
from playwright.sync_api import sync_playwright
import install
from ui_probe import wait_for_probe

URL = "http://127.0.0.1:38764/" + "a" * 32 + "/"
PAD = "01:23:45:67:89:AB"
KEYS = "40:01:02:03:04:05"


def check_panel(panel, overview=False):
    """Measure rendered boxes. A fixed-size panel can fit a TV yet be tiny on it."""
    m = panel.evaluate("""p=>{
      const body=p.querySelector('#bt-body'), title=p.querySelector('.bt-title'),
            foot=p.querySelector('.bt-foot'), done=foot.querySelector('button');
      const box=el=>el.getBoundingClientRect();
      const font=el=>el && parseFloat(getComputedStyle(el).fontSize)*box(el).height/el.offsetHeight;
      const scan=p.querySelector('.bt-scan');
      return {width:innerWidth,height:innerHeight,panel:box(p).width,
        fits:[p,body,title,foot,done].every(el=>{
          const b=box(el);
          return b.left>=-1&&b.right<=innerWidth+1&&b.top>=-1&&b.bottom<=innerHeight+1&&
            b.height>0&&el.scrollWidth<=el.clientWidth+1;
        }),
        separated:box(title).bottom<=box(body).top+1&&box(body).bottom<=box(foot).top+1,
        button:box(done).height,heading:font(title.querySelector('h2')),label:font(done),
        scan:scan&&box(scan).height,detail:font(p.querySelector('.bt-device small'))};
    }""")
    w, h = m["width"], m["height"]
    assert m["fits"] and m["separated"], m
    assert m["button"] >= 34 and m["label"] >= 12, m
    if w >= 1280 and h >= 720:
        assert m["panel"] >= w * .70 and m["heading"] >= h / 32, m
        assert m["label"] >= h / 54 and m["button"] >= h / 22.5, m
        if overview:
            assert m["scan"] and m["scan"] >= h / 22.5, m
            assert m["detail"] and m["detail"] >= h / 72, m


def check_device_navigation(panel):
    """Use the gamepad path, not Playwright's automatic scrolling before clicks."""
    result = panel.evaluate("""p=>{
      const body=p.querySelector('#bt-body'), footer=p.querySelector('.bt-foot button');
      const buttons=[...p.querySelectorAll('button:not(:disabled)')].filter(b=>b.getClientRects().length);
      const active=()=>p.querySelector('button.sel');
      if(active()!==footer)return {initial:active()?.dataset.action};
      const reached=new Set([footer.dataset.action]);
      let scrolled=false;
      function press(key){
        padKey(key,'test');padKeyUp(key,'test');
        const selected=p.querySelectorAll('button.sel');
        if(selected.length!==1)throw Error('Bluetooth focus count '+selected.length);
        const b=selected[0], r=b.getBoundingClientRect();
        const bounds=(b===footer?p:body).getBoundingClientRect();
        const hit=document.elementFromPoint(r.left+r.width/2,r.top+r.height/2);
        if(!b.contains(hit)||r.top<bounds.top-1||r.bottom>bounds.bottom+1||
           r.left<bounds.left-1||r.right>bounds.right+1)
          throw Error('Hidden '+b.dataset.action+' after '+key+' at '+innerWidth+' / '+r.top+'…'+r.bottom);
        reached.add(b.dataset.action);
        scrolled ||= body.scrollTop>0;
        return b.dataset.action.slice(6);
      }
      // Start from the fixed footer. Traverse the actual columns and wrapped
      // guide row before walking each discovered device in display order.
      if(press('down')!=='done')return {wrapped:true};
      for(let i=0;i<buttons.length&&active().dataset.action!=='os:bt:players';i++)press('up');
      if(press('up')!=='players')return {missed:'players'};
      if(innerWidth>590){
        const first=press('down');
        if(first==='wii')press('left');
        if(active().dataset.action==='os:bt:joy')press('up');
        // A second wired peripheral shifts USB down beside Joy-Con on TVs.
        if(active().dataset.action==='os:bt:scan'&&press('left')!=='usb'){
          if(press('down')!=='joy'||press('left')!=='usb')return {missed:'usb',first};
        }
        if(active().dataset.action!=='os:bt:usb')return {missed:'columns',first};
        const across=press('right');
        if(across==='joy')press('up');
        if(active().dataset.action!=='os:bt:scan')return {missed:'scan',across};
        if(press('down')!=='joy'||press('right')!=='wii'||press('left')!=='joy'||press('down')!=='pro')
          return {missed:'guides',focus:active().dataset.action};
      }else{
        for(const target of ['usb','scan','joy','wii','pro']){
          if(press('down')!==target)return {missed:target,focus:active().dataset.action};
        }
      }
      for(const row of p.querySelectorAll('[data-action^="os:bt:device:"]')){
        press('down');
        if(active()!==row)return {missed:row.dataset.action,focus:active().dataset.action};
      }
      if(press('down')!=='done'||press('down')!=='done')return {missed:'footer'};
      return {all:buttons.every(b=>reached.has(b.dataset.action)),scrolled};
    }""")
    assert result == {"all": True, "scrolled": True}, result


def check_real_wii(root):
    sys.path.insert(0, str(root / "linux"))
    import launcher

    with tempfile.TemporaryDirectory() as folder:
        home = Path(folder)
        marker = home / ".config/zocko/real-wii-remote"
        identity = home / "os-id"
        identity.touch()
        actual = Path.is_file
        def is_file(path):
            return actual(identity if path == Path("/etc/zocko-id") else path)

        def command(system):
            return launcher.rom_command(Path(system) / "game.iso", "dolphin", home)

        with patch.object(zocko_os, "REAL_WII", marker), patch.object(zocko_os, "_system") as rpc, \
             patch.object(zocko_os, "bluetooth") as blue, patch.object(os, "getuid", return_value=zocko_os.USER), \
             patch.object(Path, "is_file", is_file), patch.object(Path, "home", return_value=home), \
             patch.object(launcher, "native_command", return_value=["dolphin-emu"]):
            blue.request.return_value = {"ok": True}
            state = {"action": "bt-status"}
            toggle = {"action": "bt-real-wii", "enabled": True}
            original = command("wii")
            gamecube = command("gc")
            assert not zocko_os.request(state)["realWii"] and "-C" not in original
            assert not zocko_os.request(dict(toggle, enabled=1))["ok"]
            assert not zocko_os.request(dict(toggle, path="/tmp"))["ok"]
            assert not zocko_os.dispatch(toggle)["ok"]
            assert zocko_os.request(toggle)["realWii"] and marker.is_file()
            assert zocko_os.request(state)["realWii"]
            assert command("gc") == gamecube
            assert command("wii") == ["dolphin-emu", "-C", "Wiimote.Wiimote1.Source=2",
                "-C", "Dolphin.Core.WiimoteContinuousScanning=True",
                "-C", "Dolphin.BluetoothPassthrough.Enabled=False", *original[1:]]
            identity.unlink()
            assert command("wii") == original
            identity.touch()
            assert not zocko_os.request(dict(toggle, enabled=False))["realWii"]
            assert command("wii") == original and not marker.exists()
            rpc.assert_not_called()
    print("OK · Real Wii Remote optional, nur Wii in ZOCKO OS, kein privilegierter Aufruf")


def check(browser, source):
    page = browser.new_page(viewport=dict(width=960, height=540), has_touch=True)
    page.set_default_timeout(6000)
    calls, errors = [], []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    pad = dict(id=PAD, name="<img src=x> Controller", kind="pad", paired=False, connected=False)
    keyboard = dict(id=KEYS, name="Tastatur" + "W"*52, kind="keyboard", paired=False, connected=False)
    nearby = [pad, keyboard]
    nintendo = []
    slow_pad = "02:34:56:78:90:0F"
    failed_scan = failed_forget = False
    state = dict(ok=True, realWii=False, available=True, powered=True, scanning=False, usbReady=False,
                 inputs=[dict(name="ZOCKO Pro Controller 1", kind="pad", bus="usb")], devices=[],
                 busy=False, message="", prompt=None)

    marker={"ready":False}
    players=[dict(id="a"*32,kind="gamepad",slot=1,order=0,bus=3,vendor=1118,product=654,name="Xbox 360"),
             dict(id="b"*32,kind="wii",slot=2,order=1,bus=5,vendor=1406,product=774,name="Nintendo Wii Remote"),
             dict(id="c"*32,kind="gamepad",slot=3,order=2,bus=5,vendor=1356,product=2508,name="<img src=x> PS4")]
    state["players"]=players
    def serve(route):
        req = route.request
        if req.url == URL:
            return route.fulfill(content_type="text/html; charset=utf-8", body=source)
        if req.url == URL + "api/apps":
            return route.fulfill(json={"platform": "linux", "apps": [], "games": []})
        if req.url != URL + "api/os":
            return route.abort()
        payload = req.post_data_json
        action = payload["action"]
        if action in ("input-status", "input-done"):
            if action=="input-done":marker["ready"]=True
            return route.fulfill(json={"ok":True,"ready":marker["ready"]})
        if action == "stream-library":
            return route.fulfill(json={"ok":True,"played":[],"fresh":[],"games":[],"video":{}})
        if action == "sessions":
            return route.fulfill(json={"ok": True, "sessions": []})
        if action == "web-action":
            return route.fulfill(json={"ok": True})
        if action.startswith("ota-"):
            return route.fulfill(json={"ok": True})
        if action in ("players","assign-player","players-auto"):
            if action=="players-auto":
                assert payload=={"action":"players-auto"}
                for i,p in enumerate(sorted(players,key=lambda p:(p["bus"]!=3 or p.get("wireless",False),p["order"]))):
                    p.update(slot=i+1 if i<4 else 0,manual=False)
            if action=="assign-player":
                assert set(payload)=={"action","id","slot"}
                selected=next(p for p in players if p["id"]==payload["id"])
                for p in players:
                    if p["slot"]==payload["slot"]:
                        p["slot"]=selected["slot"]
                        break
                selected["slot"]=payload["slot"]
                for p in players:
                    p["manual"]=True
            return route.fulfill(json={"ok":True,"players":players})
        calls.append(payload)
        if action == "bt-status":
            state["devices"].reverse()
        elif action == "bt-real-wii":
            assert type(payload["enabled"]) is bool
            state["realWii"] = payload["enabled"]
            return route.fulfill(json={"ok": True, "realWii": state["realWii"]})
        elif action == "bt-usb":
            state.update(usbReady=True, prompt=dict(token="usb", name="DualShock 4", code="", mode="usb"))
        elif action in ("bt-reject", "bt-accept"):
            assert payload["token"] == state["prompt"]["token"]
            if action == "bt-accept" and payload["token"] == "late":
                state.update(prompt=None, message="Warte auf die dauerhafte Kopplung …")
                return route.fulfill(json=state)
            if action == "bt-accept" and payload["token"] == "number":
                pad.update(paired=True, connected=True)
            state.update(prompt=None, usbReady=False, busy=False)
        elif action == "bt-enable":
            state.update(powered=True)
        elif action == "bt-scan":
            if failed_scan:
                return route.fulfill(json={"ok": False, "error": "Testfehler <img src=x>"})
            temporary=next((d for d in state["devices"] if d["id"]==slow_pad and d.get("bonded") is False),None)
            if temporary:
                temporary.update(canPair=True)
                state.update(scanning=True)
            else:
                state.update(scanning=True, devices=nearby + nintendo, message='Gerät auswählen.')
        elif action in ("bt-stop", "bt-close"):
            state.update(scanning=False, usbReady=False, busy=False, prompt=None, pairingId="", pairError="")
        elif action == "bt-pair" and payload["id"] == slow_pad:
            assert not state["busy"]
            state.update(scanning=False, busy=True, prompt=None, pairingId=slow_pad,
                         message="Kopplung läuft …", pairError="")
        elif action == "bt-pair" and (target := next((d for d in state["devices"]
              if d["id"] == payload["id"] and d.get("inputAction") in ("unpaired","temporary")), None)):
            # A PS4-style pad can be linked before the user authorises pairing.
            assert not state["scanning"] and target["connected"] and target["kind"] == "pad"
            target.update(paired=True, inputAction="failed",bonded=True,trusted=True)
        elif action == "bt-pair" and nintendo:
            found = next(d for d in nintendo if d["id"] == payload["id"])
            found.update(paired=True, connected=True)
            state.update(scanning=False, devices=[d for d in nintendo if d["paired"]])
        elif action == "bt-pair":
            display = payload["id"] == KEYS
            state.update(scanning=False, busy=True, prompt=dict(name="<img src=x> Test",
                         token="display" if display else "number", code="012345",
                         mode="display" if display else "confirm"))
        elif action == "bt-forget":
            assert payload["id"] == PAD
            if failed_forget:
                return route.fulfill(json={"ok":False,"error":"Kopplung konnte nicht entfernt werden."})
            pad.update(paired=False, connected=False)
            pad.pop("autoLink", None)
            pad.pop("bonded", None)
            state.update(message="Kopplung gelöscht.", devices=[d for d in state["devices"] if d is not pad])
        elif action == "bt-relink":
            target = next(d for d in state["devices"] if d["id"] == payload["id"])
            target.update(canRelink=False,inputAction="reset")
        elif action == "bt-trust":
            target = next(d for d in state["devices"] if d["id"] == payload["id"])
            assert target["bonded"] and target["connected"] and not target["trusted"]
            target.update(trusted=True)
        elif action in ("bt-connect", "bt-disconnect"):
            target = next(d for d in state["devices"] if d["id"] == payload["id"])
            target.update(connected=action == "bt-connect")
        else:
            errors.append(str(payload))
        route.fulfill(json=state)

    page.route("**/*", serve)
    panel = page.locator("#bt-panel")
    page.goto(URL)
    def button(key):
        return page.locator('[data-action="os:bt:' + key + '"]')

    def system():
        page.locator('[data-action="page:3"]').first.tap()
        page.locator('[data-action="os:bt"]').tap()
        panel.wait_for()

    def gamepad(key):
        page.evaluate("k=>{padKey(k,'test');padKeyUp(k,'test')}", key)

    def cover():
        assert page.evaluate("""() => {
            document.hasFocus=()=>false;
            window.dispatchEvent(new Event('blur'));
            window.padReads=0;
            navigator.getGamepads=()=>{padReads++;return []};
            return !document.hidden;
        }""")

    def uncover():
        page.evaluate("""() => {
            delete document.hasFocus;
            window.dispatchEvent(new Event('focus'));
        }""")
        wait_for_probe(page, '() => padReads>0')
        page.evaluate("delete navigator.getGamepads")

    button("usb").wait_for()
    assert "Xbox 360 · Spieler 1" in panel.inner_text() and "ZOCKO Pro Controller 1" not in panel.inner_text()
    assert button("done").evaluate("b=>b.classList.contains('sel')")
    assert calls and all(p["action"] == "bt-status" for p in calls)
    cover()
    before=len(calls)
    state["message"]="Zurück im Menü"
    page.wait_for_timeout(1750)
    assert len(calls)==before and page.evaluate("padReads")==0
    uncover()
    page.get_by_text(state["message"], exact=True).wait_for()
    state["message"]=""
    panel.locator(".bt-message").wait_for(state="detached")
    print("OK · Visible unfocused Bluetooth panel stops pad and status reads, then resumes")
    for width, height in ((320, 568), (390, 844), (640, 320), (854, 390),
                          (1280, 720), (1920, 1080), (2560, 1440), (3840, 2160), (960, 540)):
        page.set_viewport_size(dict(width=width, height=height))
        check_panel(panel, overview=True)
    button("players").tap()
    assert panel.locator(".bt-slot").count()==4
    assert "Controller 1 · Master" in panel.inner_text() and "Wii Remote" in panel.inner_text()
    assert not panel.locator("img").count()
    for width,height in ((320,568),(640,360),(1920,1080),(3840,2160),(1280,720)):
        page.set_viewport_size(dict(width=width,height=height))
        check_panel(panel)
    # Real two-column geometry. Down from slot one reaches three, not two.
    for key, player in (("down","c"),("up","a"),("right","b"),("left","a"),("right","b")):
        gamepad(key)
        assert button("player:"+player*32).evaluate("b=>b.classList.contains('sel')"), (key, player)
    gamepad("a")
    assert not button("place:1").count() and "USB hat Vorrang" in panel.inner_text()
    assert panel.locator('[aria-disabled="true"].bt-slot').count()==1
    button("place:3").tap()
    button("player:"+"a"*32).wait_for()
    assert [p["slot"] for p in players]==[1,3,2]
    assert "Eigene Reihenfolge" in panel.inner_text()
    button("players-auto").tap()
    button("players-auto").wait_for(state="detached")
    assert [p["slot"] for p in players]==[1,2,3]
    assert "Eigene Reihenfolge" not in panel.inner_text()
    assert button("player:"+"a"*32).evaluate("el=>el.classList.contains('sel')")
    button("player:"+"a"*32).tap()
    assert button("place:1").is_visible() and not button("place:2").count()
    gamepad("b")
    # Keep manual swaps between wireless controllers, including Wii as master.
    xbox=players.pop(0)
    players[0]["slot"]=1
    page.locator('.bt-slot.current:has-text("Master"):has-text("Wii Remote")').wait_for()
    assert not page.evaluate("()=>{const p={id:'PS4 (Vendor: 054c Product: 09cc)'};return window.zockoMenuPad(p,[p])}")
    players.insert(0,xbox)
    players[1]["slot"],players[2]["slot"]=2,3
    page.locator('.bt-slot.current:has-text("Master"):has-text("Xbox 360")').wait_for()
    assert page.evaluate("()=>{const a={id:'PS4 (Vendor: 054c Product: 09cc)'},b={id:'Xbox (Vendor: 045e Product: 028e)'};return !window.zockoMenuPad(a,[a,b])&&window.zockoMenuPad(b,[a,b])}")
    button("player:"+"c"*32).tap()
    gamepad("b")
    assert button("player:"+"c"*32).is_visible()
    gamepad("b")
    assert button("players").is_visible()
    print("OK · Four player slots, Wii Remote as master, gamepad filtering, preserved escaping and back navigation")
    for guide in ("joy", "wii", "pro"):
        for width, height in ((320, 568), (640, 360), (1920, 1080), (3840, 2160)):
            page.set_viewport_size(dict(width=width, height=height))
            button(guide).tap()
            panel.locator(".bt-guide").wait_for()
            check_panel(panel)
            assert panel.locator("#bt-body").evaluate("""el=>el.scrollTop===0&&el.scrollWidth<=el.clientWidth+1&&
              (innerWidth<640||el.scrollHeight<=el.clientHeight+1)"""), (guide, width)
            expected = (("SYNC", "SL", "SR", "Joy-Con 2") if guide == "joy" else
                        ("GGiking", "einzeln", "Spielerplätze", "PC-Modus", "Turbo", "Xbox-Pad", "Switch-Modus") if guide == "pro" else
                        ("SYNC", "Batteriefach", "Nunchuk", "keine PIN", "Real Wii Remote", "Sensorleiste"))
            assert all(word in panel.inner_text() for word in expected)
            gamepad("b")
            assert button(guide).evaluate("b=>b.classList.contains('sel')")
    assert all(p["action"] == "bt-status" for p in calls)
    original=players[:]
    players[:]=[dict(id='abcd'+str(i)*28, name='Pro Controller', kind='gamepad', bus=5,
                    vendor=0x1234, product=0x5678, order=i-1, slot=i) for i in (1,2)]
    state["devices"]=[dict(pad,name='Pro Controller',id=key) for key in (PAD,KEYS)]+[
        dict(keyboard,id='12:34:56:78:90:AA')]
    button("pro").tap()
    button("device:"+KEYS).wait_for()
    assert "Home 3 Sekunden" in panel.inner_text() and "erste LED" in panel.inner_text()
    assert button("device:"+PAD).is_visible() and panel.locator('.bt-device').count()==2
    button("device:"+KEYS).tap()
    assert KEYS in panel.inner_text() and PAD not in panel.inner_text()
    button("cancel").tap()
    button("players").tap()
    one,two=[button("player:"+p["id"]) for p in players]
    assert 'ABCD1' in one.inner_text() and 'ABCD2' in two.inner_text()
    # Keep both pads below the menu-navigation threshold. Read the actual
    # player grid, including simultaneous movements and a late duplicate.
    page.evaluate("""()=>{
        const pad=()=>({id:'Pro Controller (Vendor: 1234 Product: 5678)',
          axes:[0,0],buttons:[],connected:true});
        window.coopPads=[pad(),pad()];
        navigator.getGamepads=()=>window.coopPads;
        window.coopPads[1].axes[0]=-.55;
    }""")
    try:
        two.locator('.bt-held').wait_for()
        assert not one.locator('.bt-held').is_visible()
        page.evaluate('window.coopPads[0].axes[0]=.55')
        one.locator('.bt-held').wait_for()
        assert two.locator('.bt-held').is_visible()
        page.evaluate('window.coopPads.shift()')
        panel.locator('.bt-held:visible').first.wait_for(state='hidden')
    finally:
        page.evaluate('()=>{delete navigator.getGamepads;delete window.coopPads}')
    two.tap()
    button("place:1").tap()
    panel.locator('.bt-slot.current:has-text("Controller 1 · Master"):has-text("ABCD2")').wait_for()
    assert [p['slot'] for p in players]==[2,1]
    assert page.evaluate("""()=>{
        const a={id:'Pro Controller (Vendor: 1234 Product: 5678)'}, b={...a};
        return !window.zockoMenuPad(a,[a,b])&&window.zockoMenuPad(b,[a,b])
    }""")
    # Restore connection order using A. The first pad takes over the menu.
    button("players-auto").focus()
    gamepad("a")
    button("players-auto").wait_for(state="detached")
    assert [p['slot'] for p in players]==[1,2]
    assert one.evaluate("el=>el.classList.contains('sel')&&el.classList.contains('current')")
    assert page.evaluate("""()=>{
        const a={id:'Pro Controller (Vendor: 1234 Product: 5678)'}, b={...a};
        return zockoMenuPad(a,[a,b])&&!zockoMenuPad(b,[a,b])
    }""")
    gamepad("b")
    print("OK · Two same-name Pro Controllers, separate pairing targets, seat change and automatic master reset")
    # The Bluetooth link can precede the gamepad input device.
    # Both Pro bridges and Xbox share VID/PID but appear in a different
    # order to Chromium. Bridge 1 must not match bridge 10.
    players[:]=[dict(original[0],order=2)]
    pro=[dict(pad,name="Pro Controller",id=addr,paired=True,connected=True,playerId=None)
         for addr in (PAD,KEYS)]
    state["devices"]=pro[:1]
    first,second=[button("device:"+d["id"]) for d in pro]
    first.get_by_text("Noch keine Spieleingabe",exact=False).wait_for()
    first.tap()
    assert "Warte kurz" in panel.inner_text()
    gamepad("b")
    pro[0].update(inputStatus="driver",connectedOrder=1)
    pro[1].update(inputStatus="missing",connectedOrder=2)
    state["devices"]=list(reversed(pro))
    first.get_by_text("Controller-Treiber",exact=False).wait_for()
    button("players").tap()
    pending=panel.locator(".bt-slot")
    assert "Controller-Treiber" in pending.nth(1).inner_text()
    assert "Bluetooth-Eingabeprofil" in pending.nth(2).inner_text()
    assert panel.locator("#bt-live").inner_text().split()[1]=="1"
    # A reserved seat must never show a ready player while the controller blinks.
    before=[p for p in calls if p["action"] in ("bt-connect","bt-disconnect","bt-pair","bt-forget")]
    for action, phrase in (("request","verbindet die Tasten"), ("retry","erneut an"),
                           ("reset","Verbindung neu"), ("failed","Keine Eingabe erkannt")):
        pro[1]["inputAction"]=action
        pending.nth(2).get_by_text(phrase,exact=False).wait_for()
        assert "Eingabe ausstehend" in pending.nth(2).inner_text()
        assert panel.locator("#bt-live").inner_text().split()[1]=="1"
    assert before==[p for p in calls if p["action"] in ("bt-connect","bt-disconnect","bt-pair","bt-forget")]
    # A missing PS4-style pad can be retried from its reserved seat. Never
    # disconnect player 1 or treat the failed seat as a usable gamepad.
    pro[1]["name"]="Wireless Controller"
    pro[1].update(padModel="054C:09CC",inputReply="accepted")
    second.get_by_text("Wireless Controller",exact=False).wait_for()
    second.get_by_text("054C:09CC · Profil bestätigt",exact=False).wait_for()
    assert not panel.locator(".bt-slot.current:has-text('Wireless Controller')").count()
    second.tap()
    button("connect").wait_for()
    assert button("connect").inner_text()=="Eingabe verbinden"
    button("connect").tap()
    second.wait_for()
    assert [p for p in calls if p["action"] in ("bt-connect","bt-disconnect","bt-pair","bt-forget")]==before+[{"action":"bt-connect","id":KEYS}]
    assert panel.locator("#bt-live").inner_text().split()[1]=="1"
    # A DS4 can be bonded on a Pi while its Bluetooth input is still pending.
    # Profile replies alone never create a player or trigger a UI-side retry.
    start=len(calls)
    state["message"]="Verbunden."
    pro[1].update(bonded=True,trusted=True)
    for action,reply,phrase in (("settling","pending","Bluetooth schließt die Verbindung ab"),
                                ("retry","socket","Eingabekanal blockiert"),
                                ("retry","interrupted","Eingabekanal unterbrochen"),
                                ("retry","timeout","Antwort fehlt"),
                                ("retry","refused","Verbindungsversuch abgelehnt"),
                                ("failed","unknown","Profilaufbau fehlgeschlagen")):
        pro[1].update(inputAction=action,inputReply=reply)
        pending.nth(2).get_by_text(phrase,exact=False).wait_for()
        assert "Eingabe ausstehend" in pending.nth(2).inner_text()
        assert not panel.locator(".bt-message").count()
        if action!="failed":
            assert not second.count()
            if action=="retry":
                assert "erneut an" in pending.nth(2).inner_text()
    state["message"]=""
    pro[1].update(inputReply="auth")
    second.get_by_text("Kopplung abgewiesen",exact=False).wait_for()
    second.tap()
    assert "SHARE + PS" in panel.inner_text() and "Geräte suchen" in panel.inner_text()
    assert "Kopplung gespeichert" not in panel.inner_text()
    assert button("ask").count() and not any(button(k).count() for k in ("trust","connect","relink","pair"))
    button("ask").tap()
    assert button("cancel").evaluate("b=>b.classList.contains('sel')")
    assert button("forget").count() and not button("forget-scan").count()
    gamepad("b")
    gamepad("b")
    pro[1].update(inputAction="auth",padModel="054C:05C4")
    second.get_by_text("054C:05C4",exact=False).wait_for()
    second.tap()
    assert "Kopplung abgewiesen" in panel.inner_text() and not button("connect").count()
    gamepad("b")
    pro[1].update(inputAction="failed",padModel="054C:09CC",inputReply="socket",canRelink=True)
    second.get_by_text("Keine Eingabe erkannt. Wähle „Pad neu verbinden“",exact=False).wait_for()
    pro[1]["inputStatus"]="driver"
    second.get_by_text("Controller-Treiber noch nicht bereit. Wähle „Pad neu verbinden“",exact=False).wait_for()
    assert "Keine Eingabe erkannt" not in second.inner_text()
    second.tap()
    button("relink").wait_for()
    assert "drücke kurz die PS-Taste" in panel.inner_text()
    assert not button("connect").count()
    check_panel(panel)
    assert all(c["action"]=="bt-status" for c in calls[start:])
    pro[1].update(inputStatus="missing",inputReply=None)
    button("relink").tap()
    pending.nth(2).get_by_text("Verbindung neu",exact=False).wait_for()
    assert [p for p in calls if p["action"]=="bt-relink"]==[{"action":"bt-relink","id":KEYS}]
    pro[1].update(inputAction="failed")
    second.get_by_text("Eingabe verbinden",exact=False).wait_for()
    print("OK · Pi 5 · DS4-Status, abgewiesene Kopplung und gezielte Wiederverbindung")
    # Reproduce the connected but unpaired Wireless Controller from 0.12.35.
    # Opening either screen (including a background status refresh) must not
    # initiate pairing, scan the room or disconnect the other controller.
    # CablePairing alone reports paired=True even though BlueZ still needs a bond.
    for paired,mode in ((False,"unpaired"),(True,"unpaired"),(True,"temporary")):
        start=len(calls)
        pro[1].update(paired=paired,inputAction=mode,inputReply=None,bonded=False,trusted=False)
        second.get_by_text("Kopplung fehlt" if mode=="unpaired" else "vorübergehend gekoppelt",exact=False).wait_for()
        assert "Eingabe ausstehend" in second.inner_text() and not state["scanning"]
        second.tap()
        assert button("pair").inner_text()=="Jetzt koppeln"
        assert button("cancel").evaluate("b=>b.classList.contains('sel')")
        assert button("disconnect").count() and not button("connect").count()
        gamepad("b")
        assert pending.nth(2).is_visible()
        gamepad("b")
        second.tap()
        assert KEYS in panel.inner_text() and button("pair").inner_text()=="Jetzt koppeln"
        assert all(c["action"]=="bt-status" for c in calls[start:])
        button("pair").tap()
        second.get_by_text("Eingabe verbinden",exact=False).wait_for()
        second.get_by_text("Kopplung gespeichert",exact=False).wait_for()
        assert [c for c in calls[start:] if c["action"]!="bt-status"]==[{"action":"bt-pair","id":KEYS}]
        assert panel.locator("#bt-live").inner_text().split()[1]=="1"
        button("players").tap()
        assert "Eingabe ausstehend" in pending.nth(2).inner_text()
    print("OK · Wireless Controller · direkte Kopplung ohne Suche nur nach ausdrücklicher Auswahl")
    start=len(calls)
    pro[1].update(trusted=False)
    second.get_by_text("Pad freigeben",exact=False).wait_for()
    second.tap()
    assert button("trust").inner_text()=="Pad freigeben"
    assert not button("connect").count() and not button("pair").count()
    assert all(c["action"]=="bt-status" for c in calls[start:])
    button("trust").tap()
    second.get_by_text("Eingabe verbinden",exact=False).wait_for()
    assert [c for c in calls[start:] if c["action"]!="bt-status"]==[{"action":"bt-trust","id":KEYS}]
    pro[1]["name"]="Pro Controller"
    pro[1].pop("padModel")
    pro[1].pop("bonded")
    pro[1].pop("trusted")
    pro[1].pop("inputReply")
    gamepad("b")
    second.tap()
    assert button("connect").inner_text()=="Eingabe verbinden"
    assert not button("pair").count()
    gamepad("b")
    pro[1].pop("inputAction")
    first.focus()
    for i,number in enumerate((1,10)):
        key='deaf'+str(i)*28
        players.append(dict(original[0],name="Pro Controller",kind="pro",order=i,slot=i+2,wireless=True,
                            id=key,proxy=f"ZOCKO Pro Controller {number}"))
        pro[i]["playerId"]=key
    state["devices"]=pro.copy()
    second.get_by_text("Spieler 3",exact=True).wait_for()
    assert first.locator('.bt-seat').inner_text()=="Spieler 2"
    assert first.evaluate("el=>el===document.activeElement&&el.classList.contains('sel')")
    assert "Pro Controller" not in panel.locator('.bt-wired').inner_text()
    assert panel.locator("#bt-live").inner_text().split()[1]=="3"
    assert page.evaluate("""()=>{
        const xbox={id:"Microsoft X-Box 360 pad (STANDARD GAMEPAD Vendor: 045e Product: 028e)"};
        const one={id:"ZOCKO Pro Controller 1 (STANDARD GAMEPAD Vendor: 045e Product: 028e)"};
        const two={id:"ZOCKO Pro Controller 10 (Vendor: 045e Product: 028e)"};
        const list=[two,null,xbox,one];
        const output={id:"ZOCKO Player 1 (STANDARD GAMEPAD Vendor: 045e Product: 028e)"};
        if(zockoMenuPad(output,[output,xbox])||!zockoMenuPad(xbox,[output,xbox]))return false;
        return zockoMenuPad(xbox,list)&&!zockoMenuPad(one,list)&&!zockoMenuPad(two,list)
             && !zockoMenuPad(one,[one,two]) && zockoMenuPad(xbox,[xbox]);
    }""")
    # Exercise the actual browser polling loop, not just its filter.
    assert page.evaluate("""async()=>{
        const frame=()=>new Promise(resolve=>requestAnimationFrame(resolve));
        const active=()=>document.querySelector('#bt-panel button.sel')?.dataset.action;
        const pads=['ZOCKO Pro Controller 10','ZOCKO Pro Controller 1','Microsoft X-Box 360 pad']
           .map((name,index)=>({id:name+' (STANDARD GAMEPAD Vendor: 045e Product: 028e)',
                connected:true,index,axes:[],mapping:'standard',buttons:Array.from({length:17},()=>({pressed:false}))}));
        const tap=async pad=>{
            pad.buttons[13].pressed=true;
            await frame();
            pad.buttons[13].pressed=false;
            await frame();
        };
        navigator.getGamepads=()=>pads;
        try{
            await frame();
            const was=active();
            await tap(pads[0]);
            await tap(pads[1]);
            if(!was||active()!==was)return false;
            await tap(pads[2]);
            return active()!==was;
        }finally{delete navigator.getGamepads}
    }""")
    button("players").tap()
    button("player:"+players[1]["id"]).tap()
    assert not button("place:1").count() and "Bluetooth" in button("place:2").inner_text()
    # Removing a selected gamepad cannot trap focus in the seat picker.
    saved_pro=players.pop(1)
    pro[0]["playerId"]=None
    players[1]["slot"]=2
    panel.locator('.bt-players [role="status"]').wait_for()
    assert not panel.locator('[data-action^="os:bt:place:"]').count()
    gamepad("b")
    first.get_by_text("Noch keine Spieleingabe",exact=False).wait_for()
    players[:]=[dict(saved_pro,slot=1),players[1]]
    pro[0]["playerId"]=saved_pro["id"]
    first.get_by_text("Spieler 1",exact=True).wait_for()
    assert not panel.locator(".bt-wired").count()
    assert page.evaluate("""()=>{
        const one={id:"ZOCKO Pro Controller 1 (STANDARD GAMEPAD Vendor: 045e Product: 028e)"};
        const two={id:"ZOCKO Pro Controller 10 (Vendor: 045e Product: 028e)"};
        const other={id:"ZOCKO Pro Controller 1 (Vendor: 1234 Product: 5678)"};
        return zockoMenuPad(one,[two,one])&&!zockoMenuPad(two,[two,one])&&!zockoMenuPad(two,[two])
            && !zockoMenuPad(other,[other,one]);
    }""")
    # Four wired pads keep all four places. A waiting gamepad must
    # still allow B to leave the picker without assigning another seat.
    players[:]=[dict(original[0],slot=i,id=str(i)*32,order=i-1) for i in range(1,5)] + [dict(saved_pro,slot=0)]
    state["devices"]=pro[:1]
    first.get_by_text("Wartet auf freien Platz",exact=True).wait_for()
    button("players").tap()
    button("player:"+saved_pro["id"]).tap()
    assert "Alle vier Plätze" in panel.inner_text()
    assert button("players").evaluate("el=>el.classList.contains('sel')")
    gamepad("b")
    gamepad("b")
    assert button("players").is_visible()
    players[:]=original
    state["devices"]=[]
    print("OK · Pro links, delayed input, USB priority, no phantom USB pads, bridge numbers and hotplug focus")
    page.set_viewport_size(dict(width=960, height=540))
    gamepad("b")
    panel.wait_for(state="detached")
    page.wait_for_timeout(200)
    assert calls[-1] == {"action": "bt-close"}
    # Chromium can report a different VID/PID for the only controller.
    # Never infer a master from a single visible pad in a multiplayer setup.
    players[:]=original[:1]
    page.reload()
    page.locator('[data-action="page:3"]').first.wait_for()
    wait_for_probe(page, """()=>{
        const pad={id:'Gamepad (Vendor: 1234 Product: 5678)'};
        const master={id:'Xbox (Vendor: 045e Product: 028e)'};
        return !zockoMenuPad(pad,[pad,master]) && zockoMenuPad(master,[pad,master]);
    }""")
    assert page.evaluate("""()=>{
        const pad={id:'Gamepad (Vendor: 1234 Product: 5678)'};
        return zockoMenuPad(pad,[null,pad,{connected:false}]) &&
            !zockoMenuPad(pad,[pad,{id:'Another gamepad'}]);
    }""")
    players[:]=[dict(original[0],slot=2,bus=5),dict(original[2],slot=1)]
    assert not page.evaluate("""()=>{
        window.dispatchEvent(new Event('gamepadconnected'));
        const pad={id:'PS4 (Vendor: 054c Product: 09cc)'};
        return zockoMenuPad(pad,[pad]);
    }""")
    wait_for_probe(page, """()=>{
        const pad={id:'Xbox (Vendor: 045e Product: 028e)'},master={id:'PS4 (Vendor: 054c Product: 09cc)'};
        return zockoMenuPad(master,[pad,master]) && !zockoMenuPad(pad,[pad]);
    }""")
    players[:]=[dict(saved_pro,slot=1)]
    page.evaluate("window.dispatchEvent(new Event('gamepaddisconnected'))")
    page.locator("#toast").filter(has_text="Spieler 1 · Pro Controller").wait_for()
    assert page.evaluate("""()=>{
        const pad={id:'Generic (Vendor: 1234 Product: 5678)'};
        return zockoMenuPad(pad,[pad]);
    }""")
    # USB plugged in after a Pro pad must take over, without moving the
    # selection or interpreting any device-controlled text as HTML.
    current=page.locator("#frame button.sel").first.get_attribute("data-action")
    players[:]=[dict(original[0],name='<img src=x> Xbox',order=1),dict(saved_pro,slot=2,order=0)]
    page.evaluate("window.dispatchEvent(new Event('gamepadconnected'))")
    toast=page.locator("#toast")
    toast.filter(has_text="Spieler 1 · <img src=x> Xbox · USB").wait_for()
    assert not toast.locator("img").count()
    assert page.locator("#frame button.sel").first.get_attribute("data-action")==current
    assert page.evaluate("""()=>{
        const pro={id:'ZOCKO Pro Controller 1 (Vendor: 045e Product: 028e)'};
        const usb={id:'Xbox (Vendor: 045e Product: 028e)'};
        return zockoMenuPad(usb,[pro,usb])&&!zockoMenuPad(pro,[pro,usb]);
    }""")
    players[:]=[dict(saved_pro,slot=1)]
    page.evaluate("window.dispatchEvent(new Event('gamepaddisconnected'))")
    toast.filter(has_text="Spieler 1 · Pro Controller").wait_for()
    assert page.evaluate("""()=>{
        const pro={id:'ZOCKO Pro Controller 1 (Vendor: 045e Product: 028e)'};
        return zockoMenuPad(pro,[pro]);
    }""")
    players[:]=original
    print("OK · Single remapped ID, secondary pad blocked, USB takeover and removal, plain-text seat notice")
    assert not panel.count()
    assert page.evaluate("localStorage.getItem('zocko.osPadReady')") == "true"
    page.evaluate("localStorage.removeItem('zocko.osPadReady')")
    assert marker["ready"]
    page.reload()
    wait_for_probe(page, "() => localStorage.getItem('zocko.osPadReady')==='true'")
    assert not panel.count()
    marker["ready"]=False
    page.evaluate("localStorage.removeItem('zocko.osPadReady')")
    state["devices"]=[dict(pad, paired=True, connected=False, kind="pad")]
    page.reload()
    wait_for_probe(page, "() => localStorage.getItem('zocko.osPadReady')==='true'")
    assert not panel.count() and marker["ready"]
    state["devices"]=[]
    marker["ready"]=False
    page.evaluate("localStorage.removeItem('zocko.osPadReady')")
    page.reload()
    button("done").click()
    panel.wait_for(state="detached")
    print("OK · erster Start, neun Bildschirmgrößen bis 4K, Überspringen per B und Maus, lokales Profil")

    system()
    button("usb").tap()
    button("reject").wait_for()
    assert button("reject").evaluate("b=>b.classList.contains('sel')")
    before=sum(c["action"] in ("bt-stop","bt-close") for c in calls)
    button("done").click()
    assert panel.is_visible() and before==sum(c["action"] in ("bt-stop","bt-close") for c in calls)
    button("reject").focus()
    # On a narrow display the confirmation wraps below the rejection.
    size = page.viewport_size
    page.set_viewport_size(dict(width=320, height=568))
    gamepad("down")
    assert button("accept").evaluate("b=>b.classList.contains('sel')")
    gamepad("up")
    assert button("reject").evaluate("b=>b.classList.contains('sel')")
    page.set_viewport_size(size)
    assert not any(c["action"] == "bt-accept" for c in calls)
    page.keyboard.press("ArrowRight")
    page.keyboard.press("Enter")
    button("scan").wait_for()
    assert {"action": "bt-accept", "token": "usb"} in calls
    button("scan").tap()
    device = button("device:" + PAD)
    device.focus()
    for width, height in ((320, 568), (640, 320), (960, 540)):
        page.set_viewport_size(dict(width=width, height=height))
        assert page.locator("#bt-body").evaluate("el=>el.scrollWidth<=el.clientWidth+1"), width
    state["inputs"].append(dict(name="Maus 2", kind="mouse", bus="usb"))
    page.get_by_text("Maus 2", exact=True).wait_for()
    assert device.evaluate("b=>b.classList.contains('sel')&&b===document.activeElement")
    assert not panel.locator("img").count()
    gamepad("a")
    button("pair").tap()
    page.get_by_text("012345", exact=True).wait_for()
    cover()
    state["message"]="Kopplung läuft"
    page.get_by_text(state["message"], exact=True).wait_for()
    assert page.evaluate("padReads")==0 and button("accept").is_visible()
    assert calls[-1]=={"action":"bt-status"} and state["prompt"]["token"]=="number"
    state["message"]=""
    uncover()
    assert not panel.locator("img").count()
    page.set_viewport_size(dict(width=3840, height=2160))
    check_panel(panel)
    assert panel.evaluate("""p=>{
      const body=p.querySelector('#bt-body'), code=p.querySelector('.bt-code');
      const r=code.getBoundingClientRect();
      return code.textContent==='012345' && body.scrollHeight<=body.clientHeight+1 &&
        r.height>=100 && parseFloat(getComputedStyle(code).fontSize)>=80 &&
        code.contains(document.elementFromPoint(r.left+r.width/2,r.top+r.height/2));
    }"""), "UHD pairing code must be legible without scrolling"
    page.set_viewport_size(dict(width=960, height=540))
    button("accept").click()
    device.wait_for()
    assert "Verbunden" in device.inner_text()
    assert {"action": "bt-pair", "id": PAD} in calls
    assert {"action": "bt-accept", "token": "number"} in calls
    print("OK · USB-Bestätigung, Bluetooth-Suche, Fokus bei neuen Geräten, Vergleichscode mit führender Null")

    for action in ("disconnect", "connect"):
        device.click()
        button(action).click()
        device.wait_for()
        assert {"action": "bt-" + action, "id": PAD} in calls
    device.click()
    button("ask").tap()
    assert not button("forget-scan").count(), "no shortcut on a connected pad"
    page.keyboard.press("Escape")
    assert not any(c["action"] == "bt-forget" for c in calls)
    button("ask").tap()
    button("forget").tap()
    button("scan").wait_for()
    assert not device.count()
    assert {"action": "bt-forget", "id": PAD} in calls
    button("device:" + KEYS).click()
    button("pair").tap()
    page.get_by_text("012345", exact=True).wait_for()
    assert not button("accept").count()
    assert "Enter" in panel.inner_text()
    gamepad("b")
    button("scan").wait_for()
    assert {"action": "bt-reject", "token": "display"} in calls
    page.keyboard.press("Escape")
    panel.wait_for(state="detached")

    nintendo.extend(dict(id="20:10:01:02:03:0" + str(i), name=name, kind="pad", paired=False, connected=False)
                    for i, name in enumerate(("20-10-01-02-03-00", "Joy-Con (R)", "Nintendo RVL-CNT-01",
                                              "Nintendo RVL-CNT-01-TR")))
    left, right, remote, plus = ["device:" + d["id"] for d in nintendo]
    system()
    button("joy").click()
    button("scan").tap()
    assert "Name noch unbekannt" in button(left).inner_text()
    assert not button(remote).count() and not button("device:" + PAD).count()
    button(left).focus()
    nintendo[0]["name"] = "Joy-Con (L)"
    button(left).get_by_text("Joy-Con (L)", exact=True).wait_for()
    assert button(left).evaluate("b=>b===document.activeElement")
    assert not any(c.get("id") == nintendo[0]["id"] for c in calls)
    gamepad("a")
    button("pair").tap()
    assert "Zweiten Joy-Con suchen" in button("scan").inner_text()
    assert panel.locator(".bt-paired").inner_text() == "L · Verbunden"
    button("scan").tap()
    button(right).click()
    button("pair").tap()
    button("scan").wait_for()
    assert panel.locator(".bt-paired").count() == 2
    button("overview").click()
    button("wii").tap()
    toggle = button("real-wii")
    assert "Aus" in toggle.inner_text() and "Sensorleiste mit Bluetooth-Adapter" in panel.inner_text()
    toggle.tap()
    page.get_by_text("Real Wii Remote · Ein", exact=True).wait_for()
    button("overview").click()
    button("wii").tap()
    assert "Ein" in toggle.inner_text()
    toggle.click()
    page.get_by_text("Real Wii Remote · Aus", exact=True).wait_for()
    assert [c["enabled"] for c in calls if c["action"] == "bt-real-wii"] == [True, False]
    button("scan").tap()
    button(remote).wait_for()
    assert panel.locator(".bt-device").count() == 2 and not button(right).count()
    button(plus).tap()
    button("pair").tap()
    button("scan").wait_for()
    assert "Verbunden" in button(plus).inner_text()
    assert [c["id"] for c in calls if c["action"] == "bt-pair"][-3:] == [nintendo[i]["id"] for i in (0, 1, 3)]
    page.keyboard.press("Escape")
    button("wii").wait_for()
    button("done").tap()
    panel.wait_for(state="detached")
    state.update(devices=[])
    nintendo.clear()
    print("OK · Nintendo-Anleitungen, Namensauflösung, Joy-Con einzeln, Wii Remote und Wii Remote Plus")
    state["devices"] = [dict(pad, id=f"02:34:56:78:90:{i:02X}",
                             name=("W"*52 if i == 7 else f"Controller {i+1}")) for i in range(16)]
    for width, height in ((3840, 2160), (1920, 1080), (640, 320), (320, 568)):
        page.set_viewport_size(dict(width=width, height=height))
        system()
        devices = panel.locator('[data-action^="os:bt:device:"]')
        devices.nth(15).wait_for()
        check_panel(panel, overview=True)
        check_device_navigation(panel)
        # Up from the footer selects the last device. A/B must return to the
        # same item even when the OS changes the discovery order on each poll.
        gamepad("up")
        last = devices.last.get_attribute("data-action")
        assert devices.last.evaluate("b=>b.classList.contains('sel')"), width
        if width == 3840:
            for w, h in ((1280, 720), (3840, 2160)):
                page.set_viewport_size(dict(width=w, height=h))
                # Wait for the application's own resize handler. A locator
                # click or focus() here could hide a broken scroll position.
                wait_for_probe(page, """([width,key])=>{
                  const b=document.querySelector('#bt-body button.sel');
                  if(innerWidth!==width||b?.dataset.action!==key)return false;
                  const r=b.getBoundingClientRect(), body=b.closest('#bt-body').getBoundingClientRect();
                  return r.top>=body.top-1 && r.bottom<=body.bottom+1 &&
                    b.contains(document.elementFromPoint(r.left+r.width/2,r.top+r.height/2));
                }""", arg=[w, last])
                check_panel(panel, overview=True)
        gamepad("a")
        button("cancel").wait_for()
        gamepad("b")
        assert panel.locator("button.sel").get_attribute("data-action") == last, width
        gamepad("b")
        panel.wait_for(state="detached")
    print("OK · Systemcontroller bis 4K, alle Geräte per Gamepad erreichbar, Fokus nach Zurück")
    # Leaving a list during a background connection is not a disconnect.
    page.set_viewport_size(dict(width=1280,height=720))
    target=next(d for d in state["devices"] if d["id"]==slow_pad)
    target.update(name="ACEGAMER Wireless Controller", paired=True, bonded=True,
                  trusted=True, connected=False, autoLink="ready")
    system()
    entry=button("device:"+slow_pad)
    entry.get_by_text("Automatik aktiv",exact=False).wait_for()
    entry.tap()
    assert "geschlossenem Menü" in panel.inner_text() and not button("pair").count()
    target.update(autoLink="paused")
    panel.get_by_text("Automatik pausiert",exact=False).wait_for()
    assert button("connect").count()
    target.update(autoLink="permission",trusted=False)
    panel.get_by_text("automatische Verbindung freizugeben",exact=False).wait_for()
    target.update(autoLink="lost",trusted=True,linkReason="remote")
    panel.get_by_text("Pad hat getrennt",exact=False).wait_for()
    target.update(linkReason="local")
    panel.get_by_text("Konsole hat getrennt",exact=False).wait_for()
    target.pop("linkReason")
    button("cancel").tap()
    target.update(autoLink="trying",trusted=True)
    entry.get_by_text("Verbindung läuft",exact=False).wait_for()
    start=len(calls)
    gamepad("b")
    panel.wait_for(state="detached")
    page.wait_for_timeout(250)
    assert [c["action"] for c in calls[start:] if c["action"]!="bt-status"]==["bt-close"]
    target.pop("autoLink")
    # A temporary session can still advertise "paired" after disconnect.
    # Keep the pairing result in view even with 16 devices in the list.
    page.set_viewport_size(dict(width=1280,height=720))
    target=next(d for d in state["devices"] if d["id"]==slow_pad)
    target.update(name="ACEGAMER Wireless Controller", paired=True, bonded=False,
                  trusted=False, connected=False, temporary=True)
    state.update(scanning=False)
    start=len(calls)
    system()
    entry=button("device:"+slow_pad)
    entry.get_by_text("Dauerhafte Kopplung unbestätigt",exact=False).wait_for()
    entry.tap()
    assert "noch nicht bestätigt" in panel.inner_text() and not button("pair").count()
    assert not button("connect").count()
    button("scan").tap()
    button("pair").wait_for()
    assert slow_pad in panel.inner_text() and button("cancel").evaluate("b=>b.classList.contains('sel')")
    assert [c for c in calls[start:] if c["action"]!="bt-status"]==[{"action":"bt-scan"}]
    start=len(calls)
    assert button("pair").inner_text()=="Jetzt koppeln" and not button("connect").count()
    button("pair").focus()
    gamepad("a")
    progress=panel.locator(".bt-pairing")
    progress.wait_for()
    assert slow_pad in progress.inner_text() and target["name"] in progress.inner_text()
    assert button("done").evaluate("b=>b.classList.contains('sel')")
    gamepad("a")
    gamepad("b")
    assert button("stop").is_visible() and not button("pair").count()
    # A transient BlueZ device removal must not strand the operation.
    state["devices"].remove(target)
    state.update(message="Kopplung wird erneut versucht.")
    panel.get_by_text(state["message"],exact=True).wait_for()
    assert slow_pad in progress.inner_text() and button("stop").is_visible()
    state["devices"].append(target)
    # Simulate another A press as soon as the prompt replaces the progress
    # dialog, even if the Python test runner is heavily scheduled.
    panel.evaluate("""p=>{
        const observer=new MutationObserver(()=>{
            if(!p.querySelector('[data-action="os:bt:reject"].sel'))return;
            observer.disconnect();
            padKey('a','test');padKeyUp('a','test');
            window.testPromptPress=true;
        });
        observer.observe(p,{subtree:true,childList:true});
    }""")
    state.update(prompt=dict(name=target["name"],token="late",code="000000",mode="confirm",pad=True))
    button("accept").wait_for()
    assert not progress.count() and button("reject").evaluate("b=>b.classList.contains('sel')")
    assert "Ohne Anzeige" in panel.inner_text() and button("accept").inner_text()=="Kopplung bestätigen"
    assert panel.locator(".bt-code").inner_text()=="000000" and page.evaluate("window.testPromptPress")
    assert "nach rechts" in panel.inner_text()
    gamepad("right")
    gamepad("a")
    progress.wait_for()
    assert not button("pair").count() and not button("accept").count()
    assert [c for c in calls[start:] if c["action"]!="bt-status"]==[
        {"action":"bt-pair","id":slow_pad},{"action":"bt-accept","token":"late"}]
    target.pop("canPair")
    target.update(connected=True,playerId=None,inputAction="temporary",restartPair=True)
    state.update(busy=False, pairingId="", pairError="timeout",message="Kopplung fehlgeschlagen. <img src=x>")
    panel.locator(".bt-error").wait_for()
    assert "SHARE + PS" in panel.locator(".bt-error").inner_text()
    assert not panel.locator("img").count() and entry.evaluate("b=>b.classList.contains('sel')")
    for width,height in ((1280,720),(640,320),(320,568),(1920,1080)):
        page.set_viewport_size(dict(width=width,height=height))
        check_panel(panel)
        wait_for_probe(page, """()=> {
            const el=document.querySelector('#bt-feedback .bt-error');
            const r=el.getBoundingClientRect();
            return el.textContent.includes('fehlgeschlagen') &&
              el.contains(document.elementFromPoint(r.left+r.width/2,r.top+r.height/2));
        }""")
    entry.click()
    assert "vorübergehende Verbindung" in panel.inner_text() and not button("connect").count()
    button("pair").tap()
    progress.wait_for()
    assert not panel.locator(".bt-error").count()
    button("stop").tap()
    entry.wait_for()
    assert sum(c["action"]=="bt-stop" for c in calls[start:])==1
    entry.click()
    button("pair").click()
    progress.wait_for()
    target.update(paired=True,bonded=True,trusted=True,inputStatus="missing",inputAction="request",temporary=False,restartPair=False)
    state.update(busy=False,pairingId="",message="Bluetooth-Kopplung bestätigt.")
    entry.get_by_text("Noch keine Spieleingabe",exact=False).wait_for()
    assert "Kopplung gespeichert" in entry.inner_text() and not entry.locator(".bt-seat").count()
    players.append(dict(original[2],slot=4,order=3,id="e"*32,name=target["name"]))
    target.update(playerId=players[-1]["id"])
    entry.get_by_text("Spieler 4",exact=True).wait_for()
    assert entry.evaluate("b=>b.classList.contains('sel')")
    players.pop()
    gamepad("b")
    panel.wait_for(state="detached")
    state.update(devices=[],message="")
    print("OK · Vorübergehende Kopplung, Fortschritt, verspätete Bestätigung, sichtbare Fehler und Abbruch")
    # A previously saved pad changed hosts. The old bond may only be
    # removed explicitly, and success starts discovery, never pairing.
    pad.update(name="ACEGAMER Wireless Controller", paired=True, bonded=True, autoLink="auth")
    other=dict(pad,id=slow_pad,autoLink="wired")
    nearby.append(other)
    state.update(devices=nearby[:])
    system()
    start=len(calls)
    button("device:"+slow_pad).tap()
    button("ask").tap()
    assert not button("forget-scan").count(), "no shortcut on a USB pad"
    gamepad("b")
    gamepad("b")
    device.get_by_text("Kopplung abgewiesen",exact=False).wait_for()
    device.tap()
    assert "AK1" in panel.inner_text() and "Entfernen und suchen" in panel.inner_text()
    button("ask").tap()
    assert button("cancel").evaluate("b=>b.classList.contains('sel')")
    assert PAD in panel.inner_text() and slow_pad not in panel.inner_text()
    gamepad("b")
    button("ask").tap()
    pad.update(connected=True)
    button("disconnect").wait_for()
    assert not button("forget-scan").count(), "confirmation expired on reconnect"
    pad.update(connected=False,autoLink="trying")
    button("connect").wait_for()
    assert "GALAXIO verbindet das Pad" in panel.inner_text()
    button("ask").tap()
    assert not [c for c in calls[start:] if c["action"]!="bt-status"]
    failed_forget=True
    button("forget-scan").tap()
    panel.get_by_text("Kopplung konnte nicht entfernt werden.",exact=True).wait_for()
    assert pad["paired"] and [c for c in calls[start:] if c["action"]!="bt-status"]==[{"action":"bt-forget","id":PAD}]
    failed_forget=False
    start=len(calls)
    device.tap()
    button("ask").tap()
    button("forget-scan").tap()
    button("stop").wait_for()
    assert "SHARE + PS" in panel.locator("#bt-feedback").inner_text()
    assert PAD in panel.locator("#bt-feedback").inner_text()
    assert other["paired"] and button("device:"+slow_pad).is_visible() and not pad["paired"]
    device.tap()
    button("pair").wait_for()
    assert "SHARE + PS" in panel.inner_text()
    assert [c for c in calls[start:] if c["action"]!="bt-status"]==[{"action":"bt-forget","id":PAD},{"action":"bt-scan"}]
    gamepad("b")
    button("stop").tap()
    button("done").tap()
    panel.wait_for(state="detached")
    print("OK · ACEGAMER · gezieltes Entfernen, neue Suche nur nach Erfolg, kein automatisches Koppeln")
    state.update(powered=False,devices=[],message="")
    system()
    button("enable").click()
    button("scan").wait_for()
    failed_scan = True
    button("scan").click()
    error = panel.locator(".bt-error")
    error.wait_for()
    page.wait_for_timeout(2250)
    assert calls[-1] == {"action": "bt-status"}
    assert "Testfehler" in error.inner_text() and not panel.locator("img").count()
    button("done").tap()
    page.wait_for_timeout(200)
    count = len(calls)
    page.wait_for_timeout(1650)
    assert len(calls) == count and calls[-1] == {"action": "bt-close"}
    assert not errors, errors
    print("OK · Trennen, Verbinden, Entfernen mit Bestätigung, Tastaturcode, Radio und Ende aller Abfragen")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("zocko", type=Path, nargs="?", default=Path(__file__).resolve().parents[2])
    parser.add_argument("--chromium", default=os.environ.get("ZOCKO_CHROMIUM"))
    args = parser.parse_args()
    check_real_wii(args.zocko)
    source = install.frontend((args.zocko / "web/index.html").read_text(encoding="utf-8"))
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=args.chromium)
        check(browser, source)
        browser.close()
