"""Verify the Pi offline installer without network access or an entire OS build."""
import ast
import hashlib
import http.client
import io
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
import unittest
from unittest.mock import patch

import zocko_games


def load_step(script, name):
    # These are executable build scripts. Do not run their system-wide staging.
    path = Path(__file__).resolve().parents[1] / script
    step, = [node for node in ast.parse(path.read_text()).body
             if isinstance(node, ast.FunctionDef) and node.name == name]
    ns = dict(globals())
    exec(compile(ast.Module(body=[step], type_ignores=[]), str(path), "exec"), ns)
    return ns[name]


stage = load_step("stage.py", "stage_kipu")
verify = load_step("verify.py", "verify_kipu")


class KipuStaging(unittest.TestCase):
    def setUp(self):
        self.work = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.pi = self.work / "aarch64"
        self.pc = self.work / "x86_64"
        for root in (self.pi, self.pc):
            (root / "usr/share/zocko").mkdir(parents=True)
        self.data = b"pinned bytes" * 53000
        self.pkg = zocko_games.Package(zocko_games.PACKAGES["aarch64"].name,
                                      len(self.data), hashlib.sha256(self.data).hexdigest())
        self.folder = self.pi / "usr/share/zocko/ZOCKO-Spiele"
        self.target = self.folder / self.pkg.name
        self.enterContext(patch.dict(zocko_games.PACKAGES, aarch64=self.pkg))
        self.enterContext(patch.object(zocko_games, "DISTRIBUTION_REV", "a" * 40))
        self.cloud = self.enterContext(patch.object(zocko_games, "_cloud"))
        self.cloud.side_effect = lambda package: io.BytesIO(self.data)

    def test_pc_no_offline_payload(self):
        stage(self.pc)
        verify(self.pc, self.work)
        self.cloud.assert_not_called()
        (self.pc / "usr/share/zocko/ZOCKO-Spiele").mkdir()
        with self.assertRaises(ValueError):
            verify(self.pc, self.work)

    def test_pi_retries_and_publishes_only_pinned_bytes(self):
        self.cloud.side_effect = [OSError(), io.BytesIO(self.data)]
        with patch.object(time, "sleep"):
            stage(self.pi)
        self.assertEqual(self.cloud.call_count, 2)
        self.cloud.assert_called_with(self.pkg)
        self.assertEqual(list(self.folder.iterdir()), [self.target])
        self.assertEqual(self.target.stat().st_mode & 0o777, 0o444)
        self.assertEqual(self.target.read_bytes(), self.data)

    def test_no_mutable_source_or_symlink(self):
        with patch.object(zocko_games, "DISTRIBUTION_REV", "main"), self.assertRaises(ValueError):
            stage(self.pi)
        with patch.object(zocko_games, "FREE_HOST", "example.invalid"), self.assertRaises(ValueError):
            stage(self.pi)
        self.folder.symlink_to(self.work)
        with self.assertRaises(ValueError):
            stage(self.pi)
        self.cloud.assert_not_called()

    def test_reject_short_long_and_corrupt_downloads(self):
        for payload in (self.data[:-1], self.data + b"!", self.data[:-1] + b"!"):
            self.cloud.side_effect = [io.BytesIO(payload)]
            with self.assertRaises(ValueError):
                stage(self.pi)
            self.assertEqual(list(self.folder.iterdir()), [])
            self.folder.rmdir()

    @unittest.skipUnless(shutil.which("mksquashfs") and shutil.which("unsquashfs"), "squashfs-tools")
    def test_read_back_compressed_rootfs_and_reject_wrong_copy(self):
        stage(self.pi)
        subprocess.run(["mksquashfs", self.pi, self.work / "rootfs", "-processors", "1",
                        "-all-root", "-no-xattrs", "-no-progress", "-noappend"],
                       check=True, stdout=subprocess.DEVNULL)
        verify(self.pi, self.work)
        # A match in the staging tree alone must not satisfy the OTA check.
        bad = self.data[:-1] + b"!"
        self.target.unlink()
        self.target.write_bytes(bad)
        self.target.chmod(0o444)
        with self.assertRaises(ValueError):
            verify(self.pi, self.work)
        replacement = zocko_games.Package(self.pkg.name, len(bad), hashlib.sha256(bad).hexdigest())
        with patch.dict(zocko_games.PACKAGES, aarch64=replacement), self.assertRaises(ValueError):
            verify(self.pi, self.work)


if __name__ == "__main__":
    unittest.main()
