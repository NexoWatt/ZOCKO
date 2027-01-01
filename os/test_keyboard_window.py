"""Window binding of the fixed Chromium keyboard protocol, without an X server."""
import ctypes as c
import io
import os
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent / "bin"))
import web_keyboard as keyboard


def message(payload):
    return io.BytesIO(struct.pack("=I", len(payload)) + payload)


class Bridge(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(tempfile.TemporaryDirectory())) / "signals"
        self.fd = keyboard.listen(self.path)
        self.assertIsNotNone(self.fd)
        self.addCleanup(os.close, self.fd)
        self.active = self.enterContext(patch.object(keyboard, "_active_window", return_value=123))
        self.clock = self.enterContext(patch.object(keyboard.time, "monotonic", return_value=10.0))

    def native(self, data):
        return keyboard._native(keyboard.ORIGIN, message(data), self.path)

    def receive(self, xid=123, since=10.0, now=10.2):
        return keyboard.requested(self.fd, since, now, target=xid)

    def test_all_messages_only_reach_the_original_window(self):
        for data, action in ((keyboard.SHOW, "keyboard"), (keyboard.MENU, "menu"), (keyboard.HIDE, "hide"),
                             (keyboard.AUTH, "login")):
            self.assertTrue(self.native(data))
            self.assertIsNone(self.receive(456))
            self.assertIsNone(self.receive())
            self.assertTrue(self.native(data))
            self.assertEqual(self.receive(), action)

    def test_account_chooser_and_autofocus_share_a_tick(self):
        from browser_bar import Navigation
        nav = Navigation(main_stream=True)
        nav.game = True
        def read():
            return keyboard.requested(self.fd, 10, 10.2, target=123, on_login=nav.login)
        self.active.return_value = 456
        self.assertTrue(self.native(keyboard.AUTH))
        self.assertIsNone(read())
        self.assertTrue(nav.game)
        self.active.return_value = 123
        for pair in [(keyboard.AUTH, keyboard.SHOW), (keyboard.SHOW, keyboard.AUTH)]:
            nav.game = True
            for action in pair:
                self.assertTrue(self.native(action))
            self.assertEqual(nav.field(read(), False), 'open')
            self.assertTrue(nav.automatic)
            self.assertFalse(nav.game)
            self.assertTrue(self.native(keyboard.HIDE))
            self.assertEqual(nav.field(read(), True), 'close')
            self.assertEqual(nav.route('next', []), 'Tab')
            self.assertEqual(nav.route('ok', []), 'Return')
            self.assertTrue(nav.handoff('playing', False))

    def test_xbox_dialog_keeps_focus_and_restores_only_the_previous_game(self):
        from browser_bar import Navigation
        nav = Navigation(main_stream=True)
        nav.game = True
        def read(xid=123):
            return keyboard.requested(self.fd, 10, 10.2, target=xid, on_dialog=nav.modal)
        self.assertTrue(self.native(keyboard.DIALOG))
        read(999)
        self.assertTrue(nav.game)
        self.assertTrue(self.native(keyboard.DIALOG))
        self.assertTrue(self.native(keyboard.SHOW))
        self.assertEqual(read(), "keyboard")
        self.assertFalse(nav.game)
        self.assertFalse(nav.handoff("playing", False))  # Live video behind the message.
        self.assertEqual(nav.route("next", []), "Tab")
        self.assertEqual(nav.route("ok", []), "Return")
        self.assertEqual(nav.route("close", []), "Escape")
        self.assertTrue(self.native(keyboard.DIALOG))
        read()
        self.assertTrue(self.native(keyboard.DISMISSED))
        read()
        self.assertTrue(nav.game)
        self.assertIsNone(nav.route("close", []))
        for manual in (True, False):
            nav.manual = manual
            nav.game = False
            self.assertTrue(nav.modal(True))
            self.assertTrue(nav.modal(False))
            self.assertFalse(nav.game)
        nav.manual = nav.game = True
        self.assertFalse(nav.modal(True))
        self.assertTrue(nav.game)
        self.assertFalse(Navigation().modal(True))
        self.assertFalse(Navigation(steam=True).modal(True))

    def test_back_distinguishes_popup_dialog_and_history(self):
        from browser_bar import Navigation
        nav = Navigation(popup=True)
        self.assertEqual(nav.route("close", []), "close-popup")
        self.assertEqual(nav.route("next", []), "Tab")
        self.assertEqual(nav.route("ok", []), "Return")
        nav.index = 0
        self.assertIsNone(nav.route("close", ["home"]))
        self.assertIsNone(nav.index)
        self.assertFalse(nav.modal(True))
        self.assertEqual(Navigation().route("close", []), "Alt+Left")
        nav = Navigation(main_stream=True)
        nav.game = True
        nav.login()
        self.assertEqual(nav.route("close", []), "Alt+Left")

    def test_google_mail_start_never_confirms_a_passkey_or_submits(self):
        from browser_bar import Keyboard, Navigation
        for popup in (True, False):
            for action in ('enter', 'close'):
                nav = Navigation(main_stream=not popup, popup=popup)
                nav.game = nav.manual = True
                self.assertTrue(self.native(keyboard.MAIL))
                request = keyboard.requested(self.fd, 10, 10.2, target=123, on_login=nav.login)
                self.assertEqual(nav.field(request,False), "open")
                self.assertFalse(nav.game or nav.manual)
                self.assertTrue(nav.finish_mail(Keyboard().action(action)))
                self.assertTrue(nav.mail_done)
                self.assertFalse(nav.finish_mail('Return'))
                self.assertEqual(nav.route("ok", []), "click")
                self.assertEqual(nav.route("next", []), "Tab")
                self.assertEqual(nav.route("ok", []), "Return")
                self.assertEqual(nav.handoff("playing", False), not popup)
        nav = Navigation(main_stream=True)
        nav.field('keyboard', False)
        self.assertFalse(nav.finish_mail('Return'))
        nav.field('google-mail', True)
        nav.delivered('Tab')
        self.assertFalse(nav.finish_mail('Return'))
        self.assertTrue(self.native(keyboard.MAIL))
        self.assertIsNone(self.receive(xid=456))

    def test_account_chooser_keeps_manual_mode_and_non_stream_windows(self):
        from browser_bar import Navigation
        for nav in [Navigation(), Navigation(steam=True), Navigation(pairing=True), Navigation(main_stream=True)]:
            nav.manual = nav.main_stream
            nav.game = True
            nav.login()
            self.assertTrue(nav.game)

    def test_only_last_message_for_this_window_counts(self):
        self.assertTrue(self.native(keyboard.SHOW))
        self.assertTrue(self.native(keyboard.HIDE))
        self.active.return_value = 456
        self.assertTrue(self.native(keyboard.MENU))
        self.assertEqual(self.receive(), "hide")

    def test_stale_future_or_unknown_window_rejected(self):
        for since, now in ((10.181, 10.2), (10.0, 11.0), (9.0, 9.99)):
            self.assertTrue(self.native(keyboard.SHOW))
            self.assertIsNone(self.receive(since=since, now=now))
        self.assertTrue(self.native(keyboard.SHOW))
        self.assertEqual(self.receive(since=10.180), "keyboard")
        for xid in (0, True, 123.0, "123", -1, 2**32):
            self.assertTrue(self.native(keyboard.SHOW))
            self.assertIsNone(self.receive(xid))
        self.assertTrue(keyboard.notify(keyboard.ORIGIN, message(keyboard.SHOW), self.path))
        self.assertIsNone(self.receive())

    def test_no_display_or_wrong_origin_fails_closed(self):
        self.assertFalse(keyboard._native("", message(keyboard.SHOW), self.path))
        self.active.assert_not_called()
        for xid in (None, 0):
            self.active.return_value = xid
            self.assertFalse(self.native(keyboard.SHOW))
        self.assertIsNone(keyboard.requested(self.fd, 0))

    def test_no_extra_payload_allowed(self):
        for raw in (b'{"hide":false}', b'{"hide":true,"xid":123}', b'{"show":true,"text":""}'):
            self.assertFalse(self.native(raw))
        self.assertIsNone(self.receive())

    def test_slow_native_read_cannot_rebind_or_refresh_a_request(self):
        data = message(keyboard.SHOW)
        def read(size):
            self.active.return_value = 456
            self.clock.return_value = 12.0
            return data.read(size)
        self.assertTrue(keyboard._native(keyboard.ORIGIN, Mock(read=read), self.path))
        self.active.assert_called_once()
        self.assertIsNone(self.receive(456, since=11, now=12))


