"""No device, root operations, real mounts, network or changes to the user's library."""
import base64
import contextlib
import fcntl
import json
import os
from pathlib import Path
import socket
import stat
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parents[1] / "linux"))
import launcher
import rom_delete
import rom_import as rom

NES = b"NES\x1a" + bytes([1]) + bytes(11 + 16384)
GIB = 1 << 30


class ImportTests(unittest.TestCase):
    def setUp(self):
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        self.work = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        self.home = self.work / "home"
        self.home.mkdir()
        self.library = self.home / "ZOCKO/ROMs"
        self.boot, self.stick = self.work / "boot", self.work / "usb"
        for root in (self.boot, self.stick):
            (root / "ROMs").mkdir(parents=True)
        self.identity = rom.usb.Identity("sdb", 31, "sdb1", os.makedev(8, 17))
        self.volumes = {self.identity: self.stick}
        self.lock = self.work / "os-id"
        self.lock.touch()
        self.updates = SimpleNamespace(busy=False, ok=True)
        self.manager = rom.Importer()
        self.free = 20 * GIB
        stack.enter_context(patch.multiple(rom, OS_ID=self.lock, HOME=self.home, DATA=self.work, BOOT=self.boot,
                                           CATALOG=HERE.parents[1] / "linux/catalog.json"))
        stack.enter_context(patch.object(rom, "free_space", side_effect=lambda fd: self.free))
        stack.enter_context(patch.object(rom, "card", return_value=("card", "mmcblk0", 44)))
        stack.enter_context(patch.object(rom.usb, "devices", side_effect=lambda: tuple(self.volumes)))
        self.mount = stack.enter_context(patch.object(rom.usb, "_mounted",
                                    side_effect=lambda device: contextlib.nullcontext(self.volumes[device])))
        self.worker = stack.enter_context(patch.object(rom, "worker", self._channel))
        self.writer_errors = []

    @contextlib.contextmanager
    def _channel(self):
        # Exercise the actual SCM_RIGHTS protocol with file descriptors and a test writer.
        parent, child = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        parent.settimeout(0.5)

        def run():
            home = os.open(self.home, rom.DIR)
            try:
                with child:
                    rom.writer(child, home)
            except (BrokenPipeError, ConnectionResetError, rom.Error):
                pass  # Cancellation closes the private socket.
            except BaseException as exc:
                self.writer_errors.append(exc)
            finally:
                os.close(home)

        thread = threading.Thread(target=run, daemon=True)
        thread.start()
        try:
            with parent:
                yield parent
        finally:
            thread.join(2)
            if thread.is_alive():
                self.writer_errors.append("writer did not close")

    def tearDown(self):
        self.assertFalse(self.writer_errors, self.writer_errors)

    def put(self, name, data=b"game", volume=None):
        location = (volume or self.stick) / "ROMs" / name
        location.parent.mkdir(parents=True, exist_ok=True)
        location.write_bytes(data)
        return location

    def request(self, action, **opts):
        return self.manager.handle(dict(action=action, **opts), self.updates)

    def finish(self):
        deadline = time.monotonic() + 5
        while True:
            result = self.request("rom-status")
            if not result["busy"]:
                self.assertFalse(self.updates.busy)
                return result
            self.assertLess(time.monotonic(), deadline)
            time.sleep(.005)

    def scan(self, source="usb"):
        result = self.request("rom-card-scan" if source == "card" else "rom-scan")
        self.assertTrue(result["busy"], result)
        return self.finish()

    def copy(self, offer):
        self.assertEqual(offer["stage"], "ready", offer)
        result = self.request("rom-import", confirm="yes", token=offer["token"])
        self.assertTrue(result["busy"], result)
        return self.finish()

    def test_usb_confirmation_and_verified_copy(self):
        name = "NES/Klassiker/Über dem Fluss.nes"
        game = self.put(name, NES)
        offer = self.scan()
        self.assertFalse(self.library.exists())
        self.assertEqual(offer["count"], 1)
        self.assertEqual(offer["bytes"], len(NES))
        self.assertEqual(offer["reserve"], 1536 << 20)
        self.assertNotIn("Fluss", json.dumps(offer))
        self.assertFalse(self.request("rom-import", token=offer["token"])["ok"])
        self.assertFalse(self.request("rom-import", confirm="yes", token="other")["ok"])
        self.assertFalse(self.request("rom-scan", path=str(game))["ok"])
        result = self.copy(offer)
        self.assertEqual(result["stage"], "done")
        self.assertTrue(result["allVerified"])
        self.assertEqual(result["copied"], 1)
        self.assertEqual(result["verified"], 1)
        self.assertEqual(result["done"], len(NES))
        self.assertNotIn("Fluss", json.dumps(result))
        self.assertEqual(game.read_bytes(), NES)
        self.assertEqual((self.library / name).read_bytes(), NES)
        self.assertEqual((self.library / name).stat().st_mode & 0o777, 0o600)
        self.assertFalse(self.request("rom-import", confirm="yes", token=offer["token"])["ok"])
        again = self.scan()
        self.assertFalse(again["token"] or again["allVerified"])
        self.assertEqual(again["skipped"], 1)

    def test_boot_partition_never_writes_or_switches_to_usb(self):
        name = "ps1/Probe.iso"
        card = self.put(name, b"boot", self.boot)
        external = self.put(name, b"usb")
        result = self.copy(self.scan("card"))
        self.mount.assert_not_called()
        self.assertTrue(result["allVerified"])
        self.assertEqual(result["source"], "card")
        self.assertEqual((self.library / name).read_bytes(), b"boot")
        self.assertEqual(card.read_bytes(), b"boot")
        self.assertEqual(external.read_bytes(), b"usb")

    def test_pc_status_only_offers_real_legacy_source_without_scanning(self):
        folder = self.boot / "ROMs"
        with patch.object(rom, "ARCH", "aarch64"):
            self.assertNotIn("cardSource", self.request("rom-status"))
            rom.card.assert_not_called()
        with patch.object(rom, "ARCH", "x86_64"), patch.object(rom, "inventory", side_effect=AssertionError):
            self.assertIs(self.request("rom-status")["cardSource"], True)
            with patch.object(rom, "card", side_effect=rom.Error("invalid mount")):
                self.assertIs(self.request("rom-status")["cardSource"], False)
            folder.rmdir()
            self.assertIs(self.request("rom-status")["cardSource"], False)
            folder.symlink_to(self.stick / "ROMs")
            self.assertIs(self.request("rom-status")["cardSource"], False)
            folder.unlink()
            folder.touch()
            self.assertIs(self.request("rom-status")["cardSource"], False)
            self.assertNotIn("cardSource", self.manager.status)
            self.mount.assert_not_called()

    @patch.object(rom, "ARCH", "x86_64")
    def test_pc_usb_import_launcher_and_removal_without_boot_library(self):
        (self.boot / "ROMs").rmdir()
        original = self.put("nes/Probe.nes", NES)
        result = self.copy(self.scan())
        self.assertTrue(result["allVerified"])
        self.assertIs(result["cardSource"], False)
        with patch.object(launcher, "ROM_HOME", self.library), patch.object(rom_delete, "OS_ID", self.lock):
            games, partial = launcher.scan_games()
            self.assertFalse(partial)
            (key, entry), = games.items()
            self.assertEqual(entry, Path("nes/Probe.nes"))
            self.assertEqual(base64.b64decode(launcher.read_cart(self.library, entry)), NES)
            remove = rom_delete.Removals(self.library, launcher.scan_games).request
            preview = remove(dict(action="rom-delete-preview", id=key))
            self.assertTrue(remove(dict(action="rom-delete", id=key, confirm="yes", token=preview["token"]))["ok"])
            self.assertFalse(launcher.scan_games()[0])
        self.assertFalse((self.library / entry).exists())
        self.assertEqual(original.read_bytes(), NES)
        self.assertEqual(list(self.boot.iterdir()), [])

    def test_existing_or_new_collision_is_never_replaced(self):
        self.put("ps2/a.iso")
        self.put("ps2/b.iso")
        self.put("ps2/c.iso")
        folder = self.library / "ps2"
        folder.mkdir(parents=True)
        (folder / "a.iso").write_bytes(b"old")
        offer = self.scan()
        self.assertEqual((offer["skipped"], offer["count"]), (1, 2))
        (folder / "b.iso").write_bytes(b"new")
        result = self.copy(offer)
        self.assertEqual((result["copied"], result["skipped"]), (1, 2))
        self.assertFalse(result["allVerified"])
        self.assertEqual((folder / "a.iso").read_bytes(), b"old")
        self.assertEqual((folder / "b.iso").read_bytes(), b"new")

    def test_catalog_filters_and_safe_directories(self):
        self.put("wrong/game.iso")
        self.put("nes/game.iso")
        self.put("nes/game.nes", b"bad")
        self.put("ps2/game.elf")
        self.put("ps2/start.sh.iso")
        self.put("ps2/hack.iso", b"#!/bin/sh")
        self.put("ps2/.secret.iso")
        self.put("ps2/empty.iso", b"")
        self.put("psx/other.cue", b'FILE "../untrusted.bin" BINARY')
        self.put("arcade/valid.zip", b"PK\x03\x04" + bytes(60))
        self.put("arcade/not.zip", b"MZ")
        (self.stick / "ROMs/ps2/link.iso").symlink_to(self.lock)
        (self.stick / "ROMs/ps2/dir").symlink_to(self.home)
        os.mkfifo(self.stick / "ROMs/ps2/fifo.iso")
        result = self.copy(self.scan())
        self.assertEqual(result["skipped"], 13, result)
        self.assertEqual(result["copied"], 1)
        self.assertFalse(result["allVerified"])
        self.assertEqual([p.name for p in self.library.rglob("*") if p.is_file()], ["valid.zip"])

    def test_destination_symlink_and_replacement_race(self):
        self.put("ps2/title.iso")
        offer = self.scan()
        self.library.mkdir(parents=True)
        (self.library / "ps2").symlink_to(self.work)
        self.assertEqual(self.copy(offer)["stage"], "error")
        self.assertFalse((self.work / "title.iso").exists())
        (self.library / "ps2").unlink()
        offer = self.scan()
        link = os.link

        def race(src, name, **kwargs):
            (self.library / "ps2/title.iso").write_bytes(b"keep")
            return link(src, name, **kwargs)

        with patch.object(os, "link", side_effect=race):
            result = self.copy(offer)
        self.assertEqual(result["skipped"], 1)
        self.assertFalse(result["allVerified"])
        self.assertEqual((self.library / "ps2/title.iso").read_bytes(), b"keep")

    def test_large_sparse_exfat_source_and_reserve(self):
        path = self.put("wii/Large.wbfs", b"WBFS")
        with path.open("r+b") as f:
            f.truncate(5 * GIB + 123)
        offer = self.scan()
        self.assertEqual(offer["bytes"], 5 * GIB + 123)
        self.free = offer["bytes"] + rom.RESERVE - 1
        self.assertEqual(self.copy(offer)["stage"], "error")
        self.assertFalse(self.library.exists())
        result = self.scan()
        self.assertEqual(result["stage"], "error")
        self.assertFalse(result["token"])
        self.assertIn("Reserve", result["message"])

    def test_identity_change_and_missing_source(self):
        game = self.put("ps2/game.iso")
        offer = self.scan()
        game.write_bytes(b"other")
        self.assertEqual(self.copy(offer)["stage"], "error")
        offer = self.scan()
        self.volumes.clear()
        self.volumes[rom.usb.Identity("sdb", 32, "sdb1", self.identity.number)] = self.stick
        self.assertEqual(self.copy(offer)["stage"], "error")
        self.volumes[self.identity] = self.stick
        self.assertIn("Mehrere", self.scan()["message"])
        self.volumes.clear()
        self.assertEqual(self.scan()["stage"], "error")
        self.assertFalse(self.library.exists())

    def test_bad_readback_cannot_publish(self):
        source = self.put("ps2/test.iso", b"unmodified source")
        offer = self.scan()
        sync = os.fsync

        def corrupt(fd):
            if stat.S_ISREG(os.fstat(fd).st_mode):
                os.pwrite(fd, b"?", 0)
            sync(fd)

        with patch.object(os, "fsync", side_effect=corrupt):
            result = self.copy(offer)
        self.assertEqual(result["stage"], "error")
        self.assertEqual(result["verified"], 0)
        self.assertFalse(result["allVerified"])
        self.assertEqual(source.read_bytes(), b"unmodified source")
        self.assertEqual(list((self.library / "ps2").iterdir()), [])

    def test_second_file_unplug_preserves_first_commit(self):
        first = self.put("ps2/a.iso", b"first")
        second = self.put("ps2/b.iso", bytes(rom.BLOCK * 2))
        offer = self.scan()
        read = os.pread

        def unplug(fd, amount, offset):
            if offset >= rom.BLOCK:
                raise OSError("test unplug")
            return read(fd, amount, offset)

        with patch.object(os, "pread", side_effect=unplug):
            result = self.copy(offer)
        self.assertEqual(result["stage"], "error")
        self.assertEqual(result["verified"], 1)
        self.assertFalse(result["allVerified"])
        self.assertEqual((self.library / "ps2/a.iso").read_bytes(), first.read_bytes())
        self.assertFalse((self.library / "ps2/b.iso").exists())
        self.assertEqual(second.stat().st_size, 2 * rom.BLOCK)

    def test_cancel_before_publication_and_ota_guard(self):
        self.put("ps2/test.iso", bytes(2 * rom.BLOCK))
        offer = self.scan()
        ready = threading.Event()
        release = threading.Event()
        original = rom.copy_file

        def wait(home, parts, src, report):
            def progress(mode, value):
                if mode == "publish":
                    ready.set()
                    release.wait(5)
                report(mode, value)
            original(home, parts, src, progress)

        with patch.object(rom, "copy_file", side_effect=wait):
            self.request("rom-import", confirm="yes", token=offer["token"])
            self.assertTrue(ready.wait(3))
            self.assertTrue(self.updates.busy)
            with self.lock.open() as game, self.assertRaises(BlockingIOError):
                fcntl.flock(game, fcntl.LOCK_SH | fcntl.LOCK_NB)
            self.assertFalse(self.request("rom-card-scan")["ok"])
            self.request("rom-cancel")
            release.set()
            result = self.finish()
        self.assertEqual(result["stage"], "cancelled")
        self.assertFalse(result["allVerified"])
        self.assertEqual(list((self.library / "ps2").iterdir()), [])

    def test_ota_game_and_expired_confirmation(self):
        self.put("ps2/a.iso")
        with self.lock.open() as game:
            fcntl.flock(game, fcntl.LOCK_SH)
            self.assertEqual(self.scan()["stage"], "error")
        offer = self.scan()
        with patch.object(time, "monotonic", return_value=self.manager.offer.expires):
            self.assertFalse(self.request("rom-import", confirm="yes", token=offer["token"])["ok"])
            self.assertFalse(self.request("rom-status")["token"])
        self.updates.busy = True
        self.assertFalse(self.request("rom-scan")["ok"])
        self.updates.busy = False
        (self.work / "ota").mkdir()
        (self.work / "ota/ready").touch()
        self.assertFalse(self.request("rom-scan")["ok"])


