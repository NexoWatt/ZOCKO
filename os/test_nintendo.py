"""Simulate hid-nintendo, hid-wiimote and uinput. No devices or X server needed."""
import os
from pathlib import Path
import struct
import sys
import unittest
from unittest.mock import Mock, call, patch

sys.path.insert(0, str(Path(__file__).parent / "bin"))
sys.path.insert(0, str(Path(__file__).parent / "menu"))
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
            if request - n.EVIOCGABS in (n.HX, n.HY):
                return struct.pack("6i", 0, -1, 1, 0, 0, 0)
            return struct.pack("6i", 0, -32767, 32767, 0, 1000, 0)
        if request == n.EVIOCGRAB:
            return 0
        raise AssertionError(request)

    return ioctl


def source(product):
    with patch.object(n.fcntl, "ioctl", side_effect=device(product)):
        return n.Source(8, n.SIDES[product])


class ProfileTests(unittest.TestCase):
    def test_only_hid_nintendo_is_translated(self):
        for driver in ("nintendo", "hid-generic"):
            with patch.object(Path, "resolve", return_value=Path("/sys/bus/hid/drivers") / driver):
                self.assertEqual(n.pro_driver(Path("/input")), driver == "nintendo")

    def test_pro_dpad_independent_of_stick_at_connection(self):
        pad = source(0x2009)
        pad.axes.update({n.HX: 1, n.RY: 21000})
        pad.reorient()
        self.assertEqual(n.pro_frame(pad)[1][n.HX], 0)
        pad.event(0, 0, n.EV_ABS, n.HX, 0)
        pad.event(0, 0, n.EV_ABS, n.HX, -1)
        _, axes = n.pro_frame(pad)
        self.assertEqual((axes[n.HX], axes[n.RY]), (-1, 0))

    def test_pro_overrun_preserves_movement_and_releases_without_shortcuts(self):
        pro = source(0x2009)
        for event in [(1,n.EAST,1), (1,n.R,1), (3,n.X,23000), (3,n.HX,1), (0,0,0)]:
            pro.event(0, 0, *event)
        def held(fd, request, buf):
            if request == pad.EVIOCGKEY:
                # R released, Home appeared during the gap.
                return bitmap({n.EAST, n.HOME}, 96)
            data = device(0x2009)(fd, request, buf)
            axis = request - n.EVIOCGABS
            return struct.pack("i", {n.X: 25000, n.HX: 1}.get(axis, 0)) + data[4:]
        pro.event(0, 0, pad.EV_SYN, pad.SYN_DROPPED, 0)
        pro.event(0, 0, pad.EV_KEY, n.EAST, 0)  # stale
        with patch.object(n.fcntl, "ioctl", side_effect=held):
            self.assertTrue(pro.event(0, 0, pad.EV_SYN, pad.SYN_REPORT, 0))
        keys, axes = n.pro_frame(pro)
        self.assertEqual((keys, axes[n.X], axes[n.HX]), ({n.SOUTH}, 25000, 1))
        pro.event(0, 0, n.EV_ABS, n.X, 30000)
        pro.event(0, 0, pad.EV_KEY, n.EAST, 0)
        pro.event(0, 0, pad.EV_SYN, pad.SYN_REPORT, 0)
        self.assertEqual(n.pro_frame(pro)[1][n.X], 30000)
        self.assertFalse(n.pro_frame(pro)[0])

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

    def test_wii_chord_only_in_console_and_no_x_keys_left_down(self):
        x, xt = Mock(), Mock()
        x.XOpenDisplay.return_value = 55
        x.XStringToKeysym.side_effect = {b'F8': 74, b'1': 10, b'8': 17}.__getitem__
        x.XKeysymToKeycode.side_effect = lambda display, symbol: symbol.value
        x.XkbGetState.return_value = 0
        x.XQueryKeymap.return_value = 1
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
            self.assertTrue(n.wii_keys({103, 258}))
            self.assertFalse(n.wii_keys({103}))
            self.assertEqual([c.args[1:3] for c in xt.XTestFakeKeyEvent.call_args_list],
                             [(74, 1), (10, 1), (10, 0), (17, 1), (17, 0), (74, 0)])
            self.assertEqual(x.XUngrabServer.call_count, 2)

    def test_wii_held_directions_aliases_release_and_overrun(self):
        remote = source(0x0306)
        remote.menu = True
        with patch.object(n, "wii_keys", return_value=True) as send:
            for key, value in [(103, 1), (103, 2), (103, 1), (258, 1), (304, 1), (258, 0),
                               (304, 0), (316, 1), (316, 0), (407, 1), (412, 1)]:
                remote.event(0, 0, 1, key, value)
            self.assertEqual([c.args[0] for c in send.call_args_list],
                             [{103}, {103, 258}, {103, 258, 304}, {103, 304},
                              {103}, {103, 407}, {103, 407, 412}])
            remote.event(0, 0, pad.EV_SYN, pad.SYN_DROPPED, 0)
            send.assert_called_with(set())
            remote.event(0, 0, 1, 103, 0)
            self.assertEqual(send.call_count, 8)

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
            self.assertEqual([e[2:] for e in pad.EVENT.iter_unpack(write.call_args.args[1])],
                             [(1, n.SOUTH, 0), (3, n.HX, 0), (0, 0, 0)])
            pro = n.Virtual(19)
            calls.assert_any_call(82, 0x4008556c, b"zocko-pro/input19\0")
            setup = next(c.args[2] for c in reversed(calls.call_args_list) if c.args[1] == 0x405c5503)
            self.assertEqual(struct.unpack("HHHH80sI", setup)[4].rstrip(b"\0"), b"ZOCKO Pro Controller 19")
            pro.close()


