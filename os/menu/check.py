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
    with patch.object(osmenu.subprocess, "run") as call:
        assert not osmenu.request({"action":"web-resume", "xid":123})["ok"]
        call.assert_not_called()
        call.return_value.stdout = b""
        call.return_value.returncode = 1
        assert not osmenu.request({"action":"web-resume"})["ok"]
        call.return_value.returncode = 0
        call.return_value.stdout = b"10\n--invalid\n"
        assert not osmenu.request({"action":"web-resume"})["ok"]
        call.return_value.stdout = b"10\n4567\n"
        assert osmenu.request({"action":"web-resume"}) == {"ok":True}
        assert call.call_args.args[0] == ["xdotool", "windowactivate", "4567"]
        assert "^Zocko(Browser|Stream|Catalog)$" in call.call_args_list[-2].args[0]
        call.side_effect = subprocess.TimeoutExpired("xdotool", 1.5)
        assert not osmenu.request({"action":"web-resume"})["ok"]
    with patch.object(osmenu, "nm", side_effect=[
            "ethernet:disconnected:eth0\nwifi:connected:wlan0\n", "IP4.ADDRESS[1]:192.0.2.7/24\n",
            "*:75:WPA2:2412 MHz:Home\\:LAN\n:3:WPA2:2412 MHz:Home\\:LAN\n:80:WPA3:5180 MHz:Gaming\n:90::2412 MHz:Cafe\n:100:WPA2 802.1X:2412 MHz:Firm\n"]):
        result = osmenu.dispatch({"action": "status"})
        assert result["wifi"] and not result["ethernet"] and result["current"] == "Home:LAN"
        assert result["networks"] == [{"ssid": "Gaming", "strength": 80, "kind": "sae"},
                                      {"ssid": "Home:LAN", "strength": 75, "kind": "wpa-psk"}]
    with patch.object(osmenu, "NETWORKS", path / "profiles"), patch.object(osmenu, "nm") as nm:
        for req in (None, False, [], {"action": True}, {"action": "shell"}, {"action": "off"},
                    {"action": "reboot", "confirm": "yes", "extra": "X"}, {"action": "poweroff"},
                    {"action": "connect", "ssid": "x", "password": "", "kind": "sae"},
                    {"action": "connect", "ssid": "x", "password": "Hello\nWorld!", "kind": "sae"},
                    {"action": "connect", "ssid": "x\ny", "password": "validKey", "kind": "sae"}):
            assert not osmenu.dispatch(req)["ok"]
        nm.assert_not_called()
        nm.return_value = "GENERAL.STATE:activated\nIP4.ADDRESS[1]:192.0.2.7/24\n"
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
        with patch.object(osmenu, "updates") as updater:
            updater.busy=True
            for action in osmenu.POWER:
                assert not osmenu.dispatch(dict(action=action, confirm="yes"))["ok"]
            run.assert_not_called()
        for action in osmenu.POWER:
            assert osmenu.dispatch(dict(action=action, confirm="yes"))["ok"]
            assert run.call_args.args[0] == [osmenu.POWER[action]]
    client, peer = socket.socketpair(type=socket.SOCK_SEQPACKET)
    with patch.object(osmenu, 'USER', os.getuid()), client, peer:
        client.sendall(b'{"action":"invalid"}')
        osmenu.handle(peer)
        assert json.loads(client.recv(8192)) == {"ok":False}
    print("OK · NM scan, profile permissions, failure cleanup, fixed power commands, local socket")


