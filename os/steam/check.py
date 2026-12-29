"""Offline Steam integration tests. No account, root, client download or installation."""
import argparse
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile
import threading
from urllib.parse import parse_qs, urlsplit
from types import SimpleNamespace
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(HERE.parent / "menu"))
import install
import volume


def check_display():
    fn = runpy.run_path(str(HERE / 'deck-display'))['orient']
    with patch.dict(fn.__globals__):
        calls = []

        def run(*args):
            calls.append(args)
            if args[0] == "xrandr" and args[1] == "--query":
                return "eDP-1 connected primary 800x1280+0+0\nHDMI-1 connected 1280x720+0+0"
            if args[:2] == ("xinput", "--list"):
                return "FTS3528:00 2808:1015 id=11 [slave pointer (2)]\nMouse id=13 [slave pointer (2)]"
            if args[:2] == ("xinput", "list-props"):
                return f'Device Node (62): "/dev/input/event{args[-1]}"'
            if args[0] == "udevadm":
                return "ID_INPUT_TOUCHSCREEN=1" if args[-1].endswith("11") else "ID_BUS=usb"
            return ""

        fn.__globals__["run"] = run
        fn()
        assert ("xrandr", "--output", "eDP-1", "--rotate", "right") in calls
        assert [x for x in calls if "--map-to-output" in x] == [("xinput", "--map-to-output", "11", "eDP-1")]
        calls.clear()
        fn.__globals__["run"] = lambda *a: calls.append(a) or "eDP-1 connected 1280x800+0+0 right"
        fn()
        assert not any("--rotate" in x for x in calls)
    print("OK · Internal portrait panel, external monitor and touchscreen mapping")


def exercise(path, launcher, deck):
    api = deck.SteamSetup(launcher)
    bat = path / "BAT1"
    bat.mkdir()
    (bat / "type").write_text("Battery\n")
    (bat / "capacity").write_text("71\n")
    assert deck.battery(path) == 71
    (bat / "capacity").write_text("107\n")
    assert deck.battery(path) == -1
    with patch.object(volume, "pactl", return_value="left 98%, right 99%") as pactl:
        volume.adjust("up")
        pactl.assert_called_with("set-sink-volume", volume.SINK, "100%", "100%")
        volume.adjust("down")
        pactl.assert_called_with("set-sink-volume", volume.SINK, "93%", "94%")
        volume.adjust("mute")
        pactl.assert_called_with("set-sink-mute", volume.SINK, "toggle")
    with patch.object(deck, "DMI", path):
        (path / "sys_vendor").write_text("Valve\n")
        for model, suffix in (("Jupiter", "LCD"), ("Galileo", "OLED")):
            (path / "product_name").write_text(model + "\n")
            assert deck.model() == "Steam Deck " + suffix
            flatpak = [deck.FLATPAK, "run", "--user", "--arch=x86_64", "--branch=stable", deck.APP]
            with patch.object(deck, "client", return_value=flatpak):
                assert launcher.command("app_steam") == flatpak + ["-bigpicture"]
        (path / "sys_vendor").write_text("Other")
        assert deck.model() == "ZOCKO PC"
    import arm_steam, boost, steam_game
    with patch.object(os, "uname", return_value=SimpleNamespace(machine="aarch64")), \
            patch.dict(os.environ, ZOCKO_SESSION="1", DISPLAY=":0", XDG_SESSION_TYPE="x11"), \
            patch.object(boost, "pi5", return_value=True), \
            patch.object(arm_steam, "status", return_value={"ready":True, "fex":False}), \
            patch.object(arm_steam, "local", side_effect=lambda name, *args: path/name):
        steam = deck.client()
        assert launcher.command("app_steam") == steam + ["-gamepadui"]
        for uri in ("steam://store/42", "steam://install/42"):
            assert steam_game.prepare_uri(steam + [uri]) == steam + ["-gamepadui", uri]
        assert steam_game.prepare_uri(steam + ["-applaunch", "42"]) == steam + ["-applaunch", "42"]
    print("OK · Native Pi controller UI, unmodified game launch and Steam Deck Big Picture")
    for payload in ({}, None, "test", {"action": []}, {"action":"proton", "id":"42"}, {"action":"shell"}):
        assert not api.request(payload)["ok"]
    with patch.object(deck.os, "geteuid", return_value=0):
        assert not api.request({"action":"install"})["ok"]
    with patch.object(deck.os, "uname", return_value=SimpleNamespace(machine="aarch64")):
        assert not api.request({"action":"status"})["ok"]
    assert not api.request({"action":"proton"})["ok"]
    assert not api.request({"action":"update"})["ok"]
    with patch.object(deck.subprocess, "run") as call, \
         patch.object(deck.pcsetup, "user_remote", return_value=(False,"Quelle gesperrt.")):
        try:
            deck.provision("install")
            raise AssertionError
        except ValueError as error:
            assert "gesperrt" in str(error)
        with patch.object(deck.shutil, "disk_usage", return_value=SimpleNamespace(free=0)):
            try:
                deck.provision("install")
                raise AssertionError
            except ValueError as error:
                assert "GiB" in str(error)
        call.assert_not_called()
    with patch.object(deck.subprocess, "run") as call, \
         patch.object(deck.pcsetup, "user_remote", side_effect=[(False,""),(True,""),(True,"")]), \
         patch.object(deck.pcsetup, "output", return_value="flathub"), \
         patch.object(deck, "client", return_value=["test"]):
        deck.provision("install")
        deck.provision("update")
        commands = [c.args[0] for c in call.call_args_list]
        assert [c[1] for c in commands] == ["remote-add", "install", "update"]
        assert "--from" in commands[0] and Path(commands[0][-1]).is_file()
        assert commands[1][-2:] == ["flathub", deck.REF] and commands[2][-1] == deck.REF
        assert all("--user" in cmd and "--no-gpg-verify" not in cmd for cmd in commands)
    print("OK · DMI, architecture, privilege, action, storage and Flatpak guards")