class ActiveWindow(unittest.TestCase):
    def test_xlib_reads_one_window_item_and_releases_it(self):
        x = Mock()
        x.XOpenDisplay.return_value = 7
        x.XDefaultRootWindow.return_value = 1
        x.XInternAtom.return_value = 8
        window = c.c_ulong(123)

        def prop(display, root, atom, start, size, delete, kind, actual, fmt, count, pending, data):
            self.assertEqual((root.value, atom.value, start, size, delete, kind), (1, 8, 0, 1, 0, 33))
            actual._obj.value, fmt._obj.value, count._obj.value, pending._obj.value = metadata
            data._obj.value = c.addressof(window)
            return 0

        x.XGetWindowProperty.side_effect = prop
        with patch.object(c, "CDLL", return_value=x):
            for metadata, expected in (((33, 32, 1, 0), 123), ((6, 32, 1, 0), None),
                                       ((33, 8, 1, 0), None), ((33, 32, 2, 0), None),
                                       ((33, 32, 1, 1), None)):
                self.assertEqual(keyboard._active_window(), expected)
            self.assertEqual(x.XFree.call_count, 5)
            self.assertEqual(x.XCloseDisplay.call_count, 5)
            x.XInternAtom.assert_called_with(unittest.mock.ANY, b"_NET_ACTIVE_WINDOW", 1)
            x.XOpenDisplay.return_value = None
            self.assertIsNone(keyboard._active_window())
            self.assertEqual(x.XCloseDisplay.call_count, 5)


if __name__ == "__main__":
    unittest.main()
