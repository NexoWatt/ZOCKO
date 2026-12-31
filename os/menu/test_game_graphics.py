"""OS graphics profiles with real launch recipes and synthetic hardware. No X server required."""
from contextlib import ExitStack
import json
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.extend((str(ROOT / "linux"), str(ROOT / "os/steam")))
import arm_steam
import launcher
import game_graphics as graphics
import hardware
import native_games

ROM = "rom:" + "a" * 32
EXE = "b" * 32
TV = """Screen 0: minimum 16 x 16, current 5760 x 2160, maximum 16384 x 16384
HDMI-1 connected 1920x1080+0+0 (normal left inverted right x axis y axis)
   1920x1080  50.00*+
HDMI-2 connected primary 3840x2160+1920+0 (normal left inverted right x axis y axis)
   3840x2160  60.00+  119.88*
"""
DECK = """eDP connected primary 1280x800+0+0 right (normal left inverted right x axis y axis)
   800x1280   90.00*+
"""


class Profiles(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.runtime = self.home / "run"
        self.runtime.mkdir()
        self.config = self.home / "config"
        self.enterContext(patch.dict(os.environ, XDG_RUNTIME_DIR=str(self.runtime), XDG_CONFIG_HOME=str(self.config)))
        self.enterContext(patch.multiple(graphics, PROFILES=self.config / "zocko/game-graphics.json",
                                         CACHE=self.home / "requirements"))
        self.enterContext(patch.object(os, "getuid", return_value=1000))
        self.enterContext(patch.object(os, "geteuid", return_value=1000))
        self.arch = self.enterContext(patch.object(os, "uname", return_value=SimpleNamespace(machine="aarch64")))
        self.device = dict(ok=True, model="Raspberry Pi 5", arch="aarch64", cores=4, ramTotal=7860,
                           cpuModel="Cortex-A76", vulkan="V3D 7.1", accelerated=True)
        self.probe = self.enterContext(patch.object(hardware, "request", return_value=self.device))
        self.screen = self.enterContext(patch.object(hardware, "_probe", return_value=TV))
        self.enterContext(patch.object(native_games, "STORE", self.home / "native"))

    def native(self, key):
        return native_games._argv(native_games.GAMES[key], native_games.STORE / self.arch.return_value.machine / key)

    def profile(self, key, mode=None, **options):
        request = dict(action="graphics-status", id=key, **options)
        if mode:
            request.update(action="graphics-set", mode=mode)
        response = graphics.request(request)
        self.assertTrue(response["ok"], response)
        return response

    def pc(self):
        self.arch.return_value.machine = "x86_64"
        self.device.update(model="ZOCKO PC", arch="x86_64", cores=12, ramTotal=16000,
                           vulkan="AMD Radeon RX 7700 XT")

    def mini_pc(self):
        self.pc()
        self.device.update(cpuModel="Intel(R) Celeron(R) CPU J3455 @ 1.50GHz", cores=4, ramTotal=7860,
                           renderer="Mesa Intel(R) HD Graphics 500 (APL 2)",
                           vulkan="Intel(R) HD Graphics 500 (APL 2)")

    def test_kipu_fixed_render_size_on_pi5_only(self):
        p = self.profile("native:kipu")
        self.assertEqual((p["width"], p["height"]), (1920, 1080))
        self.assertIn("1920 × 1080", p["summary"])
        self.device.update(model="Raspberry Pi 4 Model B")
        self.assertIn("Automatische", self.profile("native:kipu")["summary"])
        self.pc()
        self.assertIn("Automatische", self.profile("native:kipu")["summary"])

    def test_j3455_auto_targets_only_supported_game_parameters(self):
        self.mini_pc()
        steam = ["/usr/bin/flatpak", "run", "--user", "com.valvesoftware.Steam", "-applaunch"]
        for gl, vk in ((self.device["renderer"], self.device["vulkan"]),
                       (None, "Intel(R) HD Graphics 500 (Broxton 2x6)"),
                       ("Mesa DRI Intel(R) HD Graphics (Broxton 2x6)", None)):
            with self.subTest(gl=gl, vk=vk), patch.dict(self.device, renderer=gl, vulkan=vk):
                p = self.profile("native:pingus")
                self.assertEqual((p["mode"], p["effective"], p["width"], p["height"], p["fps"]),
                                 ("auto", "performance", 1280, 720, 30))
                self.assertIn("J3455 mit HD Graphics 500", p["note"])
                self.assertEqual(graphics.prepare(self.native("pingus"))[-4:],
                                 ["--geometry", "1280x720", "--fps", "30"])
                self.assertEqual(graphics.prepare(steam + ["220"]),
                                 steam + ["220", "-w", "1280", "-h", "720", "+fps_max", "30"])
                self.assertEqual(graphics.prepare(steam + ["874390"]),
                                 steam + ["874390", "-screen-width", "1280", "-screen-height", "720"])
                self.assertEqual(graphics.prepare(steam + ["123456"]), steam + ["123456"])
        self.assertFalse(graphics.PROFILES.exists())
        self.screen.return_value = "HDMI-1 connected primary 1024x768+0+0\n   1024x768   25.00*+"
        self.assertEqual(graphics.prepare(self.native("pingus"))[-4:], ["--geometry", "1024x768", "--fps", "25"])

    def test_j3455_keeps_emulator_timing_and_manual_choices(self):
        self.mini_pc()
        dolphin = ["dolphin-emu", "-b", "-e", "/game/Title.wbfs"]
        self.assertEqual(graphics.prepare(dolphin, ROM),
                         ["dolphin-emu", "-C", "GFX.Settings.InternalResolution=1",
                          "-C", "GFX.Settings.MSAA=1", "-C", "GFX.Settings.SSAA=False",
                          "-C", "GFX.Settings.WaitForShadersBeforeStarting=True", *dolphin[1:]])
        self.assertIn("Originaltempo", self.profile(ROM, emulator="dolphin")["note"])
        retro = ["retroarch", "-L", "/core.so", "/game/Title.sfc"]
        config = Path(graphics.prepare(retro, ROM)[2]).read_text()
        self.assertIn('video_scale_integer = "true"', config)
        self.assertNotRegex(config, "fps|refresh_rate|frame_delay|audio_")
        pingus = self.native("pingus")
        for mode, size, fps in (("performance", "1280x720", "120"), ("balanced", "1600x900", "60"),
                                ("quality", "2560x1440", "120")):
            p = self.profile("native:pingus", mode)
            self.assertEqual(p["effective"], mode)
            self.assertNotIn("J3455", p["note"])
            self.assertEqual(graphics.prepare(pingus), pingus + ["--geometry", size, "--fps", fps])
        self.profile("native:pingus", "off")
        self.assertEqual(graphics.prepare(pingus), pingus)

    def test_j3455_requires_matching_cpu_and_gpu(self):
        self.mini_pc()
        for fields in ({"cpuModel": "Intel(R) Celeron(R) CPU N3450 @ 1.10GHz"},
                       {"cpuModel": "Intel Celeron J34550"}, {"cpuModel": None}, {"arch": "aarch64"},
                       {"vulkan": "Intel(R) HD Graphics 5000", "renderer": None},
                       {"vulkan": "Intel(R) HD Graphics 505 (Broxton 3x6)", "renderer": None},
                       {"vulkan": "AMD Radeon RX 6700 XT"}, {"renderer": "NVIDIA GeForce GTX 1080"}):
            with self.subTest(fields=fields), patch.dict(self.device, fields):
                p = self.profile("native:pingus")
                self.assertEqual(p["effective"], "balanced")
                self.assertNotIn("J3455", p["note"])
        for renderer in (None, "llvmpipe (LLVM 17.0.6, 256 bits)"):
            with patch.dict(self.device, renderer=renderer, vulkan=None, accelerated=False):
                self.assertNotIn("J3455", self.profile("native:pingus")["note"])

    def test_play_core_private_options(self):
        args = ["/usr/local/bin/zocko-retro", "--appendconfig", "/tmp/controller.cfg",
                "-L", "/opt/zocko-retro/cores/play_libretro.so", "/roms/ps2/one.iso"]
        for size, mode, scale in (("1280x720", "auto", 1), ("1920x1080", "balanced", 2),
                                  ("2560x1440", "quality", 2), ("3840x2160", "quality", 4),
                                  ("3840x2160", "auto", 1)):
            with self.subTest(size=size, mode=mode):
                self.screen.return_value = f"HDMI-1 connected primary {size}+0+0"
                profile = self.profile(ROM, mode, emulator="play")
                self.assertEqual(profile["scale"], scale)
                self.assertIn(f"{scale}×", profile["summary"])
                out = graphics.prepare(args, ROM)
                self.assertEqual(args[-3:], out[-3:])
                self.assertTrue(out[2].startswith("/tmp/controller.cfg|"))
                content = Path(out[2].split("|")[1]).read_text()
                self.assertIn('video_force_aspect = "true"', content)
                self.assertIn('video_scale_integer = "false"', content)
                self.assertIn('game_specific_options = "false"', content)
                opts = Path(content.split('"')[1])
                self.assertEqual(opts.parent, self.runtime)
                self.assertIn(f'play_res_multi = "{scale}x"', opts.read_text())
                self.assertIn('play_presentation_mode = "Fit Screen"', opts.read_text())
        self.profile(ROM, "off", emulator="play")
        self.assertEqual(graphics.prepare(args, ROM), args)

    def test_ps1_performance_keeps_integer_scaling_and_core_settings(self):
        args = ["/usr/local/bin/zocko-retro", "-L", "/opt/zocko-retro/cores/pcsx_rearmed_libretro.so",
                "/roms/psx/one.chd"]
        self.profile(ROM, "performance", emulator="retroarch")
        out = graphics.prepare(args, ROM)
        self.assertEqual(out[-3:], args[-3:])
        content = Path(out[2]).read_text()
        self.assertIn('video_scale_integer = "true"', content)
        self.assertIn('video_threaded = "false"', content)
        self.assertIn('video_shader_enable = "false"', content)
        self.assertNotIn("core_options_path", content)
        self.assertNotIn("input_", content)
        self.profile(ROM, "off", emulator="pcsx_rearmed")
        self.assertEqual(graphics.prepare(args, ROM), args)

    def test_console_labels_hide_implementation_without_changing_routes(self):
        for backend, label in (("xemu", "Xbox"), ("xenia_edge", "Xbox 360"), ("play", "PlayStation 2"),
                               ("pcsx_rearmed", "PS1"), ("mupen64plus_next", "N64"), ("bsnes", "SNES"),
                               ("desmume", "Nintendo DS"), ("melonds", "Nintendo DS"), ("flycast", "Dreamcast"),
                               ("ppsspp", ""), ("retroarch", ""), ("mednafen", ""), ("dolphin", "")):
            with self.subTest(backend=backend):
                state = self.profile(ROM, emulator=backend)
                self.assertEqual(state["backend"], backend)
                self.assertIn(label, state["summary"])
                self.assertNotRegex(state["summary"] + state["note"],
                                    r"(?i)xemu|xenia|play!|pcsx|mupen64|bsnes|desmume|melonds|flycast|ppsspp|retroarch|mednafen|dolphin")

    def test_arm_xbox_profiles_keep_system_and_license_policy(self):
        for name in ("xemu", "xenia_edge"):
            core = "/opt/zocko-retro/cores/" + name + "_libretro.so"
            args = ["/usr/local/bin/zocko-retro","--appendconfig","pads.cfg|system.cfg","-L",core,"/roms/file.iso"]
            for mode in ("auto","quality"):
                state = self.profile(ROM,mode,emulator=name)
                self.assertEqual(state["effective"], "performance" if mode == "auto" else "quality")
                cmd = graphics.prepare(args,ROM)
                self.assertEqual(cmd[-3:],args[-3:])
                self.assertTrue(cmd[2].startswith("pads.cfg|system.cfg|"))
                profile = Path(cmd[2].split("|")[-1]).read_text()
                self.assertIn('video_force_aspect = "true"', profile)
                self.assertIn('video_scale_integer = "false"', profile)
                opts = Path(profile.split('"')[1]).read_text()
                if name == "xemu":
                    self.assertIn('xemu_surface_scale = "1"' if mode=="auto" else 'xemu_surface_scale = "2"',opts)
                    self.assertIn('xemu_network_backend = "disabled"',opts)
                else:
                    self.assertEqual(state["scale"], 1)
                    self.assertIn('xenia_draw_resolution_scale = "1"',opts)
                    self.assertIn('xenia_license_mask = "0"',opts)
                    self.assertIn('xenia_internal_display_resolution = "5"' if mode=="auto"
                                  else 'xenia_internal_display_resolution = "8"',opts)
            self.profile(ROM,"off",emulator=name)
            self.assertEqual(graphics.prepare(args,ROM),args)

    def test_xbox_graphics_only_for_bundled_arm_cores(self):
        for name in ("xemu", "xenia_edge"):
            file = name + "_libretro.so"
            bundled = "/opt/zocko-retro/cores/" + file
            def detect(core, exe="zocko-retro"):
                return graphics._identify([exe, "-L", core, "/games/Disc.iso"], ROM)[1]
            self.assertEqual(detect(bundled), name)
            self.assertEqual(detect(bundled, "retroarch"), "retroarch")
            for path in ("/tmp/" + file, bundled + ".bak", "/usr/lib/libretro/" + file,
                         "/home/zocko/.local/share/zocko/retro/aarch64/" + "a"*64 + "/" + file):
                self.assertEqual(detect(path), "retroarch")
            with patch.object(self.arch.return_value, "machine", "x86_64"):
                self.assertEqual(detect(bundled), "retroarch")

    def test_play_and_xbox_private_settings_survive_only_their_own_session(self):
        for name in ("play", "xemu", "xenia_edge"):
            args = ["zocko-retro", "--appendconfig", "pads.cfg|bios.cfg", "-L",
                    f"/opt/zocko-retro/cores/{name}_libretro.so", "/games/Disc.iso"]
            def paths(session):
                cmd = graphics.prepare(args, ROM, session=session)
                pads, bios, fragment = cmd[2].split("|")
                self.assertEqual((pads, bios), ("pads.cfg", "bios.cfg"))
                cfg = Path(fragment)
                text = cfg.read_text()
                self.assertNotIn("input_", text)
                self.assertNotIn("savefile", text)
                self.assertNotIn("system_directory", text)
                opt = Path(text.split('"')[1])
                self.assertEqual(cfg.parent, opt.parent)
                self.assertEqual(opt.parent.stat().st_mode & 0o777, 0o700)
                return cfg, opt
            with ExitStack() as first:
                cfg, opt = paths(first)
                with ExitStack() as second:
                    other, copy = paths(second)
                    self.assertNotEqual(opt, copy)
                    self.assertEqual(opt.read_text(), copy.read_text())
                    copy.write_text("changed on exit")
                    self.assertNotEqual(opt.read_text(), copy.read_text())
                self.assertFalse(other.exists() or copy.exists())
                self.assertTrue(cfg.is_file() and opt.is_file())
            self.assertFalse(cfg.exists() or opt.exists())
            self.assertEqual(list(self.runtime.iterdir()), [])

    def test_play_and_xbox_runtime_video_contexts_do_not_override_inputs_or_hdmi(self):
        for name, driver, context in (("play", "glcore", "x"), ("xbox-vulkan", "vulkan", "vk_x")):
            cfg = (ROOT / "os/retro-runtime" / (name + ".cfg")).read_text()
            self.assertIn(f'video_driver = "{driver}"', cfg)
            self.assertIn(f'video_context_driver = "{context}"', cfg)
            self.assertIn('video_window_show_decorations = "false"', cfg)
            self.assertIn('video_threaded = "false"', cfg)
            for setting in ("input_", "audio_", "video_fullscreen_x", "video_fullscreen_y", "video_refresh_rate"):
                self.assertNotIn(setting, cfg)
            self.assertEqual('game_specific_options = "false"' in cfg, name == "xbox-vulkan")

    def test_device_policy_and_primary_output(self):
        self.assertEqual(graphics._screen(TV), (3840, 2160, 120))
        self.assertEqual(graphics._screen(DECK), (1280, 800, 90))
        self.assertIsNone(graphics._screen("missing output"))
        self.assertEqual(self.profile("native:supertuxkart")["effective"], "performance")
        self.assertEqual(self.profile("native:supertux")["effective"], "balanced")
        self.pc()
        self.assertEqual(self.profile("steam:730")["effective"], "quality")
        for low in ({"cores": 2}, {"ramTotal": 2000}, {"vulkan": "llvmpipe"}, {"vulkan": None, "accelerated": False}):
            with patch.dict(self.device, low):
                self.assertEqual(self.profile("steam:730")["effective"], "performance")
        self.screen.return_value = DECK
        self.device.update(model="Steam Deck OLED", vulkan="AMD Custom GPU")
        current = self.profile("native:supertuxkart")
        self.assertEqual((current["effective"], current["width"], current["height"]), ("balanced", 1280, 800))
        self.screen.assert_called_with("/usr/bin/xrandr", "--current")

    def test_deck_docked_auto_caps_only_launch_resolution(self):
        self.pc()
        steam = ["/usr/bin/flatpak", "run", "--user", "com.valvesoftware.Steam", "-applaunch", "730"]
        kart = self.native("supertuxkart")
        for model in ("Steam Deck LCD", "Steam Deck OLED"):
            self.device.update(model=model, vulkan="AMD Custom GPU")
            self.screen.return_value = DECK
            self.assertEqual(graphics.prepare(kart)[-1], "--screensize=1280x800")
            self.screen.return_value = DECK.replace(" primary", "") + TV
            self.assertEqual(graphics.prepare(kart)[-1], "--screensize=1280x720")
            self.assertEqual(graphics.prepare(steam), steam + ["-w", "1280", "-h", "720", "+fps_max", "60"])
            self.assertEqual(self.profile("steam:123456")["width"], 1600)
            self.assertEqual(self.profile(ROM, emulator="dolphin")["scale"], 2)
            for mode, size in (("balanced", "1600x900"), ("quality", "2560x1440")):
                self.profile("native:supertuxkart", mode)
                self.assertEqual(graphics.prepare(kart)[-1], "--screensize=" + size)
            self.profile("native:supertuxkart", "off")
            self.assertEqual(graphics.prepare(kart), kart)
            self.profile("native:supertuxkart", "auto")
        self.device.update(model="ZOCKO PC")
        self.assertEqual(graphics.prepare(kart)[-1], "--screensize=1600x900")

    def test_native_title_overrides_and_ports(self):
        kart = self.native("supertuxkart")
        self.assertEqual(graphics.prepare(kart), kart + ["--screensize=1280x720"])
        self.assertEqual(self.profile("zlocal:native:supertuxkart", "quality")["mode"], "quality")
        self.assertEqual(graphics.prepare(kart)[-1], "--screensize=2560x1440")
        self.assertEqual(graphics.prepare(self.native("supertux"))[-2:], ["--geometry", "1280x720"])
        self.assertEqual(graphics.prepare(self.native("openttd"))[-2:], ["-r", "1280x720"])
        self.assertEqual(graphics.prepare(self.native("pingus"))[-4:], ["--geometry", "1280x720", "--fps", "60"])
        self.assertEqual(graphics.prepare(self.native("wesnoth"))[-4:], ["--resolution", "1280x720", "--max-fps", "60"])
        for slug, game in native_games.GAMES.items():
            if game.digest or slug == "luanti":
                cmd = self.native(slug)
                result = graphics.prepare(cmd)
                self.assertEqual(result[:3], ["/bin/busybox", "env", "vblank_mode=2"])
                self.assertEqual(result[3:], cmd[2:])
        self.assertNotIn("vblank_mode", os.environ)
        self.profile("native:supertuxkart", "off")
        self.assertEqual(graphics.prepare(kart), kart)
        self.profile("native:supertuxkart", "auto")
        self.assertEqual(json.loads(graphics.PROFILES.read_text()), {})
        self.assertNotIn(str(self.home), str(self.profile("native:supertuxkart")))

    def test_ppsspp_preserves_existing_cpu_and_user_files(self):
        system = self.config / "ppsspp/PSP/SYSTEM"
        system.mkdir(parents=True)
        ini = system / "ppsspp.ini"
        save = system.parent / "SAVEDATA" / "test.bin"
        save.parent.mkdir()
        save.write_bytes(b"untouched save")
        args = ["/usr/bin/PPSSPPQt", "/game/Title One.iso"]
        for cpu, flag in enumerate(["-i", "-j", "-r", "-J"]):
            ini.write_text(f"[CPU]\nCPUCore = {cpu}\n")
            result = graphics.prepare(args, ROM)
            self.assertEqual(result[1], flag)
            self.assertTrue(result[2].startswith("--appendconfig="))
            fragment = Path(result[2].split("=", 1)[1])
            self.assertEqual(fragment.parent, self.runtime)
            self.assertIn("InternalResolution = 2", fragment.read_text())
            self.assertEqual(result[-1], args[-1])
            self.assertEqual(ini.read_text(), f"[CPU]\nCPUCore = {cpu}\n")
        self.assertEqual(save.read_bytes(), b"untouched save")

    def test_dolphin_keeps_input_and_does_not_change_other_roms(self):
        args = ["dolphin-emu", "-C", "Wiimote.Wiimote1.Source=2", "-b", "-e", "/game/Title.wbfs"]
        self.assertIn("GFX.Settings.InternalResolution=1", graphics.prepare(args, ROM))
        self.profile(ROM, "quality", emulator="dolphin")
        result = graphics.prepare(args, ROM)
        self.assertIn("GFX.Settings.InternalResolution=4", result)
        self.assertEqual(result[-5:], args[1:])
        self.assertIn("GFX.Settings.InternalResolution=1", graphics.prepare(args, ROM.replace("a", "f")))

    def test_retroarch_preserves_controller_fragment_and_saves(self):
        pads = self.runtime / "pads.cfg"
        pads.write_text('input_driver = "x"')
        for exe in ("retroarch", "zocko-retro"):
            args = [exe, "--appendconfig", str(pads), "-L", "/core.so", "/game/Title.sfc"]
            result = graphics.prepare(args, "pack:sternwache")
            first, fragment = result[2].split("|")
            self.assertEqual(first, str(pads))
            self.assertEqual(result.count("--appendconfig"), 1)
            self.assertEqual(result[-3:], args[-3:])
            self.assertEqual(args[2], str(pads))
            self.assertIn('config_save_on_exit = "false"', Path(fragment).read_text())
            self.assertNotIn("savefile", Path(fragment).read_text())
            self.assertEqual(pads.read_text(), 'input_driver = "x"')

    def test_mednafen_combines_input_override(self):
        pad = self.runtime / "zocko-pad-md.cfg"
        pad.write_text("sound.driver sdl\n")
        args = ["mednafen", "-force_module", "md", "-ovconfig", str(pad), "/game/Title.md"]
        result = graphics.prepare(args, ROM)
        self.assertEqual(result.count("-ovconfig"), 1)
        fragment = Path(result[-2]).read_text()
        self.assertIn("sound.driver sdl", fragment)
        self.assertIn("md.videoip 0", fragment)
        self.assertEqual(pad.read_text(), "sound.driver sdl\n")

    def test_focus_pause_overrides_old_profile_only_for_running_game(self):
        base = self.home / "retroarch.cfg"
        original = ('pause_nonactive = "false"\nvideo_windowed_fullscreen = "false"\n'
                    'video_fullscreen = "false"\ninput_driver = "x"\n')
        original += ('menu_driver = "rgui"\ninput_menu_toggle = "f1"\ninput_menu_toggle_btn = "10"\n'
                     'input_menu_toggle_gamepad_combo = "3"\npause_on_disconnect = "true"\n')
        base.write_text(original)
        pads = self.runtime / "pads.cfg"
        pads.write_text('input_player1_joypad_index = "2"\n')
        for exe in ("/usr/bin/retroarch", "/usr/local/bin/zocko-retro"):
            for mode in ("auto", "off"):
                self.profile(ROM, mode, emulator="retroarch")
                args = [exe, "--appendconfig", str(pads), "-c", str(base),
                        "-L", "/core.so", "/game/Title One.sfc"]
                result = graphics.focus_pause(graphics.prepare(args, ROM))
                self.assertEqual(result.count("--appendconfig"), 1)
                self.assertEqual(result[3:], args[3:])
                first, *video, pause = result[2].split("|")
                self.assertEqual(first, str(pads))
                self.assertEqual(len(video), int(mode != "off"))
                self.assertEqual(Path(pause), Path(graphics.__file__).with_name("retroarch-play.cfg"))
                settings = {}
                for line in (base.read_text() + Path(pause).read_text()).splitlines():
                    key, value = line.split(' = ')
                    settings[key] = value.strip('"')
                for key in ("pause_nonactive", "video_windowed_fullscreen", "video_fullscreen"):
                    self.assertEqual(settings[key], "true")
                for key in ("config_save_on_exit", "auto_overrides_enable", "menu_pause_libretro",
                            "desktop_menu_enable", "ui_companion_start_on_boot",
                            "pause_on_disconnect", "load_dummy_on_core_shutdown", "rgui_show_start_screen"):
                    self.assertEqual(settings[key], "false")
                self.assertEqual(settings["menu_driver"], "null")
                self.assertEqual(settings["input_desktop_menu_toggle"], "nul")
                for suffix in ("", "_btn", "_axis", "_mbtn"):
                    self.assertEqual(settings["input_menu_toggle" + suffix], "nul")
                self.assertEqual(settings["input_menu_toggle_gamepad_combo"], "0")
                self.assertEqual(settings["quit_on_close_content"], "1")
                self.assertEqual(settings["input_driver"], "x")
                combined = [exe, "--appendconfig=" + str(pads), *args[3:]]
                self.assertEqual(graphics.focus_pause(graphics.prepare(combined, ROM)), result)
                self.assertEqual(base.read_text(), original)
                self.assertEqual(pads.read_text(), 'input_player1_joypad_index = "2"\n')
                self.assertEqual(args[2], str(pads))

    def test_dolphin_focus_pause_keeps_controller_and_graphics_flags(self):
        args = ["dolphin-emu", "-C", "Dolphin.Core.SIDevice0=6", "-b", "-e", "/game/A.iso"]
        for mode in ("auto", "off"):
            self.profile(ROM, mode, emulator="dolphin")
            prepared = graphics.prepare(args, ROM)
            result = graphics.focus_pause(prepared)
            self.assertEqual(result[1:3], ["-C", "Dolphin.Interface.PauseOnFocusLost=True"])
            self.assertEqual(result[-len(prepared[1:]):], prepared[1:])
            self.assertEqual(result[-5:], args[1:])

    def test_dolphin_session_overrides_old_profile_without_writing_it(self):
        ini = self.config / "dolphin-emu/Dolphin.ini"
        ini.parent.mkdir(parents=True)
        old = ("[Display]\nFullscreen = False\nRenderToMain = True\n"
               "[Analytics]\nPermissionAsked = False\nEnabled = True\nID = old\n"
               "[Interface]\nPauseOnFocusLost = False\n")
        ini.write_text(old)
        with patch.object(launcher, "native_command", return_value=["/usr/bin/dolphin-emu"]), \
                patch.object(Path, "home", return_value=self.home):
            for entry in ("gc/Title One.iso", "wii/Test; Game.wbfs"):
                args = launcher.rom_command(Path(entry), "dolphin", self.home)
                for mode in ("auto", "off"):
                    self.profile(ROM, mode, emulator="dolphin")
                    result = graphics.focus_pause(graphics.prepare(args, ROM))
                    self.assertEqual(result[-3:], ["-b", "-e", str(self.home / entry)])
                    self.assertEqual(result.count("-b"), 1)
                    flags = result[1:-3]
                    self.assertEqual(flags[::2], ["-C"] * len(flags[1::2]))
                    values = dict(item.split("=", 1) for item in flags[1::2])
                    self.assertEqual(values["Dolphin.Display.Fullscreen"], "True")
                    self.assertEqual(values["Dolphin.Display.FullscreenDisplayRes"], "Auto")
                    self.assertEqual(values["Dolphin.Analytics.PermissionAsked"], "True")
                    self.assertEqual(values["Dolphin.Analytics.Enabled"], "False")
                    self.assertEqual(values["Dolphin.Analytics.ID"], "0" * 32)
                    self.assertEqual(values["Dolphin.Interface.PauseOnFocusLost"], "True")
                    self.assertEqual("GFX.Settings.InternalResolution" in values, mode != "off")
        self.assertEqual(ini.read_text(), old)

    def test_dolphin_session_is_limited_to_native_game_starts(self):
        app = "/usr/bin/dolphin-emu"
        for args in ([app, "-e", "/games/Game.iso"], [app, "--exec=/games/Game.iso"],
                     [app, "--batch", "--exec", "/games/Game.iso"]):
            result = graphics.focus_pause(args)
            self.assertEqual(result.count("-b") + result.count("--batch"), 1)
            self.assertIn("Dolphin.Analytics.Enabled=False", result)
            self.assertEqual(result[-1], args[-1])
        for args in ([app], [app, "-e"], [app, "--exec="], ["other", "-e", "/games/A.iso"]):
            self.assertEqual(graphics.focus_pause(args), args)
        with patch.object(os, "geteuid", return_value=0):
            args = [app, "-b", "-e", "/games/A.iso"]
            self.assertEqual(graphics.focus_pause(args), args)

    def test_focus_pause_does_not_interfere_with_other_launchers(self):
        for args in (["retroarch"], ["dolphin-emu"], ["mednafen", "/game.md"],
                     ["PPSSPPQt", "/game.iso"], ["chromium", "https://example.org"],
                     ["flatpak", "run", "org.libretro.RetroArch", "-L", "/core.so"]):
            self.assertEqual(graphics.focus_pause(args), args)
        cmd = ["retroarch", "-L", "/core.so", "/game.sfc"]
        with patch.object(graphics, "_write", side_effect=OSError):
            self.assertEqual(graphics.focus_pause(cmd), [cmd[0], "--appendconfig", graphics.PLAY_ONLY, *cmd[1:]])
        with patch.object(os, "geteuid", return_value=0):
            self.assertEqual(graphics.focus_pause(cmd), cmd)

    def test_steam_client_arguments_and_unknown_titles(self):
        arm = ["/usr/bin/bwrap", "--clearenv", "--", "/home/zocko/.local/share/Steam/steamrtarm64/steam"]
        pc = ["/usr/bin/flatpak", "run", "--user", "com.valvesoftware.Steam"]
        for client in (arm, pc):
            self.assertEqual(graphics.prepare(client + ["-bigpicture"]), client + ["-bigpicture"])
            install = client + ["steam://install/730"]
            self.assertEqual(graphics.prepare(install), install)
            for title, flags in [("730", ["-w", "1280", "-h", "720", "+fps_max", "30"]),
                                 ("874390", ["-screen-width", "1280", "-screen-height", "720"]),
                                 ("996580", ["-ResX=1280", "-ResY=720"]),
                                 ("1536610", ["-r", "1280x720"]), ("123456", [])]:
                command = client + ["-applaunch", title]
                self.assertEqual(graphics.prepare(command), command + flags)
        self.assertIn("Empfehlung", self.profile("steam:123456")["summary"])

    def test_steam_registered_libraries_engine_evidence_and_real_arm_command(self):
        self.enterContext(patch.object(graphics, "_LAUNCHER", None))
        graphics.set_launcher(launcher)
        self.enterContext(patch.object(Path, "home", return_value=self.home))
        with patch.object(arm_steam, "status", return_value={"ready": True, "fex": True}), \
                patch.object(arm_steam, "local", side_effect=lambda name, *args: self.home / name):
            client = arm_steam.client()
        self.assertIn(arm_steam.PROVIDER, client)
        self.enterContext(patch.object(launcher, "native_command", return_value=client))
        apps = self.home / ".local/share/Steam/steamapps"
        root = apps / "common" / "Example"
        root.mkdir(parents=True)
        manifest = apps / "appmanifest_123456.acf"
        content = '"AppState" { "appid" "123456" "StateFlags" "4" "name" "Trial" "installdir" "Example" }'
        manifest.write_text(content)
        command = client + ["-applaunch", "123456"]
        self.assertEqual(graphics.prepare(command), command)
        player = root / "UnityPlayer.so"
        player.write_bytes(b"test")
        self.assertEqual(graphics.prepare(command), command)
        (root / "Example.x86_64").write_bytes(b"test")
        data = root / "Example_Data"
        data.mkdir()
        (data / "globalgamemanagers").write_bytes(b"test")
        self.assertEqual(graphics.prepare(command), command + ["-screen-width", "1280", "-screen-height", "720"])
        self.assertEqual(self.profile("steam:123456")["backend"], "unity")
        for bad in [content.replace('"4"', '"3"'), content.replace("123456", "123"),
                    content.replace("Example", "../Example")]:
            manifest.write_text(bad)
            self.assertEqual(graphics.prepare(command), command)
        manifest.write_text(content)
        player.rename(self.home / "outside")
        player.symlink_to(self.home / "outside")
        self.assertEqual(graphics.prepare(command), command)
        player.unlink()
        (root / "Engine").mkdir()
        binary = root / "Trial/Binaries/Win64/Trial-Win64-Shipping.exe"
        binary.parent.mkdir(parents=True)
        binary.write_bytes(b"test")
        (root / "Trial/Content/Paks").mkdir(parents=True)
        self.assertEqual(graphics.prepare(command), command + ["-ResX=1280", "-ResY=720"])
        player.write_bytes(b"test")  # Ambiguous engines must not receive flags.
        self.assertEqual(graphics.prepare(command), command)
        player.unlink()
        root.rename(self.home / "elsewhere")
        root.symlink_to(self.home / "elsewhere")
        self.assertEqual(graphics.prepare(command), command)

    def test_steam_store_cache_is_checked_by_appid(self):
        self.pc()
        self.assertEqual(graphics._ram("steam:730"), 8192)
        self.assertEqual(graphics._ram("steam:9999999"), 0)
        graphics.CACHE.mkdir()
        path = graphics.CACHE / "730.json"
        path.write_text('{"id": 730, "ramMiB": 24576}')
        status = self.profile("steam:730")
        self.assertEqual(status["effective"], "performance")
        self.assertIn("24576", status["note"])
        path.write_text('{"id": 570, "ramMiB": 24576}')
        self.assertEqual(self.profile("steam:730")["effective"], "quality")

    def test_wine_isolated_prefix_and_spaces(self):
        self.pc()
        cmd = ["flatpak", "run", "--nofilesystem=host:reset", "--filesystem=/game",
               "--env=WINEPREFIX=/profiles/" + EXE, "org.winehq.Wine", "/game/Game Name.exe"]
        result = graphics.prepare(cmd)
        self.assertEqual(result[:5], cmd[:5])
        self.assertIn("--env=DXVK_CONFIG=dxvk.maxFrameRate = 120", result)
        self.assertEqual(result[-2:], ["/desktop=ZOCKO,2560x1440", r"Z:\game\Game Name.exe"])
        self.profile("zlocal:exe:" + EXE, "off")
        self.assertEqual(graphics.prepare(cmd), cmd)

    def test_non_game_launches_and_bad_requests(self):
        for command in ([], ["chromium", "https://example.org"], ["retroarch"], ["flatpak", "install"],
                        ["/bin/busybox", "env", "/tmp/supertux2"], ["bwrap", "bad", "-applaunch", "730"]):
            self.assertEqual(graphics.prepare(command), command)
        for name in ("unknown-emu", "flycast", "mgba"):
            self.assertEqual(graphics.prepare([name, "/game/test.rom"], ROM), [name, "/game/test.rom"])
        self.probe.assert_not_called()
        for request in (None, {}, {"action": "graphics-status", "id": ROM, "path": "/game"},
                        {"action": "graphics-set", "id": "native:bad", "mode": "quality"},
                        {"action": "graphics-set", "id": ROM, "mode": "test; command"},
                        {"action": "graphics-status", "id": ROM, "emulator": "shell"},
                        {"action": "graphics-set", "id": ["x"], "mode": []}):
            self.assertFalse(graphics.request(request)["ok"])
        with patch.object(os, "geteuid", return_value=0):
            self.assertFalse(graphics.request(dict(action="graphics-status", id=ROM))["ok"])
            self.assertEqual(graphics.prepare(self.native("supertux")), self.native("supertux"))
        self.assertFalse(graphics.PROFILES.exists())

    def test_corruption_and_links_do_not_break_launch_or_replace_user_files(self):
        cmd = self.native("supertux")
        graphics.PROFILES.parent.mkdir(parents=True)
        graphics.PROFILES.write_text("broken")
        self.assertEqual(graphics.prepare(cmd), cmd)
        graphics.PROFILES.unlink()
        save = self.home / "save.dat"
        save.write_text("{}")
        graphics.PROFILES.symlink_to(save)
        request = dict(action="graphics-set", id=ROM, mode="off")
        self.assertFalse(graphics.request(request)["ok"])
        self.assertEqual(graphics.prepare(cmd), cmd)
        self.assertEqual(save.read_text(), "{}")


if __name__ == "__main__":
    unittest.main()
