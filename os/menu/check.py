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


def verify_emulator_routes(launcher, path):
    """Run the actual staged launch builder for every OS system and core.
    The fake inventory models files only. No ROM or subprocess is launched.
    """
    from contextlib import ExitStack
    import emulator_pads as ep
    z = launcher.zocko_cores
    stock = set("""bsnes desmume fceumm freechaf gambatte gearboy gpsp handy hatari
        mednafen_lynx mednafen_ngp mednafen_psx mednafen_psx_hw mednafen_snes
        mednafen_vb mednafen_wswan melonds meteor mgba mupen64plus_next nestopia
        o2em pokemini prosystem quicknes sameboy stella2014 tgbdual vba_next vbam
        vecx virtualjaguar""".split())
    extra = set(z.PINS) - stock
    native = {"gc":"dolphin", "wii":"dolphin", "psp":"ppsspp",
              **dict.fromkeys(("megadrive", "sms", "gamegear", "saturn", "pce", "pcecd", "pcfx"), "mednafen")}
    embedded = {"chip8", "schip", "sg1000"}
    for core in stock:
        (path / (core + "_libretro.so")).touch()
    def supplemental(name):
        return path / ("extra-" + name + ".so") if name in extra else None
    tested, covered = set(), set(embedded)
    def game(row):
        return Path(row["id"]) / ("ZOCKO Probe." + row["ext"][0])
    pads = [dict(index=i,slot=slot,path='/dev/input/event'+str(i),kind='gamepad',
                 axis_ranges={0:(-100,100),1:(-100,100)}) for i,slot in enumerate((2,4,3,1))]
    with ExitStack() as stack:
        def mock(obj,key,*args,**kwargs):
            return stack.enter_context(patch.object(obj,key,*args,**kwargs))
        mock(launcher, 'native_command', side_effect=lambda app:[app])
        mock(launcher, 'core_paths', return_value=[path])
        mock(z, 'STOCK', path)
        mock(z, 'installed', side_effect=supplemental)
        mock(Path, 'home', return_value=path)
        mock(ep, 'RUNTIME', path)
        mock(ep, '_options', return_value={})
        mock(ep, 'inventory', return_value=pads)
        mock(ep, '_player_order', return_value=pads)
        mock(ep, '_stock', return_value=True)
        mock(ep, '_udev_paths', return_value=[p['path'] for p in pads])
        for key,app in (("xbox", "xemu"), ("xbox360", "xenia")):
            rom = game(launcher.SYSTEMS[key])
            with patch.object(launcher.xbox,"command",return_value=[app,str(path/rom)]) as command:
                assert launcher.rom_command(rom,app,path) == [app,str(path/rom)]
                command.assert_called_once_with(key,path/rom)
                for other, core in (("retroarch",None),(app,"play"),("xemu" if key=="xbox360" else "xenia",None)):
                    try:
                        launcher.rom_command(rom,other,path,core)
                        raise AssertionError("incorrect console or core accepted")
                    except ValueError:
                        pass
                assert command.call_count == 1
            covered.add(key)
        for key,row in launcher.SYSTEMS.items():
            for core in row["cores"]:
                if core not in stock | extra or 'retroarch' not in row["emulators"]:
                    continue
                args = launcher.rom_command(game(row), "retroarch", path, core)
                assert args[0] == (z.WRAPPER if core in extra else "retroarch"), (key,core,args)
                assert args[-3:] == ['-L',str(supplemental(core) or path / (core+'_libretro.so')),
                                     str(path/game(row))], (key,core,args)
                cfg = ep._settings(Path(args[args.index('--appendconfig')+1]).read_text())
                assert [cfg[f'input_player{n}_joypad_index'] for n in range(1,5)] == ['3','0','2','1']
                tested.add(core)
                covered.add(key)
        assert launcher.rom_command(Path('snes/test.smc'),'retroarch',path)[-2].endswith('/bsnes_libretro.so')
        for name,expected in (("snes/a.SFC","bsnes"),("snes/a.fig","mednafen_snes"),("lynx/a.lyx","mednafen_lynx")):
            assert launcher.rom_command(Path(name),"retroarch",path)[-2]==str(path/(expected+"_libretro.so"))
        assert launcher.rom_command(Path("snes/a.sfc"),"retroarch",path,"mednafen_snes")[-2]==str(path/"mednafen_snes_libretro.so")
        # A fresh OS should use PCSX with automatic HLE on either architecture.
        # Explicit system and title preferences for Beetle must remain usable.
        for folder in ("ps1", "psx", "PlayStation"):
            disc = Path(folder) / "Own Disc.chd"
            auto = launcher.rom_command(disc, "retroarch", path)
            assert auto[0] == z.WRAPPER and auto[-2] == str(supplemental("pcsx_rearmed"))
            cfg = ep._settings(Path(auto[auto.index("--appendconfig")+1]).read_text())
            assert cfg['input_player1_analog_dpad_mode'] == '1'
            explicit = launcher.rom_command(disc, "retroarch", path, "mednafen_psx")
            assert explicit[0] == "retroarch" and explicit[-2].endswith("/mednafen_psx_libretro.so")
        with patch.object(z, "installed", return_value=None):
            fallback = launcher.rom_command(Path("psx/Own Disc.chd"), "retroarch", path)
            assert fallback[0] == "retroarch" and fallback[-2].endswith("/mednafen_psx_libretro.so")
        # PC uses Alpine's desktop GL pair, Pi uses the checked GLES3 bundle.
        n64 = "mupen64plus_next"
        native_core = path / z.filename(n64)
        bundled = z.BUNDLED / z.filename(n64)
        for ext in ("z64", "n64", "v64"):
            cart = Path("n64/Color Bars." + ext)
            for selected in (None, n64):
                pc = launcher.rom_command(cart, "retroarch", path, selected)
                assert pc[0] == "retroarch" and pc[-3:] == ["-L", str(native_core), str(path / cart)]
                with patch.object(z, "STOCK", path / "pi"), patch.object(z, "installed", return_value=bundled):
                    pi = launcher.rom_command(cart, "retroarch", path, selected)
                assert pi[0] == z.WRAPPER and pi[-3:] == ["-L", str(bundled), str(path / cart)]
                assert pi[1:3] == pc[1:3] and pi[1] == "--appendconfig"
        # Native setup is individually tested with real generated INI and SDL bindings.
        handoff = mock(ep,'configure',side_effect=lambda argv,*_: argv)
        for key,app in native.items():
            row=launcher.SYSTEMS[key]
            argv=launcher.rom_command(game(row),app,path)
            assert argv[0]==app and argv[-1]==str(path/game(row))
            handoff.assert_called_with(argv,key,app)
            covered.add(key)
    assert covered==set(launcher.SYSTEMS) and len(covered)==58, set(launcher.SYSTEMS)-covered
    assert tested==stock|extra, (stock|extra)-tested
    print("OK · 58 system profiles, %d RetroArch cores with four seats and %d native launch routes" %
          (len(tested),len(native)))


def verify_remote(server, launcher):
    def available(*names):
        return next(("/usr/bin/" + name for name in names if name in ("chiaki", "moonlight")), None)

    with patch.object(launcher, "executable", side_effect=available), patch.object(launcher, "launch") as launch:
        apps, _, _ = launcher.app_inventory()
        assert {app["id"] for app in apps if app["native"]} >= {"chiaki", "moonlight"}
        for client in ("chiaki", "moonlight", "dolphin", "retroarch", "ppsspp"):
            server.next_launch = 0
            conn = http.client.HTTPConnection(server.host)
            conn.request("POST", server.session + "api/launch", json.dumps({"id": client}),
                         {"Content-Type": "application/json", "Origin": server.origin})
            reply = conn.getresponse()
            assert reply.status == 400 and "GALAXIO" in json.load(reply)["error"]
            conn.close()
            launch.assert_not_called()
    server.next_launch = 0
    print("OK · OS inventory and refusal of bare desktop windows")


def verify_service(osmenu, path):
    with patch("game_sessions.resume_web", return_value=False) as resume:
        assert not osmenu.request({"action":"web-action","menu":"address"})["ok"]
        assert not osmenu.request({"action":"web-resume", "xid":123})["ok"]
        resume.assert_not_called()
        assert not osmenu.request({"action":"web-resume"})["ok"]
        resume.return_value = True
        assert osmenu.request({"action":"web-resume"}) == {"ok":True}
        assert resume.call_count == 2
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