def verify_rollback(osmenu, launcher, path):
    marker = path / "rollback-id"
    marker.touch(mode=0o444)
    req = dict(action="ota-rollback", confirm="yes")
    with patch.object(osmenu, "OS_ID", marker), patch.object(osmenu, "updates") as updater, \
         patch.object(osmenu.subprocess, "Popen") as spawn, patch.object(osmenu.threading, "Thread") as thread:
        for invalid in (dict(action="ota-rollback"), dict(req, confirm="no"), dict(req, slot="B"),
                        dict(req, version="9.9.9"), dict(req, path="/tmp")):
            assert not osmenu.dispatch(invalid)["ok"]
        launcher.launch(["game"])
        assert "Spiele" in osmenu.dispatch(req)["error"]
        updater.handle.assert_not_called()
        thread.call_args.kwargs["target"]()  # native client exits

        def verify_in_progress(data):
            try:
                launcher.launch(["second-game"])
            except BlockingIOError:
                return {"ok": True}
            raise AssertionError("Native game launched during rollback")

        updater.handle.side_effect = verify_in_progress
        assert osmenu.dispatch(req)["ok"]
        updater.handle.assert_called_once_with(req)
        assert spawn.call_count == 1
    print("OK · Rollback accepts only explicit confirmation and excludes running native games")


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
        flag=setting.parent/"input-ready"
        for key in ("O_DIRECTORY","O_NOFOLLOW","O_WRONLY","O_CREAT","O_EXCL"):
            setattr(user,key,getattr(os,key))
        with patch.object(osmenu, "INPUT_READY", flag):
            assert osmenu.request({"action":"input-status"})=={"ok":True, "ready":False}
            assert not osmenu.request({"action":"input-done", "path":"/tmp"})["ok"]
            assert osmenu.request({"action":"input-done"})["ready"] and flag.is_file()
            assert osmenu.request({"action":"input-status"})["ready"]
            flag.unlink()
            flag.symlink_to(identity)
            assert not osmenu.request({"action":"input-done"})["ok"]
            flag.unlink()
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


def check_power_button(page, tap, pad):
    power = page.locator("header #os-power")
    assert power.get_attribute("aria-label") == "Neu starten oder ausschalten"
    for width, height in ((320,680), (400,300), (480,320), (640,360), (1280,720), (3840,2160), (960,520)):
        page.set_viewport_size(dict(width=width, height=height))
        tap("page:0")
        assert page.evaluate("""() => {
            const rect=s=>document.querySelector(s).getBoundingClientRect();
            const end=rect('nav button:last-child'), status=rect('header .status'), power=rect('#os-power');
            return (end.right<=status.left || end.top>=power.bottom) &&
                   power.top>=0 && power.right<=innerWidth && power.width>=36;
        }"""), (width, height)
        power.tap()
        assert page.locator("#modal-title").inner_text() == "Energie"
        assert page.locator('#popup [data-action="dismiss"].sel').count()==1
        assert page.locator('#popup .dialog').evaluate('d=>[d,...d.querySelectorAll("button")].every(e=>e.scrollWidth<=e.clientWidth+1)')
        page.keyboard.press("Enter")
        assert page.locator("#popup").is_hidden()

    # Reach the button from the initially selected game with just the D-pad.
    tap("page:0")
    pad("up")
    for _ in range(10):
        if page.locator("#os-power.sel").count():
            break
        pad("right")
    assert page.locator("#os-power.sel").count()==1
    pad("a")
    pad("right")
    pad("a")
    assert page.locator("#modal-title").inner_text() == "Neu starten?"
    # Repeating A cannot confirm either power action.
    pad("a")
    assert page.locator("#popup").is_hidden() and page.locator("#os-power.sel").count()==1
    page.keyboard.press("Enter")
    tap("os:off")
    assert page.locator("#modal-title").inner_text() == "Ausschalten?"
    assert page.locator('#popup [data-action="dismiss"].sel').count()==1
    pad("b")
    print("OK · Power menu from home, touch, controller, keyboard, default cancellation and focus return")


