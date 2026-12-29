"""Offline tests for PSN name resolution. Never contact an actual profile."""
import http.client
import json
import ssl
import subprocess
import unittest
from unittest.mock import patch

import psn_lookup as psn


NAME = "Zocko_Ab-7"
ID = "AQIDBAUGBwg="
PROFILE = {"online_id": NAME.upper(), "encoded_id": ID, "user_id": "578437695752307201"}


class LookupTest(unittest.TestCase):
    def setUp(self):
        self.https = self.enterContext(patch.object(psn.http.client, "HTTPSConnection"))
        self.conn = self.https.return_value
        self.reply = self.conn.getresponse.return_value.__enter__.return_value
        self.reply.status = 200
        self.reply.headers.get_content_type.return_value = "application/json"
        self.reply.getheader.return_value = "identity"
        self.reply.read.return_value = json.dumps(PROFILE).encode()
        self.run = self.enterContext(patch.object(psn.subprocess, "run"))
        self.run.return_value.stdout = ID.encode()

    def test_only_name_on_stdin_and_fixed_origin_over_verified_https(self):
        self.assertEqual(psn.lookup(NAME), ID)
        self.run.assert_called_once_with([psn.sys.executable, "-I", "-B", psn.__file__],
                                         input=NAME.encode(), timeout=8, check=True, stdout=subprocess.PIPE,
                                         stderr=subprocess.DEVNULL, env={"LC_ALL": "C.UTF-8"})
        self.assertEqual(psn._worker(NAME), ID)
        self.https.assert_called_once()
        self.assertEqual(self.https.call_args.args, ("psn.flipscreen.games",))
        options = self.https.call_args.kwargs
        self.assertEqual(options["timeout"], 5)
        self.assertTrue(options["context"].check_hostname)
        self.assertEqual(options["context"].verify_mode, ssl.CERT_REQUIRED)
        self.conn.request.assert_called_once_with("GET", "/search.php?username=" + NAME,
                                                  headers={"Accept": "application/json", "Cache-Control": "no-store",
                                                           "User-Agent": psn.AGENT})
        self.reply.read.assert_called_once_with(4097)
        self.conn.close.assert_called_once()

    def test_php_text_response_still_requires_a_valid_json_profile(self):
        for mime in ("text/plain", "text/html"):
            self.reply.headers.get_content_type.return_value = mime
            self.reply.read.return_value = json.dumps(PROFILE).encode()
            self.assertEqual(psn._worker(NAME), ID)
            self.reply.read.return_value = b"<html>Temporarily unavailable</html>"
            self.assertEqual(psn._worker(NAME), "invalid")

    def test_bad_name_never_leaves_device(self):
        for value in (None, {}, 123, [], "", "aa", "a" * 17, "12345678", "192.168.0.1",
                      "name@host.de", "abc&pin=12345678", "name\n", "Äpfel", "a?b", "User Name", "a/b"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                psn.lookup(value)
        self.assertEqual(psn._worker("name&x=3"), "invalid")
        self.https.assert_not_called()
        self.run.assert_not_called()

    def test_manual_id_needs_no_lookup_and_is_canonical(self):
        self.assertEqual(psn.account_id(ID), ID)
        for value in (None, [], 1, ID + "\n", ID[:-1], "AAAAAAAAAAA=", "AQIDBAUGBwh=", "AQIDBAUGBwg!",
                      "AQIDBAUGBw==", "AQIDBAUGBwgJ", "ÄQIDBAUGBwg="):
            with self.subTest(value=value), self.assertRaises(ValueError):
                psn.account_id(value)
        self.https.assert_not_called()
        self.run.assert_not_called()

    def test_redirects_and_errors_do_not_read_body_or_retry(self):
        for status, expected in ((301, "unavailable"), (307, "unavailable"), (403, "denied"), (429, "busy"),
                                 (404, "missing"), (500, "unavailable")):
            with self.subTest(status=status):
                self.reply.status = status
                self.assertEqual(psn._worker(NAME), expected)
        self.reply.read.assert_not_called()
        self.assertEqual(self.conn.request.call_count, 6)
        self.assertEqual(self.conn.close.call_count, 6)

    def test_wrong_profile_inconsistent_number_malformed_or_oversized(self):
        for body in (b"{}", b"null", b"[]", b"\xff", b"[" * 1500, b"wrong", b" " * 4097,
                     json.dumps(dict(PROFILE, online_id="SomeoneElse")).encode(),
                     json.dumps(dict(PROFILE, user_id="1")).encode(),
                     json.dumps(dict(PROFILE, encoded_id="unauthorized")).encode()):
            with self.subTest(body=body[:32]):
                self.reply.read.return_value = body
                self.assertEqual(psn._worker(NAME), "invalid")
        self.reply.read.return_value = b'{"error":"private text"}'
        self.assertEqual(psn._worker(NAME), "missing")
        self.reply.getheader.return_value = "gzip"
        self.assertEqual(psn._worker(NAME), "invalid")
        self.reply.getheader.return_value = "identity"
        self.reply.headers.get_content_type.return_value = "application/octet-stream"
        self.reply.read.return_value = json.dumps(PROFILE).encode()
        self.assertEqual(psn._worker(NAME), "invalid")

    def test_network_and_subprocess_errors_remain_private(self):
        for error in (TimeoutError(NAME), ssl.SSLError(NAME), http.client.HTTPException(NAME)):
            self.conn.request.side_effect = error
            self.assertEqual(psn._worker(NAME), "unavailable")
        self.assertEqual(self.conn.close.call_count, 3)
        for token, message in psn.ERRORS.items():
            self.run.return_value.stdout = token.encode()
            with self.assertRaises(ValueError) as fault:
                psn.lookup(NAME)
            self.assertEqual(str(fault.exception), message)
        for error in (OSError(NAME), subprocess.TimeoutExpired(NAME, 8),
                      subprocess.CalledProcessError(1, [NAME], output=b"private text")):
            self.run.side_effect = error
            with self.assertRaises(ValueError) as fault:
                psn.lookup(NAME)
            self.assertEqual(str(fault.exception), psn.ERRORS["unavailable"])


if __name__ == "__main__":
    unittest.main()
