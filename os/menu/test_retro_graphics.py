"""OS profiles, menu-to-launch parity, fallback and lifetime on synthetic devices."""
from contextlib import ExitStack
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import game_graphics as gfx
import n64_session
import retro_graphics as retro

GAME = "rom:" + "7"*32
OTHER = "rom:" + "8"*32


class RetroGraphics(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.run = self.home / "run"
        self.run.mkdir()
        self.config = self.home / "retroarch"
        self.config.mkdir()
        self.enterContext(patch.multiple(gfx, PROFILES=self.home / "gfx.json", _METER=None))
        self.enterContext(patch.dict(os.environ, XDG_RUNTIME_DIR=str(self.run), XDG_CONFIG_HOME=str(self.home)))
        self.enterContext(patch.object(os, "getuid", return_value=1000))
        self.enterContext(patch.object(os, "geteuid", return_value=1000))
        self.board = dict(ok=True, model="Raspberry Pi 5 Model B Rev 1.0", arch="aarch64",
                          vulkan="V3D 7.1", renderer="V3D 7.1", accelerated=True,
                          cores=4, ramTotal=7860, ramAvailable=3900, cpuTemp=56)
        self.hw = self.enterContext(patch.object(gfx.hardware, "request", return_value=self.board))
        self.enterContext(patch.object(gfx.hardware, "_probe", return_value="HDMI-1 connected primary 1920x1080+0+0"))

    def mini(self):
        self.board.update(model="ZOCKO PC", arch="x86_64", renderer="Mesa Intel(R) HD Graphics 500",
                          cpuModel="Intel(R) Celeron(R) CPU J3455 @ 1.50GHz", vulkan=None)

    def rom(self, core, ext=".rom"):
        path = "/usr/lib/libretro/"
        if core in ("pcsx_rearmed", "play") or core == retro.N64 and self.board["arch"] == "aarch64":
            path = "/opt/zocko-retro/cores/"
        elif core == "flycast":
            path = "/home/zocko/.local/share/zocko/retro/"+self.board["arch"]+"/"+"a"*64+"/"
        app = "retroarch" if path.startswith("/usr") else "zocko-retro"
        return [app, "--appendconfig", "pads.cfg", "-L", path+core+"_libretro.so", "/games/Test"+ext]

    def profile(self, name, mode="auto", key=GAME):
        p = gfx.request(dict(action="graphics-set", id=key, emulator=name, mode=mode))
        self.assertTrue(p["ok"])
        return p

    def options(self, cmd, session, key=GAME):
        out = gfx.prepare(cmd, key, session=session)
        self.assertEqual(out[-3:],cmd[-3:])
        self.assertEqual(out.count("--appendconfig"),1)
        pad, fragment = out[2].split("|")
        self.assertEqual(pad,"pads.cfg")
        config = Path(fragment).read_text()
        self.assertIn('video_smooth = "false"',config)
        self.assertNotIn("savefile",config)
        if "core_options_path" in config:
            return Path(config.split('"')[1])

    def test_n64_menu_matches_real_session_choice_on_pi_and_mini(self):
        import n64_file
        game = self.home / "Test.z64"
        game.write_bytes(bytes.fromhex("80371240") + bytes(8192))
        for device in ("pi","mini"):
            if device == "mini":
                self.mini()
            for mode,size in (("auto","640x480"),("performance","320x240"),
                              ("balanced","640x480"),("quality","960x720")):
                args = self.rom(retro.N64)
                args[-1] = str(game)
                state = self.profile(retro.N64,mode)
                self.assertIn(size.replace("x"," × "),state["summary"])
                self.hw.reset_mock()
                with ExitStack() as session, patch.object(n64_file,"RUNTIME",self.run):
                    cmd = n64_session.command(gfx.prepare(args,GAME,session=session),"auto",session,game_id=GAME)
                    self.assertLessEqual(self.hw.call_count,1)
                    cfg = Path(cmd[2].split("|")[-1])
                    opt = (cfg.parent/"game.opt").read_text()
                    self.assertIn('mupen64plus-43screensize = "'+size+'"',opt)
                    self.assertIn('mupen64plus-Framerate = "Original"',opt)
                    self.assertEqual("egl_x" in cfg.read_text(),device=="pi")
                self.assertFalse(cfg.exists())

    def test_automatic_limits_are_per_launch_not_saved(self):
        for device in ("pi","mini"):
            if device=="mini":
                self.mini()
            self.assertEqual(self.profile("ppsspp")["scale"],2)
            for problem in (dict(cpuTemp=75),dict(ramAvailable=512),dict(cores=2),
                            dict(renderer="llvmpipe"),dict(accelerated=False)):
                with patch.dict(self.board,problem):
                    self.assertEqual(self.profile(retro.N64)["effective"],"performance")
                    self.assertEqual(self.profile("ppsspp")["scale"],1)
                    self.assertEqual(self.profile(retro.N64,"quality")["effective"],"quality")
            self.assertEqual(self.profile(retro.N64)["effective"],"balanced")
            self.assertEqual(self.profile("dolphin")["scale"],1)
            self.assertEqual(self.profile("play")["scale"],1)
        self.assertEqual(gfx.PROFILES.read_text(),"{}")

    def test_n64_intel_vulkan_but_software_gl_uses_320(self):
        import n64_file
        self.mini()
        self.board.update(vulkan="Intel(R) HD Graphics 500", renderer="llvmpipe", accelerated=False)
        self.assertIn("320 × 240", self.profile(retro.N64)["summary"])
        game = self.home / "Test.z64"
        game.write_bytes(bytes.fromhex("80371240") + bytes(8192))
        args = self.rom(retro.N64)
        args[-1] = str(game)
        with ExitStack() as session, patch.object(n64_file,"RUNTIME",self.run):
            cmd = n64_session.command(args, "auto", session, game_id=GAME)
            cfg = Path(cmd[2].split("|")[-1])
            self.assertIn('mupen64plus-43screensize = "320x240"', (cfg.parent/"game.opt").read_text())
            self.assertNotIn("egl_x", cfg.read_text())

    def test_psx_preserves_bios_and_isolates_each_run(self):
        base = self.config/"config/PCSX-ReARMed/PCSX-ReARMed.opt"
        base.parent.mkdir(parents=True)
        old = 'pcsx_rearmed_bios = "hle"\npcsx_rearmed_neon_enhancement_enable = "disabled"\n'
        base.write_text(old)
        cmd = self.rom("pcsx_rearmed",".chd")
        with ExitStack() as first, ExitStack() as second:
            opt = self.options(cmd,first)
            alternate = self.options(cmd,second,OTHER)
            self.assertNotEqual(opt,alternate)
            self.assertEqual(opt.parent.stat().st_mode & 0o777,0o700)
            self.assertIn('pcsx_rearmed_bios = "hle"',opt.read_text())
            self.assertIn('pcsx_rearmed_neon_enhancement_enable = "enabled"',opt.read_text())
            self.assertEqual(opt.read_text().count("neon_enhancement_enable"),1)
            opt.write_text("changed by the emulator")
            self.assertNotEqual(opt.read_text(),alternate.read_text())
        self.assertFalse(opt.exists())
        self.assertFalse(alternate.exists())
        self.assertEqual(list(self.run.iterdir()), [])
        self.assertEqual(base.read_text(),old)

    def test_old_executables_and_existing_custom_config(self):
        with ExitStack() as session:
            cmd = self.rom("pcsx_rearmed",".exe")
            self.profile("pcsx_rearmed","quality")
            self.assertIsNone(self.options(cmd,session))
            self.assertIsNone(self.options(cmd,session,"pack:sternwache"))
            self.profile("pcsx_rearmed","quality","pack:sternwache")
            self.assertIn('enable = "enabled"', self.options(cmd,session,"pack:sternwache").read_text())
            (self.config/"retroarch.cfg").write_text('core_options_path = "/private/custom.opt"')
            self.assertIsNone(self.options(cmd,session,"pack:sternwache"))

    def test_only_exact_supported_cores_receive_special_options(self):
        for core,expected in (("bsnes",'bsnes_mode7_scale = "2x"'),
                              ("melonds",'melonds_threaded_renderer = "enabled"'),
                              ("desmume",'desmume_internal_resolution = "512x384"'),
                              ("flycast",'reicast_internal_resolution = "960x720"')):
            self.profile(core,"quality")
            args = self.rom(core)
            with ExitStack() as session:
                self.assertIn(expected,self.options(args,session).read_text())
                self.assertEqual(retro.identify(args[0],"/tmp/"+Path(args[-2]).name),"retroarch")
                self.profile(core,"off")
                self.assertEqual(gfx.prepare(args,GAME,session=session),args)
        self.mini()
        with ExitStack() as session:
            self.profile("flycast")
            self.assertIn('reicast_internal_resolution = "640x480"',self.options(self.rom("flycast"),session).read_text())

    def test_meter_is_local_to_one_title_and_does_not_change_timing(self):
        req = dict(action="graphics-meter",id=GAME,emulator="retroarch",enabled=True)
        for invalid in (dict(id="steam:1"),dict(enabled=1),dict(emulator="ppsspp"),dict(path="x")):
            self.assertFalse(gfx.request({**req,**invalid})["ok"])
        self.assertTrue(gfx.request(req)["meter"])
        args = self.rom("bsnes")
        self.assertEqual(gfx.with_meter(args,OTHER),args)
        overlay = gfx.with_meter(args,GAME)
        self.assertEqual(Path(overlay[2].split("|")[-1]).read_text(),
                         'fps_show = "true"\nfps_update_interval = "60"\n')
        self.assertFalse(gfx.request({**req,"enabled":False})["meter"])
        self.assertEqual(gfx.with_meter(args,GAME),args)


if __name__=="__main__":
    unittest.main()
