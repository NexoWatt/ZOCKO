"""Private temporary directories only. No real USB, user profiles or hardware."""
import ctypes
import errno
import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import measurement_copy as export


def sample(index=0, arch="arm64", n=600):
    key = f"20270101T120000Z-{index:016x}"
    name = "ASCHORBIT-" + key + ".json"
    step = (n - 2) // 4095 + 1
    frames = [[i, i * 33333, 33333, 832, 24, 1 if i < 280 else 2, 4]
              for i in [*range(1, n, step), n]]
    return dict(schema=2, lauf_id=key, datei=name, zeit_utc="2027-01-01T12:00:00Z",
                profil="Vergleich · 30 FPS", architektur=arch, szene="Arena", fassung="0.3.15",
                grafik="V3D" if arch == "arm64" else "Intel", vergleichslauf="Brandherz-15-832",
                lastprofil="Brandherz", bilder=n, sekunden=33333*n/1e6, fps=1e6/33333,
                p95_ms=33.333, p99_ms=33.333, bilder_mit_24=n, gegner=24, ausgabe_px=[1920,1080],
                system=dict(cpu_max_c=59.5, proben=1), sensordaten=[dict(cpu_c=55, ab_messbeginn_s=1)],
                spalten=export.COLUMNS, verlauf=frames, vollstaendige_bildfolge=len(frames) == n)


