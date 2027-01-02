"""Offline Steam tests using a real loopback callback and a mocked Valve HTTPS reply."""
from datetime import datetime, timezone
from http.client import HTTPConnection
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from urllib.parse import parse_qsl, urlencode, urlsplit

import steam_account as account

USER = "76561198000000000"
CLAIM = "https://steamcommunity.com/openid/id/" + USER
OK = ("ns:" + account.NS + "\nis_valid:true\n").encode()


def reply(url):
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return {"openid.ns": account.NS, "openid.mode": "id_res", "openid.op_endpoint": account.ENDPOINT,
            "openid.claimed_id": CLAIM, "openid.identity": CLAIM, "openid.return_to": url,
            "openid.response_nonce": stamp + "abcdef", "openid.assoc_handle": "test",
            "openid.signed": "signed,op_endpoint,claimed_id,identity,return_to,response_nonce,assoc_handle",
            "openid.sig": "test+/="}


class TestAccount(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.directory = Path(tmp.name) / "config"
        self.launches = []
        self.account = account.SteamAccount(self.directory, self.launches.append)
        self.addCleanup(self.account.close)
        self.file = self.directory / account.FILE
        stub = patch.object(account, "HTTPSConnection")
        self.connect = stub.start()
        self.addCleanup(stub.stop)
        self.https = self.connect.return_value
        self.response = self.https.getresponse.return_value
        self.response.status = 200
        self.response.read.return_value = OK

    def request(self, action):
        return self.account.request({"action": action})

    def begin(self):
        self.assertEqual(self.request("begin"), {"ok": True, "state": "waiting", "steamId": ""})
        url = self.launches[-1]
        endpoint, query = url.split("?", 1)
        self.assertEqual(endpoint, account.ENDPOINT)
        params = dict(parse_qsl(query))
        self.target = urlsplit(params["openid.return_to"])
        self.assertEqual(self.target.hostname, "127.0.0.1")
        self.assertRegex(self.target.path, r"^/steam/[a-zA-Z0-9_-]{43}$")
        self.assertEqual(params["openid.realm"], "http://" + self.target.netloc + "/")
        self.assertEqual(params["openid.mode"], "checkid_setup")
        self.assertEqual(params["openid.identity"], account.SELECT)
        self.data = reply(self.target.geturl())

    def send(self, path=None, **headers):
        conn = HTTPConnection(self.target.hostname, self.target.port, timeout=4)
        try:
            conn.request("GET", (path or self.target.path) + "?" + urlencode(self.data), headers=headers)
            response = conn.getresponse()
            return response.status, response.read().decode()
        finally:
            conn.close()

    def test_persistence_and_unlink(self):
        self.assertEqual(self.request("status")["state"], "unlinked")
        self.begin()
        self.assertEqual(self.request("begin")["state"], "waiting")
        self.assertEqual(len(self.launches), 1)
        self.assertEqual(self.send("/")[0], 404)
        self.assertEqual(self.send(Host="example.org")[0], 404)
        self.assertEqual(self.send(**{"Sec-Fetch-Dest": "image"})[0], 404)
        self.connect.assert_not_called()
        status, page = self.send()
        self.assertEqual(status, 200)
        self.assertIn("Zurück zu GALAXIO OS", page)
        self.assertIn("history.replaceState", page)
        self.assertNotIn(USER, page)
        self.connect.assert_called_once_with("steamcommunity.com", timeout=10)
        verb, path, body, headers = self.https.request.call_args.args
        self.assertEqual((verb, path), ("POST", "/openid/login"))
        self.assertEqual(dict(parse_qsl(body)), {**self.data, "openid.mode": "check_authentication"})
        self.assertEqual(self.request("status"), {"ok": True, "state": "linked", "steamId": USER})
        self.assertEqual(self.file.read_text(), USER)
        self.assertEqual(self.file.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.request("begin")["state"], "linked")
        self.assertEqual(len(self.launches), 1)
        reboot = account.SteamAccount(self.directory, self.launches.append)
        self.assertEqual(reboot.request({"action": "status"})["steamId"], USER)
        self.assertEqual(reboot.request({"action": "unlink"})["state"], "unlinked")
        self.assertFalse(self.file.exists())

    def test_validation(self):
        expected = "http://127.0.0.1:29999/steam/expected"
        data = reply(expected)
        for key, value in (("ns", "bogus"), ("mode", "cancel"), ("op_endpoint", "https://example.org"),
                           ("response_nonce", "2000-01-01T00:00:00Zold"),
                           ("response_nonce", "2099-01-01T00:00:00Zfuture"),
                           ("return_to", expected + "/"), ("identity", CLAIM + "0"), ("sig", ""),
                           ("signed", "op_endpoint,claimed_id,identity,response_nonce,assoc_handle")):
            with self.subTest(key=key), self.assertRaises(ValueError):
                account.assertion(urlencode({**data, "openid." + key: value}), expected)
        for bad in (CLAIM.replace(".com", ".com.bad"), CLAIM + "#", CLAIM + "/",
                    CLAIM.replace(USER, "11111111111111111")):
            with self.assertRaises(ValueError):
                account.assertion(urlencode({**data, "openid.identity": bad, "openid.claimed_id": bad}), expected)
        with self.assertRaises(ValueError):
            account.assertion(urlencode(data) + "&openid.mode=id_res", expected)
        for payload in (None, {}, {"action": []}, {"action": "begin", "url": "https://example.org"}):
            self.assertFalse(self.account.request(payload)["ok"])
        self.assertFalse(self.launches)
        self.begin()
        self.data["openid.return_to"] = expected
        self.assertEqual(self.send()[0], 400)
        self.connect.assert_not_called()
        self.assertFalse(self.file.exists())

    def test_provider_rejection(self):
        data = reply("http://127.0.0.1/")
        for status, body in ((302, OK), (500, OK), (200, OK + b"is_valid:false\n"),
                             (200, b"is_valid:trueish\n"), (200, b"x" * 4097), (200, b"is_valid:false\n")):
            self.response.status = status
            self.response.read.return_value = body
            self.assertFalse(account.confirmed(data))
        self.begin()
        self.response.read.side_effect = TimeoutError
        self.assertEqual(self.send()[0], 400)
        self.assertFalse(self.request("status")["ok"])
        self.assertFalse(self.file.exists())

    def test_replay(self):
        self.begin()
        old = self.data
        self.assertEqual(self.send()[0], 200)
        self.request("unlink")
        self.account.next_start = 0
        self.begin()
        self.assertNotEqual(old["openid.return_to"], self.data["openid.return_to"])
        self.data["openid.response_nonce"] = old["openid.response_nonce"]
        self.assertEqual(self.send()[0], 400)
        self.assertEqual(self.connect.call_count, 1)
        self.assertFalse(self.file.exists())

    def test_cancel_during_verification(self):
        self.begin()
        started, done = threading.Event(), threading.Event()

        def wait_for_cancel(*args):
            started.set()
            done.wait(4)
            return OK

        self.response.read.side_effect = wait_for_cancel
        results = []
        worker = threading.Thread(target=lambda: results.append(self.send()[0]))
        worker.start()
        self.assertTrue(started.wait(3))
        self.assertEqual(self.request("cancel")["state"], "unlinked")
        done.set()
        worker.join(4)
        self.assertEqual(results, [400])
        self.assertFalse(self.file.exists())

    def test_cancel_at_provider(self):
        self.begin()
        self.data = {"openid.mode": "cancel", "openid.ns": account.NS}
        self.assertEqual(self.send()[0], 400)
        self.assertIn("abgebrochen", self.request("status")["error"])
        self.connect.assert_not_called()
        self.assertFalse(self.file.exists())

    def test_failures(self):
        self.assertFalse(self.directory.exists())
        with patch.object(self.account, "launch", side_effect=OSError):
            self.assertFalse(self.request("begin")["ok"])
        self.assertIsNone(self.account.pending)
        self.account.next_start = 0
        self.begin()
        self.account.pending.deadline = time.monotonic() - 1
        self.assertEqual(self.request("status")["state"], "error")
        self.assertIsNone(self.account.pending)
        self.assertEqual(self.request("cancel")["state"], "unlinked")
        self.directory.mkdir(mode=0o700)
        outside = self.directory.parent / "other"
        outside.write_text(USER)
        self.file.symlink_to(outside)
        account2 = account.SteamAccount(self.directory, self.launches.append)
        self.assertEqual(account2.request({"action": "status"})["state"], "error")
        self.request("unlink")
        self.assertEqual(outside.read_text(), USER)


if __name__ == "__main__":
    unittest.main()