def check_update_badge(page):
    for width,height in ((320,680),(400,300),(480,320),(560,360),(640,360),(800,480),
                         (1280,720),(1920,1080),(3840,2160),(960,520)):
        page.set_viewport_size(dict(width=width,height=height))
        assert page.evaluate("""() => {
            const battery=document.querySelector('#battery'), saved=battery.innerHTML;
            battery.innerHTML=document.querySelector('#signal').innerHTML+'100%';
            const rect=s=>document.querySelector(s).getBoundingClientRect();
            const nav=rect('nav button:last-child'), status=rect('header .status');
            const badge=rect('#os-update'), power=rect('#os-power');
            battery.innerHTML=saved;
            return rect('#brand').right<=status.left && (nav.right<=status.left || nav.top>=badge.bottom) &&
                   badge.top>=0 && badge.width>=36 && badge.right<=power.left && power.right<=innerWidth;
        }"""), (width, height)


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
        def last_connect():
            # The background USB and health checks may complete between
            # rendering the WLAN result and the assertion.
            return next(c.args[0] for c in reversed(service.call_args_list)
                        if c.args[0]["action"] == "connect")
        def tap(action):
            page.locator('[data-action="'+action+'"]').first.tap()
        def popup(action):
            page.locator('#popup [data-action="'+action+'"]').first.tap()
        def pad(key):
            page.evaluate("k=>{window.padKey(k);window.padKeyUp(k)}",key)

        check_power_button(page, tap, pad)
        tap("page:7")
        tap("browser:show")
        assert "ZOCKO Web" in page.locator("#popup").inner_text()
        popup("browser:resume")
        page.wait_for_function("() => !document.querySelector('#browser-url') || document.querySelector('.web-controls small').textContent")
        if page.locator("#browser-url").count():
            popup("dismiss")
        assert [c.args[0] for c in service.call_args_list if c.args[0]["action"]=="web-resume"] == [{"action":"web-resume"}]
        print("OK · ZOCKO Web start and resume response")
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
        tap("os:downloads")
        inbox = server.transfers.inbox
        inbox.mkdir(parents=True, exist_ok=True)
        partial = inbox/"Testflug.nes.crdownload"
        partial.write_bytes(b"NES\x1a" + bytes([1]) + bytes(11 + 16384))
        page.locator('#os-downloads progress').wait_for()
        assert "Testflug.nes" in page.locator("#os-downloads").inner_text()
        assert not (inbox.parent/"ROMs"/"nes"/"Testflug.nes").exists()
        assert "KiB" in page.locator('#os-downloads .dl-list').inner_text()
        partial.rename(inbox/"Testflug.nes")
        page.wait_for_function("""() => document.querySelector('#os-downloads')?.innerText.includes('In der Bibliothek')""")
        popup("os:downloads-library")
        page.locator('main').get_by_text('Testflug', exact=True).first.wait_for()
        tap("page:4")
        assert page.locator('#rom-grid').get_by_text('Testflug', exact=True).count() == 1
        print("OK · OS live transfer, no partial imports and automatic refresh in Library and Retro")
        tap("retro:add")
        assert "ZOCKO/Downloads" in page.locator("#popup").inner_text()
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
        import zocko_cores
        local = dict(ok=True, busy=False, failed=[], missing=["Play!"], total=13, onCard=1)
        done = dict(local, missing=[], onCard=0)
        with patch.object(zocko_cores.manager, "request", side_effect=[local, done]) as cores:
            tap("os:cores-status")
            popup("os:cores-repair-confirm")
            assert "Internetverbindung" in page.locator("#popup").inner_text()
            popup("os:cores-repair")
            page.locator("#popup").get_by_text("13 von 13 Zusatzkernen", exact=False).wait_for()
            assert "offline verfügbar" in page.locator("#popup").inner_text()
            assert not page.locator('#popup [data-action^="os:cores-"]').count()
            assert [c.args[0] for c in cores.call_args_list] == [
                {"action": "cores-status"}, {"action": "cores-repair", "confirm": "yes"}]
            popup("dismiss")
        print("OK · SD repair requests only offline installation and shows all 13 verified cores")
        tap("console")
        instructions = page.locator("#popup").inner_text()
        assert all(text in instructions for text in ("Zurück zu ZOCKO", "Super + Z", "Guide, PS oder Home", "L1 + R1 + Start"))
        page.keyboard.press("Escape")
        tap("leave")
        popup("os:off")
        page.keyboard.press("Escape")
        assert all(call.args[0]["action"] in ("ota-healthy","ota-poll","ota-status","ota-usb-status","input-status","input-done","web-resume") for call in service.call_args_list)
        rollback = page.locator('#popup [data-action="os:ota-rollback-ask"]')
        tap("os:ota-status")
        rollback.wait_for()
        assert rollback.inner_text()=="Zur Vorversion"
        assert "Vorversion 0.11.7 · System B" in page.locator("#popup").inner_text()
        def verify_dialog_width():
            for width,height in ((320,680),(400,300),(480,320),(640,360),(1280,720),(3840,2160),(960,520)):
                page.set_viewport_size(dict(width=width,height=height))
                assert page.locator("#popup .dialog").evaluate(
                    'd=>[d,...d.querySelectorAll("button")].every(e=>e.scrollWidth<=e.clientWidth+1)'), width
        verify_dialog_width()
        rollback.tap()
        assert "0.11.7 · System B" in page.locator("#modal-title").inner_text()
        assert "Spielstände" in page.locator("#popup").inner_text()
        assert page.locator('#popup [data-action="dismiss"].sel').count()==1
        verify_dialog_width()
        pad("a")
        assert page.locator("#popup").is_hidden()
        tap("os:ota-status")
        rollback.tap()
        page.evaluate("window.jetInput=()=>{}")
        popup("os:ota-rollback")
        assert not any(c.args[0]["action"]=="ota-rollback" for c in service.call_args_list)
        page.evaluate("window.jetInput=null")
        popup("os:ota-rollback")
        page.get_by_text("Vorherige Version wird geprüft", exact=False).wait_for()
        page.keyboard.press("Escape")
        assert page.locator("#popup").is_visible() and not page.locator("#popup button").count()
        server.test_finish_rollback.set()
        page.get_by_text("Der Teststart der Vorversion wird vorbereitet.",exact=True).wait_for()
        assert [c.args[0] for c in service.call_args_list if c.args[0]["action"]=="ota-rollback"] == [
            {"action":"ota-rollback","confirm":"yes"}]
        page.keyboard.press("Escape")
        print("OK · Previous version and slot shown, cancellation by default, one confirmed trial reboot")
        tap("os:ota-status")
        popup("os:ota-beta")
        page.get_by_text("Kanal · Beta",exact=True).wait_for()
        popup("os:ota-check")
        popup("os:ota-ask")
        assert "zweite Systempartition" in page.locator("#popup").inner_text()
        assert not any(c.args[0]["action"]=="ota-install" for c in service.call_args_list)
        page.keyboard.press("Escape")
        # A USB source must not resolve to a previously selected online offer.
        tap("os:ota-status")
        popup("os:ota-usb-help")
        assert "FAT32" in page.locator("#popup").inner_text()
        assert ".ota.zip.sig" in page.locator("#popup").inner_text()
        popup("os:ota-usb")
        page.locator('#popup [data-action="os:ota-usb-ask"]').wait_for()
        assert not page.locator('#popup [data-action="os:ota-ask"]').count()
        assert not rollback.count()
        for width, height in ((320,680),(480,320),(800,480),(960,520)):
            page.set_viewport_size(dict(width=width,height=height))
            assert page.locator("#popup .dialog").evaluate("d=>d.scrollWidth<=d.clientWidth+1"),width
        popup("os:ota-usb-ask")
        assert "0.12.1" in page.locator("#modal-title").inner_text()
        assert "offline" in page.locator("#popup").inner_text()
        page.keyboard.press("Enter")
        page.locator('#popup [data-action="os:ota-usb-ask"]').wait_for()
        assert not any(c.args[0]["action"]=="ota-usb-install" for c in service.call_args_list)
        popup("os:ota-usb-ask")
        popup("os:ota-usb-install")
        # Confirmation returns straight to the previous screen. No extra dismissal.
        badge=page.locator('#os-update')
        badge.wait_for()
        assert page.locator('#popup').is_hidden()
        assert 'USB-Stick' in page.locator('#toast').inner_text()
        assert '42 %' in badge.get_attribute('aria-label')
        check_update_badge(page)
        tap("page:4")
        tap("os:downloads")
        page.locator('#dl-update').get_by_text('Update läuft',exact=False).wait_for()
        assert '42 %' in page.locator('#dl-update').inner_text()
        server.test_finish_transfer.set()
        page.locator('#dl-update').get_by_text("Update bereit",exact=False).wait_for()
        assert page.locator('#os-downloads').is_visible()
        assert 'Update bereit' in badge.get_attribute('aria-label')
        check_update_badge(page)
        assert sum(c.args[0]['action']=='ota-usb-install' for c in service.call_args_list)==1
        popup("os:ota-status")
        page.locator('#popup [data-action="os:ota-test"]').wait_for()
        assert not rollback.count()
        assert any(c.args[0]==dict(action="ota-usb-install",confirm="yes",version="0.12.1")
                   for c in service.call_args_list)
        popup("os:ota-test")
        page.keyboard.press("Escape")
        assert not any(c.args[0]["action"]=="ota-apply" for c in service.call_args_list)
        print("OK · USB update help, scan, separate confirmation and manual trial reboot")
        # Simulate another boot on which an online update is available.
        server.test_new_boot()
        page.reload()
        tap("page:3")
        tap("os:ota-status")
        popup("os:ota-ask")
        popup("os:ota-install")
        badge.wait_for()
        assert 'Download 57 %' in badge.get_attribute('aria-label')
        assert page.locator('#popup').is_hidden()
        badge.tap()
        page.get_by_text("Im Hintergrund weiter",exact=True).wait_for()
        assert not rollback.count()
        popup('dismiss')
        tap('page:0')
        # The launcher can disappear while the OS service keeps working.
        page.reload()
        page.locator('#os-update[data-phase="busy"]').wait_for()
        assert 'Download 57 %' in badge.get_attribute('aria-label')
        assert page.locator('#popup').is_hidden()
        page.evaluate("window.jetInput=()=>{}")
        server.test_finish_transfer.set()
        page.locator('#os-update[data-phase="ready"]').wait_for()
        assert 'Update bereit' not in page.locator('#toast').text_content()
        page.evaluate("window.jetInput=null")
        page.locator('#toast').get_by_text("Update bereit",exact=False).wait_for()
        assert page.locator('#popup').is_hidden()
        assert sum(c.args[0]["action"]=="ota-install" for c in service.call_args_list)==1
        # The header indicator opens details only. Starting a reboot needs explicit confirmation.
        badge.tap()
        popup('os:ota-test')
        pad('a')
        assert page.locator('#popup').is_hidden()
        assert not any(c.args[0]['action']=='ota-apply' for c in service.call_args_list)
        print("OK · Online update follows the running service across UI reload, defers notice during games and never forces a restart")
        tap("page:3")
        tap("os:diagnostics")
        page.locator('#popup [data-action="os:diagnostics"]').wait_for()
        assert "Erkannte Gamepads 2" in page.locator("#popup").inner_text()
        assert "2 Gamepads (1 mit Profil, 1 mit Standardbelegung)" in page.locator("#popup").inner_text()
        assert "Datenträger 4,5 %" in page.locator("#popup").inner_text()
        assert "124 MiB" in page.locator("#popup").inner_text()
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
        assert 'WPA2/3' in page.locator('#popup [data-action="os:select:0"]').inner_text()
        assert 'WPA3' in page.locator('#popup [data-action="os:select:1"]').inner_text()
        popup("os:select:0")
        assert not page.locator("#popup img").count()
        secret = page.locator("#os-secret")
        toggle = page.locator("#os-visibility")
        def masked():
            return secret.get_attribute('type')=='password' and toggle.inner_text()=='Anzeigen'
        assert masked()
        for width, height in ((320,680), (480,320), (640,360), (960,520), (1920,1080), (3840,2160), (1280,720)):
            page.set_viewport_size(dict(width=width,height=height))
            page.wait_for_timeout(160)
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth+1')
            assert page.locator('#popup .dialog').evaluate('(d)=>d.scrollWidth<=d.clientWidth+1 && d.scrollHeight<=d.clientHeight+1')
            assert secret.evaluate('(e)=>e.clientWidth>=160')
            assert page.locator('#popup [data-action="os:connect"]').is_visible()
        pad("a")
        pad("up")
        pad("a")
        assert secret.get_attribute("type")=="text" and toggle.inner_text()=="Verbergen"
        assert secret.input_value()=="1"
        pad("a")
        assert masked() and secret.input_value()=="1"
        popup('os:erase')
        for char in 'testpass':
            popup('os:key:'+str(ord(char)))
        assert secret.input_value() == "testpass"
        popup("os:visible")
        page.evaluate("window.dispatchEvent(new Event('blur'))")
        assert masked() and secret.input_value()=="testpass"
        popup("os:visible")
        before=secret.element_handle()
        popup("os:connect")
        page.get_by_text("WLAN verbunden",exact=True).wait_for()
        assert before.evaluate("(e)=>e.type==='password' && !e.value")
        assert last_connect()["password"] == "testpass"
        assert last_connect()["ssid"] == '<img src=x>'
        assert '192.0.2.7' in page.locator('#popup').inner_text()
        assert "testpass" not in page.content()
        popup("os:wifi")
        popup("os:select:0")
        # A non-hex 64-character password or too many UTF-8 bytes must not
        # be silently truncated and sent as a different, valid password.
        for invalid in ("X"*64, "f"*65, "Ä"*32):
            secret.fill(invalid)
            popup("os:connect")
            assert masked() and secret.input_value()==invalid
        secret.fill("f"*64)
        secret.press("Enter")
        page.get_by_text("WLAN verbunden",exact=True).wait_for()
        assert last_connect()["password"]=="f"*64
        popup("os:wifi")
        popup("os:select:0")
        secret.fill('Fehler123')
        popup('os:visible')
        popup('os:connect')
        page.get_by_text('WLAN nicht verbunden', exact=True).wait_for()
        assert "WLAN 04" in page.locator("#popup").inner_text() and not page.locator("#popup img").count()
        assert last_connect()['kind']=='wpa-psk' and 'band' not in last_connect()
        page.set_viewport_size(dict(width=640,height=360))
        popup("os:select:0:wpa2")
        assert masked() and not secret.input_value()
        note=page.locator('#popup [role="note"]')
        assert note.is_visible() and "ohne geschützte Management-Frames" in note.inner_text()
        assert "Router bleibt unverändert" in note.inner_text()
        secret.fill('Fehler123')
        popup('os:connect')
        page.get_by_text('WLAN nicht verbunden',exact=True).wait_for()
        assert last_connect()['kind']=='wpa2-only' and 'band' not in last_connect()
        popup("os:select:0:bg")
        assert masked() and not secret.input_value() and "2,4 GHz" in note.inner_text()
        secret.fill('Test2.4GHz')
        popup('os:connect')
        page.get_by_text('WLAN verbunden',exact=True).wait_for()
        assert last_connect()['kind']=='wpa-psk' and last_connect()['band']=='bg'
        assert 'Hinweis' in page.locator("#popup").inner_text() and not page.locator("#popup img").count()
        page.set_viewport_size(dict(width=1280,height=720))
        popup('os:wifi')
        popup("os:select:0")
        assert masked() and not secret.input_value() and not page.locator("#popup img").count()
        secret.fill('Stopp!123')
        popup('os:visible')
        before=secret.element_handle()
        page.keyboard.press("Escape")
        assert before.evaluate("(e)=>e.type==='password' && !e.value")
        tap("os:wifi")
        popup("os:select:1")
        secret.fill("Fehler123")
        popup("os:connect")
        page.get_by_text('WLAN nicht verbunden',exact=True).wait_for()
        assert last_connect()['kind']=='sae' and 'band' not in last_connect()
        assert not page.locator('#popup [data-action^="os:select:1:"]').count()
        popup("os:select:1")
        assert masked() and not secret.input_value()
        secret.fill("f"*64)
        popup('os:connect')
        assert masked()
        secret.fill("Ä?!")
        secret.press("Enter")
        page.get_by_text('WLAN verbunden', exact=True).wait_for()
        assert last_connect()["password"]=="Ä?!" and last_connect()["kind"]=="sae"
        popup("dismiss")
        page.keyboard.press("Escape")
        page.keyboard.press("Escape")
        assert "Ausschalten" in page.locator("#popup").inner_text()
        assert not errors,errors
        browser.close()
    print("OK · Chromium touch, controller, keyboard, 7 layouts, escaped SSID, Wi-Fi reveal, retry, WPA2 PSK and SAE")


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
        launcher.ROM_HOME = path/'my-card'/'ZOCKO'/'ROMs'
        launcher.PROFILE = path/'my-card'/'.local'/'share'/'zocko-profile'
        for key in ("psx","snes"):
            core = "mednafen_" + key
            assert core in launcher.SYSTEMS[key]["cores"]
            assert '"' + core + '"' in (path / "web/index.html").read_text()
        assert "bin" not in launcher.SYSTEMS["ps2"]["ext"] and "cue" in launcher.SYSTEMS["ps2"]["ext"]
        assert launcher.SYSTEMS["3ds"]["ext"] == ["3ds", "3dsx"]
        # Exercise the generated OS launcher rather than a second copy of
        # its command builder. Both the app and ROM routes need the defaults.
        with patch.object(launcher, 'native_command', return_value=['PPSSPPQt']), \
             patch.dict(os.environ, {'XDG_CONFIG_HOME': str(path/'config')}):
            assert launcher.command('ppsspp') == ['PPSSPPQt']
            psp=path/'config/ppsspp/PSP/SYSTEM/controls.ini'
            assert '10-193' in psp.read_text()
            psp.write_text('custom')
            assert launcher.rom_command(Path('psp/game.iso'),'ppsspp')[0] == 'PPSSPPQt'
            assert psp.read_text() == 'custom'
        with patch.object(launcher, 'native_command', return_value=['retroarch']), \
             patch.object(launcher, 'installed_core', return_value=path/'core.so'), \
             patch.object(launcher.emulator_pads, 'RUNTIME', path), \
             patch.object(launcher.emulator_pads, 'inventory', return_value=[]), \
             patch.object(Path, 'home', return_value=path):
            launch_args=launcher.rom_command(Path('nes/game.nes'),'retroarch')
            assert launch_args[:2]==['retroarch','--appendconfig'] and launch_args[3:5]==['-L',str(path/'core.so')]
            assert 'joypad_autoconfig_dir' in Path(launch_args[2]).read_text()
            assert launcher.command('retroarch')==launch_args[:3]
        print('OK · Native PSP and RetroArch app and ROM launch, persistent user profile')
        verify_service(zocko_os,path)
        test=path/'health'
        test.mkdir()
        (test/'zocko-pad-status').write_text('20 2')
        (test/'meminfo').write_text('MemAvailable:  126976 kB')
        (test/'vmstat').write_text('oom_kill 1')
        (test/'pressure').mkdir()
        (test/'pressure/io').write_text('some avg10=4.53 avg60=2.00 avg300=0.01 total=1234')
        (test/'pressure/cpu').write_text('some avg10=101.00 avg60=0.00')
        (test/'pressure/memory').write_text('')
        with patch.object(zocko_os.time,'monotonic',return_value=25):
            assert zocko_os.diagnostics(test,test,test)==dict(ok=True,dock=True,pads=2,ram=124,oom=1,ioWait=4.5)
        with patch.object(zocko_os.time,'monotonic',return_value=100):
            assert not zocko_os.diagnostics(test,test,test)['dock']
        assert not zocko_os.request(dict(action='diagnostics',path='/etc'))['ok']
        verify_rollback(zocko_os,launcher,path)
        verify_intro(zocko_os,path)
        local = zocko_os.request
        beta=usb=False
        progress=threading.Event()
        end_transfer=threading.Event()
        end_rollback=threading.Event()
        def new_boot():
            nonlocal usb
            progress.clear()
            end_transfer.clear()
            usb=False
        def mock(req):
            nonlocal beta,usb
            if req["action"]=="diagnostics":
                return dict(ok=True,dock=True,pads=2,ram=124,oom=0,cpu=53,controllers=2,profiles=1,generic=1,ioWait=4.5)
            if req["action"].startswith("intro-"):
                with patch.object(zocko_os, "INTRO_MODE", path / "ui-intro-mode"), \
                     patch.object(zocko_os, "OS_ID", path / "zocko-id"), patch.object(zocko_os, "os", wraps=os) as user:
                    user.getuid.return_value = user.geteuid.return_value = zocko_os.USER
                    return local(req)
            if req["action"]=="ota-beta":beta=not beta
            if req["action"]=="ota-rollback":return dict(ok=end_rollback.wait(12))
            if req["action"]=="ota-storage":return dict(ok=True,free=2,total=2,max=58,expand=True)
            if req["action"]=="ota-healthy":return dict(ok=True)
            if req["action"]=="ota-usb-status":return dict(ok=True,usbPresent=not progress.is_set())
            if req["action"]=="ota-usb":usb=True
            if req["action"] in ("ota-usb-install","ota-install"):progress.set()
            if progress.is_set() and req["action"] in ("ota-status","ota-usb-install","ota-install","ota-poll"):
                done=end_transfer.is_set()
                message="Update bereit." if done else "USB · Kopieren 42 %" if usb else "Download 57 %"
                return dict(ok=True,current="0.11.8",slot="A",version="",source="",busy=not done,
                            previous="0.11.7",previousSlot="B",  # even stale hints must never override busy/ready
                            installing=not done,ready=done,message=message,auto=True,beta=beta)
            if usb and req["action"].startswith("ota-"):
                return dict(ok=True,current="0.11.6",slot="A",version="0.12.1",source="usb",busy=False,
                            ready=req["action"]=="ota-usb-install",message="USB-Test",auto=True,beta=beta)
            if req["action"].startswith("ota-"):
                return dict(ok=True,current="0.11.8",slot="A",version="0.12.0",previous="0.11.7",previousSlot="B",
                            busy=False,ready=False,message="Update verfügbar.",auto=True,beta=beta)
            if req["action"]=="connect":
                if req["password"]=="Fehler123":
                    return {"ok":False,"error":"WLAN 04 · Test <img src=x>"}
                return {"ok":True,"ip":"192.0.2.7","warning":"Hinweis <img src=x>" if req.get('band') else ""}
            return {"ok":True,"ethernet":True,"wifi":False,"radio":True,
                    "networks":[{"ssid":"<img src=x>","kind":"wpa-psk","strength":99,"mixed":True,"dualBand":True},
                                {"ssid":"<img src=x>","kind":"sae","strength":82}]}
        with launcher.Server(port=0,config=path/'test.json') as server, patch.object(zocko_os,'request',side_effect=mock) as service:
            server.test_finish_transfer = end_transfer
            server.test_finish_rollback = end_rollback
            server.test_new_boot = new_boot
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
