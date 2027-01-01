"""Offline checks for os/zge/game/runtime.py, without bundling any game assets."""
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import runtime


class RuntimeBuild(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.root = self.base / "aarch64"
        self.directory = self.root / runtime.INSTALL
        self.directory.parent.mkdir(parents=True)
        self.original = bytes(716) + b"/lib/ld-linux-aarch64.so.1\0" + b"end"
        self.expected = bytes(716) + b"/opt/zocko-retro/ld-app".ljust(27, b"\0") + b"end"
        archive = io.BytesIO()
        with zipfile.ZipFile(archive, "w") as tpz:
            tpz.writestr(runtime.MEMBER, self.original)
            tpz.writestr("templates/linux_debug.arm64", "do not install")
        self.data = archive.getvalue()
        setup = patch.multiple(runtime, SIZE=len(self.original),
                               ORIGINAL=runtime.sha(self.original), RUNNER=runtime.sha(self.expected),
                               ARCHIVE_SIZE=len(self.data), ARCHIVE_SHA=runtime.sha(self.data))
        setup.start()
        self.addCleanup(setup.stop)

    def serve(self, data):
        response = io.BytesIO(data)
        response.geturl = lambda: runtime.ARCHIVE
        response.status = 200
        setup = patch.object(runtime.urllib.request, "urlopen", return_value=response)
        self.addCleanup(setup.stop)
        return setup.start()

    def test_one_download_one_inode_two_immutable_bindings(self):
        request = self.serve(self.data)
        runtime.stage(self.root)
        request.assert_called_once()
        self.assertEqual(runtime.cached(self.base / "zge1-cache"), self.expected)
        request.assert_called_once()
        self.assertEqual((self.directory / "ASCHORBIT").read_bytes(), self.expected)
        self.assertTrue((self.directory / "ASCHORBIT").samefile(self.directory / "KARDYRON"))
        self.assertEqual((self.directory / "core.gd").read_bytes(), (runtime.HERE / "core.gd").read_bytes())
        self.assertEqual((self.directory / "ASCHORBIT.pck").readlink(),
                         runtime.STORE / "zg-aschorbit-free/ASCHORBIT.pck")
        link = self.directory / "KARDYRON.pck"
        self.assertEqual(link.readlink(), runtime.STORE / "zg-kardyron/KARDYRON.pck")
        link.unlink()
        link.symlink_to("/tmp/KARDYRON.pck")
        with self.assertRaises(ValueError):
            runtime.verify_tree(self.directory)

    def test_modified_archives_and_cached_binaries_fail_closed(self):
        self.serve(self.data[:-1] + b"!")
        with self.assertRaises(ValueError):
            runtime.stage(self.root)
        self.assertFalse(self.directory.exists())
        cached = self.base / "zge1-cache/godot-4.8-arm64"
        cached.write_bytes(self.original[:-1] + b"!")
        with self.assertRaises(ValueError):
            runtime.stage(self.root)
        cached.unlink()
        cached.symlink_to(self.base / "arbitrary")
        with self.assertRaises(ValueError):
            runtime.stage(self.root)

    def test_pc_unchanged(self):
        pc = self.base / "x86_64"
        runtime.verify(pc, None)
        with self.assertRaises(ValueError):
            runtime.stage(pc)
        self.assertFalse(pc.exists())


if __name__ == "__main__":
    unittest.main()
