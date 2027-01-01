"""Automatic login keyboard stays separate from ordinary cloud controls."""
from pathlib import Path
import os
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).parent / "bin"))
from browser_bar import Keyboard, Navigation, PairWindows, external_window, help_text


class KeyboardMode(unittest.TestCase):
    def test_six_field_entry_keeps_the_same_panel_and_blocks_mode_switches(self):
        for game in (True, False):
            nav, keys = Navigation(main_stream=True), Keyboard()
            nav.game = game
            self.assertEqual(nav.field('keyboard', False), 'open')
            self.assertIsNone(keys.action('up'))
            for step in range(6):
                self.assertIsNone(nav.field('keyboard', True))
                self.assertFalse(nav.locked(True))
                self.assertFalse(nav.can_switch(True))
                self.assertFalse(nav.handoff('playing', True))
                self.assertIsNone(keys.action('right'))
                self.assertEqual(keys.action('ok'), str(step + 2))
            self.assertEqual(nav.field('hide', True), 'close')
            self.assertTrue(nav.can_switch(False))
            self.assertEqual(nav.game, game)
        for nav in (Navigation(popup=True), Navigation(pairing=True)):
            self.assertFalse(nav.can_switch(False))

    def test_controller_keyboard_has_no_column_jumps(self):
        kb = Keyboard()
        for symbols in (False, True):
            kb.symbols = symbols
            for row, keys in enumerate(kb.rows()):
                self.assertEqual(len(keys), 12)
                for col in range(len(keys)):
                    for first, opposite in (('up','down'), ('left','right')):
                        kb.row, kb.column = row, col
                        self.assertIsNone(kb.action(first))
                        self.assertIsNone(kb.action(opposite))
                        self.assertEqual((kb.row, kb.column), (row, col))

    def test_email_password_shortcuts_and_correction(self):
        kb = Keyboard()
        self.assertEqual(kb.action('ok'), 'q')
        self.assertEqual(kb.action('at'), '@')
        self.assertEqual(kb.action('ok'), 'q')
        self.assertIsNone(kb.action('mode'))
        self.assertTrue(kb.top)
        self.assertIsNone(kb.action('symbols'))
        self.assertEqual(kb.action('ok'), '{')
        self.assertIsNone(kb.action('symbols'))
        self.assertIsNone(kb.action('shift'))
        self.assertEqual(kb.action('ok'), 'Q')
        self.assertEqual(kb.action('ok'), 'q')
        self.assertEqual(kb.action('delete'), 'BackSpace')
        for token in ('Left', 'Right', 'dock', 'caps'):
            kb.row, kb.column = 4, kb.rows()[4].index(token)
            self.assertEqual(kb.action('ok'), token if token in ('Left','Right') else None)
        self.assertFalse(kb.top)
        self.assertTrue(kb.caps)
        kb.row, kb.column = 2, 0
        self.assertEqual([kb.action('ok') for _ in range(2)], ['A','A'])
        kb.action('symbols')
        self.assertEqual(kb.action('next'), 'Tab')
        self.assertFalse(kb.caps or kb.upper or kb.symbols)
        self.assertEqual(kb.action('ok'), 'a')
        self.assertEqual(kb.action('enter'), 'Return')
        self.assertEqual(set(vars(kb)), {'row','column','upper','caps','symbols','top'})

    def test_login_hints_and_all_ascii_symbols(self):
        kb = Keyboard()
        keys = set()
        for state in ('lower', 'upper', 'symbols'):
            kb.upper, kb.symbols = state == 'upper', state == 'symbols'
            for row, line in enumerate(kb.rows()):
                keys.update(kb.value(row, i) for i in range(len(line)))
        self.assertTrue(set(map(chr,range(32,127))) <= keys)
        for width in (640,1280,1920,3840):
            hint = help_text(width, keyboard=True)
            for token in ('L2', 'R2', '@', '#+=', 'Löschen', 'Start'):
                self.assertIn(token, hint)

    def test_local_game_window_requests_only_the_existing_foreground_profile(self):
        from browser_bar import GameLease
        with patch("browser_bar.subprocess.run") as run, patch("browser_bar.game_pulse") as pulse:
            for name in ("ZockoKipu", "ASCHORBIT", "KARDYRON"):
                lease = GameLease()
                pairing = PairWindows()
                for at, cls in enumerate((name, name, "ZockoConsole", name+"Other")):
                    props = f'WM_CLASS = "app", "{cls}"\n_NET_WM_WINDOW_TYPE = _NET_WM_WINDOW_TYPE_NORMAL\n'
                    run.return_value = Mock(returncode=0, stdout=props.encode())
                    playing = external_window(44, pairing) == "Game"
                    self.assertEqual(playing, at < 2)
                    lease.update(playing, at, cpu_only=pairing.stream_game)
                    if at == 0:
                        pulse.assert_called_once_with(0)
                self.assertEqual(pulse.call_count, 2)
                pulse.assert_called_with(stop=True)
                pulse.reset_mock()

    def test_steam_candidates_only_client_classes_without_titles(self):
        with patch("browser_bar.subprocess.run") as run:
            for instance, cls, role, expected in (
                    ("steamwebhelper","steam","NORMAL","SteamClient"),
                    ("Steam","Steam","DIALOG","SteamClient"),
                    ("steamwebhelper","steamwebhelper","MENU",None),
                    ("steam_app_730","steam","NORMAL",None),
                    ("other","Steam","NORMAL",None),
                    ("steam","steam_app_730","NORMAL","Game"),
                    ("steam","ZockoConsole","NORMAL",None)):
                props = ('WM_CLASS = "'+instance+'", "'+cls+'"\n_NET_WM_WINDOW_TYPE = '
                         '_NET_WM_WINDOW_TYPE_'+role+'\n')
                run.return_value = Mock(returncode=0, stdout=props.encode())
                pairing = PairWindows()
                self.assertEqual(external_window(44,pairing),expected)
                self.assertEqual(pairing.steam, (instance.encode(),cls.encode()) if expected == "SteamClient" else None)
                self.assertIsNone(pairing.target)
                self.assertNotIn("WM_NAME",run.call_args.args[0])
                self.assertNotIn("_NET_WM_NAME",run.call_args.args[0])
        nav = Navigation(steam=(b"steamwebhelper",b"steam"))
        nav.game = True
        for action in ("ok","shift","toggle","next","prev","mode","enter","up"):
            self.assertIsNone(nav.route(action,[]))
        nav.game = False
        self.assertEqual(nav.route("ok",[]),"click")
        self.assertIsNone(nav.route("shift",[]))  # No double-click on a confirmation.
        self.assertEqual(nav.route("next",[]),"Tab")
        self.assertEqual(nav.route("prev",[]),"Shift+Tab")
        self.assertEqual(nav.route("ok",[]),"Return")
        self.assertEqual(nav.route("close",[]),"Escape")

    def test_mode_waits_only_for_automatic_hide_in_same_window(self):
        for mode in ("remote-setup", "playing"):
            for main,automatic,direct,manual in ((False,True,False,False), (True,False,False,False),
                                                 (True,True,True,False), (True,True,False,True)):
                nav = Navigation(main_stream=main)
                nav.automatic, nav.direct, nav.manual = automatic, direct, manual
                self.assertFalse(nav.defer_mode(7,mode,12))
                self.assertIsNone(nav.after_auto_hide(7,12.5))
            nav = Navigation(main_stream=True)
            nav.automatic = True
            for xid,now in ((9,12.4), (7,11.9), (7,13)):
                self.assertTrue(nav.defer_mode(7,mode,12))
                self.assertIsNone(nav.after_auto_hide(xid,now))
                self.assertIsNone(nav.after_auto_hide(7,12.5))
            self.assertTrue(nav.defer_mode(7,mode,12))
            nav.manual = True
            self.assertIsNone(nav.after_auto_hide(7,12.5))
            nav.manual = False
            self.assertTrue(nav.defer_mode(7,mode,12))
            self.assertEqual(nav.field("hide",True), "close")
            request = nav.after_auto_hide(7,12.7)
            nav.game = mode == "remote-setup"
            self.assertEqual(nav.setup(request,False), mode == "remote-setup")
            self.assertEqual(nav.handoff(request,False), mode == "playing")

    def test_field_switch_in_panel_then_back_and_confirm(self):
        for pairing in (False,True):
            for action,key in (("next","Tab"), ("prev","Shift+Tab")):
                nav,keyboard = Navigation(pairing=pairing),Keyboard()
                self.assertEqual(nav.route("ok",[]), "click")
                self.assertEqual(keyboard.action(action), key)
                nav.delivered(key)
                self.assertEqual(keyboard.action("close"), "close")
                self.assertEqual(nav.route("ok",[]), "Return")

    def test_setup_only_when_requested_and_game_resumes(self):
        for main in (False, True):
            nav = Navigation(main_stream=main)
            nav.game = True
            self.assertFalse(nav.setup("remote-setup", True))
            self.assertFalse(nav.setup("keyboard", False))
            self.assertEqual(nav.setup("remote-setup", False), main)
            self.assertFalse(nav.setup("remote-setup", False))
            nav.game = False
            self.assertEqual(nav.handoff("playing", False), main)
            nav.game = True
            self.assertEqual(nav.setup("remote-setup", False), main)
        nav = Navigation(main_stream=True)
        nav.game = nav.manual = True
        self.assertFalse(nav.setup("remote-setup", False))

    def test_native_setup_actions_and_keyboard(self):
        nav = Navigation(pairing=True)
        for action, expected in (("ok", "click"), ("shift", "double-click"),
                                 ("toggle", "keyboard"), ("close", "Escape"),
                                 ("prev", "Shift+Tab"), ("next", "Tab"), ("ok", "Return"),
                                 ("enter", "Return"), ("up", "Up"), ("right", "Right"),
                                 ("delete", "BackSpace"), ("hold-pair", None), ("mode", None)):
            self.assertEqual(nav.route(action, []), expected)
        self.assertFalse(nav.handoff("playing", False))
        keyboard = Keyboard()
        keys = set()
        for symbols in (False, True):
            for upper in (False, True):
                keyboard.symbols, keyboard.upper = symbols, upper
                for row, line in enumerate(keyboard.rows()):
                    keys.update(keyboard.value(row, i) for i in range(len(line)))
        self.assertTrue(set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789+/=") <= keys)

    def test_pairing_client_only_original_window_and_dialog(self):
        windows = PairWindows()
        def window(xid, cls="Chiaki", kind="NORMAL", identity=(34, 3)):
            info = ('WM_CLASS = "fixture", "' + cls + '"\n_NET_WM_WINDOW_TYPE = _NET_WM_WINDOW_TYPE_' + kind).encode()
            with patch("browser_bar.subprocess.run", side_effect=[Mock(returncode=0, stdout=info),
                    Mock(returncode=0, stdout=b"_NET_WM_PID = 34\n")]), \
                    patch.object(windows, "process", return_value=identity):
                return external_window(xid, windows)
        self.assertEqual(window(11), "PairSetup")
        self.assertEqual(windows.target, (11, b"Chiaki", 34))
        self.assertEqual(window(12, kind="DIALOG"), "PairSetup")
        self.assertEqual(window(13), "Game")  # Stream window in the same process.
        self.assertEqual(window(11), "PairSetup")
        self.assertEqual(window(11, identity=None), "Game")
        self.assertEqual(window(14, identity=(34, 4)), "PairSetup")
        self.assertEqual(window(15, "Moonlight", identity=None), "Game")
        self.assertEqual(window(16, "Moonlight"), "PairSetup")
        self.assertEqual(window(17, "retroarch"), "Game")
        self.assertIsNone(window(18, "unknown"))

    def test_direct_stream_never_enables_pairing(self):
        from unittest.mock import mock_open
        with patch.object(Path, "stat", return_value=Mock(st_uid=os.geteuid(), st_ino=12)), \
                patch.object(Path, "samefile", return_value=True):
            for name, args, setup in (("chiaki", [], True), ("chiaki", ["--fullscreen", "stream"], False),
                    ("moonlight", ["pair", "192.168.1.23"], True), ("moonlight", ["pair", "127.0.0.1"], False),
                    ("moonlight", ["stream", "192.168.1.23"], False), ("moonlight", [], False),
                    ("moonlight", ["pair", "192.168.1.23", "--test"], False)):
                cmd = "\0".join(["/usr/bin/" + name, *args, ""]).encode()
                with patch.object(Path, "open", mock_open(read_data=cmd)):
                    self.assertEqual(PairWindows.process(34, name == "chiaki"), (34, 12) if setup else None)

    def test_direct_chiaki_only_verified_child_dialog(self):
        windows = PairWindows()
        def window(kind):
            info = ('WM_CLASS = "chiaki", "Chiaki"\n_NET_WM_WINDOW_TYPE = _NET_WM_WINDOW_TYPE_' + kind).encode()
            with patch("browser_bar.subprocess.run", side_effect=[Mock(returncode=0, stdout=info),
                    Mock(returncode=0, stdout=b"_NET_WM_PID = 34\n")]), \
                    patch.object(windows, "process", return_value=None):
                return external_window(44, windows)
        with patch("browser_input.chiaki_target", return_value=None) as verify:
            for kind in ("NORMAL", "DIALOG_OTHER", "NORMAL, _NET_WM_WINDOW_TYPE_DIALOG"):
                self.assertEqual(window(kind), "Game")
            verify.assert_not_called()
            self.assertEqual(window("DIALOG"), "Game")
            verify.assert_called_once_with(44, b"Chiaki", 34)
            verify.return_value = (44, b"Chiaki", 34, 90)
            for kind in ("DIALOG", "DIALOG, _NET_WM_WINDOW_TYPE_NORMAL"):
                self.assertEqual(window(kind), "PairSetup")
                self.assertEqual(windows.target, verify.return_value)

    def test_confirmed_playback_after_same_window_login(self):
        nav = Navigation(main_stream=True)
        self.assertTrue(nav.handoff("playing", False))
        self.assertFalse(Navigation().handoff("playing", False))  # Login popup or ordinary web.
        self.assertFalse(nav.handoff("playing", True))  # Visible keyboard.
        for request in ("keyboard", "hide", "menu", None):
            self.assertFalse(nav.handoff(request, False))
        nav.index = 0
        self.assertFalse(nav.handoff("playing", False))
        nav.index = None
        nav.tools = object()
        self.assertFalse(nav.handoff("playing", False))
        nav.tools = None
        nav.game = True
        self.assertFalse(nav.handoff("playing", False))
        self.assertIsNone(nav.route("next", []))
        self.assertEqual(nav.route("hold-pair", []), "switch")

    def test_only_stream_popups_start_in_web_mode(self):
        with patch("browser_bar.subprocess.run") as run:
            for name, role, expected in (
                ("ZockoStream", "pop-up", "StreamPopup"), ("ZockoStream", "popup", "StreamPopup"),
                ("ZockoStream", "browser", "ZockoStream"), ("ZockoStream", "bubble", None),
                ("ZockoBrowser", "pop-up", "ZockoBrowser"), ("Chrome", "pop-up", None),
                ("ZockoStreamX", "popup", None), ("ZockoConsole", "pop-up", None),
            ):
                props = f'WM_CLASS = "app", "{name}"\nWM_WINDOW_ROLE = "{role}"\n'
                run.return_value = Mock(returncode=0, stdout=props.encode())
                self.assertEqual(external_window(20), expected)
                self.assertEqual(run.call_args.args[0][-4:], ["WM_CLASS", "WM_WINDOW_ROLE",
                                                              "WM_TRANSIENT_FOR", "_NET_WM_WINDOW_TYPE"])

    def test_skip_idle_focus_queries_without_draining_popup_request(self):
        nav = Navigation()
        reader, writer = os.pipe()
        self.addCleanup(os.close, reader)
        self.addCleanup(os.close, writer)
        self.assertFalse(nav.idle_game((), False, reader))
        nav.game = True
        self.assertTrue(nav.idle_game((), False, reader))
        self.assertTrue(nav.idle_game((), False, None))
        for action in ("hold-pair", "hold-keyboard"):
            self.assertFalse(nav.idle_game((action,), False, reader))
        os.write(writer, b"k")
        self.assertFalse(nav.idle_game((), False, reader))
        self.assertEqual(os.read(reader, 1), b"k")

    def test_direct_keyboard_temporarily_unlocks_only_the_panel(self):
        nav = Navigation()
        nav.game = nav.direct = True
        self.assertFalse(nav.locked(True))
        self.assertTrue(nav.locked(False))
        self.assertFalse(nav.idle_game((), True, None))
        self.assertIsNone(nav.field("hide", True))
        self.assertIsNone(nav.field("keyboard", True))
        for action in ("ok", "enter", "toggle", "next", "shift", "close"):
            self.assertIsNone(nav.route(action, []))

    def test_stream_field_exposes_only_the_keyboard(self):
        nav = Navigation()
        nav.game = True
        self.assertTrue(nav.locked(False))
        self.assertEqual(nav.field("keyboard", False), "open")
        self.assertTrue(nav.locked(False))  # racing focus change did not show it
        self.assertFalse(nav.locked(True))
        self.assertIsNone(nav.field("keyboard", True))
        self.assertTrue(nav.game)
        self.assertIsNone(nav.route("toggle", []))
        self.assertIsNone(nav.route("close", []))
        self.assertIsNone(nav.route("ok", []))
        self.assertEqual(nav.field("hide", True), "close")
        self.assertTrue(nav.locked(False))
        self.assertEqual(nav.route("hold-pair", []), "switch")

    def test_manual_keyboard_is_not_replaced_or_dismissed_by_content(self):
        nav = Navigation()
        self.assertEqual(nav.route("toggle", []), "keyboard")
        for request in ("keyboard", "hide", None, "menu"):
            self.assertIsNone(nav.field(request, True))
        self.assertFalse(nav.automatic)
        self.assertFalse(nav.locked(True))
        self.assertFalse(nav.locked(False))
        self.assertEqual(nav.field("keyboard", False), "open")
        self.assertEqual(nav.field("hide", True), "close")

    def test_stream_lock_without_field(self):
        nav = Navigation()
        nav.game = True
        for request in ("hide", "menu", None, "click", "toggle"):
            self.assertIsNone(nav.field(request, False))
            self.assertTrue(nav.locked(False))
        self.assertTrue(nav.locked(True))
        for button in ("ok", "close", "toggle", "enter", "shift", "next", "prev", "mode"):
            self.assertIsNone(nav.route(button, []))

    def test_email_layout_and_next_field(self):
        keyboard = Keyboard()
        self.assertIn("@", keyboard.rows()[0])
        self.assertIn(".", keyboard.rows()[0])
        self.assertEqual(keyboard.action("next"), "Tab")
        self.assertEqual(keyboard.action("prev"), "Shift+Tab")
        self.assertEqual(keyboard.action("enter"), "Return")
        self.assertEqual(keyboard.action("close"), "close")


if __name__ == "__main__":
    unittest.main()
