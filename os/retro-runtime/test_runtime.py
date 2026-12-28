"""Small offline build checks. Run with python3 -B os/retro-runtime/test_runtime.py."""
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase, main, mock
import json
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

    def test_play_selects_glcore_and_pi_zink_only_for_exact_core(self):
        stub = self.root / "lib"
        stub.mkdir()
        wrapper = self.root / "wrapper"
        play = str(self.root / "cores/play_libretro.so")
        for arch, (_, _, loader) in build.PLATFORMS.items():
            script = (build.HERE / "zocko-retro").read_text()
            wrapper.write_text(script.replace("/opt/zocko-retro", str(self.root)).replace("@LOADER@", loader))
            executable = stub / loader
            executable.write_text('#!/bin/sh\nprintf "%s\\n" "${MESA_LOADER_DRIVER_OVERRIDE:-none}" '
                                  '"${VK_DRIVER_FILES:-none}" "$@"\n')
            executable.chmod(0o755)
            for core in (play, "/home/user/play_libretro.so", "/other.so"):
                for configs in ([], ["--appendconfig", "/run/a b.cfg|/run/settings.cfg"]):
                    game = ["-L", core, play]
                    out = subprocess.check_output(["sh", wrapper, *configs, *game], env={}, text=True).splitlines()
                    pi = arch == "aarch64" and core == play
                    self.assertEqual(out[:2], ["zink", str(self.root / "broadcom_icd.json")] if pi else ["none", "none"])
                    if core == play:
                        joined = "|".join([*configs[1:], str(self.root / "play.cfg")])
                        configs = ["--appendconfig", joined]
                    self.assertEqual(out[5:], [str(self.root / "retroarch"), *configs, *game])

    def test_play_vulkan_uses_only_broadcom_driver_in_glibc_runtime(self):
        source = self.root / "usr/share/vulkan/icd.d/broadcom_icd.json"
        source.parent.mkdir(parents=True)
        source.write_text(json.dumps({"ICD": {"api_version": "1.3.305", "library_path": "libvulkan_broadcom.so"}}))
        self.assertEqual(build.play_vulkan(self.root, self.root), {"libvulkan_broadcom.so", "libvulkan.so.1"})
        entry = json.loads((self.root / source.name).read_text())["ICD"]
        self.assertEqual(entry, {"library_path": "/opt/zocko-retro/lib/libvulkan_broadcom.so", "api_version": "1.3.305"})
        source.write_text(json.dumps({"ICD": {"library_path": "/unwanted"}}))
        with self.assertRaises(ValueError):
            build.play_vulkan(self.root, self.root)


if __name__ == "__main__":
    main()
