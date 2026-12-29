"""Passive main-pad diagnostics with synthetic Linux reports."""
import ctypes
import os
from pathlib import Path
import select
import stat
import struct
import tempfile
import unittest
from unittest import mock

import pad_measure as m
import zocko_os


PAD = dict(path="/dev/input/event9", bus=3, vendor=101, product=202, id="private-id", master=True)
FD = 51


def event(us, kind=0, code=0, value=40):
    return struct.pack("llHHi", *divmod(us, 1_000_000), kind, code, value)


def sample(*chunks, status=select.POLLIN, limits=None):
    with mock.patch.object(m.time, "monotonic_ns", return_value=0), \
            mock.patch.object(select, "poll") as poll, mock.patch.object(os, "read", side_effect=chunks):
        poll.return_value.poll.side_effect = [[(FD, status)]] * len(chunks) + [[]]
        return m._sample(FD, limits)


class PadMeasureTests(unittest.TestCase):
    def test_change_rate_one_per_syn_report_and_median_from_kernel_time(self):
        chunks = [event(-1, 0, 3)]  # Clock switched before the sampling window.
        for i in range(24):
            stamp = i * 40_000 + (200_000 if i > 5 else 0)
            chunks += [event(stamp, 3, 0), event(stamp, 3, 1) + event(stamp),
                       event(stamp, 1, 316) + event(stamp, 3, 2) + event(stamp)]
        chunks += [event(3_000_000, 3, 0) + event(3_000_000)]
        self.assertEqual(sample(*chunks), dict(rate=8, medianMs=40, maxMs=240))

    def test_right_excludes_release_from_intervals_and_reads_quiet_end_position(self):
        chunks = []
        for i in range(40):
            stamp = i * 50_000
            chunks.append(event(stamp, 3, 3, (-1)**i * 20000) +
                          event(stamp, 3, 4, 225 if i % 4 < 2 else 20) + event(stamp))
            chunks.append(event(stamp + 100, 3, 0) + event(stamp + 100))
        chunks.append(event(2_000_000, 3, 3, 0) + event(2_000_000))
        limits = {3: (-32768, 32767), 4: (0, 255)}
        def axis(fd, op, arg):
            self.assertEqual((fd, arg), (FD, bytes(24)))
            code = op - 0x80184540
            return struct.pack('6i', {3: -3277, 4: 128}[code], *limits[code], 0, 0, 0)
        with mock.patch.object(m.fcntl, "ioctl", side_effect=axis) as read:
            self.assertEqual(sample(*chunks, limits=limits),
                             dict(rate=20, medianMs=50, maxMs=50, restX=-10, restY=0.4))
            self.assertEqual(read.call_count, 2)
            with self.assertRaises(m._Unavailable):
                sample(*chunks, limits={3: (-32767, 32767), 4: (0, 255)})  # Calibration changed.

    def test_right_rejects_bad_calibration_or_inconclusive_motion(self):
        for value, low, high in ((0, 0, 0), (0, 10, -5), (0, -1, 1), (256, 0, 255),
                                 (100, 20, 200), (0, -128, 512)):
            with mock.patch.object(m.fcntl, "ioctl", return_value=struct.pack("6i", value, low, high, 0, 0, 0)), \
                    self.assertRaises(m._Unavailable):
                m._axis(FD, 3)
        for codes, amplitude in (((0, 1), 80), ((2, 5), 80), ((3,), 80), ((3, 4), 5), ((3, 4), 150)):
            chunks = [b"".join(event(t, 3, code, (-1)**i * amplitude) for code in codes) + event(t)
                      for i, t in enumerate(range(0, 2_000_000, 50_000))]
            with self.assertRaises(m._Unavailable):
                sample(*chunks, limits={3: (-100, 100), 4: (-100, 100)})

    def test_stationary_short_incomplete_or_disconnected_has_no_metrics(self):
        burst = (event(10, 3, 0) + event(10)) * 100
        for data in (event(20, 1, 304), burst, b"", b"x", event(0, 0, 3),
                     burst + event(1, 3, 1) + event(1)):
            with self.subTest(data=len(data)), self.assertRaises(m._Unavailable):
                sample(data)
        with self.assertRaises(m._Unavailable):
            sample(burst, status=select.POLLHUP | select.POLLIN)

    def test_reader_local_masks_only_no_grab_or_writes(self):
        calls = []
        buttons = (1 << 304) | (1 << 305)
        axes = 3

        def ioctl(fd, op, arg):
            self.assertEqual(fd, FD)
            if op == 0x80084502:
                return struct.pack("4H", 3, 101, 202, 1)
            if op == 0x80604521:
                return buttons.to_bytes(96, "little")
            if op == 0x80084523:
                return axes.to_bytes(8, "little")
            if op in (0x80184543, 0x80184544):
                return struct.pack("6i", 0, -100, 100, 0, 0, 0)
            if op == 0x400445a0:
                return self.assertEqual(arg, struct.pack("i", m.time.CLOCK_MONOTONIC))
            self.assertEqual(op, 0x40104593)
            kind, size, ptr = struct.unpack("IIQ", arg)
            calls.append((kind, size, ctypes.c_uint64.from_address(ptr).value if ptr else None))

        with mock.patch.object(m.fcntl, "ioctl", side_effect=ioctl):
            m._prepare(FD, PAD)
            with self.assertRaises(m._Unavailable):
                m._prepare(FD, dict(PAD, vendor=0))
            axes = 3 | (1 << 2) | (1 << 5)  # Z/RZ alone could be triggers.
            with self.assertRaises(m._Unavailable):
                m._prepare(FD, PAD, True)
            axes |= (1 << 3) | (1 << 4)
            self.assertEqual(m._prepare(FD, PAD, True), {3: (-100, 100), 4: (-100, 100)})
            buttons |= 1 << 30  # Keyboard-capable node
            with self.assertRaises(m._Unavailable):
                m._prepare(FD, PAD)
        self.assertEqual(calls, [(1, 0, None), (4, 0, None), (3, 8, 3),
                                 (1, 0, None), (4, 0, None), (3, 8, 24)])

    def test_rejects_non_kiosk_and_extra_arguments(self):
        with mock.patch.object(m, "measure", return_value=dict(ok=True)) as run:
            for uid, euid in ((0, 0), (1000, 0), (0, 1000), (1000, 1000)):
                with mock.patch.object(os, "getuid", return_value=uid), \
                        mock.patch.object(os, "geteuid", return_value=euid):
                    self.assertFalse(zocko_os.request(dict(action="pad-measure", path=PAD["path"]))["ok"])
                    self.assertEqual(zocko_os.request(dict(action="pad-measure"))["ok"], uid == euid == 1000)
                    for stick in ("rx", [3, 4], None, 1):
                        self.assertFalse(zocko_os.request(dict(action="pad-measure", stick=stick))["ok"])
                    self.assertEqual(zocko_os.request(dict(action="pad-measure", stick="right"))["ok"],
                                     uid == euid == 1000)
            self.assertEqual(run.call_args_list, [mock.call(right=False), mock.call(right=True)])

    def test_no_pad_bad_path_or_concurrent_request_never_opens_reader(self):
        with mock.patch.object(os, "open") as opened, \
                mock.patch.object(m, "_master", side_effect=[None, dict(PAD, path="/dev/input/event5x")]):
            with m._LOCK:
                self.assertFalse(m.measure()["ok"])
            self.assertFalse(m.measure()["ok"])
            self.assertFalse(m.measure()["ok"])
            opened.assert_not_called()

    def test_usb_interval_from_matched_interface_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            device = Path(tmp) / "1-3.2"
            interface = device / "1-3.2:1.0"
            source = interface / "0003:0065:00CA.0001/input/input8/event9"
            source.mkdir(parents=True)
            (device / "idVendor").write_text("0065")
            (device / "idProduct").write_text("00ca")

            def endpoint(folder, name, kind, value):
                path = folder / name
                path.mkdir(parents=True)
                (path / "type").write_text(kind)
                (path / "interval").write_text(value)
                return path / "interval"

            endpoint(device / "1-3.2:1.1", "ep_81", "Interrupt", "8ms")
            endpoint(interface, "ep_01", "Interrupt", "2ms")
            endpoint(interface, "ep_82", "Bulk", "4ms")
            self.assertIsNone(m._usb_interval(source, PAD))
            interval = endpoint(interface, "ep_8a", "Interrupt", "125us")
            self.assertEqual(m._usb_interval(source, PAD), .125)
            for changed in (dict(bus=5), dict(vendor=2), dict(product=3)):
                self.assertIsNone(m._usb_interval(source, dict(PAD, **changed)))
            for value in ("0ms", "1us", "10", "bad", "999999ms"):
                interval.write_text(value)
                self.assertIsNone(m._usb_interval(source, PAD))
            interval.write_text("4ms\n")
            self.assertEqual(m._usb_interval(source, PAD), 4)
            endpoint(interface, "ep_83", "Interrupt", "2ms")
            self.assertIsNone(m._usb_interval(source, PAD))

    def test_device_or_player_changed_and_close_on_failure(self):
        node = os.stat_result((stat.S_IFCHR, 1, 2, 0, 0, 0, 0, 0, 0, 0))
        prepare = self.enterContext(mock.patch.object(m, "_prepare"))
        self.enterContext(mock.patch.object(m, "_sample", return_value=dict(rate=105)))
        self.enterContext(mock.patch.object(Path, "lstat", return_value=node))
        source = self.enterContext(mock.patch.object(Path, "resolve"))
        opened = self.enterContext(mock.patch.object(os, "open", return_value=FD))
        closed = self.enterContext(mock.patch.object(os, "close"))
        self.enterContext(mock.patch.object(os, "fstat", return_value=node))
        snapshot = self.enterContext(mock.patch.object(m.player_slots, "snapshot"))
        player2 = dict(PAD, master=False, path="/dev/input/event1")
        for bus, path, link in ((3, "pci0000", "USB"), (5, "virtual/misc/uhid", "Bluetooth"),
                                (3, "virtual/input", "Virtuell")):
            source.return_value = Path("/sys/devices") / path / "input1/event9"
            snapshot.return_value = [player2, dict(PAD, bus=bus)]
            self.assertEqual(m.measure(), dict(ok=True, link=link, rate=105))
            opened.assert_called_with(Path(PAD["path"]), os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
        snapshot.side_effect = [[PAD], [dict(PAD, id="replaced")], [PAD]]
        self.assertFalse(m.measure()["ok"])
        prepare.side_effect = OSError("permission denied")
        self.assertFalse(m.measure()["ok"])
        self.assertEqual(closed.call_args_list, [mock.call(FD)] * 5)
        self.assertFalse(m._LOCK.locked())


if __name__ == "__main__":
    unittest.main()
