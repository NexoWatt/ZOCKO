"""Install a real signed ZIP into an isolated account. No network or root."""
from io import BytesIO
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch
from zipfile import ZipFile

import secureupdate


class SignedUpdates(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name)

    def test_bad_redirect_is_rejected_before_connection(self):
        with patch.object(secureupdate, "HTTPSConnection") as factory:
            reply = factory.return_value.getresponse.return_value.__enter__.return_value
            reply.status = 302
            for value in ["http://release-assets.githubusercontent.com/file",
                          "https://objects.githubusercontent.com@bad.example/file",
                          "https://github.com.evil.example/file", "https://127.0.0.1/file"]:
                factory.reset_mock()
                reply.getheader.return_value = value
                with self.assertRaises(secureupdate.UpdateError):
                    secureupdate.fetch("https://github.com/file", self.work/"tmp", 100, time.monotonic()+5)
                factory.assert_called_once_with("github.com", timeout=20)

    def test_truncation_or_overflow_is_fatal(self):
        with self.assertRaises(secureupdate.UpdateError):
            secureupdate.copy_limited(BytesIO(b"a"*12), self.work/"oversized", 11, time.monotonic()+5)
        with self.assertRaises(secureupdate.UpdateError):
            secureupdate.copy_limited(BytesIO(), self.work/"empty", 1, time.monotonic()+5)
        with self.assertRaises(TimeoutError):
            secureupdate.copy_limited(BytesIO(b"x"), self.work/"timeout", 1, time.monotonic()-1)

    @unittest.skipUnless(shutil.which("openssl"), "OpenSSL required")
    def test_install_signature_version_and_origin(self):
        version = "1.2.3"
        package = self.work/"update.zip"
        marker = self.work/"installed"
        with ZipFile(package, "w") as archive:
            archive.writestr("__main__.py", f'from pathlib import Path\nPath({str(marker)!r}).touch()')
            archive.writestr("linux/launcher.py", f'VERSION = "{version}"')
        private, public = self.work/"private", self.work/"public"
        signature = self.work/"signature"
        subprocess.run(["openssl", "genpkey", "-algorithm", "RSA", "-pkeyopt", "rsa_keygen_bits:2048",
                        "-out", private], check=True, stderr=subprocess.DEVNULL)
        subprocess.run(["openssl", "pkey", "-in", private, "-pubout", "-out", public], check=True)
        subprocess.run(["openssl", "dgst", "-sha256", "-sign", private, "-out", signature, package], check=True)

        def fetch(url, target, *args):
            shutil.copyfile(signature if url.endswith(".sig") else package, target)

        url = "https://github.com/NexoWatt/ZOCKO/releases/download/v1.2.3/ZOCKO-1.2.3.zip"
        with patch.object(secureupdate, "fetch", fetch), patch.object(secureupdate, "KEY", public):
            for bad in [("1.2.4", url.replace("1.2.3", "1.2.4")),
                        ("1.2.3", url.replace("github.com", "example.com"))]:
                with self.assertRaises(secureupdate.UpdateError):
                    secureupdate.install("ZIP", *bad, lambda message: None)
                self.assertFalse(marker.exists())
            secureupdate.install("ZIP", version, url, lambda message: None)
            self.assertTrue(marker.exists())
            marker.unlink()
            with package.open("ab") as out:
                out.write(b'tampered')
            with self.assertRaisesRegex(secureupdate.UpdateError, "Signatur"):
                secureupdate.install("ZIP", version, url, lambda message: None)
            self.assertFalse(marker.exists())

    @unittest.skipIf(os.getuid() == 0, "Installer must run without root")
    def test_standalone_zip_preserves_profile(self):
        root = Path(__file__).resolve().parents[1]
        if not (root/"web/index.html").is_file() or not (root/"packaging-tools/linux_zip.py").is_file():
            self.skipTest("Desktop release build not present")
        subprocess.run([sys.executable, "-B", str(root/"packaging-tools/linux_zip.py"), str(self.work)],
                       check=True, stdout=subprocess.DEVNULL)
        package, = self.work.glob("ZOCKO-*.zip")
        env = dict(os.environ, HOME=str(self.work), XDG_CONFIG_HOME=str(self.work/".config"))
        argv = [sys.executable, "-I", str(package)]
        subprocess.run(argv+["--autostart"], env=env, check=True, stdout=subprocess.DEVNULL)
        profile = self.work/".local/share/zocko-profile"
        profile.mkdir()
        (profile/"prefs").write_text("keep")
        subprocess.run(argv, env=env, check=True, stdout=subprocess.DEVNULL)
        self.assertTrue((self.work/".config/autostart/zocko.desktop").is_file())
        self.assertEqual((profile/"prefs").read_text(), "keep")
        for name in ("update-public.pem", "secureupdate.py", "launcher.py"):
            self.assertEqual((self.work/".local/share/zocko/linux"/name).read_bytes(), (root/"linux"/name).read_bytes())


if __name__ == "__main__":
    unittest.main()
