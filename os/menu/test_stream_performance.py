"""Offline launch checks against simulated Pi 5 device-tree and DRM nodes."""
from contextlib import ExitStack
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import stream_performance as stream


class StreamTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, {}, clear=True))
        self.machine = self.enterContext(patch.object(os, "uname", return_value=SimpleNamespace(machine="aarch64")))
        self.enterContext(patch.object(stream.boost, "DT", root / "compatible"))
        self.enterContext(patch.object(stream, "DRM", root / "drm"))
        self.enterContext(patch.object(stream, "RENDER", root / "dri"))
        self.enterContext(patch.multiple(stream, RUN=root/"run", MOUNTS=root/"mounts", MEMINFO=root/"meminfo"))
        self.enterContext(patch.object(stream.boost, "ENABLED",root/"cpu"))
        self.enterContext(patch.multiple(stream.cloud_boost, ENABLED=root/"extended",USER=os.geteuid()))
        stream.boost.DT.write_bytes(b"raspberrypi,5-model-b\0brcm,bcm2712\0")
        stream.RENDER.mkdir()
        self.device = stream.RENDER / "renderD129"
        self.device.touch()
        self.driver = stream.DRM / "renderD129/device/uevent"
        self.driver.parent.mkdir(parents=True)
        self.driver.write_text("DRIVER=v3d\nOF_NAME=v3d\n")
        self.argv = ["/usr/bin/chromium", "--user-data-dir=/home/zocko/.local/share/zocko-luna",
                     "--profile-directory=Default", "--class=ZockoStream", "--start-fullscreen",
                     "--load-extension=/usr/share/zocko/download-keeper,/usr/share/zocko/web-keyboard",
                     "--ozone-platform=x11", "--force-dark-mode", "--disable-features=Translate",
                     "--", "https://luna.amazon.de/?q=--disable-gpu"]

    def test_only_supported_compositor_settings_and_no_changes_to_original(self):
        original = self.argv.copy()
        tuned = stream.tune(self.argv)
        self.assertEqual(self.argv, original)
        self.assertEqual(tuned, [*original[:-2],
                                 "--enable-features=DefaultEnableGpuRasterization,SharedImageStubHighPriority",
                                 "--enable-gpu-memory-buffer-compositor-resources", "--enable-zero-copy",
                                 *original[-2:]])
        self.assertEqual(stream.tune(tuned), tuned)

    def test_other_windows_browsers_and_arguments_do_not_probe_hardware(self):
        for before, after in (("--class=ZockoStream", "--class=ZockoConsole"),
                              ("--class=ZockoStream", "--class=ZockoBrowser"),
                              ("--class=ZockoStream", "--class=ZockoCatalog"),
                              ("--class=ZockoStream", "--class=ZockoStreamX"),
                              ("/usr/bin/chromium", "/tmp/chromium"),
                              ("--ozone-platform=x11", "--ozone-platform=wayland"),
                              (self.argv[-1], "file:///local")):
            argv = [after if s == before else s for s in self.argv]
            with patch.object(stream, "_v3d_available") as probe:
                self.assertEqual(stream.tune(argv), argv)
                probe.assert_not_called()
        for argv in ([], self.argv[:-2], [*self.argv[:-2], "--class=ZockoBrowser", *self.argv[-2:]],
                     [*self.argv[:-2], "--ozone-platform=wayland", *self.argv[-2:]],
                     [*self.argv, "--", "https://example.org"]):
            self.assertEqual(stream.tune(argv), argv)

    def intel(self):
        self.machine.return_value.machine = "x86_64"
        self.enterContext(patch("stream_session.PROFILES", stream.cloud_boost.PROFILES))
        self.enterContext(patch.object(stream.hardware, "intel_compact", return_value=True))
        self.intel_render = self.enterContext(patch.object(stream.hardware, "intel_render",
                                                           return_value=Path("/dev/dri/renderD129")))
        self.va = self.enterContext(patch.object(stream.hardware, "va_h264", return_value=True))

    def test_compact_amd_honours_the_measured_decoder_and_explicit_choice(self):
        self.machine.return_value.machine = "x86_64"
        self.enterContext(patch("stream_session.PROFILES", stream.cloud_boost.PROFILES))
        self.enterContext(patch.object(stream.hardware, "intel_compact", return_value=False))
        self.enterContext(patch.object(stream.hardware, "intel_render", side_effect=AssertionError))
        node = Path("/dev/dri/renderD129")
        adapter = self.enterContext(patch.object(stream.hardware, "compact_adapter", return_value=("amdgpu", node)))
        probe = self.enterContext(patch.object(stream.hardware, "va_h264"))
        for support in (True, False, None):
            probe.return_value = support
            args = stream.tune(self.argv)
            self.assertIn("--enable-zero-copy", args)
            self.assertEqual("AcceleratedVideoDecodeLinuxGL" in " ".join(args), support is True)
            probe.assert_called_with(node, background=True)
        with patch.dict(os.environ, {"DRI_PRIME":"1"}):
            self.assertEqual(stream.tune(self.argv), self.argv)
        adapter.return_value = (None, None)
        self.assertEqual(stream.tune(self.argv), self.argv)

    def test_intel_activation_is_scoped_idempotent_and_respects_decoder_overrides(self):
        self.intel()
        feature = "AcceleratedVideoDecodeLinuxGL"
        result = stream.tune(self.argv)
        key, = [s for s in result if s.startswith("--enable-features=")]
        self.assertIn(feature, key)
        self.assertIn("DefaultEnableGpuRasterization", key)
        self.assertIn("--enable-zero-copy", result)
        self.assertEqual(stream.tune(result), result)
        self.va.assert_called_once_with(self.intel_render.return_value, background=True)
        self.assertEqual(result[-2:], self.argv[-2:])
        self.assertFalse(any(s in result for s in ("--ignore-gpu-blocklist", "--no-sandbox",
                                                    "--disable-gpu-driver-bug-workaround")))
        for flag in ("--disable-features="+feature, "--disable-accelerated-video-decode"):
            argv = [*self.argv[:-3], flag, *self.argv[-2:]]
            self.assertFalse(any(feature in s for s in stream.tune(argv) if s.startswith("--enable-features=")))
        self.va.assert_called_once()
        for name in ("DRI_PRIME", "LIBVA_DRIVER_NAME", "LIBVA_DRIVERS_PATH"):
            with patch.dict(os.environ, {name:"custom"}):
                self.assertEqual(stream.tune(self.argv), self.argv)
        for profile in (self.argv[1]+"-compat", "--user-data-dir=/other"):
            argv = [self.argv[0], profile, *self.argv[2:]]
            self.assertEqual(stream.tune(argv), argv)
        for supported in (False, None):
            self.va.return_value = supported
            self.assertNotIn(feature, " ".join(stream.tune(self.argv)))
        self.intel_render.return_value = None
        self.assertEqual(stream.tune(self.argv), self.argv)

    def test_intel_tmpfs_is_private_bounded_and_independent_of_pi_boost(self):
        self.intel()
        runtime = stream.RUN/"user/1000"
        runtime.mkdir(mode=0o700,parents=True)
        stream.MOUNTS.write_text(f"1 0 0:1 / {stream.RUN} rw - tmpfs tmpfs rw\n")
        self.enterContext(patch.object(stream.shutil, "disk_usage", return_value=SimpleNamespace(free=2**30)))
        argv = [*self.argv[:-2],"--disable-background-mode",*self.argv[-2:]]
        for kb, mb in ((5000000,32),(3000000,16),(1500000,0)):
            stream.MEMINFO.write_text(f"MemAvailable: {kb} kB\n")
            args = stream.tune(argv)
            self.assertEqual([x for x in args if x.startswith("--disk-cache-size=")],
                             [f"--disk-cache-size={mb*1024**2}"] if mb else [])
            env = stream.mesa_environment(args)
            self.assertIsNone(env)  # Keep the Intel shader cache warm across launches.
            with ExitStack() as stack:
                scoped, _, scratch = stream.private_caches(args,env,stack)
                self.assertEqual(scratch is not None, bool(mb))
                self.assertIn(argv[1], scoped)
                if mb:
                    folder = Path(next(x.split("=",1)[1] for x in scoped if x.startswith("--disk-cache-dir=")))
                    self.assertTrue(folder.is_dir() and folder.name.startswith("session-"))
            if mb:
                self.assertFalse(folder.exists())
        stream.MEMINFO.write_text("MemAvailable: 6000000 kB\n")
        stream.MOUNTS.write_text(f"1 0 0:1 / {stream.RUN} rw - tmpfs tmpfs rw\n2 0 0:1 / {runtime} rw - tmpfs tmpfs rw\n")
        self.assertFalse(any(x.startswith("--disk-cache-") for x in stream.tune(argv)))

    def test_temporary_cache_only_with_consent_private_tmpfs_and_headroom(self):
        user = stream.RUN/"user/1000"
        user.mkdir(mode=0o700,parents=True)
        stream.MOUNTS.write_text(f"1 0 0:1 / {stream.RUN} rw - tmpfs tmpfs rw\n")
        flags = self.argv[1:-2]
        stream.MEMINFO.write_text("MemAvailable: 6000000 kB\n")
        stream.boost.ENABLED.touch()
        self.assertFalse(stream.cache_flags(flags))
        stream.cloud_boost.ENABLED.touch()
        with patch.object(stream.shutil,"disk_usage",return_value=SimpleNamespace(free=2**30)):
            tuned = stream.tune(self.argv)
            self.assertIn("--disk-cache-size=33554432",tuned)
            self.assertIn("--disk-cache-dir="+str(user/"zocko-cache-luna"),tuned)
            self.assertEqual(tuned[1],self.argv[1])
            self.assertEqual(stream.tune(tuned),tuned)
            stream.MEMINFO.write_text("MemAvailable: 2900000 kB\n")
            self.assertIn("--disk-cache-size=16777216",stream.tune(self.argv))
            for flag in ("--disk-cache-size=9","--disk-cache-dir=/data","--user-data-dir=/other"):
                self.assertFalse(stream.cache_flags([*flags,flag]))
            self.assertFalse(stream.cache_flags([flags[0]+"-compat",*flags[1:]]))
            self.assertIn("--disk-cache-dir="+str(user/"zocko-cache-xbox"),
                          stream.cache_flags([flags[0].replace('luna','xbox'),*flags[1:]]))
            (user/"zocko-cache-luna").rmdir()
            (user/"zocko-cache-luna").symlink_to(user/"zocko-cache-xbox")
            self.assertFalse(stream.cache_flags(flags))
            (user/"zocko-cache-luna").unlink()
            user.chmod(0o755)
            self.assertFalse(stream.cache_flags(flags))
            user.chmod(0o700)
            for text in ("","MemAvailable: 123 kB","MemAvailable: 9000000 bytes"):
                stream.MEMINFO.write_text(text)
                self.assertFalse(stream.cache_flags(flags))
            stream.MEMINFO.write_text("MemAvailable: 6000000 kB\n")
            stream.MOUNTS.write_text(f"1 0 0:1 / {stream.RUN} rw - ext4 ext4 rw\n")
            self.assertFalse(stream.cache_flags(flags))
        stream.MOUNTS.write_text(f"1 0 0:1 / {stream.RUN} rw - tmpfs tmpfs rw\n")
        with patch.object(stream.shutil,"disk_usage",return_value=SimpleNamespace(free=2**20)):
            self.assertFalse(stream.cache_flags(flags))

    def private(self, resources):
        user = stream.RUN/"user/1000"
        user.mkdir(mode=0o700,parents=True,exist_ok=True)
        stream.MOUNTS.write_text(f"1 0 0:1 / {stream.RUN} rw - tmpfs tmpfs rw\n")
        disk = user/"zocko-cache-luna"
        shaders = user/"zocko-shaders-luna"
        for folder in (disk, shaders):
            folder.mkdir(mode=0o700,exist_ok=True)
        args = [*self.argv[:-2],"--disable-background-mode","--disk-cache-dir="+str(disk),
                "--disk-cache-size=33554432",*self.argv[-2:]]
        env = {"MESA_SHADER_CACHE_DIR":str(shaders)}
        with patch("stream_session.PROFILES",stream.cloud_boost.PROFILES):
            tuned, newenv, scratch = stream.private_caches(args,env,resources)
        self.assertIsNotNone(scratch)
        self.assertEqual(env["MESA_SHADER_CACHE_DIR"],str(shaders))
        target = Path(next(s.split("=",1)[1] for s in tuned if s.startswith("--disk-cache-dir=")))
        self.assertEqual(target.parent,disk)
        return target, Path(newenv["MESA_SHADER_CACHE_DIR"]), scratch

    def test_only_the_finished_sessions_temporary_cache_is_removed(self):
        with ExitStack() as other:
            other_disk,other_shader,_ = self.private(other)
            with ExitStack() as resources:
                disk,shader,scratch=self.private(resources)
                self.assertNotEqual(disk,other_disk)
                self.assertNotEqual(shader,other_shader)
                foreign = disk.parent/'existing'
                foreign.write_text('leave')
                (disk/'content').write_text('cache')
                (shader/'link').symlink_to(other_disk)
                (other_disk/'login').write_text('untouched')
                scratch.proc=SimpleNamespace(pid=40,poll=lambda:0)
                with patch("game_sessions.session_busy",return_value=False) as busy:
                    resources.close()
                    busy.assert_called_once_with(40)
            self.assertFalse(disk.exists() or shader.exists())
            self.assertEqual(foreign.read_text(),'leave')
            self.assertEqual((other_disk/'login').read_text(),'untouched')
        self.assertFalse(other_disk.exists() or other_shader.exists())

    def test_scratch_retained_for_live_owner_children_or_path_replacement(self):
        for code in (None,0):
            with patch("game_sessions.session_busy",return_value=True), patch.object(stream.time,"sleep"), ExitStack() as resources:
                disk,shader,scratch=self.private(resources)
                scratch.proc=SimpleNamespace(pid=40,poll=lambda:code)
            self.assertTrue(disk.is_dir() and shader.is_dir())
        with ExitStack() as resources:
            disk,shader,_=self.private(resources)
            disk.rmdir()
            disk.symlink_to(shader.parent)
            shader.rmdir()
            shader.mkdir(mode=0o700)
            (shader/'user-file').write_text('remain')
        self.assertTrue(disk.is_symlink())
        self.assertEqual((shader/'user-file').read_text(),'remain')

    def test_mesa_driver_cache_only_for_verified_cloud_boost_in_private_tmpfs(self):
        user = stream.RUN/"user/1000"
        user.mkdir(mode=0o700,parents=True)
        stream.MOUNTS.write_text(f"1 0 0:1 / {stream.RUN} rw - tmpfs tmpfs rw\n")
        stream.MEMINFO.write_text("MemAvailable: 6000000 kB\n")
        stream.boost.ENABLED.touch()
        stream.cloud_boost.ENABLED.touch()
        with patch.object(stream.shutil,"disk_usage",return_value=SimpleNamespace(free=2**30)):
            args = stream.tune(self.argv)
            dest = user/"zocko-shaders-luna"
            env = stream.mesa_environment(args)
            self.assertEqual(env["MESA_SHADER_CACHE_DIR"], str(dest))
            self.assertEqual(env["MESA_SHADER_CACHE_MAX_SIZE"], "16M")
            self.assertTrue(dest.is_dir() and not dest.stat().st_mode & 0o077)
            self.assertNotIn("MESA_SHADER_CACHE_DIR", os.environ)
            for flag in ("--disable-gpu","--use-gl=egl","--disk-cache-dir=/data","--class=ZockoConsole"):
                self.assertIsNone(stream.mesa_environment([args[0],flag,*args[1:]]))
            for setting in ("MESA_SHADER_CACHE_DIR","MESA_DISK_CACHE_SINGLE_FILE","LIBGL_ALWAYS_SOFTWARE"):
                with patch.dict(os.environ,{setting:"1"}):
                    self.assertIsNone(stream.mesa_environment(args))
            stream.MEMINFO.write_text("MemAvailable: 3000000 kB\n")
            self.assertIsNone(stream.mesa_environment(args))
            self.assertIsNone(stream.mesa_environment(stream.tune(self.argv)))
            stream.MEMINFO.write_text("MemAvailable: 6000000 kB\n")
            dest.rmdir()
            dest.symlink_to(user)
            self.assertIsNone(stream.mesa_environment(args))
            dest.unlink()
            stream.cloud_boost.ENABLED.unlink()
            self.assertIsNone(stream.mesa_environment(args))
            self.assertFalse(dest.exists())

    def test_missing_or_unusable_hardware_falls_back_to_stock(self):
        self.machine.return_value.machine = "x86_64"
        self.assertEqual(stream.tune(self.argv), self.argv)
        self.machine.return_value.machine = "aarch64"
        with patch.object(os, "access", return_value=False):
            self.assertEqual(stream.tune(self.argv), self.argv)
        self.driver.write_text("DRIVER=v3d-test\n")
        self.assertEqual(stream.tune(self.argv), self.argv)
        self.driver.write_text("DRIVER=v3d\n")
        stream.boost.DT.write_bytes(b"raspberrypi,4-model-b\0brcm,bcm2711\0")
        self.assertEqual(stream.tune(self.argv), self.argv)
        stream.boost.DT.unlink()
        self.assertEqual(stream.tune(self.argv), self.argv)

    def test_explicit_overrides_win(self):
        for flag in ("--disable-gpu", "--disable-gpu-compositing", "--disable-gpu-rasterization",
                     "--disable-zero-copy", "--disable-gpu-memory-buffer-compositor-resources",
                     "--use-angle=swiftshader", "--use-gl=egl"):
            argv = [*self.argv[:-2], flag, *self.argv[-2:]]
            self.assertEqual(stream.tune(argv), argv)
        for name in ("LIBGL_ALWAYS_SOFTWARE", "MESA_LOADER_DRIVER_OVERRIDE", "CHROMIUM_USER_FLAGS"):
            with patch.dict(os.environ, {name: "1"}):
                self.assertEqual(stream.tune(self.argv), self.argv)

    def test_merge_uses_one_feature_switch_and_preserves_trials_and_opt_outs(self):
        argv = [*self.argv[:-3], "--enable-features=Other<Trial:param/value",
                "--disable-features=Translate,DefaultEnableGpuRasterization", *self.argv[-2:]]
        result = stream.tune(argv)
        self.assertEqual([s for s in result if s.startswith("--enable-features=")],
                         ["--enable-features=Other<Trial:param/value,SharedImageStubHighPriority"])
        self.assertIn(argv[-3], result)
        self.assertEqual(stream.tune(result), result)
        empty = [*self.argv[:-2], "--enable-features=", *self.argv[-2:]]
        self.assertEqual(stream.tune(empty), stream.tune(self.argv))


if __name__ == "__main__":
    unittest.main()
