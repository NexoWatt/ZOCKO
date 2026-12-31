"""Exercise the fixed Pi diagnostic queries without opening a device."""
from pathlib import Path
import os
import stat
import struct
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pi_throttled


class FirmwareStatus(unittest.TestCase):
    def setUp(self):
        self.open = self.enterContext(patch.object(os, "open", return_value=91))
        self.close = self.enterContext(patch.object(os, "close"))
        self.info = self.enterContext(patch.object(os, "fstat")).return_value
        self.info.st_mode = stat.S_IFCHR
        self.ioctl = self.enterContext(patch.object(pi_throttled.fcntl, "ioctl", side_effect=self.reply))
        self.text = b"throttled=0x50001"
        self.command = b"get_throttled"
        self.corrupt = {}

    def reply(self, fd, op, packet, mutate):
        self.assertEqual((fd, op, mutate), (91, 0xC0086400, True))
        self.assertEqual(struct.unpack_from("<6I", packet), (4124, 0, 0x30080, 4100, 0, 0))
        self.assertEqual(packet[24:], self.command.ljust(4100, b"\0"))
        struct.pack_into("<I", packet, 4, 0x80000000)
        struct.pack_into("<I", packet, 16, 0x80000000 | (5 + len(self.text)))
        packet[24:-4] = self.text.ljust(4096, b"\0")
        for word, value in self.corrupt.items():
            struct.pack_into("<I", packet, 4 * word, value)
        return 0

    def test_exact_command_on_restricted_device(self):
        self.assertEqual(pi_throttled.read(), 0x50001)
        self.open.assert_called_once_with("/dev/vcio_gencmd", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        self.close.assert_called_once_with(91)
        with self.assertRaises(TypeError):
            pi_throttled.read("get_throttled")
        self.ioctl.assert_called_once()

    def test_original_device_if_restricted_node_absent(self):
        self.open.side_effect = [FileNotFoundError, 91]
        self.assertEqual(pi_throttled.read(), 0x50001)
        self.assertEqual([c.args[0] for c in self.open.call_args_list], ["/dev/vcio_gencmd", "/dev/vcio"])
        self.close.assert_called_once_with(91)

    def test_fixed_clock_commands_and_units(self):
        for cmd, read, raw, expected in (
            (b"arm", pi_throttled.arm_mhz, b"frequency(0)=2400023808", 2400),
            (b"v3d", pi_throttled.v3d_mhz, b"frequency(0)=500004288\n", 500),
            (b"arm", pi_throttled.arm_mhz, b"frequency(48)=2799810000\r\n", 2799.8),
            (b"v3d", pi_throttled.v3d_mhz, b"frequency(46)=1050000000", 1050),
        ):
            with self.subTest(cmd=cmd, raw=raw):
                self.command = b"measure_clock " + cmd
                self.text = raw
                self.assertEqual(read(), expected)
                with self.assertRaises(TypeError):
                    read("other")
        self.assertEqual(self.ioctl.call_count, 4)

    def test_no_assumed_clock_on_invalid_replies(self):
        self.command = b"measure_clock v3d"
        for raw in (b"", b"frequency(0)=0", b"frequency(0)=-12345678", b"frequency(0)=1000",
                    b"frequency(0)=2000000001", b"frequency(0)=1050000000\0extra",
                    b"frequency(0)=1050000000\ntrailer", b"throttled=0x0", b"1050 MHz"):
            self.text = raw
            with self.subTest(raw=raw):
                self.assertIsNone(pi_throttled.v3d_mhz())
        self.command = b"measure_clock arm"
        self.text = b"frequency(0)=4000000001"
        self.assertIsNone(pi_throttled.arm_mhz())
        self.text = b"frequency(0)=2400000000"
        self.corrupt = {5: 1}
        self.assertIsNone(pi_throttled.arm_mhz())

    def test_accepted_status_including_zero_and_all_warning_bits(self):
        for raw, value in ((b"throttled=0x0", 0), (b"throttled=0xF000F\n", 0xF000F),
                           (b"throttled=0xffffffff\r\n", 0xffffffff)):
            self.text = raw
            self.assertEqual(pi_throttled.read(), value)
        self.corrupt = {4: 0x80000000 | 4100}
        self.assertEqual(pi_throttled.read(), 0xffffffff)

    def test_malformed_or_truncated_response_cannot_report_safe(self):
        self.text = b"throttled=0x0"
        for word, value in ((0, 4096), (1, 0x80000001), (2, 0x30046), (3, 0), (4, 4100),
                            (4, 0x80000004), (4, 0x80000000 | 4101), (5, 1), (-1, 3)):
            self.corrupt = {word: value}
            with self.subTest(word=word, value=value):
                self.assertIsNone(pi_throttled.read())
        self.corrupt = {}
        for raw in (b"", b"get_throttled", b"error=0x0", b"throttled=0x", b"throttled=0xedg",
                    b"throttled=0x000000000", b"throttled=0x0\nwarning",
                    b"throttled=0x0\0throttled=0x1", b"x" * 4096):
            self.text = raw
            self.assertIsNone(pi_throttled.read())

    def test_device_errors_return_unknown_without_permission_fallback(self):
        self.open.side_effect = PermissionError
        self.assertIsNone(pi_throttled.read())
        self.open.assert_called_once()
        self.open.side_effect = None
        self.info.st_mode = stat.S_IFREG
        self.assertIsNone(pi_throttled.read())
        self.ioctl.assert_not_called()
        self.info.st_mode = stat.S_IFCHR
        self.ioctl.side_effect = OSError
        self.assertIsNone(pi_throttled.read())
        self.assertEqual(self.close.call_count, 2)


if __name__ == "__main__":
    unittest.main()
