"""Session lifecycle tests without logging out, launching Chromium or taking over a display."""
import configparser
import os
from pathlib import Path
import runpy
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import Mock, call, patch
from xml.etree import ElementTree

from console import session


class ExternalWindows(unittest.TestCase):
    bin_dir = Path(__file__).resolve().parents[1] / "os/bin"

    def fake_input(self, pads, repository):
        # Exercise the actual GLib scheduling code around the fake evdev reader.
        # The OS stages shared input modules next to the kiosk helpers.
        with patch.object(sys, "path", [str(self.bin_dir), str(self.bin_dir.parent / "menu"), *sys.path]):
            from browser_pad import InputWatch
        pads.InputWatch = InputWatch
        reader = pads.BrowserPads.return_value
        reader.pads = {}
        reader.game = False
        reader.set_game.side_effect = lambda value: setattr(reader, "game", value)
        repository.GLib.IOCondition = type("IO", (), dict(IN=1, ERR=8, HUP=16, NVAL=32))
        return reader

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
            self.assertIn("--kiosk", flags)
            self.assertIn("--start-fullscreen", flags)
            self.assertIn("--force-device-scale-factor=1", flags)
            self.assertNotIn("--start-maximized", flags)
            self.assertNotIn("--new-window", flags)  # keep one window per profile
            self.assertFalse(any(f.startswith("--app=") for f in flags))
            for args in [(), (url, "--kiosk"), ("file:///tmp",), ("javascript:void(0)",)]:
                self.assertNotEqual(open_link(*args).returncode, 0)

    @patch.object(subprocess, "run")
    def test_os_bar_checks_class_and_only_activates_launcher(self, run):
        bar = runpy.run_path(str(self.bin_dir / "browser_bar.py"))
        run.return_value.returncode = 0
        for name in ("ZockoStream", "ZockoCatalog", "ZockoBrowser", "ZockoConsole", "Firefox", "ZockoStreamX"):
            run.return_value.stdout = f'WM_CLASS = "chromium", "{name}"\n'.encode()
            self.assertEqual(bar["external_window"](123), name if name in {"ZockoBrowser", "ZockoCatalog", "ZockoStream"} else None)
            self.assertEqual(run.call_args.args[0], ["xprop", "-notype", "-id", "123", "WM_CLASS", "WM_WINDOW_ROLE",
                                                     "WM_TRANSIENT_FOR", "_NET_WM_WINDOW_TYPE"])
        for field in ('WM_TRANSIENT_FOR: window id # 0x1234',
                      '_NET_WM_WINDOW_TYPE = _NET_WM_WINDOW_TYPE_DIALOG'):
            run.return_value.stdout = ('WM_CLASS = "app", "ZockoStream"\n' + field).encode()
            self.assertEqual(bar["external_window"](123), "StreamPopup")
        with patch.object(sys, "path", [str(self.bin_dir), *sys.path]):
            import pad
            sessions = Mock()
            with patch.dict(sys.modules, {"game_sessions": sessions}), \
                    patch.object(pad, "activate_console", side_effect=[6288, None, 93]):
                run.reset_mock()
                bar["go_home"]()
                bar["go_home"]()
                sessions.remember.assert_called_once_with(6288)
                sessions.remember.side_effect = subprocess.TimeoutExpired("xprop", 1)
                bar["go_home"]()
                self.assertEqual(sessions.remember.call_args_list, [call(6288), call(93)])
                run.assert_not_called()
        run.side_effect = subprocess.TimeoutExpired("xprop", 1)
        self.assertFalse(bar["external_window"](123))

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
            self.assertEqual(route('ok'),'home')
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
            self.assertEqual(spawn.call_args.args[0][-4:], ["123", "-spy", "_NET_WM_STATE", "_NET_WM_PID"])
            self.assertEqual([watcher.changed() for _ in range(6)], [None, True, None, None, False, None])
            watcher.close()
            spawn.return_value.wait.assert_called_once()

    @patch.object(subprocess, "run")
    def test_fullscreen_stream_login_and_return(self, run):
        helper = runpy.run_path(str(self.bin_dir / "browser_bar.py"))
        requests, writer = os.pipe()  # main closes the input after the session.
        self.addCleanup(os.close, writer)
        repository, pads, keys = Mock(), Mock(), Mock()
        gtk = repository.Gtk
        bar, panel = Mock(), Mock()
        gtk.Window.side_effect = [bar, panel]
        bar.get_scale_factor.return_value = 1
        bar.get_preferred_height.return_value.natural_height = 80
        panel.get_visible.return_value = False
        panel.get_preferred_height.return_value.natural_height = 200
        screen = bar.get_screen.return_value
        screen.get_width.return_value, screen.get_height.return_value = 1280, 720
        stream = screen.get_active_window.return_value
        repository.GdkX11.X11Window.get_xid.return_value = 123
        reader = self.fake_input(pads, repository)
        reader.players = {}
        reader.motion.return_value = (0, 0, 0)
        reader.poll.side_effect = [('ok', 'toggle', 'delete', 'up', 'mode', 'hold-start', 'close'),
                                   ('hold-pair','ok','delete'), ('toggle',), ('mode','ok'), ('close',),
                                   ('mode','ok'), ('toggle','hold-start','ok')]
        timers = repository.GLib.timeout_add
        watcher = Mock()
        watcher.changed.side_effect = [True, None, False, True, False, True, None]
        mouse = bar.get_display.return_value.get_default_seat.return_value.get_pointer.return_value
        mouse.get_position.return_value = (screen, 400, 300)
        bar.get_allocated_height.return_value = 80

        def session():
            refresh = timers.call_args.args[1]
            with patch.dict(refresh.__globals__, external_window=lambda xid, pairing, *, allow_bubble: "ZockoStream",
                            StreamState=lambda xid: watcher, pulse=Mock()):
                refresh()
                poll = timers.call_args.args[1]
                self.assertEqual(timers.call_args.args[0], 500)
                refresh()
                stream.fullscreen.assert_called_once()
                stream.unfullscreen.assert_not_called()
                self.assertEqual(gtk.Window.call_count, 2)
                bar.set_visible.assert_called_with(False)
                sys.modules["web_keyboard"].requested.return_value = "menu"
                poll()
                keys.send.assert_not_called()
                keys.pointer.assert_not_called()
                panel.show.assert_not_called()
                reader.set_game.assert_called_with(True)
                reader.motion.assert_not_called()
                poll()  # Only the deliberate two-button hold enters web mode.
                reader.set_game.assert_called_with(False)
                self.assertEqual(timers.call_args.args[0], 30)
                keys.pointer.assert_not_called()
                sys.modules["web_keyboard"].requested.return_value = None
                bar.set_visible.assert_called_with(True)
                refresh()
                panel.show.side_effect = lambda: setattr(panel.get_visible, 'return_value', True)
                panel.hide.side_effect = lambda: setattr(panel.get_visible, 'return_value', False)
                poll()  # Share / Select can now open the keyboard.
                panel.show.assert_called_once()
                reader.set_keyboard.assert_called_with(True)
                panel.move.assert_called_with(0, 520)
                poll()  # Stick click must not send a key or return to the game.
                self.assertTrue(panel.get_visible())
                panel.move.assert_called_with(0, 0)
                reader.set_game.assert_called_with(False)
                keys.send.assert_not_called()
                poll()  # B closes without submitting, then R3 restores the stream.
                reader.set_keyboard.assert_called_with(False)
                self.assertFalse(panel.get_visible())
                poll()
                bar.set_visible.assert_called_with(False)
                refresh()
                refresh()  # Provider drops fullscreen. Game controls stay isolated.
                bar.set_visible.assert_called_with(False)
                reader.set_game.assert_called_with(True)
                reader.motion.return_value=(42,-30,1)
                poll()
                keys.pointer.assert_not_called()
                keys.send.assert_not_called()
                refresh()
                bar.set_visible.assert_called_with(False)
                self.assertEqual(stream.fullscreen.call_count, 3)
                # Login field click with queued game actions. Only subsequent
                # controller events may type. Leaving the field restores the lock.
                reader.poll.side_effect = [('ok','enter'), (), ('ok',), ('ok',), ('toggle','ok'), ()]
                bridge = sys.modules['web_keyboard']
                bridge.requested.return_value = 'keyboard'
                poll()
                bridge.requested.assert_called_with(requests, unittest.mock.ANY, target=123,
                                                    on_login=unittest.mock.ANY, on_dialog=unittest.mock.ANY, defer_mode=None)
                panel.show.assert_called_with()
                self.assertTrue(panel.get_visible())
                reader.set_game.assert_called_with(False)
                keys.send.assert_not_called()
                poll()
                self.assertEqual(panel.show.call_count, 2)
                bridge.requested.return_value = None
                poll()
                keys.send.assert_called_once_with(123, 'q')
                bridge.requested.return_value = 'hide'
                poll()
                self.assertFalse(panel.get_visible())
                reader.set_game.assert_called_with(True)
                bridge.requested.return_value = None
                poll()
                keys.pointer.assert_not_called()
                keys.send.assert_called_once_with(123, 'q')
                bridge.requested.return_value = 'keyboard'
                os.write(writer, b'k')  # Incoming field request with no pad event.
                poll()
                self.assertTrue(panel.get_visible())
                # No remaining client, but _NET_ACTIVE_WINDOW is still set.
                screen.get_window_stack.return_value = []
                refresh()
                self.assertFalse(panel.get_visible())
                screen.get_window_stack.return_value = [stream]
                refresh()
                reader.set_game.assert_called_with(True)
                # Remote pairing starts in Web mode. First live frames and
                # the automatic keyboard hide may arrive in the same tick.
                reader.poll.side_effect = [('ok',), ('ok',), ('next','ok')]
                bridge.requested.return_value = 'remote-setup'
                poll()
                reader.set_game.assert_called_with(False)
                bridge.requested.return_value = 'keyboard'
                poll()
                self.assertTrue(panel.get_visible())
                def hide_with_playback(fd, since, *, target, defer_mode, on_login, on_dialog):
                    self.assertEqual((fd, target), (requests, 123))
                    self.assertTrue(defer_mode(target, "playing", time.monotonic()))
                    return "hide"
                bridge.requested.side_effect = hide_with_playback
                poll()
                bridge.requested.side_effect = None
                self.assertFalse(panel.get_visible())
                reader.set_game.assert_called_with(True)
                keys.send.assert_called_once_with(123, 'q')
                keys.pointer.assert_not_called()
                # Login inside the main window. The first ready notification
                # must discard the queued click, Tab and held scroll together.
                reader.poll.side_effect = [('hold-pair',), ('ok','next'), ()]
                bridge.requested.return_value = None
                poll()
                reader.set_game.assert_called_with(False)
                bridge.requested.return_value = 'playing'
                poll()
                reader.set_game.assert_called_with(True)
                self.assertEqual(timers.call_args.args[0], 500)
                bridge.requested.return_value = None
                poll()
                keys.send.assert_called_once_with(123, 'q')
                keys.pointer.assert_not_called()
                # The next sign-in can start on a button-only chooser in
                # the same window. Never activate it with the previous click.
                def login(fd, since, *, target, defer_mode, on_login, on_dialog):
                    self.assertEqual((fd, target), (requests, 123))
                    on_login()
                    return "login"
                reader.poll.side_effect = [('ok','next'), ('ok',), ('next',), ('ok',), ('ok',)]
                bridge.requested.side_effect = login
                refocus = reader.refocus.call_count
                poll()
                reader.set_game.assert_called_with(False)
                reader.set_pointer.assert_called_with(True)
                self.assertFalse(panel.get_visible())
                poll()  # A second redirect while web controls are already active.
                self.assertEqual(reader.refocus.call_count, refocus + 2)
                keys.send.assert_called_once_with(123, 'q')
                keys.pointer.assert_not_called()
                reader.motion.return_value = (0,0,0)
                bridge.requested.side_effect = None
                poll()
                poll()
                self.assertEqual(keys.send.call_args_list[-2:], [call(123, 'Tab'), call(123, 'Return')])
                bridge.requested.return_value = 'playing'
                poll()
                reader.set_game.assert_called_with(True)
                keys.pointer.assert_not_called()
                # Google suggests a passkey in the email field. Opening and
                # finishing the keyboard must both eat the entire input batch.
                def mail(fd, since, *, target, defer_mode, on_login, on_dialog):
                    on_login()
                    return 'google-mail'
                reader.poll.side_effect = [('ok','enter'), ('ok',), ('enter','ok','next'), ('ok',)]
                keys.send.reset_mock()
                bridge.requested.side_effect = mail
                poll()
                self.assertTrue(panel.get_visible())
                keys.send.assert_not_called()
                bridge.requested.side_effect = None
                bridge.requested.return_value = None
                poll()
                poll()
                self.assertFalse(panel.get_visible())
                reader.set_game.assert_called_with(False)
                reader.set_pointer.assert_called_with(True)
                self.assertEqual(keys.send.call_args_list, [call(123, 'q'), call(123, 'Escape')])
                keys.pointer.assert_not_called()
                poll()
                keys.pointer.assert_called_once_with(123, click=True)
                stream.unfullscreen.assert_not_called()
                gtk.main_quit.assert_not_called()

        gtk.main.side_effect = session
        with patch.dict(sys.modules, {"gi": Mock(), "gi.repository": repository, "web_keyboard": Mock(listen=lambda: requests),
                                      "browser_pad": pads, "browser_input": keys}), patch.object(sys, 'path', sys.path[:]):
            sys.modules["web_keyboard"].requested.return_value = False
            helper["main"]()
        self.assertEqual(watcher.close.call_count, 2)  # Lost window and final shutdown.

    def test_steam_uses_explicit_shortcuts_and_never_targets_games(self):
        helper = runpy.run_path(str(self.bin_dir / "browser_bar.py"))
        repository, pads, keys = Mock(), Mock(), Mock()
        gtk = repository.Gtk
        bar, panel = Mock(), Mock()
        gtk.Window.side_effect = [bar, panel]
        bar.get_scale_factor.return_value = 1
        panel.get_visible.return_value = False
        panel.show.side_effect = lambda: setattr(panel.get_visible, "return_value", True)
        panel.hide.side_effect = lambda: setattr(panel.get_visible, "return_value", False)
        panel.get_preferred_height.return_value.natural_height = 300
        screen = bar.get_screen.return_value
        screen.get_width.return_value, screen.get_height.return_value = 1280,720
        get_xid = repository.GdkX11.X11Window.get_xid
        get_xid.return_value = 123
        reader = self.fake_input(pads, repository)
        reader.players = {}
        reader.motion.return_value = (0,0,0)
        bridge = Mock(listen=lambda: None)
        bridge.requested.return_value = "keyboard"
        def window(xid, pairing, *, allow_bubble):
            if xid in (123,124):
                pairing.steam = (b"steamwebhelper", b"steam")
                return "SteamClient"
            return "Game" if xid == 125 else None
        def session():
            timers = repository.GLib.timeout_add
            refresh = timers.call_args.args[1]
            with patch.dict(refresh.__globals__, external_window=window, StreamState=Mock(),
                            game_pulse=Mock(), pulse=Mock()):
                refresh()
                poll = timers.call_args.args[1]
                def press(*actions):
                    reader.poll.return_value = actions
                    poll()
                reader.set_game.assert_called_with(True)
                press("ok","enter","next","toggle","mode")
                keys.steam_target.assert_not_called()
                keys.send.assert_not_called()
                keys.pointer.assert_not_called()
                panel.show.assert_not_called()
                keys.steam_target.return_value = None  # Big Picture / ambiguous owner
                press("hold-pair")
                press("hold-keyboard")
                reader.set_game.assert_called_with(True)
                panel.show.assert_not_called()
                proof = object()
                keys.steam_target.return_value = proof
                press("hold-pair","ok")
                keys.steam_target.assert_called_with(123,b"steamwebhelper",b"steam")
                keys.bind_pairing.assert_called_with(proof)
                reader.set_game.assert_called_with(False)
                keys.pointer.assert_not_called()
                press("ok")
                keys.pointer.assert_called_once_with(123,click=True)
                press("toggle")
                self.assertTrue(panel.get_visible())
                press("next")
                press("close")
                press("ok")
                self.assertEqual(keys.send.call_args_list,[call(123,"Tab"),call(123,"Return")])
                press("hold-pair")
                reader.set_game.assert_called_with(True)
                keys.bind_pairing.assert_called_with(None)
                press("hold-pair")
                reader.set_game.assert_called_with(False)
                press("hold-start", "ok")
                reader.set_game.assert_called_with(True)
                keys.bind_pairing.assert_called_with(None)
                press("hold-keyboard")
                self.assertTrue(panel.get_visible())
                press("close")
                self.assertFalse(panel.get_visible())
                reader.set_game.assert_called_with(True)
                keys.bind_pairing.assert_called_with(None)
                press("ok")
                self.assertEqual(keys.pointer.call_count,1)
                self.assertEqual(keys.send.call_count,2)
                press("hold-keyboard")
                self.assertTrue(panel.get_visible())
                keys.steam_target.return_value = None  # Same XID, now fullscreen
                refresh()
                self.assertFalse(panel.get_visible())
                reader.set_game.assert_called_with(True)
                keys.bind_pairing.assert_called_with(None)
                for xid in (124,125,126):  # Fresh Steam dialog, Steam game, launcher.
                    get_xid.return_value = xid
                    refresh()
                    press("ok","toggle")
                    if xid != 124:
                        press("hold-keyboard")
                    self.assertFalse(panel.get_visible())
                self.assertEqual(keys.send.call_count,2)
                self.assertEqual(keys.pointer.call_count,1)
                screen.get_active_window.return_value.fullscreen.assert_not_called()
                gtk.main_quit.assert_not_called()
        gtk.main.side_effect = session
        with patch.dict(sys.modules, {"gi":Mock(), "gi.repository":repository, "web_keyboard":bridge,
                                      "browser_pad":pads, "browser_input":keys}), patch.object(sys,"path",sys.path[:]):
            helper["main"]()

    def test_controller_setup_switches_between_pairing_and_game(self):
        helper = runpy.run_path(str(self.bin_dir / "browser_bar.py"))
        repository, pads, keys = Mock(), Mock(), Mock()
        gtk = repository.Gtk
        bar, panel = Mock(), Mock()
        gtk.Window.side_effect = [bar, panel]
        bar.get_scale_factor.return_value = 1
        panel.get_visible.return_value = False
        panel.show.side_effect = lambda: setattr(panel.get_visible, "return_value", True)
        panel.hide.side_effect = lambda: setattr(panel.get_visible, "return_value", False)
        panel.get_preferred_height.return_value.natural_height = 800
        screen = bar.get_screen.return_value
        screen.get_width.return_value, screen.get_height.return_value = 3840, 2160
        client = screen.get_active_window.return_value
        get_xid = repository.GdkX11.X11Window.get_xid
        get_xid.return_value = 123
        reader = self.fake_input(pads, repository)
        reader.players = {}
        reader.motion.return_value = (0, 0, 0)
        reader.poll.side_effect = [("shift",), ("toggle", "ok"), ("ok",), ("next",),
                                   ("close",), ("ok",), ("ok", "shift", "enter")]
        bridge = Mock(listen=lambda: None)
        bridge.requested.return_value = "playing"
        def window(xid, pairing, *, allow_bubble):
            if xid in (123, 124):
                pairing.target = xid, b"Chiaki", 71
                return "PairSetup"
            return "Game"

        def session():
            timers = repository.GLib.timeout_add
            refresh = timers.call_args.args[1]
            with patch.dict(refresh.__globals__, external_window=window, StreamState=Mock(),
                            game_pulse=Mock(), pulse=Mock()):
                refresh()
                reader.set_game.assert_called_with(False)
                keys.bind_pairing.assert_called_with((123, b"Chiaki", 71))
                poll = timers.call_args.args[1]
                poll()
                self.assertEqual(keys.pointer.call_args_list, [unittest.mock.call(123, click=True)] * 2)
                get_xid.return_value = 124
                refresh()
                keys.bind_pairing.assert_called_with((124, b"Chiaki", 71))
                poll()
                panel.show.assert_called_once()
                keys.send.assert_not_called()
                poll()
                keys.send.assert_called_once_with(124, "q")
                poll()
                keys.send.assert_called_with(124, "Tab")
                poll()
                self.assertFalse(panel.get_visible())
                poll()
                keys.send.assert_called_with(124, "Return")
                get_xid.return_value = 125
                refresh()
                keys.bind_pairing.assert_called_with(None)
                poll()
                self.assertEqual(keys.send.call_count, 3)
                self.assertEqual(keys.pointer.call_count, 2)
                client.fullscreen.assert_not_called()
                gtk.main_quit.assert_not_called()
        gtk.main.side_effect = session
        with patch.dict(sys.modules, {"gi": Mock(), "gi.repository": repository, "web_keyboard": bridge,
                                      "browser_pad": pads, "browser_input": keys}), patch.object(sys, 'path', sys.path[:]):
            helper["main"]()

    def test_web_tools_only_offer_single_page_commands(self):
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
            actions = set(items) | {key for _,key in tools.items}
            self.assertEqual(actions, {'home', 'Alt+Left', 'Alt+Right', 'Ctrl+r', 'Ctrl+plus',
                                       'Ctrl+minus', 'Ctrl+0', 'address', 'downloads', 'virtual',
                                       'dismiss', 'tools', 'keyboard', 'switch'})
            for i, (_, key) in enumerate(tools.items):
                nav.tools = tools()
                for _ in range(i // 4):
                    press('down')
                for _ in range(i % 4):
                    press('right')
                self.assertEqual(press('ok'), key)
                self.assertIsNone(nav.tools)
            nav.tools = tools()
            press('left')
            press('up')
            self.assertEqual(nav.tools.cursor, len(tools.items) - 1)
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
        self.assertEqual(set(vars(kb)), {'row','column','upper','symbols','caps','top'})
        self.assertTrue(set(chr(i) for i in range(33,127)) <=
                        set(''.join(helper['ROWS'][:4] + helper['SYMBOLS'][:4]) + 'ABCDEFGHIJKLMNOPQRSTUVWXYZ'))

    def test_overlay_dwell_timeout_and_resolution(self):
        helper = runpy.run_path(str(self.bin_dir / "browser_bar.py"))
        overlay = helper["Overlay"]()
        overlay.update(1, (100, 0), 90)
        overlay.update(2, (100, 0), 90)
        self.assertFalse(overlay.until)  # Stationary on focus.
        overlay.update(3, (200, 30), 90)
        overlay.update(4, (200, 1), 90)
        overlay.update(4.1, (200, 1), 90)
        self.assertFalse(overlay.until)
        overlay.update(4.3, (200, 1), 90)
        self.assertTrue(overlay.until)
        overlay.update(10, (210, 1), 90)
        overlay.update(13, (210, 1), 90)
        self.assertTrue(overlay.until)  # Activity inside the menu.
        overlay.update(19, (210, 1), 90)
        overlay.update(20, (210, 1), 90)
        self.assertFalse(overlay.until)
        for width, height in ((1280,720), (1920,1080), (3840,2160)):
            font, size, key_size, gap = helper["dimensions"](width, height)
            self.assertGreaterEqual(font, height * .028)
            self.assertGreaterEqual(size, height * .06)
            self.assertLess((key_size + 2) * 5 + gap * 7 + font * 1.2, height * .40)

    @patch.object(subprocess, "run")
    def test_web_overlay_never_resizes_page_or_steals_focus(self, run):
        helper = runpy.run_path(str(self.bin_dir / "browser_bar.py"))
        repository = Mock()
        gtk = repository.Gtk
        bar, panel = Mock(), Mock()
        gtk.Window.side_effect = [bar, panel]
        bar.get_scale_factor.return_value = 1
        panel.get_preferred_height.return_value.natural_height = 200
        screen = bar.get_screen.return_value
        screen.get_width.return_value = 800
        screen.get_height.return_value = 600
        web, shell, other = Mock(), Mock(), Mock()
        screen.get_active_window.return_value = web
        panel.get_visible.return_value = False
        repository.GdkX11.X11Window.get_xid.side_effect = lambda value: {web: 123, shell: 456, other: 789}.get(value, 42)
        pads, keyinput = Mock(), Mock()
        reader = self.fake_input(pads, repository)
        reader.players = {}
        reader.poll.side_effect = [('toggle',), ('ok',), ('next',), ('ok',), ('next',), (),
                                   (), ('close',), ('up',), (), ('up',)]
        mouse = bar.get_display.return_value.get_default_seat.return_value.get_pointer.return_value
        mouse.get_position.return_value = (screen, 200, 300)
        bar.get_allocated_height.return_value = 80
        bridge = Mock(listen=lambda: None)
        bridge.requested.return_value = None
        actions = Mock()
        reader.motion.return_value = (0, 0, 0)
        timers = repository.GLib.timeout_add
        timers.side_effect = [19, 20, 21]
        heartbeat, clock, status = Mock(), Mock(), Mock()
        clock.monotonic.return_value = 10
        with patch.dict(sys.modules, {"gi": Mock(), "gi.repository": repository,
                                      "browser_pad": pads, "browser_input": keyinput,
                                      "web_keyboard": bridge, "web_actions": actions}), patch.object(sys, 'path', sys.path[:]):
            def session():
                self.assertEqual([x.args[0] for x in timers.call_args_list], [180])
                refresh = timers.call_args.args[1]
                with patch.dict(refresh.__globals__, external_window=lambda xid, pairing, *, allow_bubble: xid in (123, 789),
                                StreamState=Mock(), pulse=status, time=clock):
                    refresh()
                    run.assert_not_called()
                    self.assertEqual(gtk.Window.call_count, 2)
                    for window in (bar, panel):
                        window.set_accept_focus.assert_called_once_with(False)
                    bar.set_visible.assert_called_with(False)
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
                    bridge.requested.return_value = "menu"  # Trusted F10 from active browser.
                    poll()
                    bar.set_visible.assert_called_with(True)
                    bridge.requested.return_value = None
                    poll()
                    bar.set_visible.assert_called_with(False)
                    poll()
                    bar.set_visible.assert_called_with(True)
                    clock.monotonic.return_value += 9
                    refresh()
                    bar.set_visible.assert_called_with(False)
                    poll()
                    poll()
                    items = [key for _, key in helper['toolbar'](800)]
                    reader.poll.side_effect = [('right',) * items.index('address') + ('ok',),
                                               ('up',) + ('right',) * items.index('tools') +
                                               ('ok', 'right', 'ok')]
                    poll()
                    poll()
                    self.assertEqual(actions.return_to.call_args_list, [call('address'), call('downloads')])
                    self.assertEqual(keyinput.send.call_count, 3)
                    reader.poll.side_effect = [('up',) + ('right',) * items.index('Ctrl+plus') + ('ok',),
                                               ('ok',), ('close',)]
                    poll()
                    bar.set_visible.assert_called_with(True)
                    poll()
                    self.assertEqual(keyinput.send.call_args_list[-2:], [call(789, 'Ctrl+plus')] * 2)
                    poll()
                    bar.set_visible.assert_called_with(False)
                    reader.poll.side_effect = TypeError('unexpected helper error')
                    self.assertFalse(poll())
                    gtk.main_quit.assert_called_once()
                    screen.get_active_window.return_value = None
                    refresh()
                    self.assertEqual(repository.GLib.source_remove.call_args_list, [call(20), call(21)])
            gtk.main.side_effect = session
            helper["main"](heartbeat=heartbeat)
        bar.set_visible.assert_called_with(False)
        self.assertEqual(web.fullscreen.call_count, 2)
        web.unfullscreen.assert_not_called()
        shell.unfullscreen.assert_not_called()
        shell.fullscreen.assert_not_called()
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
        self.assertEqual(fields["Name"], "GALAXIO OS")
        self.assertEqual(fields["Exec"], session.SESSION)
        self.assertEqual(fields["TryExec"], session.OPENBOX)
        doc = ElementTree.parse(root / "openbox.xml")
        keys = {el.get("key"): el for el in doc.findall(".//{*}keybind")}
        self.assertEqual(set(keys), {"W-z", "A-Tab", "A-S-Tab", "A-F4"})
        self.assertEqual(keys["W-z"].findtext(".//{*}class"), "ZockoConsole")
        self.assertIn("GALAXIO OS", [el.text for el in keys["W-z"].findall(".//{*}title")])
        self.assertIn("Raise", [el.get("name") for el in keys["W-z"].iter()])
        self.assertNotIn("Execute", [el.get("name") for el in doc.iter()])
