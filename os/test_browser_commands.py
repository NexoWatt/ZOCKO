"""Browser commands. Opt-in X11 checks run only on a dedicated Xvfb + Openbox."""
import ctypes as c
import os
from pathlib import Path
import sys
import time
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent / "bin"))
import browser_input as keys


SHORTCUTS = ("Ctrl+r", "Ctrl+minus", "Ctrl+0", "Shift+Tab")
FORBIDDEN = ("Ctrl+t", "Ctrl+w", "Ctrl+Page_Up", "Ctrl+Page_Down", "Ctrl+f", "Ctrl+h",
             "Ctrl+d", "Ctrl+Shift+t", "Ctrl+j", "Ctrl+l", "F11")


class BrowserCommands(unittest.TestCase):
    def test_strict_whitelist(self):
        with patch.object(keys, "_dispatch", return_value=True) as dispatch:
            for name in SHORTCUTS:
                self.assertTrue(keys.send(42, name))
                dispatch.assert_called_with(keys._deliver, 42, name)
            dispatch.reset_mock()
            for name in FORBIDDEN + ("ctrl+t", "Ctrl+T", "Ctrl+Shift+w", "Ctrl+q", "Ctrl+v",
                         "Ctrl+Shift+Delete", "Ctrl+Page_Down ", "Alt+Tab", "Ctrl+t\n"):
                self.assertFalse(keys.send(42, name))
            dispatch.assert_not_called()

    def test_shortcuts_release_modifiers_in_reverse_order(self):
        x, xt = Mock(), Mock()
        names = ("Control_L", "Shift_L", "r", "minus", "0", "Tab")
        codes = {name: index for index, name in enumerate(names, 8)}
        x.XStringToKeysym.side_effect = lambda name: codes[name.decode("ascii")]
        x.XKeysymToKeycode.side_effect = lambda display, symbol: symbol.value
        with patch.object(keys, "_active", return_value=True):
            for command in SHORTCUTS:
                xt.reset_mock()
                self.assertTrue(keys._deliver(x, xt, None, 42, command))
                expected = [{"Ctrl": 8, "Shift": 9, **codes}[k] for k in command.split("+")]
                self.assertEqual([v.args[1:3] for v in xt.XTestFakeKeyEvent.call_args_list],
                                 [(k, 1) for k in expected] + [(k, 0) for k in reversed(expected)])
            xt.reset_mock()
            codes["r"] = 0
            self.assertFalse(keys._deliver(x, xt, None, 42, "Ctrl+r"))
            xt.XTestFakeKeyEvent.assert_not_called()

    def test_focus_gate_applies_to_every_shortcut(self):
        x, xt = Mock(), Mock()
        with patch.object(keys, "_active", return_value=False):
            for command in SHORTCUTS:
                self.assertFalse(keys._deliver(x, xt, None, 42, command))
        xt.XTestFakeKeyEvent.assert_not_called()
        self.assertEqual(x.XUngrabServer.call_count, len(SHORTCUTS))

    def test_zoom_in_respects_german_and_us_key_levels(self):
        x, xt = Mock(), Mock()
        x.XStringToKeysym.side_effect = {b"Control_L": 37, b"Shift_L": 50}.__getitem__
        x.XKeysymToKeycode.side_effect = lambda d, symbol: 35 if symbol.value == 43 else symbol.value
        with patch.object(keys, "_active", return_value=True):
            for layout, expected in (("+*", [37, 35]), ("=+", [37, 50, 35])):
                xt.reset_mock()
                x.XkbKeycodeToKeysym.side_effect = lambda d, key, group, level: ord(layout[level])
                self.assertTrue(keys._deliver(x, xt, None, 42, "Ctrl+plus"))
                self.assertEqual([v.args[1] for v in xt.XTestFakeKeyEvent.call_args_list if v.args[2]],
                                 expected)
        x.XChangeKeyboardMapping.assert_not_called()


@unittest.skipUnless(os.environ.get("ZOCKO_TEST_XVFB") == "1", "requires isolated Xvfb and Openbox")
class DisplayTest(unittest.TestCase):
    def test_real_x11_shortcuts(self):
        import gi
        gi.require_version("Gtk", "3.0")
        gi.require_version("Gdk", "3.0")
        gi.require_version("GdkX11", "3.0")
        from gi.repository import Gtk, Gdk, GdkX11

        def wait_for(ready, description):
            end = time.monotonic() + 3
            while True:
                while Gtk.events_pending():
                    Gtk.main_iteration()
                if ready():
                    return
                if time.monotonic() >= end:
                    self.fail("Timed out waiting for " + description)
                time.sleep(.002)

        received = []
        ctrl, shift = Gdk.ModifierType.CONTROL_MASK, Gdk.ModifierType.SHIFT_MASK

        def keypress(_, event):
            if event.keyval not in (Gdk.KEY_Control_L, Gdk.KEY_Shift_L):
                received.append((event.keyval, event.state & (ctrl | shift)))
            return True

        window = Gtk.Window()
        self.addCleanup(window.destroy)
        window.set_wmclass("fixture", "ZockoBrowser")
        window.connect("key-press-event", keypress)
        window.show_all()
        window.present()
        window.get_display().sync()
        wait_for(window.get_window().is_viewable, "Openbox to map the GTK window")
        xid = GdkX11.X11Window.get_xid(window.get_window())
        x = c.CDLL("libX11.so.6")
        x.XOpenDisplay.restype = c.c_void_p
        display = c.c_void_p(x.XOpenDisplay(None))
        self.assertTrue(display)
        self.addCleanup(x.XCloseDisplay, display)

        def browser_focus():
            # GTK can still focus its hidden child after the window is mapped.
            # Set up Chromium's top-level focus before sending any input.
            if keys._active(x, display, xid):
                return True
            x.XSetInputFocus(display, c.c_ulong(xid), 2, 0)
            x.XSync(display, 0)
            return False

        wait_for(browser_focus, "the browser's X11 input focus")
        for command in SHORTCUTS + ("Ctrl+plus",):
            self.assertFalse(keys.send(xid + 1, command))
            self.assertTrue(keys.send(xid, command))
        self.assertTrue(keys.send(xid, "a"))
        wait_for(lambda: len(received) >= len(SHORTCUTS) + 2, "the shortcut events")
        self.assertEqual(received[:3], [(ord("r"), ctrl), (ord("-"), ctrl), (ord("0"), ctrl)])
        self.assertIn(received[3], [(Gdk.KEY_ISO_Left_Tab, shift), (Gdk.KEY_Tab, shift)])
        self.assertEqual(received[4][0], ord("+"))
        self.assertTrue(received[4][1] & ctrl)
        self.assertEqual(received[5:], [(ord("a"), 0)])


if __name__ == "__main__":
    unittest.main()