class AttachTests(unittest.TestCase):
    def test_two_pro_outputs_are_independent_across_replug_and_write_failure(self):
        a, b = "/dev/input/event4", "/dev/input/event6"
        nodes, pipes = {}, {}

        def plug(path):
            pipes[path] = os.pipe()
            for fd in pipes[path]:
                self.addCleanup(os.close, fd)
            nodes[path] = pad.identity(os.fstat(pipes[path][0]))

        def report(path, keys, axes):
            events = [(pad.EV_KEY, key, 1) for key in keys]
            events.extend((pad.EV_ABS, code, value) for code, value in axes.items())
            events.append((pad.EV_SYN, pad.SYN_REPORT, 0))
            os.write(pipes[path][1], b"".join(pad.EVENT.pack(0, 0, *e) for e in events))
            mapper.read(path)

        plug(a)
        plug(b)
        rows = [dict(path=a, master=True), dict(path=b, master=False)]
        mapper = n.Mapper(Mock())
        self.addCleanup(mapper.close)
        first, second, replacement = Mock(), Mock(), Mock()
        with patch.object(pad, "devices", lambda: nodes.items()), \
                patch.object(pad, "player_table", return_value=rows), \
                patch.object(mapper, "probe", return_value=0x2009), \
                patch.object(n.fcntl, "ioctl", side_effect=device(0x2009)) as io, \
                patch.object(os, "open", side_effect=lambda path, _: os.dup(pipes[path][0])), \
                patch.object(n, "input_number", side_effect=[9, 10, 11]), \
                patch.object(n, "Virtual", side_effect=[first, second, replacement]) as create:
            mapper.scan()
            for path in (a, b):
                io.assert_any_call(mapper.pads[path][1].fd, n.EVIOCGRAB, 1)
            rows[1].update(source=b, path="/dev/input/event20")
            mapper.scan()  # The proxy path is not a new physical controller.
            report(a, [n.EAST, n.ZL, n.HOME, n.LS], {n.X: -21000, n.RY: 12345, n.HY: -1})
            first.send.assert_called_once_with(({n.SOUTH, n.HOME, n.LS},
                {0: -21000, 1: 0, 2: 255, 3: 0, 4: 12345, 5: 0, 16: 0, 17: -1}))
            second.send.assert_not_called()
            report(b, [n.SOUTH, n.ZR, n.PLUS], {n.Y: 9000, n.RX: -18000, n.HX: 1})
            second.send.assert_called_once_with(({n.EAST, n.PLUS},
                {0: 0, 1: 9000, 2: 0, 3: -18000, 4: 0, 5: 255, 16: 1, 17: 0}))
            plug(a)
            mapper.scan()
            first.close.assert_called_once_with()
            self.assertEqual(create.call_args_list, [call(9), call(10), call(11)])
            report(a, [], {})
            replacement.send.assert_called_once_with(n.frame({}))
            second.send.side_effect = OSError("disconnected")
            report(b, [], {})
            second.close.assert_called_once_with()
            self.assertEqual(list(mapper.pads), [a])
            report(a, [n.HOME], {})
            self.assertEqual(replacement.send.call_args.args[0][0], {n.HOME})
            replacement.close.assert_not_called()

    def test_pro_output_closed_if_exclusive_input_fails(self):
        def busy(fd, request, buf):
            if request == n.EVIOCGRAB:
                raise OSError("busy")
            return device(0x2009)(fd, request, buf)

        with patch.object(n.fcntl, "ioctl", side_effect=busy), \
                patch.object(n, "input_number", return_value=7), patch.object(n, "Virtual") as factory:
            with self.assertRaisesRegex(OSError, "busy"):
                n.Mapper(Mock()).attach(8, 0x2009)
            factory.return_value.close.assert_called_once_with()

    def test_only_wii_needs_slot_scans_including_hotplug_and_reused_paths(self):
        path, other = "/dev/input/event1", "/dev/input/event2"
        nodes = {other: (1, 2, 3)}
        readers = {}
        product = 0x2006

        def plug():
            reader, writer = os.pipe()
            self.addCleanup(os.close, reader)
            self.addCleanup(os.close, writer)
            readers[path] = reader
            nodes[path] = pad.identity(os.fstat(reader))

        mapper = n.Mapper(Mock())
        self.addCleanup(mapper.close)
        players = [{"path": path, "master": True, "slot": 1}]
        with patch.object(pad, "devices", lambda: nodes.items()), \
                patch.object(pad, "player_table", return_value=players) as seats, \
                patch.object(mapper, "probe", side_effect=lambda p: product if p == path else None), \
                patch.object(n.fcntl, "ioctl", side_effect=lambda *args: device(product)(*args)), \
                patch.object(os, "open", side_effect=lambda p, _: os.dup(readers[p])), \
                patch.object(n, "Virtual"), patch("wiiled.set_player", return_value=True) as led:
            mapper.scan()  # A non-Nintendo controller only.
            plug()
            mapper.scan()
            mapper.scan()
            seats.assert_not_called()
            self.assertIn("L", mapper.sources)
            product = 0x0306
            plug()  # Wii replaces the Joy-Con under the same event number.
            mapper.scan()
            seats.assert_called_once_with()
            self.assertTrue(mapper.pads[path][1].menu)
            led.assert_called_once_with(path, 1)
            players[0].update(master=False, slot=2)
            mapper.scan()
            self.assertEqual(seats.call_count, 2)
            self.assertFalse(mapper.pads[path][1].menu)
            led.assert_called_with(path, 2)
            del nodes[path]
            mapper.scan()
            self.assertEqual(seats.call_count, 2)
            self.assertFalse(mapper.pads)
            self.assertFalse(mapper.players)
            self.assertFalse(mapper.lights)

    def test_wii_menu_only_for_master_and_lights_follow_slots_and_reconnect(self):
        a, b = "/dev/input/event1", "/dev/input/event2"
        fds, nodes = {}, {}

        def plug(path):
            reader, writer = os.pipe()
            self.addCleanup(os.close, reader)
            self.addCleanup(os.close, writer)
            fds[path] = reader
            nodes[path] = pad.identity(os.fstat(reader))

        plug(a)
        plug(b)
        players = [{"path": a, "master": True, "slot": 1}, {"path": b, "master": False, "slot": 2}]
        mapper = n.Mapper(Mock())
        self.addCleanup(mapper.close)

        def tap(path):
            remote = mapper.pads[path][1]
            for value in (1, 0):
                remote.event(0, 0, pad.EV_KEY, n.SOUTH, value)

        with patch.object(pad, "devices", lambda: nodes.items()), \
                patch.object(pad, "player_table", return_value=players), \
                patch.object(mapper, "probe", return_value=0x0306), \
                patch.object(n.fcntl, "ioctl", side_effect=device(0x0306)), \
                patch.object(os, "open", side_effect=lambda path, _: os.dup(fds[path])), \
                patch.object(n, "wii_keys", return_value=True) as key, patch("wiiled.set_player", return_value=True) as led:
            mapper.scan()
            mapper.scan()
            self.assertEqual(led.call_args_list, [call(a, 1), call(b, 2)])
            tap(b)
            key.assert_not_called()
            tap(a)
            self.assertEqual(key.call_args_list, [call({n.SOUTH}), call(set())])
            mapper.pads[a][1].event(0, 0, pad.EV_KEY, 103, 1)
            key.reset_mock()
            del nodes[a]
            players.pop(0)
            players[0]["master"] = True
            mapper.scan()
            key.assert_called_once_with(set())  # Release on disconnect.
            key.reset_mock()
            tap(b)
            self.assertEqual(key.call_count, 2)
            self.assertEqual(led.call_count, 2)  # Promotion alone keeps the same slot number.
            players[0]["slot"] = 1
            mapper.scan()
            led.assert_called_with(b, 1)
            plug(b)
            led.reset_mock()
            led.side_effect = [OSError(), False, False]
            for _ in range(6):
                mapper.scan()
            self.assertEqual(led.call_args_list, [call(b, 1)] * 3)
            tap(b)
            self.assertEqual(key.call_count, 4)
            mapper.pads[b][1].event(0, 0, pad.EV_KEY, 258, 1)
            key.reset_mock()
            players[0].update(master=False, slot=0)
            mapper.scan()
            tap(b)
            key.assert_called_once_with(set())  # Release on demotion.

    def test_secondary_joy_con_still_publishes_to_the_game(self):
        mapper = n.Mapper(Mock())
        mapper.master = "/dev/input/event1"
        mapper.output = Mock()
        joy = source(0x2006)
        mapper.sources = {"L": joy}
        path = "/dev/input/event5"
        mapper.pads[path] = (None, joy)
        data = pad.EVENT.pack(0, 0, pad.EV_KEY, n.DOWN, 1) + pad.EVENT.pack(0, 0, pad.EV_SYN, pad.SYN_REPORT, 0)
        with patch.object(os, "read", return_value=data):
            mapper.read(path)
        mapper.output.send.assert_called_once_with(n.frame(mapper.sources))
        self.assertIn(n.SOUTH, mapper.output.send.call_args.args[0][0])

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
