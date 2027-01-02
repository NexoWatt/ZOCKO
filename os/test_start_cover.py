"""X11 handoff. Run the pixel test only on a private Xvfb display with Openbox."""
from pathlib import Path
import contextlib
import os
import struct
import sys
import time
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent / "bin"))
sys.path.insert(0, str(Path(__file__).resolve().parent / "menu"))
import start_cover as splash
import zocko_os


class Handoff(unittest.TestCase):
    @patch.object(splash.os, "getsid", return_value=503)
    def test_game_needs_matching_geometry_stable_xid_and_own_session(self, getsid):
        display = object.__new__(splash.GameCover)
        display.launcher = 11
        display.normal, display.splash, display.pid, display.kind, display.state = range(100, 105)
        display.fullscreen = 999
        display.root = 1
        sizes = {display.root: (3840, 2160), 22: (480, 270), 33: (1920, 1080), 44: (320, 240)}
        display.candidate = display.last_game = None
        display.active = Mock(return_value=11)
        display.size = sizes.get
        properties = {display.kind: display.normal, display.pid: 504, display.state: display.fullscreen}
        display.query = lambda xid, atom: atom
        display.value = lambda key, *_: struct.pack("=I", properties[key]) if key in properties else b""
        self.assertFalse(display.finished(503, 0))
        display.active.return_value = 22
        self.assertFalse(display.finished(503, 1))
        self.assertFalse(display.finished(503, 2))  # Fullscreen flag precedes resize.
        sizes[22] = sizes[display.root]
        self.assertFalse(display.finished(503, 3))
        display.active.return_value = 33
        self.assertFalse(display.finished(503, 3.3))
        sizes[display.root] = sizes[33]  # The second window switches to 1080p.
        self.assertFalse(display.finished(503, 3.35))
        self.assertTrue(display.finished(503, 3.6))
        display.active.return_value = 11
        self.assertFalse(display.finished(503, 3.7))
        self.assertTrue(display.finished(503, 4))  # Home
        display.active.return_value = 44
        properties[68] = 33  # A transient confirmation must be visible.
        properties[display.kind] = display.splash
        self.assertFalse(display.finished(503, 4.8))
        display.active.return_value = 0
        self.assertFalse(display.finished(503, 5.2))  # Between Windows
        display.active.return_value = 11
        self.assertTrue(display.finished(503, 5.3))  # Home from splash
        display.active.return_value = 44
        properties[display.kind] = display.normal
        self.assertTrue(display.finished(503, 5.4))
        del properties[68]
        getsid.return_value = 600
        self.assertTrue(display.finished(503, 6))  # Switched to an unrelated app.

    def test_game_cover_cannot_survive_failed_spawn_or_stalled_start(self):
        for result in (b"", struct.pack("=I", 12)):
            display = Mock()
            display.finished.return_value = False
            with (patch.object(splash.os, "write"), patch.object(splash.os, "read", return_value=result),
                  patch.object(splash.select, "select", return_value=([], [], [])),
                  patch.object(splash.time, "monotonic", side_effect=[1, 2, 3, 14])):
                splash.hold_game(display)
            display.close.assert_called_once()
            self.assertEqual(display.finished.call_count, int(bool(result)))

    def test_missing_helper_never_blocks_launch(self):
        with (contextlib.ExitStack() as resources,
              patch.dict(os.environ, {"ZOCKO_SESSION": "1", "XDG_SESSION_TYPE": "x11", "DISPLAY": ":0"}),
              patch.object(zocko_os.subprocess, "Popen", side_effect=OSError) as execute):
            self.assertIsNone(zocko_os._game_cover(resources))
            execute.assert_called_once()
            self.assertEqual(execute.call_args.kwargs["stdin"].fileno(), -1)

    def test_only_approved_launch_recipes_arm_cover_before_spawn(self):
        import studio_games
        with (patch.object(zocko_os, "OS_ID", Path(__file__)),
              patch.object(studio_games, "launch") as verify,
              patch.object(zocko_os, "_game_cover") as start,
              patch.object(zocko_os.subprocess, "Popen") as spawn):
            events = Mock()
            events.attach_mock(verify, "verify")
            events.attach_mock(start, "start")
            events.attach_mock(spawn, "spawn")
            spawn.return_value.pid = 601
            for key, entry, covered in (
                    ("kipu", "Spielen.sh", True), ("aschorbit", "ASCHORBIT", True),
                    ("aschorbit-free", "ASCHORBIT", True), ("kardyron", "KARDYRON", True),
                    ("other", "ASCHORBIT", False), ("kipu", "other", False)):
                verify.return_value = (Path(__file__).parent, {"ZOCKO_GAME_ID": key})
                events.reset_mock()
                zocko_os._launch_native(["/tmp/" + entry])
                self.assertEqual([x[0] for x in events.method_calls],
                                 ["verify", "start", "spawn"] if covered else ["verify", "spawn"])
                self.assertTrue(spawn.call_args.kwargs["start_new_session"])
                if covered:
                    start.return_value.sendall.assert_called_once_with(struct.pack("=I", 601))
            verify.side_effect = ValueError
            events.reset_mock()
            with self.assertRaises(ValueError):
                zocko_os._launch_native(["/tmp/ASCHORBIT"])
            start.assert_not_called()
            spawn.assert_not_called()

    @unittest.skipUnless(os.environ.get("ZOCKO_TEST_XVFB") == "1", "needs private Xvfb")
    def test_game_pixels_and_focus_across_two_setup_windows(self):
        import gi
        gi.require_version('Gtk', '3.0')
        gi.require_version('Gdk', '3.0')
        from gi.repository import Gdk, Gtk
        root = Gdk.get_default_root_window()

        def pixel():
            return Gdk.pixbuf_get_from_window(root, root.get_width()//2, root.get_height()//2,
                                             1, 1).get_pixels()[:3]

        def settle(seconds):
            until = time.monotonic() + seconds
            while time.monotonic() < until:
                while Gtk.events_pending():
                    Gtk.main_iteration_do(False)
                time.sleep(.005)

        def window(name, color):
            w = Gtk.Window()
            self.addCleanup(w.destroy)
            w.set_wmclass("fixture", name)
            css = Gtk.CssProvider()
            css.load_from_data(b'window {background: #' + color + b';}')
            w.get_style_context().add_provider(css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
            w.set_default_size(360, 240)
            w.set_position(Gtk.WindowPosition.CENTER)
            if name == "ZockoConsole":
                w.fullscreen()
            w.show_all()
            w.present()
            settle(.3)
            return w

        wallpaper = pixel()
        console = window("ZockoConsole", b"103050")
        self.assertTrue(console.is_active())
        self.assertEqual(pixel(), bytes.fromhex("103050"))
        with (contextlib.ExitStack() as resources,
              patch.dict(os.environ, {"ZOCKO_SESSION": "1", "XDG_SESSION_TYPE": "x11"}),
              patch.object(zocko_os, "_START_COVER", splash.__file__)):
            with contextlib.ExitStack() as failed:
                self.assertIsNotNone(zocko_os._game_cover(failed))
                self.assertEqual(pixel(), wallpaper)
            settle(.15)  # Simulate Popen raising before there is a game PID.
            self.assertEqual(pixel(), bytes.fromhex("103050"))
            channel = zocko_os._game_cover(resources)
            self.assertIsNotNone(channel)
            channel.sendall(struct.pack("=I", os.getsid(0)))
            self.assertEqual(pixel(), wallpaper)
            first = window("Setup", b"ffffff")
            self.assertEqual(pixel(), wallpaper)
            second = window("FixtureGame", b"326e98")
            first.destroy()
            self.assertEqual(pixel(), wallpaper)
            second.fullscreen()
            settle(.65)
            self.assertTrue(second.is_active())
            self.assertEqual(pixel(), bytes.fromhex("326e98"))
            self.assertEqual(channel.recv(1), b"")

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
                                 (struct.pack("=I", 123), b'ZOCKO', True),
                                 (struct.pack("=I", 123), b'GALAXIO', True),
                                 (struct.pack("=I", 123), b'GALAXIO - Chromium', True),
                                 (struct.pack("=I", 123), b'GALAXIO OS', True),
                                 (struct.pack("=I", 123), 'GALAXIO · Start'.encode(), False)):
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
        w.set_title("GALAXIO · Start")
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
            w.set_title("GALAXIO")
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
