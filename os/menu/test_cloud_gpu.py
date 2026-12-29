"""Simulated sysfs only. No test touches a machine's frequency controls."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import boost
import cloud_gpu as gpu


class DevfreqTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = self.root = Path(directory.name)
        self.enterContext(patch.multiple(gpu, DEVFREQ=root/"devfreq", RECORD=root/"record"))
        self.board = self.enterContext(patch.object(boost, "pi5", return_value=True))
        gpu.DEVFREQ.mkdir()
        parent = root/"platform/1002000000.gpu"
        parent.mkdir(parents=True)
        (parent/"driver").symlink_to(root/"drivers/v3d")
        self.render = root/"renderD128"
        self.render.mkdir()
        (self.render/"device").symlink_to(parent)
        node = self.node = parent/"devfreq/1002000000.gpu"
        node.mkdir(parents=True)
        (gpu.DEVFREQ/node.name).symlink_to(node)
        (node/"device").symlink_to(parent)
        self.entries = dict(governor="simple_ondemand", polling_interval="100",
                            available_frequencies="800000000 600000000 500000000",
                            min_freq="500000000", max_freq="800000000")
        for key, value in self.entries.items():
            (node/key).write_text(value+"\n")
        self.poll = node/"polling_interval"

    def test_confirmed_interval_and_restart(self):
        self.assertEqual(gpu.enable(self.render), 16)
        self.assertEqual(self.poll.read_text(), "16\n")
        self.assertTrue(gpu.RECORD.exists())
        self.assertIsNone(gpu.enable(self.render))
        for key, value in self.entries.items():
            if key != "polling_interval":
                self.assertEqual((self.node/key).read_text(), value+"\n")
        # No process-local state. Restore even if a thermal cap has since changed.
        (self.node/"max_freq").write_text("500000000")
        gpu.restore()
        gpu.restore()
        self.assertEqual(self.poll.read_text(), "100\n")
        self.assertFalse(gpu.RECORD.exists())

    def test_absent_foreign_or_ambiguous_gpu(self):
        self.assertIsNone(gpu.enable(None))
        self.board.return_value = False
        self.assertIsNone(gpu.enable(self.render))
        self.board.return_value = True
        other = self.root/"renderD129"
        (other/"device").mkdir(parents=True)
        self.assertIsNone(gpu.enable(other))
        alias = gpu.DEVFREQ/"second"
        alias.symlink_to(self.node)
        self.assertIsNone(gpu.enable(self.render))
        alias.unlink()
        driver = self.node/"device/driver"
        driver.unlink()
        driver.symlink_to(self.root/"drivers/vc4")
        self.assertIsNone(gpu.enable(self.render))
        (gpu.DEVFREQ/self.node.name).unlink()
        gpu.DEVFREQ.rmdir()
        self.assertIsNone(gpu.enable(self.render))
        self.assertEqual(self.poll.read_text(), "100\n")
        self.assertFalse(gpu.RECORD.exists())

    def test_no_writes_without_usable_dynamic_policy(self):
        with patch.object(gpu, "_set") as change:
            for name, values in [
                ("polling_interval", ["0", "16", "10", "-1", "2147483648", "16 ms"]),
                ("governor", ["performance", "powersave", "userspace", "passive"]),
                ("max_freq", ["500000000", "599999999", "", "auto"]),
                ("min_freq", ["800000000", "0"]),
                ("available_frequencies", ["", "600000000 600000000", "500000000 600000000 x"])
            ]:
                for value in values:
                    (self.node/name).write_text(value)
                    self.assertIsNone(gpu.enable(self.render), (name, value))
                (self.node/name).unlink()
                self.assertIsNone(gpu.enable(self.render))
                (self.node/name).write_text(self.entries[name])
            change.assert_not_called()
        self.assertFalse(gpu.RECORD.exists())

    def test_external_change_and_device_replacement(self):
        for what in ("interval", "governor", "replacement"):
            self.poll.write_text("100")
            (self.node/"governor").write_text("simple_ondemand")
            self.assertEqual(gpu.enable(self.render), 16)
            if what == "interval":
                self.poll.write_text("25")
            elif what == "governor":
                (self.node/"governor").write_text("userspace")
            else:
                self.node.rename(self.node.with_name("old"))
                self.node.mkdir()
                (self.node/"device").symlink_to(self.render/"device")
                self.poll.write_text("16")
            with patch.object(gpu, "_set") as change:
                gpu.restore()
                change.assert_not_called()
            self.assertFalse(gpu.RECORD.exists())

    def test_failed_or_ignored_write_and_retry(self):
        with patch.object(gpu.os, "write", return_value=3):
            # Kernel accepted the write but did not change the live setting.
            # A regular fixture file truncates on open. Emulate sysfs readback.
            with patch.object(gpu, "_interval", return_value=100):
                self.assertIsNone(gpu.enable(self.render))
        self.assertFalse(gpu.RECORD.exists())
        self.poll.write_text("100")
        self.assertEqual(gpu.enable(self.render), 16)
        with patch.object(gpu, "_set", side_effect=OSError):
            with self.assertRaises(OSError):
                gpu.restore()
        self.assertTrue(gpu.RECORD.exists())
        gpu.restore()
        self.assertEqual(self.poll.read_text(), "100\n")

    def test_journal_before_sysfs_and_invalid_record(self):
        with patch("cloud_boost.remember", side_effect=OSError):
            self.assertIsNone(gpu.enable(self.render))
        for bad in (b"../../etc", b"1 2 0", b"1 2 16", b"1 2 4294967296", b"1 2 50\n0"):
            gpu.RECORD.write_bytes(bad)
            with self.assertRaises(OSError):
                gpu.restore()
        self.assertEqual(self.poll.read_text(), "100\n")

    def test_external_change_during_journal_write(self):
        def intervene(record, value):
            record.write_text(value)
            self.poll.write_text("30\n")
        with patch("cloud_boost.remember", side_effect=intervene):
            self.assertIsNone(gpu.enable(self.render))
        gpu.restore()
        self.assertEqual(self.poll.read_text(), "30\n")
        self.assertFalse(gpu.RECORD.exists())


if __name__ == "__main__":
    unittest.main()
