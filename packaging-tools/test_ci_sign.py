"""Offline checks with two disposable identities. No repository write or upload."""
import base64
import hashlib
import importlib.util
import io
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

script = Path(__file__).with_name("ci-sign.py").resolve()
spec = importlib.util.spec_from_file_location("ci_sign", script)
ci = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ci)


def backup(entries):
    data = io.BytesIO()
    with ZipFile(data, "w") as archive:
        for name, payload in entries.items():
            archive.writestr(name, payload)
    return base64.b64encode(data.getvalue()).decode("ascii")


class Signing(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.root = Path(temp.name)
        password = cls.root / "pass"
        cls.password = secrets.token_hex(32)
        password.write_text(cls.password + "\n")
        key = cls.root / "update.encrypted.pem"
        cls.public = cls.root / "public"
        ci.run("openssl", "genpkey", "-quiet", "-algorithm", "RSA", "-aes-256-cbc",
               "-pass", "file:" + str(password), "-out", key)
        ci.run("openssl", "pkey", "-in", key, "-passin", "file:" + str(password),
               "-pubout", "-out", cls.public)
        store = cls.root / "zocko.p12"
        args = ["-storetype", "PKCS12", "-alias", "zocko", "-keystore", store,
                "-storepass:file", password]
        ci.run("keytool", "-genkeypair", *args, "-keyalg", "RSA", "-dname", "CN=CI Fixture")
        cls.cert = hashlib.sha256(ci.run("keytool", "-exportcert", *args)).hexdigest()
        cls.encoded = backup({store.name: store.read_bytes(), key.name: key.read_bytes(),
                              "../must-not-be-written": b"ignored", "cert.sha256": b"ignored"})

    def test_validate_both_pins_and_clear_files(self):
        old = os.umask(0o077)
        self.addCleanup(os.umask, old)
        checked = []
        validate = ci.validate

        def check(work):
            checked.append(work)
            self.assertFalse((work.parent / "must-not-be-written").exists())
            self.assertEqual({p.name for p in work.iterdir()},
                             {"zocko.p12", "update.encrypted.pem", "password"})
            self.assertNotIn(ci.ARCHIVE, os.environ)
            self.assertNotIn(ci.PASSWORD, os.environ)
            validate(work)

        with patch.object(ci, "CERT", self.cert), patch.object(ci.publish, "PUBLIC", self.public), \
                patch.dict(os.environ, {ci.ARCHIVE: self.encoded, ci.PASSWORD: self.password+"\n"}), \
                patch.object(sys, "argv", [str(script), "--check-keys"]), \
                patch.object(ci, "validate", check):
            ci.main()
        self.assertEqual(len(checked), 1)
        self.assertFalse(checked[0].exists())

    def test_wrong_cert_or_update_key(self):
        with tempfile.TemporaryDirectory() as work:
            ci.unpack(Path(work), self.encoded, self.password)
            with self.assertRaisesRegex(ValueError, "APK certificate"):
                ci.validate(Path(work))
            with patch.object(ci, "CERT", self.cert), self.assertRaisesRegex(ValueError, "update key"):
                ci.validate(Path(work))

    def test_no_secret_in_logs_or_child_process(self):
        fake = {ci.ARCHIVE: self.encoded, ci.PASSWORD: "wrong-" + self.password}
        with patch.dict(os.environ, fake):
            self.assertEqual(b"0\n", ci.run(sys.executable, "-c",
                             "import os;print(sum(k.startswith('ZOCKO_') for k in os.environ))"))
            result = subprocess.run([sys.executable, "-I", "-B", script, "--check-keys"],
                                    capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        for value in (self.encoded, self.password):
            self.assertNotIn(value, result.stdout + result.stderr)

    def test_only_exact_package_set(self):
        version, code = ci.publish.version()
        names, _ = ci.publish.names(version)
        with tempfile.TemporaryDirectory() as tmp, patch.object(ci, "DIST", Path(tmp)):
            for name in names:
                (ci.DIST / name).write_bytes(b"fixture")
            self.assertEqual(ci.inputs(), (version, code))
            extra = ci.DIST / "password"
            extra.write_bytes(b"unused")
            with self.assertRaises(ValueError):
                ci.inputs()
            extra.unlink()
            path = ci.DIST / names[0]
            path.unlink()
            path.symlink_to(names[1])
            with self.assertRaises(ValueError):
                ci.inputs()


if __name__ == "__main__":
    unittest.main()
