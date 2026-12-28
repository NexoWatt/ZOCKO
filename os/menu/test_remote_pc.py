"""Offline tests of the Moonlight Qt 6.2 launch contract. Do not start a client."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import remote_pc


PAIR = dict(action="remote-pair", host="192.168.1.23")
STREAM = dict(action="remote-stream", host="192.168.1.23", app="Steam Big Picture", profile="auto")


class RemotePC(unittest.TestCase):
    def setUp(self):
        for operation in ("subprocess.Popen", "socket.getaddrinfo", "socket.socket", "os.system"):
            self.enterContext(patch(operation, side_effect=AssertionError(operation)))

    def test_pair_leaves_pin_to_moonlight(self):
        for host in ("10.0.0.1", "172.16.0.2", "172.31.255.254", "192.168.1.23"):
            with self.subTest(host=host):
                self.assertEqual(remote_pc.command(dict(PAIR, host=host)), ["/usr/bin/moonlight", "pair", host])
        secret = "9382"
        with self.assertRaises(ValueError) as error:
            remote_pc.command(dict(PAIR, pin=secret))
        self.assertNotIn(secret, str(error.exception))

    def test_auto_starts_fullscreen_with_local_shortcuts(self):
        request = STREAM.copy()
        args = remote_pc.command(request)
        self.assertEqual(request, STREAM)
        self.assertEqual(args, ["/usr/bin/moonlight", "stream", STREAM["host"], "Steam Big Picture",
                                "--display-mode", "fullscreen", "--video-codec", "auto", "--video-decoder", "auto",
                                "--capture-system-keys", "never", "--no-background-gamepad", "--mute-on-focus-loss",
                                "--no-quit-after", "--no-game-optimization"])

    def test_eco_only_limits_the_current_stream(self):
        before = remote_pc.command(STREAM)
        eco = remote_pc.command(dict(STREAM, profile="eco"))
        self.assertEqual(eco, before + ["--720", "--fps", "30", "--bitrate", "5000", "--no-hdr", "--no-yuv444"])
        self.assertEqual(remote_pc.command(STREAM), before)

    def test_app_is_one_case_preserving_argument(self):
        for app in ("Desktop", "Steam Big Picture", "Bär & Co. – Teil 2", "PC's Spiele (TV)",
                    "遊び場", "Z" * 96):
            with self.subTest(app=app):
                args = remote_pc.command(dict(STREAM, app=app))
                self.assertEqual(args[3], app)
                self.assertEqual(args[4], "--display-mode")

    def test_only_canonical_local_unicast_ipv4(self):
        for host in ("", "localhost", "host.local", "127.0.0.1", "::1", "169.254.1.2", "100.64.1.2",
                     "172.15.255.254", "172.32.0.1", "192.169.1.2", "192.168.0.0", "192.168.0.255",
                     "10.0.0.256", "10.0.0.01", "10.0.1", "10.0.0.1\n", " 10.1.0.1", "10.0.0.1:47989",
                     "https://10.0.0.1", "--pin", "10.0.0.1;exit", "192.0.2.1", 167772161, None, [], {}):
            for request in (PAIR, STREAM):
                with self.subTest(action=request["action"], host=host), self.assertRaises(ValueError):
                    remote_pc.command(dict(request, host=host))

    def test_no_paths_commands_qt_switches_or_control_characters(self):
        for app in ("", " ", " Desktop", "Desktop ", "Desktop\n", "--help", "-platform", "--pin 1234",
                    "Desktop\0", "\u202eDesktop", "a" * 97, "https://example.org", "/bin/sh", r"C:\file",
                    "Desktop;exit", "$(whoami)", "a|b", "<tag>", [], None, 7):
            with self.subTest(app=app), self.assertRaises(ValueError):
                remote_pc.command(dict(STREAM, app=app))

    def test_strict_request_shapes(self):
        for data in (None, [], {}, "pair", {"action": []}, dict(PAIR, app="Desktop"),
                     dict(PAIR, action="remote-quit"), dict(STREAM, profile=[]), dict(STREAM, profile="720"),
                     dict(STREAM, client="/tmp/moonlight"), dict(STREAM, bitrate="7000"),
                     *({k: v for k, v in STREAM.items() if k != field} for field in STREAM)):
            with self.subTest(data=data), self.assertRaises(ValueError):
                remote_pc.command(data)


if __name__ == "__main__":
    unittest.main()
