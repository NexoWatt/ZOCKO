"""Remote Play integration with simulated paired devices and Openbox windows."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import remote_play as remote

PC = dict(action="remote-stream", host="192.168.1.10", app="Desktop", profile="eco")
PS = dict(action="remote-ps", host="10.0.0.12", name="My PS5")


class Tests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home = Path(tmp.name).resolve()
        self.enterContext(patch.object(remote, "HOME", home))
        self.enterContext(patch.object(remote.os, "getuid", return_value=1000))
        self.enterContext(patch.object(remote.os, "geteuid", return_value=1000))
        self.enterContext(patch.object(remote.threading, "Thread"))
        self.devices = self.enterContext(patch.object(remote.remote_ps, "devices", return_value=["My PS5"]))
        self.start = Mock()
        self.process = self.start.return_value
        self.process.pid = 42
        self.process.poll.return_value = None
        self.session = remote.Session()

    def send(self, **data):
        return self.session.request(data, self.start)

    def test_explicit_target_only_and_recheck(self):
        self.assertTrue(self.send(action="remote-save", target=PS)["ok"])
        self.start.assert_not_called()
        p = remote.HOME / "remote-chiaki.json"
        self.assertEqual(p.stat().st_mode & 0o777, 0o600)
        self.assertEqual(json.loads(p.read_bytes()), dict(host=PS["host"], name=PS["name"]))
        self.devices.return_value = []
        self.assertFalse(self.send(**PS)["ok"])
        self.assertTrue(self.send(action="remote-forget", client="chiaki")["ok"])
        self.assertFalse(p.exists())
        self.start.assert_not_called()

    def test_lifecycle_and_duplicate_start(self):
        self.assertTrue(self.send(**PS)["ok"])
        self.start.assert_called_once_with(["/usr/bin/chiaki", "--fullscreen", "stream", PS["name"], PS["host"]], quiet=True)
        self.assertFalse(self.send(**PC)["ok"])
        self.assertFalse(self.send(action="remote-register")["ok"])
        self.assertFalse(self.send(action="remote-close", client="moonlight")["ok"])
        self.assertEqual(self.send(action="remote-status", client="moonlight")["active"], "chiaki")
        self.start.assert_called_once()
        self.process.poll.return_value = 1
        self.assertTrue(self.send(action="remote-status", client="chiaki")["failed"])
        self.assertFalse(self.send(action="remote-resume", client="chiaki")["ok"])

    def test_same_remote_target_refocuses_and_different_target_is_blocked(self):
        with patch("game_sessions.guard",side_effect=[False,True]) as guard:
            self.assertTrue(self.send(**PC)["ok"])
            self.process.args = self.start.call_args.args[0]
            self.assertTrue(self.send(**PC)["resumed"])
            self.assertFalse(self.send(**dict(PC,host="192.168.1.11"))["ok"])
            self.start.assert_called_once()
            self.assertEqual(guard.call_count,2)

    def test_running_chiaki_never_starts_a_second_client_to_list_devices(self):
        with patch("game_sessions.guard", side_effect=[False, True, False]) as guard:
            self.assertTrue(self.send(**PS)["ok"])
            self.process.args = self.start.call_args.args[0]
            self.devices.assert_called_once_with()
            self.devices.reset_mock()
            self.devices.return_value = []
            self.assertTrue(self.send(**PS)["resumed"])
            self.assertFalse(self.send(**PS)["ok"])  # Never relaunch if refocus failed.
            for other in (dict(PS, name="Other"), dict(PS, host="10.0.0.13"),
                          dict(PS, extra="x"), dict(PS, host="example.org")):
                self.assertFalse(self.send(**other)["ok"])
            self.assertEqual(guard.call_count, 3)
            self.devices.assert_not_called()
            # A fresh session always checks the registration again.
            self.process.poll.return_value = 0
            self.session.started = -10
            self.assertFalse(self.send(**PS)["ok"])
            self.devices.assert_called_once_with()
            self.start.assert_called_once()

    def test_pc_pair_then_profile(self):
        self.assertTrue(self.send(action="remote-pair", host=PC["host"])["ok"])
        self.start.assert_called_once_with(["/usr/bin/moonlight", "pair", PC["host"]], quiet=True)
        self.assertEqual(list(remote.HOME.iterdir()), [])
        self.process.poll.return_value = 0
        self.session.started -= 2
        self.assertTrue(self.send(action="remote-save", target=PC)["ok"])
        self.assertEqual(self.send(action="remote-status", client="moonlight")["profile"]["app"], "Desktop")
        self.assertTrue(self.send(**PC)["ok"])
        self.assertIn("fullscreen", self.start.call_args.args[0])

    def test_declines_invalid_commands_and_privileged_launch(self):
        for req in (dict(PC, password="test"), dict(PS, name="Missing"), dict(action="remote-save",target=4),
                    dict(action="remote-register",host="x"),dict(action="remote-forget", client="../secret"),
                    dict(action="remote-save",target=dict(PC, pin="0000")),dict(action="remote-status",client=[])):
            self.assertFalse(self.send(**req)["ok"])
        with patch.object(remote.os, "getuid", return_value=0):
            self.assertFalse(self.send(**PC)["ok"])
        self.start.assert_not_called()
        self.assertEqual(list(remote.HOME.iterdir()), [])

    def test_stacking_order_filters_hidden_launchers_and_other_clients(self):
        props = b"_NET_WM_PID = 42\n_NET_WM_WINDOW_TYPE = _NET_WM_WINDOW_TYPE_NORMAL"
        def x11(*args, **kwargs):
            if args[1] == "search":
                return b"18\n23\n17\n21\n20"
            if args[1] == "-root":
                return b"_NET_CLIENT_LIST_STACKING: window id # 0x11, 0x12, 0x14, 0x15, 0xffff"
            if args[1] == "windowactivate":
                self.assertEqual(args[-1], "18")
                return b""
            self.assertNotIn(args[3], ("23", "65535"))
            if args[3] == "20":
                return props.replace(b"42", b"49")
            if args[3] == "21":
                return props + b"\nWM_TRANSIENT_FOR: window id # 0x12"
            return props
        self.send(action="remote-register")
        with patch.object(remote.stream_session, "_run", side_effect=x11), \
             patch.object(remote.stream_session, "_window_request") as message:
            self.assertTrue(self.send(action="remote-resume", client="chiaki")["ok"])
            message.assert_called_once_with("18")
            self.assertTrue(self.send(action="remote-close", client="chiaki")["ok"])
            message.assert_called_with("18", close=True)
        self.process.kill.assert_not_called()
        self.process.terminate.assert_not_called()


if __name__ == "__main__":
    unittest.main()
