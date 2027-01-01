"""Simulate Linux input_event streams without device permissions or a display."""
import itertools
import os
from pathlib import Path
import selectors
import stat
import struct
import sys
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).parent / "bin"))
sys.path.insert(0, str(Path(__file__).parent / "menu"))
import pad

LB, RB, START, PS = 310, 311, 315, 316
CHORD = (LB, RB, START)
CAPS = {304, 305, 307, 308, PS, *CHORD}
PATH = "/dev/input/event13"


def bits(keys):
    return sum(1 << key for key in keys)


def press(key, value=1, stamp=0):
    return pad.EVENT.pack(*divmod(stamp, 1_000_000), pad.EV_KEY, key, value)


def sync(code):
    return pad.EVENT.pack(0, 0, pad.EV_SYN, code, 0)


class PadTests(unittest.TestCase):
    def setUp(self):
        self.selector = selectors.DefaultSelector()
        self.addCleanup(self.selector.close)
        self.home = Mock()
        self.monitor = pad.HomeMonitor(self.selector, self.home)
        self.addCleanup(self.monitor.close)
        self.nodes = {}
        self.state = {}
        self.masks = []
        self.capabilities = set(CAPS)
        self.stub(pad, "devices", lambda: self.nodes.items())
        self.preferred = "/dev/input/event5"
        self.stub(pad, "player_table", self.players)
        self.stub(pad, "candidate", lambda path: True)
        self.stub(pad.os, "open", self.open_device)
        self.stub(pad.fcntl, "ioctl", self.ioctl)

    def players(self):
        master = self.preferred if self.preferred in self.nodes else next(iter(self.nodes), None)
        return [{"path": p, "master": p == master} for p in self.nodes]

    def stub(self, obj, name, value):
        patcher = patch.object(obj, name, value)
        patcher.start()
        self.addCleanup(patcher.stop)

    def ioctl(self, fd, request, buf):
        if request == 0x40104593:
            self.assertEqual(buf, struct.pack("IIQ", 3, 0, 0))
            self.masks.append(fd)
            return buf
        if request == pad.EVIOCGBIT_ABS:
            return bytes(8)
        self.assertEqual(len(buf), 96)
        self.assertIn(request, (0x80604521, 0x80604518))
        keys = self.capabilities if request == 0x80604521 else self.state.get(fd, ())
        return bits(keys).to_bytes(96, "little")

    def open_device(self, path, flags):
        self.assertEqual(flags, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
        return os.dup(self.readers[path])

    def plug(self, path=PATH):
        if not hasattr(self, "readers"):
            self.readers = {}
        reader, writer = os.pipe()
        os.set_blocking(reader, False)
        self.readers[path] = reader
        self.addCleanup(os.close, reader)
        self.addCleanup(os.close, writer)
        self.nodes[path] = pad.identity(os.fstat(reader))
        return writer

    def send(self, writer, *events):
        os.write(writer, b"".join(events))
        ready = self.selector.select(.1)
        self.assertTrue(ready)
        for key, _ in ready:
            self.monitor.read(key.data)

    def test_only_mask_axes_on_each_new_gamepad_reader(self):
        self.plug()
        self.capabilities = {30, 31}
        self.monitor.scan()
        self.assertEqual(self.masks, [])
        self.capabilities = CAPS
        self.monitor.scan()
        self.monitor.scan()
        self.assertEqual(self.masks, [self.monitor.pads[PATH][1].fd])
        self.plug()
        self.monitor.scan()
        self.assertEqual(len(self.masks), 2)

    def scan_lights(self):
        self.monitor.scan()
        if self.monitor.worker:
            self.monitor.worker.join(2)
            self.assertFalse(self.monitor.worker.is_alive())

    def test_pro_lights_on_connection_usb_priority_standby_and_replug(self):
        self.plug()
        first = dict(path=PATH, kind="pro", slot=1, master=True, joined=12)
        rows = [first]
        with patch.object(pad, "player_table", return_value=rows), \
                patch("wiiled.set_player", return_value=True) as led:
            self.scan_lights()
            self.scan_lights()
            led.assert_called_once_with(PATH, 1, node=self.nodes[PATH], joined=12)
            self.plug(self.preferred)
            rows.append(dict(path=self.preferred, kind="gamepad", slot=1, master=True))
            first.update(slot=2, master=False)
            self.scan_lights()
            led.assert_called_with(PATH, 2, node=self.nodes[PATH], joined=12)
            first.update(slot=0)
            self.scan_lights()
            led.assert_called_with(PATH, 0, node=self.nodes[PATH], joined=12)
            first.update(slot=3)
            self.scan_lights()
            led.assert_called_with(PATH, 3, node=self.nodes[PATH], joined=12)
            self.plug()  # same path and slot, new physical device
            self.scan_lights()
            led.assert_called_with(PATH, 3, node=self.nodes[PATH], joined=12)
            self.monitor.close()  # system resume
            self.scan_lights()
            self.assertEqual(led.call_count, 6)

    def test_pro_proxy_keeps_home_on_virtual_pad_and_leds_on_hardware(self):
        self.plug()
        proxy = self.plug(self.preferred)
        rows = [dict(path=self.preferred, source=PATH, kind="pro", slot=1, master=True, joined=18)]
        with patch.object(pad, "player_table", return_value=rows), \
                patch("wiiled.set_player", return_value=True) as led:
            self.scan_lights()
            led.assert_called_once_with(PATH, 1, node=self.nodes[PATH], joined=18)
            self.assertEqual(list(self.monitor.pads), [self.preferred])
            self.send(proxy, press(PS), press(PS, 0, 100000))
            self.home.assert_called_once_with()
            self.plug()
            self.scan_lights()
            led.assert_called_with(PATH, 1, node=self.nodes[PATH], joined=18)
            del self.nodes[PATH]
            self.scan_lights()
            self.assertFalse(self.monitor.lights)
            self.assertEqual(led.call_count, 2)

    def test_pro_udev_retry_is_bounded_and_home_survives_slow_leds(self):
        writer = self.plug()
        rows = [dict(path=PATH, kind="pro", slot=1, master=True)]
        ready, release = threading.Event(), threading.Event()

        def delayed(*args, **kwargs):
            ready.set()
            release.wait(2)
            raise PermissionError

        with patch.object(pad, "player_table", return_value=rows), \
                patch("wiiled.set_player", side_effect=delayed) as led:
            self.monitor.scan()
            try:
                self.assertTrue(ready.wait(1))
                self.assertTrue(self.monitor.worker.is_alive())
                self.monitor.scan()
                self.send(writer, press(PS), press(PS, 0, 100000))
                self.home.assert_called_once_with()
                self.assertEqual(led.call_count, 1)
            finally:
                release.set()
                self.monitor.worker.join(2)
            for _ in range(8):
                self.scan_lights()
            self.assertEqual(led.call_count, 5)
            led.side_effect = [False, True]
            self.plug()
            for _ in range(4):
                self.scan_lights()
            self.assertEqual(led.call_count, 7)

    def test_wireless_led_repeat_tracks_physical_source_and_current_seat(self):
        self.plug()
        row = dict(path=PATH, kind="pro", slot=1, master=True, bus=5, joined=8)
        with patch.object(pad, "player_table", return_value=[row]), \
                patch("wiiled.set_player", return_value=True) as led:
            self.scan_lights()
            # Replacing the physical reader by a USB proxy must not schedule
            # a new burst of writes or send a command to the proxy.
            self.plug(self.preferred)
            row.update(path=self.preferred, source=PATH, bus=3, wireless=True)
            for _ in range(6):
                self.scan_lights()
            self.assertEqual(led.call_count, 2)
            for call in led.call_args_list:
                self.assertEqual(call.args, (PATH, 1))
                self.assertEqual(call.kwargs["node"], self.nodes[PATH])
            led.reset_mock()
            row.update(slot=2)
            self.scan_lights()
            row.update(slot=3)  # cancel the pending P2 update
            self.scan_lights()
            self.scan_lights()
            self.assertEqual([c.args[1] for c in led.call_args_list], [2, 3, 3])
            led.reset_mock()
            row.update(joined=14)  # same node and slot, new kernel inputN
            replugged = self.nodes[PATH]
            self.scan_lights()
            del self.nodes[PATH]
            self.scan_lights()
            led.assert_called_once_with(PATH, 3, node=replugged, joined=14)

    def test_wireless_led_retry_stays_within_five_attempts(self):
        self.plug()
        row = dict(path=PATH, kind="pro", slot=1, master=True, bus=5)
        with patch.object(pad, "player_table", return_value=[row]), \
                patch("wiiled.set_player", side_effect=[False] * 4 + [True]) as led:
            for _ in range(9):
                self.scan_lights()
            self.assertEqual(led.call_count, 5)

    def test_filter_only_advertised_usb_metadata_and_leave_buttons_and_sync(self):
        for bus, kinds, expected in ((3, (0, 1, 2, 3, 4), [3, 4, 2]), (3, (0, 1, 3, 4), [3, 4]),
                                     (3, (0, 1, 3), [3]), (5, (0, 1, 2, 3, 4), [3])):
            calls = []
            def ioctl(fd, request, buf):
                self.assertEqual(fd, 71)
                if request == 0x80084502:
                    return struct.pack("4H", bus, 1, 2, 3)
                if request == 0x80084520:
                    self.assertEqual(bus, 3)
                    return bits(kinds).to_bytes(8, "little")
                self.assertEqual(request, pad.EVIOCSMASK)
                event, size, ptr = struct.unpack("IIQ", buf)
                self.assertEqual((size, ptr), (0, 0))
                calls.append(event)
            with self.subTest(bus=bus, kinds=kinds), patch.object(pad.fcntl, "ioctl", ioctl), \
                    patch.object(os, "fstat", return_value=Mock(st_mode=stat.S_IFCHR)):
                self.assertTrue(pad.ignore_axes(71))
                self.assertEqual(calls, expected)

    def test_optional_usb_failure_preserves_successful_axis_filter(self):
        for failure in (1, 2, 3):
            answers = [b"", struct.pack("4H", 3, 0, 0, 0), bits((4,)).to_bytes(8, "little")]
            with patch.object(pad.fcntl, "ioctl", side_effect=answers[:failure]+[OSError()]), \
                    patch.object(os, "fstat", return_value=Mock(st_mode=stat.S_IFCHR)):
                self.assertTrue(pad.ignore_axes(71))  # The browser must still reopen on leaving a game.

    def test_home_when_kernel_rejects_filter(self):
        def unsupported(fd, request, buf):
            if request == pad.EVIOCSMASK:
                raise OSError("unsupported")
            return self.ioctl(fd, request, buf)

        writer = self.plug()
        with patch.object(pad.fcntl, "ioctl", unsupported):
            self.monitor.scan()
        self.send(writer, pad.EVENT.pack(0, 0, pad.EV_ABS, 0, 15000),
                  press(PS), press(PS, 0, 80000))
        self.home.assert_called_once_with()

    def test_chord_all_orders_no_repeat_and_rearm(self):
        writer = self.plug()
        self.monitor.scan()
        for n, order in enumerate(itertools.permutations(CHORD), 1):
            self.send(writer, *(press(k) for k in order), press(order[-1], 2), press(order[-1]))
            self.assertEqual(self.home.call_count, n)
            self.send(writer, *(press(k, 0) for k in order))
        self.send(writer, press(LB), press(RB), press(START), press(START, 0), press(START))
        self.assertEqual(self.home.call_count, 8)

    def test_meter_requires_fresh_isolated_dual_stick_hold_on_master(self):
        guest, master = self.plug(), self.plug(self.preferred)
        self.monitor.scan()
        def combo(keys, duration, *extra):
            left, right = keys
            return (press(left), press(right, 1, 200000), *extra,
                    press(left, 0, 200000 + duration), press(right, 0, 200001 + duration))
        with patch.object(self.monitor, 'toggle_meter') as toggle:
            self.send(guest, *combo((317,318), 1200000))
            self.send(master, *combo((317,318), 999999), *combo((317,318), 10000001),
                      *combo((317,318), 1100000, sync(3), sync(0)),
                      *combo((317,318), 1100000, press(304), press(304,0)))
            toggle.assert_not_called()
            self.send(master, *combo((318,317), 1000000, press(318,2)))
            toggle.assert_called_once_with()
            self.send(master, *combo((298,299), 1500000))
            toggle.assert_called_once_with()
            self.home.assert_not_called()
            self.send(master, press(PS), press(PS,0,80000))
            self.home.assert_called_once_with()

    def test_meter_does_not_replace_a_running_helper(self):
        with patch.object(pad.os, 'uname', return_value=Mock(machine='aarch64')), \
                patch.object(pad.Path, 'is_file', return_value=True), \
                patch.object(pad.subprocess, 'Popen') as launch:
            self.monitor.toggle_meter()
            launch.assert_called_once_with([sys.executable, '-I', '-B', '/usr/lib/zocko/zge_overlay.py', str(os.getpid())])
            launch.return_value.poll.return_value = None
            self.monitor.toggle_meter()
            launch.return_value.terminate.assert_called_once_with()
            self.assertEqual(launch.call_count, 1)
            launch.return_value.poll.return_value = 0
            self.monitor.scan()
            self.assertIsNone(self.monitor.meter)

    def test_guide_only_short_release(self):
        writer = self.plug()
        self.monitor.scan()
        for n, key in enumerate([PS, 102, 172]):
            self.send(writer, press(key, 1, 900000), press(key, 2, 950000))
            self.assertEqual(self.home.call_count, n)
            self.send(writer, press(key, 0, 1100000), press(key, 0, 1100001))
            self.assertEqual(self.home.call_count, n + 1)
        self.send(writer, press(PS), press(PS, 0, 1300000),
                  press(PS), press(304), press(PS, 0, 80000),
                  press(PS, 1, 60000), press(PS, 0, 10000))
        self.assertEqual(self.home.call_count, 3)

    def test_isolated_long_guide_restarts_controls_only_on_release(self):
        recovery = Mock()
        self.monitor.recover = recovery
        w = self.plug()
        self.monitor.scan()
        for i, guide in enumerate([PS, 102, 172]):
            self.send(w, press(guide), press(guide, 2, 2100000))
            self.assertEqual(recovery.call_count, i)
            self.send(w, press(guide, 0, 2200000), press(guide, 0, 2200001))
            self.assertEqual(recovery.call_count, i + 1)
        self.send(w, press(PS), press(PS, 0, 1999999),
                  press(PS), press(PS, 0, 10000001),
                  press(PS), press(304), press(PS, 0, 2200000),
                  press(PS), press(304, 0), press(PS, 0, 2200000),
                  press(PS), sync(3), sync(0), press(PS, 0, 2200000))
        self.assertEqual(recovery.call_count, 3)
        self.home.assert_not_called()
        self.send(w, press(PS), press(PS, 0, 120000))
        self.home.assert_called_once_with()
        # A previously held face button does not block the normal short Home.
        self.send(w, press(304), press(PS), press(PS, 0, 120000), press(304, 0))
        self.assertEqual(self.home.call_count, 2)

    def test_two_pads_and_reused_path(self):
        left = self.plug()
        right = self.plug("/dev/input/event5")
        self.monitor.scan()
        self.send(left, press(LB), press(RB))
        self.send(right, press(START))
        replacement = self.plug()
        self.monitor.scan()
        self.send(replacement, press(START))
        self.home.assert_not_called()
        self.send(right, press(RB), press(LB))
        self.home.assert_called_once_with()
        self.nodes.clear()
        self.monitor.scan()
        self.assertFalse(self.selector.get_map())

    def test_reconnected_master_drops_held_shortcuts_even_if_event_node_is_reused(self):
        writer = self.plug()
        rows = [dict(path=PATH, id="a", master=True, event_input="input12")]
        with patch.object(pad, "player_table", return_value=rows), \
                patch("player_slots.same_input", return_value=True) as matches:
            self.monitor.scan()
            self.send(writer, press(PS))
            self.monitor.scan()
            self.assertEqual(len(self.masks), 1)
            # Same seat, same event path and devtmpfs identity. A different
            # input registration invalidates the pending Home release.
            rows[0] = dict(rows[0], event_input="input18")
            self.monitor.scan()
            self.send(writer, press(PS, 0, 100000))
            self.home.assert_not_called()
            self.assertEqual(len(self.masks), 2)
            # A second hotplug between discovery and open must be retried.
            rows[0] = dict(rows[0], event_input="input19")
            matches.return_value = False
            self.monitor.scan()
            self.assertFalse(self.monitor.pads)
            self.assertFalse(self.selector.get_map())
            matches.return_value = True
            self.monitor.scan()
            self.send(writer, press(PS), press(PS, 0, 100000))
            self.home.assert_called_once_with()

    def test_only_master_can_go_home_but_both_can_recover(self):
        self.monitor.recover = recover = Mock()
        second = self.plug()
        main = self.plug(self.preferred)
        self.monitor.scan()
        for w in (second, main):
            self.send(w, press(PS), press(PS, 0, 100000), *(press(k) for k in CHORD),
                      *(press(k, 0) for k in CHORD), press(PS), press(PS, 0, 2200000))
            if w == second:
                self.home.assert_not_called()
        self.assertEqual(self.home.call_count, 2)
        self.assertEqual(recover.call_count, 2)
        self.send(second, press(PS))
        del self.nodes[self.preferred]
        self.monitor.scan()
        self.assertEqual(self.monitor.master, PATH)
        self.send(second, press(PS, 0, 100000))  # Not a fresh tap since promotion.
        self.assertEqual(self.home.call_count, 2)
        self.send(second, press(PS), press(PS, 0, 100000))
        self.assertEqual(self.home.call_count, 3)

    def test_no_master_keeps_emergency_recovery_and_retries(self):
        self.monitor.recover = recover = Mock()
        w = self.plug()
        with patch.object(pad, "player_table", return_value=()):
            self.monitor.scan()
        self.send(w, press(PS), press(PS, 0, 100000), press(PS), press(PS, 0, 2200000))
        recover.assert_called_once_with()
        self.home.assert_not_called()
        self.monitor.scan()
        self.send(w, press(PS), press(PS, 0, 100000))
        self.home.assert_called_once_with()

    def test_permission_retry_capability_race_and_disconnect(self):
        writer = self.plug()
        with patch.object(pad.os, "open", side_effect=PermissionError()):
            self.monitor.scan()
        self.assertFalse(self.monitor.pads)
        self.capabilities = {30, 44, 102}
        self.monitor.scan()
        self.assertFalse(self.monitor.pads)
        self.capabilities = CAPS
        self.monitor.scan()
        self.monitor.read(PATH)  # EAGAIN is not a disconnect.
        self.send(writer, press(PS))
        for failure in (OSError("unplugged"), b"", b"bad"):
            with patch.object(pad.os, "read", side_effect=[failure]):
                self.monitor.read(PATH)
            self.assertFalse(self.selector.get_map())
            self.monitor.scan()
        self.send(writer, press(PS, 0, 120000))
        self.home.assert_not_called()

    def test_overrun_resyncs_from_kernel_without_phantom_shortcut(self):
        writer = self.plug()
        self.monitor.scan()
        fd = self.monitor.pads[PATH][1].fd
        self.state[fd] = {LB, RB}
        self.send(writer, press(PS), sync(3), press(PS, 0, 100000), press(START))
        self.send(writer, sync(0), press(PS, 0, 130000))
        self.home.assert_not_called()
        self.send(writer, press(START))
        self.home.assert_called_once_with()

    def test_resume_reopens_and_drops_stale_events(self):
        self.plug()
        with patch.object(pad.time, "clock_gettime", side_effect=[5, 65, 65]), \
             patch.object(self.selector, "select", side_effect=[[("stale", 1)], KeyboardInterrupt()]), \
             patch.object(self.monitor, "scan", wraps=self.monitor.scan) as scan:
            with self.assertRaises(KeyboardInterrupt):
                self.monitor.run()
        self.assertEqual(scan.call_count, 2)
        self.assertIn(PATH, self.monitor.pads)
        self.home.assert_not_called()

    def test_slow_hotplug_does_not_unplug_player_one(self):
        self.plug()
        clock = [5.0]
        def delayed_scan():
            scan()
            clock[0] += 2.5
        scan = self.monitor.scan
        with patch.object(pad.time, "clock_gettime", side_effect=lambda _: clock[0]), \
             patch.object(pad.time, "monotonic", side_effect=lambda: clock[0]), \
             patch.object(self.monitor, "scan", side_effect=delayed_scan), \
             patch.object(self.selector, "select", side_effect=[[], KeyboardInterrupt()]), \
             patch.object(self.monitor, "close", wraps=self.monitor.close) as close:
            with self.assertRaises(KeyboardInterrupt):
                self.monitor.run()
            close.assert_not_called()
        self.assertIn(PATH, self.monitor.pads)


class HomeTests(unittest.TestCase):
    def setUp(self):
        self.windows = self.enterContext(patch.object(pad, 'HomeWindows', autospec=True)).return_value
        self.windows.console.return_value = 31
        self.run = self.enterContext(patch.object(pad.subprocess, 'run'))
        self.enterContext(patch.object(pad.time, 'sleep'))

    def test_external_or_popup_activates_without_shortcuts(self):
        self.windows.active.side_effect = [18, 18, 31]
        self.assertEqual(pad.activate_console(), 18)
        self.windows.activate.assert_called_once_with(31)
        self.windows.close.assert_called_once()
        self.run.assert_not_called()

    def test_internal_game_gets_only_targeted_f9(self):
        self.windows.active.side_effect = [31, 31]
        self.assertIsNone(pad.activate_console())
        self.run.assert_called_once_with(["xdotool", "key", "--window", "31", "F9"], timeout=.6)
        self.windows.activate.assert_not_called()

    def test_openbox_unminimizes_through_no_active_window(self):
        self.windows.active.side_effect = [18, 18, 18, 0, 0, 31]
        self.assertEqual(pad.activate_console(), 18)
        self.windows.activate.assert_called_once_with(31)
        self.run.assert_not_called()

    def test_slow_fullscreen_focus_retries_only_verified_console(self):
        self.windows.active.side_effect = [18] * 8 + [31]
        self.assertEqual(pad.activate_console(), 18)
        self.windows.activate.assert_called_once_with(31)
        self.run.assert_called_once_with(["xdotool", "windowactivate", "--sync", "31"],
                                         timeout=1.5, stderr=pad.subprocess.DEVNULL)

    def test_transient_focus_and_stale_target_never_trigger_keys_or_retry(self):
        for active, target in [([31, 18], [31]), ([18], [None]), ([18, 18, 90], [31]),
                               ([18] * 7, [31, 65]), ([18] * 7 + [90], [31, 31])]:
            self.windows.active.side_effect = active
            self.windows.console.side_effect = target
            self.assertIsNone(pad.activate_console())
        self.run.assert_not_called()

    def test_stalled_x11_request_does_not_send_late_f9(self):
        self.windows.active.side_effect = [31, 31]
        with patch.object(pad.time, 'clock_gettime', side_effect=[10, 20]):
            self.assertIsNone(pad.activate_console())
        self.run.assert_not_called()
        self.windows.activate.assert_not_called()

    def test_one_outstanding_request_rearms_without_replaying(self):
        entered, release = pad.threading.Event(), pad.threading.Event()
        def blocked():
            entered.set()
            release.wait(2)
        callback = Mock(side_effect=blocked)
        dispatch = pad.HomeRequest(callback)
        dispatch()
        try:
            self.assertTrue(entered.wait(1))
            dispatch()
            callback.assert_called_once_with()
        finally:
            release.set()
            dispatch.worker.join(1)
        dispatch()
        dispatch.worker.join(1)
        self.assertEqual(callback.call_count, 2)


class HomeWindowTests(unittest.TestCase):
    def test_exact_main_window_only_including_minimized_clients(self):
        # The Openbox client list includes minimized clients. No visibility,
        # title or stacking assumptions, even when a popup has the same class.
        x = object.__new__(pad.HomeWindows)
        x.root, x.list_atom, x.role, x.kind, x.normal = 1, 101, 102, 103, 104
        x.state, x.fullscreen = 105, 106
        x.query = lambda xid, atom: (xid, atom)
        cls = b'chromium\0ZockoConsole\0'
        props = {(1, 101): struct.pack('=5I', 20, 21, 22, 23, 24),
                 (20, 67): b'chromium\0ZockoConsoleX\0',
                 (21, 67): cls, (21, 102): b'pop-up',
                 (22, 67): cls, (22, 68): struct.pack('=I', 19),
                 (23, 67): cls, (23, 103): struct.pack('=I', 501),
                 (24, 67): cls, (24, 103): struct.pack('=I', 104)}
        x.value = lambda query, kind, width: props.get(query, b'')
        self.assertEqual(x.console(), 24)
        props[20, 67] = cls
        self.assertIsNone(x.console())
        props[20, 67] = props[24, 67] = None  # Two windows closed during the query.
        self.assertIsNone(x.console())
        props[21, 103] = struct.pack('=I', 104)
        props[21, 105] = struct.pack('=I', 99)
        self.assertIsNone(x.console())
        props[21, 105] = struct.pack('=2I', 99, 106)  # Chromium --app --kiosk
        self.assertEqual(x.console(), 21)
        props[21, 68] = struct.pack('=I', 19)
        self.assertIsNone(x.console())

    def test_unavailable_display_is_not_a_global_shortcut(self):
        with patch.dict(os.environ, {"DISPLAY": ""}), patch.object(pad.subprocess, 'run') as command:
            self.assertIsNone(pad.activate_console())
            command.assert_not_called()

    @unittest.skipUnless(os.environ.get("ZOCKO_TEST_XVFB") == "1", "requires isolated Xvfb and Openbox")
    def test_openbox_fullscreen_popup_and_minimized_console(self):
        from concurrent.futures import ThreadPoolExecutor
        import time
        import gi
        gi.require_version("Gtk", "3.0")
        gi.require_version("GdkX11", "3.0")
        from gi.repository import GdkX11, Gtk
        import web_keyboard

        def wait(predicate):
            deadline = time.monotonic() + 4
            while not predicate():
                self.assertLess(time.monotonic(), deadline)
                while Gtk.events_pending():
                    Gtk.main_iteration_do(False)
                time.sleep(.01)

        def create(name, role):
            w = Gtk.Window()
            self.addCleanup(w.destroy)
            w.set_wmclass("fixture", name)
            w.set_role(role)
            w.show_all()
            w.present()
            xid = GdkX11.X11Window.get_xid(w.get_window())
            wait(lambda: web_keyboard._active_window() == xid)
            return w, xid

        console, home = create("ZockoConsole", "browser")
        with ThreadPoolExecutor(max_workers=1) as pool:
            game, xid = create("ZockoStream", "browser")
            game.fullscreen()
            console.iconify()
            for popup in (False, True):
                if popup:
                    _, xid = create("ZockoStream", "pop-up")
                with patch.object(pad.subprocess, "run", wraps=pad.subprocess.run) as commands:
                    result = pool.submit(pad.activate_console)
                    wait(result.done)
                    self.assertEqual(result.result(), xid)
                    self.assertEqual(web_keyboard._active_window(), home)
                    for args in commands.call_args_list:
                        self.assertEqual(args.args[0], ["xdotool", "windowactivate", "--sync", str(home)])


class DiscoveryTests(unittest.TestCase):
    def test_shared_slots_wii_master_fallback_and_return(self):
        # Production installs the same player_slots.py alongside pad.py.
        with patch.object(sys, "path", [str(Path(__file__).parent / "menu"), *sys.path]):
            import player_slots
        wii = "/dev/input/event8"
        pads = {PATH: "a" * 32, wii: "b" * 32}

        def discovery():
            return ({"path": path, "id": key} for path, key in pads.items())

        monitor = pad.Monitor(Mock(), Mock())
        with tempfile.TemporaryDirectory() as config, patch.dict(os.environ, XDG_CONFIG_HOME=config), \
                patch.object(player_slots, "_scan", discovery), \
                patch.object(pad, "devices", lambda: pads.items()), \
                patch.object(monitor, "probe", return_value=False):
            monitor.scan()
            self.assertEqual(monitor.master, PATH)
            player_slots.assign(pads[wii], 1)
            monitor.scan()
            self.assertEqual(monitor.master, wii)
            original = pads.pop(wii)
            monitor.scan()
            self.assertEqual(monitor.master, PATH)
            pads["/dev/input/event23"] = original
            monitor.scan()
            self.assertEqual(monitor.master, "/dev/input/event23")

    def test_contiguous_usb_face_buttons_without_guide(self):
        face = {304, 305, 306, 307}
        self.assertTrue(pad.gamepad(bits(face)))
        for key in (30, 44, 272, 273):
            self.assertFalse(pad.gamepad(bits(face | {key})))
        for keys in (face - {306}, set(), {102, 172, 316}, {288, 290}):
            self.assertFalse(pad.gamepad(bits(keys)))

    def test_capability_filter_and_sysfs_word_order(self):
        for inputs in ({30, 44, 102}, {272, 273, 172}, CAPS | {30}, CAPS | {272}, {304}):
            self.assertFalse(pad.gamepad(bits(inputs)))
        for inputs in (CAPS, {304, 316}, {288, 289, *CHORD}, {304, 172}):
            mask = bits(inputs)
            words = " ".join(f"{(mask >> shift) & ((1 << 64)-1):x}" for shift in range(256, -1, -64))
            with patch.object(pad.Path, "read_text", return_value=words):
                self.assertTrue(pad.candidate(PATH))

    def test_two_button_with_directions_and_never_composite_input(self):
        for pair in ((304, 305), (288, 289)):
            self.assertFalse(pad.gamepad(bits(pair)))
            for directions in ((544,545,546,547), (103,105,106,108), (704,705,706,707)):
                self.assertTrue(pad.gamepad(bits(pair + directions)))
            for axes in ((0,1), (16,17)):
                self.assertTrue(pad.gamepad(bits(pair), bits(axes)))
                for code in (17,30,44,272,274,325,330):
                    self.assertFalse(pad.gamepad(bits((*pair, code)), bits(axes)))
                self.assertFalse(pad.gamepad(bits(pair), bits((*axes,53,54))))

    def test_character_devices_without_aliases(self):
        info = Mock(st_mode=stat.S_IFCHR, st_dev=6, st_ino=12, st_rdev=14)
        with patch.object(pad.glob, "glob", return_value=[PATH, "alias", "gone"]) as paths, \
             patch.object(pad.os, "lstat", side_effect=[info, Mock(st_mode=stat.S_IFLNK), FileNotFoundError()]):
            self.assertEqual(list(pad.devices()), [(PATH, (6, 12, 14))])
            paths.assert_called_once_with("/dev/input/event[0-9]*")


class WatchTests(unittest.TestCase):
    def setUp(self):
        self.watch = pad.DockWatch()
        self.addCleanup(self.watch.close)
        patcher = patch.object(pad.time, 'clock_gettime')
        self.boot_clock = patcher.start()
        self.addCleanup(patcher.stop)
        self.new_child()

    def new_child(self):
        self.writer = self.watch.open()
        self.addCleanup(os.close, self.writer)

    def tick(self, now, beat=False, suspended=0):
        self.boot_clock.return_value = now + suspended
        if beat:
            os.write(self.writer, b'.')
        return self.watch.stalled(now)

    def test_slow_boot_and_no_heartbeat_are_not_a_freeze(self):
        for now in range(60):
            self.assertFalse(self.tick(now))
        # A queued beat from a previous helper cannot arm a replacement.
        os.write(self.writer, b'.')
        self.new_child()
        for now in range(60, 120):
            self.assertFalse(self.tick(now))

    def test_missing_pulses_only_rearm_after_sustained_activity(self):
        for now in range(15):
            self.assertFalse(self.tick(now, now == 0))
        self.assertTrue(self.tick(15))
        # Single startup pulses must not turn a broken replacement into
        # a restart loop, even if a process or descriptor number is reused.
        self.new_child()
        for now in range(16, 100):
            self.assertFalse(self.tick(now, now in (16, 50, 79, 82, 85)))
        self.assertTrue(self.tick(100))

    def test_suspend_clock_reset_and_scheduling_delay_grant_fresh_grace(self):
        for now in range(15):
            self.assertFalse(self.tick(now, now == 0))
        for now in range(15, 30):
            self.assertFalse(self.tick(now, suspended=120))
        for now in range(170, 185):
            self.assertFalse(self.tick(now, suspended=120))
        for now in range(1, 16):
            self.assertFalse(self.tick(now, suspended=120))
        self.assertTrue(self.tick(16, suspended=120))


class HelperTests(unittest.TestCase):
    def test_hung_dock_is_recycled_without_killing_the_browser(self):
        helpers = {name: Mock() for name in pad.HELPERS}
        bar = helpers["browser_bar.py"]
        bar.poll.return_value = None
        bar.wait.side_effect = pad.subprocess.TimeoutExpired("dock", .35)
        with patch.object(pad.subprocess, "run",
                          side_effect=pad.subprocess.TimeoutExpired("xdotool", 1.5)) as activate:
            pad.recover_console(helpers)
        bar.terminate.assert_called_once_with()
        bar.kill.assert_called_once_with()
        helpers["pad.py"].terminate.assert_not_called()
        helpers["nintendo.py"].terminate.assert_not_called()
        activate.assert_called_once_with(
            ["xdotool", "search", "--class", "^ZockoConsole$", "windowactivate", "--sync"],
            timeout=1.5)

    def test_supervisor_restores_only_exited_helpers_and_stops_with_owner(self):
        listener, mapper, dock, replacement = [Mock() for _ in range(4)]
        listener.poll.return_value = 1
        for instance in (mapper, dock, replacement):
            instance.poll.return_value = None
        with patch.object(pad.os, "getppid", side_effect=[13, 13, 13, 1]), \
                patch.object(pad.time, "monotonic", side_effect=[0, .25, 2]), \
                patch.object(pad.time, "sleep"), \
                patch.object(pad.subprocess, "Popen",
                             side_effect=[listener, mapper, dock, replacement]) as launch:
            pad.supervise(13)
        self.assertEqual([c.args[0][-2] for c in launch.call_args_list],
                         ["pad.py", "nintendo.py", "browser_bar.py", "pad.py"])
        self.assertEqual([len(c.kwargs["pass_fds"]) for c in launch.call_args_list], [1, 0, 1, 1])
        listener.terminate.assert_not_called()
        for proc in (mapper, dock, replacement):
            proc.terminate.assert_called_once_with()
            proc.kill.assert_not_called()

    def test_stalled_bar_restarts_once_without_activating_console(self):
        started = []
        stopped = []
        clock = [0]

        def launch(argv, pass_fds):
            name = argv[-2]
            started.append(name)
            if name == "browser_bar.py":
                self.assertEqual(pass_fds, (int(argv[-1]),))
                os.write(pass_fds[0], b".")  # GTK responds once, then freezes.
            proc = Mock()
            proc.poll.return_value = None

            def terminate():
                stopped.append((name, clock[0]))
                proc.poll.return_value = 0
            proc.terminate.side_effect = terminate
            return proc

        def sleep(delay):
            clock[0] += delay

        with patch.object(pad.os, 'getppid', side_effect=lambda: 13 if clock[0] < 60 else 1), \
                patch.object(pad.time, 'monotonic', side_effect=lambda: clock[0]), \
                patch.object(pad.time, 'clock_gettime', side_effect=lambda _: clock[0]), \
                patch.object(pad.time, 'sleep', side_effect=sleep), \
                patch.object(pad.subprocess, 'Popen', side_effect=launch), \
                patch.object(pad.subprocess, 'run') as command:
            pad.supervise(13)
        self.assertEqual(started, [*pad.HELPERS, 'browser_bar.py'])
        self.assertEqual([row for row in stopped if row[1] < 60], [('browser_bar.py', 15.25)])
        command.assert_not_called()

    def test_child_cannot_run_a_user_path_or_outlive_supervisor(self):
        with self.assertRaises(ValueError):
            pad.child(1, "../../other.py", -1)
        with patch("ctypes.CDLL") as libc, patch.object(pad.os, "getppid", return_value=8), \
                patch.object(pad, "listen") as listen:
            libc.return_value.prctl.return_value = 0
            pad.child(2, "pad.py", -1)
            listen.assert_not_called()


if __name__ == "__main__":
    unittest.main()
