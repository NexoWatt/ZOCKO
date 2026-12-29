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
PLAYERS = [dict(XBOX, slot=n, path=f"/dev/input/event{20+n}", name=f"ZOCKO Player {n}",
                live=True, version=0x5a00+n) for n in range(1, 5)]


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

    def test_live_slots_ignore_physical_devices_and_joydev_order(self):
        argv = ["mednafen", "-force_module", "md", "/game.bin"]
        self.assertTrue(native.live_supported(argv, "megadrive"))
        pads = [XBOX, *reversed(PLAYERS), SONY]
        for module, count in (("md", 4), ("ss", 4), ("sms", 2), ("gg", 1),
                              ("pce", 4), ("pcfx", 4)):
            with self.subTest(module=module):
                mapped = self.mappings(module, pads, [(js, AXES, BUTTONS) for js in (7, 0, 3, 1)][:count])
                for slot in range(1, count+1):
                    name = "builtin" if module == "gg" else f"port{slot}"
                    setting = f"{module}.input.{name}.gamepad.left"
                    self.assertIn(f"0x0003045e028e5a0{slot}0008000b00000000 abs_6-", mapped[setting])
                self.assertFalse(any(f".port{count+1}." in setting for setting in mapped))

    def test_live_start_waits_for_all_joydev_nodes_before_replacing_profile(self):
        argv = ["mednafen", "-force_module", "md", "/game.bin"]
        for players, devices in ((PLAYERS[:2], []), (PLAYERS + PLAYERS[:1], []),
                                 (PLAYERS, [X360, StopIteration()]), (PLAYERS, [X360, X360]),
                                 (PLAYERS, [(1, AXES, (304, 305))])):
            with mock.patch.object(native, "_joydev", side_effect=devices):
                with self.assertRaises(ValueError):
                    native.configure(argv, players)
            self.assertFalse((self.root / "zocko-pad-md.cfg").exists())

    def test_explicit_devices_and_user_bindings_bypass_live_ports(self):
        argv = ["mednafen", "-force_module", "md", "/game.bin"]
        for args in (["PPSSPPQt", "/game.iso"], argv[:-1]+["-ovconfig", "my.cfg", argv[-1]],
                     argv[:-1]+["-md.input.port1", "megamouse", argv[-1]]):
            self.assertFalse(native.live_supported(args, "megadrive"))
        cfg = self.root / "mednafen.cfg"
        for override in ("md.input.port1 megamouse", "md.input.port2 none",
                         "md.input.port1.gamepad.a joystick 0xabcd button_1"):
            cfg.write_text(override)
            self.assertFalse(native.live_supported(argv, "megadrive"))
            with self.assertRaises(ValueError):
                native.configure(argv, PLAYERS)
            self.assertEqual(cfg.read_text(), override)
        cfg.write_text("md.input.port1 gamepad6\nmd.input.port2 gamepad\n"
                       "ss.input.port1.gamepad.a joystick 0xabcd button_1\n")
        self.assertTrue(native.live_supported(argv, "megadrive"))

    def test_directinput_uses_actual_joydev_order_and_legacy_start(self):
        legacy = (1, bytes([1, 0]), (289, 288, 290, 291, 292, 293, 294, 295, 296, 297))
        m = self.mappings("md", [XBOX], [legacy])
        prefix = "md.input.port1.gamepad."
        for action, button in (("a", 2), ("b", 1), ("c", 0), ("start", 9)):
            self.assertTrue(m[prefix + action].endswith(f" button_{button}"))
        self.assertTrue(m[prefix + "right"].endswith(" abs_1+"))
        self.assertTrue(m["md.input.port1.gamepad6.mode"].endswith(" button_8"))

    def test_button_dpads_and_compact_pads_without_start(self):
        for buttons in ((706, 707, 704, 705), (544, 545, 546, 547), (103, 108, 105, 106)):
            legacy = (0, b"", (288, 289, 314, 315, *buttons))
            m = self.mappings("gg", [SONY], [legacy])
            self.assertTrue(m["gg.input.builtin.gamepad.start"].endswith(" button_3"))
            self.assertTrue(m["gg.input.builtin.gamepad.left"].endswith(" button_6"))
        compact = (0, bytes([0, 1]), (304, 305, 306, 307))
        m = self.mappings("md", [XBOX], [compact])
        self.assertTrue(m["md.input.port1.gamepad.a"].endswith(" button_2"))
        self.assertTrue(m["md.input.port1.gamepad.start"].endswith(" button_3"))
        self.assertNotIn("md.input.port1.gamepad6.start", m)
        self.assertTrue(m["md.input.port1.gamepad6.y"].endswith(" button_3"))
        m = self.mappings("sms", [SONY], [compact])
        self.assertTrue(m["sms.input.port1.gamepad.pause"].endswith(" button_3"))

    def test_explicit_ports_leave_gaps_and_count_identical_standby_devices(self):
        pads = [dict(SONY, slot=1), dict(kind="wii", slot=2),
                dict(XBOX, slot=4, index=2), dict(XBOX, slot=0, index=0)]
        m = self.mappings("md", pads, [DS4, (7, AXES, BUTTONS), X360])
        self.assertIn("keyboard 0x0 90", m["md.input.port1.gamepad.b"])
        self.assertIn("00000001 button_0", m["md.input.port4.gamepad.b"])
        self.assertFalse(any(".port2." in k or ".port3." in k for k in m))

    def test_unsupported_port_and_wii_only_leave_gamegear_controls_unmodified(self):
        argv = ["mednafen", "-force_module", "gg", "/game.gg"]
        with mock.patch.object(native, "_joydev", return_value=X360) as probe:
            pads = [dict(kind="wii", slot=1), dict(XBOX, slot=2)]
            cmd = native.configure(argv, pads)
            self.assertEqual(Path(cmd[-2]).read_text(), "sound.driver sdl\n")
            probe.assert_called_once_with(pads[1])

    def test_audio_follows_session_without_gamepad_unless_manually_overridden(self):
        cfg = self.root / "mednafen.cfg"
        cfg.write_text("sound.driver default\nsound.device default\n")
        self.assertEqual(self.mappings("ss", [], []), {"sound.driver": "sdl"})
        self.assertEqual(cfg.read_text(), "sound.driver default\nsound.device default\n")
        argv = ["mednafen", "-force_module", "md", "/game.bin"]
        custom = argv[:-1] + ["-sound.driver", "alsa", argv[-1]]
        self.assertEqual(native.configure(custom, []), custom)
        for manual in ("sound.device hw:2", "sound.driver alsa"):
            cfg.write_text(manual + "\n")
            self.assertEqual(native.configure(argv, []), argv)
            self.assertNotIn("sound.driver", self.mappings("md", [XBOX], [X360]))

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
        self.assertEqual(self.mappings("ss", [XBOX], [PermissionError()]), {"sound.driver": "sdl"})
        before = list(self.root.iterdir())
        with mock.patch.object(native, "_joydev", side_effect=PermissionError()):
            for argv in (["dolphin-emu", "/game.iso"],
                         ["mednafen", "-force_module", "md", "-ovconfig", "/mine.cfg", "/game.bin"]):
                self.assertEqual(native.configure(argv, [XBOX]), argv)
        self.assertEqual(list(self.root.iterdir()), before)


if __name__ == "__main__":
    unittest.main()
