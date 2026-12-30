"""Simulate mounted game media under a temporary directory. Never touch devices."""
import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from types import SimpleNamespace


TOOLS = Path(__file__).resolve().parents[2] / "packaging-tools"
PACK = TOOLS / "zocko-game.py"
STICK = TOOLS / "zocko-stick.py"
spec = importlib.util.spec_from_file_location("stick", STICK)
writer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(writer)


def run(*args, success=True):
    proc = subprocess.run([sys.executable, "-B", *args], capture_output=True, text=True)
    if success != (proc.returncode == 0):
        raise AssertionError((proc.returncode, proc.stdout, proc.stderr))
    return proc


class Stick(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory(dir="/tmp", prefix="stick-test-")
        cls.addClassCleanup(temp.cleanup)
        base = Path(temp.name)
        key = base / "private.pem"
        cls.public = base / "game-publisher.pem"
        run(PACK, "keygen", "--private", key, "--public", cls.public)
        src = base / "export"
        src.mkdir()
        (src / "play").write_text("#!/bin/sh\nexit 0\n")

        def make(name, game="testlive", version="1.0.0", arch="aarch64", channel="dev"):
            package = base / (name + ".zgame")
            run(PACK, "pack", "--source", src, "--id", game, "--version", version,
                "--name", name, "--arch", arch, "--access", "free", "--runtime", "script",
                "--entry", "play", "--private", key, "--channel", channel, "--out", package)
            return package

        cls.first = make("one")
        cls.conflict = make("conflict")
        cls.second = make("two", version="2.0.0")
        cls.pc = make("pc", arch="x86_64")
        cls.other = make("extra", game="extra")
        cls.release = make("released", channel="release")

    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.stick = self.home / "USB"
        self.stick.mkdir()
        self.folder = self.stick / "ROMs/ZOCKO-Spiele"
        self.pi = self.folder / "testlive-aarch64.zgame"

    def write(self, *files, success=True):
        return run(STICK, "--public", self.public, "--stick", self.stick, *files, success=success)

    def test_multiple_and_higher_only(self):
        (self.stick / "Notizen.txt").write_text("privat")
        self.write(self.first, self.pc, self.other)
        self.assertEqual(self.pi.read_bytes(), self.first.read_bytes())
        self.assertEqual((self.folder / "testlive-x86_64.zgame").read_bytes(), self.pc.read_bytes())
        self.assertEqual((self.folder / "extra-aarch64.zgame").read_bytes(), self.other.read_bytes())
        self.write(self.second)
        self.write(self.first, success=False)
        self.write(self.second, success=False)
        self.assertEqual(self.pi.read_bytes(), self.second.read_bytes())
        self.assertEqual((self.stick / "Notizen.txt").read_text(), "privat")
        self.assertEqual(len(list(self.folder.iterdir())), 3)

    def test_latest_input_and_conflicts(self):
        self.write(self.first, self.conflict, success=False)
        self.assertFalse(self.folder.exists())
        self.write(self.first, self.second)
        self.assertEqual(self.pi.read_bytes(), self.second.read_bytes())

    def test_bad_packages_and_release(self):
        bad = self.home / "bad.zgame"
        bad.write_bytes(self.first.read_bytes()[:-1] + b"x")
        self.write(self.pc, bad, success=False)
        self.write(self.release, success=False)
        self.assertFalse(self.folder.exists())
        self.folder.mkdir(parents=True)
        self.pi.write_bytes(b"bad")
        self.write(self.second, success=False)
        self.assertEqual(self.pi.read_bytes(), b"bad")

    def test_links_and_system_disk(self):
        other = self.home / "other"
        other.mkdir()
        (self.stick / "ROMs").symlink_to(other)
        self.write(self.first, success=False)
        self.assertEqual(list(other.iterdir()), [])
        (self.stick / "ROMs").unlink()
        ota = self.stick / "Update.OTA.ZIP.SIG"
        ota.touch()
        self.write(self.first, success=False)
        self.assertFalse(self.folder.exists())
        ota.unlink()
        self.folder.mkdir(parents=True)
        self.pi.symlink_to(self.first)
        self.write(self.second, success=False)
        self.assertTrue(self.pi.is_symlink())

    def test_target_corruption_preserves_old_file(self):
        self.write(self.first)
        orig = writer.os.fsync

        def corrupt(fd):
            os.pwrite(fd, b"?", os.fstat(fd).st_size - 1)
            return orig(fd)

        opts = SimpleNamespace(stick=self.stick, public=self.public, games=[self.second])
        with patch.object(writer.os, "fsync", side_effect=corrupt), self.assertRaises(ValueError):
            writer.write(opts)
        self.assertEqual(self.pi.read_bytes(), self.first.read_bytes())
        self.assertEqual(list(self.folder.iterdir()), [self.pi])


if __name__ == "__main__":
    unittest.main()
