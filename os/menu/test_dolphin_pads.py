"""Simulated Linux pad inventories for Dolphin. No ROMs or controller required."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from dolphin_pads import configure


DS4 = dict(name="Sony Interactive Entertainment Wireless Controller", bus=3,
           vendor=0x054c, product=0x09cc, west=308,
           keys=(304, 305, 307, 308, 310, 311, 312, 313, 314, 315, 316, 317, 318),
           axes=(0, 1, 2, 3, 4, 5, 16, 17))
XBOX = dict(DS4, name="Microsoft X-Box 360 pad", vendor=0x045e, product=0x028e,
            west=307, keys=(304, 305, 307, 308, 310, 311, 314, 315, 316, 317, 318))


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
