"""Offline keyboard and mouse checks. Integration requires an isolated Xvfb + Openbox."""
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
                self.assertFalse(keys.pointer(xid, click=True))
            for key in ("", "aa", "\n", "\t", "\0", "\x7f", "\udfff", "Ctrl+v", "Alt+F4",
                        "Super+z", "F11", "ctrl+w", "Ctrl+Return", b"a", [], None):
                self.assertFalse(keys.send(12, key))
            for args in ({}, {"dx": 0.1}, {"dy": True}, {"click": 1}, {"wheel": 9},
                         {"wheel": -9}, {"wheel": True}, {"wheel": -1, "click": True}):
                self.assertFalse(keys.pointer(12, **args))
            library.assert_not_called()

    def test_unavailable_x11(self):
        with patch.object(keys.c, "CDLL", side_effect=OSError):
            self.assertFalse(keys.send(123, "a"))
            self.assertFalse(keys.pointer(123, 1))
        with patch.dict(os.environ, {"DISPLAY": ""}):
            self.assertFalse(keys.send(123, "Return"))

    def test_lost_focus_never_delivers(self):
        x, xt = Mock(), Mock()
        x.XGetInputFocus.side_effect = lambda d, focus, revert: setattr(focus._obj, "value", 999)
        self.assertFalse(keys._deliver(x, xt, None, 123, "a"))
        xt.XTestFakeKeyEvent.assert_not_called()
        x.XUngrabServer.assert_called_once()

    def test_mouse_lost_focus_or_grab(self):
        x, xt = Mock(), Mock()
        with patch.object(keys, "_active", return_value=False):
            self.assertFalse(keys._point(x, xt, None, 123, 1, 0, 0, True))
        xt.XTestFakeMotionEvent.assert_not_called()
        x.XGrabPointer.return_value = 1
        with patch.object(keys, "_active", return_value=True), \
                patch.object(keys, "_destination", return_value=(99, 0, 150, 200)):
            self.assertFalse(keys._point(x, xt, None, 123, 0, 0, 1, False))
        xt.XTestFakeButtonEvent.assert_not_called()
        x.XUngrabPointer.assert_not_called()
        self.assertEqual(x.XUngrabServer.call_count, 2)

    def test_recheck_wheel_after_each_detent(self):
        x, xt = Mock(), Mock()
        x.XGrabPointer.return_value = 0
        with patch.object(keys, "_active", return_value=True), \
                patch.object(keys, "_destination", return_value=(99, 0, 150, 200)), \
                patch.object(keys, "_under_pointer", side_effect=[True, False]):
            self.assertFalse(keys._point(x, xt, None, 123, 0, 0, -2, False))
        self.assertEqual([call.args[1:3] for call in xt.XTestFakeButtonEvent.call_args_list],
                         [(4, 1), (4, 0)])
        x.XUngrabPointer.assert_called_once()
        x.XUngrabServer.assert_called_once()

    def test_frame_path_rejects_occlusion_and_moving_mouse(self):
        frame = (99, 110, 150, 200, 150, 200)
        client = (99, 123, 150, 200, 0, 0)
        for last in (None, (99, 123, 151, 200, 1, 0), (99, 0, 150, 200, 0, 0), client):
            with patch.object(keys, "_query", side_effect=[frame, last]):
                self.assertEqual(keys._under_pointer(None, None, 99, 123, 150, 200), last == client)
        with patch.object(keys, "_query", return_value=frame) as query:
            self.assertFalse(keys._under_pointer(None, None, 99, 123, 150, 200))
            self.assertEqual(query.call_count, 8)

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
             "BackSpace", "Escape", "Page_Up", "Page_Down", "r", "minus", "0"), 8)}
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
    def focus_browser(self, x, display, xid, pump):
        # Wait for both Openbox and the focused X11 client to agree. Do not
        # retry any input event, only the synthetic browser focus setup.
        deadline = time.monotonic() + 3
        while not keys._active(x, display, xid):
            if time.monotonic() >= deadline:
                self.fail("Timed out waiting for the browser's X11 input focus")
            x.XSetInputFocus(display, c.c_ulong(xid), 2, 0)
            x.XSync(display, 0)
            pump(0.01)

    def test_pointer_and_overlay(self):
        import gi
        gi.require_version("Gtk", "3.0")
        gi.require_version("Gdk", "3.0")
        gi.require_version("GdkX11", "3.0")
        from gi.repository import Gtk, Gdk, GdkX11

        def pump(seconds):
            end = time.monotonic() + seconds
            while time.monotonic() < end:
                while Gtk.events_pending():
                    Gtk.main_iteration()
                time.sleep(0.002)

        window = Gtk.Window()
        self.addCleanup(window.destroy)
        window.set_wmclass("fixture", "ZockoStream")
        window.set_default_size(360, 240)
        area = Gtk.DrawingArea()
        events = []
        area.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK |
                        Gdk.EventMask.SCROLL_MASK)
        area.connect("button-press-event", lambda w, e: events.append(("down", e.button)))
        area.connect("button-release-event", lambda w, e: events.append(("up", e.button)))
        area.connect("scroll-event", lambda w, e: events.append(("wheel", e.direction)))
        window.add(area)
        window.show_all()
        window.present()
        pump(0.3)
        xid = GdkX11.X11Window.get_xid(window.get_window())
        x = c.CDLL("libX11.so.6")
        x.XOpenDisplay.restype = c.c_void_p
        display = c.c_void_p(x.XOpenDisplay(None))
        self.assertTrue(display)
        self.addCleanup(x.XCloseDisplay, display)
        self.focus_browser(x, display, xid, pump)
        # Browser identity alone cannot override a pending native binding.
        self.addCleanup(keys.bind_pairing, None)
        keys.bind_pairing((xid, b"ZockoStream", os.getpid() + 1))
        self.assertFalse(keys.send(xid, "Tab"))
        keys.bind_pairing((xid, b"Chiaki", os.getpid()))
        self.assertFalse(keys.pointer(xid, click=True))
        keys.bind_pairing((xid, b"ZockoStream", os.getpid()))
        self.assertTrue(keys._active(x, display, xid))
        keys.bind_pairing(None)
        self.assertFalse(keys.pointer(xid + 1, click=True))
        self.assertTrue(keys.pointer(xid, -10000, 10000))
        self.assertEqual(keys._query(x, display, xid)[4:], (0, window.get_size()[1] - 1))
        self.assertTrue(keys.pointer(xid, 100, -100))
        hit = keys._query(x, display, xid)
        self.assertEqual(hit[4:], (100, window.get_size()[1] - 101))
        self.assertTrue(keys.pointer(xid, click=True))
        pump(0.1)
        # Openbox's click-to-focus reactivates GTK's hidden child. Chromium
        # keeps its X input focus on the top-level client.
        self.focus_browser(x, display, xid, pump)
        self.assertTrue(keys.pointer(xid, wheel=1))
        pump(0.1)
        self.assertTrue(keys.pointer(xid, wheel=-1))
        pump(0.1)
        self.assertEqual(events, [("down", 1), ("up", 1), ("wheel", Gdk.ScrollDirection.DOWN),
                                  ("wheel", Gdk.ScrollDirection.UP)])
        popup = Gtk.Window(type=Gtk.WindowType.POPUP)
        self.addCleanup(popup.destroy)
        popup.set_accept_focus(False)
        popup.move(hit[2] - 20, hit[3] - 20)
        popup.set_default_size(40, 40)
        popup.show()
        pump(0.1)
        self.assertTrue(keys._active(x, display, xid))
        self.assertFalse(keys.pointer(xid, click=True))
        self.assertFalse(keys.pointer(xid, wheel=1))
        pump(0.1)
        self.assertEqual(len(events), 4)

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
        self.focus_browser(x, display, xid, pump)
        # Process X mapping events on the GTK thread while the sender is active.
        with ThreadPoolExecutor(max_workers=1) as worker:
            def deliver(key):
                result = worker.submit(keys.send, xid, key)
                while not result.done():
                    pump(0.01)
                self.assertTrue(result.result())
                # Wait for GTK to consume the X events even on a busy VM.
                # A wrong character must still fail the assertion below.
                deadline = time.monotonic() + 1
                while bool(entry.get_text()) == (key == "BackSpace") and time.monotonic() < deadline:
                    pump(0.01)
            self.assertFalse(keys.send(xid + 1, "x"))
            for key in "Az @!+&?öüäÄÜÖß€£日🎲":
                entry.set_text("")
                deliver(key)
                self.assertEqual(entry.get_text(), key)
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
            self.assertFalse(keys.pointer(other_xid, click=True))


if __name__ == "__main__":
    unittest.main()
