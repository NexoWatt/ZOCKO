"""Offline keyboard checks. Opt-in integration requires a dedicated Xvfb + Openbox."""
import ctypes as c
import os
from pathlib import Path
import sys
import time
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent / "bin"))
import browser_input as keys


class Input(unittest.TestCase):
    def test_whitelist_before_display(self):
        with patch.object(keys.c, "CDLL") as library:
            for xid in (None, True, 0, 1, -2, "1234", 2**32):
                self.assertFalse(keys.send(xid, "a"))
            for key in ("", "aa", "\n", "\t", "\0", "\x7f", "\udfff", "Ctrl+v", "Alt+F4",
                        "Super+z", "F11", "ctrl+w", "Ctrl+Return", b"a", [], None):
                self.assertFalse(keys.send(12, key))
            library.assert_not_called()

    def test_unavailable_x11(self):
        with patch.object(keys.c, "CDLL", side_effect=OSError):
            self.assertFalse(keys.send(123, "a"))
        with patch.dict(os.environ, {"DISPLAY": ""}):
            self.assertFalse(keys.send(123, "Return"))

    def test_lost_focus_never_delivers(self):
        x, xt = Mock(), Mock()
        x.XGetInputFocus.side_effect = lambda d, focus, revert: setattr(focus._obj, "value", 999)
        self.assertFalse(keys._deliver(x, xt, None, 123, "a"))
        xt.XTestFakeKeyEvent.assert_not_called()
        x.XUngrabServer.assert_called_once()

    def test_focus_change_after_mapping_restores_key(self):
        x, xt = Mock(), Mock()
        x.XKeysymToKeycode.return_value = 0
        with patch.object(keys, "_active", side_effect=[True, False]), \
             patch.object(keys, "_spare", return_value=248), patch.object(time, "sleep"):
            self.assertFalse(keys._deliver(x, xt, None, 123, "Ä"))
        xt.XTestFakeKeyEvent.assert_not_called()
        first, last = x.XChangeKeyboardMapping.call_args_list
        self.assertEqual(list(first.args[3]), [ord("Ä")] * 2)
        self.assertEqual(last.args[3]._obj.value, 0)
        self.assertEqual(x.XGrabServer.call_count, x.XUngrabServer.call_count)

    def test_release_modifier_on_failure(self):
        xt = Mock()
        xt.XTestFakeKeyEvent.side_effect = [1, 0, 1]
        self.assertFalse(keys._press(xt, None, [37, 25]))
        self.assertEqual([call.args[1:3] for call in xt.XTestFakeKeyEvent.call_args_list],
                         [(37, 1), (25, 1), (37, 0)])

    def test_commands_use_real_modifiers(self):
        x, xt = Mock(), Mock()
        table = {name: index for index, name in enumerate(
            ("Shift_L", "Control_L", "Alt_L", "Tab", "Left", "Right", "Up", "Down", "Return",
             "BackSpace", "Escape", "Page_Up", "Page_Down", "r", "minus", "0", "j"), 8)}
        x.XStringToKeysym.side_effect = lambda key: table[key.decode("ascii")]
        x.XKeysymToKeycode.side_effect = lambda d, s: s.value
        x.XkbKeycodeToKeysym.side_effect = lambda d, key, group, level: ord("+" if level else "=")
        with patch.object(keys, "_active", return_value=True):
            for command in keys._COMMANDS:
                xt.reset_mock()
                self.assertTrue(keys._deliver(x, xt, None, 123, command))
                expected = [{"Alt": 10, "Shift": 8, "Ctrl": 9, **table}[k]
                            for k in command.split("+") if k != "plus"]
                if command == "Ctrl+plus":
                    expected.extend((8, ord("+")))
                events = [call.args[1:3] for call in xt.XTestFakeKeyEvent.call_args_list]
                self.assertEqual(events, [(k, 1) for k in expected] + [(k, 0) for k in reversed(expected)])


@unittest.skipUnless(os.environ.get("ZOCKO_TEST_XVFB") == "1", "requires isolated Xvfb and Openbox")
class DisplayTest(unittest.TestCase):
    def test_synthetic_browser(self):
        from concurrent.futures import ThreadPoolExecutor
        import gi
        gi.require_version("Gtk", "3.0")
        gi.require_version("GdkX11", "3.0")
        from gi.repository import Gtk, GdkX11

        def pump(seconds):
            end = time.monotonic() + seconds
            while time.monotonic() < end:
                while Gtk.events_pending():
                    Gtk.main_iteration()
                time.sleep(0.002)

        window = Gtk.Window()
        self.addCleanup(window.destroy)
        window.set_wmclass("fixture", "ZockoBrowser")
        entry = Gtk.Entry()
        window.add(entry)
        window.show_all()
        window.present()
        entry.grab_focus()
        pump(0.3)
        xid = GdkX11.X11Window.get_xid(window.get_window())
        # Match Chromium's top-level keyboard focus rather than GTK's hidden child.
        x = c.CDLL("libX11.so.6")
        x.XOpenDisplay.restype = c.c_void_p
        display = c.c_void_p(x.XOpenDisplay(None))
        self.assertTrue(display)
        self.addCleanup(x.XCloseDisplay, display)
        x.XSetInputFocus(display, c.c_ulong(xid), 2, 0)
        x.XSync(display, 0)
        pump(0.05)
        # Process X mapping events on the GTK thread while the sender is active.
        with ThreadPoolExecutor(max_workers=1) as worker:
            def deliver(key):
                result = worker.submit(keys.send, xid, key)
                while not result.done():
                    pump(0.01)
                self.assertTrue(result.result())
                pump(0.03)
            self.assertFalse(keys.send(xid + 1, "x"))
            for key in "Az @!+&?öüäÄÜÖß€£日🎲":
                entry.set_text("")
                deliver(key)
                self.assertTrue(entry.get_text() == key)
            deliver("BackSpace")
            self.assertFalse(entry.get_text())
            window.hide()
            pump(0.1)
            other = Gtk.Window()
            self.addCleanup(other.destroy)
            other.set_wmclass("fixture", "ZockoConsole")
            other.show_all()
            other.present()
            pump(0.2)
            other_xid = GdkX11.X11Window.get_xid(other.get_window())
            x.XSetInputFocus(display, c.c_ulong(other_xid), 2, 0)
            x.XSync(display, 0)
            self.assertFalse(keys.send(xid, "x"))
            self.assertFalse(keys.send(other_xid, "x"))


if __name__ == "__main__":
    unittest.main()
