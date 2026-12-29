"""Offline tests. Never download an image or invoke a real privileged command."""
from contextlib import contextmanager
import hashlib
import io
import os
from pathlib import Path
import stat
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
import zipfile

import android_host as host


STATUS = {"action": "droid-status"}
INSTALL = {"action": "droid-install", "confirm": "yes"}
START = {"action": "droid-start"}
STOP = {"action": "droid-stop", "confirm": "yes"}


def package(name, content, mode=stat.S_IFREG, extra=False):
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as archive:
        info = zipfile.ZipInfo(name)
        info.external_attr = (mode | 0o644) << 16
        archive.writestr(info, content, compress_type=zipfile.ZIP_DEFLATED)
        if extra:
            archive.writestr("other", b"unexpected")
    return data.getvalue()


class HostTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.base = self.root / "waydroid"
        self.base.mkdir()
        self.link = self.root / "preinstalled"
        self.link.symlink_to(self.base / "images")
        self.host = host.Host()
        self.guards = 0
        self.updates = SimpleNamespace(busy=False, ok=True, transfer_guard=self.guard)
        self.archives = {}
        images = []
        for image in host.IMAGES:
            raw = image.name.encode() * 256
            data = package(image.name + ".img", raw)
            self.archives[image.path] = data
            images.append(image._replace(sha256=hashlib.sha256(data).hexdigest(),
                                         size=len(data), unpacked=len(raw)))
        self.patch("DATA", self.root)
        self.patch("WORK", self.base)
        self.patch("ROOT", os.getuid())
        self.patch("PREINSTALLED", self.link)
        self.patch("OTHER_IMAGES", self.root / "etc-images")
        self.patch("IMAGES", images)
        self.patch("available", Mock(return_value=True))
        self.patch("free", Mock(return_value=10000 * host.MIB))
        self.patch("run", Mock(side_effect=self.command))
        self.patch("prepare", Mock(side_effect=host.bind))
        self.patch("build_opener", Mock(return_value=SimpleNamespace(open=self.fetch)))
        self.patch("bus_ready", Mock(return_value=True))

    def patch(self, key, value):
        change = patch.object(host, key, value)
        change.start()
        self.addCleanup(change.stop)

    def fetch(self, request, timeout):
        self.assertEqual(timeout, 25)
        path = request.full_url.removeprefix("https://downloads.sourceforge.net")
        result = io.BytesIO(self.archives[path])
        result.status = 200
        result.url = "https://example.dl.sourceforge.net" + path + "?viasf=1"
        result.headers = {}
        return result

    def command(self, command, *args):
        if command == [host.CLI, "init"]:
            self.assertTrue(host.verified(self.link.readlink()))
            (self.base / "waydroid.cfg").write_text(
                f"[waydroid]\nimages_path = {self.link}\nsystem_ota = None\nvendor_ota = None\nauto_adb = False\n")
            (self.base / "waydroid_base.prop").touch()
            (self.base / "lxc/waydroid").mkdir(parents=True, exist_ok=True)
            (self.base / "lxc/waydroid/config").touch()
            (self.base / "rootfs").mkdir(exist_ok=True)
        else:
            self.assertEqual(command, [host.NFT, "-f", host.RULES])

    @contextmanager
    def guard(self):
        self.guards += 1
        self.assertTrue(self.updates.busy)
        yield

    def call(self, request):
        return self.host.handle(request, self.updates)

    def finish(self):
        deadline = time.monotonic() + 3
        while self.updates.busy and time.monotonic() < deadline:
            time.sleep(0.005)
        self.assertFalse(self.updates.busy)
        return self.call(STATUS)

    def install(self):
        self.assertEqual(self.call(INSTALL)["state"], "installing")
        result = self.finish()
        self.assertEqual(result["state"], "ready", result)
        self.assertTrue(result["installed"])
        self.assertEqual(result["progress"], 100)

    def test_strict_requests_and_status_have_no_side_effects(self):
        for request in (None, {}, {"action": "droid-install"}, {"action": "droid-stop"},
                        dict(INSTALL, confirm=True), dict(STOP, pid="1"), dict(START, url="file:"),
                        dict(STATUS, extra=""), {"action": "droid-show"}, START):
            self.assertFalse(self.call(request)["ok"])
        self.updates.busy = True
        status = self.call(STATUS)
        self.assertEqual(status["state"], "missing")
        self.assertEqual(status["requiredMiB"], 8192)
        self.assertEqual(status["freeMiB"], 10000)
        self.assertFalse(self.call(INSTALL)["ok"])
        self.updates.busy = False
        (self.root / "ota").mkdir()
        (self.root / "ota/pending").touch()
        self.assertFalse(self.call(INSTALL)["ok"])
        self.assertEqual(self.guards, 0)
        host.run.assert_not_called()
        host.prepare.assert_not_called()
        host.build_opener.assert_not_called()

    def test_registration_is_explicit_local_readonly_and_digits_only(self):
        request = {"action": "droid-gsf", "confirm": "yes"}
        with patch.object(host.subprocess, "run") as query:
            self.assertFalse(self.call(request)["ok"])
            with patch.object(self.host, "status", return_value={"state": "running"}):
                self.assertFalse(self.call({"action": "droid-gsf"})["ok"])
                self.assertFalse(self.call(dict(request, id="42"))["ok"])
                query.assert_not_called()
                query.return_value.stdout = b"12345678901234567890\n"
                self.assertEqual(self.call(request), {"ok": True, "gsfId": "12345678901234567890"})
                self.assertIn("-readonly", query.call_args.args[0])
                self.assertNotIn("shell", query.call_args.kwargs)
                for bad in (b"", b"0", b"42\n43", b"18446744073709551616", b"abc"):
                    query.return_value.stdout = bad
                    self.assertFalse(self.call(request)["ok"])
            self.assertNotIn("gsfId", self.call(STATUS))

    def test_explicit_install_then_separate_start_and_graceful_stop(self):
        proc = Mock()
        proc.poll.return_value = None
        with patch.object(host.subprocess, "Popen", return_value=proc) as popen:
            self.install()
            popen.assert_not_called()
            self.assertEqual(host.build_opener.call_count, 2)
            self.assertEqual(host.run.call_args.args[0], [host.CLI, "init"])
            self.assertEqual(host.Host().handle(STATUS, self.updates)["state"], "ready")
            self.assertEqual(self.call(START)["state"], "starting")
            self.assertEqual(self.finish()["state"], "running")
            self.assertEqual(host.run.call_args.args[0], [host.NFT, "-f", host.RULES])
            self.assertEqual(popen.call_args.args[0], [host.CLI, "container", "start"])
            self.assertEqual(self.call(START)["state"], "running")
            popen.assert_called_once()
            host.bus_ready.return_value = False
            self.assertEqual(self.call(STATUS)["state"], "error")
            self.assertEqual(self.call(STOP)["state"], "stopping")
            self.assertEqual(self.finish()["state"], "ready")
            proc.terminate.assert_called_once()
            self.assertEqual(self.guards, 3)

    def test_download_cannot_follow_untrusted_redirects(self):
        item = host.IMAGES[0]
        base = "https://netix.dl.sourceforge.net"
        self.assertTrue(host.valid_url(base + item.path + "?mirror=1", item))
        for url in ("http://netix.dl.sourceforge.net", "https://sourceforge.net.evil.example",
                    "https://guest@netix.dl.sourceforge.net", "https://127.0.0.1",
                    "https://netix.dl.sourceforge.net:8888", "file:///tmp", base + "/.."):
            with self.assertRaises(host.Error):
                host.Mirrors(item).redirect_request(None, Mock(), 302, "", {}, url + item.path)

    def test_exact_ota_paths_and_mirror_retry_before_transfer(self):
        system, vendor = host.IMAGES
        self.assertEqual(system.path, "/project/waydroid/images/system/lineage/waydroid_arm64/"
                         "lineage-20.0-20260927-GAPPS-waydroid_arm64-system.zip")
        self.assertEqual(vendor.path, "/project/waydroid/images/vendor/waydroid_arm64/"
                         "lineage-20.0-20261022-MAINLINE-waydroid_arm64-vendor.zip")
        response = self.fetch(SimpleNamespace(full_url="https://downloads.sourceforge.net" + vendor.path), 25)
        connect = Mock(side_effect=[TimeoutError(), response])
        host.build_opener.return_value.open = connect
        host.download(vendor, self.base / "test.zip", Mock())
        self.assertEqual(connect.call_count, 2)
        self.assertEqual(connect.call_args.args[0].full_url,
                         "https://downloads.sourceforge.net" + vendor.path + "?use_mirror=altushost-swe")

    def test_corruption_and_truncation_are_atomic_and_retryable(self):
        path = host.IMAGES[1].path
        data = self.archives[path]
        for damaged in (data[:-1], data + b"x", b"X" + data[1:]):
            self.archives[path] = damaged
            self.call(INSTALL)
            result = self.finish()
            self.assertEqual(result["state"], "error")
            self.assertFalse(result["installed"])
            self.assertFalse((self.base / "images").exists())
            self.assertFalse((self.base / ".zocko-download").exists())
            host.run.assert_not_called()
        self.archives[path] = data
        self.install()

    def test_unsafe_zip_members_never_extracted(self):
        item = host.IMAGES[0]
        raw = b"x" * item.unpacked
        target = self.base / "archive"
        for data in (package("../outside", raw), package("/system.img", raw),
                     package("system.img", raw, stat.S_IFLNK), package("system.img", raw, extra=True),
                     package("system.img", raw + b"x")):
            target.write_bytes(data)
            with self.assertRaises(host.Error):
                host.unpack(item, target, self.base, Mock())
            self.assertFalse((self.root / "outside").exists())
            self.assertFalse((self.base / "system.img").exists())

    def test_init_failure_reuses_only_verified_images(self):
        host.run.side_effect = host.Error("Test")
        self.call(INSTALL)
        self.assertEqual(self.finish()["state"], "error")
        self.assertEqual(host.build_opener.call_count, 2)
        host.run.side_effect = self.command
        self.install()
        self.assertEqual(host.build_opener.call_count, 2)
        (self.base / "images/vendor.img").chmod(0o666)
        self.assertFalse(self.call(START)["ok"])

    def test_bind_rejects_alternative_image_sources_and_symlinks(self):
        host.OTHER_IMAGES.mkdir()
        with self.assertRaises(host.Error):
            host.bind()
        host.OTHER_IMAGES.rmdir()
        self.link.unlink()
        self.link.symlink_to(self.root)
        with self.assertRaises(host.Error):
            host.bind()
        self.link.unlink()
        self.link.symlink_to(self.base / "images")
        (self.base / "images").symlink_to(self.root)
        self.assertFalse(self.call(INSTALL)["ok"])
        host.build_opener.assert_not_called()
        host.run.assert_not_called()

    def test_storage_and_privilege_boundaries(self):
        host.free.return_value = 8192 * host.MIB - 1
        self.call(INSTALL)
        self.assertEqual(self.finish()["message"], host.SPACE)
        host.build_opener.assert_not_called()
        host.available.return_value = False
        self.assertFalse(self.call(STATUS)["available"])
        self.assertFalse(self.call(INSTALL)["ok"])
        self.assertFalse(self.call(START)["ok"])

    def test_service_umask_and_running_rootfs(self):
        previous = os.umask(0o077)
        try:
            self.base.chmod(0o700)
            self.install()
        finally:
            os.umask(previous)
        self.assertEqual(host.QUIET["umask"], 0o022)
        self.assertEqual(stat.S_IMODE(self.base.stat().st_mode), 0o755)
        self.assertEqual(stat.S_IMODE((self.base / "waydroid.cfg").stat().st_mode), 0o644)
        self.assertEqual(stat.S_IMODE((self.base / "images").stat().st_mode), 0o700)
        (self.base / "rootfs").chmod(0o775)
        self.host.process = Mock()
        self.host.process.poll.return_value = None
        self.assertEqual(self.call(STATUS)["state"], "running")
        self.assertTrue(self.call(STATUS)["installed"])

    def test_interrupted_staging_only_removes_private_files(self):
        stage = self.base / ".zocko-download"
        stage.mkdir(mode=0o700)
        (stage / "download.zip").write_bytes(b"partial")
        unrelated = self.base / "data"
        unrelated.mkdir()
        self.install()
        self.assertFalse(stage.exists())
        self.assertTrue(unrelated.is_dir())

    def test_one_worker_and_released_transfer_lock(self):
        entered, leave = threading.Event(), threading.Event()

        def blocked():
            entered.set()
            leave.wait(2)
            raise RuntimeError("private diagnostic")

        host.prepare.side_effect = blocked
        self.assertEqual(self.call(INSTALL)["state"], "installing")
        try:
            self.assertTrue(entered.wait(1))
            self.assertTrue(self.updates.busy)
            self.assertEqual(self.call(STATUS)["state"], "installing")
            self.assertFalse(self.call(INSTALL)["ok"])
            self.assertEqual(self.guards, 1)
        finally:
            leave.set()
        result = self.finish()
        self.assertEqual(result["state"], "error")
        self.assertNotIn("private", result["message"])
        self.updates.transfer_guard = Mock(side_effect=RuntimeError("busy"))
        self.call(INSTALL)
        self.assertEqual(self.finish()["state"], "error")
        host.build_opener.assert_not_called()

    def test_missing_firewall_or_dead_service_never_reports_running(self):
        self.install()
        with patch.object(host.subprocess, "Popen") as popen:
            host.run.side_effect = host.Error("Firewall")
            self.call(START)
            self.assertEqual(self.finish()["state"], "error")
            popen.assert_not_called()
            host.run.side_effect = self.command
            popen.return_value.poll.return_value = 1
            self.call(START)
            self.assertEqual(self.finish()["state"], "error")
            host.bus_ready.assert_not_called()


if __name__ == "__main__":
    unittest.main()
