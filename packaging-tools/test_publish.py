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

    def test_release_layouts(self):
        slots = release.slots
        pc = ((1, 5120, 12), (5121, 5120, 131), (10241, 5120, 131), (15361, 2047, 131))
        pi = ((1, 3072, 12), (3073, 1024, 131), (4097, 1024, 131), (5121, 2047, 131))
        self.assertEqual(slots.image_parts("x86_64"), pc)
        self.assertEqual(slots.image_parts("aarch64"), pi)
        self.assertEqual(slots.image_bytes("x86_64"), 17 << 30)
        self.assertEqual(slots.image_bytes("aarch64"), 7 << 30)
        large = slots.card_parts(40 * 1024, "aarch64")
        self.assertEqual(large[0], (1, 40960, 12))
        self.assertEqual(large[-1][0] + large[-1][1], 44 * 1024)

    def pc_fixture(self):
        arch = "x86_64"
        slots = release.slots
        image, ota = (self.directory / name for name in release.os_pair(arch, self.ver))
        boot = self.directory/"boot/A"
        boot.mkdir(parents=True)
        for name in ("vmlinuz","initramfs"):
            (boot/name).write_bytes(b"boot fixture")
        system = b"hsqs" + bytes(400)
        (self.directory / "rootfs").write_bytes(system)
        slots.bundle(self.directory, arch, ota)
        return image, system

    @staticmethod
    def pc_header(parts):
        slots = release.slots
        header = bytearray(slots.MIB)
        header[510:512] = b"\x55\xaa"
        header[2047*512:2047*512+32] = slots.marker("x86_64").encode()
        for i, (start, size, kind) in enumerate(parts):
            struct.pack_into("<B3xB3xII", header, 446+16*i, 128 if i == 0 else 0,
                             kind, start*2048, size*2048)
        return header

    def test_pc_release_rejects_legacy_partition_table(self):
        # Existing disks can receive OTA data. A newly published PC image
        # must have both 5 GiB system partitions, even with a 5 GiB boot area.
        image, _ = self.pc_fixture()
        for parts in (release.slots.image_parts("aarch64"),
                      ((1, 5120, 12), (5121, 1024, 131), (6145, 1024, 131), (7169, 2047, 131))):
            with self.subTest(parts=parts):
                image.write_bytes(subprocess.check_output(["zstd", "-qc"], input=self.pc_header(parts)))
                with self.assertRaisesRegex(ValueError, "Falsche Partitionsdaten"):
                    release.check_system(self.directory, "x86_64", self.ver)

    def test_image_matches_ota(self):
        image, system = self.pc_fixture()
        slots = release.slots
        # Seventeen MiB instead of seventeen GiB. Use the real decompressor.
        parts = ((1, 5, 12), (6, 5, 131), (11, 5, 131), (16, 1, 131))
        disk = self.pc_header(parts) + bytearray(16 * slots.MIB)
        data = 16 * slots.MIB
        disk[data] = 1  # User filesystem begins immediately after the blank slot.
        offset = 6 * slots.MIB
        disk[offset:offset+len(system)] = system
        with patch.object(slots, "image_parts", return_value=parts):
            def verify(data):
                image.write_bytes(subprocess.check_output(["zstd", "-qc"], input=data))
                release.check_system(self.directory, "x86_64", self.ver)
            verify(disk)
            with self.assertRaisesRegex(ValueError, "unvollständig"):
                verify(disk[:-1])
            with self.assertRaisesRegex(ValueError, "Fehler beim Entpacken"):
                verify(disk + b"x")
            disk[data-1] = 1
            with self.assertRaisesRegex(ValueError, "Systembereich B ist nicht leer"):
                verify(disk)
            disk[data-1] = 0
            disk[446] = 0
            with self.assertRaisesRegex(ValueError, "Falsche Partitionsdaten"):
                verify(disk)
            disk[446] = 128
            disk[offset+7] = 1
            with self.assertRaisesRegex(ValueError, "Image und OTA-Paket"):
                verify(disk)

    def test_serial_upload_to_verified_draft(self):
        files = [self.directory / name for name in ("tiny.sig", "pc.zip", "pi.zip")]
        assets = []
        for i, path in enumerate(files):
            path.write_bytes(b"x" * (i+1))
            assets.append(dict(state="uploaded", name=path.name, size=i+1,
                               digest="sha256:" + release.file_digest(path),
                               browser_download_url=f"https://github.com/{release.REPO}/releases/download/{self.tag}/{path.name}"))
        sha = "1" * 40
        draft = dict(tag_name=self.tag, target_commitish=sha, draft=True, prerelease=True, assets=assets)
        initial = dict(draft, assets=assets[:1])
        with patch.object(release, "target", return_value=sha), patch.object(release, "SERIAL_UPLOAD_BYTES", 2):
            with patch.object(release, "api", side_effect=[initial, draft, dict(draft, draft=False)]), \
                    patch.object(release, "run", side_effect=["", "", "", "", "12", "", "", ""]) as run, patch("builtins.print"):
                release.publish(self.tag, files, True)
                calls = [c.args for c in run.call_args_list if c.args[:2] == ("gh", "release")]
                self.assertEqual([c[2] for c in calls], ["create", "upload", "upload", "edit"])
                self.assertEqual([c[-1] for c in calls[:3]], files)
                for path in files[1:]:
                    self.assertNotIn(path, calls[0])
            with patch.object(release, "api", return_value=dict(initial, draft=False)), \
                    patch.object(release, "run", side_effect=["", "", "", "", "12"]) as run:
                with self.assertRaises(ValueError):
                    release.publish(self.tag, files, True)
                self.assertFalse(any("upload" in c.args or "edit" in c.args for c in run.call_args_list))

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
