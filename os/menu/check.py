"""Integration checks with a temporary launcher, fake hardware and a real browser."""
import argparse
import http.client
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
from unittest.mock import patch

import install


def verify_remote(server, launcher):
    def available(*names):
        return next(("/usr/bin/" + name for name in names if name in ("chiaki", "moonlight")), None)

    with patch.object(launcher, "executable", side_effect=available), patch.object(launcher, "launch") as launch:
        apps, _, _ = launcher.app_inventory()
        assert {app["id"] for app in apps if app["native"]} >= {"chiaki", "moonlight"}
        for client in ("chiaki", "moonlight"):
            server.next_launch = 0
            conn = http.client.HTTPConnection(server.host)
            conn.request("POST", server.session + "api/launch", json.dumps({"id": client}),
                         {"Content-Type": "application/json", "Origin": server.origin})
            reply = conn.getresponse()
            assert reply.status == 200 and json.load(reply)["ok"]
            conn.close()
            launch.assert_called_once_with(["/usr/bin/" + client])
            launch.reset_mock()
    server.next_launch = 0
    print("OK · OS inventory and local Remote Play launch for Chiaki and Moonlight")


def verify_service(osmenu, path):
    with patch.object(osmenu, "nm", side_effect=[
            "ethernet:disconnected\nwifi:connected\n",
            "*:75:WPA2:Home\\:LAN\n:3:WPA2:Home\\:LAN\n:80:WPA3:Gaming\n:90::Cafe\n:100:WPA2 802.1X:Firm\n"]):
        result = osmenu.dispatch({"action": "status"})
        assert result["wifi"] and not result["ethernet"] and result["current"] == "Home:LAN"
        assert result["networks"] == [{"ssid": "Gaming", "strength": 80, "kind": "sae"},
                                      {"ssid": "Home:LAN", "strength": 75, "kind": "wpa-psk"}]
    with patch.object(osmenu, "NETWORKS", path / "profiles"), patch.object(osmenu, "nm") as nm:
        for req in (None, False, [], {"action": True}, {"action": "shell"}, {"action": "off"},
                    {"action": "reboot", "confirm": "yes", "extra": "X"}, {"action": "poweroff"},
                    {"action": "connect", "ssid": "x", "password": "bad", "kind": "sae"},
                    {"action": "connect", "ssid": "x", "password": "Hello\nWorld!", "kind": "sae"},
                    {"action": "connect", "ssid": "x\ny", "password": "validKey", "kind": "sae"}):
            assert not osmenu.dispatch(req)["ok"]
        nm.assert_not_called()
        assert osmenu.connect("Test WLAN", "Abcd \\XYZ", "sae")["ok"]
        assert "Abcd" not in repr(nm.call_args_list) and "Test WLAN" not in repr(nm.call_args_list)
        profile = next(osmenu.NETWORKS.iterdir())
        assert profile.stat().st_mode & 0o777 == 0o600
        assert 'psk=Abcd\\s\\\\XYZ\n' in profile.read_text()
        assert 'ssid=84;101;115;116;32;87;76;65;78;\n' in profile.read_text()
        nm.side_effect = subprocess.CalledProcessError(1, ["nmcli"])
        assert not osmenu.connect("Wrong", "12345678", "wpa-psk")["ok"]
        assert list(osmenu.NETWORKS.iterdir()) == [profile]
    with patch.object(osmenu.os, "sync"), patch.object(osmenu.subprocess, "run") as run:
        for action in osmenu.POWER:
            assert osmenu.dispatch(dict(action=action, confirm="yes"))["ok"]
            assert run.call_args.args[0] == [osmenu.POWER[action]]
    client, peer = socket.socketpair(type=socket.SOCK_SEQPACKET)
    with patch.object(osmenu, 'USER', os.getuid()), client, peer:
        client.sendall(b'{"action":"invalid"}')
        osmenu.handle(peer)
        assert json.loads(client.recv(8192)) == {"ok":False}
    print("OK · NM scan, profile permissions, failure cleanup, fixed power commands, local socket")


