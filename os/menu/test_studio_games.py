"""Integration with the native store, without a network or a physical USB mount."""
from contextlib import contextmanager
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.extend([str(ROOT / "linux"), str(ROOT / "os/steam"), str(ROOT / "os")])
import slots
from test_game_package import cli
import native_games as store
import studio_games as games
import zocko_os
import premium_service

KEY = "zg-windinsel"


class GodotWindow(unittest.TestCase):
    def test_only_matched_pi_games_request_full_hd(self):
        root = Path("/games")
        for game_id, entry, full_hd in (
                ("aschorbit", "ASCHORBIT", True), ("aschorbit-free", "ASCHORBIT", True),
                ("kardyron", "KARDYRON", True), ("kardyron", "other", False),
                ("aschorbit-free", "other", False), ("other", "ASCHORBIT", False),
                ("other", "KARDYRON", False), ("windinsel", "play", False)):
            with self.subTest(game_id=game_id, entry=entry):
                meta = dict(id=game_id, entry=entry, runtime="godot", arch="aarch64")
                argv = games.command(root, meta)
                self.assertEqual(argv, [str(root / entry), "--resolution",
                                        "1920x1080" if full_hd else "1280x720",
                                        "--fullscreen", "--display-driver", "x11",
                                        "--rendering-method", "gl_compatibility",
                                        "--rendering-driver", "opengl3_es",
                                        "--audio-driver", "PulseAudio", "--", "--zocko", "--pi"])
                pc = games.command(root, dict(meta, arch="x86_64"))
                self.assertNotIn("--resolution", pc)
                self.assertNotIn("--pi", pc)
                self.assertIn("opengl3", pc)
                self.assertEqual(games.command(root, dict(meta, runtime="native")), [argv[0]])


