"""Remote Play integration with simulated paired devices and Openbox windows."""
import json
from pathlib import Path
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import remote_play as remote
import zocko_os

PC = dict(action="remote-stream", host="192.168.1.10", app="Desktop", profile="eco")
PS = dict(action="remote-ps", host="10.0.0.12", name="My PS5")


class PairingDisplayTest(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(remote.os.environ, {
            "XDG_SESSION_TYPE": "x11", "DISPLAY": ":0", "XAUTHORITY": "/run/user/1000/Xauthority"
        }, clear=True))
        self.enterContext(patch.object(remote.os, "getuid", return_value=1000))
        self.enterContext(patch.object(remote.os, "geteuid", return_value=1000))
        self.enterContext(patch.object(zocko_os, "OS_ID", Path(__file__)))
        self.enterContext(patch.object(remote.remote_ps, "devices", return_value=[PS["name"]]))
        self.enterContext(patch.object(remote.threading, "Thread",
                                       side_effect=lambda target, daemon: SimpleNamespace(start=target)))
        self.probe = self.enterContext(patch.object(subprocess, "run"))
        self.probe.return_value.stdout = b"HDMI-1 connected primary 3840x2160+0+0\n"
        self.spawn = self.enterContext(patch.object(subprocess, "Popen"))
        self.spawn.return_value.wait.return_value = 0

    def test_only_pairing_gets_child_local_scale_through_real_launch_wrappers(self):
        for data in (dict(action="remote-pair", host=PC["host"]),):
            with self.subTest(data=data):
                _, argv = remote._target(data)
                expected = list(argv)
                zocko_os.launch_native(argv, quiet=True)
                self.assertEqual(self.spawn.call_args.args[0], expected)
                self.assertTrue(self.spawn.call_args.kwargs["start_new_session"])
                self.assertEqual(self.spawn.call_args.kwargs["env"], dict(remote.os.environ, QT_SCALE_FACTOR="2"))
                self.assertNotIn("QT_SCALE_FACTOR", remote.os.environ)
                self.assertEqual(self.probe.call_args.args[0], ("/usr/bin/xrandr", "--current"))

    def test_streams_and_other_commands_never_probe_or_rescale(self):
        for argv in (["/usr/bin/chiaki"], remote._target(PC)[1], ["/usr/bin/chiaki", "list"],
                     ["/usr/bin/moonlight"], ["/usr/bin/moonlight", "pair", "8.8.8.8"],
                     ["/usr/bin/moonlight", "pair", "10.0.0.5", "--help"], ["/tmp/chiaki"]):
            with self.subTest(argv=argv):
                expected = list(argv)
                zocko_os.launch_native(argv, quiet=True)
                self.assertEqual(self.spawn.call_args.args[0], expected)
                self.assertNotIn("env", self.spawn.call_args.kwargs)
        self.probe.assert_not_called()

    def test_private_style_only_for_playstation_streams(self):
        zocko_os.launch_native(remote._target(PS)[1], quiet=True)
        env = self.spawn.call_args.kwargs["env"]
        self.assertEqual(env["QT_STYLE_OVERRIDE"], "Zocko")
        self.assertEqual(env["QT_PLUGIN_PATH"], "/usr/lib/zocko/remote")
        self.assertNotIn("QT_SCALE_FACTOR", env)
        self.assertNotIn("QT_STYLE_OVERRIDE", remote.os.environ)
        self.probe.assert_not_called()

    def test_follow_active_output_preserving_dialog_space(self):
        for mode, factor in (("1280x720", None), ("1920x1080", None), ("3840x1080", None),
                             ("2560x1440", "1.25"), ("7680x4320", "2")):
            with self.subTest(mode=mode):
                self.probe.return_value.stdout = (
                    f"HDMI-1 connected 3840x2160+0+0\nHDMI-2 connected primary {mode}+3840+0\n"
                ).encode()
                env = zocko_os._pairing_environment(["/usr/bin/moonlight", "pair", PC["host"]])
                self.assertEqual((env or {}).get("QT_SCALE_FACTOR"), factor)

    def test_respect_existing_settings_and_unavailable_display(self):
        for override in (dict(QT_SCALE_FACTOR="1.5"), dict(QT_SCREEN_SCALE_FACTORS="1"),
                         dict(QT_QPA_PLATFORM="wayland"), dict(XDG_SESSION_TYPE="wayland"), dict(DISPLAY="")):
            with self.subTest(override=override), patch.dict(remote.os.environ, override):
                self.assertIsNone(zocko_os._pairing_environment(["/usr/bin/moonlight", "pair", PC["host"]]))
        self.probe.assert_not_called()
        self.probe.side_effect = subprocess.TimeoutExpired("xrandr", 2)
        zocko_os.launch_native(["/usr/bin/moonlight", "pair", PC["host"]], quiet=True)
        self.assertNotIn("env", self.spawn.call_args.kwargs)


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
        self.assertTrue(self.send(**PS)["ok"])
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