def browser(path, executable, launcher, deck):
    from playwright.sync_api import sync_playwright
    active = path/".local/share/flatpak/app"/deck.APP/"x86_64/stable/active"
    apps = path/".var/app"/deck.APP/"data/Steam/steamapps"

    def install_client(action):
        assert action == 'install'
        active.mkdir(parents=True)
        for app_id, name in (("1493710", "Proton - Experimental"), ("12345", "Testspiel")):
            folder = apps/"common"/name
            folder.mkdir(parents=True)
            (apps/f"appmanifest_{app_id}.acf").write_text(
                f'"AppState" {{ "appid" "{app_id}" "installdir" "{name}" "name" "{name}" "StateFlags" "4" }}')
        script = apps/"common/Proton - Experimental/proton"
        script.write_text("test")
        script.chmod(0o700)

    with launcher.Server(port=0,config=path/'test.json') as server, \
         patch.object(deck,'provision',side_effect=install_client) as provision, \
         patch.object(launcher,'launch') as launch, sync_playwright() as pw:
        thread = threading.Thread(target=server.serve_forever,daemon=True)
        thread.start()
        browser = pw.chromium.launch(executable_path=executable)
        page = browser.new_page(viewport={"width":1280, "height":800}, has_touch=True)
        page.add_init_script("localStorage.setItem('zocko.osPadReady','true')")
        page.set_default_timeout(10000)
        page.route("https://**", lambda r: r.abort())
        errors = []
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.goto(server.origin + server.session)

        def tap(action, prefix="#popup "):
            page.locator(prefix + '[data-action="'+action+'"]').first.tap()

        def account():
            tap("games:more", "main ")
            tap("book:steam")

        tap("page:3", "")
        account()
        with patch.object(server.steam_link, 'launch') as open_page:
            tap("steam-account:begin")
            page.locator('[data-action="steam-account:cancel"]').wait_for()
            started = urlsplit(open_page.call_args.args[0])
            assert (started.scheme, started.netloc, started.path) == ('https', 'steamcommunity.com', '/openid/login')
            callback = parse_qs(started.query)['openid.return_to'][0]
            assert urlsplit(callback).hostname == "127.0.0.1" and server.session not in callback
            tap('steam-account:cancel')
            page.locator('[data-action="steam-account:begin"]').wait_for()
            assert server.steam_link.pending is None
        tap('dismiss')
        # A simulated verified identity, never an actual user's account.
        with patch.object(server.steam_link, 'identity', '76561198000000001'), patch.object(deck, 'open_steam_page') as games:
            account()
            tap('steam-account:games')
            page.locator('#popup').wait_for(state='hidden')
            games.assert_called_once_with('https://steamcommunity.com/profiles/76561198000000001/games/?tab=all')
            account()
            tap('steam-account:forget')
            tap('steam-account:unlink')
            page.locator('[data-action="steam-account:begin"]').wait_for()
            assert not server.steam_link.identity
            tap('dismiss')
        assert not deck.account_request(server.steam_link, {'action':'games','url':'https://example.org'})['ok']
        assert not deck.account_request(server.steam_link, {'action':'games'})['ok']
        print("OK · OS Steam login target, isolated callback, cancel, account-specific games and unlink")
        tap("deck:status", "main ")
        tap("deck:install")
        provision.assert_not_called()
        tap("deck:confirm:install")
        page.get_by_text("Proton erkannt",exact=False).wait_for()
        provision.assert_called_once_with("install")
        steam = deck.client()
        assert launcher.command("app_steam") == steam + ["-bigpicture"]
        assert launcher.steam_command("steam:12345") == steam + ["-applaunch","12345"]
        with patch.object(launcher,"scan_games",side_effect=AssertionError("unexpected full ROM scan")):
            inventory=page.evaluate("async ()=>(await fetch('./api/steam-library')).json()")
            assert inventory["ok"] and [row["id"] for row in inventory["steamGames"]]==["steam:12345"]
        game = next(app for app in launcher.APPS.values() if app.get("steamId"))
        assert launcher.steam_command("install:"+game["id"]) == steam + ["steam://install/"+game["steamId"]]
        tap("deck:proton")
        launch.assert_not_called()
        tap("deck:confirm:proton")
        page.get_by_text("Bestätige Proton Experimental in Steam",exact=False).wait_for()
        launch.assert_called_once_with(steam + ["steam://install/1493710"])
        tap("deck:open")
        page.locator('#popup').wait_for(state='hidden')
        page.wait_for_timeout(300)
        launch.assert_called_with(steam + ["-bigpicture"])
        # Only the local session can ask the OS for a client handoff. Test
        # both cold start and an active ARM client without launching Steam.
        import steam_game
        import datetime
        server.next_launch=0
        with patch.object(steam_game,"forward",return_value=True) as resume:
            result=page.evaluate("""async ()=>(await fetch('./api/launch',{
                method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({id:'app_steam'})
            })).json()""")
            assert result["ok"] and result["resumed"]
            resume.assert_called_once_with(steam+["-bigpicture"])
            assert launch.call_count==2
        def ask(**data):
            server.next_launch=0
            return page.evaluate("""async payload=>(await fetch('./api/steam-game',{
              method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)
            })).json()""",data)
        launch.reset_mock()
        free=dict(action="install",id="1815780",confirm="yes")
        assert not ask(**dict(free,url="steam://run/123"))["ok"]
        assert not ask(**free)["ok"]
        launch.assert_not_called()
        with patch.object(steam_game.steam_requirements,"read",
                          return_value=dict(free=True,date=datetime.date.today().isoformat())):
            assert ask(**free)["ok"]
            launch.assert_called_once_with(steam+["steam://install/1815780"])
            with patch.object(steam_game,"forward",return_value=True) as forward:
                assert ask(**dict(free,action="store"))["resumed"]
                forward.assert_called_once_with(steam+["steam://store/1815780"])
                assert launch.call_count==1
        # Exercise the generated HTTP routes with the real ARM argument builder.
        # No client is opened and the existing user profile is never consulted.
        import arm_steam, boost, game_sessions
        with patch.object(os, "uname", return_value=SimpleNamespace(machine="aarch64")), \
                patch.dict(os.environ, ZOCKO_SESSION="1", DISPLAY=":0", XDG_SESSION_TYPE="x11"), \
                patch.object(boost, "pi5", return_value=True), \
                patch.object(arm_steam, "status", return_value={"ready":True, "fex":False}), \
                patch.object(arm_steam, "local", side_effect=lambda name, *args: path/name), \
                patch.object(game_sessions, "_arm_steam", None), \
                patch.object(arm_steam, "_send", return_value=False) as send, \
                patch.object(steam_game.steam_requirements, "read",
                             return_value=dict(free=True,date=datetime.date.today().isoformat())):
            steam = deck.client()
            launch.reset_mock()
            launch.return_value.poll.return_value = 0
            server.next_launch = 0
            result = page.evaluate("""async ()=>(await fetch('./api/launch',{
                method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({id:'app_steam'})
            })).json()""")
            assert result["ok"] and not result["resumed"]
            launch.assert_called_once_with(steam+["-gamepadui"])
            send.assert_called_once_with("steam://open/bigpicture")
            for action in ("install", "store"):
                uri = "steam://" + action + "/1815780"
                launch.reset_mock()
                send.return_value = False
                assert ask(**dict(free,action=action))["ok"]
                launch.assert_called_once_with(steam+["-gamepadui",uri])
                send.return_value = True
                send.reset_mock()
                assert ask(**dict(free,action=action))["resumed"]
                send.assert_called_once_with(uri,tv=True)
                assert launch.call_count == 1
        print("OK · Pi 5 Steam client, cold install/store and running-client TV mode handoff")
        print("OK · Steam game installation consent, numeric ID, verified free status and active client")
        assert not errors, errors
        browser.close()
        server.shutdown()
    print("OK · Chromium 1280x800, click-through installation, game detection, install URI, Proton and Big Picture (simulated Steam)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--chromium")
    args = parser.parse_args()
    check_display()
    with tempfile.TemporaryDirectory() as work, patch.dict(os.environ, HOME=work), \
         patch.object(os, "getuid", return_value=1000), patch.object(os, "geteuid", return_value=1000):
        path = Path(work)
        for folder in ("web", "linux"):
            shutil.copytree(REPO/folder, path/folder)
        install.install(path)
        subprocess.run([sys.executable, "-B", str(HERE / "controls.py"), str(path)], check=True)
        sys.path.insert(0, str(path/'linux'))
        import launcher
        import zocko_deck as deck
        with patch.object(deck.pcsetup, "system_tool", return_value=True), \
             patch.object(deck.shutil, "disk_usage", return_value=SimpleNamespace(free=64*1024**3)):
            exercise(path, launcher, deck)
            if args.chromium:
                browser(path, args.chromium, launcher, deck)
