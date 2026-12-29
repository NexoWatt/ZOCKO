"""Automatic login keyboard stays separate from ordinary cloud controls."""
from pathlib import Path
import os
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).parent / "bin"))
from browser_bar import Keyboard, Navigation, external_window


class KeyboardMode(unittest.TestCase):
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
