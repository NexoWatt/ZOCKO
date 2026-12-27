"""Simulate hid-nintendo, hid-wiimote and uinput. No devices or X server needed."""
from pathlib import Path
import struct
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).parent / "bin"))
import nintendo as n
import pad


def bitmap(keys, length):
    return sum(1 << key for key in keys).to_bytes(length, "little")


def device(product, *, vendor=0x057e, keys=None, axes=None):
    kind = n.SIDES[product]

    def ioctl(fd, request, buf):
        if request == n.EVIOCGID:
            return struct.pack("4H", 5, vendor, product, 1)
        if request == pad.EVIOCGBIT_KEY:
            return bitmap(n.REQUIRED[kind] if keys is None else keys, 96)
        if request == n.EVIOCGBIT_ABS:
            return bitmap(n.STICKS[kind] if axes is None else axes, 8)
        if request == pad.EVIOCGKEY:
            return bytes(96)
        if request - n.EVIOCGABS in n.STICKS[kind]:
            return struct.pack("6i", 0, -32767, 32767, 0, 1000, 0)
        if request == n.EVIOCGRAB:
            return 0
        raise AssertionError(request)

    return ioctl


def source(product):
    with patch.object(n.fcntl, "ioctl", side_effect=device(product)):
        return n.Source(8, n.SIDES[product])


class ProfileTests(unittest.TestCase):
    def test_strict_filter_rejects_virtual_imu_keyboard_mouse_and_extensions(self):
        for product in n.SIDES:
            with patch.object(n.fcntl, "ioctl", side_effect=device(product)):
                self.assertTrue(n.matches(1, product))
        for product, options in [
            (0x2006, dict(vendor=0x045e)), (0x2006, dict(keys=set())),
            (0x2007, dict(axes=[])), (0x2007, dict(keys=n.REQUIRED["R"] | {30})),
            (0x0306, dict(keys=n.REQUIRED["Wii"] | {272})),
            (0x0330, dict(keys={n.HOME, n.SOUTH, n.EAST})),
        ]:
            with patch.object(n.fcntl, "ioctl", side_effect=device(product, **options)):
                self.assertFalse(n.matches(1, product))

    def test_pair_buttons_sticks_hats_and_triggers(self):
        left, right = source(0x2006), source(0x2007)
        left.down = {n.MINUS, n.L, n.ZL, n.UP, n.RIGHT, n.LS}
        right.down = {n.PLUS, n.R, n.ZR, n.EAST, n.RS, n.HOME}
        left.axes = {n.X: -14000, n.Y: 23000}
        right.axes = {n.RX: 12000, n.RY: -28000}
        keys, axes = n.frame({"L": left, "R": right})
        self.assertEqual(keys, {n.L, n.R, n.MINUS, n.PLUS, n.LS, n.RS, n.HOME, n.SOUTH})
        self.assertEqual(axes, {0: -14000, 1: 23000, 2: 255, 3: 12000, 4: -28000, 5: 255, 16: 1, 17: -1})
        left.down.add(n.LEFT)
        right.down = {n.SOUTH}
        keys, axes = n.frame({"L": left, "R": right})
        self.assertEqual(axes[n.HX], 0)
        self.assertIn(n.EAST, keys)
        self.assertNotIn(n.SOUTH, keys)
        self.assertEqual(axes[n.RT], 0)

    def test_sideways_with_rail_on_top(self):
        left = source(0x2006)
        left.down = {n.R, n.ZR, n.DOWN, n.CAPTURE, n.MINUS}
        left.axes = {n.X: 27000, n.Y: -28000}
        keys, axes = n.frame({"L": left})
        self.assertEqual(keys, {n.L, n.R, n.SOUTH, n.PLUS, n.MINUS})
        self.assertEqual([axes[a] for a in (n.X, n.Y, n.HX, n.HY)], [-28000, -27000, -1, -1])
        right = source(0x2007)
        right.down = {n.L, n.ZL, n.EAST, n.PLUS, n.R}
        right.axes = {n.RX: 27000, n.RY: -28000}
        keys, axes = n.frame({"R": right})
        self.assertEqual(keys, {n.L, n.R, n.EAST, n.PLUS, n.MINUS})
        self.assertEqual([axes[a] for a in (n.X, n.Y, n.HX, n.HY)], [28000, 27000, 1, 1])

    def test_reorient_resets_pressed_keys_until_release_and_stick_until_centered(self):
        joy = source(0x2006)
        joy.event(0, 0, 1, n.DOWN, 1)
        joy.event(0, 0, 3, n.X, 23000)
        joy.reorient()
        self.assertEqual(n.frame({"L": joy}), n.frame({}))
        joy.event(0, 0, 1, n.DOWN, 0)
        joy.event(0, 0, 1, n.DOWN, 1)
        joy.event(0, 0, 3, n.X, 400)
        joy.event(0, 0, 0, 0, 0)
        joy.event(0, 0, 3, n.X, -35000)
        keys, axes = n.frame({"L": joy})
        self.assertEqual(keys, {n.SOUTH})
        self.assertEqual(axes[n.Y], 32767)
        joy.event(0, 0, 0, pad.SYN_DROPPED, 0)
        joy.event(0, 0, 1, n.LEFT, 1)
        with patch.object(n.fcntl, "ioctl", side_effect=device(0x2006)):
            self.assertTrue(joy.event(0, 0, 0, 0, 0))
        self.assertEqual(n.frame({"L": joy}), n.frame({}))

    def test_wii_only_once_and_only_in_console(self):
        wiimote = source(0x0306)
        x, xt = Mock(), Mock()
        x.XOpenDisplay.return_value = 55
        x.XStringToKeysym.return_value = 13
        x.XKeysymToKeycode.return_value = 36
        classes = [n.c.create_string_buffer(name) for name in (b"ZockoConsole", b"DolphinEmu")]
        def focused(display, window, revert):
            window._obj.value = 701
        def hints(display, window, hint):
            hint[1] = n.c.addressof(classes[hints.index])
            hints.index += 1
            return 1
        hints.index = 0
        x.XGetInputFocus.side_effect = focused
        x.XGetClassHint.side_effect = hints
        with patch.object(n.c, "CDLL", side_effect=[x, xt, x, xt]):
            for key, value in [(304, 1), (304, 2), (304, 1), (258, 1), (304, 0),
                               (258, 0), (316, 1), (316, 0), (105, 1)]:
                wiimote.event(0, 0, 1, key, value)
            self.assertEqual([call.args[2] for call in xt.XTestFakeKeyEvent.call_args_list], [1, 0])
            self.assertEqual(x.XUngrabServer.call_count, 2)

    def test_uinput_axis_setup_and_delta_reports(self):
        def ioctl(fd, request, *args):
            if request == 0x8040552c:
                return b"input45\0"
            return 0

        with patch.object(n.os, "open", return_value=82), patch.object(n.os, "close") as close, \
             patch.object(n.fcntl, "ioctl", side_effect=ioctl) as calls, \
             patch.object(n.Path, "glob", return_value=[Path("event15")]), \
             patch.object(n.os, "access", return_value=True), \
             patch.object(n.os, "write", side_effect=lambda fd, data: len(data)) as write:
            output = n.Virtual()
            axes = [c.args[2] for c in calls.call_args_list if c.args[1] == 0x401c5504]
            self.assertEqual(len(axes), 8)
            self.assertTrue(all(len(item) == 28 for item in axes))
            state = n.frame({})
            state[0].add(n.SOUTH)
            state[1][n.HX] = 1
            output.send(state)
            output.send(state)
            write.assert_called_once()
            self.assertEqual([e[2:] for e in pad.EVENT.iter_unpack(write.call_args.args[1])],
                             [(1, n.SOUTH, 1), (3, n.HX, 1), (0, 0, 0)])
            output.close()
            close.assert_called_once_with(82)


