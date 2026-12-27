"""Offline release checks with throwaway fixtures. No credentials, uploads or image writes."""
import hashlib
import os
from pathlib import Path
import struct
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import publish as release


class Publication(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.directory = Path(work.name)
        self.ver, _ = release.version()
        self.tag = "v" + self.ver

    def test_signing_rejects_modified_artifact_or_manifest(self):
        key = self.directory / "fixture.key"
        pub = self.directory / "public"
        subprocess.run(["openssl", "genpkey", "-quiet", "-algorithm", "RSA", "-out", key], check=True)
        subprocess.run(["openssl", "pkey", "-in", key, "-pubout", "-out", pub], check=True)
        base, signed = release.names(self.ver)
        for name in base:
            (self.directory / name).write_bytes(name.encode())
        with patch.object(release, "check_packages"), patch.object(release, "PUBLIC", pub), \
                patch.dict(os.environ, {"ZOCKO_UPDATE_KEY":str(key)}):
            tag, paths = release.prepare(self.directory, signing=True)
            self.assertEqual(self.tag, tag)
            self.assertEqual(len(paths), len(base) + len(signed) + 2)
            self.assertEqual((tag, paths), release.prepare(self.directory))
            paths[0].write_bytes(b"modified")
            with self.assertRaises(ValueError):
                release.prepare(self.directory)
            paths[0].write_bytes(paths[0].name.encode())
            paths[-2].write_bytes(b"")
            with self.assertRaises(ValueError):
                release.prepare(self.directory)

    def test_image_matches_ota(self):
        arch = "x86_64"
        slots = release.slots
        image, ota = (self.directory / name for name in release.os_pair(arch, self.ver))
        boot = self.directory/"boot/A"
        boot.mkdir(parents=True)
        for name in ("vmlinuz","initramfs"):
            (boot/name).write_bytes(b"boot fixture")
        system = b"hsqs" + bytes(400)
        (self.directory / "rootfs").write_bytes(system)
        parts = ((1,1,12), (2,1,131), (3,1,131), (4,1,131))
        with patch.object(slots, "PARTS", parts):
            slots.bundle(self.directory, arch, ota)
            disk = bytearray(5 * slots.MIB)
            disk[510:512] = b"\x55\xaa"
            disk[2047*512:2047*512+32] = slots.marker(arch).encode()
            for i,(start,size,kind) in enumerate(parts):
                struct.pack_into("<B3xII",disk,450+16*i,kind,start*2048,size*2048)
            offset = 2*slots.MIB
            disk[offset:offset+len(system)] = system
            for valid in (True, False):
                if not valid:
                    disk[offset+7] = 1
                image.write_bytes(subprocess.check_output(["zstd", "-qc"], input=disk))
                if valid:
                    release.check_system(self.directory, arch, self.ver)
                else:
                    with self.assertRaises(ValueError):
                        release.check_system(self.directory, arch, self.ver)

    def test_release_gates(self):
        path = self.directory / "example.zip"
        path.write_bytes(b"test")
        asset = dict(state="uploaded", name=path.name, size=4,
                     digest="sha256:" + hashlib.sha256(b"test").hexdigest(),
                     browser_download_url=f"https://github.com/{release.REPO}/releases/download/{self.tag}/{path.name}")
        sha = "1" * 40
        for beta in (True, False):
            draft = dict(tag_name=self.tag, target_commitish=sha, draft=True, prerelease=beta, assets=[asset])
            final = dict(draft, draft=False)
            with patch.object(release, "target", return_value=sha), \
                    patch.object(release, "api", side_effect=[draft, final]), \
                    patch.object(release, "run", side_effect=["", "", "", "", "12", ""]) as run:
                with patch("builtins.print"):
                    release.publish(self.tag, [path], beta)
                args = run.call_args.args
                self.assertEqual("--prerelease" in args, beta)
                self.assertEqual("--latest" in args, not beta)
            for problem in (dict(assets=[]), dict(assets=[dict(asset, digest="xxx")]),
                            dict(prerelease=not beta), dict(target_commitish="2"*40)):
                with patch.object(release, "target", return_value=sha), \
                        patch.object(release, "api", return_value={**draft, **problem}), \
                        patch.object(release, "run", side_effect=["", "", "", "", "12"]) as run:
                    with self.assertRaises(ValueError):
                        release.publish(self.tag, [path], beta)
                    self.assertFalse(any("edit" in call.args for call in run.call_args_list))


if __name__ == "__main__":
    unittest.main()