class USB(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory(dir="/tmp", prefix="zg-check-")
        cls.addClassCleanup(temp.cleanup)
        base = Path(temp.name)
        cls.pub = base / "pub.pem"
        private = base / "key.pem"
        cli("keygen", "--private", private, "--public", cls.pub)
        src = base / "export"
        src.mkdir()
        (src / "play").write_text('#!/bin/sh\nexit 0\n')
        cls.files = {}
        for tag, version, arch, channel, access in [
            ("old", "1.0.0", "x86_64", "dev", "free"),
            ("new", "1.10.0", "x86_64", "dev", "free"),
            ("duplicate", "1.10.0", "x86_64", "dev", "free"),
            ("other", "1.9.9", "x86_64", "dev", "free"),
            ("arm", "2.0.0", "aarch64", "dev", "free"),
            ("trial", "1.11.0", "x86_64", "dev", "premium"),
            ("free", "2.0.0", "x86_64", "release", "free"),
            ("pro", "3.0.0", "x86_64", "release", "premium")]:
            (src / "data").write_text(tag)
            file = base / (tag + ".zgame")
            cli("pack", "--id", "windinsel", "--name", "Windinsel", "--version", version,
                "--arch", arch, "--access", access, "--runtime", "script", "--channel", channel,
                "--entry", "play", "--private", private, "--source", src, "--out", file)
            cls.files[tag] = file.read_bytes()

    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.stick = self.home / "stick/ROMs"
        self.usb = self.stick / "ZOCKO-Spiele"
        self.usb.mkdir(parents=True)
        self.file = self.usb / "Windinsel.zgame"
        self.online = True
        kiosk = SimpleNamespace(**vars(os))
        kiosk.getuid = kiosk.geteuid = lambda: 1000
        kiosk.uname = lambda: SimpleNamespace(machine="x86_64")
        self.enterContext(patch.multiple(store, os=kiosk, HOME=self.home, STORE=self.home / "store",
            _cancel=threading.Event(), _state=dict(busy=False, current="", progress=0, message="")))
        self.enterContext(patch.dict(store.GAMES, {}, clear=True))
        self.enterContext(patch.object(games, "PUBLIC", self.pub))
        self.enterContext(patch.object(games.usb_games, "_mounted", self.mount))
        self.space = self.enterContext(patch.object(store.shutil, "disk_usage",
                                                    return_value=SimpleNamespace(free=2048 << 20)))
        self.auth = self.enterContext(patch.object(premium_service, "handle",
            return_value=dict(ok=True, active=True, developer=True)))
        self.root = store.STORE / "x86_64" / KEY
        self.save = self.home / ".local/share/ZOCKO/Saves/windinsel"
        self.media("old")

    @contextmanager
    def mount(self):
        if not self.online:
            raise OSError("removed")
        fd = os.open(self.stick, games.downloads.DIR)
        try:
            yield fd, None
            if not self.online:
                raise OSError("removed")
        finally:
            os.close(fd)

    def media(self, tag):
        self.file.write_bytes(self.files[tag])

    def status(self):
        reply = store.request(dict(action="native-status"))
        self.assertTrue(reply["ok"], reply)
        return reply

    def entry(self):
        return self.status()["games"][0]

    def submit(self, token=None):
        return store.request(dict(action="native-install", id=KEY, confirm="yes",
            token=self.entry()["packageToken"] if token is None else token))

    def done(self, success=True):
        end = time.monotonic() + 10
        while store._state["busy"] and time.monotonic() < end:
            time.sleep(.005)
        self.assertFalse(store._state["busy"])
        self.assertEqual(store._state["progress"], 100 if success else 0, store._state)
        self.assertFalse(self.root.with_suffix(".partial").exists())

    def first(self):
        self.assertTrue(self.submit()["ok"])
        self.done()
        self.assertEqual(self.entry()["installedVersion"], "1.0.0")

    def test_confirm_install_play_update_and_remove_keep_saves(self):
        self.first()
        self.online = False
        self.assertTrue(self.entry()["installed"])
        self.assertFalse(self.entry()["packageAvailable"])
        with tempfile.TemporaryFile() as session:
            cwd, env = games.launch([str(self.root / "play")], session)
        self.assertEqual(cwd, self.root)
        self.assertEqual(env["ZOCKO_SAVE_DIR"], str(self.save))
        (self.save / "slot").write_text("Kapitel 7")
        self.online = True
        self.media("new")
        self.assertTrue(self.entry()["updateAvailable"])
        self.assertTrue(self.submit()["ok"])
        self.done()
        self.assertEqual((self.root / "data").read_text(), "new")
        self.assertEqual(self.entry()["installedVersion"], "1.10.0")
        self.assertFalse(self.submit()["ok"])
        self.online = False
        self.assertTrue(store.request(dict(action="native-remove", id=KEY, confirm="yes"))["ok"])
        self.done()
        self.assertFalse(self.root.exists())
        self.assertEqual((self.save / "slot").read_text(), "Kapitel 7")

    @patch.object(slots, "VERSION", "0.12.36")
    def test_session_authorisation_for_install_and_launch(self):
        self.auth.return_value = dict(ok=True, active=True)
        self.assertFalse(self.submit()["ok"])
        self.auth.return_value["developer"] = True
        self.first()
        self.auth.return_value["developer"] = False
        self.assertFalse(store.request(dict(action="native-play", id=KEY))["ok"])
        with self.assertRaises(ValueError):
            games.launch([str(self.root / "play")], None)

    @patch.object(slots, "VERSION", "0.12.32")
    def test_signed_beta_game_only_no_global_premium(self):
        self.auth.return_value = dict(ok=True, active=False)
        self.first()
        self.media("trial")
        entry = self.entry()
        self.assertTrue(entry["freeGame"] and entry["entitled"] and entry["freeTest"])
        self.assertFalse(entry["developerRequired"] or entry["premiumRequired"])
        self.assertTrue(self.submit()["ok"])
        self.done()
        self.online = False
        with tempfile.TemporaryFile() as session:
            cwd, _ = games.launch([str(self.root / "play")], session)
        self.assertEqual(cwd, self.root)
        self.auth.assert_not_called()
        (self.save / "slot").write_text("Kapitel 7")
        with patch.object(slots, "VERSION", "0.12.36"):
            self.assertFalse(self.entry()["entitled"])
            with self.assertRaises(ValueError):
                games.launch([str(self.root / "play")], None)
            self.online = True
            self.media("pro")
            self.assertFalse(self.submit()["ok"])
            self.auth.return_value["active"] = True
            self.assertTrue(self.submit()["ok"])
            self.done()
        self.auth.return_value["active"] = False
        self.assertFalse(self.entry()["entitled"])
        self.assertTrue(self.entry()["premiumRequired"])
        self.assertFalse(self.entry()["freeTest"])
        with self.assertRaises(ValueError):
            games.launch([str(self.root / "play")], None)
        self.assertEqual((self.save / "slot").read_text(), "Kapitel 7")

    def test_release_channel_is_independent(self):
        self.auth.return_value = dict(ok=True, active=False)
        self.media("free")
        self.assertTrue(self.submit()["ok"])
        self.done()
        self.media("pro")
        self.assertFalse(self.entry()["updateAvailable"])
        self.assertTrue(self.entry()["entitled"])
        self.auth.return_value["active"] = True
        self.assertTrue(self.entry()["updateAvailable"])

    def test_device_selection_numeric_version_and_conflict(self):
        self.media("arm")
        self.assertFalse(self.status()["games"])
        for tag in ("new", "old", "other"):
            (self.usb / (tag + ".zgame")).write_bytes(self.files[tag])
        self.assertEqual(self.entry()["version"], "1.10.0")
        self.media("duplicate")
        self.assertFalse(self.status()["games"])
        self.assertTrue(self.status()["usbErrors"])

    def test_stale_selection_or_forged_action(self):
        pending = self.entry()["packageToken"]
        self.media("new")
        self.assertFalse(self.submit(pending)["ok"])
        self.assertFalse(self.submit("0" * 64)["ok"])
        self.assertFalse(store.request(dict(action="native-install", id=KEY, confirm="yes"))["ok"])
        self.assertFalse(store.request(dict(action="native-install", id=KEY, confirm="download"))["ok"])
        self.assertFalse(store.request(dict(action="native-play", id="../play"))["ok"])
        pending = self.entry()["packageToken"]
        self.online = False
        self.assertFalse(self.submit(pending)["ok"])
        self.assertFalse(self.root.exists())

    def test_downgrade_and_changed_same_version(self):
        self.media("new")
        self.assertTrue(self.submit()["ok"])
        self.done()
        for tag in ("old", "duplicate"):
            self.media(tag)
            self.assertFalse(self.entry()["packageAvailable"])
            self.assertTrue(self.status()["usbErrors"])
            self.assertEqual((self.root / "data").read_text(), "new")

    def test_damage_in_transit(self):
        self.first()
        self.media("new")
        token = self.entry()["packageToken"]
        raw = bytearray(self.file.read_bytes())
        raw[-1] ^= 1
        self.file.write_bytes(raw)
        self.assertTrue(self.submit(token)["ok"])
        self.done(False)
        self.assertEqual((self.root / "data").read_text(), "old")
        raw[33] ^= 1
        self.file.write_bytes(raw)
        self.assertTrue(self.status()["usbErrors"])
        self.assertFalse(self.submit(token)["ok"])

    def test_recover_corrupt_receipt_requires_explicit_remove(self):
        self.first()
        (self.root / games.RECEIPT).write_bytes(b"damaged")
        self.assertFalse(self.entry()["installed"])
        self.assertTrue(self.entry()["removable"])
        self.assertFalse(self.submit()["ok"])
        self.assertFalse(store.request(dict(action="native-play", id=KEY))["ok"])
        self.assertTrue(store.request(dict(action="native-remove", id=KEY, confirm="yes"))["ok"])
        self.done()
        self.first()

    def test_no_trust_key_or_link(self):
        with patch.object(games, "PUBLIC", self.home / "missing"):
            self.assertTrue(self.status()["usbErrors"])
            self.assertFalse(self.status()["games"])
        self.file.rename(self.home / "outside")
        self.file.symlink_to(self.home / "outside")
        self.assertFalse(self.status()["games"])

    def test_no_space_and_already_running(self):
        self.first()
        self.media("new")
        self.space.return_value.free = 0
        self.assertFalse(self.submit()["ok"])
        self.assertTrue(self.entry()["installed"])
        self.space.return_value.free = 2048 << 20
        with patch.object(games, "running", return_value=True):
            self.assertFalse(self.submit()["ok"])
            self.assertFalse(store.request(dict(action="native-remove", id=KEY, confirm="yes"))["ok"])

    def test_cancel_after_extraction_preserves_original(self):
        self.first()
        self.media("new")
        def stop(*args):
            store._cancel.set()
            store._check()
        with patch.object(games, "sync_files", side_effect=stop):
            self.assertTrue(self.submit()["ok"])
            self.done(False)
        self.assertEqual((self.root / "data").read_text(), "old")

    def test_detach_while_reading_and_failed_exchange(self):
        self.first()
        self.media("new")
        extract = games.fmt.extract
        def drop(*args):
            extract(*args)
            self.online = False
        with patch.object(games.fmt, "extract", side_effect=drop):
            self.assertTrue(self.submit()["ok"])
            self.done(False)
        self.online = True
        with patch.object(games.ctypes, "CDLL", return_value=SimpleNamespace()):
            self.assertTrue(self.submit()["ok"])
            self.done(False)
        self.assertEqual((self.root / "data").read_text(), "old")

    def test_untrusted_arguments_and_local_change_refused_on_spawn(self):
        self.first()
        self.online = False
        marker = self.home / "os-id"
        marker.touch()
        argv = [str(self.root / "play")]
        with patch.object(zocko_os, "OS_ID", marker), patch.object(subprocess, "Popen") as run:
            with self.assertRaises(ValueError):
                zocko_os._launch_native([*argv, "--extra"])
            (self.root / "data").write_bytes(b"bad")
            with self.assertRaises(ValueError):
                zocko_os._launch_native(argv)
            run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
