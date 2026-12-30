"""Offline v1 publisher and console tests. Only throwaway keys in a private temp directory."""
import copy
import hashlib
import io
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import game_package as pkg


TOOL = Path(__file__).resolve().parents[2] / "packaging-tools/zocko-game.py"


def cli(*args, success=True):
    run = subprocess.run([sys.executable, "-B", TOOL, *args], capture_output=True, text=True)
    if success != (run.returncode == 0):
        raise AssertionError((run.returncode, run.stdout, run.stderr))
    return run


class Format(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        keys = tempfile.TemporaryDirectory(dir="/tmp", prefix="zgame-offline-test-")
        cls.addClassCleanup(keys.cleanup)
        cls.key = Path(keys.name) / "private.pem"
        cls.pub = Path(keys.name) / "public.pem"
        cli("keygen", "--private", cls.key, "--public", cls.pub)
        data = tempfile.TemporaryDirectory()
        cls.addClassCleanup(data.cleanup)
        cls.base = Path(data.name).resolve()
        src = cls.base / "export"
        nested = src / "game/node_modules/@napi-rs"
        nested.mkdir(parents=True)
        (src / "Spielen.sh").write_bytes(b"#!/bin/sh\nexit 0\n")
        (nested / "spiel-ä + foo").write_bytes(b"game")
        (src / "node").write_bytes(b"helper")
        (src / "empty").touch()
        cls.archive = cls.base / "spiele.zgame"
        cls.args = ["pack", "--id", "insel-test", "--name", "Insel & Meer", "--version", "12.3.4",
                    "--arch", "aarch64", "--access", "premium", "--runtime", "script",
                    "--entry", "Spielen.sh", "--private", cls.key]
        cli(*cls.args, "--source", src, "--out", cls.archive, "--executable", "node")
        cls.raw = cls.archive.read_bytes()
        cls.manifest, cls.receipt = pkg.read_header(io.BytesIO(cls.raw), cls.pub)
        cls.payload = cls.raw[len(cls.receipt):]

    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.target = self.home / "tree"
        self.target.mkdir()

    def install(self, data=None, check=lambda: None):
        stream = io.BytesIO(self.raw if data is None else data)
        m, receipt = pkg.read_header(stream, self.pub)
        self.assertEqual(stream.tell(), len(receipt))
        steps = []
        pkg.extract(stream, m, self.target, check, steps.append)
        self.assertEqual(steps, sorted(steps))
        self.assertEqual(steps[-1], 100)
        self.assertTrue(pkg.verify_tree(self.target, m))

    def test_optional_signed_webp(self):
        import base64
        art = Path(__file__).parent / "covers/kipu.webp"
        out = self.base / "artwork.zgame"
        cli(*self.args, "--source", self.base / "export", "--out", out, "--cover", art)
        with out.open("rb") as stream:
            meta, _ = pkg.read_header(stream, self.pub)
        self.assertEqual(base64.b64decode(meta["cover"]), art.read_bytes())
        for cover in ("", "https://example.invalid", "A"*60, "A"*533340, None):
            with self.assertRaises(ValueError):
                pkg.validate(dict(meta, cover=cover))

    def test_roundtrip(self):
        cli("verify", "--public", self.pub, self.archive)
        m = pkg.read_receipt(self.receipt, self.pub)
        self.assertEqual((m["id"], m["version"], m["access"], m["channel"]),
                         ("insel-test", "12.3.4", "premium", "dev"))
        self.install()
        for name in ("Spielen.sh", "node"):
            self.assertEqual(stat.S_IMODE((self.target / name).stat().st_mode), 0o700)
        self.assertFalse(pkg.verify_tree(self.target, m, with_receipt=True))
        rc = self.target / ".zocko-receipt"
        rc.write_bytes(self.receipt)
        rc.chmod(0o600)
        self.assertTrue(pkg.verify_tree(self.target, m, with_receipt=True))
        self.assertFalse(pkg.verify_tree(self.target, m))

    def test_keys_are_private_and_not_replaced(self):
        self.assertEqual(stat.S_IMODE(self.key.stat().st_mode), 0o600)
        cli("keygen", "--private", self.key, "--public", self.pub, success=False)
        root = self.home / "code"
        (root / ".git").mkdir(parents=True)
        cli("keygen", "--private", root / "key", "--public", root / "pub", success=False)
        self.assertFalse((root / "key").exists())

    def test_signature_cache_and_key_change(self):
        pkg._cached_signature.cache_clear()
        public = self.home / "trusted.pem"
        public.write_bytes(self.pub.read_bytes())
        with patch.object(pkg.subprocess, "run", wraps=subprocess.run) as called:
            for _ in range(3):
                pkg.read_receipt(self.receipt, public)
            self.assertEqual(called.call_count, 1)
            public.write_bytes(b"-----BEGIN PUBLIC KEY-----\ncorrupt\n")
            for _ in range(2):
                with self.assertRaises(ValueError):
                    pkg.read_receipt(self.receipt, public)
            self.assertEqual(called.call_count, 3)

    def test_unsigned_tampered_and_oversized(self):
        for bad in (b"", self.raw[:13], self.receipt[:-1], self.receipt + b"extra",
                    self.receipt[:-1] + bytes([self.receipt[-1] ^ 1]),
                    self.receipt.replace(b"12.3.4", b"42.3.4"),
                    pkg.HEADER.pack(pkg.MAGIC, pkg.MAX_JSON + 1, 384)):
            with self.subTest(length=len(bad)), self.assertRaises(ValueError):
                pkg.read_receipt(bad, self.pub)

    def test_damaged_payload(self):
        for data in (self.raw[:-1], self.raw + b"extra", self.receipt + b"X" + self.payload[1:]):
            with self.assertRaises(ValueError):
                self.install(data)
            self.assertFalse(any(self.target.iterdir()))

    def test_portable_paths(self):
        for path in ("../p", "/etc/invalid", "x//file", "./a", "C:/file", "a\\b", "foo/", "NUL",
                     "foo/con.txt", "a/..", "a\x00b", ".ZOCKO-receipt", ".zocko-receipt/a"):
            with self.subTest(path=path), self.assertRaises(ValueError):
                pkg.portable(path)
        for a,b in (("x", "X"), ("a", "a/b"), ("a/x", "A/y"), ("a/x", "a")):
            m = copy.deepcopy(self.manifest)
            m["files"][1]["path"], m["files"][2]["path"] = a,b
            with self.assertRaises(ValueError):
                pkg.validate(m)

    def test_forbidden_fields(self):
        for key, value in (("argv", ["--unsafe"]), ("entry", "missing"), ("size", -1),
                           ("version", "1.1.01"), ("access", "trial"), ("channel", "unknown"),
                           ("runtime", "other"), ("id", "../../folder"), ("arch", "armv7l")):
            with self.subTest(key=key), self.assertRaises(ValueError):
                pkg.validate({**self.manifest, key: value})

    def test_cancel(self):
        def stop():
            raise InterruptedError()
        with self.assertRaises(InterruptedError):
            self.install(check=stop)
        self.assertFalse(any(self.target.iterdir()))

    def test_installed_damage(self):
        self.install()
        node = self.target / "node"
        node.write_bytes(b"change")
        self.assertFalse(pkg.verify_tree(self.target, self.manifest))
        node.chmod(0o777)
        self.assertFalse(pkg.verify_tree(self.target, self.manifest, full=False))
        node.unlink()
        node.symlink_to(self.target / "Spielen.sh")
        self.assertFalse(pkg.verify_tree(self.target, self.manifest, full=False))

    def test_source_links_rejected(self):
        source = self.home / "export"
        source.mkdir()
        (source / "Spielen.sh").symlink_to(self.base / "export/Spielen.sh")
        path = self.home / "reject.zgame"
        cli(*self.args, "--source", source, "--out", path, success=False)
        self.assertFalse(path.exists())

    def test_elf_and_release(self):
        for arch, machine in pkg.MACHINES.items():
            src = self.home / arch
            src.mkdir()
            path = self.home / (arch + ".zgame")
            entry = src / "game"
            entry.write_bytes(b"\x7fELF\x02\x01" + bytes(10) + b"\x03\x00"
                              + machine.to_bytes(2, "little") + bytes(44))
            rt = "godot" if arch == "aarch64" else "native"
            cli(*self.args, "--source", src, "--arch", arch, "--access", "free",
                "--entry", "game", "--runtime", rt, "--channel", "release", "--out", path)
            with path.open("rb") as stream:
                m, _ = pkg.read_header(stream, self.pub)
            self.assertEqual((m["arch"], m["runtime"], m["channel"]), (arch, rt, "release"))
            with self.assertRaises(ValueError):
                pkg.check_entry(bytes(64), m)

    def test_invalid_archive_symlink(self):
        # Even a package produced by an obsolete publisher must be checked.
        payload = io.BytesIO()
        with zipfile.ZipFile(payload, "w") as z:
            for item in self.manifest["files"]:
                member = zipfile.ZipInfo(item["path"])
                member.create_system = 3
                member.external_attr = (stat.S_IFLNK | 0o777) << 16
                z.writestr(member, (self.base / "export" / item["path"]).read_bytes())
        data = payload.getvalue()
        m = dict(self.manifest, payload_size=len(data), payload_sha256=hashlib.sha256(data).hexdigest())
        with self.assertRaises(ValueError):
            pkg.extract(io.BytesIO(data), m, self.target, lambda: None, lambda _: None)
        self.assertFalse(any(self.target.iterdir()))

    def test_zip64_archive(self):
        # Exercise ZIP64 directory offsets on a small fixture without using GiBs in CI.
        payload = io.BytesIO()
        with patch.object(zipfile, "ZIP64_LIMIT", 4), zipfile.ZipFile(payload, "w") as z:
            for item in self.manifest["files"]:
                member = zipfile.ZipInfo(item["path"])
                member.create_system = 3
                member.external_attr = (stat.S_IFREG | 0o600) << 16
                z.writestr(member, (self.base / "export" / member.filename).read_bytes())
        data = payload.getvalue()
        self.assertIn(b"PK\x06\x06", data)
        m = dict(self.manifest, payload_size=len(data), payload_sha256=hashlib.sha256(data).hexdigest())
        stream = io.BytesIO(b"prefix" + data)
        stream.seek(6)
        pkg.extract(stream, m, self.target, lambda: None, lambda _: None)
        self.assertTrue(pkg.verify_tree(self.target, m))


if __name__ == "__main__":
    unittest.main()
