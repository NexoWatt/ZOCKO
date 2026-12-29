"""Replay complete reports for the virtual emulator ports without evdev."""
import unittest

from pad_translation import Translator


XPAD = (304, 305, 307, 308, 310, 311, 314, 315, 316, 317, 318)
STICKS = {axis: (-32768, 32767) for axis in (0, 1, 3, 4)}
HAT = {16: (-1, 1), 17: (-1, 1)}
STANDARD = {**STICKS, **HAT, 2: (0, 255), 5: (0, 255)}
RELEASED = (set(), dict.fromkeys(STANDARD, 0))


def source(keys=XPAD, ranges=STANDARD, vendor=0x045e, product=0x028e, name='USB Gamepad'):
    return dict(name=name, path='/dev/input/event1', bus=3, keys=keys, axes=tuple(ranges),
                axis_ranges=ranges, vendor=vendor, product=product,
                west=307 if vendor == 0x045e else 308)


class Translation(unittest.TestCase):
    def test_xbox_and_pro_proxies_keep_layout_and_home_exclusive(self):
        for name in ('Microsoft X-Box 360 pad', 'ZOCKO Pro Controller 17', 'ZOCKO Joy-Con'):
            pad = Translator(source(name=name), 'n64')
            self.assertEqual(pad.axes, frozenset(STANDARD))
            self.assertEqual(pad.keys, frozenset(XPAD) - {316})
            for key in XPAD:
                self.assertEqual(pad.frame({key}, {})[0], set() if key == 316 else {key})
            frame = pad.frame({304, 307, 316}, {0: -32768, 1: 32767, 16: 1, 17: -1,
                                                2: 127, 5: 255, 3: 0, 4: -1})
            self.assertEqual(frame, ({304, 307}, {0: -32767, 1: 32767, 2: 127, 3: 0,
                                                  4: 0, 5: 255, 16: 1, 17: -1}))
            self.assertEqual(pad.frame(set(), {}), RELEASED)

    def test_physical_switch_pro_only_swaps_before_proxy(self):
        direct = Translator(source(XPAD + (312, 313), {**STICKS, **HAT}, 0x057e, 0x2009), 'n64')
        virtual = Translator(source(name='ZOCKO Pro Controller 7'), 'n64')
        pressed, values = direct.frame({305, 307, 312}, {0: 32767, 16: -1})
        self.assertEqual(pressed, {304, 307})
        self.assertEqual((values[0], values[2], values[5], values[16]), (32767, 255, 0, -1))
        self.assertEqual(virtual.frame(pressed, values), (pressed, values))
        self.assertEqual(direct.frame({304, 308, 313}, {})[0], {305, 308})

    def test_dualsense_and_other_standard_gamepads(self):
        for vendor in (0x054c, 0x1234):
            pad = Translator(source(XPAD + (312, 313), {**dict.fromkeys(range(6), (0, 255)), **HAT},
                                    vendor, 0x0ce6), 'ps2')
            for middle in (127, 128):
                self.assertEqual(pad.frame(set(), {0: middle, 1: middle}), RELEASED)
            self.assertEqual(pad.frame({308, 312}, {2: 21, 5: 93, 3: 0, 4: 255}),
                             ({307}, {0: 0, 1: 0, 2: 21, 3: -32767, 4: 32767, 5: 93, 16: 0, 17: 0}))
            self.assertEqual(pad.frame({307}, {})[0], {308})

    def test_directinput_stick_and_triggers_are_independent(self):
        ranges = {**dict.fromkeys((0, 1, 2, 5), (0, 255)), **HAT}
        pad = Translator(source(tuple(range(288, 300)), ranges, 0, 0), 'gc')
        keys, axes = pad.frame({288, 290, 295, 296, 297, 299}, {2: 255, 5: 0, 16: -1})
        self.assertEqual(keys, {304, 307, 314, 315, 318})
        self.assertEqual((axes[2], axes[5], axes[3], axes[4]), (0, 255, 32767, -32767))
        self.assertEqual((axes[0], axes[16]), (0, -1))
        # Older Bluetooth pads use the same right stick and brake/gas.
        bt = Translator(source(XPAD, {**ranges, 9: (0, 1023), 10: (0, 1023)}), 'n64')
        _, axes = bt.frame(set(), {2: 127, 5: 128, 9: 1023, 10: 512})
        self.assertEqual((axes[2], axes[5], axes[3], axes[4]), (128, 255, 0, 0))

    def test_n64_digital_buttons_and_hats(self):
        for up, down, left, right in ((544, 545, 546, 547), (103, 108, 105, 106),
                                      (706, 707, 704, 705)):
            pad = Translator(source((304, 305, 310, up, down, left, right), {}), 'n64')
            keys, axes = pad.frame({304, 305, 310, up, right}, {})
            self.assertEqual(keys, {304, 307})
            self.assertEqual((axes[0], axes[1], axes[2], axes[16], axes[17]),
                             (32767, -32767, 255, 1, -1))
            self.assertEqual(pad.frame({up, down, left, right}, {}), RELEASED)
        for system in ('n64', 'gc', 'gamecube', 'wii', 'psp', 'snes'):
            pad = Translator(source((304, 305), HAT), system)
            _, axes = pad.frame(set(), {16: -1, 17: 1})
            self.assertEqual((axes[16], axes[17]), (-1, 1))
            self.assertEqual((axes[0], axes[1]), (0, 0) if system == 'snes' else (-32767, 32767))

    def test_nes_four_button_compact_pad(self):
        for keys in ((288, 289, 290, 291), (304, 305, 306, 307), (304, 305, 308, 307)):
            pad = Translator(source(keys, {0: (0, 255), 1: (0, 255)}, 0, 0), 'nes')
            self.assertEqual(pad.frame(set(keys), {0: 0, 1: 255}),
                             ({304, 305, 314, 315}, {0: -32767, 1: 32767, 2: 0, 3: 0, 4: 0,
                                                    5: 0, 16: -1, 17: 1}))
            self.assertEqual(pad.frame({keys[3]}, {})[0], {315})

    def test_compact_sega_pad_can_still_start_after_hotplug(self):
        for system in ('sms', 'gg', 'gamegear', 'megadrive', 'md'):
            pad = Translator(source((288, 289, 290, 291), HAT, 0, 0), system)
            self.assertEqual(pad.frame({291}, {})[0], {315})
            full = Translator(source((288, 289, 290, 291, 297), HAT, 0, 0), system)
            self.assertEqual(full.frame({291}, {})[0], {308})

    def test_n64_four_button_pad_reserves_start_and_z(self):
        pad = Translator(source((288, 289, 290, 291), HAT, 0, 0), 'n64')
        keys, axes = pad.frame({288, 289, 290, 291}, {})
        self.assertEqual(keys, {304, 307, 315})
        self.assertEqual(axes[2], 255)
        self.assertEqual(pad.frame(set(), {}), RELEASED)

    def test_pressure_sensitive_shoulders_and_triggers(self):
        pad = Translator(source((304, 305), dict.fromkeys(range(18, 22), (0, 255))), 'gc')
        pressed, axes = pad.frame(set(), {18: 127, 19: 128, 20: 200, 21: 99})
        self.assertEqual(pressed, {310})
        self.assertEqual((axes[2], axes[5]), (99, 200))
        self.assertEqual(pad.frame(set(), {18: 255})[0], {311})

    def test_wii_remote_horizontal_and_n64_trigger(self):
        for pid in (0x0306, 0x0330):
            entry = source((103, 105, 106, 108, 257, 258, 304, 305, 316, 407, 412),
                           STANDARD, 0x057e, pid)
            pad = Translator(entry, 'n64')
            self.assertFalse(pad.axes)  # Ignore auxiliary axes.
            for code, xy in ((103, (-1, 0)), (105, (0, 1)), (106, (0, -1)), (108, (1, 0))):
                _, axes = pad.frame({code}, {0: 32767, 16: 1})
                self.assertEqual((axes[16], axes[17]), xy)
                self.assertEqual((axes[0], axes[1]), tuple(v * 32767 for v in xy))
            self.assertEqual(pad.frame({258, 407, 316}, {})[0], {304, 315})
            self.assertEqual(pad.frame({257}, {})[0], {307})
            self.assertEqual(pad.frame({305}, {})[1][2], 255)
            self.assertEqual(Translator(entry, 'snes').frame({258, 412}, {})[0], {305, 314})

    def test_releases_bounds_and_isolated_frames(self):
        pad = Translator(source(ranges={**STANDARD, 7: (1, 1)}), 'n64')
        self.assertNotIn(7, pad.axes)
        frame = pad.frame({304, 777, 172, 102}, {0: 99999, 1: -99999, 2: 900, 5: -4})
        self.assertEqual(frame[0], {304})
        self.assertEqual([frame[1][k] for k in (0, 1, 2, 5)], [32767, -32767, 255, 0])
        self.assertEqual(pad.frame(set(), {}), RELEASED)
        self.assertEqual(frame[0], {304})
        with self.assertRaises(ValueError):
            Translator(source((30, 44), {}), 'nes')


if __name__ == '__main__':
    unittest.main()
