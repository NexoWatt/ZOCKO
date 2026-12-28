"""In-memory HTTPS responses only. No public DNS, sockets or worker processes."""
from io import BytesIO
import http.client
import json
import ssl
import subprocess
import threading
import unittest
from unittest.mock import Mock, patch

import net_probe as probe


START = {"action": "net-test", "confirm": "yes"}
POLL = {"action": "net-result"}


def reply(body=b"x", status=200, headers="", mime="application/octet-stream"):
    sock = Mock()
    sock.makefile.return_value = BytesIO(
        f"HTTP/1.1 {status} Test\r\nContent-Type: {mime}\r\n{headers}\r\n".encode() + body)
    response = http.client.HTTPResponse(sock)
    response.begin()
    return response


class ProbeTests(unittest.TestCase):
    def setUp(self):
        self.https = self.enterContext(patch.object(probe.http.client, "HTTPSConnection"))
        self.run = self.enterContext(patch.object(probe.subprocess, "run"))
        self.uid = self.enterContext(patch.object(probe.os, "geteuid", return_value=1000))
        self.enterContext(patch.object(probe, "_state", None))
        self.enterContext(patch.object(probe, "_next", 0))

    def test_explicit_consent_only(self):
        for data in (None, {}, {"action": "net-test"}, dict(START, confirm=True),
                     dict(START, host="example.org"), dict(START, size=1), dict(POLL, confirm="yes")):
            self.assertFalse(probe.request(data)["ok"])
        self.uid.return_value = 0
        self.assertFalse(probe.request(START)["ok"])
        self.assertFalse(probe.request(POLL)["busy"])
        self.assertIsNone(probe._state)
        self.https.assert_not_called()
        self.run.assert_not_called()

    def test_measured_download_and_idle_timing(self):
        connection = self.https.return_value
        sizes = [1] * 6 + [500_000, 7_500_000]
        connection.getresponse.side_effect = [
            reply(b"x" * n, headers=f"Content-Length: {n}\r\n") for n in sizes]
        # A long warm-up must have no effect on the five idle samples.
        times = [1, .010, .020, .025, .030, .040, .1, 1.5]
        with patch.object(probe.time, "monotonic", side_effect=[x for t in times for x in (0, t)]):
            message = probe._measure()
        for part in ("40,0 Mbit/s", "HTTPS-Median 25 ms", "Schwankung Ø 8 ms", "Spielserver"):
            self.assertIn(part, message)
        self.assertEqual(self.https.call_args.args, ("speed.cloudflare.com",))
        context = self.https.call_args.kwargs["context"]
        self.assertTrue(context.check_hostname)
        self.assertEqual(context.verify_mode, ssl.CERT_REQUIRED)
        self.assertLessEqual(self.https.call_args.kwargs["timeout"], 5)
        calls = connection.request.call_args_list
        self.assertEqual([c.args for c in calls], [("GET", f"/__down?bytes={n}") for n in sizes])
        self.assertLessEqual(sum(sizes), 10_000_000)
        for call in calls:
            self.assertEqual(call.kwargs, {"headers": {"Accept-Encoding": "identity", "Cache-Control": "no-store"}})
        connection.close.assert_called_once()

    def test_slow_or_unstable_links(self):
        with patch.object(probe, "_download", side_effect=[1] + [.02] * 5 + [2]) as read:
            message = probe._measure()
            self.assertEqual(read.call_count, 7)
            self.assertIn("2,0 Mbit/s", message)
            self.assertIn("720p", message)
        with patch.object(probe, "_download", side_effect=[1, .01, .06, .01, .06, .01, .1, .5]):
            self.assertIn("Teste LAN", probe._measure())

    def test_no_redirects_retries_compression_or_partial_data(self):
        connection = self.https.return_value
        for response in (reply(status=302, headers="Location: https://example.org/\r\n"), reply(status=401),
                         reply(status=429), reply(mime="text/html"), reply(headers="Content-Encoding: gzip\r\n"),
                         reply(headers="Content-Length: 1000000000\r\n"), reply(b""), reply(b"xy"),
                         reply(b"2\r\nxy\r\n0\r\n\r\n", headers="Transfer-Encoding: chunked\r\n")):
            connection.reset_mock()
            connection.getresponse.return_value = response
            with self.assertRaises(ValueError):
                probe._measure()
            connection.request.assert_called_once()
            connection.close.assert_called_once()

    def test_exact_chunked_response_and_reconnect(self):
        connection = self.https.return_value
        connection.sock = None
        connection.getresponse.return_value = reply(
            b"2\r\nxy\r\n1\r\nz\r\n0\r\n\r\n", headers="Transfer-Encoding: chunked\r\n")
        with patch.object(probe.time, "monotonic", side_effect=[1.0, 1.25]):
            self.assertEqual(probe._download(connection, 3), .25)
        connection.connect.assert_called_once()

    def test_busy_and_cooldown(self):
        entered, release = threading.Event(), threading.Event()

        def fake_child(*args, **kwargs):
            entered.set()
            release.wait(2)
            return subprocess.CompletedProcess(args, 0, stdout=json.dumps("Cloudflare · Test").encode())

        self.run.side_effect = fake_child
        with patch.object(probe.time, "monotonic", return_value=1) as now:
            status = probe.request(START)
            self.assertTrue(status["busy"])
            status["busy"] = False
            self.assertTrue(entered.wait(2))
            self.assertTrue(probe.request(START)["busy"])
            self.assertTrue(probe.request(POLL)["busy"])
            worker = next(t for t in threading.enumerate() if t.name == "zocko-net-test")
            release.set()
            worker.join(2)
            self.assertFalse(worker.is_alive())
            self.run.assert_called_once()
            self.assertEqual(self.run.call_args.args[0],
                             [probe.sys.executable, "-I", "-B", probe.__file__, "--confirmed"])
            self.assertEqual(self.run.call_args.kwargs["timeout"], 25)
            self.assertNotIn("shell", self.run.call_args.kwargs)
            self.assertEqual(probe.request(POLL), dict(ok=True, busy=False, message="Cloudflare · Test"))
            self.assertFalse(probe.request(START)["ok"])
            now.return_value += 60
            with patch.object(threading.Thread, "start", side_effect=RuntimeError):
                self.assertIn("starten", probe.request(START)["error"])
            self.assertFalse(probe.request(POLL)["ok"])
        self.https.assert_not_called()

    def test_failure_does_not_leave_busy_or_leak_details(self):
        for error in (subprocess.TimeoutExpired("secret", 25), OSError("secret"),
                      subprocess.CalledProcessError(1, ["secret"]), subprocess.CalledProcessError(2, ["secret"])):
            self.run.side_effect = error
            probe._state = dict(ok=True, busy=True)
            probe._run()
            result = probe.request(POLL)
            self.assertFalse(result["ok"])
            self.assertNotIn("secret", result["error"])
            if isinstance(error, subprocess.TimeoutExpired) or getattr(error, "returncode", None) == 2:
                self.assertIn("lange", result["error"])
            self.assertFalse(probe.request(START)["ok"])


if __name__ == "__main__":
    unittest.main()
