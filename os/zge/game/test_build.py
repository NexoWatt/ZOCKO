"""Offline checks for os/zge/game/runtime.py, without bundling any game assets."""
import dataclasses
import io
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import runtime


def fixture(target, offset):
    """ELF64 LSB with a non-first PT_INTERP and distinct file lengths."""
    raw = bytearray(offset)
    raw[:6] = b"\x7fELF\x02\x01"
    struct.pack_into("<H", raw, 18, target.machine)
    struct.pack_into("<Q", raw, 32, 64)
    struct.pack_into("<HH", raw, 54, 56, 2)
    struct.pack_into("<IIQQQQQQ", raw, 120, 3, 4, offset, 0, 0, len(target.interpreter), 0, 0)
    original = bytes(raw) + target.interpreter + b"end"
    patched = bytes(raw) + runtime.LOADER.ljust(len(target.interpreter), b"\0") + b"end"
    return original, patched


class RuntimeBuild(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.cache = self.base / "zge1-cache"
        self.original = {}
        self.expected = {}
        targets = {}
        archive = io.BytesIO()
        with zipfile.ZipFile(archive, "w") as tpz:
            for arch, offset in (("x86_64", 940), ("aarch64", 716)):
                target = runtime.TARGETS[arch]
                raw, patched = fixture(target, offset)
                self.original[arch], self.expected[arch] = raw, patched
                targets[arch] = dataclasses.replace(target, size=len(raw),
                                                    original=runtime.sha(raw), runner=runtime.sha(patched))
                tpz.writestr(target.member, raw)
                tpz.writestr("templates/linux_debug." + target.suffix, "do not install")
                (self.base / arch / runtime.INSTALL.parent).mkdir(parents=True)
        self.data = archive.getvalue()
        setup = patch.multiple(runtime, TARGETS=targets, ARCHIVE_SIZE=len(self.data),
                               ARCHIVE_SHA=runtime.sha(self.data))
        setup.start()
        self.addCleanup(setup.stop)

    def serve(self, data):
        response = io.BytesIO(data)
        response.geturl = lambda: runtime.ARCHIVE
        response.status = 200
        setup = patch.object(runtime.urllib.request, "urlopen", return_value=response)
        self.addCleanup(setup.stop)
        return setup.start()

    def test_one_download_one_inode_per_arch_two_immutable_bindings(self):
        request = self.serve(self.data)
        for arch in ("x86_64", "aarch64"):
            root = self.base / arch
            directory = root / runtime.INSTALL
            runtime.stage(root)
            self.assertEqual(runtime.cached(self.cache, arch), self.expected[arch])
            request.assert_called_once()
            self.assertEqual((directory / "ASCHORBIT").read_bytes(), self.expected[arch])
            self.assertTrue((directory / "ASCHORBIT").samefile(directory / "KARDYRON"))
            self.assertEqual((directory / "core.gd").read_bytes(), (runtime.HERE / "core.gd").read_bytes())
            self.assertEqual((directory / "ASCHORBIT.pck").readlink(),
                             runtime.STORE / arch / "zg-aschorbit-free/ASCHORBIT.pck")
            link = directory / "KARDYRON.pck"
            self.assertEqual(link.readlink(), runtime.STORE / arch / "zg-kardyron/KARDYRON.pck")
            other = "aarch64" if arch == "x86_64" else "x86_64"
            link.unlink()
            link.symlink_to(runtime.STORE / other / "zg-kardyron/KARDYRON.pck")
            with self.assertRaises(ValueError):
                runtime.verify_tree(directory, arch)

    def test_modified_archives_and_cached_binaries_fail_closed(self):
        self.serve(self.data[:-1] + b"!")
        with self.assertRaises(ValueError):
            runtime.stage(self.base / "x86_64")
        for arch, target in runtime.TARGETS.items():
            root = self.base / arch
            self.assertFalse((root / runtime.INSTALL).exists())
            cached = self.cache / target.cache_name
            cached.write_bytes(self.original[arch][:-1] + b"!")
            with self.assertRaises(ValueError):
                runtime.stage(root)
            cached.unlink()
            cached.symlink_to(self.base / "arbitrary")
            with self.assertRaises(ValueError):
                runtime.stage(root)

    def test_elf_target_and_loader_are_checked_before_patching(self):
        target = runtime.TARGETS["x86_64"]
        for index in (18, 54, 120, 940):
            data = bytearray(self.original["x86_64"])
            data[index] ^= 1
            fake = dataclasses.replace(target, original=runtime.sha(data))
            with patch.dict(runtime.TARGETS, x86_64=fake), self.assertRaises(ValueError):
                runtime.prepare(bytes(data), "x86_64")

    def test_staged_runner_cannot_be_substituted(self):
        self.serve(self.data)
        root = self.base / "x86_64"
        runtime.stage(root)
        file = root / runtime.INSTALL / "ASCHORBIT"
        file.write_bytes(self.original["x86_64"])
        with self.assertRaises(ValueError):
            runtime.verify_tree(file.parent, "x86_64")

    def test_mixed_caches_and_other_architectures_rejected(self):
        self.cache.mkdir()
        (self.cache / "godot-4.8-x86_64").write_bytes(self.expected["aarch64"])
        with self.assertRaises(ValueError):
            runtime.stage(self.base / "x86_64")
        with self.assertRaises(ValueError):
            runtime.stage(self.base / "armhf")


if __name__ == "__main__":
    unittest.main()
