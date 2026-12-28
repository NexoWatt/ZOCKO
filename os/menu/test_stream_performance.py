"""Offline launch checks against simulated Pi 5 device-tree and DRM nodes."""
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
