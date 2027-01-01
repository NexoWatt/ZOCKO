"""Offline regression tests for the ASCHORBIT store entry, without game assets."""
from contextlib import contextmanager
import fcntl
import hashlib
import io
import json
import os
from pathlib import Path
import stat
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import zipfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.extend([str(ROOT / "linux"), str(ROOT / "os/steam")])
import aschorbit as game
import native_games as store
import premium_service
import zocko_os
import video_driver as driver


class AschorbitUSB(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.usb = self.home / "stick/ROMs"
        self.connected = True
        # Simulate the kiosk's request credentials only. File ownership checks
        # in aschorbit must still see the real UID of this unprivileged CI job.
        kiosk = SimpleNamespace(**vars(os))
        kiosk.getuid = kiosk.geteuid = lambda: 1000
        kiosk.uname = lambda: SimpleNamespace(machine=self.arch)
        self.enterContext(patch.multiple(store, os=kiosk, HOME=self.home,
            STORE=self.home / ".local/share/zocko-native", _cancel=threading.Event(),
            _state=dict(busy=False, current="", progress=0, message="")))
        self.enterContext(patch.dict(store.GAMES, {"aschorbit": store.GAMES["aschorbit"]}, clear=True))
        self.enterContext(patch.object(store.shutil, "disk_usage", return_value=SimpleNamespace(free=512 << 20)))
        self.enterContext(patch.object(game.usb_games, "_mounted", self.mount))
        self.enterContext(patch.dict(game.PACKAGES))
        self.enterContext(patch.dict(game.FILES))
        self.launch = self.enterContext(patch.object(zocko_os, "launch_native"))
        self.premium = self.enterContext(patch.object(premium_service, "handle",
            return_value={"ok": True, "active": True}))

    @contextmanager
    def mount(self):
        if not self.connected:
            raise FileNotFoundError()
        fd = os.open(self.usb, game.downloads.DIR)
        try:
            yield fd, None
            if not self.connected:
                raise OSError("USB detached during read")
        finally:
            os.close(fd)

    def fixture(self, arch, corrupt=False):
        self.arch = arch
        self.target = store.STORE / arch / "aschorbit"
        elf = b"\x7fELF\x02\x01" + bytes(12) + store.MACHINES[arch].to_bytes(2, "little")
        payload = {name: name.encode() for name in game.FILES[arch]}
        payload[game.LAUNCHER] = elf
        stream = io.BytesIO()
        with zipfile.ZipFile(stream, "w") as archive:
            for name, content in payload.items():
                entry = zipfile.ZipInfo(game.PREFIX + "/" + name)
                entry.external_attr = (stat.S_IFREG | 0o644) << 16
                archive.writestr(entry, content)
        data = stream.getvalue()
        self.path = self.usb / game.FOLDER / game.PACKAGES[arch].name
        self.path.parent.mkdir(parents=True)
        self.path.write_bytes(b"!" + data[1:] if corrupt else data)
        self.path.chmod(0o444)
        self.path.parent.chmod(0o555)
        self.addCleanup(self.path.parent.chmod, 0o755)
        game.FILES[arch] = {k: (len(v), hashlib.sha256(v).hexdigest()) for k, v in payload.items()}
        game.PACKAGES[arch] = game.Package(self.path.name, len(data), hashlib.sha256(data).hexdigest())
        return data

    def request(self, action, **kwargs):
        data = {"action": "native-" + action, "id": "aschorbit"}
        if action in ("install", "remove"):
            data["confirm"] = "yes"
        return store.request({**data, **kwargs})

    def change(self, action, expected=100):
        result = self.request(action)
        self.assertTrue(result["ok"], result.get("error"))
        deadline = time.monotonic() + 10
        while result["busy"] and time.monotonic() < deadline:
            time.sleep(.01)
            result = store.request({"action": "native-status"})
        self.assertFalse(result["busy"])
        self.assertEqual(result["progress"], expected, result["message"])
        self.assertFalse(self.target.with_suffix(".partial").exists())

    def roundtrip(self, arch):
        data = self.fixture(arch)
        self.premium.return_value["active"] = False
        for action in ("install", "play"):
            self.assertFalse(self.request(action)["ok"])
        self.assertFalse(self.request("install", entitled=True)["ok"])
        self.assertFalse(self.target.exists())
        self.launch.assert_not_called()
        self.premium.return_value["active"] = True
        self.assertFalse(self.request("install", confirm="download")["ok"])
        with game._source(self.home, game.PACKAGES[arch]) as src:
            self.assertEqual(fcntl.fcntl(src, fcntl.F_GETFL) & os.O_ACCMODE, os.O_RDONLY)
        self.change("install")
        self.assertEqual(self.path.read_bytes(), data)
        self.connected = False
        self.assertTrue(self.request("play")["ok"])
        self.launch.assert_called_once_with(game.command(self.target, arch), session_id="zlocal:native:aschorbit")
        profile = self.home / ".local/share/ZOCKO/Aschorbit"
        (profile / "Messungen").mkdir(parents=True)
        report = dict(architektur="arm64" if arch == "aarch64" else arch, grafik="Mesa", szene="Arena",
                      lastprofil="Brandherz", gegner=24, sekunden=20, bilder=600, fps=30, p95_ms=38, ueber_50_ms=2)
        files = {"vela.json": '{"level":1}', "leistungstest.json": json.dumps(report),
                 "Messungen/ASCHORBIT-test.json": json.dumps(report)}
        for name, content in files.items():
            (profile / name).write_text(content)
        self.premium.return_value["active"] = False
        self.assertFalse(self.request("play")["ok"])
        self.launch.assert_called_once()
        self.change("remove")
        self.assertFalse(self.target.exists())
        for name, content in files.items():
            self.assertEqual((profile / name).read_text(), content)
        self.assertIn("Boss-Stresstest", store.request({"action": "native-status"})["games"][0]["lastArena"])

    def test_pi(self):
        self.roundtrip("aarch64")

    def test_pc(self):
        self.roundtrip("x86_64")

    def test_portable_launch_is_temporary(self):
        data = self.fixture("aarch64")
        with patch.object(game, "PORTABLE", self.home / "aschorbit-usb"):
            self.assertTrue(self.request("play")["ok"])
            self.launch.assert_called_once_with(game.command(game.PORTABLE, self.arch),
                                                session_id="zlocal:native:aschorbit")
            with game._volatile(self.home, self.arch) as temporary:
                self.assertTrue(game.valid(temporary, self.arch, store.MACHINES[self.arch], full=True))
            self.assertFalse(temporary.exists())
        self.assertFalse(self.target.exists())
        self.assertEqual(self.path.read_bytes(), data)

    def test_no_local_fallback_and_unplug_during_copy(self):
        data = self.fixture("aarch64")
        local = self.home / game.FOLDER / self.path.name
        local.parent.mkdir()
        local.write_bytes(data)
        self.connected = False
        self.assertFalse(self.request("install")["ok"])
        self.assertFalse(self.request("play")["ok"])
        self.connected = True
        with patch.object(store, "_progress", side_effect=lambda *_: setattr(self, "connected", False)):
            self.change("install", expected=0)
        self.assertFalse(self.target.exists())
        self.launch.assert_not_called()

    def test_only_exact_pi_launch_uses_the_selected_driver(self):
        from contextlib import nullcontext
        self.fixture("aarch64")
        self.enterContext(patch.multiple(driver, supported=lambda:True, available=lambda:True,
            _lock=lambda:nullcontext(9), _load=lambda fd:{"mode":"once"}))
        saved = self.enterContext(patch.object(driver, "_save"))
        base = dict(LD_LIBRARY_PATH=str(driver.RETRO), LIBGL_DRIVERS_PATH=str(driver.RETRO/"dri"),
                    ZOCKO_ORBIT_SESSION="8", DISPLAY=":0")
        for directory in (game.PORTABLE, self.target):
            command = game.command(directory, "aarch64")
            self.assertFalse(driver.prepare({}, command))
            self.assertFalse(driver.prepare(dict(base), command + ["--check"]))
            self.assertFalse(driver.prepare(dict(base), game.command(directory,"x86_64")))
            self.assertFalse(driver.prepare(dict(base), game.command(self.home,"aarch64")))
            saved.assert_not_called()
            child = dict(base)
            self.assertTrue(driver.prepare(child, command))
            saved.assert_called_once_with(9,"stock",reason="",pending="")
            saved.reset_mock()
            self.assertEqual(child["ZOCKO_ORBIT_SESSION"],"8")
            self.assertEqual(child["LD_LIBRARY_PATH"],f"{driver.BUNDLE}:{driver.RETRO}")
            self.assertEqual(child["LIBGL_DRIVERS_PATH"],str(driver.BUNDLE/"dri"))
            with patch.object(driver, "_load", return_value={"mode":"stock"}):
                child=dict(base)
                self.assertFalse(driver.prepare(child,command))
                self.assertEqual(child,base)
                saved.assert_not_called()

    def test_corrupt_same_size(self):
        self.fixture("x86_64", corrupt=True)
        self.change("install", expected=0)
        self.assertFalse(self.target.exists())
        self.launch.assert_not_called()


if __name__ == "__main__":
    unittest.main()
