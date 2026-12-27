"""Synthetic joydev snapshots. No controller, display or ROM required."""
import os
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))
import native_pads as native


SONY = dict(path="/dev/input/event7", bus=5, vendor=0x054c, product=0x09cc, version=0x8111, west=308)
XBOX = dict(path="/dev/input/event9", bus=3, vendor=0x045e, product=0x028e, version=0x0114, west=307)
AXES = bytes([0, 1, 2, 3, 4, 5, 16, 17])
BUTTONS = (304, 305, 307, 308, 310, 311, 314, 315, 316, 317, 318)
DS4 = (2, AXES, BUTTONS[:6] + (312, 313) + BUTTONS[6:])
X360 = (0, AXES, BUTTONS)


class NativePadsTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        env = mock.patch.dict(os.environ, MEDNAFEN_HOME=tmp.name, XDG_RUNTIME_DIR=tmp.name, XDG_CONFIG_HOME=tmp.name)
        env.start()
        self.addCleanup(env.stop)

    def mappings(self, module, pads, devices):
        original = ["/usr/bin/mednafen", "-force_module", module, "-video.fs", "1", "/game.bin"]
        with mock.patch.object(native, "_joydev", side_effect=devices):
            cmd = native.configure(original, pads)
        self.assertEqual(cmd[:-3] + cmd[-1:], original)
        self.assertEqual(cmd[-3], "-ovconfig")
        return dict(line.split(" ", 1) for line in Path(cmd[-2]).read_text().splitlines())

    def test_sony_usb_bluetooth_and_xbox_have_distinct_ids_and_left_buttons(self):
        for bus in (3, 5):
            m = self.mappings("ss", [dict(SONY, bus=bus), XBOX], [DS4, X360])
            sony = f"joystick 0x000{bus}054c09cc81110008000d00000000"
            xbox = "joystick 0x0003045e028e01140008000b00000000"
            self.assertEqual(m["ss.input.port1.gamepad.a"], "keyboard 0x0 89 || " + sony + " button_3")
            self.assertEqual(m["ss.input.port2.gamepad.a"], xbox + " button_2")
            self.assertEqual(m["ss.input.port2.gamepad.right"], xbox + " abs_6+ || " + xbox + " abs_0+")
            self.assertTrue(m["ss.input.port1.gamepad.ls"].endswith(" button_6"))
            self.assertEqual(m["ss.input.port2.gamepad.ls"], xbox + " abs_2-+")

    def test_identical_pads_use_js_order_for_ids_and_inventory_order_for_players(self):
        m = self.mappings("md", [XBOX, dict(XBOX, path="/dev/input/event15")], [(10, AXES, BUTTONS), X360])
        self.assertIn("00000001 button_0", m["md.input.port1.gamepad.b"])
        self.assertIn("00000000 button_0", m["md.input.port2.gamepad6.b"])

    def test_virtual_devices_and_disconnection(self):
        for module, key in (("gg", "builtin.gamepad.start"), ("sms", "port1.gamepad.pause"),
                            ("pce", "port1.gamepad.mode_select"), ("pcfx", "port1.gamepad.mode2")):
            m = self.mappings(module, [SONY, XBOX], [FileNotFoundError(), X360])
            self.assertIn("joystick 0x0003045e", m[module + ".input." + key])

    def test_keep_manual_bindings_and_unbound_actions(self):
        cfg = self.root / "mednafen.cfg"
        manual = "md.input.port1.gamepad.a keyboard 0x0 1\nmd.input.port1.gamepad.c \n"
        cfg.write_text(manual)
        m = self.mappings("md", [SONY], [DS4])
        self.assertNotIn("md.input.port1.gamepad.a", m)
        self.assertNotIn("md.input.port1.gamepad.c", m)
        self.assertIn("md.input.port1.gamepad.b", m)
        self.assertEqual(cfg.read_text(), manual)

    def test_read_hardware_maps(self):
        responses = {0x80016a11: bytes([8]), 0x80016a12: bytes([11]),
                     0x80406a32: AXES.ljust(64, b"\0"),
                     0x84006a34: struct.pack("=11H", *BUTTONS).ljust(1024, b"\0")}
        with mock.patch.object(Path, "glob", return_value=[Path("js0")]), \
                mock.patch.object(Path, "open"), \
                mock.patch.object(native.fcntl, "ioctl", side_effect=lambda f, n, b: responses[n]):
            self.assertEqual(native._joydev(XBOX), X360)

    def test_psp_first_run_only_includes_sdl_shoulders_and_keyboard(self):
        argv = ["/usr/bin/PPSSPPQt", "/game.iso"]
        path = self.root / "ppsspp/PSP/SYSTEM/controls.ini"
        self.assertEqual(native.configure(argv, [SONY]), argv)
        data = path.read_text().splitlines()
        self.assertEqual(data[0], "[ControlMapping]")
        mapping = dict(line.split(" = ") for line in data[1:])
        self.assertEqual(len(mapping), 22)
        self.assertEqual(mapping["L"], "1-45,10-193,10-194")
        self.assertEqual(mapping["R"], "1-51,10-192,10-195")
        self.assertIn("10-4003", mapping["An.Up"])
        self.assertIn("10-189", mapping["Cross"])
        path.write_text("[ControlMapping]\nL = 1-41\n")
        self.assertEqual(native.configure(argv, [XBOX]), argv)
        self.assertEqual(path.read_text(), "[ControlMapping]\nL = 1-41\n")

    def test_psp_read_only_settings_do_not_block_launch(self):
        argv = ["/usr/bin/PPSSPPQt", "/game.iso"]
        with mock.patch.object(os, "link", side_effect=PermissionError()):
            self.assertEqual(native.configure(argv, [XBOX]), argv)
        self.assertFalse(any(f.is_file() for f in self.root.rglob("*")))

    def test_skip_missing_devices_custom_flags_and_unrelated_emulators(self):
        with mock.patch.object(native, "_joydev", side_effect=PermissionError()):
            for argv in (["dolphin-emu", "/game.iso"], ["mednafen", "-force_module", "ss", "/game.cue"],
                         ["mednafen", "-force_module", "md", "-ovconfig", "/mine.cfg", "/game.bin"]):
                self.assertEqual(native.configure(argv, [XBOX]), argv)
        self.assertEqual(list(self.root.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
