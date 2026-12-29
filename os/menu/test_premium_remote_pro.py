"""Simulate local adapters and all socket calls. No LAN or hardware access."""
from ipaddress import IPv4Interface
from pathlib import Path
import socket
import struct
import unittest
from unittest.mock import patch

import premium_remote_pro as remote

CHECK = dict(action="check", host="192.168.10.45", app="Steam Big Picture",
             profile="auto", mac="02AABBCCDDEE")
WAKE = dict(CHECK, action="wake", confirm="yes")


class RemotePro(unittest.TestCase):
    def setUp(self):
        def mock(*args, **kwargs):
            return self.enterContext(patch(*args, **kwargs))
        mock("os.getuid", return_value=1000)
        mock("os.geteuid", return_value=1000)
        self.client = mock("os.access", return_value=True)
        self.socket = mock("socket.socket")
        self.channel = self.socket.return_value.__enter__.return_value
        self.channel.sendmsg.return_value = 102
        self.index = mock("socket.if_nametoindex", return_value=5)
        self.adapters = mock("link_speed._adapters", return_value=[(Path("eth0"), False)])
        self.interface = mock("premium_remote_pro._interface", return_value=IPv4Interface("192.168.10.33/25"))
        self.clock = mock("time.monotonic", return_value=1000)
        mock("premium_remote_pro._last", float("-inf"))

    def test_validate_only(self):
        for mac in (CHECK["mac"], ""):
            self.assertEqual(remote.handle(dict(CHECK, mac=mac)), dict(ok=True, sent=False))
        self.socket.assert_not_called()
        self.adapters.assert_not_called()

    def test_check_signature_and_inputs_before_any_network_call(self):
        for data in (None, {}, dict(WAKE, action="check"), dict(WAKE, confirm="no"),
                     dict(WAKE, port="7"), dict(WAKE, broadcast="192.168.1.255"),
                     dict(WAKE, host="8.8.8.8"), dict(WAKE, host="localhost"),
                     dict(WAKE, host="192.168.10.255"), dict(WAKE, app="--desktop"),
                     dict(WAKE, app="hello;foo"), dict(WAKE, mac=None),
                     dict(WAKE, profile="untrusted"), dict(CHECK, action="wake"),
                     *(dict(WAKE, mac=m) for m in ("", "FF1122334455", "FFFFFFFFFFFF",
                                                    "010203040506", "000000000000", "AA" * 7,
                                                    "00:01:02:03:04:05", "02123456789Z"))):
            with self.subTest(data=data):
                self.assertFalse(remote.handle(data)["ok"])
        self.socket.assert_not_called()

    def test_no_privileged_or_uninstalled_wake(self):
        with patch("os.geteuid", return_value=0):
            self.assertFalse(remote.handle(WAKE)["ok"])
        self.client.return_value = False
        self.assertFalse(remote.handle(WAKE)["ok"])
        self.socket.assert_not_called()

    def test_subnet_broadcast_is_bound_to_physical_interface(self):
        self.assertEqual(remote.handle(WAKE), dict(ok=True, sent=True))
        self.socket.assert_called_once_with(socket.AF_INET, socket.SOCK_DGRAM)
        self.index.assert_called_once_with("eth0")
        self.channel.setsockopt.assert_any_call(socket.SOL_SOCKET, socket.SO_DONTROUTE, 1)
        self.channel.setsockopt.assert_any_call(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        packet = bytes.fromhex("ff" * 6 + CHECK["mac"] * 16)
        info = struct.pack("=I4s4s", 5, socket.inet_aton("192.168.10.33"), bytes(4))
        self.channel.sendmsg.assert_called_once_with([packet], [(socket.IPPROTO_IP, remote.PKTINFO, info)],
                                                    0, ("192.168.10.127", 9))
        self.assertFalse(remote.handle(WAKE)["ok"])
        self.clock.return_value += 10
        self.assertTrue(remote.handle(WAKE)["ok"])
        self.assertEqual(self.channel.sendmsg.call_count, 2)

    def test_invalid_subnets(self):
        for cidr in ("192.168.20.33/24", "192.168.10.45/24", "192.168.10.44/31",
                     "192.168.10.33/8", "192.168.10.5/27"):
            self.interface.return_value = IPv4Interface(cidr)
            self.assertFalse(remote.handle(WAKE)["ok"])
        self.interface.side_effect = OSError()
        self.assertFalse(remote.handle(WAKE)["ok"])
        self.channel.sendmsg.assert_not_called()

    def test_prefer_lan_and_handle_socket_failure(self):
        self.adapters.return_value = [(Path("wlan0"), True), (Path("eth0"), False)]
        self.channel.sendmsg.side_effect = OSError()
        self.assertFalse(remote.handle(WAKE)["ok"])
        self.index.assert_called_once_with("eth0")
        self.channel.sendmsg.assert_called_once()


if __name__ == "__main__":
    unittest.main()
