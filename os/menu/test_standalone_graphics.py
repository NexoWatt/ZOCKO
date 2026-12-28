"""Exercise the real session fragments and launch options without native games."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import game_graphics
import standalone_graphics


class StandaloneGraphics(unittest.TestCase):
    def setUp(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.run = home / "run"
        self.ini = home / "config/ppsspp/PSP/SYSTEM/ppsspp.ini"
        self.ini.parent.mkdir(parents=True)
        self.enterContext(patch.dict(os.environ, XDG_CONFIG_HOME=str(home / "config"),
                                     XDG_RUNTIME_DIR=str(self.run)))
        self.dolphin = ["/usr/bin/dolphin-emu", "-C", "Wiimote.Wiimote1.Source=2",
                        "-b", "-e", "/game/Title One.wbfs"]
        self.psp = ["/usr/bin/PPSSPPQt", "/game/Title One.iso"]

    def prepare(self, args, backend, level=1, mode="auto"):
        profile = dict(backend=backend, level=level, scale=(1, 2, 4)[level], mode=mode)
        return standalone_graphics.prepare(args, profile, game_graphics._read, game_graphics._fragment)

    def test_shader_warmup_and_anisotropy_keep_input_and_game_timing(self):
        for level in range(3):
            with self.subTest(level=level):
                result = self.prepare(self.dolphin, "dolphin", level)
                self.assertEqual(result[-5:], self.dolphin[1:])
                self.assertIn("GFX.Settings.WaitForShadersBeforeStarting=True", result)
                self.assertIn(f"GFX.Settings.InternalResolution={1 << level}", result)
                anisotropy = [a for a in result if "MaxAnisotropy" in a]
                self.assertEqual(anisotropy, [f"GFX.Enhancements.MaxAnisotropy={level}"] if level else [])
                self.assertNotRegex(" ".join(result), "FrameSkip|VISkip|Clock|Speed|VSync|ShaderCompilationMode")
                self.assertEqual(self.prepare(result, "dolphin", level), result)
        self.assertFalse(self.run.exists())

    def test_dolphin_explicit_flags_win(self):
        args = [self.dolphin[0], "-C", "GFX.Settings.InternalResolution=1",
                "--config=GFX.Settings.WaitForShadersBeforeStarting=False", "--exec", "/games/Test.iso"]
        result = self.prepare(args, "dolphin")
        self.assertEqual(result[-5:], args[1:])
        self.assertNotIn("GFX.Settings.WaitForShadersBeforeStarting=True", result)
        self.assertNotIn("GFX.Settings.InternalResolution=2", result)
        self.assertIn("GFX.Settings.SSAA=False", result)

    def test_psp_texture_filtering_keeps_cpu_and_settings(self):
        self.ini.write_text("[Other]\nCPUCore = 0\n[CPU]\nCPUCore = 3\n[Graphics]\nFrameSkip = 2\n",
                            encoding="utf-8-sig")
        original = self.ini.read_bytes()
        for level, af in enumerate((0, 2, 3)):
            with self.subTest(level=level):
                result = self.prepare(self.psp, "ppsspp", level)
                self.assertEqual(result[1], "-J")
                self.assertEqual(result[-2:], ["--fullscreen", self.psp[-1]])
                ini = Path(result[2].removeprefix("--appendconfig="))
                self.assertEqual(ini.parent, self.run)
                self.assertEqual(ini.stat().st_mode & 0o077, 0)
                self.assertEqual(ini.read_text().splitlines(), [
                    "[Graphics]", f"InternalResolution = {1 << level}",
                    f"AnisotropyLevel = {af}", "TexScalingLevel = 1"])
                self.assertEqual(self.prepare(result, "ppsspp", level), result)
                self.assertEqual(self.ini.read_bytes(), original)

    def test_psp_ambiguous_or_unknown_cpu_is_left_alone(self):
        for text in ("CPUCore = 8", "CPUCore =", "CPUCore = 1\nCPUCore = 0"):
            self.ini.write_text("[CPU]\n" + text)
            self.assertEqual(self.prepare(self.psp, "ppsspp"), self.psp)
        self.assertFalse(self.run.exists())

    def test_only_supported_games_and_profiles_receive_options(self):
        for args, backend in ((self.dolphin, "dolphin"), (self.psp, "ppsspp")):
            self.assertEqual(self.prepare(args, backend, mode="off"), args)
            for other in (args[:1], [args[0], "relative.iso"], ["flatpak", *args]):
                self.assertEqual(self.prepare(other, backend), other)
        self.assertFalse(self.run.exists())


if __name__ == "__main__":
    unittest.main()