class AttachTests(unittest.TestCase):
    def test_missing_uinput_never_grabs(self):
        mapper = n.Mapper(Mock())
        with patch.object(n.fcntl, "ioctl", side_effect=device(0x2006)) as calls, \
             patch.object(n, "Virtual", side_effect=PermissionError()):
            with self.assertRaises(PermissionError):
                mapper.attach(7, 0x2006)
            self.assertNotIn(n.EVIOCGRAB, [c.args[1] for c in calls.call_args_list])

    def test_join_disconnect_and_failed_output_releases_only_joycons(self):
        mapper = n.Mapper(Mock())
        with patch.object(n.os, "close") as close, patch.object(n, "Virtual") as factory:
            for fd, product in [(7, 0x0306), (8, 0x2006), (9, 0x2007)]:
                with patch.object(n.fcntl, "ioctl", side_effect=device(product)) as calls:
                    mapper.pads[str(fd)] = (None, mapper.attach(fd, product))
                    mapper.refresh()
                    attempts = [c.args for c in calls.call_args_list if c.args[1] == n.EVIOCGRAB]
                    self.assertEqual(attempts, [] if fd == 7 else [(fd, n.EVIOCGRAB, 1)])
            factory.assert_called_once()
            self.assertEqual(set(mapper.sources), {"L", "R"})
            mapper.remove("9")
            self.assertEqual(set(mapper.sources), {"L"})
            mapper.output.send.side_effect = OSError("uinput unplugged")
            mapper.publish()
            self.assertEqual(list(mapper.pads), ["7"])
            self.assertIsNone(mapper.output)
            self.assertEqual([c.args[0] for c in close.call_args_list], [9, 8])
            factory.return_value.close.assert_called_once()


if __name__ == "__main__":
    unittest.main()
