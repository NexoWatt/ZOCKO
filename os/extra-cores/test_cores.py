"""Offline unit checks. No external files or running emulators required."""
from contextlib import ExitStack
import hashlib
import io
import json
from pathlib import Path
import tempfile
import threading
import time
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
                        {"action":"cores-repair"}, {"action":"cores-repair","confirm":"yes","online":True},
                        {"action":"cores-install","confirm":True}, {"action":"cores-custom"}):
                self.assertFalse(z.manager.request(req)["ok"])
        self.assertRaises(ValueError, z.filename, "../traversal")
        self.assertRaises(ValueError, z.check_format, "play", ".bin")
        self.assertRaises(ValueError, z.check_format, "citra", ".cxi")
        z.check_format("play", ".ELF")

    def test_kiosk_and_manual_repair_without_network(self):
        names = z.required(self.arch)
        with ExitStack() as stack:
            stack.enter_context(patch.multiple(z, SD=self.root / "Retro", HOME=self.root / "home",
                                               ARCH=self.arch, WRAPPER="/bin/sh", manager=z.Manager()))
            stack.enter_context(patch("sys.argv", ["zocko_cores.py", "--import-sd"]))
            network = stack.enter_context(patch.object(z, "download", side_effect=AssertionError))
            z.main()  # Public image with no archives
            self.assertEqual(z.manager.state()["onCard"], 0)
            self.assertFalse(z.HOME.exists())
            source = z.SD / self.arch
            source.mkdir(parents=True)
            for name in names:
                stack.enter_context(patch.dict(z.PINS[name][self.arch], size=len(self.payload),
                    so_sha256=hashlib.sha256(self.payload).hexdigest()))
                (source / (z.filename(name) + ".zip")).write_bytes(self.archive(self.payload, z.filename(name)).read())
            self.assertEqual(z.manager.state()["onCard"], 13)
            # A missing display library may suppress the progress indicator, but
            # it must not return to the launcher before the files are available.
            with patch("sys.argv", ["zocko_cores.py", "--import-sd", "--show-progress"]), \
                    patch.dict(z.os.environ, DISPLAY=":0"), patch.object(z, "show_import", side_effect=ImportError):
                z.main()
            self.assertFalse(z.manager.busy)
            self.assertEqual(z.manager.progress, (13, 13))
            self.assertEqual(z.manager.state()["missing"], [])
            with patch.object(z, "obtain", wraps=z.obtain) as obtain:
                z.main()
                obtain.assert_not_called()
                dest = z.installed(self.name)
                dest.write_bytes(self.payload[:-1] + b"X")
                z.main()
                self.assertEqual(z.installed(self.name), dest)
                obtain.assert_called_once()

            # A corrupt card entry cannot activate code or trigger a download.
            dest.unlink()
            source_file = source / (z.filename(self.name) + ".zip")
            source_file.write_bytes(self.archive(self.payload[:-1] + b"X").read())
            z.installed(names[-1] if names[-1] != self.name else names[0]).unlink()
            with patch("builtins.print"):
                z.main()
            self.assertFalse(dest.exists())
            self.assertEqual(z.manager.state()["missing"], [z.PINS[self.name]["name"]])
            self.assertEqual(len(z.manager.state()["failed"]), 1)
            source_file.write_bytes(self.archive(self.payload).read())
            state = z.manager.request({"action":"cores-repair", "confirm":"yes"})
            deadline = time.monotonic() + 5
            while state["busy"] and time.monotonic() < deadline:
                time.sleep(0.01)
                state = z.manager.request({"action":"cores-status"})
            self.assertTrue(state["offline"])
            self.assertFalse(state["busy"] or state["failed"] or state["missing"])
            self.assertEqual(z.installed(self.name), dest)
            network.assert_not_called()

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
