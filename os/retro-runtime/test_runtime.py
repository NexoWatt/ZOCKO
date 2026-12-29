"""Small offline build checks. Run with python3 -B os/retro-runtime/test_runtime.py."""
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase, main, mock
import json
import os
import subprocess
import sys

import build
sys.path.insert(0, str(build.HERE.parent / "extra-cores"))
import zocko_cores


class RuntimeTests(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def test_steam_lsof_bundle_is_private_and_uses_matching_arm_libraries(self):
        sysroot = self.root / "sys"
        binary = sysroot / "usr/bin/lsof"
        binary.parent.mkdir(parents=True)
        libs = sysroot / "usr/lib/aarch64-linux-gnu"
        libs.mkdir(parents=True)
        dest = self.root / "opt/zocko-steam-ipc"
        loader = "ld-linux-aarch64.so.1"
        header = b"\x7fELF\x02\x01" + bytes(12) + b"\xb7\x00"
        binary.write_bytes(header)
        for soname in (loader, "liblsof.so.0", "libtirpc.so.3", "libc.so.6", "libunrelated.so.1"):
            (libs / soname).write_bytes(header)
        deps = {"lsof":{"libtirpc.so.3"}, "libtirpc.so.3":{"libc.so.6"}, "libc.so.6":{loader}}
        with mock.patch.object(build,"dependencies",side_effect=lambda f: deps.get(f.name,set())):
            build.steam_ipc(sysroot, dest)
            (libs/"libtirpc.so.3").write_bytes(b"not an ARM ELF")
            with self.assertRaises(ValueError):
                build.steam_ipc(sysroot, self.root/"bad")
        lib = dest/"lib"
        self.assertEqual({p.name for p in lib.iterdir()},
                         {"lsof", loader, "liblsof.so.0", "libtirpc.so.3", "libc.so.6"})
        self.assertTrue({"libtirpc3t64","liblsof0","lsof"} <= build.STEAM_IPC)
        for f in (lib/"lsof",lib/loader,dest/"bin/lsof"):
            self.assertEqual(f.stat().st_mode & 0o7777,0o755)
        wrapper = dest/"bin/lsof"
        wrapper.write_text(wrapper.read_text().replace("/opt/zocko-steam-ipc",str(dest)))
        (lib/loader).write_text('#!/bin/sh\nprintf "%s\\n" "${LD_LIBRARY_PATH:-empty}" "$@"\n')
        flags = ["-P","-F","upnR","-i","TCP@127.0.0.1:12345"]
        actual = subprocess.check_output([wrapper,*flags], env={"LD_LIBRARY_PATH":"/steam"},text=True)
        self.assertEqual(actual.splitlines(),["empty","--inhibit-cache","--library-path",str(lib),
                                             str(lib/"lsof"),*flags])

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

    def test_xbox_native_vulkan_is_pi_only_and_preserves_session_options(self):
        stub = self.root / "lib"
        stub.mkdir()
        wrapper = self.root / "wrapper"
        directory = Path("/home/zocko/.local/share/zocko/retro")
        xemu = str(self.root / "cores" / zocko_cores.filename("xemu"))
        edge = str(self.root / "cores" / zocko_cores.filename("xenia_edge"))
        cores = (xemu, edge)
        self.assertTrue({"liblz4.so.1", "libfontconfig.so.1", "libepoxy.so.0",
                         "libusb-1.0.so.0", "libsamplerate.so.0"} <= build.XBOX_LIBS)
        paths = [*cores, "/other.so"]
        for core in cores:
            name = Path(core).name
            paths.extend([f"/home/user/{name}", core.replace("/cores/", "/cores-old/"),
                          str(zocko_cores.target(name.removesuffix("_libretro.so"), "aarch64", directory))])
        for arch, (_, _, loader) in build.PLATFORMS.items():
            script = (build.HERE / "zocko-retro").read_text()
            wrapper.write_text(script.replace("/opt/zocko-retro", str(self.root)).replace("@LOADER@", loader))
            executable = stub / loader
            executable.write_text('#!/bin/sh\nprintf "%s\\n" "${MESA_LOADER_DRIVER_OVERRIDE:-none}" '
                                  '"${VK_DRIVER_FILES:-none}" "$@"\n')
            executable.chmod(0o755)
            for path in paths:
                for settings in ([], ["--appendconfig", "/run/pads 1.cfg|/run/xbox.cfg"]):
                    # xemu also accepts a dashboard start without a disc.
                    # A core-like content name must never select the driver.
                    game = ["-L", path] if path == xemu else ["-L", path, edge]
                    out = subprocess.check_output(["sh", wrapper, *settings, *game], env={}, text=True).splitlines()
                    xbox = arch == "aarch64" and path in cores
                    self.assertEqual(out[:2], ["none", str(self.root / "broadcom_icd.json") if xbox else "none"])
                    if xbox:
                        joined = "|".join([*settings[1:], str(self.root / "xbox-vulkan.cfg")])
                        settings = ["--appendconfig", joined]
                    self.assertEqual(out[5:], [str(self.root / "retroarch"), *settings, *game])
        config = (build.HERE / "xbox-vulkan.cfg").read_text()
        self.assertIn('video_driver = "vulkan"', config)
        self.assertIn('video_context_driver = "vk_x"', config)
        self.assertNotIn("system_directory", config)
        self.assertNotIn("savefile_directory", config)

    def test_xbox_first_vulkan_frame_uses_the_entire_display(self):
        # Openbox may still be adding decorations when vk_x sizes its swapchain.
        # Keep the common fullscreen policy and the HDMI mode selected by ZOCKO.
        session = (build.HERE.parent / "menu/retroarch-play.cfg").read_text()
        profile = (build.HERE / "xbox-vulkan.cfg").read_text()
        options = {}
        for line in (session + "\n" + profile).splitlines():
            if line.startswith("video_"):
                name, value = line.split("=", 1)
                options[name.strip()] = value.strip().strip('"')
        self.assertEqual(options["video_fullscreen"], "true")
        self.assertEqual(options["video_windowed_fullscreen"], "true")
        self.assertEqual(options["video_window_show_decorations"], "false")
        self.assertNotIn("video_fullscreen_x", options)
        self.assertNotIn("video_fullscreen_y", options)


if __name__ == "__main__":
    main()
