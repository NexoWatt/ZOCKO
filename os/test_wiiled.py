"""Simulate Linux HID/input and LED class links without root or hardware."""
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).parent / "bin"))
import wiiled


class WiiLights(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.enterContext(patch.object(wiiled, "_SYS", self.root))
        self.driver = self.root / "bus/hid/drivers/wiimote"
        self.driver.mkdir(parents=True)
        for directory in ("class/input", "class/leds"):
            (self.root / directory).mkdir(parents=True)
        self.one = self.remote("0306", 12)
        self.two = self.remote("0330", 27)

    def remote(self, product, number, bus="0005"):
        pro = product == "2009"
        driver = self.driver.parent / "nintendo" if pro else self.driver
        driver.mkdir(exist_ok=True)
        parent = "virtual/misc/uhid" if bus == "0005" else "pci/usb1/1-1/1-1:1.0"
        hid = self.root / "devices" / parent / f"{bus}:057E:{product}.{number:04X}"
        source = hid / f"input/input{number}"
        node = source / f"event{number}"
        node.mkdir(parents=True)
        (hid / "driver").symlink_to(driver)
        (self.root / "class/input" / node.name).symlink_to(node)
        (source / "name").write_text("Pro Controller\n" if pro else "Nintendo Wii Remote\n")
        if pro:
            (source / "capabilities").mkdir()
            keys = sum(1 << (code - 256) for code in (304, 305, 307, 308, 316))
            (source / "capabilities/key").write_text(f"{keys:x} 0 0 0 0\n")
        (source / "id").mkdir()
        for key, value in (("bustype", bus), ("vendor", "057e"), ("product", product)):
            (source / "id" / key).write_text(value + "\n")
        paths = []
        for i in range(4):
            suffix = f"green:player-{i+1}" if pro else f"blue:p{i}"
            led = hid / "leds" / f"{hid.name}:{suffix}"
            led.mkdir(parents=True)
            (self.root / "class/leds" / led.name).symlink_to(led)
            (led / "max_brightness").write_text("1\n")
            paths.append(led / "brightness")
            paths[-1].write_text("1\n" if i == 0 else "0\n")
            paths[-1].chmod(0o644)
        return SimpleNamespace(event="/dev/input/" + node.name, source=source, hid=hid, paths=paths)

    def test_player_number_is_one_based_and_remotes_are_independent(self):
        for slot in (4, 2, 1, 3):
            self.assertTrue(wiiled.set_player(self.two.event, slot))
            self.assertEqual([int(path.read_text()) for path in self.two.paths],
                             [int(i == slot) for i in range(1, 5)])
        self.assertEqual([int(path.read_text()) for path in self.one.paths], [1, 0, 0, 0])

    def test_skip_redundant_writes_and_accept_kernel_led_full(self):
        self.one.paths[0].write_text("255\n")
        with patch.object(os, "write", side_effect=AssertionError):
            self.assertTrue(wiiled.set_player(self.one.event, 1))

    def test_switch_players_count_on_bluetooth_and_usb_and_reserve(self):
        first = self.remote("2009", 10)
        second = self.remote("2009", 11, "0003")
        (second.source / "name").write_text("GGiking Wireless Pro Controller\n")
        self.assertTrue(wiiled.set_player(first.event, 2))
        for slot in (3, 4, 0, 1, 2):
            self.assertTrue(wiiled.set_player(second.event, slot))
            self.assertEqual([int(p.read_text()) for p in second.paths], [1] * slot + [0] * (4 - slot))
            self.assertEqual([int(p.read_text()) for p in first.paths], [1, 1, 0, 0])
        with patch.object(os, "write", side_effect=AssertionError):
            self.assertTrue(wiiled.set_player(second.event, 2))

    def test_switch_grant_never_includes_home_trigger_sensor_or_other_drivers(self):
        pad = self.remote("2009", 70)
        home = pad.hid / "leds" / f"{pad.hid.name}:blue:player-5"
        home.mkdir()
        extras = [home / "brightness", pad.paths[0].parent / "trigger"]
        for path in extras:
            path.write_text("0\n")
            path.chmod(0o644)
        with patch.object(os, "geteuid", return_value=0), \
             patch("grp.getgrnam", return_value=SimpleNamespace(gr_gid=1000)), \
             patch.object(os, "fchown") as owner:
            self.assertTrue(wiiled._grant(pad.event))
            self.assertTrue(wiiled.set_player(pad.event, 4))
            for path in pad.paths:
                self.assertEqual(path.stat().st_mode & 0o777, 0o660)
            for path in extras:
                self.assertEqual(path.stat().st_mode & 0o777, 0o644)
                self.assertEqual(path.read_text(), "0\n")
            for field, value in (("name", "Pro Controller (IMU)"), ("capabilities/key", "0"),
                                 ("id/bustype", "0003"), ("id/product", "2006"), ("id/vendor", "045e")):
                path = pad.source / field
                original = path.read_text()
                path.write_text(value)
                self.assertFalse(wiiled._grant(pad.event))
                self.assertFalse(wiiled.set_player(pad.event, 1))
                path.write_text(original)
            (pad.hid / "driver").unlink()
            (pad.hid / "driver").symlink_to(self.driver)
            self.assertFalse(wiiled._grant(pad.event))
            self.assertFalse(wiiled.set_player(pad.event, 1))
            self.assertEqual(owner.call_count, 4)

    def test_switch_worker_rejects_recycled_event_number(self):
        pad = self.remote("2009", 23)
        lstat = os.lstat

        def fake(path, *args, **kwargs):
            if path == pad.event:
                return SimpleNamespace(st_dev=1, st_ino=44, st_rdev=2)
            return lstat(path, *args, **kwargs)

        with patch.object(os, "lstat", fake):
            self.assertFalse(wiiled.set_player(pad.event, 4, node=(1, 42, 2)))
            self.assertFalse(wiiled.set_player(pad.event, 4, node=(1, 44, 2), joined=22))
            self.assertEqual([int(p.read_text()) for p in pad.paths], [1, 0, 0, 0])
            self.assertTrue(wiiled.set_player(pad.event, 2, node=(1, 44, 2), joined=23))
            self.assertEqual([int(p.read_text()) for p in pad.paths], [1, 1, 0, 0])

    def test_wireless_worker_sends_even_if_kernel_cached_the_same_pattern(self):
        wireless = self.remote("2009", 30)
        wired = self.remote("2009", 31, "0003")
        lstat = os.lstat

        def fake(path, *args, **kwargs):
            if path in (wireless.event, wired.event):
                return SimpleNamespace(st_dev=1, st_ino=44, st_rdev=2)
            return lstat(path, *args, **kwargs)

        node = (1, 44, 2)
        with patch.object(os, "lstat", fake), patch.object(os, "write", wraps=os.write) as write:
            self.assertTrue(wiiled.set_player(wired.event, 1, node=node))
            self.assertTrue(wiiled.set_player(wireless.event, 1))
            write.assert_not_called()
            for slot in (1, 2, 2):
                self.assertTrue(wiiled.set_player(wireless.event, slot, node=node))
                self.assertEqual(write.call_count, 1)
                self.assertEqual(write.call_args.args[1], b"1\n")
                self.assertEqual([int(p.read_text()) for p in wireless.paths], [1] * slot + [0] * (4 - slot))
                write.reset_mock()
            self.assertTrue(wiiled.set_player(wireless.event, 0, node=node))
            write.reset_mock()
            self.assertTrue(wiiled.set_player(wireless.event, 0, node=node))
            write.assert_not_called()

    def test_reject_bad_slot_and_input_path(self):
        for slot in (True, 0, 5, "1", 1.5, None):
            self.assertFalse(wiiled.set_player(self.one.event, slot))
        for path in ("/dev/input/event12/../event27", "event12", "/tmp/event12",
                     "/dev/input/event12\n", "/dev/input/event99"):
            self.assertFalse(wiiled.set_player(path, 1))

    def test_extensions_fake_input_and_non_wiimote_driver_rejected(self):
        for field, value in (("name", "Nintendo Wii Remote Nunchuk"), ("id/bustype", "0003"),
                             ("id/vendor", "045e"), ("id/product", "0330")):
            path = self.one.source / field
            original = path.read_text()
            path.write_text(value)
            self.assertFalse(wiiled.set_player(self.one.event, 2))
            path.write_text(original)
        (self.one.hid / "driver").unlink()
        (self.one.hid / "driver").symlink_to(self.driver.parent)
        self.assertFalse(wiiled.set_player(self.one.event, 2))

    def test_full_set_required_before_any_write(self):
        self.one.paths[-1].unlink()
        self.assertFalse(wiiled.set_player(self.one.event, 2))
        self.assertEqual(self.one.paths[0].read_text(), "1\n")
        self.assertEqual(self.one.paths[1].read_text(), "0\n")
        with patch.object(os, "write", side_effect=OSError("unplugged")):
            self.assertFalse(wiiled.set_player(self.two.event, 3))

    def test_grant_applies_only_to_selected_brightness_files(self):
        with patch.object(os, "geteuid", return_value=0), \
             patch("grp.getgrnam", return_value=SimpleNamespace(gr_gid=1000)) as group, \
             patch.object(os, "fchown") as owner:
            self.assertTrue(wiiled._grant(self.one.event))
            group.assert_called_once_with("zocko")
            self.assertEqual([c.args[1:] for c in owner.call_args_list], [(0, 1000)] * 4)
        for path in self.one.paths:
            self.assertEqual(path.stat().st_mode & 0o777, 0o660)
            self.assertFalse((path.parent / "max_brightness").stat().st_mode & 0o020)
        for path in self.two.paths:
            self.assertEqual(path.stat().st_mode & 0o777, 0o644)

    def test_grant_and_writes_reject_redirected_brightness_or_class_link(self):
        last = self.one.paths[-1]
        last.unlink()
        last.symlink_to(self.two.paths[-1])
        with patch.object(os, "geteuid", return_value=0), \
             patch("grp.getgrnam", return_value=SimpleNamespace(gr_gid=1000)), \
             patch.object(os, "fchown", side_effect=AssertionError):
            self.assertFalse(wiiled._grant(self.one.event))
        self.assertFalse(wiiled.set_player(self.one.event, 4))
        alias = self.root / "class/leds" / self.two.paths[0].parent.name
        alias.unlink()
        alias.symlink_to(self.one.paths[0].parent)
        self.assertFalse(wiiled.set_player(self.two.event, 1))

    def test_permission_lag_is_retryable(self):
        with patch.object(os, "open", side_effect=PermissionError):
            self.assertFalse(wiiled.set_player(self.one.event, 2))
        with patch.object(os, "geteuid", return_value=1000):
            self.assertFalse(wiiled._grant(self.one.event))
        self.assertTrue(wiiled.set_player(self.one.event, 2))


if __name__ == "__main__":
    unittest.main()
