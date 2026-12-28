"""Session lifecycle tests without logging out, launching Chromium or taking over a display."""
import configparser
import os
from pathlib import Path
import runpy
import signal
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, call, patch
from xml.etree import ElementTree

from console import session


class ExternalWindows(unittest.TestCase):
    bin_dir = Path(__file__).resolve().parents[1] / "os/bin"

    def test_os_opener_preserves_navigation_and_argument_boundaries(self):
        with tempfile.TemporaryDirectory(prefix="browser test ") as work:
            browser = Path(work) / "chromium"
            browser.write_text('#!/bin/sh\nprintf "%s\\n" "$@"\n')
            browser.chmod(0o700)

            def open_link(*args):
                return subprocess.run(["/bin/sh", self.bin_dir / "xdg-open", *args],
                                      env={"HOME": work, "PATH": work}, capture_output=True, text=True)

            url = "https://example.org/a?first=1&second=2#link"
            result = open_link(url)
            self.assertEqual(result.returncode, 0)
            flags = result.stdout.splitlines()
            self.assertEqual(flags[-2:], ["--", url])
            self.assertIn("--user-data-dir=" + work + "/.local/share/zocko-browser", flags)
            self.assertIn("--class=ZockoCatalog", flags)
            self.assertIn("--start-maximized", flags)
            self.assertNotIn("--new-window", flags)  # keep one window per profile
            self.assertFalse(any(f.startswith(("--app=", "--kiosk", "--start-fullscreen")) for f in flags))
            for args in [(), (url, "--kiosk"), ("file:///tmp",), ("javascript:void(0)",)]:
                self.assertNotEqual(open_link(*args).returncode, 0)

    @patch.object(subprocess, "run")
    def test_os_bar_checks_class_and_only_activates_launcher(self, run):
        bar = runpy.run_path(str(self.bin_dir / "browser_bar.py"))
        run.return_value.returncode = 0
        for name in ("ZockoStream", "ZockoCatalog", "ZockoBrowser", "ZockoConsole", "Firefox", "ZockoStreamX"):
            run.return_value.stdout = f'WM_CLASS = "chromium", "{name}"\n'.encode()
            self.assertEqual(bar["external_window"](123), name if name in {"ZockoBrowser", "ZockoCatalog", "ZockoStream"} else None)
            self.assertEqual(run.call_args.args[0], ["xprop", "-notype", "-id", "123", "WM_CLASS"])
        run.reset_mock()
        bar["go_home"]()
        activate = call(["xdotool", "search", "--onlyvisible", "--class", "^ZockoConsole$", "windowactivate"], timeout=3)
        self.assertEqual(run.call_args_list, [activate])
        run.reset_mock()
        run.return_value.returncode = 1
        bar["go_home"]()
        self.assertEqual(run.call_args_list, [activate, call(["xdotool", "key", "--clearmodifiers", "super+z"], timeout=3)])
        run.side_effect = subprocess.TimeoutExpired("xprop", 1)
        self.assertFalse(bar["external_window"](123))
        bar["go_home"]()

    def test_browser_controller_routes_page_bar_keyboard_and_game(self):
        dock = runpy.run_path(str(self.bin_dir / "browser_bar.py"))
        for width in (480, 640, 800, 1024, 1280, 1920, 3840):
            items = [key for _,key in dock["toolbar"](width)]
            self.assertEqual(len(items), len(set(items)))
            nav = dock["Navigation"]()
            def route(action):
                return nav.route(action, items)
            self.assertEqual(route('ok'),'click')
            self.assertEqual(route('right'),'Tab')
            self.assertEqual(route('ok'),'Return')
            self.assertEqual(route('prev'),'Shift+Tab')
            self.assertEqual(route('close'),'Alt+Left')
            self.assertEqual(route('delete'),'Ctrl+r')
            self.assertEqual(route('down'),'Page_Down')
            self.assertEqual(route('enter'),'Return')
            self.assertEqual(route('toggle'),'keyboard')
            self.assertIsNone(route('up'))
            self.assertEqual(route('ok'),'Ctrl+r')
            for item in items:
                route('shift')
                for _ in range(len(items)):
                    if items[nav.index] == item:
                        break
                    route('right')
                self.assertEqual(route('ok'),item)
                self.assertIsNone(nav.index)
            route('up')
            route('close')
            self.assertIsNone(nav.index)
            self.assertEqual(route('mode'),'switch')
            nav.game = True
            for act in ('mode','toggle','up','down','right','close','enter','delete','shift','prev','ok'):
                self.assertIsNone(route(act))
            self.assertIsNone(route('hold-start'))
            self.assertEqual(route('hold-pair'),'switch')

    def test_stream_observes_fullscreen_only_on_state_change(self):
        helper = runpy.run_path(str(self.bin_dir / "browser_bar.py"))
        with patch.object(subprocess, "Popen") as spawn, patch.object(os, "set_blocking"), \
                patch.object(os, "read", side_effect=[
                    b"_NET_WM_STATE = _NET_WM_STATE_MAXIMIZED_VERT\n_NET_WM_STATE = _NET_WM_STATE_FUL",
                    b"LSCREEN, _NET_WM_STATE_FOCUSED\n", BlockingIOError(),
                    b"_NET_WM_STATE = _NET_WM_STATE_FULLSCREEN\n",
                    b"_NET_WM_STATE = _NET_WM_STATE_FOCUSED\n", b""]):
            watcher = helper["StreamState"](123)
            self.assertEqual(spawn.call_args.args[0][-3:], ["123", "-spy", "_NET_WM_STATE"])
            self.assertEqual([watcher.changed() for _ in range(6)], [None, True, None, None, False, None])
            watcher.close()
            spawn.return_value.wait.assert_called_once()

    @patch.object(subprocess, "run")
    def test_fullscreen_stream_login_and_return(self, run):
        helper = runpy.run_path(str(self.bin_dir / "browser_bar.py"))
        repository, pads, keys = Mock(), Mock(), Mock()
        gtk = repository.Gtk
        bar, panel, left, right, bottom = [Mock() for _ in range(5)]
        gtk.Window.side_effect = [bar, panel, left, right, bottom]
        bar.get_scale_factor.return_value = 1
        bar.get_preferred_height.return_value.natural_height = 80
        panel.get_visible.return_value = False
        screen = bar.get_screen.return_value
        screen.get_width.return_value, screen.get_height.return_value = 1280, 720
        stream = screen.get_active_window.return_value
        repository.GdkX11.X11Window.get_xid.return_value = 123
        reader = pads.BrowserPads.return_value
        reader.players = {}
        reader.motion.return_value = (0, 0, 0)
        reader.poll.side_effect = [('ok', 'toggle', 'delete', 'up', 'mode', 'hold-start', 'close'),
                                   ('hold-pair','ok','delete'), ('toggle',), ('mode','ok'), ('toggle','hold-start','ok')]
        timers = repository.GLib.timeout_add
        watcher = Mock()
        watcher.changed.side_effect = [True, None, False, True, False, True]
        watcher.fullscreen = True

        def session():
            refresh = timers.call_args.args[1]
            with patch.dict(refresh.__globals__, external_window=lambda xid: "ZockoStream",
                            StreamState=lambda xid: watcher, pulse=Mock()):
                refresh()
                poll = timers.call_args.args[1]
                refresh()
                stream.fullscreen.assert_called_once()
                stream.unfullscreen.assert_not_called()
                for dock in (bar, left, right, bottom):
                    dock.set_visible.assert_called_once_with(False)
                poll()
                keys.send.assert_not_called()
                keys.pointer.assert_not_called()
                panel.show.assert_not_called()
                reader.set_game.assert_called_with(True)
                reader.motion.assert_not_called()
                poll()  # Only the deliberate two-button hold enters web mode.
                reader.set_game.assert_called_with(False)
                keys.pointer.assert_not_called()
                keys.toggle_stream.assert_called_once_with(123)
                bar.set_visible.assert_called_with(True)
                watcher.fullscreen = False
                refresh()
                poll()  # Share / Select can now open the keyboard.
                panel.show.assert_called_once()
                poll()  # R3 to resume the stream.
                self.assertEqual(keys.toggle_stream.call_count, 2)
                bar.set_visible.assert_called_with(False)
                refresh()
                refresh()  # Provider drops fullscreen. Game controls stay isolated.
                bar.set_visible.assert_called_with(False)
                reader.set_game.assert_called_with(True)
                reader.motion.return_value=(42,-30,1)
                poll()
                keys.pointer.assert_not_called()
                keys.send.assert_not_called()
                self.assertEqual(keys.toggle_stream.call_count, 2)
                refresh()
                bar.set_visible.assert_called_with(False)
                stream.unfullscreen.assert_not_called()
                gtk.main_quit.assert_not_called()

        gtk.main.side_effect = session
        with patch.dict(sys.modules, {"gi": Mock(), "gi.repository": repository, "web_keyboard": Mock(listen=lambda: None),
                                      "browser_pad": pads, "browser_input": keys}), patch.object(sys, 'path', sys.path[:]):
            sys.modules["web_keyboard"].requested.return_value = False
            helper["main"]()
        watcher.close.assert_called_once()

    def test_web_tools_grid_focus_and_confirmation(self):
        dock = runpy.run_path(str(self.bin_dir / 'browser_bar.py'))
        for width in (480, 640, 800, 1280, 1920, 3840):
            items = [key for _,key in dock['toolbar'](width)]
            nav = dock['Navigation']()
            def press(what):
                return nav.route(what, items)
            self.assertIn('tools', items)
            nav.virtual = True
            press('shift')
            while items[nav.index] != 'tools':
                press('right')
            self.assertEqual(press('ok'), 'tools')
            tools = dock['Tools']
            self.assertEqual(len(tools.items), 16)
            for i, (_, key) in enumerate(tools.items):
                nav.tools = tools()
                for _ in range(i // 4):
                    press('down')
                for _ in range(i % 4):
                    press('right')
                if key == 'Ctrl+w':
                    self.assertIsNone(press('ok'))
                    self.assertTrue(nav.tools.confirm)
                self.assertEqual(press('ok'), key)
                self.assertIsNone(nav.tools)
            nav.tools = tools()
            press('left')
            self.assertIsNone(press('ok'))
            self.assertTrue(nav.tools.confirm)
            press('up')
            self.assertFalse(nav.tools.confirm)
            self.assertEqual(press('close'), 'dismiss')
            self.assertIsNone(nav.tools)

    def test_onscreen_keyboard(self):
        helper = runpy.run_path(str(self.bin_dir / "browser_bar.py"))
        kb = helper['Keyboard']()
        self.assertEqual(kb.action('ok'), 'q')
        kb.action('shift')
        self.assertEqual(kb.action('ok'), 'Q')
        self.assertEqual(kb.action('ok'), 'q')
        kb.action('up')
        kb.action('left')
        self.assertEqual(kb.action('ok'), '.')
        kb.action('left')
        self.assertEqual(kb.action('ok'), '@')
        for action, expected in [('next','Tab'), ('prev','Shift+Tab'), ('enter','Return'),
                                 ('close','close'), ('delete','BackSpace')]:
            self.assertEqual(kb.action(action), expected)
        kb.row, kb.column = 4, 1
        self.assertIsNone(kb.action('ok'))
        self.assertTrue(kb.symbols)
        for _ in range(13):
            for _ in range(17):
                kb.action('right')
                self.assertTrue(kb.label(kb.row, kb.column))
            kb.action('down')
        self.assertEqual(set(vars(kb)), {'row','column','upper','symbols'})
        self.assertTrue(set(chr(i) for i in range(33,127)) <=
                        set(''.join(helper['ROWS'][:4] + helper['SYMBOLS'][:4]) + 'ABCDEFGHIJKLMNOPQRSTUVWXYZ'))

    @patch.object(subprocess, "run")
    def test_os_bar_reserves_space_only_while_browsing(self, run):
        helper = runpy.run_path(str(self.bin_dir / "browser_bar.py"))
        for width, height in [(640,480), (1280,720), (1920,1080), (3840,2160)]:
            x,y = helper['safe_area'](width, height)
            self.assertGreaterEqual(x,width*.05)
            self.assertGreaterEqual(y,height*.05)
        repository = Mock()
        gtk = repository.Gtk
        bar, panel = Mock(), Mock()
        gtk.Window.side_effect = [bar, panel, Mock(), Mock(), Mock()]
        bar.get_scale_factor.return_value = 1
        bar.get_preferred_height.return_value.natural_height = 80
        panel.get_preferred_height.return_value.natural_height = 198
        screen = bar.get_screen.return_value
        screen.get_width.return_value = 800
        screen.get_height.return_value = 600
        web, shell, other = Mock(), Mock(), Mock()
        web.get_root_origin.side_effect = [(44, 80), (0, 0), (44, 80)]
        other.get_root_origin.return_value = (44, 80)
        shell.get_root_origin.return_value = (0, 0)
        screen.get_active_window.return_value = web
        panel.get_visible.return_value = False
        repository.GdkX11.X11Window.get_xid.side_effect = lambda value: {web: 123, shell: 456, other: 789}.get(value, 42)
        pads, keyinput = Mock(), Mock()
        reader = pads.BrowserPads.return_value
        reader.players = {}
        reader.poll.side_effect = [('toggle',), ('ok',), ('next',), ('ok',), ('next',), ()]
        reader.motion.return_value = (0, 0, 0)
        timers = repository.GLib.timeout_add
        timers.side_effect = [19, 20, 21]
        heartbeat, clock, status = Mock(), Mock(), Mock()
        clock.monotonic.return_value = 10
        with patch.dict(sys.modules, {"gi": Mock(), "gi.repository": repository,
                                      "browser_pad": pads, "browser_input": keyinput}), patch.object(sys, 'path', sys.path[:]):
            def session():
                self.assertEqual([x.args[0] for x in timers.call_args_list], [180])
                refresh = timers.call_args.args[1]
                with patch.dict(refresh.__globals__, external_window=lambda xid: xid in (123, 789),
                                pulse=status, time=clock):
                    self.assertEqual(run.call_args.args[0][-2:], ["_NET_WM_STRUT", "44, 44, 80, 33"])
                    refresh()
                    self.assertEqual(timers.call_args.args[0], 30)
                    poll = timers.call_args.args[1]
                    poll()
                    panel.show.assert_called_once()
                    panel.get_visible.return_value = True
                    refresh()
                    poll()
                    poll()
                    screen.get_active_window.return_value = shell
                    poll()  # Switched windows before refresh, must refuse delivery.
                    refresh()
                    repository.GLib.source_remove.assert_called_once_with(20)
                    # No fast timer or event reads while gaming. The normal
                    # focus timer keeps both the watchdog and hotplug count live.
                    reader.players = {"pad": Mock()}
                    for i in range(1, 38):
                        clock.monotonic.return_value = 10 + i * .18
                        refresh()
                    self.assertEqual(reader.poll.call_count, 4)
                    self.assertEqual(reader.scan.call_count, 2)
                    self.assertEqual(heartbeat.call_count, 3)
                    self.assertEqual([x.args[0] for x in status.call_args_list], [0, 1, 1])
                    panel.hide.assert_called()
                    panel.get_visible.return_value = False
                    screen.get_active_window.return_value = web
                    refresh()
                    poll = timers.call_args.args[1]
                    poll()
                    screen.get_active_window.return_value = other
                    refresh()
                    poll()
                    self.assertEqual(reader.refocus.call_count, 3)
                    self.assertEqual([x.args[0] for x in timers.call_args_list], [180, 30, 30])
                    self.assertEqual(keyinput.send.call_args_list, [call(123, 'q'), call(123, 'Tab'), call(123, 'Tab')])
                    keyinput.pointer.assert_not_called()
                    gtk.main_quit.assert_not_called()
                    reader.poll.side_effect = TypeError('unexpected helper error')
                    self.assertFalse(poll())
                    gtk.main_quit.assert_called_once()
                    screen.get_active_window.return_value = None
                    refresh()
                    self.assertEqual(repository.GLib.source_remove.call_args_list, [call(20), call(21)])
            gtk.main.side_effect = session
            helper["main"](heartbeat=heartbeat)
        self.assertEqual(bar.set_visible.call_args_list, [call(True), call(False), call(True), call(True), call(False)])
        web.unfullscreen.assert_called_once_with()
        shell.unfullscreen.assert_not_called()
        pads.BrowserPads.return_value.close.assert_called_once()


class ConsoleTests(unittest.TestCase):
    def setUp(self):
        def replace(target, name, **options):
            replacement = patch.object(target, name, **options)
            self.addCleanup(replacement.stop)
            return replacement.start()

        self.uid = replace(os, "getuid", return_value=1000)
        self.euid = replace(os, "geteuid", return_value=1000)
        self.execv = replace(os, "execv", side_effect=SystemExit)
        self.spawn = replace(subprocess, "Popen")
        self.signal = replace(signal, "signal")
        self.env = {"DISPLAY": ":555", "XDG_SESSION_TYPE": "x11", "DBUS_SESSION_BUS_ADDRESS": "unix:path=/dummy"}

    def test_rejects_root_nested_and_wayland(self):
        for uid, euid, change in [(0, 1000, {}), (1000, 0, {}), (1000, 1000, {"DISPLAY": ""}),
                                  (1000, 1000, {"ZOCKO_SESSION": "1"}),
                                  (1000, 1000, {"WAYLAND_DISPLAY": "wayland-0"}),
                                  (1000, 1000, {"XDG_SESSION_TYPE": "wayland"})]:
            self.uid.return_value, self.euid.return_value = uid, euid
            with patch.dict(os.environ, {**self.env, **change}, clear=True), self.assertRaises(SystemExit):
                session.main()
        self.spawn.assert_not_called()
        self.execv.assert_not_called()

    def test_dbus_fallback_and_session_environment(self):
        with patch.dict(os.environ, {"DISPLAY": ":554"}, clear=True), patch.object(os, "access", return_value=True), \
                patch.object(os.path, "isfile", return_value=True), patch.object(session, "run_session") as run:
            with self.assertRaises(SystemExit):
                session.main()
            self.execv.assert_called_once_with(session.DBUS, [session.DBUS, "--", session.SESSION])
            run.assert_not_called()
            os.environ["DBUS_SESSION_BUS_ADDRESS"] = self.env["DBUS_SESSION_BUS_ADDRESS"]
            session.main()
            env = run.call_args.args[0]
            self.assertEqual(env["XDG_CURRENT_DESKTOP"], "ZOCKO")
            self.assertEqual(env["ZOCKO_SESSION"], "1")
            self.assertEqual(env["DISPLAY"], ":554")
            self.assertNotIn("ZOCKO_SESSION", os.environ)
            self.assertEqual({call.args[0] for call in self.signal.call_args_list},
                             {signal.SIGHUP, signal.SIGTERM, signal.SIGINT})

    def test_start_once_and_clean_up_own_helpers(self):
        wm, agent, launcher = Mock(), Mock(), Mock()
        wm.poll.return_value = agent.poll.return_value = None
        launcher.poll.return_value = 0

        def start(argv, env):
            self.assertEqual(env, self.env)
            if argv[0] == session.OPENBOX:
                self.assertNotIn("--replace", argv)
                self.assertIn(session.CONFIG, argv)
                touch, path = argv[argv.index("--startup") + 1].split()
                self.assertEqual(touch, "/usr/bin/touch")
                self.assertTrue(path.startswith("/tmp/zocko-session-"))
                Path(path).touch()
                return wm
            return {session.POLKIT: agent, session.LAUNCHER: launcher}[argv[0]]

        self.spawn.side_effect = start
        stop = Mock()
        stop.wait.return_value = stop.is_set.return_value = False
        with patch.object(os, "access", return_value=True):
            self.assertEqual(session.run_session(self.env, stop), 0)
        self.assertEqual([call.args[0][0] for call in self.spawn.call_args_list],
                         [session.OPENBOX, session.POLKIT, session.LAUNCHER])
        for child in (wm, agent):
            child.terminate.assert_called_once()
            child.wait.assert_called_once()
            child.kill.assert_not_called()
        launcher.terminate.assert_not_called()

    def test_no_desktop_takeover_on_window_manager_failure(self):
        manager = self.spawn.return_value
        manager.poll.return_value = 1
        stop = Mock()
        stop.wait.return_value = False
        with self.assertRaisesRegex(SystemExit, "Openbox"):
            session.run_session(self.env, stop)
        self.assertEqual(self.spawn.call_count, 1)
        manager.terminate.assert_not_called()
        manager.kill.assert_not_called()

    def test_login_menu_and_shortcuts(self):
        root = Path(__file__).parent / "console"
        path = root / "zocko.desktop"
        desktop = configparser.ConfigParser()
        desktop.read(path)
        fields = desktop["Desktop Entry"]
        self.assertEqual(fields["Name"], "ZOCKO")
        self.assertEqual(fields["Exec"], session.SESSION)
        self.assertEqual(fields["TryExec"], session.OPENBOX)
        doc = ElementTree.parse(root / "openbox.xml")
        keys = {el.get("key"): el for el in doc.findall(".//{*}keybind")}
        self.assertEqual(set(keys), {"W-z", "A-Tab", "A-S-Tab", "A-F4"})
        self.assertEqual(keys["W-z"].findtext(".//{*}class"), "ZockoConsole")
        self.assertIn("Raise", [el.get("name") for el in keys["W-z"].iter()])
        self.assertNotIn("Execute", [el.get("name") for el in doc.iter()])