class Copy(unittest.TestCase):
    def setUp(self):
        self.addCleanup(os.umask, os.umask(0o077))  # Match the kiosk on any build host.
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(export, "USER", os.getuid()))
        self.history = self.home / ".local/share/ZOCKO/Aschorbit/Messungen"
        self.usb = self.home / "ASCHORBIT"
        self.pi = self.usb / "Pi5-ARM64"
        self.pc = self.usb / "AK1-PC-x86_64"
        self.usb.mkdir(mode=0o700)
        self.fd = os.open(self.usb, os.O_RDONLY | os.O_DIRECTORY)
        self.addCleanup(os.close, self.fd)

    def save(self, data):
        self.history.mkdir(parents=True, exist_ok=True)
        path = self.history / data["datei"]
        path.write_text(json.dumps(data, ensure_ascii=False))
        return path

    def sync(self, arch="aarch64"):
        return export.sync(self.fd, self.home, arch)

    def test_identical_source_files_on_both_devices_and_retries(self):
        self.assertEqual(self.sync(), dict(copied=0, existing=0, failed=0, skipped=0, limited=False))
        first = self.save(sample())
        original = first.read_bytes()
        (self.history.parent / "vela.json").write_text('{"save":"private"}')
        (self.history / "leistungstest.json").write_text("private")
        (self.history / ".tmp-xyz").mkdir()
        self.assertEqual(self.sync()["copied"], 1)
        self.assertEqual(self.sync()["existing"], 1)
        self.assertEqual(first.read_bytes(), original)
        self.assertEqual(self.sync("x86_64")["skipped"], 1)
        pc = self.save(sample(arch="x86_64"))
        self.assertEqual(self.sync("x86_64")["copied"], 1)
        self.assertEqual((self.pi / pc.name).read_bytes(), original)
        self.assertEqual((self.pc / pc.name).read_bytes(), pc.read_bytes())
        self.assertEqual(len(list(self.usb.rglob("*.json"))), 2)
        self.assertEqual(self.sync("other")["failed"], 1)

    def test_history_stride_and_schema(self):
        self.save(sample(n=9000))
        for i, bad in enumerate([{"schema": 1}, {"lauf_id": "other"}, {"verlauf": []},
                                 {"zeit_utc": "2027-02-29T12:00:00Z"}, {"fps": float("nan")},
                                 {"bilder": 30}, {"vollstaendige_bildfolge": False},
                                 {"spielstand": "private"}, {"system": {"token": "private"}}], 1):
            self.save({**sample(i), **bad})
        for i, data in enumerate([b'{"schema":2, "schema":2}', b'{"a":', b'\xff',
                                  b'[' * 5000, b'x' * (export.MAX_BYTES + 1)], 20):
            self.save(sample(i)).write_bytes(data)
        self.assertEqual(self.sync(), dict(copied=1, existing=0, failed=0, skipped=14, limited=False))
        self.assertEqual(len(list(self.pi.iterdir())), 1)

    def test_unrelated_sources_and_links_stay_local(self):
        link = self.save(sample())
        link.rename(self.home / "save")
        link.symlink_to(self.home / "save")
        os.link(self.save(sample(1)), self.home / "save2")
        os.mkfifo(self.history / sample(2)["datei"])
        (self.history / sample(3)["datei"]).mkdir()
        self.assertEqual(self.sync()["skipped"], 4)
        self.history.rename(self.home / "away")
        self.history.symlink_to(self.home / "away")
        self.assertGreater(self.sync()["failed"], 0)
        self.assertFalse(list(self.usb.iterdir()))

    def test_user_and_binding_are_verified(self):
        report = self.save(sample())
        report.chmod(0o666)
        self.assertEqual(self.sync()["skipped"], 1)
        report.chmod(0o600)
        with patch.object(export, "USER", -1):
            self.assertEqual(self.sync()["failed"], 1)
        original = export.usb_games._mount_id
        self.pi.mkdir()
        def mount(fd):
            if os.path.samestat(os.fstat(fd), self.pi.stat()):
                return b"other"
            return original(fd)
        with patch.object(export.usb_games, "_mount_id", mount):
            self.assertEqual(self.sync()["failed"], 1)
        self.assertFalse(list(self.pi.iterdir()))

    def test_foreign_target_and_no_replace(self):
        report = self.save(sample())
        self.pi.symlink_to(self.home)
        self.assertGreater(self.sync()["failed"], 0)
        self.assertFalse((self.home / report.name).exists())
        self.pi.unlink()
        self.pi.mkdir()
        target = self.pi / report.name
        target.symlink_to(self.home / "other")
        self.assertGreater(self.sync()["failed"], 0)
        self.assertFalse((self.home / "other").exists())
        target.unlink()
        target.write_bytes(b"old")
        self.assertEqual(self.sync()["failed"], 1)
        self.assertEqual(target.read_bytes(), b"old")
        target.unlink()
        publish = export._publish

        def race(*args):
            target.write_bytes(b"other writer")
            publish(*args)

        with patch.object(export, "_publish", race):
            self.assertEqual(self.sync()["failed"], 1)
        self.assertEqual(target.read_bytes(), b"other writer")
        self.assertEqual(list(self.pi.iterdir()), [target])

    def test_full_media_and_missing_stick_do_not_destroy_source(self):
        report = self.save(sample())
        raw = report.read_bytes()
        self.pi.mkdir()
        for code in (errno.ENOSPC, errno.EIO, errno.EROFS):
            with patch.object(os, "fsync", side_effect=OSError(code, "USB")):
                self.assertEqual(self.sync()["failed"], 1)
            self.assertFalse(list(self.pi.iterdir()))
            self.assertEqual(report.read_bytes(), raw)
        self.assertEqual(export.sync(-1, self.home, "aarch64")["failed"], 1)
        self.assertEqual(self.sync()["copied"], 1)

    def test_latest_only_bounded_and_no_pruning(self):
        for i in range(export.LIMIT + 2):
            self.save(sample(i, n=20))
        self.assertEqual(self.sync(), dict(copied=export.LIMIT, existing=0, failed=0,
                                           skipped=0, limited=True))
        self.assertFalse((self.pi / sample(0)["datei"]).exists())
        self.assertTrue((self.pi / sample(export.LIMIT + 1)["datei"]).exists())
        self.save(sample(100))
        self.assertEqual(self.sync()["copied"], 1)
        self.assertEqual(len(list(self.pi.iterdir())), export.LIMIT + 1)
        with patch.object(export, "MAX_SCAN", 2):
            self.assertTrue(self.sync()["limited"])

    def test_incremental_scan_only_reads_new_files(self):
        for i in range(export.LIMIT + 3):
            self.save(sample(i, n=20))
        seen = set()

        def run():
            return export.sync(self.fd, self.home, "aarch64", seen=seen)

        self.assertEqual(run()["copied"], export.LIMIT)
        self.assertEqual(len(seen), export.LIMIT + 3)
        with patch.object(export, "_read", wraps=export._read) as read:
            self.assertEqual(run()["copied"], 0)
            read.assert_not_called()
            self.save(sample(300)).write_bytes(b"bad")
            new = self.save(sample(400))
            result = run()
            self.assertEqual((result["copied"], result["skipped"]), (1, 1))
            self.assertTrue(all(call.args[-1] in (new.name, sample(300)["datei"])
                                for call in read.call_args_list))
            read.reset_mock()
            self.assertEqual(run()["copied"], 0)
            read.assert_not_called()
        (self.pi / new.name).unlink()
        self.assertEqual(run()["copied"], 0)
        self.assertEqual(self.sync()["copied"], 1)

    @unittest.skipUnless(os.uname().machine in export.DEVICES, "only supported Linux targets")
    def test_libc_without_renameat2_wrapper(self):
        report = self.save(sample())
        shim = SimpleNamespace(syscall=ctypes.CDLL(None, use_errno=True).syscall)
        with patch.object(ctypes, "CDLL", return_value=shim):
            self.assertEqual(self.sync()["copied"], 1)
        self.assertEqual(report.read_bytes(), (self.pi / report.name).read_bytes())


if __name__ == "__main__":
    unittest.main()
