"""Simulate delayed uploads and HTTP failures without touching the network or a release."""
from pathlib import Path
import os
import subprocess
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import promote as release


class Upload(unittest.TestCase):
    def setUp(self):
        self.iso = release.ISO
        self.sig = release.SIG
        self.expected = {self.sig.name: (384, "sig"), self.iso.name: (2047148032, "iso")}
        self.only_sig = {self.sig.name: self.expected[self.sig.name]}
        self.current = self.only_sig.copy()
        self.enterContext(patch.object(release.time, "sleep"))
        self.enterContext(patch.object(release, "api", side_effect=lambda endpoint: self.current))
        self.enterContext(patch.object(release, "inventory", side_effect=lambda data: data))
        self.send = self.enterContext(patch.object(release, "send_asset"))

    def test_timeout_and_retry(self):
        def send(path):
            if self.send.call_count == 1:
                return 0, 408
            self.current = self.expected
            return 0, 201
        self.send.side_effect = send
        release.ensure_asset(self.iso, self.expected)
        self.assertEqual(self.send.call_count, 2)

    def test_timeout_after_success(self):
        def send(path):
            self.current = self.expected
            return 28, 0
        self.send.side_effect = send
        release.ensure_asset(self.iso, self.expected)
        self.send.assert_called_once_with(self.iso)

    def test_do_not_replace(self):
        self.current = self.expected
        release.ensure_asset(self.sig, self.expected)
        release.ensure_asset(self.iso, self.expected)
        self.send.assert_not_called()

    def test_conflict(self):
        self.current[self.iso.name] = (42, "wrong")
        with self.assertRaises(ValueError):
            release.ensure_asset(self.sig, self.expected)
        self.send.assert_not_called()

    def test_signature_disappeared(self):
        self.current.clear()
        with self.assertRaises(ValueError):
            release.ensure_asset(self.iso, self.expected)
        self.send.assert_not_called()

    def test_permanent_failure(self):
        self.send.return_value = (0, 403)
        with self.assertRaises(RuntimeError):
            release.ensure_asset(self.iso, self.expected)
        self.send.assert_called_once_with(self.iso)

    def test_bound(self):
        self.send.return_value = (0, 503)
        with self.assertRaises(RuntimeError):
            release.ensure_asset(self.iso, self.expected)
        self.assertEqual(self.send.call_count, 4)


class Request(unittest.TestCase):
    def test_direct_post(self):
        with patch.dict(os.environ, {"GH_TOKEN": "dummy-marker"}), patch.object(
             release.sp, "run", return_value=subprocess.CompletedProcess([], 0, "408")) as run:
            self.assertEqual(release.send_asset(release.ISO), (0, 408))
            args = run.call_args.args[0]
            options = run.call_args.kwargs
            self.assertNotIn("dummy-marker", " ".join(args))
            self.assertNotIn("GH_TOKEN", options["env"])
            self.assertIn("Authorization: Bearer dummy-marker", options["input"])
            self.assertIn("--http1.1", args)
            self.assertEqual(args[args.index("--upload-file")+1], str(release.ISO))
            self.assertEqual(args[args.index("--request")+1], "POST")
            self.assertNotIn("--location", args)
            self.assertNotIn("--retry", args)


if __name__ == "__main__":
    unittest.main()
