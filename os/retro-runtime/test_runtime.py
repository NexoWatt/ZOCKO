"""Small offline build checks. Run with python3 -B os/retro-runtime/test_runtime.py."""
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase, main, mock
import os
import subprocess

import build


class RuntimeTests(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def test_bad_cache_and_mirror_never_replace_verified_data(self):
        target = self.root / "file.deb"
        target.write_bytes(b"old")
        responses = iter([b"bad", b"yes"])

        def curl(cmd):
            Path(cmd[-2]).write_bytes(next(responses))
            return SimpleNamespace(returncode=0)

        digest = sha256(b"yes").hexdigest()
        with mock.patch.object(build.sp, "run", side_effect=curl) as run:
            for _ in range(2):
                build.fetch(target, "pool/main/file.deb", digest, "3")
            self.assertEqual(run.call_count, 2)
            self.assertTrue(run.call_args.args[0][-1].startswith(build.BACKUP))
        self.assertEqual(target.read_bytes(), b"yes")

    def test_invalid_signature_stops_before_index_download(self):
        (self.root / "InRelease").write_bytes(b"untrusted")
        with mock.patch.object(build, "fetch") as get:
            with self.assertRaises(subprocess.CalledProcessError):
                build.signed_indices(self.root, "amd64", self.root)
            get.assert_not_called()

    def test_wrapper_keeps_paths_and_drops_inherited_library_environment(self):
        for arch, (_, _, loader) in build.PLATFORMS.items():
            dest = self.root / arch
            (dest / "lib").mkdir(parents=True)
            script = (build.HERE / "zocko-retro").read_text()
            script = script.replace("/opt/zocko-retro", str(dest)).replace("@LOADER@", loader)
            wrapper = dest / "wrapper"
            wrapper.write_text(script)
            stub = dest / "lib" / loader
            stub.write_text('#!/bin/sh\n[ -z "$LD_LIBRARY_PATH" ] || exit 1\nprintf "%s\\n" "$@"\n')
            stub.chmod(0o755)
            arguments = ["-L", "/home/zocko/.local/share/zocko/retro/core.so", "a game $(false).zip"]
            actual = subprocess.check_output(["sh", wrapper, *arguments],
                                             env={**os.environ, "LD_LIBRARY_PATH": "/unwanted"},
                                             text=True).splitlines()
            self.assertEqual(actual, ["--inhibit-cache", "--library-path", str(dest / "lib"),
                                      str(dest / "retroarch"), *arguments])
            if arch == "aarch64":
                builtin = str(dest / "cores/mupen64plus_next_libretro.so")
                for core, frontend in ((builtin, "retroarch-gles3"),
                                       ("/home/user/mupen64plus_next_libretro.so", "retroarch"),
                                       (str(dest / "cores/gearcoleco_libretro.so"), "retroarch")):
                    for config in ([], ["--appendconfig", "/run/pads 1.cfg"]):
                        args = [*config, "-L", core, "Game With Spaces.z64"]
                        actual = subprocess.check_output(["sh", wrapper, *args], text=True).splitlines()
                        self.assertEqual(actual[3:], [str(dest / frontend), *args])

    def test_wrong_elf_rejected(self):
        path = self.root / "test"
        path.write_bytes(b"\x7fELF\x02\x01" + bytes(12) + bytes([183, 0]))
        build.check_elf(path, "aarch64-linux-gnu")
        with self.assertRaises(ValueError):
            build.check_elf(path, "x86_64-linux-gnu")


if __name__ == "__main__":
    main()
