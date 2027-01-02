"""Cross-check manager, launch arguments and per-title overrides with simulated devices."""
import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import device_profile
import game_graphics as games
import hardware
import hardware_manager


class Policy(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.arch = SimpleNamespace(machine="x86_64")
        self.enterContext(patch.multiple(os, getuid=lambda:1000, geteuid=lambda:1000,
                                        uname=lambda:self.arch, cpu_count=lambda:4))
        self.enterContext(patch.multiple(hardware, SYS=self.home, PROC=self.home/"proc", _snapshot=None,
                                         _model=lambda _: "PC", _temperature=lambda:57,
                                         _memory=lambda:(7680,3000)))
        self.enterContext(patch.object(hardware_manager, "APK_DB", self.home/"installed"))
        self.enterContext(patch.object(Path, "is_char_device", return_value=True))
        self.enterContext(patch.object(os, "access", return_value=True))
        self.enterContext(patch.multiple(games, PLAY=self.home/"play", PROFILES=self.home/"profiles"))
        self.va = self.enterContext(patch.object(hardware, "va_h264", return_value=True))
        self.run = self.enterContext(patch.object(hardware.subprocess, "run", side_effect=AssertionError))
        self.enterContext(patch.object(hardware,"_probe",return_value="HDMI-1 connected primary 1920x1080+0+0"))
        self.gpu = self.enterContext(patch.object(hardware,"_graphics",
                        return_value=dict(accelerated=True, renderer="AMD Radeon", vulkan="AMD Radeon")))

    def render(self, vendor="0x1002", driver="amdgpu", node="renderD128"):
        dev=self.home/"class/drm"/node/"device"
        dev.mkdir(parents=True,exist_ok=True)
        (dev/"vendor").write_text(vendor)
        (dev/"uevent").write_text("DRIVER="+driver+"\n")

    def panel(self):
        return hardware.request(dict(action="hardware",display="current"))["hardwareManager"]

    def test_compact_pc_matches_manager_and_game_and_keeps_manual_settings(self):
        for vendor, driver in (("0x1002","amdgpu"),("0x8086","i915"),("0x8086","xe")):
            with self.subTest(driver=driver):
                self.render(vendor,driver)
                self.assertEqual(hardware.compact_adapter(), (driver, hardware.RENDER/"renderD128"))
                info=self.panel()
                self.assertEqual((info["recommendedProfile"],info["cloudTarget"],info["videoH264"]),
                                 ("Leistung","720p · Ziel 60 FPS",True))
                self.assertEqual(hardware.local_limit(),30)
                for mode,expected in [("auto",(1280,720,30)),("balanced",(1600,900,60)),("quality",(1920,1080,60))]:
                    p=games._profile("native:pingus","",mode)
                    self.assertEqual((p["width"],p["height"],p["fps"]),expected)
        self.assertFalse(games.PROFILES.exists())

    def test_ambiguous_renderers_no_guessed_cloud_driver_or_quality(self):
        self.render()
        self.render("0x8086","i915","renderD129")
        self.gpu.return_value.update(vulkan="AMD Radeon RX 7700 XT")
        with patch.object(os,"cpu_count",return_value=12), patch.object(hardware,"_memory",return_value=(16384,10000)):
            self.assertEqual(hardware.compact_adapter(),(None,None))
            self.assertEqual(self.panel()["recommendedProfile"],"Ausgewogen")
            self.assertEqual(games._profile("steam:220","","auto")["effective"],"balanced")
            self.assertEqual(hardware.local_limit(),0)
            self.va.assert_not_called()

    def test_higher_quality_requires_a_single_gpu_and_cool_system(self):
        self.render()
        self.gpu.return_value.update(vulkan="AMD Radeon RX 7700 XT")
        with patch.object(os,"cpu_count",return_value=12), patch.object(hardware,"_memory",return_value=(16384,10000)):
            self.assertEqual(self.panel()["recommendedProfile"],"Qualität")
            self.assertEqual(games._profile("steam:220","","auto")["effective"],"quality")
            with patch.object(hardware,"_temperature",return_value=75):
                self.assertEqual(self.panel()["recommendedProfile"],"Leistung")
                self.assertEqual(games._profile("steam:220","","auto")["width"],960)
                self.assertEqual(hardware.local_limit(),30)
            self.gpu.return_value.update(accelerated=False,renderer="llvmpipe")
            self.assertEqual(self.panel()["recommendedProfile"],"Leistung")
            self.assertEqual(games._profile("steam:220","","auto")["effective"],"performance")

    def test_system_scan_and_video_check_are_never_part_of_sampling_or_game_launch(self):
        self.render()
        with patch.object(hardware_manager,"inventory",side_effect=AssertionError):
            hardware.request(dict(action="performance"))
            games._profile("native:pingus","","auto")
            self.assertNotIn("hardwareManager",hardware.request(dict(action="hardware")))
            self.va.assert_not_called()

    def test_unknown_pci_vendor_or_driver_and_inaccessible_node(self):
        for vendor,driver in (("0x1002","i915"),("0x8086","unknown"),("0x1234","amdgpu")):
            self.render(vendor,driver)
            self.assertEqual(hardware.pc_adapter(),(None,None))
        self.render()
        with patch.object(os,"access",return_value=False):
            self.assertEqual(hardware.compact_adapter(),(None,None))
        self.assertFalse(device_profile.pc_compact("amdgpu",None,2))
        self.assertFalse(device_profile.pc_compact("i915",4096,None))
        self.assertFalse(device_profile.pc_compact("xe",8192,8))

    def test_import_of_numeric_limits_keeps_old_slot_readable(self):
        old = games.PLAY.with_name("play-profiles.json")
        key = "native:zg-kardyron"
        rows = {key:dict(scope="system", limit=60, meter=True),
                "native:kipu":dict(scope="cpu", limit=0, meter=False)}
        original = json.dumps(rows)
        old.write_text(original)
        self.assertEqual(games._play(key), rows[key])
        self.assertFalse(games.PLAY.exists())
        self.assertEqual(games._play(key, dict(limit="auto"))["limit"], "auto")
        self.assertEqual(old.read_text(), original)
        self.assertEqual(games._play("native:kipu"), rows["native:kipu"])
        self.assertIs(games._play(key)["meter"], True)

    def test_auto_studio_game_limits_only_verified_launch_and_never_changes_hdmi(self):
        self.render()
        args=["KARDYRON","--resolution","1920x1080","--rendering-method","gl_compatibility","--","--pi"]
        env=dict(ZOCKO_GAME_ID="kardyron")
        def settings(**change):
            return games.request(dict(action="graphics-play",id="zlocal:native:zg-kardyron",**change))
        def launch():
            return games.play_options(args,env,None,True)[0]
        self.assertEqual(settings()["limit"],"auto")
        self.assertEqual(games.play_options(args,env,None,False)[0],args)
        self.assertEqual(launch(),args[:-2]+["--max-fps","30",*args[-2:]])
        self.assertFalse(games.PLAY.exists())
        self.assertEqual(settings(limit=60)["effectiveLimit"],60)
        self.assertEqual(launch()[-3],"60")
        self.assertEqual(settings(limit=0)["limit"],0)
        self.assertEqual(launch(),args)
        self.assertTrue(settings(limit="auto")["ok"])
        self.assertFalse(settings(limit="240")["ok"])
        self.assertFalse(games.request(dict(action="graphics-play",id="native:kipu",limit="auto"))["ok"])
        self.assertEqual(games.play_options(args,dict(ZOCKO_GAME_ID="kipu"),None,True)[0],args)
        self.arch.machine="aarch64"
        with patch.object(hardware,"_model",return_value="Raspberry Pi 5 Model B"):
            self.assertEqual(launch(),args[:-2]+["--max-fps","60",*args[-2:]])
            with patch.object(hardware,"_memory",return_value=(7840,500)):
                self.assertEqual(launch()[-3],"30")
            self.assertEqual(launch()[-3],"60")
        self.run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
