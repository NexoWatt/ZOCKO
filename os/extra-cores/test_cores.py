"""Offline unit checks. No external files or running emulators required."""
import hashlib
import io
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
import zipfile

import zocko_cores as z


class Installer(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.name = "play"
        self.arch = "aarch64"
        self.cancel = threading.Event()
        data = b"\x7fELF\x02\x01" + bytes(10) + b"\x03\x00\xb7\x00" + bytes(40)
        self.payload = data
        spec = dict(size=len(data), so_sha256=hashlib.sha256(data).hexdigest())
        patcher = patch.dict(z.PINS[self.name][self.arch], spec)
        patcher.start()
        self.addCleanup(patcher.stop)

    def archive(self, data, name=None):
        stream = io.BytesIO()
        with zipfile.ZipFile(stream, "w") as archive:
            archive.writestr(name or z.filename(self.name), data)
        stream.seek(0)
        return stream

    def test_hash_and_architecture_before_activation(self):
        dest = self.root / "private"
        z.extract(self.archive(self.payload), self.name, self.arch, dest, self.cancel)
        for data, name in [(self.payload[:-1] + b"1", None), (self.payload, "../escape"),
                           (self.payload.replace(b"\xb7", b"\x3e"), None), (self.payload + b"x", None)]:
            with self.assertRaises(ValueError):
                z.extract(self.archive(data, name), self.name, self.arch, dest, self.cancel)
        self.assertEqual((dest / z.filename(self.name)).read_bytes(), self.payload)
        self.assertFalse((self.root / "escape").exists())

    def test_sd_only_and_tamper(self):
        source = self.root / "Retro" / self.arch
        source.mkdir(parents=True)
        (source / (z.filename(self.name) + ".zip")).write_bytes(self.archive(self.payload).read())
        dest = z.target(self.name, self.arch, self.root / "home")
        with patch.object(z, "download", side_effect=AssertionError):
            z.obtain(self.name, self.arch, dest.parent, source.parent, False, self.cancel)
        with (patch.object(z, "WRAPPER", "/bin/sh"), patch.object(z, "ARCH", self.arch),
              patch.object(z, "HOME", self.root / "home"), patch.object(z, "BUNDLED", self.root / "bundle")):
            self.assertEqual(z.installed(self.name), dest)
            dest.write_bytes(self.payload[:-1] + b"X")
            self.assertIsNone(z.installed(self.name))

    def test_allowlist_and_confirmation(self):
        with patch.object(z.manager, "start", side_effect=AssertionError):
            for req in ({"action":"cores-install"}, {"action":"cores-install","confirm":"yes","url":"any"},
                        {"action":"cores-install","confirm":True}, {"action":"cores-custom"}):
                self.assertFalse(z.manager.request(req)["ok"])
        self.assertRaises(ValueError, z.filename, "../traversal")
        self.assertRaises(ValueError, z.check_format, "play", ".bin")
        self.assertRaises(ValueError, z.check_format, "citra", ".cxi")
        z.check_format("play", ".ELF")

    def test_profiles(self):
        systems = json.loads((z.BASE.parents[1] / "linux/catalog.json").read_text())["systems"]
        self.assertEqual(len(systems), 56)
        self.assertEqual(len(z.SYSTEMS), 21)
        for row in systems:
            if row["id"] in z.SYSTEMS:
                self.assertIn(z.SYSTEMS[row["id"]], row["cores"])
                self.assertIn("retroarch", row["emulators"])
        for arch in ("aarch64", "x86_64"):
            self.assertEqual(len(z.required(arch)), 13)
            for name in z.PINS:
                info = z.PINS[name][arch]
                self.assertEqual(info["url"], "https://buildbot.libretro.com/nightly/linux/" + arch +
                                 "/latest/" + z.filename(name) + ".zip")
                self.assertRegex(info["so_sha256"], "^[a-f0-9]{64}$")
                self.assertTrue(0 < info["size"] < 200 * 1024**2)


if __name__ == "__main__":
    unittest.main()
