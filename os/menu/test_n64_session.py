"""N64 launch profiles and lifetimes using ZOCKO's own colour bars only."""
from contextlib import ExitStack
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import ANY, patch
import zipfile

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "os/menu"), str(ROOT / "nativecores")]
import game_graphics
import n64_file
import n64_session as n64
from probe_n64 import cartridge
import zocko_os


class N64Session(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.run = self.home / "run"
        self.run.mkdir(mode=0o700)
        self.enterContext(patch.object(n64_file, "RUNTIME", self.run))
        self.enterContext(patch.object(game_graphics, "_runtime", return_value=self.run))
        self.enterContext(patch.object(game_graphics, "PROFILES", self.home / "profiles.json"))
        marker = self.home / "os-id"
        marker.touch()
        self.enterContext(patch.multiple(zocko_os, OS_ID=marker, _last_emulator=None))
        self.bars = cartridge()
        self.game = self.home / "Farbtest 1.zip"
        with zipfile.ZipFile(self.game, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("internal.z64", self.bars)
        self.args = ["/usr/local/bin/zocko-retro", "--appendconfig", "pads.cfg",
                     "-L", "/opt/zocko-retro/cores/mupen64plus_next_libretro.so", str(self.game)]

    def test_exact_core_options_and_profile_isolation(self):
        for mode, cpu, size, copy in (("auto", "dynamic_recompiler", "320x240", "Async"),
                                      ("smooth", "dynamic_recompiler", "320x240", "Async"),
                                      ("quality", "dynamic_recompiler", "640x480", "Async"),
                                      ("detail", "dynamic_recompiler", "960x720", "Async"),
                                      ("video", "dynamic_recompiler", "320x240", "Sync"),
                                      ("cpu", "cached_interpreter", "320x240", "Sync")):
            with self.subTest(mode=mode):
                settings = n64.options(mode).splitlines()
                for key, value in {"cpucore": cpu, "43screensize": size, "EnableCopyColorToRDRAM": copy,
                                   "rdp-plugin": "gliden64", "rsp-plugin": "hle", "Framerate": "Original",
                                   "ThreadedRenderer": str(mode == "smooth"),
                                   "EnableFBEmulation": "True", "EnableCopyDepthToRDRAM": "Software",
                                   "aspect": "4:3", "MultiSampling": "0", "FXAA": "0"}.items():
                    self.assertIn(f'mupen64plus-{key} = "{value}"', settings)
                config = n64.config(mode, self.run / "game.opt", True).splitlines()
                self.assertIn('video_context_driver = "egl_x"', config)
                self.assertIn('video_driver = "gl"', config)
                self.assertIn('global_core_options = "true"', config)
                for key in ("video_threaded", "video_scale_integer", "video_shader_enable", "config_save_on_exit"):
                    self.assertIn(f'{key} = "false"', config)
                for key in ("game_specific_options", "auto_overrides_enable"):
                    self.assertIn(f'{key} = "false"', config)
                for key in ("savestate_auto_load", "savestate_auto_save"):
                    self.assertEqual(f'{key} = "false"' in config, mode in ("video", "cpu"))
                for key, value in {"audio_sync": "true", "audio_rate_control": "true",
                                   "audio_latency": "80", "audio_resampler_quality": "2"}.items():
                    self.assertEqual(f'{key} = "{value}"' in config, mode == "smooth")

    def files(self, args, mode, pi=True):
        self.assertEqual(args.count("--appendconfig"), 1)
        self.assertEqual(args[-3], "-L")
        rom = Path(args[-1])
        self.assertEqual(rom.name, "Farbtest 1.z64")
        self.assertEqual(rom.read_bytes(), self.bars)
        cfg = Path(args[2].split("|")[-1])
        opt = cfg.parent / "game.opt"
        self.assertEqual(cfg.read_text(), n64.config(mode, opt, pi))
        self.assertIn(f'system_directory = "{cfg.parent}"', cfg.read_text())
        self.assertNotIn("savefile_directory", cfg.read_text())
        self.assertNotIn("savestate_directory", cfg.read_text())
        self.assertEqual(opt.read_text(), n64.options(mode))
        self.assertEqual(cfg.parent.stat().st_mode & 0o777, 0o700)
        return rom, cfg, opt

    def test_two_games_have_independent_profiles_and_cartridges(self):
        original = self.args.copy()
        with ExitStack() as first:
            a = self.files(n64.command(self.args, "auto", first), "auto")
            database = a[1].parent / "Mupen64plus" / "mupen64plus.ini"
            database.parent.mkdir()
            database.write_text("Test")
            with ExitStack() as second:
                b = self.files(n64.command(self.args, "cpu", second), "cpu")
                self.assertTrue(set(a).isdisjoint(b))
            self.assertFalse(any(path.exists() for path in b))
            self.assertTrue(all(path.exists() for path in a))
            self.assertTrue(database.exists())
        self.assertFalse(database.exists())
        self.assertEqual(self.args, original)
        self.assertEqual(list(self.run.iterdir()), [])

    def test_auto_respects_shared_preferences_and_per_game_choice_is_local(self):
        key = "rom:" + "1" * 32
        other = "rom:" + "2" * 32
        self.enterContext(patch.object(game_graphics.hardware, "request", return_value={"ok": False}))
        for profile in ("quality", "balanced", "off", "performance", "auto"):
            with self.subTest(profile=profile), ExitStack() as session:
                game_graphics._mode(key, profile)
                previous = game_graphics.PROFILES.read_bytes()
                effective = {"quality": "detail", "balanced": "quality"}.get(profile, "auto")
                result = n64.command(self.args, "auto", session, game_id=key)
                if profile == "off":
                    cfg = Path(result[2].split("|")[-1])
                    self.assertIn('video_context_driver = "egl_x"', cfg.read_text())
                    self.assertIn(f'system_directory = "{cfg.parent}"', cfg.read_text())
                    self.assertNotIn("core_options_path", cfg.read_text())
                else:
                    self.files(result, effective)
                self.files(n64.command(self.args, "auto", session, game_id=other), "auto")
                for mode in ("smooth", "quality", "video", "cpu"):
                    self.files(n64.command(self.args, mode, session, game_id=key), mode)
                self.assertEqual(game_graphics.PROFILES.read_bytes(), previous)
        game_graphics.PROFILES.write_text("invalid")
        with ExitStack() as session:
            self.files(n64.command(self.args, "auto", session, game_id=key), "auto")
        self.assertEqual(list(self.run.iterdir()), [])

    def test_pc_auto_keeps_existing_settings_and_fallback_avoids_pi_driver(self):
        args = ["/usr/bin/retroarch", "-L", "/usr/lib/libretro/mupen64plus_next_libretro.so", str(self.game)]
        with ExitStack() as session:
            regular = n64.command(args, "auto", session)
            self.assertEqual(regular[:2], [args[0], "--appendconfig"])
            self.assertEqual(regular[3:-1], args[1:-1])
            cfg = Path(regular[2])
            self.assertIn(f'system_directory = "{cfg.parent}"', cfg.read_text())
            self.assertNotIn("video_driver", cfg.read_text())
            self.assertNotIn("core_options_path", cfg.read_text())
            self.assertEqual(Path(regular[-1]).read_bytes(), self.bars)
            _, cfg, _ = self.files(n64.command(args, "video", session), "video", pi=False)
            self.assertNotIn("egl_x", cfg.read_text())
            for mode in ("smooth", "quality"):
                with self.assertRaises(ValueError):
                    n64.command(args, mode, session)
        self.assertEqual(list(self.run.iterdir()), [])

    def test_early_failure_or_signal_is_visible_but_slow_start_is_allowed(self):
        n64.check_start(None)
        with subprocess.Popen([sys.executable, "-c", "raise SystemExit(2)"]) as child:
            with self.assertRaisesRegex(ValueError, "Fehlercode 2"):
                n64.check_start(child)
        with patch("subprocess.Popen") as proc:
            proc.wait.return_value = -11
            with self.assertRaisesRegex(ValueError, "Signal 11"):
                n64.check_start(proc)
            proc.wait.side_effect = subprocess.TimeoutExpired("private", 1.5)
            n64.check_start(proc)
            proc.terminate.assert_not_called()
            proc.kill.assert_not_called()

    def test_probe_uses_only_the_builtin_test_pattern(self):
        with ExitStack() as session:
            args = n64.command([*self.args[:-1], "/does/not/exist.z64"], "probe", session)
            self.assertEqual(args[args.index("--max-frames")+1], "300")
            self.assertEqual(Path(args[-1]).read_bytes(), self.bars)
            self.assertEqual(Path(args[-1]).name, "ZOCKO-Testbild.z64")
            config = Path(args[args.index("--appendconfig")+1].split("|")[-1]).read_text()
            self.assertIn(f'savefile_directory = "{Path(args[-1]).parent}"', config)
        self.assertFalse(Path(args[-1]).exists())

    def test_bad_mode_and_other_core_refused(self):
        other = self.args[:-2] + ["/cores/parallel_n64_libretro.so", str(self.game)]
        for args, mode in ((other, "video"), (self.args, "unknown")):
            with self.assertRaises(ValueError), ExitStack() as session:
                n64.command(args, mode, session)
            self.assertEqual(list(self.run.iterdir()), [])

    def test_launch_keeps_files_through_wait_and_preserves_config_order(self):
        game_id = "rom:" + "a" * 32
        prepared = [*self.args[:2], "pads.cfg|graphics.cfg", *self.args[3:]]
        focused = [*self.args[:2], "pads.cfg|graphics.cfg|pause.cfg", *self.args[3:]]
        with patch.object(game_graphics, "prepare", return_value=prepared) as prepare, \
                patch.object(game_graphics, "focus_pause", return_value=focused) as focus, \
                patch.object(zocko_os, "subprocess") as proc, \
                patch.object(zocko_os.threading, "Thread") as monitor:
            start = proc.Popen
            active = []

            def spawn(argv, **kwargs):
                active.append(self.files(argv, "video"))
                return start.return_value

            start.side_effect = spawn
            zocko_os.launch_native(self.args, game_id, n64="video")
            prepare.assert_called_once_with(self.args, game_id, session=ANY)
            focus.assert_called_once_with(prepared)
            monitor.return_value.start.assert_called_once_with()
            args = start.call_args.args[0]
            self.assertEqual(args[2].split("|")[:-1], ["pads.cfg", "graphics.cfg", "pause.cfg"])
            self.assertEqual(active, [self.files(args, "video")])

            def wait():
                self.assertEqual(self.files(args, "video"), active[0])
                return 1

            start.return_value.wait.side_effect = wait
            monitor.call_args.kwargs["target"]()
            start.return_value.wait.assert_called_once_with()
            self.assertEqual(zocko_os._last_emulator, {"name": "mupen64plus_next", "code": 1})
        self.assertTrue(self.game.is_file())
        self.assertEqual(list(self.run.iterdir()), [])

    def test_launch_failure_cleans_up_and_invalid_game_never_starts(self):
        with patch.object(game_graphics, "prepare", return_value=self.args), \
                patch.object(game_graphics, "focus_pause", return_value=self.args), \
                patch.object(zocko_os, "subprocess") as proc:
            start = proc.Popen
            start.side_effect = OSError("unavailable")
            with self.assertRaisesRegex(OSError, "unavailable"):
                zocko_os.launch_native(self.args)
            self.assertEqual(list(self.run.iterdir()), [])
            self.game.write_bytes(b"not a cartridge")
            with self.assertRaises(n64_file.Invalid):
                zocko_os.launch_native(self.args)
            start.assert_called_once()
            self.assertEqual(list(self.run.iterdir()), [])

    def test_launch_rejects_n64_override_for_other_emulator(self):
        args = self.args[:-2] + ["/cores/play_libretro.so", str(self.game)]
        with patch.object(game_graphics, "prepare", return_value=args), \
                patch.object(game_graphics, "focus_pause", return_value=args), \
                patch.object(zocko_os.subprocess, "Popen") as start:
            with self.assertRaises(ValueError):
                zocko_os.launch_native(args, n64="cpu")
            start.assert_not_called()
        self.assertEqual(list(self.run.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