class WorkerTests(unittest.TestCase):
    def test_worker_launch_has_no_root_groups_or_client_parameters(self):
        with patch.object(rom.subprocess, "Popen") as run:
            with rom.worker():
                pass
            argv = run.call_args.args[0]
            opts = run.call_args.kwargs
            self.assertEqual(argv[:-1], ["/usr/bin/python3", "-I", "-B", str(HERE / "rom_import.py"), "--writer"])
            self.assertEqual((opts["user"], opts["group"], opts["extra_groups"]), (1000, 1000, []))
            self.assertEqual(opts["pass_fds"], (int(argv[-1]),))
            self.assertNotIn("shell", opts)
        with patch.object(os, "getuid", return_value=0), self.assertRaises(rom.Error):
            rom.run_writer()

    def test_boot_mount_must_be_current_partition_and_read_only(self):
        medium = SimpleNamespace(read_text=lambda: "/dev/mmcblk0p")
        with patch.object(rom, "MEDIUM", medium), patch.object(Path, "lstat") as info, patch.object(os, "statvfs") as fs:
            info.return_value = SimpleNamespace(st_mode=stat.S_IFBLK, st_rdev=8, st_dev=8)
            fs.return_value.f_flag = 0
            with self.assertRaises(rom.Error):
                rom.card()
            fs.return_value.f_flag = os.ST_RDONLY
            self.assertEqual(rom.card(), ("card", "/dev/mmcblk0p", 8))
            info.return_value.st_dev = 9
            with self.assertRaises(rom.Error):
                rom.card()


if __name__ == "__main__":
    unittest.main()