def verify_launch_profile(osmenu, launcher, path):
    """Match UI settings, the generated launcher and the command passed to Popen."""
    import game_graphics as graphics
    marker = path / "profile-test"
    marker.touch()
    hardware = dict(ok=True, model="Pi 5", arch="aarch64", cores=4, ramTotal=8050, accelerated=True, vulkan="V3D")
    rom = "rom:" + "c"*32
    args = ["/usr/bin/retroarch", "-L", "/usr/lib/libretro/bsnes_libretro.so", "/games/Race.sfc"]
    with patch.object(osmenu, "OS_ID", marker), patch.object(osmenu.subprocess, "Popen") as start, \
         patch.object(osmenu.threading, "Thread") as thread, patch.object(os, "getuid", return_value=1000), \
         patch.object(os, "geteuid", return_value=1000), patch.object(graphics, "PROFILES", path/"profile-test.json"), \
         patch.object(graphics.hardware, "request", return_value=hardware), patch.object(graphics.hardware, "_probe", return_value=""), \
         patch.dict(os.environ, XDG_RUNTIME_DIR=str(path)):
        for mode in ("auto", "quality", "off"):
            result = osmenu.request(dict(action="graphics-set", id=rom, emulator="bsnes", mode=mode))
            assert result["ok"] and result["mode"] == mode
            launcher.launch(args, rom)
            command = start.call_args.args[0]
            assert command[1] == "--appendconfig" and command[3:] == args[1:]
            *graphics_files, pause_file = command[2].split("|")
            assert 'pause_nonactive = "true"' in Path(pause_file).read_text()
            assert 'menu_driver = "null"' in Path(pause_file).read_text()
            assert 'input_menu_toggle_gamepad_combo = "0"' in Path(pause_file).read_text()
            assert 'video_windowed_fullscreen = "true"' in Path(pause_file).read_text()
            if mode == "off":
                assert not graphics_files and "video_smooth" not in Path(pause_file).read_text()
            else:
                assert len(graphics_files) == 1
                cfg = Path(graphics_files[0]).read_text()
                assert 'video_smooth = "false"' in cfg
                if mode == "quality":
                    opt = Path(cfg.split('"')[1])
                    assert 'bsnes_mode7_scale = "2x"' in opt.read_text()
            thread.call_args.kwargs["target"]()
            if mode == "quality":
                assert not opt.exists()
        assert start.call_count == 3
    print("OK · Per-title profile from the OS request through emulator launch and reset")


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


def check_tv_home(page):
    # Resize a running session just as with an HDMI screen change.
    for width, height in ((1280,720),(1920,1080),(2560,1440),(3840,2160)):
        page.set_viewport_size(dict(width=width, height=height))
        problems = page.evaluate("""() => {
            const rect=e=>e.getBoundingClientRect(), bad=[];
            const nav=[...document.querySelectorAll('header nav button')];
            const status=rect(document.querySelector('header .status'));
            for(const e of nav) {
                if(parseFloat(getComputedStyle(e).fontSize)<innerWidth*.012 ||
                   rect(e).right>status.left || e.clientWidth+1<e.scrollWidth) bad.push(e.innerText);
            }
            const toast=document.querySelector('#toast'), saved=toast.textContent, hidden=toast.hidden;
            toast.hidden=false;
            toast.textContent='Update bereit · Neustart unter System → Softwareupdate';
            const notice=rect(toast), legend=rect(document.querySelector('footer .legend'));
            if(notice.right>=legend.left || notice.bottom>innerHeight || toast.scrollHeight>toast.clientHeight+1)
                bad.push('Update');
            const shelf=document.querySelector('#stage');
            const quick=[...shelf.querySelectorAll('.console-quick')];
            const hero=rect(shelf.querySelector('.play-hub'));
            if(!quick.length||quick.some(t=>rect(t).top<hero.bottom||rect(t).bottom>=notice.top))bad.push('Schnellstart');
            shelf.scrollTop=shelf.scrollHeight;
            const cards=[...document.querySelectorAll('.console-tiles .console-cover')];
            if(cards.length!==6)bad.push('Kacheln');
            for(const [i,tile] of cards.entries()){
                const title=tile.querySelector('strong'), text=title.textContent;
                title.textContent='Ein außergewöhnlich langes Spielabenteuer für die ganze Familie';
                const card=rect(tile), label=rect(tile.querySelector('.cloud-label')), caption=rect(title);
                if(card.left<0 || card.right>innerWidth || card.bottom>=notice.top ||
                   (i && rect(cards[i-1]).right>=card.left) || label.bottom>=caption.top ||
                   caption.bottom>card.bottom || caption.right>card.right || !caption.height ||
                   parseFloat(getComputedStyle(title).fontSize)<innerWidth*.012)bad.push(text);
                title.textContent=text;
            }
            shelf.scrollTop=0;
            toast.hidden=hidden;toast.textContent=saved;
            return bad;
        }""")
        assert not problems, (width, height, problems)
    page.set_viewport_size(dict(width=960, height=520))
    print("OK · TV navigation, six covers, long titles and update notice on HD through UHD")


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
    # A profile badge above the main action is a separate, focusable row.
    if page.locator(".play-hub .zp-guest").is_visible():
        assert page.locator(".play-hub .zp-guest.sel").count()==1
        pad("up")
    assert page.locator("header .sel").count()==1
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


def enter_remote_address(page, pad, address):
    """Use only the D-pad and A on the six-column IPv4 keypad."""
    assert page.locator('#popup [data-action="room:address"].sel').count()==1
    pad("a")
    keys = page.locator(".room-keys.numeric button").all_text_contents()
    assert keys == list("123456789.0")
    row = column = 0
    for digit in address:
        y, x = divmod(keys.index(digit), 6)
        if y < row:
            pad("up")
        for _ in range(abs(x-column)):
            pad("right" if x > column else "left")
        if y > row:
            pad("down")
        assert page.locator(".room-keys .sel").inner_text() == digit
        pad("a")
        row, column = y, x
    assert page.locator('#room-text').input_value() == address
    for _ in range(column):
        pad("left")
    for _ in range(2-row):
        pad("down")
    assert page.locator('#popup [data-action="room:accept"].sel').count()==1
    pad("a")


