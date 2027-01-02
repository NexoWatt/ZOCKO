"""Private USB invitation. No live credentials and no network."""
from contextlib import contextmanager
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.append(str(Path(__file__).resolve().parents[1]))
import premium_service as service
import studio_games as games
import slots
from test_game_package import cli


class Pass(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory(dir="/tmp", prefix="zg-pass-")
        cls.addClassCleanup(temp.cleanup)
        base = Path(temp.name)
        cls.pub = base / "pub.pem"
        private = base / "private.pem"
        cli("keygen", "--private", private, "--public", cls.pub)
        serial = os.urandom(32)
        data = b"ZOCKO development preview v1\0" + slots.VERSION.encode("ascii") + b"\0" + serial
        cls.good = serial + subprocess.run(["openssl", "dgst", "-sha256", "-sign", str(private)],
                                           input=data, capture_output=True, check=True).stdout

    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.passfile = self.home / "ZOCKO-Spiele/ZOCKO-Entwicklertest.zpass"
        self.passfile.parent.mkdir()
        self.passfile.write_bytes(self.good)
        self.enterContext(patch.multiple(service, CONFIG=self.home / "missing", USER=os.geteuid(),
                                         HOME=self.home, _developer=False))
        self.enterContext(patch.object(games, "PUBLIC", self.pub))
        self.enterContext(patch.object(games.usb_games, "_mounted", self.mount))
        self.enterContext(patch.object(service.http.client, "HTTPSConnection", side_effect=AssertionError))

    @contextmanager
    def mount(self):
        fd = os.open(self.home, games.downloads.DIR)
        try:
            yield fd, None
        finally:
            os.close(fd)

    def call(self, action="usb-test", **args):
        return service.handle(dict(action="premium-" + action, **args))

    def test_explicit_and_session_only(self):
        self.assertFalse(self.call("status")["active"])
        self.assertTrue(self.call()["developer"])
        self.passfile.unlink()
        self.assertTrue(self.call("status")["active"])
        self.assertFalse(self.call("stop-test")["active"])
        self.assertFalse(self.call()["ok"])
        self.assertFalse(self.call("status")["active"])
        self.assertEqual(list(self.home.iterdir()), [self.passfile.parent])

    def test_wrong_version_tampering_links_and_untrusted_arguments(self):
        with patch.object(slots, "VERSION", "0.0.0"):
            self.assertFalse(self.call()["ok"])
        self.assertFalse(self.call(path=str(self.passfile))["ok"])
        for bad in (b"", self.good[:-1], self.good + b"x", self.good[::-1]):
            self.passfile.write_bytes(bad)
            self.assertFalse(self.call()["ok"])
        self.passfile.unlink()
        outside = self.home / "outside"
        outside.write_bytes(self.good)
        self.passfile.symlink_to(outside)
        self.assertFalse(self.call()["ok"])
        self.assertFalse(self.call("status")["active"])

    def test_configured_store_refuses_preview(self):
        with patch.object(service, "_config", return_value=("example.invalid", "key")), \
                patch.object(service, "_usb_preview", side_effect=AssertionError):
            self.assertFalse(self.call()["ok"])
        self.assertFalse(self.call("status")["active"])

    def test_actionable_usb_errors_without_activation(self):
        with patch.object(games.usb_games, "_mounted", side_effect=FileNotFoundError):
            self.assertIn("USB-Spielespeicher", self.call()["error"])
        with patch.object(slots, "VERSION", "0.0.0"):
            self.assertIn("Signatur passt nicht zu GALAXIO 0.0.0", self.call()["error"])
        with patch.object(service.subprocess, "run", side_effect=OSError):
            self.assertIn("Signaturprüfung", self.call()["error"])
        self.passfile.write_bytes(self.good[:-1])
        self.assertIn("unvollständig", self.call()["error"])
        self.passfile.unlink()
        self.assertIn("ZOCKO-Entwicklertest.zpass", self.call()["error"])
        self.assertFalse(self.call("status")["active"])


if __name__ == "__main__":
    unittest.main()