def verify_intro(osmenu, path):
    setting = path / ".config/zocko/intro-mode"
    identity = path / "zocko-id"
    state = {"action": "intro-status"}
    save = {"action": "intro-set", "mode": "silent"}
    with patch.object(osmenu, "INTRO_MODE", setting), patch.object(osmenu, "OS_ID", identity), \
         patch.object(osmenu, "_system") as rpc, patch.object(osmenu, "os", wraps=os) as user:
        user.getuid.return_value = user.geteuid.return_value = osmenu.USER
        assert not osmenu.request(save)["ok"]
        identity.touch()
        user.geteuid.return_value = 0
        assert not osmenu.request(save)["ok"]
        user.geteuid.return_value = osmenu.USER
        assert osmenu.request(state) == {"ok": True, "mode": "sound"}
        for invalid in (dict(state, mode="sound"), {"action": "intro-set"}, {"action": "intro-play"},
                        dict(save, path="/tmp"), dict(save, mode="sound\n"), dict(save, mode=[])):
            assert not osmenu.request(invalid)["ok"]
        assert not setting.exists()
        assert not osmenu.dispatch(save)["ok"] and not osmenu.dispatch(state)["ok"]
        for mode in ("silent", "sound", "static"):
            assert osmenu.request(dict(save, mode=mode)) == osmenu.request(state) == {"ok": True, "mode": mode}
            assert setting.read_bytes() == (mode + "\n").encode() and setting.stat().st_mode & 0o777 == 0o600
        user.replace.side_effect = OSError("read-only")
        assert not osmenu.request(save)["ok"] and osmenu.request(state)["mode"] == "static"
        assert list(setting.parent.iterdir()) == [setting]
        setting.write_bytes(b"silent")
        assert osmenu.request(state)["mode"] == "silent"
        setting.write_bytes(b"silent\ninvalid")
        assert osmenu.request(state)["mode"] == "sound"
        rpc.assert_not_called()
    print("OK · Startup modes, atomic user setting, no privileged calls")


