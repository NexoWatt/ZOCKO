"""Offline launch integration. All hardware, entitlement and screens are simulated."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import game_graphics as gfx
import native_games
import premium_service
import zocko_os

TV = """HDMI-1 connected 1280x720+0+0
   1280x720  60.00*
HDMI-2 connected primary 3840x2160+1280+0
   3840x2160  60.00+ 119.88*
"""
DECK = """eDP connected primary 1280x800+0+0 right
   800x1280   90.00*+
"""
STEAM = ["/usr/bin/flatpak", "run", "--user", "com.valvesoftware.Steam", "-applaunch"]
KEY = "steam:220"


class Graphics(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.file = self.home / "premium-graphics.json"
        self.enterContext(patch.multiple(gfx, PROFILES=self.home / "free.json", CACHE=self.home / "cache",
                                         _LAUNCHER=None))
        self.enterContext(patch.object(os, "getuid", return_value=1000))
        self.enterContext(patch.object(os, "geteuid", return_value=1000))
        self.enterContext(patch.object(native_games, "STORE", self.home / "games"))
        self.board = dict(ok=True, model="Raspberry Pi 5", arch="aarch64", cores=4, ramTotal=7860,
                          cpuModel="Cortex-A76", vulkan="V3D 7.1", accelerated=True)
        self.enterContext(patch.object(gfx.hardware, "request", return_value=self.board))
        self.probe = self.enterContext(patch.object(gfx.hardware, "_probe", return_value=TV))
        self.licence = self.enterContext(patch.object(premium_service, "handle", return_value=dict(ok=True, active=True)))

    def status(self, key=KEY):
        return zocko_os.request(dict(action="graphics-pro-status", id=key))

    def choose(self, key=KEY, resolution="2160p", fps=120):
        return zocko_os.request(dict(action="graphics-pro-set", id=key, resolution=resolution, fps=fps))

    def test_primary_output_changes_and_limits(self):
        info = self.status()
        self.assertTrue(info["ok"] and info["supported"] and info["fpsSupported"])
        self.assertEqual((info["active"], info["resolution"], info["targetFps"]), (False, "off", None))
        self.assertEqual(info["targets"], {"1080p": dict(width=1920, height=1080),
                                            "1440p": dict(width=2560, height=1440),
                                            "2160p": dict(width=3840, height=2160),
                                            "native": dict(width=3840, height=2160)})
        self.assertFalse(self.file.exists())
        self.assertTrue(self.choose()["active"])
        command = STEAM + ["220"]
        self.assertEqual(gfx.prepare(command), command + ["-w", "3840", "-h", "2160", "+fps_max", "120"])
        self.probe.return_value = DECK
        info = self.status()
        self.assertEqual((info["width"], info["height"], info["fps"], info["targetFps"]), (1280, 800, 120, 90))
        self.assertEqual(gfx.prepare(command), command + ["-w", "1280", "-h", "800", "+fps_max", "90"])
        self.probe.return_value = "HDMI connected primary 5120x2160+0+0\n   5120x2160  59.94*"
        self.assertEqual(gfx.prepare(command), command + ["-w", "3840", "-h", "1620", "+fps_max", "60"])
        self.probe.return_value = TV
        self.assertEqual(gfx.prepare(command)[-6:], ["-w", "3840", "-h", "2160", "+fps_max", "120"])
        self.assertTrue(all(call.args == ("/usr/bin/xrandr", "--current") for call in self.probe.call_args_list))
        self.assertTrue(all(call.args == ({"action": "premium-status"},) for call in self.licence.call_args_list))

    def test_native_ultrawide_and_high_refresh_on_pc(self):
        self.probe.return_value = "DP-1 connected primary 5120x1440+0+0\n   5120x1440  239.99*"
        for cap in (90, 144, 165, 180, 240, 360):
            info = self.choose(resolution="native", fps=cap)
            self.assertEqual((info["width"], info["height"], info["targetFps"]), (5120, 1440, min(cap, 240)))
            self.assertEqual(gfx.prepare(STEAM + ["220"])[-6:],
                             ["-w", "5120", "-h", "1440", "+fps_max", str(min(cap, 240))])
        self.probe.return_value = "DP-1 connected primary 2560x1440+0+0\n   2560x1440  360.00*"
        self.assertEqual(gfx.prepare(STEAM + ["220"])[-6:], ["-w", "2560", "-h", "1440", "+fps_max", "360"])
        self.assertEqual(self.choose("zlocal:native:wesnoth", "native", 360)["targetFps"], 120)

    def test_native_games_steam_and_wine(self):
        for slug, opts in (("pingus", ["--geometry", "2560x1440", "--fps", "30"]),
                           ("wesnoth", ["--resolution", "2560x1440", "--max-fps", "30"]),
                           ("supertux", ["--geometry", "2560x1440"]),
                           ("supertuxkart", ["--screensize=2560x1440"]), ("openttd", ["-r", "2560x1440"])):
            with self.subTest(slug=slug):
                result = self.choose("zlocal:native:" + slug, "1440p", 30)
                self.assertEqual(result["targetFps"], 30 if slug in ("pingus", "wesnoth") else None)
                root = native_games.STORE / os.uname().machine / slug
                argv = native_games._argv(native_games.GAMES[slug], root)
                self.assertEqual(gfx.prepare(argv), argv + opts)
        for app, opts in (("874390", ["-screen-width", "1920", "-screen-height", "1080"]),
                          ("996580", ["-ResX=1920", "-ResY=1080"]), ("1536610", ["-r", "1920x1080"])):
            with self.subTest(app=app):
                self.assertFalse(self.choose("steam:" + app, "1080p")["fpsSupported"])
                self.assertEqual(gfx.prepare(STEAM + [app]), STEAM + [app] + opts)
        prefix = "b" * 32
        self.assertEqual(self.choose("zlocal:exe:" + prefix, fps=60)["targetFps"], 60)
        wine = ["flatpak", "run", "--env=WINEPREFIX=/profiles/" + prefix, "org.winehq.Wine", "/game/Game Name.exe"]
        result = gfx.prepare(wine)
        self.assertIn("--env=DXVK_CONFIG=dxvk.maxFrameRate = 60", result)
        self.assertEqual(result[-2:], ["/desktop=ZOCKO,3840x2160", r"Z:\game\Game Name.exe"])

    def test_reversible_per_title_choice_and_explicit_free_reset(self):
        cmd = STEAM + ["220"]
        for mode in ("quality", "off", "auto"):
            with self.subTest(mode=mode):
                regular = dict(action="graphics-set", id=KEY, mode=mode)
                self.assertTrue(gfx.request(regular)["ok"])
                baseline = gfx.prepare(cmd)
                saved = gfx.PROFILES.read_bytes()
                self.assertTrue(self.choose()["ok"])
                self.assertNotEqual(baseline, gfx.prepare(cmd))
                info = gfx.request(dict(action="graphics-status", id=KEY))
                self.assertTrue(info["proActive"] and info["proSupported"])
                self.assertEqual(info["mode"], mode)
                self.assertFalse(self.choose(resolution="off")["active"])
                self.assertEqual(saved, gfx.PROFILES.read_bytes())
                self.assertEqual(gfx.prepare(cmd), baseline)
                self.assertTrue(self.choose()["active"])
                self.assertTrue(self.choose("steam:240")["active"])
                self.assertFalse(gfx.request(regular)["proActive"])
                self.assertEqual(gfx.prepare(cmd), baseline)
                self.assertTrue(self.status("steam:240")["active"])
                self.assertFalse(self.status()["active"])
        self.assertEqual(self.file.stat().st_mode & 0o077, 0)
        self.assertNotIn(str(self.home), self.file.read_text())

    def test_free_untouched_and_licence_loss_falls_back_offline(self):
        command = STEAM + ["220"]
        baseline = gfx.prepare(command)
        self.assertEqual(baseline[-6:], ["-w", "1280", "-h", "720", "+fps_max", "30"])
        self.licence.assert_not_called()
        self.assertTrue(self.choose()["ok"])
        self.assertFalse(gfx.PROFILES.exists())
        prior = self.file.read_bytes()
        for status in (dict(ok=False), dict(ok=False, active=True), dict(ok=True, active=False)):
            self.licence.return_value = status
            self.assertFalse(self.choose(resolution="1080p")["ok"])
            self.assertEqual(gfx.prepare(command), baseline)
            self.assertEqual(self.file.read_bytes(), prior)
        self.licence.side_effect = OSError("no store")
        self.assertEqual(gfx.prepare(command), baseline)
        self.assertFalse(gfx.PROFILES.exists())

    def test_unsupported_unknown_or_missing_display(self):
        for key in ("native:mrrescue", "native:luanti", "steam:123456"):
            self.assertFalse(self.status(key)["supported"])
            self.assertFalse(self.choose(key)["ok"])
        self.assertFalse(self.file.exists())
        self.assertTrue(self.choose()["active"])
        self.probe.return_value = ""
        self.assertEqual(self.status()["targets"], {})
        self.assertFalse(self.choose()["ok"])
        self.assertFalse(gfx.request(dict(action="graphics-status", id=KEY))["proActive"])
        self.assertEqual(gfx.prepare(STEAM + ["220"])[-6:], ["-w", "1280", "-h", "720", "+fps_max", "30"])
        self.probe.return_value = TV
        self.assertTrue(self.status()["active"])

    def test_reject_invalid_actions_and_unauthorised_access(self):
        for key in ("steam:0", "steam:220 -w", "rom:" + "a" * 32, "pack:game", "xbox", "cloud", "native:nope", []):
            self.assertFalse(self.choose(key)["ok"])
        for fps in (15, 143, 361, 60.0, False, "60", {}, None):
            self.assertFalse(self.choose(fps=fps)["ok"])
        for resolution in ("4k", "1920x1080", {}, [], False):
            self.assertFalse(self.choose(resolution=resolution)["ok"])
        params = dict(action="graphics-pro-set", id=KEY, resolution="2160p", fps=60)
        for extra in (dict(path="/tmp"), dict(width=3840), dict(emulator="retroarch"), dict(active=True)):
            self.assertFalse(zocko_os.request({**params, **extra})["ok"])
        with patch.object(os, "geteuid", return_value=0):
            self.assertFalse(self.choose()["ok"])
        self.licence.assert_not_called()
        self.assertFalse(self.file.exists())

    def test_corrupted_or_linked_settings_never_override_normal_launch(self):
        original = gfx.prepare(STEAM + ["220"])
        self.file.write_text('{"steam:220":["2160p",true]}')
        self.assertEqual(gfx.prepare(STEAM + ["220"]), original)
        self.assertFalse(self.choose()["ok"])
        outside = self.file.rename(self.home / "other.json")
        self.file.symlink_to(outside)
        before = outside.read_bytes()
        self.assertFalse(self.choose()["ok"])
        self.assertEqual(gfx.prepare(STEAM + ["220"]), original)
        self.assertEqual(outside.read_bytes(), before)
        self.assertTrue(self.file.is_symlink())


if __name__ == "__main__":
    unittest.main()
