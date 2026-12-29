"""Remote Play integration with synthetic discovery replies and a simulated client."""
import json
from pathlib import Path
import socket
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

import ps_pair as pair
import remote_play as remote

IP = "192.168.10.8"
ACCOUNT = "AQIDBAUGBwg="
PIN = "00124567"
REQUEST = dict(action="remote-ps-pair", generation="PS5", host=IP, online_id="Zocko_1", account_id="", pin=PIN)
REPLY = (b"HTTP/1.1 200 Ok\nhost-name:PS5-Test\nhost-type:PS5\n"
         b"device-discovery-protocol-version:00030010\nhost-ip:8.8.8.8\n\x00")


class PairTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.object(remote, "HOME", self.home))
        self.enterContext(patch.object(remote.os, "getuid", return_value=1000))
        self.enterContext(patch.object(remote.os, "geteuid", return_value=1000))
        self.socket = self.enterContext(patch.object(socket, "socket"))
        self.sock = self.socket.return_value.__enter__.return_value
        self.lookup = self.enterContext(patch.object(pair.psn_lookup, "lookup", return_value=ACCOUNT))
        self.run = self.enterContext(patch.object(subprocess, "run"))
        self.run.return_value = subprocess.CompletedProcess([pair.HELPER], 0, stdout=b"PS5-Test\n")
        self.devices = self.enterContext(patch.object(pair.remote_ps, "devices", return_value=["PS5-Test"]))
        self.start = Mock()
        self.session = remote.Session()

    def send(self, data):
        return self.session.request(data, self.start)

    def test_select_only_awake_consoles_from_source_ip_and_correct_generation(self):
        self.sock.recvfrom.side_effect = [(REPLY, (IP, 9302)), (REPLY, ("8.8.8.8", 9302)),
                                         (REPLY.replace(b"200", b"620"), ("10.0.0.1", 9302)),
                                         socket.timeout(), (REPLY, (IP, 9302)), socket.timeout()]
        result = self.send(dict(action="remote-ps-discover", generation="PS5"))
        self.assertEqual(result, dict(ok=True, devices=[{"name":"PS5-Test", "host":IP}]))
        self.sock.bind.assert_called_once_with(("", 9303))
        self.assertEqual(self.sock.sendto.call_count, 2)
        self.sock.sendto.assert_called_with(b"SRCH * HTTP/1.1\ndevice-discovery-protocol-version:00030010\n\0",
                                            ("255.255.255.255", 9302))
        self.assertIsNone(pair._reply(REPLY, IP, "PS4"))
        self.assertIsNone(pair._reply(b"\xff", IP, "PS5"))
        self.assertIsNone(pair._reply(REPLY + b"x" * 2049, IP, "PS5"))
        self.assertIsNone(pair._reply(REPLY.replace(b"PS5", b"PS4"), IP, "PS5"))
        self.lookup.assert_not_called()
        self.run.assert_not_called()

    def test_ps4_discovery_tolerates_port_conflict_and_no_replies(self):
        self.sock.bind.side_effect = [OSError(), None]
        self.sock.recvfrom.side_effect = socket.timeout()
        self.assertEqual(pair.discover("PS4"), [])
        self.sock.bind.assert_called_with(("", 9304))
        self.sock.sendto.assert_called_with(b"SRCH * HTTP/1.1\ndevice-discovery-protocol-version:00020020\n\0",
                                            ("255.255.255.255", 987))

    def test_explicit_name_only_lookup_and_local_stdin(self):
        self.assertEqual(self.send(REQUEST), dict(ok=True, host=IP, name="PS5-Test"))
        self.lookup.assert_called_once_with("Zocko_1")
        self.run.assert_called_once()
        self.assertEqual(self.run.call_args.args, ([pair.HELPER],))
        opts = self.run.call_args.kwargs
        self.assertEqual(opts["input"], f"PS5\n{IP}\n{ACCOUNT}\n{PIN}\n".encode())
        self.assertEqual(opts["stderr"], subprocess.DEVNULL)
        self.assertLessEqual(opts["timeout"], 15)
        self.assertTrue(set(opts["env"]) <= {"HOME", "XDG_CONFIG_HOME"})
        self.start.assert_not_called()
        profile, = self.home.iterdir()
        self.assertEqual(profile.stat().st_mode & 0o777, 0o600)
        self.assertEqual(json.loads(profile.read_bytes()), {"name":"PS5-Test", "host":IP})
        self.assertFalse(self.send(REQUEST)["ok"])
        self.assertEqual(self.lookup.call_count, 1)
        self.assertFalse(self.send({"action":"remote-register"})["ok"])

    def test_manual_private_profile_never_calls_service(self):
        self.assertTrue(self.send(dict(REQUEST, generation="PS4", online_id="", account_id=ACCOUNT))["ok"])
        self.lookup.assert_not_called()
        self.assertTrue(self.run.call_args.kwargs["input"].startswith(b"PS4\n"))

    def test_invalid_input_rejected_before_lookup(self):
        for bad in (dict(pin="0000"), dict(pin="１２３４５６７８"), dict(pin="12345678\n"), dict(pin=12345678),
                    dict(host="127.0.0.1"), dict(host="10.0.0.2\n"), dict(host="8.8.8.8"), dict(host="host.local"),
                    dict(generation="PS3"), dict(generation=[]), dict(account_id=ACCOUNT), dict(online_id=""),
                    dict(online_id="", account_id="not_an_id"), dict(password="never")):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                pair.register(dict(REQUEST, **bad))
        self.session.proc = Mock()
        self.session.proc.poll.return_value = None
        self.assertFalse(self.send(REQUEST)["ok"])
        self.lookup.assert_not_called()
        self.run.assert_not_called()

    def test_errors_do_not_save_or_expose_data(self):
        self.lookup.side_effect = ValueError("Keine Verbindung")
        self.assertFalse(self.send(REQUEST)["ok"])
        self.run.assert_not_called()
        self.lookup.side_effect = None
        for code in (2, 3, 4, 5, 9, 0):
            self.run.return_value = subprocess.CompletedProcess([pair.HELPER], code, stdout=b"Unknown\n")
            self.session = remote.Session()
            response = self.send(REQUEST)
            self.assertFalse(response["ok"])
            self.assertFalse(any(value in response["error"] for value in (IP, PIN, ACCOUNT, "Zocko_1", "Unknown")))
        self.run.side_effect = subprocess.TimeoutExpired(pair.HELPER, 15, output=PIN.encode())
        self.session = remote.Session()
        self.assertNotIn(PIN, self.send(REQUEST)["error"])
        self.assertEqual(list(self.home.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
