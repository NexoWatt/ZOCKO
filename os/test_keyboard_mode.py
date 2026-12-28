"""Automatic login keyboard stays separate from ordinary cloud controls."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).parent / "bin"))
from browser_bar import Keyboard, Navigation


class KeyboardMode(unittest.TestCase):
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
