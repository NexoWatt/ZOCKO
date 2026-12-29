"""Simulated Linux pad inventories for Dolphin. No ROMs or controller required."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from dolphin_pads import configure, live_supported


DS4 = dict(name="Sony Interactive Entertainment Wireless Controller", bus=3,
           vendor=0x054c, product=0x09cc, west=308,
           keys=(304, 305, 307, 308, 310, 311, 312, 313, 314, 315, 316, 317, 318),
           axes=(0, 1, 2, 3, 4, 5, 16, 17))
XBOX = dict(DS4, name="Microsoft X-Box 360 pad", vendor=0x045e, product=0x028e,
            west=307, keys=(304, 305, 307, 308, 310, 311, 314, 315, 316, 317, 318))
PLAYERS = [dict(XBOX, slot=n, name=f"ZOCKO Player {n}", live=True, version=0x5a00+n)
           for n in range(1, 5)]
ARGV = ["dolphin-emu", "-b", "-e", "/game.iso"]


class DolphinPads(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)
        self.config = self.home / ".config/dolphin-emu"
        self.gc = self.config / "GCPadNew.ini"
        self.wii = self.config / "WiimoteNew.ini"

    def launch(self, *pads, system="gc"):
        return configure(system, pads, home=self.home)

    def test_ds4_usb_and_bluetooth(self):
        for bus in (3, 5):
            self.assertEqual(self.launch(dict(DS4, bus=bus)), ["-C", "Dolphin.Core.SIDevice0=6"])
            data = self.gc.read_text()
            for binding in ("[GCPad1]", "Device = evdev/0/" + DS4["name"],
                            "Buttons/A = `Button 0`", "Buttons/B = `Button 1`",
                            "Buttons/X = `Button 3`", "Buttons/Y = `Button 2`",
                            "Buttons/Start = `Button 9`", "D-Pad/Down = `Axis 7+`",
                            "Main Stick/Left = `Axis 0-`", "C-Stick/Up = `Axis 4-`",
                            "Triggers/L-Analog = `Full Axis 2+`", "Triggers/R = `Full Axis 5+`"):
                self.assertIn(binding, data.splitlines())

    def test_xbox_and_duplicate_names_and_four_ports(self):
        flags = self.launch(DS4, XBOX, DS4, XBOX, DS4)
        self.assertEqual(len(flags), 8)
        self.assertEqual(flags[-1], "Dolphin.Core.SIDevice3=6")
        data = self.gc.read_text()
        self.assertNotIn("[GCPad5]", data)
        self.assertIn("[GCPad3]\nDevice = evdev/1/" + DS4["name"], data)
        self.assertIn("[GCPad4]\nDevice = evdev/1/" + XBOX["name"], data)
        self.launch(XBOX)
        data = self.gc.read_text()
        self.assertNotIn("[GCPad2]", data)
        self.assertIn("Buttons/X = `Button 2`", data)
        self.assertIn("Buttons/Y = `Button 3`", data)
        self.assertIn("Buttons/Start = `Button 7`", data)

    def test_live_reserves_all_ports_and_falls_back_to_direct_pads(self):
        with patch.object(Path, "home", return_value=self.home):
            for system, profile, group in (("gc", self.gc, "GCPad"), ("wii", self.wii, "Wiimote")):
                self.launch(DS4, system=system)
                self.assertTrue(live_supported(ARGV, system))
                flags = self.launch(DS4, *reversed(PLAYERS), XBOX, system=system)
                self.assertEqual(len(flags), 8)
                data = profile.read_text()
                for n in range(1, 5):
                    self.assertIn(f"[{group}{n}]\nDevice = evdev/0/ZOCKO Player {n}\n", data)
                    self.assertIn(f"Wiimote.Wiimote{n}.Source=1" if system == "wii"
                                  else f"Dolphin.Core.SIDevice{n-1}=6", flags)
                self.assertNotIn(DS4["name"], data)
                self.assertNotIn(XBOX["name"], data)
                self.assertTrue(live_supported(ARGV, system))
                self.assertTrue(self.launch(XBOX, system=system))
                self.assertNotIn("ZOCKO Player", profile.read_text())

    def test_live_respects_custom_profiles_and_real_remotes_even_after_preflight(self):
        with patch.object(Path, "home", return_value=self.home):
            self.assertFalse(live_supported(["flatpak", "run", "Dolphin"], "gc"))
            self.assertFalse(live_supported([ARGV[0], "-C", "Wiimote.Wiimote1.Source=2", *ARGV[1:]], "wii"))
            self.assertTrue(live_supported(ARGV, "gc"))
            self.config.mkdir(parents=True)
            manual = "[GCPad1]\nDevice = My adapter\n"
            self.gc.write_text(manual)
            self.assertFalse(live_supported(ARGV, "gc"))
            with self.assertRaises(ValueError):
                self.launch(*PLAYERS)
            self.assertEqual(self.gc.read_text(), manual)
            marker = self.home / ".config/zocko/real-wii-remote"
            marker.parent.mkdir()
            marker.touch()
            self.assertFalse(live_supported(ARGV, "wii"))
            with self.assertRaises(ValueError):
                self.launch(*PLAYERS, system="wii")
            self.assertFalse(self.wii.exists())

    def test_partial_or_ambiguous_live_set_does_not_replace_good_profile(self):
        self.launch(DS4)
        data = self.gc.read_bytes()
        for pads in (PLAYERS[:3], PLAYERS + PLAYERS[:1], PLAYERS + [dict(XBOX, name="ZOCKO Player 1")],
                     PLAYERS[:3] + [dict(PLAYERS[3], keys=())]):
            with self.assertRaises(ValueError):
                self.launch(*pads)
            self.assertEqual(data, self.gc.read_bytes())
        with patch.object(Path, "replace", side_effect=OSError("read only")):
            with self.assertRaises(ValueError):
                self.launch(*PLAYERS)
        self.assertEqual(data, self.gc.read_bytes())

    def test_wii_emulation_and_real_remote(self):
        self.assertEqual(self.launch(DS4, XBOX, system="wii"),
                         ["-C", "Wiimote.Wiimote1.Source=1", "-C", "Wiimote.Wiimote2.Source=1"])
        data = self.wii.read_text()
        self.assertIn("Extension = Nunchuk", data)
        self.assertIn("Nunchuk/Stick/Left = `Axis 0-`", data)
        self.assertIn("IR/Down = `Axis 4+`", data)
        self.assertIn("Shake/X = `Button 5`", data)
        marker = self.home / ".config/zocko/real-wii-remote"
        marker.parent.mkdir()
        marker.touch()
        self.assertEqual(self.launch(XBOX, system="wii"), [])
        self.assertEqual(data, self.wii.read_text())
        self.assertTrue(self.launch(DS4))

    def test_sparse_gc_ports_and_standby_pad_in_physical_order(self):
        flags = self.launch(dict(DS4, slot=2, index=5), dict(DS4, slot=4, index=1),
                            dict(DS4, slot=0, index=0))
        self.assertEqual(flags, ["-C", "Dolphin.Core.SIDevice0=0", "-C", "Dolphin.Core.SIDevice1=6",
                                 "-C", "Dolphin.Core.SIDevice2=0", "-C", "Dolphin.Core.SIDevice3=6"])
        data = self.gc.read_text()
        self.assertIn("[GCPad2]\nDevice = evdev/2/" + DS4["name"], data)
        self.assertIn("[GCPad4]\nDevice = evdev/1/" + DS4["name"], data)
        self.assertNotIn("evdev/0/", data)
        self.assertNotIn("[GCPad1]", data)
        self.assertNotIn("[GCPad3]", data)

    def test_wii_remote_stays_separate_from_emulated_ports(self):
        remote = dict(DS4, name="Nintendo Wii Remote", kind="wii", slot=1, index=0)
        self.assertEqual(self.launch(remote), [])
        self.assertFalse(self.gc.exists())
        pads = (remote, dict(XBOX, slot=3, index=1))
        flags = self.launch(*pads, system="wii")
        self.assertEqual(flags, ["-C", "Wiimote.Wiimote1.Source=0", "-C", "Wiimote.Wiimote2.Source=0",
                                 "-C", "Wiimote.Wiimote3.Source=1", "-C", "Wiimote.Wiimote4.Source=0"])
        data = self.wii.read_text()
        self.assertIn("[Wiimote3]\nDevice = evdev/0/" + XBOX["name"], data)
        self.assertNotIn("Nintendo Wii Remote", data)
        marker = self.home / ".config/zocko/real-wii-remote"
        marker.parent.mkdir()
        marker.touch()
        self.assertEqual(self.launch(*pads, system="wii"), [])
        self.assertEqual(data, self.wii.read_text())

    def test_explicit_ports_respect_manual_profiles_and_absent_players(self):
        self.assertEqual(self.launch(dict(DS4, slot=0)), [])
        self.assertFalse(self.gc.exists())
        self.config.mkdir(parents=True)
        manual = "[GCPad1]\nDevice = My adapter\n"
        self.gc.write_text(manual)
        self.assertEqual(self.launch(dict(XBOX, slot=3)), [])
        self.assertEqual(self.gc.read_text(), manual)

    def test_mixed_legacy_explicit_and_invalid_slot_numbers(self):
        self.launch(DS4, dict(XBOX, slot=1), dict(DS4, slot=1), dict(XBOX, slot=5),
                    dict(DS4, slot=True), dict(DS4, slot="1\n[Core]"))
        data = self.gc.read_text()
        self.assertIn("[GCPad1]\nDevice = evdev/0/" + XBOX["name"], data)
        self.assertIn("[GCPad2]\nDevice = evdev/0/" + DS4["name"], data)
        self.assertEqual(data.count("[GCPad"), 2)

    def test_directinput_pads_and_sparse_axes(self):
        legacy = dict(name="USB Pad", keys=tuple(range(288, 298)), axes=(0, 1, 2, 5))
        self.assertTrue(self.launch(legacy))
        data = self.gc.read_text()
        self.assertIn("D-Pad/Up = `Axis 1-`", data)
        self.assertIn("C-Stick/Down = `Axis 3+`", data)
        self.assertIn("Triggers/L = `Button 6`", data)
        pad = dict(DS4, keys=(116, *DS4["keys"], 544, 545, 546, 547), axes=(0, 1, 3, 4))
        self.launch(pad)
        data = self.gc.read_text()
        self.assertIn("D-Pad/Up = `Button 14`", data)
        self.assertIn("Buttons/A = `Button 1`", data)
        self.assertIn("C-Stick/Down = `Axis 3+`", data)

    def test_bracketed_modes_and_consecutive_face_buttons(self):
        pad = dict(XBOX, name="USB [XInput] Gamepad", keys=(304, 305, 306, 307, 315))
        self.assertEqual(self.launch(pad), ["-C", "Dolphin.Core.SIDevice0=6"])
        data = self.gc.read_text()
        self.assertIn("Device = evdev/0/USB [XInput] Gamepad", data)
        self.assertIn("Buttons/X = `Button 2`", data)
        self.assertIn("Buttons/Y = `Button 3`", data)
        legacy = dict(pad, name="USB [DirectInput] Gamepad", keys=(288, 289, 290, 291, 314, 315))
        self.assertTrue(self.launch(legacy, system="wii"))
        self.assertIn("Buttons/+ = `Button 5`", self.wii.read_text())
        self.assertIn("Buttons/- = `Button 4`", self.wii.read_text())

    def test_manual_profile_and_edit_win(self):
        self.config.mkdir(parents=True)
        self.wii.write_text("[Wiimote1]\nSource = 2\n")
        self.assertEqual(self.launch(DS4, system="wii"), [])
        self.assertEqual(self.wii.read_text(), "[Wiimote1]\nSource = 2\n")
        self.launch(DS4)
        edited = self.gc.read_text().replace("Button 0", "Button 2")
        self.gc.write_text(edited)
        self.assertEqual(self.launch(XBOX), [])
        self.assertEqual(self.gc.read_text(), edited)

    def test_adapter_and_bluetooth_passthrough_win(self):
        self.config.mkdir(parents=True)
        settings = self.config / "Dolphin.ini"
        settings.write_text("[Core]\nSIDevice0 = 12\n[BluetoothPassthrough]\nEnabled = True\n")
        self.assertEqual(self.launch(DS4), [])
        self.assertEqual(self.launch(DS4, system="wii"), [])
        self.assertFalse(self.gc.exists())
        self.assertFalse(self.wii.exists())
        settings.write_text("[Core]\nSIDevice0 = 6\nSIDevice1 = 0\n")
        self.assertTrue(self.launch(XBOX))

    def test_repeated_launch_and_disconnect(self):
        self.assertEqual(self.launch(), [])
        self.assertFalse(self.gc.exists())
        self.launch(DS4)
        with patch("dolphin_pads.tempfile.NamedTemporaryFile", side_effect=AssertionError):
            self.assertTrue(self.launch(DS4))
        self.assertEqual(self.launch(), [])
        self.assertEqual(self.gc.read_bytes(), b"")

    def test_failed_write_preserves_previous_file(self):
        self.launch(DS4)
        data = self.gc.read_bytes()
        with patch.object(Path, "replace", side_effect=OSError("read only")):
            self.assertEqual(self.launch(XBOX), [])
        self.assertEqual(self.gc.read_bytes(), data)
        self.assertEqual(list(self.config.iterdir()), [self.gc])

    def test_no_injection_or_symlink_write(self):
        self.assertEqual(self.launch(dict(DS4, name="Evil\n[Core]\nSIDevice0 = 0")), [])
        self.assertEqual(self.launch(dict(DS4, name="foo\rbar")), [])
        self.assertEqual(self.launch(DS4, system="../other"), [])
        self.assertFalse(self.gc.exists())
        self.config.mkdir(parents=True)
        target = self.home / "other"
        target.touch()
        self.gc.symlink_to(target)
        self.assertEqual(self.launch(DS4), [])
        self.assertTrue(self.gc.is_symlink())
        self.assertEqual(target.read_bytes(), b"")


if __name__ == "__main__":
    unittest.main()
