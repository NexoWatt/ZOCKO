"""Feed evdev-shaped streams into the GTK poller. No display, root or devices."""
import itertools
import os
from pathlib import Path
import select
import stat
import struct
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).parent / "bin"))
sys.path.insert(0, str(Path(__file__).parent / "menu"))
import browser_pad as bp
import pad


def bitmap(keys, size):
    return sum(1 << key for key in keys).to_bytes(size, "little")


def event(key, value=1, stamp=0, kind=pad.EV_KEY):
    return pad.EVENT.pack(*divmod(stamp, 1_000_000), kind, key, value)


def axis(key, value):
    return event(key, value, kind=bp.EV_ABS)


def tap(key, duration=100000):
    return event(key) + event(key, 0, duration)


class DriverTests(unittest.TestCase):
    def test_only_exact_xpad_binding_on_open_character_device(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(bp, "_SYS", Path(tmp).resolve()):
            interface = bp._SYS / "devices/usb1/1-2:1.0"
            node = interface / "input/input3/event3"
            node.mkdir(parents=True)
            (node / "device").symlink_to(node.parent)
            (node.parent / "device").symlink_to(interface)
            link = bp._SYS / "dev/char/13:67"
            link.parent.mkdir(parents=True)
            link.symlink_to(node)
            driver = interface / "driver"
            info = Mock(st_mode=stat.S_IFCHR, st_rdev=os.makedev(13, 67))
            with patch.object(os, "fstat", return_value=info):
                self.assertFalse(bp._xpad_driver(42))
                for path in ("bus/hid/drivers/nintendo", "bus/hid/drivers/xpad", "bus/usb/drivers/xpad"):
                    binding = bp._SYS / path
                    binding.mkdir(parents=True)
                    driver.symlink_to(binding)
                    self.assertEqual(bp._xpad_driver(42), path == "bus/usb/drivers/xpad")
                    driver.unlink()
                driver.symlink_to(driver)
                self.assertFalse(bp._xpad_driver(42))


class PollTests(unittest.TestCase):
    def setUp(self):
        self.now = 12
        self.devices = {}
        self.readers = {}
        self.masks = []
        self.mask_supported = True
        self.buttons = {304, 305, 307, 308, 310, 311, 314, 315, 316, 317, 318}
        self.down = set()
        self.axes = {bp.X: (127, 0, 255), bp.Y: (128, 0, 255),
                     bp.RX: (0, -32767, 32767), bp.RY: (0, -32767, 32767),
                     bp.HX: (0, -1, 1), bp.HY: (0, -1, 1)}
        self.stub(pad, "devices", lambda: self.devices.items())
        self.preferred = "/dev/input/event3"
        self.stub(pad, "player_table", self.players)
        self.stub(pad, "candidate", lambda path: True)
        self.stub(os, "open", self.open)
        self.stub(bp.time, "clock_gettime", lambda _: self.now)
        self.stub(bp.fcntl, "ioctl", self.ioctl)
        self.pads = bp.BrowserPads()
        self.addCleanup(self.pads.close)

    def players(self):
        master = self.preferred if self.preferred in self.devices else next(iter(self.devices), None)
        return [{"path": p, "master": p == master} for p in self.devices]

    def stub(self, obj, name, value):
        mock = patch.object(obj, name, value)
        mock.start()
        self.addCleanup(mock.stop)

    def open(self, path, mode):
        self.assertEqual(mode, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
        return os.dup(self.readers[path])

    def ioctl(self, fd, request, buf):
        if request == pad.EVIOCSMASK:
            self.assertEqual(buf, struct.pack("IIQ", bp.EV_ABS, 0, 0))
            self.masks.append(fd)
            if not self.mask_supported:
                raise OSError("unsupported")
            return buf
        if request == bp.EVIOCGID:
            return struct.pack('4H',getattr(self,'bus',3),getattr(self,'vendor',0x054c),0,1)
        if request == pad.EVIOCGBIT_KEY:
            return bitmap(self.buttons, 96)
        if request == pad.EVIOCGKEY:
            return bitmap(self.down, 96)
        if request == bp.EVIOCGBIT_ABS:
            return bitmap(self.axes, 8)
        code = request - bp.EVIOCGABS
        self.assertIn(code, self.axes)  # No grab or write ioctls.
        return struct.pack('6i', *self.axes[code], 0, 0, 0)

    def plug(self, path="/dev/input/event3"):
        reader, writer = os.pipe()
        self.addCleanup(os.close, reader)
        self.addCleanup(os.close, writer)
        self.readers[path] = reader
        os.set_blocking(reader, False)
        self.devices[path] = pad.identity(os.fstat(reader))
        self.now += 1
        self.assertEqual(self.pads.poll(), ())
        return writer

    def send(self, writer, *events):
        os.write(writer, b''.join(events))
        return self.pads.poll()

    def watch(self, poll, requests=None):
        self.glib = Mock()
        self.glib.IOCondition = type("IO", (), dict(IN=1, ERR=8, HUP=16, NVAL=32))
        self.sources = {}
        self.fds = {}
        sequence = itertools.count(1)

        def watch_fd(fd, priority, flags, callback):
            source = next(sequence)
            self.fds[fd] = source
            self.sources[source] = lambda: callback(fd, 1)
            return source

        def timer(period, callback):
            source = next(sequence)
            self.sources[source] = callback
            return source

        self.glib.io_add_watch.side_effect = watch_fd
        self.glib.timeout_add.side_effect = timer
        self.glib.source_remove.side_effect = self.sources.pop
        self.stub(bp.time, "monotonic", lambda: self.now)
        watch = bp.InputWatch(self.glib, self.pads, requests, poll)
        self.addCleanup(watch.close)
        return watch

    def test_idle_wake_on_epoll_and_request_pipe_and_stop_on_blur(self):
        q, push = os.pipe2(os.O_NONBLOCK)
        self.addCleanup(os.close, q)
        self.addCleanup(os.close, push)
        actions = []

        def poll():
            actions.extend(self.pads.poll())
            if select.select([q], [], [], 0)[0]:
                actions.append(os.read(q, 1))
            return True

        watch = self.watch(poll, q)
        self.pads.set_game(True)
        watch.update(True)
        self.glib.timeout_add.assert_called_once_with(500, watch._tick)
        ep = self.pads.selector.fileno()
        self.assertEqual(set(self.fds), {ep, q})
        # A device added after watch setup wakes the existing epoll fd.
        w = self.plug()
        watch.update(True)
        self.assertEqual(len(self.sources), 3)
        self.assertFalse(select.select([ep, q], [], [], 0)[0])
        os.write(w, event(314) + tap(315, 1_300_000) + event(314, 0))
        self.assertEqual(select.select([ep, q], [], [], 0)[0], [ep])
        self.sources[self.fds[ep]]()
        self.assertEqual(actions, ["hold-pair"])
        self.now += .100
        os.write(push, b'k')
        self.assertEqual(select.select([ep, q], [], [], 0)[0], [q])
        self.sources[self.fds[q]]()
        self.assertEqual(actions, ["hold-pair", b'k'])
        self.assertFalse(select.select([ep, q], [], [], 0)[0])
        self.pads.set_game(False)
        watch.update(True)
        self.glib.timeout_add.assert_called_with(30, watch._tick)
        self.assertEqual(len(self.sources), 1)
        watch.update(False)
        watch.update(False)
        self.assertFalse(self.sources)
        self.assertEqual(self.send(w, tap(304)), ('ok',))

    def test_idle_backoff_undrained_request_and_retry(self):
        q, push = os.pipe2(os.O_NONBLOCK)
        self.addCleanup(os.close, q)
        self.addCleanup(os.close, push)
        poll = Mock(return_value=True)
        watch = self.watch(poll, q)
        self.pads.set_game(True)
        watch.update(True)
        os.write(push, b'k')  # New popup. Previous target must not consume this.
        self.assertTrue(self.sources[self.fds[q]]())
        self.assertFalse(self.sources[self.fds[q]]())
        poll.assert_called_once_with()
        self.assertEqual(len(self.sources), 1)
        self.assertEqual(os.read(q, 1), b'k')
        self.now += .18
        watch.update(True)
        self.glib.timeout_add.assert_called_with(30, watch._tick)
        self.now += .4
        watch.update(True)
        self.assertEqual(len(self.sources), 3)
        poll.return_value = False
        self.assertFalse(self.sources[self.fds[q]]())
        self.assertFalse(self.sources)

    def test_idle_watch_fallback_after_partial_setup(self):
        watch = self.watch(Mock(return_value=True), 42)
        self.pads.set_game(True)
        self.glib.io_add_watch.side_effect = [10, OSError()]
        self.sources[10] = None
        watch.update(True)
        self.assertNotIn(10, self.sources)
        self.assertEqual(len(self.sources), 1)
        self.glib.timeout_add.assert_called_once_with(30, watch._tick)
        watch.update(False)
        self.assertFalse(self.sources)

    def test_unsupported_axis_mask_keeps_timer(self):
        self.mask_supported = False
        self.pads.set_game(True)
        self.plug()
        watch = self.watch(Mock(return_value=True))
        watch.update(True)
        self.glib.io_add_watch.assert_not_called()
        self.glib.timeout_add.assert_called_once_with(30, watch._tick)

    def test_only_mask_game_reader_and_resync_on_return_to_web(self):
        self.pads.set_pointer(True)
        self.plug()
        self.assertEqual(self.masks, [])
        self.pads.set_game(True)
        self.pads.set_game(True)
        self.assertEqual(self.masks, [self.pads.pads[self.preferred][1].fd])
        w = self.plug()  # Hotplug while playing.
        original = self.pads.pads[self.preferred][1]
        self.assertEqual(len(self.masks), 2)
        self.assertEqual(self.masks[-1], original.fd)
        self.assertEqual(self.send(w, event(314), tap(315, 1_200_000), event(314, 0)), ('hold-pair',))
        # A held stick changed position without reaching this masked reader.
        self.axes[bp.X] = (255, 0, 255)
        self.down.add(304)
        self.pads.set_game(False)
        self.assertIsNot(self.pads.pads[self.preferred][1], original)
        self.assertEqual(len(self.masks), 2)
        self.assertEqual(self.send(w, event(304, 0), axis(bp.X, 248)), ())
        self.assertEqual(self.pads.motion(), bp.IDLE)
        self.assertEqual(self.send(w, axis(bp.X, 128), axis(bp.X, 0), tap(304)), ('ok',))
        self.assertLess(self.pads.motion()[0], 0)

    def test_ps_and_xbox_mode_chord_times_overlap_and_fires_only_on_first_release(self):
        self.pads.set_pointer(True)
        self.pads.set_virtual_pointer(True)
        for self.vendor in (0x054c, 0x045e):
            for game in (True, False):
                self.pads.set_game(game)
                w = self.plug()
                for a, b in ((314, 315), (315, 314)):
                    for first, last in ((a, b), (b, a)):
                        for held in (1_199_999, 1_200_000, 2_500_000):
                            self.assertEqual(self.send(w, event(a), event(b, stamp=900_000)), ())
                            self.pads.set_game(game)  # Repainting must not reset the chord.
                            self.assertEqual(self.send(w, event(b, 2, 1_500_000)), ())
                            expected = ("hold-pair",) if held >= 1_200_000 else ()
                            self.assertEqual(self.send(w, event(first, 0, 900_000 + held)), expected)
                            self.assertEqual(self.send(w, event(last, 0, 4_000_000)), ())

    def test_direct_keyboard_needs_select_and_top_on_one_master(self):
        for self.vendor, top in ((0x054c, 307), (0x045e, 308)):
            for game in (False, True):
                self.pads.set_game(game)
                w = self.plug()
                for a, b in ((314, top), (top, 314)):
                    for first, last in ((a, b), (b, a)):
                        for held in (799_999, 800_000, 1_500_000):
                            self.assertEqual(self.send(w, event(a), event(b, stamp=400_000)), ())
                            self.assertEqual(self.send(w, event(b, 2, 500_000)), ())
                            expected = ("hold-keyboard",) if held >= 800_000 else ()
                            self.assertEqual(self.send(w, event(first, 0, 400_000 + held)), expected)
                            self.assertEqual(self.send(w, event(last, 0, 3_000_000)), ())
                release = event(top, 0, 2_000_000) + event(314, 0, 2_000_000)
                self.assertEqual(self.send(w, event(314), event(top), tap(316), release), ())
                self.assertEqual(self.send(w, event(314), event(top), event(pad.SYN_DROPPED, kind=pad.EV_SYN),
                                           event(pad.SYN_REPORT, kind=pad.EV_SYN), release), ())
                other = 308 if top == 307 else 307
                self.assertEqual(self.send(w, event(314), tap(other, 2_000_000), event(314, 0)), ())
                self.assertEqual(self.send(w, event(314), event(top)), ())
                self.pads.set_game(not game)
                self.assertEqual(self.send(w, release), ())

    def test_game_lock_blocks_pointer_scroll_and_every_individual_button(self):
        # Without EVIOCSMASK, keep tracking live axes while ignoring actions.
        self.mask_supported = False
        self.buttons.update(bp.DPAD)
        w = self.plug()
        self.pads.set_pointer(True)
        self.assertEqual(self.send(w, axis(bp.X, 255), event(304)), ())
        self.assertGreater(self.pads.motion()[0], 0)
        self.pads.set_game(True)
        self.assertEqual(self.send(w, event(304, 0)), ())
        for pointer, virtual in itertools.product((False, True), repeat=2):
            self.pads.set_pointer(pointer)
            self.pads.set_virtual_pointer(virtual)
            for key in self.buttons:
                self.assertEqual(self.send(w, tap(key), tap(key, 3_000_000)), ())
            self.assertEqual(self.send(w, event(310), tap(307), event(310, 0),
                                       axis(bp.RY, 32767), axis(bp.HX, 1)), ())
            self.assertEqual(self.pads.motion(), bp.IDLE)
        self.assertEqual(self.send(w, event(314), event(315), tap(316), event(315, 0, 2_000_000),
                                   event(314, 0, 3_000_000)), ())
        self.assertEqual(self.send(w, event(304), event(bp.RIGHT)), ())
        self.pads.set_game(False)
        self.assertEqual(self.send(w, event(304, 0), event(bp.RIGHT, 0), axis(bp.X, 251),
                                   axis(bp.HX, 1), axis(bp.RY, 30000)), ())
        self.assertEqual(self.pads.motion(), bp.IDLE)
        self.assertEqual(self.send(w, axis(bp.X, 128), axis(bp.HX, 0), axis(bp.RY, 0),
                                   axis(bp.X, 0), tap(304)), ('ok',))
        self.assertLess(self.pads.motion()[0], 0)
        self.pads.set_game(True)
        self.assertEqual(self.pads.motion(), bp.IDLE)

    def test_game_chord_needs_fresh_presses_on_the_same_master(self):
        self.pads.set_game(True)
        a = self.plug()
        b = self.plug('/dev/input/event8')
        self.assertEqual(self.send(a, event(314)), ())
        self.assertEqual(self.send(b, tap(315, 2_000_000)), ())
        self.assertEqual(self.send(a, event(314, 0, 2_000_000)), ())
        self.assertEqual(self.send(a, event(315), event(314)), ())
        self.down.update((314, 315))
        release = event(314, 0, 2_000_000) + event(315, 0, 2_000_000)
        self.assertEqual(self.send(a, event(pad.SYN_DROPPED, kind=pad.EV_SYN),
                                   event(pad.SYN_REPORT, kind=pad.EV_SYN), release), ())
        self.assertEqual(self.send(a, event(314), event(315)), ())
        a = self.plug()  # Replacement device with both buttons already held.
        self.assertEqual(self.send(a, release), ())
        self.assertEqual(self.send(a, event(314)), ())
        self.pads.set_game(False)
        self.assertEqual(self.send(a, event(315), release), ())
        self.pads.set_game(True)
        self.assertEqual(self.send(a, event(314), event(315), release), ('hold-pair',))

    def test_game_fallback_only_for_pads_without_the_pair(self):
        self.pads.set_game(True)
        for keys, key in (({304, 305, 307, 308, 315}, 315), ({304, 305, 307, 308}, 307)):
            self.buttons = keys
            w = self.plug()
            self.assertEqual(self.send(w, tap(key, 799_999), tap(key, 800_000)), ("hold-pair",))
        for keys, select, start in ((bp.REQUIRED["Wii"] | {407, 412}, 412, 407),
                                    (set(range(288, 298)), 296, 297)):
            self.buttons = keys
            w = self.plug()
            self.assertEqual(self.send(w, tap(start, 2_000_000)), ())
            self.assertEqual(self.send(w, event(select), tap(start, 1_200_000), event(select, 0)), ("hold-pair",))

    def test_select_tap_and_other_keys(self):
        w = self.plug()
        self.assertEqual(self.send(w, event(314), event(314, 2)), ())
        self.assertEqual(self.send(w, event(314, 0, 650000), event(314, 0)), ('toggle',))
        self.assertEqual(self.send(w, tap(314, 650001), event(314, 1, 300), event(314, 0, 200)), ())
        self.assertEqual(self.send(w, event(314), tap(304), event(314, 0)), ())
        self.assertEqual(self.send(w, *(tap(k) for k in (304, 305, 308, 307, 310, 311, 315))),
                         ('ok', 'close', 'delete', 'shift', 'prev', 'next', 'enter'))
        self.assertEqual(self.pads.poll(), ())

    def test_shortcuts_suppress_individual_actions_in_all_orders(self):
        w = self.plug()
        for order in itertools.permutations(pad.CHORD):
            for key in order:
                self.assertEqual(self.send(w, event(key)), ())
            self.assertEqual(self.send(w, *(event(k, 0) for k in order)), ())
        for key in pad.GUIDE:
            self.assertEqual(self.send(w, tap(key), event(key), tap(314), tap(315), event(key, 0)), ())
        for a, b in ((310, 307), (307, 310)):
            self.assertEqual(self.send(w, event(a), event(b), event(b, 2), event(a, 0), event(b, 0)), ('toggle',))

    def test_sticks_hats_dpad_and_joycon_duplicates(self):
        w = self.plug()
        self.assertEqual(self.send(w, axis(bp.X, 185), axis(bp.X, 255), axis(bp.X, 227),
                                   axis(bp.HX, 1), tap(bp.RIGHT), axis(bp.X, 128), axis(bp.HX, 0)), ('right',))
        self.assertEqual(self.send(w, axis(bp.Y, 0), axis(bp.Y, 38), axis(bp.Y, 255)), ('up', 'down'))
        self.assertEqual(self.send(w, event(304), axis(bp.Y, 248), event(304, 0)), ('ok',))
        self.assertEqual(self.send(w, axis(bp.Y, 128), axis(bp.RY, 1024), axis(bp.RX, -26000)), ('left',))
        self.assertEqual(self.send(w, axis(bp.RX, 0), axis(bp.HY, 1), axis(bp.HY, 0)), ('down',))
        self.assertEqual(self.send(w, *(tap(k) for k in (544, 545, 546, 547))), ('up', 'down', 'left', 'right'))

    def test_held_on_connect_and_syn_dropped(self):
        self.down.update((314, 304))
        self.axes[bp.X] = 255, 0, 255
        w = self.plug()
        self.assertEqual(self.send(w, event(314, 0), event(304, 0), axis(bp.X, 217), axis(bp.X, 0)), ())
        self.assertEqual(self.send(w, axis(bp.X, 128), axis(bp.X, 0)), ('left',))
        self.assertEqual(self.send(w, event(314), event(pad.SYN_DROPPED, kind=pad.EV_SYN),
                                   tap(315), event(pad.SYN_REPORT, kind=pad.EV_SYN),
                                   event(314, 0), event(304, 0), axis(bp.X, 240)), ())
        self.assertEqual(self.send(w, tap(314)), ('toggle',))

    def test_only_keyboard_repeats_a_direction_and_never_catches_up(self):
        w = self.plug()
        self.assertEqual(self.send(w, axis(bp.HX, 1)), ("right",))
        self.now += .7
        self.assertEqual(self.pads.poll(), ())
        self.pads.set_keyboard(True)
        self.now += .7
        self.assertEqual(self.pads.poll(), ())  # Never inherit a held hat.
        self.assertEqual(self.send(w, axis(bp.HX, 0), axis(bp.HX, 1)), ("right",))
        for delay, expected in ((.42, ()), (.04, ("right",)), (.1, ()), (.05, ("right",)),
                                (.8, ("right",)), (0, ())):
            self.pads.set_keyboard(True)  # Repaint without resetting the repeat.
            self.now += delay
            self.assertEqual(self.pads.poll(), expected)
        self.pads.set_keyboard(False)
        self.now += .6
        self.assertEqual(self.pads.poll(), ())
        self.assertEqual(self.send(w, axis(bp.HX, 0), axis(bp.HX, -1)), ("left",))
        self.now += .6
        self.assertEqual(self.pads.poll(), ())

    def test_keyboard_digital_direction_allows_confirmation_and_stops_repeat(self):
        self.buttons.update(bp.DPAD)
        self.pads.set_keyboard(True)
        w = self.plug()
        self.assertEqual(self.send(w, event(bp.RIGHT), axis(bp.HX, 1)), ("right",))
        self.now += .5
        self.assertEqual(self.send(w, event(bp.SOUTH)), ())
        self.now += .5
        self.assertEqual(self.send(w, event(bp.SOUTH, 2)), ())
        self.assertEqual(self.send(w, event(bp.SOUTH, 0), tap(bp.SOUTH)), ("ok", "ok"))
        self.now += .5
        self.assertEqual(self.pads.poll(), ())
        self.assertEqual(self.send(w, tap(bp.WEST), tap(bp.NORTH)), ("delete", "shift"))
        self.assertEqual(self.send(w, tap(bp.PLUS), tap(bp.MINUS)), ())
        self.assertEqual(self.send(w, event(bp.RIGHT, 0), axis(bp.HX, 0)), ())
        self.assertEqual(self.send(w, axis(bp.HX, -1), event(bp.SOUTH), event(bp.LEFT),
                                   event(bp.SOUTH, 0)), ("left", "ok"))

    def test_keyboard_stick_diagonal_one_move_and_release_drift(self):
        self.pads.set_keyboard(True)
        w = self.plug()
        report = event(pad.SYN_REPORT, 0, kind=pad.EV_SYN)
        self.assertEqual(self.send(w, axis(bp.X, 210), axis(bp.Y, 0), report), ("up",))
        self.assertEqual(self.send(w, axis(bp.X, 247), axis(bp.Y, 51), report), ())
        self.assertEqual(self.send(w, axis(bp.Y, 128), report, axis(bp.X, 244)), ())
        self.assertEqual(self.send(w, axis(bp.X, 156), axis(bp.X, 0), report, tap(bp.SOUTH)), ("left", "ok"))
        self.assertEqual(self.send(w, axis(bp.X, 128), axis(bp.RY, 19000), axis(bp.RX, -30000),
                                   report, axis(bp.RY, 0), axis(bp.RX, 0)), ("left",))
        self.now += .7
        self.assertEqual(self.pads.poll(), ())

    def test_keyboard_dpad_takes_priority_over_drift_and_mirrored_stick(self):
        self.pads.set_pointer(True)
        self.pads.set_virtual_pointer(True)
        self.pads.set_keyboard(True)
        w = self.plug()
        self.assertEqual(self.send(w, axis(bp.X, 223)), ("right",))
        self.assertEqual(self.send(w, axis(bp.HY, 1), axis(bp.X, 242)), ("down",))
        self.assertEqual(self.pads.motion(), bp.IDLE)
        self.now += .5
        self.assertEqual(self.pads.poll(), ("down",))
        self.assertEqual(self.send(w, axis(bp.HY, 0), axis(bp.X, 255), tap(bp.SOUTH)), ("ok",))
        self.assertEqual(self.send(w, axis(bp.X, 128), axis(bp.X, 255), axis(bp.HX, 1)), ("right",))
        self.now += .5
        self.assertEqual(self.pads.poll(), ("right",))
        self.assertEqual(self.send(w, axis(bp.HX, 0), axis(bp.X, 128)), ())
        self.now += .5
        self.assertEqual(self.pads.poll(), ())

    def test_keyboard_sony_mirrored_triggers_only_once_and_only_on_release(self):
        self.buttons.update((bp.ZL, bp.ZR))
        self.axes.update({bp.LT: (0, 0, 255), bp.RT: (0, 0, 255)})
        w = self.plug()
        self.assertEqual(self.send(w, tap(bp.ZL), tap(bp.ZR)), ())
        self.pads.set_keyboard(True)
        for key, code, name in ((bp.ZL, bp.LT, "at"), (bp.ZR, bp.RT, "symbols")):
            self.assertEqual(self.send(w, event(key), axis(code, 255), event(key, 2)), ())
            self.now += .9
            self.assertEqual(self.pads.poll(), ())
            self.assertEqual(self.send(w, event(key, 0), axis(code, 0), event(key, 0)), (name,))
            self.assertEqual(self.send(w, event(bp.L), tap(key), event(bp.L, 0)), ())
        self.pads.set_game(True)
        self.assertEqual(self.send(w, tap(bp.ZL), tap(bp.ZR), axis(bp.HY, 1)), ())
        self.now += .9
        self.assertEqual(self.pads.poll(), ())

    def test_keyboard_xbox_usb_pro_proxy_and_bluetooth_pressure_thresholds(self):
        self.vendor = 0x045e
        self.pads.set_keyboard(True)
        self.axes.update({bp.LT: (0, 0, 255), bp.RT: (0, 0, 255)})
        for self.bus, left, right in ((3, bp.LT, bp.RT), (5, 10, 9)):
            if self.bus == 5:
                # ABS_Z/RZ can be the right stick. Prefer brake/gas.
                self.axes.pop(bp.RX)
                self.axes.pop(bp.RY)
                self.axes.update({10: (0, 0, 255), 9: (0, 0, 255)})
            w = self.plug()
            if self.bus == 5:
                self.assertEqual(self.send(w, axis(bp.LT, 255), axis(bp.LT, 0)), ())
            for code, name in ((left, "at"), (right, "symbols")):
                self.assertEqual(self.send(w, axis(code, 135), axis(code, 0), axis(code, 230)), ())
                self.now += .7
                self.assertEqual(self.send(w, axis(code, 145), axis(code, 235), axis(code, 65)), ())
                self.assertEqual(self.send(w, axis(code, 15), axis(code, 0)), (name,))
            self.assertEqual(self.send(w, axis(left, 255), axis(right, 255), axis(left, 0), axis(right, 0)), ())

    def test_keyboard_trigger_held_across_mode_switch_sync_or_game(self):
        self.vendor = 0x045e
        self.axes.update({bp.LT: (255, 0, 255), bp.RT: (0, 0, 255)})
        self.pads.set_keyboard(True)
        w = self.plug()
        self.assertEqual(self.send(w, axis(bp.LT, 236), axis(bp.LT, 0)), ())
        self.assertEqual(self.send(w, axis(bp.LT, 255)), ())
        self.pads.set_keyboard(False)
        self.pads.set_keyboard(True)
        self.assertEqual(self.send(w, axis(bp.LT, 248), axis(bp.LT, 0)), ())
        self.assertEqual(self.send(w, axis(bp.LT, 255), event(pad.SYN_DROPPED, kind=pad.EV_SYN),
                                   event(pad.SYN_REPORT, kind=pad.EV_SYN), axis(bp.LT, 0)), ())
        self.assertEqual(self.send(w, axis(bp.LT, 255), axis(bp.LT, 0)), ("at",))
        self.pads.set_game(True)
        self.assertEqual(self.send(w, axis(bp.LT, 255), axis(bp.LT, 0), axis(bp.RT, 255), axis(bp.RT, 0)), ())

    def test_keyboard_never_guesses_ambiguous_trigger_axes(self):
        self.pads.set_keyboard(True)
        self.axes.update({bp.LT: (0, 0, 255), bp.RT: (0, 0, 255)})
        self.vendor = 1
        with patch.object(bp, "_xpad_driver", return_value=False):
            w = self.plug()
            self.assertEqual(self.send(w, axis(bp.LT, 255), axis(bp.LT, 0)), ())
        self.vendor = 0x045e
        self.axes[bp.RT] = (0, -32768, 32767)
        w = self.plug()
        self.assertEqual(self.send(w, axis(bp.LT, 255), axis(bp.LT, 0)), ())
        self.axes.pop(bp.RX)
        self.axes.pop(bp.RY)
        self.axes[bp.RT] = (0, 0, 255)
        w = self.plug()
        self.assertEqual(self.send(w, axis(bp.RT, 255), axis(bp.RT, 0)), ())

    def test_refocus_after_game_discards_old_queue_and_held_inputs(self):
        path = "/dev/input/event3"
        w = self.plug(path)
        self.pads.set_pointer(True)
        self.assertEqual(self.send(w, axis(bp.X, 255), event(304)), ())
        old = self.pads.pads[path][1]
        # More stale clicks than a single read could discard. Reopening an
        # evdev node gives the same device identity but a fresh client queue.
        os.write(w, tap(305) * 70)
        reader, writer = os.pipe()
        self.addCleanup(os.close, reader)
        self.addCleanup(os.close, writer)
        self.readers[path] = reader
        node = os.fstat(old.fd)
        self.down.add(304)
        self.axes[bp.X] = 255, 0, 255
        with patch.object(os, "fstat", return_value=node):
            self.pads.refocus()
        self.assertIsNot(old, self.pads.pads[path][1])
        self.assertEqual(self.send(writer, event(304, 0), axis(bp.X, 245)), ())
        self.assertEqual(self.pads.motion(), bp.IDLE)
        self.assertEqual(self.send(writer, axis(bp.X, 128), axis(bp.X, 0), tap(304)), ("ok",))
        self.assertLess(self.pads.motion()[0], 0)

    def test_four_button_pads_do_not_require_a_guide_key(self):
        for keys in ({304,305,307,308}, set(range(288,298))):
            self.assertTrue(pad.gamepad(sum(1 << key for key in keys)))
            self.assertFalse(pad.gamepad(sum(1 << key for key in keys | {30})))
        self.buttons = set(range(288,298))
        w = self.plug()
        self.assertEqual(self.send(w, *(tap(k) for k in (288,289,290,291,292,293,296,297))),
                         ('ok','close','delete','shift','prev','next','toggle','enter'))

    def test_directinput_stick_clicks_switch_on_release_only_in_web_mode(self):
        self.buttons = set(range(288, 300))
        w = self.plug()
        for key in (298, 299):
            self.assertEqual(self.send(w, event(key), event(key, 2)), ())
            self.assertEqual(self.send(w, event(key, 0), event(key, 0)), ("mode",))
        self.assertEqual(self.send(w, tap(294), tap(295), tap(296), tap(297)), ("toggle", "enter"))
        self.pads.set_game(True)
        for key in (298, 299):
            self.assertEqual(self.send(w, tap(key), tap(key, 2_000_000)), ())
        self.assertEqual(self.send(w, event(296), tap(297, 1_200_000), event(296, 0)), ("hold-pair",))

    def test_explicit_stick_buttons_keep_legacy_spares_unbound(self):
        self.buttons = set(range(288, 300)) | {bp.LS, bp.RS}
        w = self.plug()
        self.assertEqual(self.send(w, tap(298), tap(299)), ())
        self.assertEqual(self.send(w, tap(bp.LS), tap(bp.RS)), ("mode", "mode"))

    def test_two_button_pad_with_xy_only(self):
        self.buttons = {288,289}
        self.axes = {bp.X:(128,0,255), bp.Y:(128,0,255)}
        writer = self.plug()
        self.assertEqual(self.send(writer, axis(bp.X,255), axis(bp.X,128), tap(288), tap(289)),
                         ('right','ok','close'))

    def test_two_button_pad_with_digital_directions(self):
        self.buttons = {304,305,544,545,546,547}
        self.axes.clear()
        writer = self.plug()
        self.assertEqual(self.send(writer, tap(546), tap(304), tap(305)), ('left','ok','close'))

    def test_touch_device_fails_fd_recheck(self):
        self.axes[53] = (0,0,1023)
        self.plug()
        self.assertFalse(self.pads.pads)

    def test_wii_remote(self):
        self.axes.clear()
        self.buttons = bp.REQUIRED['Wii'] | {407, 412}
        w = self.plug()
        self.assertEqual(self.send(w, *(tap(k) for k in (412, 103, 105, 106, 108, 304, 305, 257, 258, 407, 316))),
                         ('toggle', 'up', 'left', 'right', 'down', 'ok', 'close', 'delete', 'shift', 'enter'))
        self.pads.set_pointer(True)
        self.assertEqual(self.send(w, tap(407, 900000), tap(106), tap(304)), ('hold-start', 'right', 'ok'))
        self.assertEqual(self.pads.motion(), (0, 0, 0))

    def test_virtual_pointer_four_face_buttons_no_sticks_or_shoulders(self):
        self.axes.clear()
        self.buttons = {304, 305, 306, 307, *bp.DPAD}
        self.pads.set_pointer(True)
        w = self.plug()
        self.assertEqual(self.send(w, tap(bp.UP)), ('up',))
        self.pads.set_virtual_pointer(True)
        self.assertEqual(self.send(w, tap(bp.LEFT)), ())
        self.assertEqual(self.pads.motion(), (-1, 0, 0))
        self.assertEqual(self.pads.motion(), (0, 0, 0))
        self.assertEqual(self.send(w, event(bp.RIGHT), event(bp.DOWN)), ())
        for _ in range(25):
            self.pads.set_virtual_pointer(True)
            dx, dy, scroll = self.pads.motion()
            self.assertEqual((dx, scroll), (dy, 0))
        self.assertTrue(10 < dx < 30)
        self.assertEqual(self.send(w, event(bp.DOWN, 0), event(bp.RIGHT, 0)), ())
        self.assertEqual(self.pads.motion(), (0, 0, 0))
        self.assertEqual(self.send(w, *(tap(k) for k in (304, 305, 306, 307)), tap(307, 900000)),
                         ('ok', 'close', 'delete', 'shift', 'hold-start'))
        self.assertEqual(self.send(w, event(306), tap(bp.UP), event(306, 0)), ())
        self.assertEqual(self.pads.motion(), (0, 0, -1))
        self.assertEqual(self.pads.motion(), (0, 0, 0))
        self.assertEqual(self.send(w, event(306), event(bp.DOWN)), ())
        self.assertEqual(self.pads.motion(), (0, 0, 1))
        self.assertEqual(self.send(w, event(306, 0)), ())
        self.assertEqual(self.pads.motion(), (0, 0, 0))
        self.assertEqual(self.send(w, event(bp.DOWN, 0), tap(304)), ('ok',))

    def test_virtual_pointer_xbox360_wired_axes_triggers_hats_and_shortcuts(self):
        self.vendor = 0x045e
        self.axes.update({bp.X: (0, -32768, 32767), bp.Y: (0, -32768, 32767),
                          2: (0, 0, 255), 5: (0, 0, 255)})
        self.pads.set_virtual_pointer(True)
        self.pads.set_pointer(True)
        w = self.plug()
        self.assertEqual(self.send(w, axis(2, 255), axis(5, 65)), ())
        self.assertEqual(self.pads.motion(), (0, 0, 0))
        self.assertEqual(self.send(w, axis(bp.X, 32767), axis(bp.RY, -32768)), ())
        dx, dy, wheel = self.pads.motion()
        self.assertGreater(dx, 20)
        self.assertEqual((dy, wheel), (0, -1))
        self.assertEqual(self.send(w, axis(bp.X, 0), axis(bp.RY, 0), axis(bp.HY, 1)), ())
        self.assertEqual(self.pads.motion(), (0, 1, 0))
        self.assertEqual(self.send(w, event(310), event(311), tap(315), event(310, 0),
                                   event(311, 0)), ())
        self.assertEqual(self.pads.motion(), (0, 0, 0))
        self.assertEqual(self.send(w, axis(bp.HY, 0), tap(310), tap(311), tap(304)),
                         ('prev', 'next', 'ok'))

    def test_xbox_x_and_y_use_the_same_positions_as_ps4_square_and_triangle(self):
        self.vendor = 0x045e
        w = self.plug()
        self.assertEqual(self.send(w, tap(307), tap(308)), ('delete', 'shift'))
        self.assertEqual(self.send(w, event(310), tap(308), event(310, 0)), ('toggle',))
        self.pads.set_pointer(True)
        self.pads.set_virtual_pointer(True)
        self.assertEqual(self.send(w, event(307), axis(bp.HY, -1)), ())
        self.assertEqual(self.pads.motion(), (0, 0, -1))

    def test_third_party_usb_xpad_uses_top_button_only_while_driver_matches(self):
        self.vendor = 1  # Synthetic USB device, no manufacturer-specific rule.
        with patch.object(bp, "_xpad_driver", return_value=True) as driver:
            w = self.plug()
            self.assertEqual(self.send(w, tap(304), tap(305), tap(307), tap(308)),
                             ("ok", "close", "delete", "shift"))
            self.assertEqual(self.send(w, event(310), tap(308), event(310, 0)), ("toggle",))
            self.pads.set_game(True)
            self.assertEqual(self.send(w, event(314), tap(307, 800_000), event(314, 0)), ())
            self.assertEqual(self.send(w, event(314), tap(308, 800_000), event(314, 0)), ("hold-keyboard",))
            driver.assert_called_once()
            driver.return_value = False
            w = self.plug()  # A new device on the same event path uses the default layout.
            self.assertEqual(self.send(w, event(314), tap(307, 800_000), event(314, 0)), ("hold-keyboard",))

    def test_two_matching_bluetooth_pads_keep_keyboard_chords_on_one_master(self):
        self.bus, self.vendor = 5, 1
        self.buttons.update((309, 312, 313, 544, 545, 546, 547))
        with patch.object(bp, "_xpad_driver", side_effect=AssertionError):
            first = self.plug()
            other = "/dev/input/event8"
            second = self.plug(other)
            self.assertEqual(self.send(first, tap(304), tap(305), tap(307), tap(308)),
                             ("ok", "close", "shift", "delete"))
            self.assertEqual(self.send(first, tap(309), tap(312), tap(313), tap(316)), ())
            self.assertEqual(self.send(first, axis(bp.HX, 1), tap(bp.RIGHT), axis(bp.HX, 0)), ("right",))
            self.pads.set_game(True)
            self.assertEqual(self.send(first, event(314)), ())
            self.assertEqual(self.send(second, tap(307, 800_000)), ())
            self.assertEqual(os.read(self.readers[other], 1024), tap(307, 800_000))
            self.preferred = other
            self.now += 1
            self.assertEqual(self.send(second, tap(307, 800_000)), ())
            self.assertEqual(self.send(second, event(314), tap(307, 800_000), event(314, 0)), ("hold-keyboard",))
            self.assertEqual(self.send(second, event(314), tap(315, 1_200_000), event(314, 0)), ("hold-pair",))

    def test_virtual_pointer_ps4_keyboard_and_stale_hat(self):
        self.axes[bp.RX] = self.axes[bp.RY] = (127, 0, 255)
        w = self.plug()
        self.pads.set_pointer(True)
        self.pads.set_virtual_pointer(True)
        self.assertEqual(self.send(w, event(308), axis(bp.HY, -1)), ())
        self.assertEqual(self.pads.motion(), (0, 0, -1))
        self.assertEqual(self.send(w, axis(bp.HY, 0), event(308, 0), tap(314)), ('toggle',))
        self.pads.set_pointer(False)
        self.assertEqual(self.send(w, axis(bp.HX, -1), tap(304)), ('left', 'ok'))
        self.pads.set_pointer(True)
        self.assertEqual(self.pads.motion(), (0, 0, 0))
        self.assertEqual(self.send(w, axis(bp.HX, 0), axis(bp.HX, 1)), ())
        self.assertEqual(self.pads.motion(), (1, 0, 0))
        self.pads.set_virtual_pointer(False)
        self.assertEqual(self.pads.motion(), (0, 0, 0))
        self.assertEqual(self.send(w, axis(bp.HX, 0), axis(bp.HX, -1)), ('left',))

    def test_virtual_pointer_generic_abs_xy_only_and_dropped_events(self):
        self.buttons = set(range(288, 292))
        self.axes = {bp.X: (127, 0, 255), bp.Y: (127, 0, 255)}
        self.pads.set_pointer(True)
        self.pads.set_virtual_pointer(True)
        w = self.plug()
        self.assertEqual(self.send(w, axis(bp.X, 255)), ())
        self.assertEqual(self.pads.motion(), (1, 0, 0))
        self.assertEqual(self.send(w, axis(bp.X, 127), event(290), axis(bp.Y, 255)), ())
        self.assertEqual(self.pads.motion(), (0, 0, 1))
        self.assertEqual(self.send(w, event(pad.SYN_DROPPED, kind=pad.EV_SYN)), ())
        self.assertEqual(self.pads.motion(), (0, 0, 0))
        self.assertEqual(self.send(w, event(290, 0), event(pad.SYN_REPORT, kind=pad.EV_SYN)), ())
        self.assertEqual(self.pads.motion(), (0, 0, 0))
        self.assertEqual(self.send(w, tap(291), tap(291, 800000)), ('shift', 'hold-start'))

    def test_virtual_pointer_key_layouts_and_hotplug(self):
        self.axes.clear()
        self.pads.set_pointer(True)
        self.pads.set_virtual_pointer(True)
        for group in (bp.WII_DPAD, bp.XPAD_DPAD):
            self.buttons = {304, 305, 307, 308, *group}
            w = self.plug()
            right = next(k for k in group if group[k] == 'right')
            self.assertEqual(self.send(w, event(right)), ())
            self.assertEqual(self.pads.motion(), (1, 0, 0))
            self.devices.clear()
            self.now += 1
            self.pads.poll()
            self.assertEqual(self.pads.motion(), (0, 0, 0))

    def test_virtual_pointer_no_delayed_taps_or_held_modifiers(self):
        self.pads.set_pointer(True)
        self.pads.set_virtual_pointer(True)
        self.buttons.update(bp.DPAD)
        a = self.plug()
        b = self.plug('/dev/input/event8')
        self.send(a, event(bp.RIGHT))
        self.send(b, tap(bp.UP))
        self.assertEqual(self.pads.motion(), (1, 0, 0))
        self.send(a, event(bp.RIGHT, 0))
        self.assertEqual(self.pads.motion(), (0, 0, 0))
        self.send(a, event(308))
        self.pads.set_pointer(False)
        self.pads.set_pointer(True)
        self.assertEqual(self.send(a, tap(bp.DOWN)), ())
        self.assertEqual(self.pads.motion(), (0, 1, 0))
        self.assertEqual(self.send(a, event(308, 0)), ())
        self.assertEqual(self.pads.motion(), (0, 0, 0))

    def test_controller_mode_on_release_and_never_on_home_chord(self):
        w = self.plug()
        self.assertEqual(self.send(w, event(317), event(317, 2)), ())
        self.assertEqual(self.send(w, event(317, 0), tap(318), tap(315, 799999),
                                   tap(315, 800000)), ('mode', 'mode', 'enter', 'hold-start'))
        self.assertEqual(self.send(w, event(315, 1, 200), event(315, 0, 100)), ())
        for key in (317, 318, 315):
            for guide in pad.GUIDE:
                for a, b in ((key, guide), (guide, key)):
                    self.assertEqual(self.send(w, event(a), tap(b), event(a, 0, 1000000)), ())
        for order in itertools.permutations(pad.CHORD):
            self.assertEqual(self.send(w, *(event(k) for k in order),
                                       *(event(k, 0, 1200000) for k in order)), ())

    def test_ps4_pointer_moves_while_held_and_ignores_jitter(self):
        self.axes[bp.RX] = self.axes[bp.RY] = (127, 0, 255)
        w = self.plug()
        self.pads.set_pointer(True)
        self.assertEqual(self.send(w, axis(bp.X, 149), axis(bp.Y, 105),
                                   axis(bp.RY, 139), axis(bp.RX, 255)), ())
        self.assertEqual(self.pads.motion(), (0, 0, 0))
        self.assertEqual(self.send(w, axis(bp.X, 170)), ())
        slow, dy, wheel = self.pads.motion()
        self.assertTrue(0 < slow < 5)
        self.assertEqual((dy, wheel), (0, 0))
        self.assertEqual(self.send(w, axis(bp.X, 255)), ())
        fast = self.pads.motion()
        self.assertTrue(fast[0] > slow)
        for _ in range(5):
            self.pads.set_pointer(True)
            self.assertEqual(self.pads.poll(), ())
            self.assertEqual(self.pads.motion(), fast)
        self.assertEqual(self.send(w, axis(bp.Y, 0), tap(304)), ('ok',))
        x, y, _ = self.pads.motion()
        self.assertGreater(x, 0)
        self.assertEqual(x, -y)
        self.assertLessEqual(x*x+y*y, (fast[0]+1)**2)
        self.assertEqual(self.send(w, axis(bp.Y, 128), axis(bp.X, 128),
                                   axis(bp.RY, 255)), ())
        self.assertEqual(self.pads.motion(), (0, 0, 1))

    def test_right_stick_vertical_scroll_bounded_and_reversible(self):
        self.pads.set_pointer(True)  # Newly attached devices inherit the current mode.
        w = self.plug()
        self.assertEqual(self.send(w, axis(bp.RY, -32767)), ())
        ticks = [self.pads.motion()[2] for _ in range(33)]
        self.assertEqual(ticks[0], -1)
        self.assertTrue(set(ticks) <= {-1, 0})
        self.assertTrue(1 < -sum(ticks) <= 9)
        self.assertEqual(self.send(w, axis(bp.RY, 32767)), ())
        self.assertEqual(self.pads.motion(), (0, 0, 1))
        self.send(w, axis(bp.RY, 0))
        self.assertEqual(self.pads.motion(), (0, 0, 0))
        jitter = []
        for value in [11001, 10999] * 5:
            self.send(w, axis(bp.RY, value))
            jitter.append(self.pads.motion()[2])
        self.assertEqual(sum(jitter), 1)

    def test_pointer_respects_dpad_and_keyboard_transition(self):
        w = self.plug()
        self.assertEqual(self.send(w, axis(bp.X, 255), event(304)), ('right',))
        self.assertEqual(self.pads.motion(), (0, 0, 0))
        self.pads.set_pointer(True)
        self.assertEqual(self.send(w, event(304, 0), axis(bp.X, 240), axis(bp.Y, 0),
                                   axis(bp.X, 128)), ())
        self.assertEqual(self.pads.motion(), (0, 0, 0))
        self.assertEqual(self.send(w, axis(bp.Y, 128), axis(bp.X, 0),
                                   axis(bp.HX, 1), tap(bp.RIGHT), axis(bp.HX, 0),
                                   tap(bp.UP), tap(314)), ('right', 'up', 'toggle'))
        self.assertLess(self.pads.motion()[0], 0)
        self.pads.set_pointer(False)
        self.assertEqual(self.pads.motion(), (0, 0, 0))
        self.assertEqual(self.send(w, axis(bp.X, 12)), ())
        self.assertEqual(self.send(w, axis(bp.X, 128), axis(bp.X, 0)), ('left',))

    def test_pointer_stops_on_lost_events_suspend_hotplug_and_close(self):
        self.pads.set_pointer(True)
        self.axes[bp.X] = 255, 0, 255
        w = self.plug()
        self.assertEqual(self.pads.motion(), (0, 0, 0))
        self.send(w, axis(bp.X, 128), axis(bp.X, 255))
        self.assertGreater(self.pads.motion()[0], 0)
        self.send(w, event(pad.SYN_DROPPED, kind=pad.EV_SYN))
        self.assertEqual(self.pads.motion(), (0, 0, 0))
        self.assertEqual(self.send(w, tap(304), event(pad.SYN_REPORT, kind=pad.EV_SYN)), ())
        self.assertEqual(self.pads.motion(), (0, 0, 0))
        self.send(w, axis(bp.X, 128), axis(bp.X, 255))
        self.assertGreater(self.pads.motion()[0], 0)
        self.now += 1.1
        self.assertEqual(self.pads.poll(), ())
        self.assertEqual(self.pads.motion(), (0, 0, 0))
        b = self.plug('/dev/input/event8')
        self.send(w, axis(bp.X, 128), axis(bp.X, 255))
        self.send(b, axis(bp.X, 128), axis(bp.X, 0))
        self.assertGreater(self.pads.motion()[0], 0)
        # The second pad belongs to the game. Its old axis samples are not
        # in a new evdev client queue, but the live position is still held.
        self.assertEqual(os.read(self.readers['/dev/input/event8'], 1024),
                         axis(bp.X, 128) + axis(bp.X, 0))
        self.axes[bp.X] = 0, 0, 255
        del self.devices['/dev/input/event3']
        self.now += 1
        self.pads.poll()
        self.assertEqual(self.pads.motion(), bp.IDLE)
        self.send(b, axis(bp.X, 128), axis(bp.X, 0))
        self.assertLess(self.pads.motion()[0], 0)
        self.pads.close()
        self.assertEqual(self.pads.motion(), (0, 0, 0))

    def test_udev_permission_retry_and_read_failure_stop_motion(self):
        self.pads.set_pointer(True)
        with patch.object(os, "open", side_effect=PermissionError()):
            w = self.plug()
        self.assertFalse(self.pads.pads)
        self.now += 1
        self.assertEqual(self.pads.poll(), ())
        self.send(w, axis(bp.X, 255))
        self.assertGreater(self.pads.motion()[0], 0)
        with patch.object(os, "read", side_effect=OSError("unplugged")):
            self.assertEqual(self.send(w, tap(304)), ())
        self.assertFalse(self.pads.pads)
        self.assertEqual(self.pads.motion(), (0, 0, 0))

    def test_hotplug_replaced_device_and_two_controllers(self):
        a = self.plug()
        b = self.plug('/dev/input/event8')
        self.assertEqual(self.send(a, event(310)), ())
        self.assertEqual(self.send(b, tap(307)), ())
        c = self.plug()
        self.assertEqual(self.send(c, event(310, 0), tap(314)), ('toggle',))
        self.devices.clear()
        self.now += 1
        self.assertEqual(self.pads.poll(), ())
        self.assertFalse(self.pads.pads)
        self.buttons.add(30)  # A composite keyboard node cannot pass the fd recheck.
        self.plug()
        self.assertFalse(self.pads.pads)
        self.pads.close()
        self.assertEqual(self.pads.poll(), ())

    def test_master_change_keeps_second_pad_for_games_and_count_for_diagnostics(self):
        a = self.plug()
        second = "/dev/input/event8"
        b = self.plug(second)
        self.pads.set_pointer(True)
        self.assertEqual(set(self.pads.players), set(self.devices))
        self.assertEqual(list(self.pads.pads), [self.preferred])
        game = tap(304) + tap(314) + tap(315, 900000) + axis(bp.X, 255) + axis(bp.RY, 32767)
        with patch.object(pad, "player_table", wraps=self.players) as resolver:
            self.assertEqual(self.send(b, game), ())
            self.assertEqual(self.pads.motion(), bp.IDLE)
            self.assertEqual(os.read(self.readers[second], 1024), game)
            self.assertEqual(self.send(a, tap(304)), ("ok",))
            resolver.assert_not_called()
            self.preferred = second
            self.down.add(304)
            self.now += 1
            self.assertEqual(self.pads.poll(), ())
            resolver.assert_called_once_with()
        self.assertEqual(list(self.pads.pads), [second])
        self.assertEqual(self.send(b, event(304, 0)), ())
        self.assertEqual(self.send(a, tap(304), axis(bp.X, 255)), ())
        self.assertEqual(self.pads.motion(), bp.IDLE)
        self.assertEqual(self.send(b, tap(307), tap(314)), ("shift", "toggle"))


if __name__ == "__main__":
    unittest.main()