def browser(server, service, executable, launch):
    from playwright.sync_api import sync_playwright
    from ui_probe import configure_waits
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=executable)
        page = browser.new_page(viewport={"width": 960, "height": 520}, has_touch=True)
        # The first-run flow is exercised separately in check_bluetooth.py.
        page.add_init_script("localStorage.setItem('zocko.osPadReady','true')")
        probe = configure_waits(page, timeout=18000)
        errors = []
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.route("https://**", lambda r: r.abort())
        page.goto(server.origin + server.session)
        page.locator('#tabs .active[data-action="page:0"]').wait_for()
        assert page.locator('.console-tiles .console-cover').count()==6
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

        # Labels in the kiosk must be independent of the selected backend.
        # Action identifiers and technical notices are intentionally unchanged.
        def console_text(selector="#popup"):
            content = page.locator(selector).inner_text()
            for backend in ("RetroArch", "Mupen64", "PCSX", "Beetle", "Play!", "Xenia", "xemu",
                            "Citra", "Mednafen", "PPSSPP", "Dolphin", "bsnes", "pcsx_rearmed"):
                assert backend.lower() not in content.lower(), (backend, content)
            return content

        check_power_button(page, tap, pad)
        check_tv_home(page)
        tap("page:7")
        tap("browser:show")
        assert "GALAXIO Web" in page.locator("#popup").inner_text()
        address = page.locator("#browser-url")
        address.tap()
        assert page.locator(".web-keypad").is_visible()
        address.tap()
        pad("a")
        assert len(address.input_value()) == 1
        address.evaluate("el=>el.setSelectionRange(0,1)")
        popup("browser:erase")
        assert address.input_value() == ""
        popup("browser:done")
        assert not page.locator(".web-keypad").is_visible()
        popup("browser:keys")
        assert page.locator(".web-keypad").is_visible()
        popup("browser:keys")
        assert not page.locator(".web-keypad").is_visible()
        popup("browser:resume")
        probe("() => !document.querySelector('#browser-url') || document.querySelector('.web-controls small').textContent")
        if page.locator("#browser-url").count():
            popup("dismiss")
        assert [c.args[0] for c in service.call_args_list if c.args[0]["action"]=="web-resume"] == [{"action":"web-resume"}]
        # Browser dock hands off a fixed menu action on the next focus event.
        for menu, selector in (("address","#browser-url"),("downloads","#popup .dl-pages")):
            server.web_menu=menu
            page.evaluate("window.dispatchEvent(new Event('focus'))")
            page.wait_for_selector(selector,state="attached")
            popup("dismiss")
        server.web_menu="steam:1815780"
        old_launches=launch.call_count
        page.evaluate("window.dispatchEvent(new Event('focus'))")
        page.locator('#popup [data-action="free:cloud:1815780"]').wait_for()
        assert "Asphalt Legends" in page.locator("#modal-title").inner_text()
        assert launch.call_count==old_launches
        popup("dismiss")
        print("OK · GALAXIO Web start, resume, toolbar address, downloads and Steam handoff")
        # A Steam handoff rebuilds the menu behind its dialog. B must
        # return to the visible row, even when the first row is offscreen.
        for key in ("start", "left", "down", "right", "down", "down"):
            pad(key)
        row = page.locator('#os-system [data-action="games:home"].sel')
        row.wait_for()
        assert page.locator(".os-options").evaluate("e => e.scrollTop > 0")
        server.web_menu = "steam:731490"
        page.evaluate("window.dispatchEvent(new Event('focus'))")
        page.locator('#popup [data-action="free:refresh:731490"]').wait_for()
        pad("b")
        assert row.count() == 1 and row.evaluate("""e => {
            const list=e.closest('.os-options').getBoundingClientRect(), box=e.getBoundingClientRect();
            return box.top>=list.top && box.bottom<=list.bottom;
        }""")
        pad("up")
        assert page.locator('#os-system [data-action="quality:open"].sel').count()==1
        assert launch.call_count==old_launches
        print("OK · Steam handoff restores the visible system row and D-pad navigation")
        tap("page:5")
        page.get_by_text("Installiert", exact=True).first.wait_for()
        assert "Webzugang" in page.locator("main").inner_text()
        assert "chiaki" not in page.locator("main").inner_text().lower()
        for key, command in (('chiaki','/usr/bin/chiaki'), ('moonlight','/usr/bin/moonlight'),
                             ('xboxremote','screen:xboxremote')):
            tap('remote:help:'+key)
            assert page.locator('.remote-steps li').count()==3
            if key=='chiaki':
                help_text = page.locator('#popup').inner_text()
                assert 'Base64' in help_text and 'PSN-Name' in help_text and 'chiaki' not in help_text.lower()
            popup('dismiss')
            server.next_launch = 0
            if key=='xboxremote':
                with page.expect_response(server.origin+server.session+'api/launch') as response:
                    tap('remote:start:'+key)
                assert response.value.ok and launch.call_args.args[0]==[command],key
                continue
            server.test_remote_status = {}
            tap('remote:start:'+key)
            if key=='chiaki':
                page.locator('#popup [data-action="room:register"].sel').wait_for()
                pad("a")
                page.locator('#room-online').wait_for()
                assert page.locator('#room-pin').get_attribute('type') == 'password'
                assert page.locator('#popup input').count() == 2
                text = page.locator('#popup').inner_text()
                assert 'chiaki' not in text.lower() and 'psn.flipscreen.games' in text
                assert 'Gerät koppeln' in text and 'PS5-Test' in text
            else:
                page.locator('#popup [data-action="room:address"]').wait_for()
                assert 'PIN von Moonlight am PC in Sunshine' in page.locator('#popup').inner_text()
            for width,height in ((960,520),(1280,720),(1920,1080),(3840,2160)):
                page.set_viewport_size(dict(width=width,height=height))
                assert page.locator('#popup .dialog').evaluate("""d=>d.scrollWidth<=d.clientWidth+1 &&
                    d.scrollHeight<=d.clientHeight+1 && parseFloat(getComputedStyle(d.querySelector('p')).fontSize)
                    >=innerWidth*.012"""),(key,width)
            address='192.168.1.23'
            if key=='chiaki':
                pad("a")
                page.locator('.ps-pad .room-keys').wait_for()
                pad("b")
                assert not page.locator('.ps-pad').is_visible()
                for field,value in (('online','zocko_1'),('pin','01234567')):
                    assert page.locator('[data-action="room:ps-edit:'+field+'"].sel').count()==1
                    pad("a")
                    for ch in value:
                        popup("room:ps-key:"+str(ord(ch)))
                    assert page.locator('#room-'+field).input_value()==value
                    popup('room:ps-accept')
                assert page.locator('[data-action="room:ps-submit"].sel').count()==1
                pad("a")
                page.locator('#popup [data-action="room:start"].sel').wait_for()
                request = next(c.args[0] for c in reversed(service.call_args_list)
                               if c.args[0]["action"]=="remote-ps-pair")
                assert request == dict(action="remote-ps-pair", generation="PS5", host=address,
                                       online_id="zocko_1", account_id="", pin="01234567")
                assert not page.evaluate("JSON.stringify(localStorage).includes('01234567')")
                assert page.locator('#room-pin').count() == 0
                assert address in page.locator('#popup').inner_text()
                pad("a")
                page.locator('#popup').wait_for(state="hidden")
                setup=dict(action='remote-ps',host=address,name="PS5-Test")
            else:
                enter_remote_address(page, pad, address)
                assert page.locator('#popup [data-action="room:pair"].sel').count()==1
                setup=dict(action='remote-pair',host=address)
                pad("a")
                page.locator('#popup').wait_for(state="hidden")
            assert next(c.args[0] for c in reversed(service.call_args_list)
                        if c.args[0]["action"].startswith("remote-")) == setup
            server.test_remote_status = dict(active=key, mode=setup["action"])
            tap('remote:start:'+key)
            page.locator('#popup [data-action="room:resume"].sel').wait_for()
            if key=='moonlight':
                assert 'Home' in page.locator('#popup').inner_text()
            pad("right")
            pad("a")
            pad("right")
            assert page.locator('#popup [data-action="room:confirm"].sel').count()==1
            pad("a")
            page.locator('#popup').wait_for(state="hidden")
            assert next(c.args[0] for c in reversed(service.call_args_list)
                        if c.args[0]["action"].startswith("remote-")) == dict(action='remote-close',client=key)
            server.test_remote_status = dict(devices=['Test PS4','Test PS5'] if key=='chiaki' else [])
            tap('remote:start:'+key)
            page.locator('#popup [data-action="room:address"]').wait_for()
            if key=='chiaki':
                pad("down")
                pad("a")
                pad("right")
                assert page.locator('#popup [data-action="room:choose:1"].sel').inner_text()=='Test PS5'
                pad("a")
                enter_remote_address(page, pad, address)
            else:
                assert address in page.locator('#popup [data-action="room:address"]').inner_text()
                assert "Namen aus Sunshine" in page.locator('#popup').inner_text()
                page.set_viewport_size(dict(width=960,height=520))
                popup("room:program")
                popup("room:clear")
                upper=False
                for ch in 'Steam Big Picture':
                    if ch.isalpha() and ch.isupper()!=upper:
                        popup("room:shift")
                        upper=not upper
                    popup("room:key:"+str(ord(ch)))
                assert page.locator('#room-text').input_value()=='Steam Big Picture'
                popup('room:accept')
                popup("room:profile")
            popup("room:save")
            page.locator('#popup [data-action="room:forget"]').wait_for()
            assert page.locator('#popup [data-action="room:start"].sel').count()==1
            pad("a")
            page.locator('#popup').wait_for(state="hidden")
            expected='remote-ps' if key=='chiaki' else 'remote-stream'
            last=next(c.args[0] for c in reversed(service.call_args_list) if c.args[0]["action"]==expected)
            assert last['host']==address
            assert last.get('name')=='Test PS5' if key=='chiaki' else last['app']=='Steam Big Picture'
            assert next(c.args[0]["target"] for c in reversed(service.call_args_list)
                        if c.args[0]["action"]=="remote-save")==last
            page.set_viewport_size(dict(width=960,height=520))
        assert launch.call_count==1
        print("OK · Chiaki and Moonlight setup, profiles and direct launches in GALAXIO, Xbox full screen")
        tap("page:2")
        tap("cloud:0")
        assert "Share + Options" in page.locator("main").text_content()
        server.next_launch = 0
        with page.expect_response(server.origin+server.session+'api/launch') as response:
            page.locator('main [data-item="luna"]').first.tap()
        assert response.value.ok and launch.call_args.args[0]==["screen:luna"]
        print("OK · Luna runs in the dedicated stream profile with controller handoff help")
        import launcher, stream_session, stream_router
        tap('cloud:luna-check')
        assert 'H.264' in page.locator('#popup').inner_text() and 'Opus' in page.locator('#popup').inner_text()
        popup('dismiss')
        tap('cloud:luna-check')
        server.next_launch = 0
        with patch.object(launcher,"launch") as compat_launch, patch.object(launcher,'stream_window',return_value=["/usr/bin/chromium",
                 "--user-data-dir="+str(stream_session.PROFILES/"zocko-luna"),"--class=ZockoStream",
                 "--kiosk","--","https://luna.amazon.de/"]), patch.object(stream_session,'resume',return_value=False), \
             patch.object(stream_router,"STARTED",{}), page.expect_response(server.origin+server.session+'api/launch') as response:
            popup('cloud:luna-compat')
        assert response.value.ok and compat_launch.call_count == 1 and '--disable-extensions' in compat_launch.call_args.args[0]
        assert compat_launch.call_args.args[0][1].endswith('/zocko-luna-compat')
        assert page.locator('#popup').is_hidden()
        print("OK · Local Luna browser check and isolated Chromium launch")
        import stream_bridge
        sample=stream_bridge.title("luna","https://luna.amazon.de/game/testspiel/B0ABC01234")
        import stream_library
        import time
        news=stream_bridge.title("xbox","https://play.xbox.com/de-de/products/BT5P2X999VH2/neuheit")
        def samples(stats=None):
            if stats is not None:
                stats["lunaHint"]=True
                stats["fresh"]=[news]
            return [sample]
        with patch.object(stream_bridge,"inventory",side_effect=samples), patch.object(stream_library,"STORE",server.transfers.inbox.parent/"test-history.json"):

            tap("cloud:3")
            game=page.locator('[data-action="cloud:recent-'+sample["id"]+'"]')
            game.wait_for()
            assert "Testspiel" in game.inner_text()
            server.next_launch = 0
            import launcher
            with patch.object(launcher,"launch") as selected:
                with page.expect_response(server.origin+server.session+'api/launch') as response:
                    game.tap()
                assert response.value.ok and selected.call_args.args[0]==["screen:luna"]
                sample['played']=time.time_ns()//1000000
                tap('page:0')
                page.locator('.console-tiles [data-item="luna-marine"]').wait_for()
                assert page.locator('.console-tiles .luna-cover').count()==3
                assert 'Neuheit' in page.locator('.console-tiles').inner_text()
                assert 'Zuletzt gespielt' in page.locator('.console-side').inner_text()
                assert 'Testspiel' in page.locator('.console-quick').first.inner_text()
                assert page.locator('.console-quick').first.get_attribute('data-action')=='cloud:recent-'+sample['id']
                server.next_launch=0
                with page.expect_response(server.origin+server.session+'api/launch') as response:
                    tap('cloud:luna-marine')
                assert response.value.ok and selected.call_args.args[0]==['screen:luna']
                tap('page:2')
                assert page.locator('#cloud-grid .luna-cover').count()==8
                tap('cloud:3')
                tap('cloud:tiles')
                popup('cloud:set-hide')
                assert not page.locator('.console-tiles .luna-cover').count()
                tap('page:2')
                tap('cloud:3')
                tap('cloud:tiles')
                popup('cloud:set-show')
                page.locator('.console-tiles [data-item="luna-marine"]').wait_for()
                tap('page:2')
            tap("cloud:0")
        print("OK · Session-local cloud shelf, game id and Luna launch through menu")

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
        probe("""() => document.querySelector('#os-downloads')?.innerText.includes('In der Bibliothek')""")
        popup("os:downloads-library")
        page.locator('main').get_by_text('Testflug', exact=True).first.wait_for()
        tap("page:4")
        assert page.locator('#rom-grid').get_by_text('Testflug', exact=True).count() == 1
        print("OK · OS live transfer, no partial imports and automatic refresh in Library and Retro")
        import base64
        import usb_games
        import zocko_os as service_module
        local = inbox.parent/"ROMs"/"nes"/"Testflug.nes"
        backup = local.with_suffix(".sav")
        backup.write_bytes(b"fixture")
        key = page.locator('#rom-grid [aria-label="Optionen für Testflug"]').get_attribute("data-action").split(":",2)[2]
        tap("retro:options:"+key)
        popup("os:rom-erase:"+key)
        page.locator('#popup [data-action="os:rom-remove"]').wait_for()
        assert "Testflug.nes" in page.locator('#popup').inner_text()
        assert page.locator('#popup .actions button').first.inner_text()=="Abbrechen"
        popup("dismiss")
        assert local.exists() and (inbox/"Testflug.nes").exists()
        tap("page:1")
        tile=page.locator(f'#book-grid [data-item="{key}"]').first
        tile.focus()
        assert 'Select' in page.locator('footer .mini').inner_text()
        pad('select')
        page.locator('#popup [data-action="os:rom-remove"]').wait_for()
        assert 'Testflug.nes' in page.locator('#popup').inner_text()
        pad('select')
        assert page.locator('#popup .sel').inner_text()=='Abbrechen'
        pad('a')
        assert page.locator('#popup').is_hidden() and tile.evaluate("e=>e.classList.contains('sel')")
        assert local.exists() and (inbox/"Testflug.nes").exists()
        pad('rs')
        assert page.locator('#popup').is_visible() and not page.locator('#popup [data-action="os:rom-remove"]').count()
        pad('b')
        tile.focus()
        pad('select')
        page.locator('#popup [data-action="os:rom-remove"]').wait_for()
        pad('b')
        assert local.exists() and backup.read_bytes()==b"fixture"
        tile.focus()
        pad('select')
        page.locator('#popup [data-action="os:rom-remove"]').wait_for()
        pad('right')
        if not page.locator('#popup [data-action="os:rom-remove"].sel').count():
            pad('down')
        assert page.locator('#popup [data-action="os:rom-remove"].sel').count()==1
        pad('a')
        page.locator('#popup').wait_for(state="hidden")
        assert not local.exists() and not (inbox/"Testflug.nes").exists()
        assert backup.read_bytes()==b"fixture" and tile.count()==0
        print("OK · Library Select, safe default, repeat, B, focus, R3 and explicit controller deletion")
        tap("page:4")
        # Repeat via the storage management list to cover both routes.
        (inbox/"Testflug.nes").write_bytes(b"NES\x1a" + bytes([1]) + bytes(11 + 16384))
        server.transfers.files.scan()
        server.transfers.files.scan()
        tap("retro:rescan")
        page.locator('#rom-grid [aria-label="Optionen für Testflug"]').wait_for()
        unmapped = inbox/"Nicht zugeordnet.iso"
        unmapped.write_bytes(b"fixture")
        server.transfers.files.scan()
        server.transfers.files.scan()
        tap("os:downloads")
        popup("os:rom-manage")
        popup("os:rom-erase:"+key)
        popup("os:rom-remove")
        page.locator('#popup [data-erase-page]').wait_for()
        server.transfers.files.scan()
        server.transfers.files.scan()
        assert not local.exists() and not (inbox/"Testflug.nes").exists()
        assert backup.read_bytes()==b"fixture" and unmapped.is_file()
        page.locator('#popup [data-action^="os:rom-erase:inbox:"]').tap()
        page.locator('#popup [data-action="os:rom-remove"]').wait_for()
        assert "Downloads/Nicht zugeordnet.iso" in page.locator('#popup').inner_text()
        popup("os:rom-remove")
        page.locator('#popup [data-erase-page]').wait_for()
        assert not unmapped.exists() and backup.read_bytes()==b"fixture"
        assert not page.locator('#rom-grid [aria-label="Optionen für Testflug"]').count()
        page.keyboard.press("Escape")
        print("OK · real download and matching link removed only after confirmation, save intact")
        drive = inbox.parent/"external"/"ROMs"
        demo = drive/"nes"/"USB-Test.nes"
        demo.parent.mkdir(parents=True)
        demo.write_bytes(b"NES\x1a" + bytes([1]) + bytes(11 + 16384))
        import zipfile
        n64 = drive/"n64"/"Z-Test.zip"
        n64.parent.mkdir()
        with zipfile.ZipFile(n64, "w") as archive:
            # Synthetic short cartridge with European header CRCs in V64 order.
            raw = bytearray(8192)
            raw[:4] = bytes.fromhex("37804012")
            raw[16:24] = bytes.fromhex("67c56041 5f0f3c45")
            archive.writestr("Demo.v64", raw)
        active = remembered = False
        def usb_request(req):
            nonlocal active, remembered
            action = req["action"]
            if not action.startswith("rom-usb-"):
                return service(req)
            if action=="rom-usb-open":active = True
            if action=="rom-usb-remember":remembered = True
            if action=="rom-usb-eject":active = remembered = False
            return dict(ok=True, active=active, remembered=remembered)
        def mounted(fd):
            if not active:raise OSError()
            return ("133", "8:1", "1", os.fstat(fd).st_ino, b"example")
        with patch.object(usb_games, "ROOT", drive), patch.object(usb_games, "_site", side_effect=mounted), patch.object(service_module, "request", side_effect=usb_request):
            tap("retro:add")
            popup("os:rom-drive")
            popup("os:rom-use")
            popup("os:rom-remember")
            page.locator('#popup [data-action="os:rom-forget"]').wait_for()
            assert "frei von" in page.locator("#popup").inner_text()
            popup("os:rom-list-0")
            def cartridge(key):
                return page.evaluate("""id=>fetch('./api/cart',{method:'POST',headers:{'Content-Type':'application/json'},
                                      body:JSON.stringify({id})}).then(r=>r.json())""", key)
            game=page.evaluate("async()=> (await (await fetch('./api/apps')).json()).games.find(g=>g.source==='usb')")
            assert game["name"]=="USB-Test"
            assert "USB-Test" in page.locator("#popup").inner_text()
            page.keyboard.press("Escape")
            tap("retro:options:"+game["id"])
            assert "USB-Speicher" in page.locator("#popup").inner_text()
            assert not page.locator('#popup [data-action^="os:rom-erase:"]').count()
            page.keyboard.press("Escape")
            tap("page:1")
            page.locator('#book-grid [data-item="'+game["id"]+'"]').first.focus()
            pad('select')
            assert 'externen Speicher' in page.locator('#popup').inner_text()
            assert not page.locator('#popup [data-action="os:rom-remove"]').count()
            pad('b')
            tap("page:4")
            cart=cartridge(game["id"])
            assert cart["ok"] and base64.b64decode(cart["data"])==demo.read_bytes()
            assert not page.evaluate("""id=>fetch('./api/os',{method:'POST',headers:{'Content-Type':'application/json'},
                                     body:JSON.stringify({action:'rom-delete-preview',id})}).then(r=>r.json())""",game["id"])["ok"]
            assert not (local.parent/demo.name).exists()
            # Run the actual file check on USB, only the last process spawn is mocked.
            n64_game=page.evaluate("async()=> (await (await fetch('./api/apps')).json()).games.find(g=>g.system==='n64'&&g.source==='usb')")
            n64_id=n64_game["id"]
            tap("retro:options:"+n64_id)
            popup("os:n64:check:"+n64_id)
            page.locator('#popup [data-action^="os:n64:video:"]').wait_for()
            assert "ZIP · V64" in page.locator("#popup").inner_text()
            assert "Mario Party 3 · Europa" in page.locator("#popup").inner_text()
            assert "kürzer als 32 MiB" in page.locator("#popup").inner_text()
            with patch.object(launcher,"launch") as n64_launch:
                n64_launch.return_value.wait.side_effect = subprocess.TimeoutExpired("N64", 1.5)
                popup("os:n64:probe:"+n64_id)
                page.locator('#popup [data-action^="os:n64:check:"]').wait_for()
                assert n64_launch.call_args.args[1:] == (n64_id,"probe")
                server.next_launch = 0
                popup("os:n64:check:"+n64_id)
                popup("os:n64:video:"+n64_id)
                page.locator("#popup").wait_for(state="hidden")
                assert n64_launch.call_args.args[1:] == (n64_id,"video")
                assert n64_launch.call_args.args[0][-1] == str(n64)
                server.next_launch = 0
                tap("retro:options:"+n64_id)
                popup("os:n64:check:"+n64_id)
                page.locator('#popup [data-action^="os:n64:cpu:"]').wait_for()
                assert "„Bildhilfe“" in page.locator("#popup").inner_text()
                popup("os:n64:cpu:"+n64_id)
                page.locator("#popup").wait_for(state="hidden")
                assert n64_launch.call_args.args[1:] == (n64_id,"cpu")
                server.next_launch = 0
                tap("retro:options:"+n64_id)
                popup("os:n64:check:"+n64_id)
                n64_launch.return_value.wait.side_effect = None
                n64_launch.return_value.wait.return_value = -11
                popup("os:n64:auto:"+n64_id)
                page.locator('#popup').get_by_text('Signal 11',exact=False).wait_for()
                popup("os:n64:check:"+n64_id)
                page.locator('#popup [data-action^="os:n64:video:"]').wait_for()
                assert "„CPU-Test“" in page.locator("#popup").inner_text()
                pad("b")
            tap("retro:options:"+n64_id)
            popup("games:graphics:"+n64_id)
            page.locator('#popup [data-action^="games:meter:on:"]').wait_for()
            assert "Spezialprofil" in page.locator("#popup").inner_text()
            popup("games:profile:quality:"+n64_id)
            page.locator("#popup",has_text="960 × 720").wait_for()
            popup("games:meter:on:"+n64_id)
            page.locator('#popup [data-action^="games:meter:off:"]').wait_for()
            popup("games:meter:off:"+n64_id)
            page.locator('#popup [data-action^="games:meter:on:"]').wait_for()
            popup("games:profile:auto:"+n64_id)
            page.locator("#popup",has_text="640 × 480").wait_for()
            popup("dismiss")
            print("OK · N64 USB file, recovery, graphics, FPS and automatic profile reset")
            tap("retro:add")
            popup("os:rom-drive")
            popup("os:rom-eject")
            page.locator('#popup [data-action="os:rom-use"]').wait_for()
            assert not page.locator('#rom-grid [aria-label="Optionen für USB-Test"]').count()
            assert not cartridge(game["id"])["ok"]
            assert demo.is_file()
            page.keyboard.press("Escape")
        print("OK · USB game scanned, opened directly and ejected on a simulated read-only mount")
        archived = inbox/"Archiv.zip"
        with zipfile.ZipFile(archived, "w") as archive:
            archive.writestr("Notes.txt", b"fixture")
            archive.writestr("Module/Demo.n64", bytes.fromhex("40123780")+bytes(8188))
        server.transfers.files.scan()
        server.transfers.files.scan()
        tap("os:downloads")
        popup("os:n64:archives")
        page.locator('#popup [data-action^="os:n64:add:inbox:"]').tap()
        page.locator('#popup [data-action="os:rom-library"]').wait_for()
        assert os.path.samefile(archived, local.parents[1]/"n64"/archived.name)
        page.keyboard.press("Escape")
        print("OK · N64 ZIP from Downloads linked without duplicating storage")
        tap("retro:add")
        assert "ZOCKO/Downloads" in page.locator("#popup").inner_text()
        assert page.locator('#popup [data-action="retro:rescan"]').is_visible()
        popup("retro:systems")
        tap("retro:system:psx")
        assert "BIOS/" in page.locator("#popup").inner_text()
        assert "Viele Spiele starten ohne BIOS" in console_text()
        popup('room:games:psx')
        popup('retro:options:pack:sternwache')
        assert page.locator('#popup [data-action="games:graphics:pack:sternwache"]').count()==1
        assert "einrichten" not in console_text().lower()
        assert page.locator('#popup [data-action^="retro:via:"]').count()==2
        popup('games:graphics:pack:sternwache')
        page.locator('#popup [data-action="quality:title:pack:sternwache"]').wait_for()
        assert "PS1" in console_text()
        popup('dismiss')
        tap("retro:system:psx")
        for key in ("sternwache", "schaltwerk"):
            assert page.locator(f'#popup [data-action="retro:launch:pack:{key}"]').count() == 1
        assert "Spieleordner öffnen" not in page.locator("#popup").inner_text()
        popup("dismiss")
        tap("page:3")
        assert "Netzwerk" in page.locator("main").inner_text() and "Linux" not in page.locator("main").inner_text()
        assert "Abmelden" not in page.locator("main").inner_text()
        import xbox
        devices = dict(xbox=dict(available=True,installed=False,ready=False,detail="CPU-Grafik · Test"),
                       xbox360=dict(available=False,installed=False,ready=False,detail="AVX erforderlich"))
        with patch.object(xbox, "request", return_value=dict(ok=True,devices=devices,busy=False,message="")) as actions:
            tap("os:consoles")
            popup("os:consoles:xbox360")
            page.locator("#popup").get_by_text("AVX erforderlich",exact=False).wait_for()
            assert not page.locator('#popup [data-action^="os:consoles:confirm"]').count()
            popup("os:consoles")
            popup("os:consoles:xbox")
            popup("os:consoles:confirm:xbox")
            assert "Flathub" in page.locator("#popup").inner_text()
            assert all(c.args[0]=={"action":"xbox-status"} for c in actions.call_args_list)
            popup("os:consoles:install:xbox")
            page.locator("#popup").get_by_text("BIOS/xbox/",exact=False).wait_for()
            assert actions.call_args.args[0]==dict(action="xbox-install",system="xbox",confirm="yes")
            popup("dismiss")
            tap("page:4")
            tap("retro:tab:2")
            before = launch.call_count
            assert "GameCube" in console_text("main")
            for key in ("psx", "ps2", "gc", "wii", "xbox", "xbox360"):
                assert page.locator(f'main [data-action="retro:system:{key}"]').count()==1
            tap("retro:system:gc")
            assert "GameCube" in console_text()
            popup("retro:configure:dolphin")
            assert "Nutzungsstatistik" in console_text()
            assert page.locator('#popup [data-action="retro:system:gc"]').count()==1
            popup("dismiss")
            assert launch.call_count == before
            tap("os:consoles")
            popup("retro:system:ps2")
            assert "Einzelne Titel können langsam laufen" in console_text()
            popup("os:consoles:sony")
            assert "keine PS1- oder PS2-Datei" in page.locator("#popup").inner_text()
            import launcher
            # Verify the exact store, library and streaming targets without login or purchases.
            with patch.object(launcher,"launch") as external, patch.object(launcher,"chromium_profile",
                  return_value=("/usr/bin/chromium",Path("/tmp/profile"))):
                for provider, url in [
                    ("shop_ps","https://store.playstation.com/de-de/"),
                    ("ps_library","https://library.playstation.com/recently-purchased"),
                    ("ps_download","https://www.playstation.com/de-de/support/games/find-download-games-ps-store/"),
                    ("xbox_owned","https://play.xbox.com/de-de/gallery/buy-and-stream"),
                    ("xbox_compat","https://www.xbox.com/de-de/games/backward-compatibility"),
                    ("shop_xbox","https://www.xbox.com/de-DE/games/browse")]:
                    if provider == "xbox_owned":
                        popup("os:consoles")
                        popup("os:consoles:microsoft")
                        assert "keine ISO" in page.locator("#popup").inner_text()
                    server.next_launch = 0
                    with page.expect_response(server.origin+server.session+'api/browser') as response:
                        popup("os:consoles:web:"+provider)
                    cmd = external.call_args.args[0]
                    assert response.value.ok and url in cmd and "--class=ZockoBrowser" in cmd, cmd
                    assert "--kiosk" in cmd and "--start-fullscreen" in cmd and "--new-window" not in cmd
                    assert sum(arg.startswith("--force-device-scale-factor=") for arg in cmd)==1
                import web_navigation
                with patch.object(web_navigation,"navigate",return_value=True) as forward:
                    server.next_launch = 0
                    count = external.call_count
                    with page.expect_response(server.origin+server.session+'api/browser') as response:
                        popup("os:consoles:web:"+provider)
                    assert response.value.json()["resumed"] and external.call_count == count
                    forward.assert_called_once_with("web",url)
                server.next_launch = 0
                with page.expect_response(server.origin+server.session+'api/launch') as response:
                    popup("os:consoles:cloud")
                assert response.value.ok and external.call_args.args[0] == ["screen:xbox"]
                devices["xbox360"].update(available=True,arm=True,engine="Xenia Edge",detail=xbox.CORE_MISSING)
                devices["xbox"].update(arm=True,installed=True,ready=True,detail="Vulkan",engine="xemu")
                arm_start = actions.call_count
                popup("os:consoles")
                for key in ("psx", "ps2"):
                    page.locator('#popup [data-action="retro:system:'+key+'"]',has_text="Direkt spielen").wait_for()
                popup("os:consoles:xbox360")
                page.locator('#popup [data-action="os:ota-status"]').wait_for()
                assert "Softwareupdate" in page.locator("#popup").inner_text()
                assert not page.locator('#popup [data-action^="os:consoles:confirm"]').count()
                devices["xbox360"].update(installed=True,ready=True,detail="Vulkan")
                popup("os:consoles:xbox360")
                page.locator("#popup",has_text="In GALAXIO integriert").wait_for()
                assert "Xbox 360" in console_text()
                for action in ('os:bt','os:audio','os:rom-drive'):
                    assert page.locator(f'#popup [data-action="{action}"]').count()==1
                assert not page.locator('#popup [data-action^="os:consoles:confirm"],#popup [data-action="os:ota-status"]').count()
                popup("dismiss")
                disc = launcher.ROM_HOME/'xbox'/'Test Disc.iso'
                disc.parent.mkdir(parents=True,exist_ok=True)
                disc.write_bytes(b'UI fixture, never executed')
                tap("os:consoles")
                popup("os:consoles:xbox")
                page.locator('#popup [data-action="room:games:xbox"]').wait_for()
                assert not page.locator('#popup [data-action^="os:consoles:confirm"]').count()
                assert "mcpx_1.0.bin" in page.locator("#popup").inner_text()
                assert all(c.args[0]=={"action":"xbox-status"} for c in actions.call_args_list[arm_start:])
                previous = page.viewport_size
                page.set_viewport_size(dict(width=3840,height=2160))
                assert page.evaluate("""() => [...document.querySelectorAll('#popup .dialog,#popup button')]
                    .every(e=>e.scrollWidth<=e.clientWidth+1&&e.getBoundingClientRect().right<=innerWidth)""")
                page.set_viewport_size(previous)
                popup('room:games:xbox')
                page.locator('#popup [data-action^="retro:options:"]').first.tap()
                assert page.locator('#popup [data-action^="games:graphics:"]').count()==1
                popup('dismiss')
                disc.unlink()
                tap("os:consoles")
                popup("os:consoles:xbox")
                server.next_launch = 0
                with patch.object(xbox,"command",return_value=["xemu"]) as dashboard:
                    with page.expect_response(server.origin+server.session+'api/launch') as response:
                        popup("os:consoles:dashboard")
                    assert response.value.ok and external.call_args.args[0] == ["xemu"]
                    dashboard.assert_called_once_with("xbox",None)
            print("OK · official stores, PS library, Xbox cloud, bundled ARM cores, 4K layout and disc-free Xbox boot")
            tap("page:3")
        print("OK · PlayStation and Xbox from system and retro, hardware gate, explicit PC setup")
        tap("os:cores-status")
        page.locator('#popup [data-action="os:cores-confirm"]').wait_for()
        assert "Nintendo 3DS" in console_text()
        popup("os:cores-confirm")
        assert "Libretro" in page.locator("#popup").inner_text()
        popup("dismiss")
        import zocko_cores
        local = dict(ok=True, busy=False, failed=[], missing=["Nintendo 3DS"], total=12, onCard=1)
        done = dict(local, missing=[], onCard=0)
        with patch.object(zocko_cores.manager, "request", side_effect=[local, done]) as cores:
            tap("os:cores-status")
            popup("os:cores-repair-confirm")
            assert "Internetverbindung" in page.locator("#popup").inner_text()
            popup("os:cores-repair")
            page.locator("#popup").get_by_text("12 von 12 Zusatzpaketen", exact=False).wait_for()
            assert "offline verfügbar" in page.locator("#popup").inner_text()
            assert not page.locator('#popup [data-action^="os:cores-"]').count()
            assert [c.args[0] for c in cores.call_args_list] == [
                {"action": "cores-status"}, {"action": "cores-repair", "confirm": "yes"}]
            popup("dismiss")
        print("OK · SD repair requests only offline installation and shows all 12 verified cores")
        tap("console")
        instructions = page.locator("#popup").inner_text()
        assert all(text in instructions for text in ("Zurück zu GALAXIO", "Super + Z", "Guide, PS oder Home", "L1 + R1 + Start"))
        page.keyboard.press("Escape")
        tap("leave")
        popup("os:off")
        page.keyboard.press("Escape")
        # The game storage dialog reads the local catalogue, without changing any games.
        assert all(call.args[0] == {"action":"native-status"} or
                   call.args[0]["action"] in ("ota-healthy","ota-poll","ota-status","ota-usb-status","input-status","input-done","web-resume","web-action","sessions","requirements-status","players",
                                              "remote-ps-discover","remote-ps-pair","remote-pair","remote-close","remote-status","remote-save","remote-stream","remote-ps",
                                              "hardware","graphics-status","graphics-set","graphics-meter") for call in service.call_args_list), {call.args[0]["action"] for call in service.call_args_list}
        tap("os:audio")
        page.locator('#popup [data-action="os:audio:test"].sel').wait_for()
        assert not page.locator('#popup img').count()
        pad("a")
        page.get_by_text("Testton abgespielt.",exact=False).wait_for()
        popup("os:audio:up")
        page.get_by_text("60 %",exact=False).first.wait_for()
        popup("os:audio:mute")
        page.locator('#popup [data-action="os:audio:mute"]',has_text="Ton an").wait_for()
        assert not page.locator('#popup [data-action="os:audio:test"]').count()
        popup("os:audio:out1")
        page.locator('#popup [data-action="os:audio:out1"]',has_text="Aktiv").wait_for()
        audio=[c.args[0] for c in service.call_args_list if c.args[0]["action"].startswith("audio-")]
        assert audio==[dict(action="audio-status"),dict(action="audio-test"),dict(action="audio-volume",volume=60),
                       dict(action="audio-mute",muted=True),dict(action="audio-select",id="b"*24)], audio
        pad("b")
        print("OK · Audio device, volume, mute, controller test tone and escaped HDMI name")
        rollback = page.locator('#popup [data-action="os:ota-rollback-ask"]')
        tap("os:ota-status")
        rollback.wait_for()
        assert rollback.inner_text()=="Zur Vorversion"
        assert "Vorversion 0.11.7 · System B" in page.locator("#popup").inner_text()
        assert "System A aktiv · Updateziel System B" in page.locator("#popup").inner_text()
        assert not page.locator('#popup [data-action="os:ota-storage"]').count()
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
        assert "das inaktive System B" in page.locator("#popup").inner_text()
        assert "Nach der Installation wird die Zwischenkopie entfernt" in page.locator("#popup").inner_text()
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
        assert "0.12.6" in page.locator("#modal-title").inner_text()
        assert "offline" in page.locator("#popup").inner_text()
        assert "das inaktive System A" in page.locator("#popup").inner_text()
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
        assert any(c.args[0]==dict(action="ota-usb-install",confirm="yes",version="0.12.6")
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
        page.locator('#tabs .active[data-action="page:0"]').wait_for()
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
        # A failed background job must provide a direct route to storage,
        # also after the launcher itself has restarted. No automatic grow.
        server.test_new_boot()
        page.reload()
        tap("page:3")
        tap("os:ota-status")
        popup("os:ota-ask")
        popup("os:ota-install")
        page.locator('#os-update[data-phase="busy"]').wait_for()
        server.test_low_space.set()
        server.test_finish_transfer.set()
        failed=page.locator('#os-update[data-phase="failed"]')
        failed.wait_for()
        assert page.locator('#popup').is_hidden()
        assert "MiB" in failed.get_attribute('aria-label')
        page.reload()
        failed.tap()
        page.locator('#popup [data-action="os:ota-storage"].sel').wait_for()
        assert "System B aktiv · Updateziel System A" in page.locator("#popup").inner_text()
        verify_dialog_width()
        pad("a")
        page.locator('#popup [data-action="os:ota-expand"]').wait_for()
        summary=page.locator('#popup').inner_text()
        pc = launcher.hardware_info()["arch"] == "x86_64"
        data_label = "ROMs, Spiele und Daten" if pc else "Datenpartition für Spiele und Updates"
        boot_label = "Startdateien von GALAXIO OS" if pc else "Startpartition für Windows und ROMs"
        data_row, boot_row = page.locator("#popup .os-storage > div").all_inner_texts()
        assert data_label in data_row and "127 MiB" in data_row, data_row
        assert boot_label in boot_row and "45 MiB" in boot_row, boot_row
        assert "System B aktiv · Updateziel System A" in summary
        verify_dialog_width()
        popup("os:ota-expand")
        page.locator('#popup [data-action="dismiss"].sel').wait_for()
        pad("a")
        assert page.locator('#popup').is_hidden()
        assert not any(c.args[0]["action"] in ("ota-grow","ota-apply") for c in service.call_args_list)
        assert sum(c.args[0]["action"]=="ota-install" for c in service.call_args_list)==2
        tap("page:3")
        tap("os:diagnostics")
        page.locator('#popup [data-action="os:diagnostics"]').wait_for()
        assert "Signal 11" in console_text() and "Super Nintendo" in console_text()
        assert "Erkannte Gamepads 2" in page.locator("#popup").inner_text()
        assert "2 Gamepads (1 mit Profil, 1 mit Standardbelegung)" in page.locator("#popup").inner_text()
        assert "Datenträger 4,5 %" in page.locator("#popup").inner_text()
        assert "124 MiB" in page.locator("#popup").inner_text()
        page.keyboard.press("Escape")
        tap("os:ota-storage")
        popup("os:ota-expand")
        page.keyboard.press("Escape")
        assert not any(c.args[0]["action"]=="ota-grow" for c in service.call_args_list)
        failed.tap()
        popup("os:ota-storage")
        popup("os:ota-expand")
        popup("os:ota-grow")
        page.get_by_text("Speicher erweitert.",exact=False).wait_for()
        assert badge.is_hidden() and "53000 MiB" in page.locator("#popup").inner_text()
        assert not page.locator('#popup [data-action="os:ota-expand"]').count()
        assert [c.args[0] for c in service.call_args_list if c.args[0]["action"]=="ota-grow"] == [
            {"action":"ota-grow","confirm":"yes"}]
        popup("os:ota-status")
        page.locator('#popup [data-action="os:ota-ask"]').wait_for()
        assert not page.locator('#popup [data-action="os:ota-storage"]').count()
        page.keyboard.press("Escape")
        assert page.locator("button.sel:visible").count()==1
        # Show removal only for an interrupted online transfer. A is safe by
        # default; fresh status after confirmation must remove the action.
        server.test_partial=True
        tap("os:ota-storage")
        page.locator('#popup [data-action="os:ota-clean-ask"].sel').wait_for()
        assert "46.671 MiB" in console_text() and "1.306 MiB" in console_text()
        assert "45,6 GiB frei von 53,6 GiB" in console_text() and "85 % frei" in console_text()
        assert "256 MiB" in console_text() and "Systembereiche A und B" in console_text()
        assert page.locator('#popup .os-storage progress').count()==2
        verify_dialog_width()
        pad("a")
        page.locator('#popup [data-action="os:ota-storage"].sel').wait_for()
        assert "Spielstände" in console_text() and "von vorn" in console_text()
        verify_dialog_width()
        pad("a")
        page.locator('#popup [data-action="os:ota-clean-ask"].sel').wait_for()
        assert not any(c.args[0]["action"]=="ota-clean" for c in service.call_args_list)
        pad("a")
        pad("right")
        page.locator('#popup [data-action="os:ota-clean"].sel').wait_for()
        pad("a")
        page.get_by_text("Teil-Download entfernt",exact=False).wait_for()
        assert not page.locator('#popup [data-action="os:ota-clean-ask"]').count()
        assert "46.927 MiB" in console_text()
        assert [c.args[0] for c in service.call_args_list if c.args[0]["action"]=="ota-clean"]==[
            {"action":"ota-clean","confirm":"yes","token":"a"*64}]
        page.keyboard.press("Escape")
        print("OK · Storage meters, safe gamepad cancel and explicit partial update removal")
        print("OK · Background storage warning, both update targets, MiB breakdown and explicit resize confirmation")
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
        assert launch.call_count == 2
        tap("os:wifi")
        page.locator('#popup [data-action="os:lan-status"]').wait_for()
        assert "Aktiv über LAN" in page.locator('#popup').inner_text()
        assert "WLAN in Reserve" in page.locator('#popup').inner_text()
        popup('os:lan-status')
        popup('os:lan-ask')
        assert 'nexowatt.github.io' in page.locator('#popup').inner_text()
        popup('os:lan-status')
        assert not any(c.args[0]['action']=='lan-check-on' for c in service.call_args_list)
        popup('os:lan-ask')
        popup('os:lan-check-on')
        page.get_by_text('Internetprüfung aus',exact=True).wait_for()
        assert any(c.args[0]=={'action':'lan-check-on','confirm':'yes'} for c in service.call_args_list)
        popup('os:lan-check-off')
        page.get_by_text('Internetprüfung ein',exact=True).wait_for()
        popup('os:wifi')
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
        popup('os:dual')
        assert not page.locator("#popup img").count()
        popup('os:select:0:a')
        assert masked() and "5 GHz" in note.inner_text()
        secret.fill('Test5GHz')
        popup('os:connect')
        page.get_by_text('WLAN verbunden',exact=True).wait_for()
        assert last_connect()['kind']=='wpa-psk' and last_connect()['band']=='a'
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
        # Match the system modules supplied by os/stage.py before menu installation.
        for module in ('slots.py','ota.py','oc_testboot.py','usb_update.py'):
            shutil.copyfile(args.zocko / 'os' / module, path / 'linux' / module)
        install.install(path)
        sys.path.insert(0,str(path / 'linux'))
        import launcher
        import zocko_os
        import n64_file
        n64_file.RUNTIME = path
        launcher.ROM_HOME = path/'my-card'/'ZOCKO'/'ROMs'
        launcher.PROFILE = path/'my-card'/'.local'/'share'/'zocko-profile'
        assert launcher.SYSTEMS["snes"]["cores"][0] == "bsnes"
        assert '"cores":["bsnes",' in (path / "web/index.html").read_text()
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
        for exe in ("retroarch", "/usr/local/bin/zocko-retro"):
            assert zocko_os.emulator_name([exe,"-L","/usr/lib/libretro/bsnes_libretro.so","secret.sfc"])=="bsnes"
            assert not zocko_os.emulator_name([exe,"-L","/personal/other.sfc"])
        assert not zocko_os.emulator_name(["chromium","https://example.invalid"])
        assert zocko_os.emulator_name(["/usr/bin/dolphin-emu","private.iso"])=="Dolphin"
        verify_emulator_routes(launcher,path)
        verify_service(zocko_os,path)
        verify_launch_profile(zocko_os,launcher,path)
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
        low_space=threading.Event()
        end_rollback=threading.Event()
        def new_boot():
            nonlocal usb
            progress.clear()
            end_transfer.clear()
            low_space.clear()
            usb=False
        def mock(req):
            nonlocal beta,usb
            if req["action"]=="sessions":return dict(ok=True,sessions=[])
            if req=={"action":"native-status"}:return dict(ok=True,games=[])
            if req["action"].startswith("graphics-"):
                import game_graphics
                board = dict(ok=True, model="Raspberry Pi 5", arch="aarch64", cores=4, ramTotal=8050,
                             accelerated=True, vulkan="V3D 7.1", cpuTemp=49, ramAvailable=4200)
                with patch.object(game_graphics, "PROFILES", path/"ui-graphics.json"), \
                     patch.object(game_graphics.hardware,"request",return_value=board), \
                     patch.object(game_graphics.hardware,"_probe",return_value=""), \
                     patch.object(os,"getuid",return_value=1000), patch.object(os,"geteuid",return_value=1000):
                    return game_graphics.request(req)
            if req["action"]=="web-action":
                menu=getattr(server, "web_menu", "")
                server.web_menu=""
                return dict(ok=True,menu=menu)
            if req["action"]=="remote-status":
                return dict(ok=True,profile={},**getattr(server,"test_remote_status",{}))
            if req["action"]=="remote-ps-discover":
                return dict(ok=True,devices=[dict(name="PS5-Test",host="192.168.1.23")])
            if req["action"]=="remote-ps-pair":
                return dict(ok=True,name="PS5-Test",host=req["host"])
            if req["action"] in ("remote-pair","remote-close","remote-save","remote-ps","remote-stream"):
                return dict(ok=True)
            if req["action"]=="diagnostics":
                return dict(ok=True,dock=True,pads=2,ram=124,oom=0,cpu=53,emulator=dict(name="mednafen_snes",code=-11),controllers=2,profiles=1,generic=1,ioWait=4.5)
            if req["action"].startswith("intro-"):
                with patch.object(zocko_os, "INTRO_MODE", path / "ui-intro-mode"), \
                     patch.object(zocko_os, "OS_ID", path / "zocko-id"), patch.object(zocko_os, "os", wraps=os) as user:
                    user.getuid.return_value = user.geteuid.return_value = zocko_os.USER
                    return local(req)
            if req["action"]=="ota-beta":beta=not beta
            if req["action"]=="ota-rollback":return dict(ok=end_rollback.wait(12))
            if req["action"]=="ota-clean" or (req["action"]=="ota-storage" and getattr(server,"test_partial",False)):
                removed=req["action"]=="ota-clean"
                if removed:server.test_partial=False
                free=46927 if removed else 46671
                return dict(ok=True,slot="B",freeMiB=free,total=53.6,max=54,expand=False,expandableBytes=0,
                            freeBytes=free*1048576,totalBytes=54886*1048576,
                            bootFreeMiB=1306,bootTotalMiB=3072,bootFreeBytes=1306*1048576,bootTotalBytes=3072*1048576,
                            removedBytes=256*1048576 if removed else 0,
                            cleanupBytes=0 if removed else 256*1048576,cleanupToken="" if removed else "a"*64)
            if req["action"]=="ota-storage":
                return dict(ok=True,slot="B",free=0.1,freeMiB=127,bootFreeMiB=45,total=2,max=58,expand=True)
            if req["action"]=="ota-grow":
                new_boot()
                return dict(ok=True,slot="B",free=51.8,freeMiB=53000,bootFreeMiB=45,total=58,max=58,expand=False)
            if req["action"]=="players":return dict(ok=True,players=[])
            if req["action"].startswith("audio-"):
                return dict(ok=True,outputs=[dict(id="a"*24,name="HDMI <img src=x>"),dict(id="b"*24,name="USB")],
                            selected=req.get("id","a"*24),volume=req.get("volume",50),muted=req.get("muted",False),
                            message="Testton abgespielt." if req["action"]=="audio-test" else "")
            if req["action"]=="ota-healthy":return dict(ok=True)
            if req["action"]=="ota-usb-status":return dict(ok=True,usbPresent=not progress.is_set())
            if req["action"]=="ota-usb":usb=True
            if req["action"] in ("ota-usb-install","ota-install"):progress.set()
            if progress.is_set() and req["action"] in ("ota-status","ota-usb-install","ota-install","ota-poll"):
                done=end_transfer.is_set()
                if done and low_space.is_set():
                    return dict(ok=True,current="0.11.12",slot="B",version="0.12.0",source="online",busy=False,
                                installing=False,ready=False,storageHelp=True,message="127 MiB frei. Speicherplatz prüfen.",
                                auto=True,beta=beta)
                message="Update bereit." if done else "USB · Kopieren 42 %" if usb else "Download 57 %"
                return dict(ok=True,current="0.11.8",slot="A",version="",source="",busy=not done,
                            previous="0.11.7",previousSlot="B",  # even stale hints must never override busy/ready
                            installing=not done,ready=done,message=message,auto=True,beta=beta)
            if usb and req["action"].startswith("ota-"):
                return dict(ok=True,current="0.11.6",slot="B",version="0.12.6",source="usb",busy=False,
                            ready=req["action"]=="ota-usb-install",message="USB-Test",auto=True,beta=beta)
            if req["action"].startswith("ota-"):
                return dict(ok=True,current="0.11.8",slot="A",version="0.12.0",previous="0.11.7",previousSlot="B",
                            busy=False,ready=False,message="Update verfügbar.",auto=True,beta=beta)
            if req["action"]=="connect":
                if req["password"]=="Fehler123":
                    return {"ok":False,"error":"WLAN 04 · Test <img src=x>"}
                return {"ok":True,"ip":"192.0.2.7","warning":"Hinweis <img src=x>" if req.get('band') else ""}
            if req["action"] in ("lan-status","lan-check-on","lan-check-off"):
                return dict(ok=True,enabled=req["action"]=="lan-check-on")
            return {"ok":True,"ethernet":True,"wifi":True,"radio":True,"routes":{"IPv4":"LAN","IPv6":"LAN"},
                    "networks":[{"ssid":"<img src=x>","kind":"wpa-psk","strength":99,"mixed":True,"dualBand":True},
                                {"ssid":"<img src=x>","kind":"sae","strength":82}]}
        with launcher.Server(port=0,config=path/'test.json') as server, patch.object(zocko_os,'request',side_effect=mock) as service:
            server.test_finish_transfer = end_transfer
            server.test_low_space = low_space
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
                    return next(('/usr/bin/'+x for x in names if x in ('chiaki','moonlight','xdg-open','retroarch','dolphin-emu')),None)
                def fake_core(name):
                    return path / (name + '_libretro.so') if name in ('pcsx_rearmed','mednafen_psx','play','mupen64plus_next') else None
                with patch.object(launcher,'executable',side_effect=fake_executable), \
                     patch.object(launcher,'installed_core',side_effect=lambda name, paths: fake_core(name)), \
                     patch.object(launcher,'launch') as launch, \
                     patch.object(launcher,'stream_window',side_effect=lambda key:['screen:'+key]):
                    browser(server,service,str(args.chromium.resolve()),launch)
            server.shutdown()


if __name__ == "__main__":
    main()
