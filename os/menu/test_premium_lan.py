"""Loopback-only UDP integration plus room and interface boundary tests."""
from ipaddress import IPv4Interface, IPv4Network
from pathlib import Path
import socket
import time
import unittest
from unittest.mock import patch

import premium_lan as lan

HOST = dict(action="host", game="zlocal:native:supertuxkart", confirm="yes")
JOIN = dict(action="join", host="127.0.0.1", code="123456", confirm="yes")


class LANParty(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch("os.getuid", return_value=1000))
        self.enterContext(patch("os.geteuid", return_value=1000))
        self.host = lan.Lobby()
        self.guest = lan.Lobby()

    def loopback(self):
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.bind(("127.0.0.1", 0))
            self.enterContext(patch.object(lan, "PORT", probe.getsockname()[1]))
        self.enterContext(patch.object(lan, "LAN", (IPv4Network("127.0.0.0/8"),)))
        index = socket.if_nametoindex("lo")
        self.enterContext(patch.object(lan, "_adapter", return_value=(index, IPv4Interface("127.0.0.1/8"))))
        self.enterContext(patch.object(lan.adapters, "_link", return_value=(index, IPv4Interface("127.0.0.2/8"))))
        room = self.host.handle(HOST)
        self.assertTrue(room["ok"], room)
        self.addCleanup(self.host.room.close)
        return room

    def send(self, service, op):
        service.next_send = 0
        return service.handle(dict(action=op, session=service.session))

    def test_two_devices_ready_and_local_only_start(self):
        host = self.loopback()
        guest = self.guest.handle(dict(JOIN, code=host["code"]))
        self.assertTrue(guest["ok"], guest)
        self.assertNotIn("code", guest)
        self.assertEqual(guest["game"], HOST["game"])
        self.assertEqual(guest["count"], 2)
        self.assertFalse(self.send(self.guest, "start")["ok"])
        self.assertFalse(self.send(self.host, "start")["started"])
        self.assertEqual(self.send(self.host, "on")["ready"], 1)
        self.assertEqual(self.send(self.guest, "on")["ready"], 2)
        self.assertEqual(self.send(self.guest, "off")["ready"], 1)
        self.assertTrue(self.send(self.guest, "on")["mine"])
        self.assertTrue(self.send(self.host, "start")["started"])
        self.assertTrue(self.send(self.guest, "poll")["started"])
        self.assertTrue(self.send(self.host, "leave")["ok"])
        self.assertTrue(self.host.room is None)

    def test_wrong_code_ignored_and_leave(self):
        host = self.loopback()
        wrong = f"{(int(host['code']) + 1) % 1000000:06d}"
        self.assertFalse(self.guest.handle(dict(JOIN, code=wrong))["ok"])
        self.assertEqual(self.send(self.host, "poll")["count"], 1)
        self.guest.next_open = 0
        self.assertTrue(self.guest.handle(dict(JOIN, code=host["code"]))["ok"])
        self.assertTrue(self.send(self.guest, "leave")["ok"])
        for _ in range(25):
            if self.send(self.host, "poll")["count"] == 1:
                return
            time.sleep(.01)
        self.fail("guest not removed")

    def test_expiry_duplicate_and_limits(self):
        host = self.loopback()
        room = self.host.room
        raw = lan._signed(host["code"], "ZL1 " + "1"*24 + " 1 join")
        now = time.monotonic()
        self.assertIsNone(room._respond(raw + bytes(500), "127.0.0.2", now))
        self.assertIsNone(room._respond(raw[:-1], "127.0.0.2", now))
        for i in range(2, 9):
            self.assertTrue(room._respond(raw, f"127.0.0.{i}", now))
        self.assertIsNone(room._respond(raw, "127.0.0.2", now))
        self.assertIsNone(room._respond(raw, "127.0.0.9", now))
        self.assertEqual(self.send(self.host, "poll")["count"], 8)
        with room.lock:
            room._prune(now + lan.MISSING + .1)
        self.assertEqual(self.send(self.host, "poll")["count"], 1)
        self.assertFalse(self.host.handle(dict(action="off", session=host["session"]))["ok"])
        self.assertFalse(self.host.handle(dict(action="on", session="other"))["ok"])
        room.pulse = now - 1
        self.assertTrue(room.stop.wait(1))
        self.assertEqual(self.send(self.host, "poll")["error"], lan.EXPIRED)
        self.assertEqual(room.sock.fileno(), -1)

    def test_reject_unsafe_requests_before_io(self):
        with patch("socket.socket") as sock:
            for data in (None, {}, dict(HOST, confirm="no"), dict(HOST, file="game"),
                         dict(HOST, game="zlocal:exe:abc"), dict(HOST, game="steam:1;run"),
                         dict(JOIN, host="8.8.8.8"), JOIN, dict(JOIN, host="localhost"),
                         dict(JOIN, host="192.168.10.3", code="1234"),
                         dict(JOIN, host="192.168.10.3", code="01234\n"),
                         dict(JOIN, host="192.168.10.3", port="8080"), dict(JOIN, code=123456)):
                self.assertFalse(self.host.handle(data)["ok"], data)
            with patch("os.geteuid", return_value=0):
                self.assertFalse(self.host.handle(HOST)["ok"])
            sock.assert_not_called()

    def test_host_adapters_private_wired_first(self):
        with patch("link_speed._adapters", return_value=[(Path("wifi"), True), (Path("eth0"), False)]), \
                patch("premium_remote_pro._interface") as adapter, patch("socket.if_nametoindex", return_value=8):
            adapter.side_effect = [IPv4Interface("192.168.0.2/24"), IPv4Interface("10.2.0.8/16")]
            self.assertEqual(lan._adapter(None), (8, IPv4Interface("10.2.0.8/16")))
            adapter.side_effect = [IPv4Interface("10.2.0.0/24"), IPv4Interface("192.168.12.2/8")]
            with self.assertRaises(ValueError):
                lan._adapter(None)


if __name__ == "__main__":
    unittest.main()
