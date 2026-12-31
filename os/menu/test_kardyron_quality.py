"""Regression coverage for optional graphics in free KARDYRON releases."""
from contextlib import contextmanager
import hashlib
import io
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import zipfile

sys.path.append(str(Path(__file__).resolve().parents[1]))
import native_games as store
import premium_service
import studio_games as games

QUALITY = "ZOCKO_KARDYRON_QUALITY"
ARCH = "aarch64"
KEY = "zg-kardyron"


def release():
    # Minimal ELF header for the architecture check. No code is run.
    data = b"\x7fELF\x02\x01" + bytes(10) + b"\x03\0\xb7\0" + bytes(44)
    payload = io.BytesIO()
    with zipfile.ZipFile(payload, "w") as archive:
        info = zipfile.ZipInfo("KARDYRON")
        info.external_attr = 0o100700 << 16
        archive.writestr(info, data)
    raw = payload.getvalue()
    meta = dict(id="kardyron", name="KARDYRON", version="1.0.1", runtime="godot",
                arch=ARCH, access="free", channel="release", entry="KARDYRON",
                size=len(data), payload_size=len(raw), payload_sha256=hashlib.sha256(raw).hexdigest(),
                files=[dict(path="KARDYRON", size=len(data), executable=True,
                            sha256=hashlib.sha256(data).hexdigest())])
    games.fmt.validate(meta)
    return meta, raw


class Graphics(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.base = self.home / "games" / ARCH
        self.base.mkdir(parents=True)
        self.root = self.base / KEY
        self.meta, self.raw = release()
        kiosk = SimpleNamespace(**vars(os))
        kiosk.getuid = kiosk.geteuid = lambda: 1000
        kiosk.uname = lambda: SimpleNamespace(machine=ARCH)
        self.enterContext(patch.multiple(store, os=kiosk, STORE=self.base.parent, HOME=self.home))
        self.enterContext(patch.dict(os.environ, {QUALITY: "1"}))
        self.enterContext(patch.object(games.aschorbit, "godot_environment", return_value={QUALITY: "1"}))
        self.auth = self.enterContext(patch.object(premium_service, "handle"))

    def launch(self, meta):
        argv = games.command(self.root, meta)
        with patch.object(games, "installed", return_value=games.Item("", meta, b"stub")), \
                patch.object(games.fmt, "verify_tree", return_value=True) as verify:
            env = games.launch(argv, None)[1]
            verify.assert_called_once_with(self.root, meta, full=True, with_receipt=True)
            return env

    def test_quality_is_optional_and_rechecked(self):
        for result, enabled in [
            (dict(ok=True, active=True), True), (dict(ok=True, active=False), False),
            (dict(ok=False, active=True), False), (dict(ok=True, active=1), False),
            (dict(ok=True, active=True, developer=True), True), (None, False)
        ]:
            with self.subTest(result=result):
                self.auth.return_value = result
                self.assertEqual(self.launch(self.meta).get(QUALITY), "1" if enabled else None)
                self.auth.assert_called_with({"action": "premium-status"})
        self.auth.side_effect = OSError("offline")
        self.assertNotIn(QUALITY, self.launch(self.meta))

    def test_scope_and_legacy_checks(self):
        for change in (dict(id="other"), dict(version="1.0.0"), dict(entry="Other"),
                       dict(runtime="native")):
            self.assertNotIn(QUALITY, self.launch(dict(self.meta, **change)))
        self.auth.assert_not_called()
        self.auth.return_value = dict(ok=True, active=True, developer=True)
        for change in (dict(channel="dev"), dict(access="premium")):
            self.assertNotIn(QUALITY, self.launch(dict(self.meta, **change)))
        old = games.kardyron.PACKAGES["KARDYRON-1.0.0-ARM64.zip"][1]
        self.auth.return_value = dict(ok=True, active=True, developer=False)
        with self.assertRaises(ValueError):
            self.launch(old)
        self.auth.return_value["developer"] = True
        self.assertNotIn(QUALITY, self.launch(old))

    def test_upgrade_from_private_zip(self):
        # Mock only the removable drive, signature boundary and running process
        # detection. Exercise the real version, hash, installation and save paths.
        receipt = b"local fixture" + bytes(games.fmt.HEADER.size)
        self.root.mkdir(mode=0o700)
        old = games.kardyron.PACKAGES["KARDYRON-1.0.0-ARM64.zip"][0]
        marker = self.root / games.RECEIPT
        marker.write_bytes(old)
        marker.chmod(0o600)
        save = self.home / ".local/share/ZOCKO/Saves/kardyron"
        save.mkdir(parents=True)
        (save / "slot").write_text("17")
        stick = self.home / "stick"
        stick.mkdir()
        (stick / "test.zgame").write_bytes(receipt + self.raw)

        @contextmanager
        def usb():
            fd = os.open(stick, games.downloads.DIR)
            try:
                yield fd
            finally:
                os.close(fd)

        def header(stream, key):
            self.assertEqual(stream.read(len(receipt)), receipt)
            return self.meta, receipt

        self.enterContext(patch.object(games, "directory", usb))
        self.enterContext(patch.object(games, "trusted_key", return_value=True))
        self.enterContext(patch.object(games, "running", return_value=False))
        self.enterContext(patch.object(games.fmt, "read_header", side_effect=header))
        self.enterContext(patch.object(games.fmt, "read_receipt", return_value=self.meta))
        self.auth.return_value = dict(ok=True, active=False)
        products, errors = games.catalogue(self.base, ARCH, {}, store.Game)
        self.assertEqual(errors, [])
        self.assertEqual(list(products), [KEY])
        game = products[KEY].distribution
        fields, reason = game.status(self.home, self.root, ARCH)
        self.assertFalse(reason or fields["premiumRequired"] or fields["developerRequired"])
        self.assertTrue(fields["freeGame"] and fields["updateAvailable"] and fields["entitled"])
        stage = self.base / "new"
        stage.mkdir()
        game.install(self.home, stage, ARCH, lambda: None, lambda *_: None)
        self.assertTrue(game.valid(stage, ARCH, 183))
        game.publish(stage, self.root, ARCH)
        self.auth.assert_not_called()
        argv = games.command(self.root, self.meta)
        self.assertIn("--pi", argv)
        cwd, env = games.launch(argv, None)
        self.assertEqual(cwd, self.root)
        self.assertNotIn(QUALITY, env)
        self.assertEqual(env["ZOCKO_GAME_ID"], self.meta["id"])
        self.assertEqual(env["ZOCKO_GAME_VERSION"], self.meta["version"])
        self.assertEqual(Path(env["ZOCKO_SAVE_DIR"]), save)
        self.assertEqual((save / "slot").read_text(), "17")
        self.auth.reset_mock()
        (self.root / "KARDYRON").write_bytes(b"damaged")
        with self.assertRaises(ValueError):
            games.launch(argv, None)
        self.auth.assert_not_called()


if __name__ == "__main__":
    unittest.main()
