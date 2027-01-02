"""Simulate delayed uploads and HTTP failures without touching the network or a release."""
from pathlib import Path
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import promote as release


class ReleasePlan(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        dist = root / "dist"
        dist.mkdir()
        self.iso = dist / release.NAME
        self.iso.write_bytes(b"test installer")
        self.plan = dict(tag=release.TAG, file=release.NAME,
                         bytes=self.iso.stat().st_size, sha256=release.digest(self.iso))
        self.manifest = root / "release.json"
        self.manifest.write_text(json.dumps(self.plan))
        self.enterContext(patch.multiple(release, HERE=root, DIST=dist, ISO=self.iso,
                                         SIG=dist / (release.NAME + ".sig")))

    def test_only_approved_image(self):
        self.assertEqual(release.check(), self.plan["sha256"])
        self.iso.write_bytes(b"fake installer")
        self.assertEqual(self.iso.stat().st_size, self.plan["bytes"])
        with self.assertRaises(ValueError):
            release.check()

    def test_reject_incomplete_or_wrong_plan(self):
        for change in (dict(sha256=None), dict(bytes=None), dict(bytes=1),
                       dict(tag="v0.12.45"), dict(file="other.iso")):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.manifest.write_text(json.dumps(dict(self.plan, **change)))
                release.check()


class Upload(unittest.TestCase):
    def setUp(self):
        self.iso = release.ISO
        self.sig = release.SIG
        self.expected = {self.sig.name: (384, "sig"), self.iso.name: (2047148032, "iso")}
        self.only_sig = {self.sig.name: self.expected[self.sig.name]}
        self.current = self.only_sig.copy()
        self.enterContext(patch.object(release.time, "sleep"))
        self.enterContext(patch.object(release, "api", side_effect=lambda endpoint: self.current))
        self.enterContext(patch.object(release, "inventory", side_effect=lambda data: data))
        self.send = self.enterContext(patch.object(release, "send_asset"))

    def test_timeout_and_retry(self):
        def send(path):
            if self.send.call_count == 1:
                return 0, 408
            self.current = self.expected
            return 0, 201
        self.send.side_effect = send
        release.ensure_asset(self.iso, self.expected)
        self.assertEqual(self.send.call_count, 2)

    def test_timeout_after_success(self):
        def send(path):
            self.current = self.expected
            return 28, 0
        self.send.side_effect = send
        release.ensure_asset(self.iso, self.expected)
        self.send.assert_called_once_with(self.iso)

    def test_do_not_replace(self):
        self.current = self.expected
        release.ensure_asset(self.sig, self.expected)
        release.ensure_asset(self.iso, self.expected)
        self.send.assert_not_called()

    def test_conflict(self):
        self.current[self.iso.name] = (42, "wrong")
        with self.assertRaises(ValueError):
            release.ensure_asset(self.sig, self.expected)
        self.send.assert_not_called()

    def test_signature_disappeared(self):
        self.current.clear()
        with self.assertRaises(ValueError):
            release.ensure_asset(self.iso, self.expected)
        self.send.assert_not_called()

    def test_permanent_failure(self):
        self.send.return_value = (0, 403)
        with self.assertRaises(RuntimeError):
            release.ensure_asset(self.iso, self.expected)
        self.send.assert_called_once_with(self.iso)

    def test_bound(self):
        self.send.return_value = (0, 503)
        with self.assertRaises(RuntimeError):
            release.ensure_asset(self.iso, self.expected)
        self.assertEqual(self.send.call_count, 4)


class Inventory(unittest.TestCase):
    def setUp(self):
        # Use a synthetic release. Exercise the same inventory checks used
        # before and after each upload without modifying any live assets.
        assets = []
        self.info = dict(id=release.RELEASE, tag_name=release.TAG, target_commitish=release.COMMIT,
                         prerelease=True, draft=False, immutable=False, assets=assets)
        baseline = []
        def add(name, size, digest):
            ident = len(assets) + 1
            url = f"https://github.com/{release.REPO}/releases/download/{release.TAG}/{name}"
            assets.append(dict(name=name, id=ident, size=size, digest=digest, state="uploaded",
                               browser_download_url=url))
            return [name, ident, size, digest]
        for n in range(22):
            baseline.append(add(f"package-{n}", 11, "sha256:" + "a"*64))
        data = json.dumps(sorted(baseline), separators=(",", ":")).encode()
        self.enterContext(patch.object(release, "BASE", hashlib.sha256(data).hexdigest()))
        self.add = add

    def test_r4_is_additive(self):
        self.assertEqual(len(release.inventory(self.info)), 22)
        self.add(release.SIG.name, 384, "sha256:" + "b"*64)
        self.assertEqual(len(release.inventory(self.info)), 23)
        self.add(release.ISO.name, 2047148032, "sha256:" + "c"*64)
        self.assertEqual(len(release.inventory(self.info)), 24)

    def test_wrong_release(self):
        for changed in [dict(tag_name="v0.12.43"), dict(id=506600218),
                        dict(target_commitish="main"), dict(immutable=True), dict(draft=True)]:
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                release.inventory(dict(self.info, **changed))

    def test_protect_previous_files(self):
        for index in (0, 11, 21):
            with self.subTest(index=index), patch.dict(self.info['assets'][index], digest="changed"):
                with self.assertRaises(ValueError):
                    release.inventory(self.info)
        self.info['assets'].pop()
        with self.assertRaises(ValueError):
            release.inventory(self.info)


class Request(unittest.TestCase):
    def test_direct_post(self):
        with patch.dict(os.environ, {"GH_TOKEN": "dummy-marker"}), patch.object(
             release.sp, "run", return_value=subprocess.CompletedProcess([], 0, "408")) as run:
            self.assertEqual(release.send_asset(release.ISO), (0, 408))
            args = run.call_args.args[0]
            options = run.call_args.kwargs
            self.assertNotIn("dummy-marker", " ".join(args))
            self.assertNotIn("GH_TOKEN", options["env"])
            self.assertIn("Authorization: Bearer dummy-marker", options["input"])
            self.assertIn("--http1.1", args)
            self.assertEqual(args[args.index("--upload-file")+1], str(release.ISO))
            self.assertEqual(args[args.index("--request")+1], "POST")
            self.assertNotIn("--location", args)
            self.assertNotIn("--retry", args)


if __name__ == "__main__":
    unittest.main()
