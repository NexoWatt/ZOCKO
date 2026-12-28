"""Offline tests. Never open a real Chiaki profile or start a stream."""
import subprocess
import unittest
from unittest.mock import patch

import remote_ps as ps


class RemotePlayTest(unittest.TestCase):
    def setUp(self):
        self.run = self.enterContext(patch.object(ps.subprocess, "run"))
        self.run.return_value.stdout = b"Host: PS5-123 \n"

    def test_only_asks_for_local_nicknames(self):
        self.run.return_value.stdout = b""
        self.assertEqual(ps.devices(), [])
        self.run.assert_called_once_with(["/usr/bin/chiaki", "list"], shell=False, stdin=subprocess.DEVNULL,
                                         stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=8, check=True)

    def test_duplicate_or_unsafe_names_are_not_selectable(self):
        self.run.return_value.stdout = ("Host: PS4 \nHost: PS4 \nHost: PS5 \nHost: ps5 \n"
                                         "Host: Wohnzimmer Süd \nHost: -platform \n"
                                         "Host: Wohnzimmer;bad \nHost:  A \n"
                                         "Host: X\\Y \nHost: PS-1_2.3 \n"
                                         "Host: " + "ä" * 16 + " \n").encode() + b"Host: \xff \nUnexpected output\n"
        self.assertEqual(ps.devices(), ["Wohnzimmer Süd", "PS-1_2.3"])
        with self.assertRaises(ValueError):
            ps.command("PS4", "192.168.1.23")

    def test_launch_rechecks_registration_without_starting_a_stream(self):
        name = "Konsole Küche"
        self.run.return_value.stdout = ("Host: " + name + " \n").encode()
        for host in ("192.168.178.42", "172.16.0.1", "172.31.255.22", "10.0.0.5"):
            with self.subTest(host=host):
                self.assertEqual(ps.command(name, host), ["/usr/bin/chiaki", "--fullscreen", "stream", name, host])
        self.run.return_value.stdout = b""
        with self.assertRaises(ValueError):
            ps.command(name, "192.168.1.23")
        self.assertTrue(all(call.args == (["/usr/bin/chiaki", "list"],) for call in self.run.call_args_list))

    def test_no_options_or_metacharacters(self):
        for name in (None, {}, "", " PS5", "PS5 ", "PS\n5", "PS5\x00", "--fullscreen", "-style",
                     "PS;5", "$(x)", "a|b", "A&B", '<a>', "a/b", "a'", "A" * 32, "ä" * 16):
            with self.subTest(name=name), self.assertRaises(ValueError):
                ps.command(name, "10.20.30.40")
        self.run.assert_not_called()

    def test_no_external_hosts_dns_loopback_options_ports_or_broadcast(self):
        for host in (None, 123, [], "", "example.org", "localhost", "127.0.0.1", "169.254.1.2",
                     "8.8.8.8", "172.15.0.1", "172.32.0.1", "100.64.1.2", "224.1.1.1", "10.0.0.255",
                     "192.168.1.0", "10.0.0.1:1234", "10.0.0.2/24", "10.0.0.1 ", "10.0.0.1\n",
                     "10.00.0.1", "0xa000001", "--help", "::1", "10.0.0.1;id", "10.0.0.1\0"):
            with self.subTest(host=host), self.assertRaises(ValueError):
                ps.command("PS5-123", host)
        self.run.assert_not_called()

    def test_errors_do_not_expose_process_output(self):
        for exc in (OSError("private"), subprocess.TimeoutExpired("private", 8),
                    subprocess.CalledProcessError(1, ["private"], output=b"private")):
            with self.subTest(exc=type(exc)):
                self.run.side_effect = exc
                with self.assertRaises(ValueError) as raised:
                    ps.devices()
                self.assertNotIn("private", str(raised.exception))
        self.run.side_effect = None
        self.run.return_value.stdout = b"x" * 16385
        with self.assertRaises(ValueError):
            ps.devices()


if __name__ == "__main__":
    unittest.main()