def browser(server, service, executable, launch):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=executable)
        page = browser.new_page(viewport={"width": 960, "height": 520}, has_touch=True)
        # The first-run flow is exercised separately in check_bluetooth.py.
        page.add_init_script("localStorage.setItem('zocko.osPadReady','true')")
        page.set_default_timeout(18000)
        errors = []
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.route("https://**", lambda r: r.abort())
        page.goto(server.origin + server.session)
        def tap(action):
            page.locator('[data-action="'+action+'"]').first.tap()
        def popup(action):
            page.locator('#popup [data-action="'+action+'"]').first.tap()

        tap("page:5")
        page.get_by_text("Installiert", exact=True).first.wait_for()
        assert "Webzugang" in page.locator("main").inner_text()
        assert "chiaki-ng" not in page.locator("main").inner_text().lower()
        for key, command in (('chiaki','/usr/bin/chiaki'), ('moonlight','/usr/bin/moonlight'),
                             ('xboxremote','screen:xboxremote')):
            tap('remote:help:'+key)
            assert page.locator('.remote-steps li').count()==3
            if key=='chiaki':
                assert 'Base64' in page.locator('#popup').inner_text()
            popup('dismiss')
            server.next_launch = 0
            with page.expect_response(server.origin+server.session+'api/launch') as response:
                tap('remote:start:'+key)
            assert response.value.ok and launch.call_args.args[0]==[command],key
        assert launch.call_count==3
        print("OK · Chiaki, Moonlight and Xbox Remote Play commands through the OS menu")
        tap("page:4")
        tap("retro:add")
        assert "ZOCKO/ROMs/snes/" in page.locator("#popup").inner_text()
        assert page.locator('#popup [data-action="retro:rescan"]').is_visible()
        popup("retro:systems")
        tap("retro:system:psx")
        assert "BIOS/" in page.locator("#popup").inner_text()
        assert "Spieleordner öffnen" not in page.locator("#popup").inner_text()
        popup("dismiss")
        tap("page:3")
        assert "Netzwerk" in page.locator("main").inner_text() and "Linux" not in page.locator("main").inner_text()
        assert "Abmelden" not in page.locator("main").inner_text()
        tap("os:cores-status")
        page.locator('#popup [data-action="os:cores-confirm"]').wait_for()
        assert "Play!" in page.locator("#popup").inner_text()
        popup("os:cores-confirm")
        assert "Libretro" in page.locator("#popup").inner_text()
        popup("dismiss")
        tap("console")
        instructions = page.locator("#popup").inner_text()
        assert all(text in instructions for text in ("Zurück zu ZOCKO", "Super + Z", "Guide, PS oder Home", "L1 + R1 + Start"))
        page.keyboard.press("Escape")
        tap("leave")
        popup("os:off")
        page.keyboard.press("Escape")
        assert all(call.args[0]["action"] in ("ota-healthy","ota-poll","ota-status") for call in service.call_args_list)
        tap("os:ota-status")
        popup("os:ota-beta")
        page.get_by_text("Kanal · Beta",exact=True).wait_for()
        popup("os:ota-check")
        popup("os:ota-ask")
        assert "zweite Systempartition" in page.locator("#popup").inner_text()
        assert not any(c.args[0]["action"]=="ota-install" for c in service.call_args_list)
        page.keyboard.press("Escape")
        tap("os:ota-storage")
        popup("os:ota-expand")
        page.keyboard.press("Escape")
        assert not any(c.args[0]["action"]=="ota-grow" for c in service.call_args_list)
        tap("leave")
        popup("os:reboot")
        popup("os:confirm:reboot")
        page.wait_for_timeout(150)
        assert any(c.args[0] == {"action":"reboot","confirm":"yes"} for c in service.call_args_list)
        page.keyboard.press("Escape")
        tap("os:intro")
        def active(mode):
            page.locator('#popup [data-action="os:intro:'+mode+'"].sel small').wait_for()
            assert page.locator('#popup .os-list small').count() == 1
            assert page.locator('#popup .dialog').evaluate('(d)=>d.scrollWidth<=d.clientWidth+1')
        active("sound")
        assert page.locator("#modal-title").inner_text() == "Startlogo & Ton"
        page.keyboard.press("ArrowDown")
        page.keyboard.press("Enter")
        active("silent")
        page.keyboard.press("Escape")
        tap("os:intro")
        active("silent")
        popup("os:intro:static")
        active("static")
        popup("os:intro:sound")
        active("sound")
        popup("dismiss")
        assert [c.args[0]["mode"] for c in service.call_args_list if c.args[0]["action"]=="intro-set"] == ["silent","static","sound"]
        assert launch.call_count == 3
        tap("os:wifi")
        popup("os:select:0")
        assert not page.locator("#popup img").count()
        for width, height in ((960,520), (640,360), (1280,720), (1920,1080)):
            page.set_viewport_size(dict(width=width,height=height))
            page.wait_for_timeout(160)
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth+1')
            assert page.locator('#popup .dialog').evaluate('(d)=>d.scrollWidth<=d.clientWidth+1')
            assert page.locator('#popup [data-action="os:connect"]').is_visible()
        for char in 'testpass':
            popup('os:key:'+str(ord(char)))
        assert page.locator("#os-secret").input_value() == "testpass"
        popup("os:connect")
        page.get_by_text("WLAN verbunden",exact=True).wait_for()
        assert service.call_args.args[0]["password"] == "testpass"
        assert service.call_args.args[0]["ssid"] == '<img src=x>'
        assert "testpass" not in page.content()
        popup("dismiss")
        page.keyboard.press("Escape")
        page.keyboard.press("Escape")
        assert "Ausschalten" in page.locator("#popup").inner_text()
        assert not errors,errors
        browser.close()
    print("OK · Chromium touchscreen, keyboard, 4 layouts, escaped SSID, power confirmation, Wi-Fi")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("zocko",type=Path,help="ZOCKO 0.11.0 checkout with generated web/index.html")
    parser.add_argument("--chromium",type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as work:
        path = Path(work)
        for directory in ("linux","web"):
            shutil.copytree(args.zocko / directory,path / directory)
        install.install(path)
        sys.path.insert(0,str(path / 'linux'))
        import launcher
        import zocko_os
        for key in ("psx","snes"):
            core = "mednafen_" + key
            assert core in launcher.SYSTEMS[key]["cores"]
            assert '"' + core + '"' in (path / "web/index.html").read_text()
        assert "bin" not in launcher.SYSTEMS["ps2"]["ext"] and "cue" in launcher.SYSTEMS["ps2"]["ext"]
        assert launcher.SYSTEMS["3ds"]["ext"] == ["3ds", "3dsx"]
        verify_service(zocko_os,path)
        verify_intro(zocko_os,path)
        local = zocko_os.request
        beta=False
        def mock(req):
            nonlocal beta
            if req["action"].startswith("intro-"):
                with patch.object(zocko_os, "INTRO_MODE", path / "ui-intro-mode"), \
                     patch.object(zocko_os, "OS_ID", path / "zocko-id"), patch.object(zocko_os, "os", wraps=os) as user:
                    user.getuid.return_value = user.geteuid.return_value = zocko_os.USER
                    return local(req)
            if req["action"]=="ota-beta":beta=not beta
            if req["action"]=="ota-storage":return dict(ok=True,free=2,total=2,max=58,expand=True)
            if req["action"].startswith("ota-"):
                return dict(ok=True,current="0.11.0",slot="A",version="0.12.0",busy=False,ready=False,message="Update verfügbar.",auto=True,beta=beta)
            return {"ok":True,"ethernet":True,"wifi":False,"radio":True,
                    "networks":[{"ssid":"<img src=x>","kind":"wpa-psk","strength":99}]}
        with launcher.Server(port=0,config=path/'test.json') as server, patch.object(zocko_os,'request',side_effect=mock) as service:
            thread = threading.Thread(target=server.serve_forever,daemon=True)
            thread.start()
            for token,origin in (("/",server.origin),(server.session,"https://external.invalid")):
                conn = http.client.HTTPConnection(server.host)
                conn.request('POST',token+'api/os',json.dumps({'action':'status'}),
                             {'Content-Type':'application/json','Origin':origin})
                assert conn.getresponse().status == 403
                conn.close()
            assert not service.called
            print("OK · wrong session and external origin denied")
            verify_remote(server, launcher)
            if args.chromium:
                def fake_executable(*names):
                    return next(('/usr/bin/'+x for x in names if x in ('chiaki','moonlight','xdg-open')),None)
                with patch.object(launcher,'executable',side_effect=fake_executable), \
                     patch.object(launcher,'launch') as launch, \
                     patch.object(launcher,'stream_window',side_effect=lambda key:['screen:'+key]):
                    browser(server,service,str(args.chromium.resolve()),launch)
            server.shutdown()


if __name__ == "__main__":
    main()
