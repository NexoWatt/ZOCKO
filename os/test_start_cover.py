"""X11 handoff. Run the pixel test only on a private Xvfb display with Openbox."""
from pathlib import Path
import os
import struct
import sys
import time
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent / "bin"))
import start_cover as splash


class Handoff(unittest.TestCase):
    def test_only_ready_local_fullscreen_console(self):
        obj = Mock()
        obj.active.return_value = 57
        obj.console.return_value = 58
        obj.fullscreen = 123
        self.assertFalse(splash.Cover.ready(obj))
        obj.query.assert_not_called()
        obj.console.return_value = 57
        for state, title, ok in ((b'', b'ZOCKO', False), (None, b'ZOCKO', False),
                                 (struct.pack("=I", 123), b'ZOCKO / login', False),
                                 (struct.pack("=I", 123), 'ZOCKO · Start'.encode(), False),
                                 (struct.pack("=I", 123), b'ZOCKO', True)):
            obj.value.side_effect = [state, title]
            self.assertEqual(splash.Cover.ready(obj), ok)

    def test_never_wait_indefinitely(self):
        for reason in ('ready', 'exit', 'timeout', 'error'):
            cover = Mock()
            cover.ready.return_value = reason == 'ready'
            if reason == 'error':
                cover.show.side_effect = OSError()
            with (patch.object(splash.os, 'getppid', return_value=0 if reason == 'exit' else 1),
                  patch.object(splash.time, 'monotonic', side_effect=[1, 2, 14]),
                  patch.object(splash.time, 'sleep') as sleep):
                if reason == 'error':
                    self.assertRaises(OSError, splash.hold, cover, 1)
                else:
                    splash.hold(cover, 1)
                self.assertEqual(sleep.call_count, int(reason == 'timeout'))
                cover.close.assert_called_once()

    @unittest.skipUnless(os.environ.get("ZOCKO_TEST_XVFB") == "1", "needs private Xvfb")
    def test_boot_pixels_and_focus(self):
        import gi
        gi.require_version('Gtk', '3.0')
        gi.require_version('Gdk', '3.0')
        from gi.repository import Gdk, Gtk
        def settle(seconds=.3):
            until = time.monotonic() + seconds
            while time.monotonic() < until:
                while Gtk.events_pending():
                    Gtk.main_iteration_do(False)
                time.sleep(.01)
        root = Gdk.get_default_root_window()
        def pixel():
            return Gdk.pixbuf_get_from_window(root, 70, 50, 1, 1).get_pixels()[:3]
        background = pixel()
        w = Gtk.Window()
        self.addCleanup(w.destroy)
        w.set_wmclass("fixture", "ZockoConsole")
        w.set_title("ZOCKO · Start")
        css = Gtk.CssProvider()
        css.load_from_data(b'window {background: #ffffff;}')
        w.get_style_context().add_provider(css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        cover = splash.Cover()
        try:
            cover.show()
            w.fullscreen()  # mirror Chromium --start-fullscreen on the real kiosk
            w.show_all()
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline:
                settle(.1)
                if w.is_active() and w.get_window().get_state() & Gdk.WindowState.FULLSCREEN:
                    break
            settle()
            self.assertTrue(w.is_active())
            self.assertTrue(w.get_window().get_state() & Gdk.WindowState.FULLSCREEN)
            self.assertFalse(cover.ready())
            self.assertEqual(pixel(), background)
            css.load_from_data(b'window {background: #326e98;}')
            settle()
            w.set_title("ZOCKO")
            settle()
            self.assertTrue(cover.ready())
            self.assertEqual(pixel(), background)
        finally:
            cover.close()
        settle()
        self.assertEqual(pixel(), bytes.fromhex("326e98"))
        self.assertTrue(w.is_active())


if __name__ == "__main__":
    unittest.main()
