"""Synthetic low-memory signals and temporary files. No system settings changed."""
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import cloud_memory as memory


class MemoryTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.multiple(memory, PROC=root/"proc", BASE=root/"share"))
        self.mem = memory.Memory()
        self.info = memory.PROC/"meminfo"
        self.psi = memory.PROC/"pressure/memory"
        self.psi.parent.mkdir(parents=True)
        self.low()

    def low(self, available=128):
        self.info.write_text(f"MemTotal: 2097152 kB\nMemAvailable: {available * 1024} kB\n")

    def sample(self, at, stalls):
        self.psi.write_text(f"some avg10=9.30 avg60=2.50 avg300=0.51 total={stalls}\n"
                            "full avg10=0.00 avg60=0.00 avg300=0.00 total=0\n")
        return self.mem.sample(at)

    def vmstat(self, at, stalls, scanned, dma=5):
        (memory.PROC/"vmstat").write_text(
            f"allocstall_dma {dma}\nallocstall_normal {stalls}\nallocstall_movable 0\n"
            f"pgscan_direct {scanned}\npgscan_direct_throttle {at}\npgscan_kswapd {at * 5000}\n")
        return self.mem.sample(at)

    def test_no_psi_requires_new_allocation_stalls_and_direct_scans(self):
        with patch.object(memory, "_hint", return_value=True) as hint:
            self.assertFalse(self.vmstat(0, 100, 80000))   # boot totals
            self.assertFalse(self.vmstat(4, 100, 80000))   # kswapd only
            self.assertFalse(self.vmstat(8, 100, 90000))   # scans alone
            self.assertFalse(self.vmstat(12, 101, 90000))  # allocstall alone
            self.assertFalse(self.vmstat(16, 102, 91023))  # below 256 pages/s
            hint.assert_not_called()
            self.assertTrue(self.vmstat(20, 102, 92047, dma=6))
            self.assertTrue(self.mem.sample(24))
            hint.assert_called_once_with()
            self.mem.reset()
            self.assertFalse(self.vmstat(28, 200, 190000))

    def test_reclaim_restarts_baseline_on_zone_reset_bad_sample_gap_or_recovery(self):
        with patch.object(memory, "_hint") as hint:
            self.assertFalse(self.vmstat(0, 1, 2000))
            self.assertFalse(self.vmstat(4, 20, 4000, dma=0))  # negative delta in one zone
            self.assertFalse(self.vmstat(8, 30, 0))
            self.assertFalse(self.vmstat(20, 40, 10000))       # stale
            self.low(700)
            self.assertFalse(self.vmstat(24, 50, 20000))
            self.low()
            self.assertFalse(self.vmstat(28, 60, 30000))
            path = memory.PROC/"vmstat"
            for value in (None, "pgscan_direct 200000", "allocstall_normal 99",
                          "allocstall_normal 99\npgscan_direct 200000\nallocstall_normal 100",
                          "allocstall_normal -2\npgscan_direct 200000",
                          f"allocstall_normal 99\npgscan_direct {1 << 64}"):
                with self.subTest(value=value):
                    self.mem.reset()
                    self.assertFalse(self.vmstat(0, 1, 0))
                    if value is None:
                        path.unlink()
                    else:
                        path.write_text(value)
                    self.assertFalse(self.mem.sample(4))
                    self.assertFalse(self.vmstat(8, 10, 5000))
            hint.assert_not_called()

    def test_psi_has_priority_and_sources_do_not_mix(self):
        with patch.object(memory, "_hint", return_value=True) as hint:
            self.assertFalse(self.vmstat(0, 1, 1000))
            self.assertFalse(self.sample(4, 1000000))
            self.assertFalse(self.vmstat(8, 10, 10000))  # available PSI unchanged
            self.psi.unlink()
            self.assertFalse(self.vmstat(12, 20, 20000))
            self.assertFalse(self.sample(16, 2000000))
            hint.assert_not_called()
            self.assertTrue(self.sample(20, 2080000))
            hint.assert_called_once_with()

    def test_only_recent_stalls_with_continuously_low_headroom(self):
        with patch.object(memory, "_hint", return_value=True) as hint:
            for when, total in ((0, 1000000), (4, 1079999), (8, 0), (12, 5000000), (24, 6000000)):
                self.assertFalse(self.sample(when, total))
            self.low(300)
            self.assertFalse(self.sample(28, 7000000))
            self.low()
            self.assertFalse(self.sample(32, 8000000))
            hint.assert_not_called()
            self.assertTrue(self.sample(36, 8080000))
            self.psi.unlink()
            self.assertTrue(self.mem.sample(40))
            hint.assert_called_once_with()
            self.mem.reset()
            self.assertFalse(self.mem.sample(44))
            self.assertFalse(self.sample(48, 9080000))

    def test_missing_or_malformed_counters_break_continuity(self):
        with patch.object(memory, "_hint") as hint:
            for file, value in ((self.psi, None), (self.psi, "some total=5000000"),
                                (self.info, "MemAvailable: 0 kB"), (self.info, "MemTotal: 0 kB")):
                self.low()
                self.sample(0, 0)
                if value is None:
                    file.unlink()
                else:
                    file.write_text(value)
                self.assertFalse(self.mem.sample(4))
                self.low()
                self.assertFalse(self.sample(8, 800000))
            hint.assert_not_called()

    def mount(self, filesystem="squashfs"):
        device = os.stat("/").st_dev
        path = memory.PROC/"self/mountinfo"
        path.parent.mkdir(exist_ok=True)
        path.write_text(f"91 1 {os.major(device)}:{os.minor(device)} / / ro - {filesystem} /dev/root ro\n")
        return device

    def test_only_regular_read_only_assets_on_boot_device(self):
        device = self.mount()
        for item in memory.ASSETS:
            path = memory.BASE/item
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"a"*4096)
        cue = memory.BASE/"intro/start.wav"
        cue.unlink()
        cue.symlink_to(memory.BASE/"web/index.html")
        real = os.fstat
        def metadata(fd):
            return SimpleNamespace(st_mode=real(fd).st_mode, st_dev=device, st_uid=0, st_size=4096)
        with patch.object(os, "posix_fadvise") as advise, patch.object(os, "fstat", side_effect=metadata), \
                patch.object(os, "fstatvfs", return_value=SimpleNamespace(f_flag=os.ST_RDONLY)):
            self.assertFalse(self.sample(0, 0))
            self.assertTrue(self.sample(4, 90000))
            self.assertEqual(advise.call_count, 2)
            for call in advise.call_args_list:
                self.assertEqual(call.args[1:], (0, 4096, os.POSIX_FADV_DONTNEED))
                with self.assertRaises(OSError):
                    real(call.args[0])
            self.assertTrue(self.sample(8, 180000))
            self.assertEqual(advise.call_count, 2)
            self.mem.reset()
            advise.side_effect = OSError("unsupported")
            self.assertFalse(self.sample(12, 0))
            self.assertFalse(self.sample(16, 200000))
            self.assertFalse(self.sample(20, 400000))
            self.assertEqual(advise.call_count, 4)

    def test_wrong_mount_file_type_owner_or_device_never_get_a_hint(self):
        path = memory.BASE/"web/index.html"
        path.parent.mkdir(parents=True)
        path.touch()
        device = self.mount("ext4")
        with patch.object(os, "posix_fadvise") as advise, patch.object(os, "fstat") as info, \
                patch.object(os, "fstatvfs") as vfs:
            self.assertFalse(memory._hint())
            info.assert_not_called()
            self.mount()
            for mode, uid, dev, flags in ((0o040755, 0, device, os.ST_RDONLY),
                                          (0o100644, 1000, device, os.ST_RDONLY),
                                          (0o100644, 0, device+1, os.ST_RDONLY),
                                          (0o100644, 0, device, 0)):
                info.return_value = SimpleNamespace(st_mode=mode, st_uid=uid, st_dev=dev, st_size=4096)
                vfs.return_value.f_flag = flags
                self.assertFalse(memory._hint())
            advise.assert_not_called()


if __name__ == "__main__":
    unittest.main()
