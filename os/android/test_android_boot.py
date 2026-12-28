"""One-shot Android boot with synthetic USB, device tree and reboot calls only."""
import contextlib
import hashlib
import io
import os
from pathlib import Path
import stat
import struct
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch, call
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import android_boot as android
import prepare
import usb_update as usb


CONFIG = (b"kernel=Image\ninitramfs ramdisk.img followkernel\n# Boot device\n"
          b"dtoverlay=android-sdcard\n#dtoverlay=android-usb\n#dtoverlay=android-nvme\n")
SCAN = {"action": "android-check"}


class BootTests(unittest.TestCase):
    def setUp(self):
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        self.base = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        self.boot = self.base / "android"
        self.boot.mkdir()
        (self.boot / "config.txt").write_bytes(prepare.switch_usb(CONFIG))
        (self.boot / "cmdline.txt").write_bytes(b"console=ttyAMA10,115200 androidboot.hardware=rpi5\n")
        image = bytearray(1 << 20)
        image[56:60] = b"ARM\x64"
        (self.boot / "Image").write_bytes(image)
        (self.boot / "ramdisk.img").write_bytes(bytes(4096))
        (self.boot / "overlays").mkdir()
        for filename in ("bcm2712-rpi-5-b.dtb", "overlays/android-usb.dtbo"):
            (self.boot / filename).write_bytes(b"\xd0\x0d\xfe\xed" + bytes(36))

        self.bus = self.base / "devices"
        self.interface = self.bus / "1-1:1.0"
        self.interface.mkdir(parents=True)
        (self.interface / "bInterfaceClass").write_text("08")
        self.block = self.base / "block"
        self.block.mkdir()
        sda = self.interface / "host/target/sda"
        sda.mkdir(parents=True)
        (self.block / "sda").symlink_to(sda)
        self.volumes = [usb.Identity("sda", 12, "sda" + str(i), i) for i in (1, 2, 3, 4)]
        self.run = self.base / "run"
        self.state = self.base / "ota"
        self.run.mkdir()
        self.state.mkdir()
        self.system = self.base / "os-id"
        self.system.touch()
        self.tree = self.base / "tree"
        self.loader = self.tree / "chosen/bootloader"
        self.loader.mkdir(parents=True)
        (self.loader / "boot-mode").write_bytes(struct.pack(">I", 1))
        (self.loader / "build-timestamp").write_bytes(struct.pack(">I", android.MIN_FIRMWARE))
        (self.tree / "compatible").write_bytes(b"raspberrypi,5-model-b\0brcm,bcm2712\0")
        (self.run / "disk").write_text("mmcblk0\n")
        (self.run / "healthy").touch()
        self.updates = SimpleNamespace(busy=False, ok=True)
        stack.enter_context(patch.multiple(android, DEVICE_TREE=self.tree, USB_BUS=self.bus, RUN=self.run,
                                           STATE=self.state, PI5=self.system, OS_ID=self.system, _offer=None))
        stack.enter_context(patch.object(usb, "BLOCK", self.block))
        stack.enter_context(patch.object(usb, "devices", return_value=self.volumes))
        self.mountinfo = self.base / "mountinfo"
        self.mountinfo.write_text(f"3 4 0:1 / {self.boot} ro - vfat /dev/sda1 ro\n")
        stack.enter_context(patch.object(usb, "MOUNTS", self.mountinfo))
        self.mount = stack.enter_context(patch.object(usb, "_mounted", side_effect=lambda _: contextlib.nullcontext(self.boot)))
        stack.enter_context(patch.object(os, "uname", return_value=SimpleNamespace(machine="aarch64")))
        stack.enter_context(patch.object(os, "sync"))
        self.reboot = stack.enter_context(patch.object(subprocess, "run"))
        self.mailbox = stack.enter_context(patch.object(android, "property_call", return_value=0xc04170))

    def action(self, request):
        return android.handle(request, self.updates)

    def offer(self):
        result = self.action(SCAN)
        self.assertTrue(result["ok"], result)
        self.assertEqual(set(result), {"ok", "token"})
        return {"action": "android-boot", "confirm": "yes", "token": result["token"]}

    def denied(self, request):
        response = self.action(request)
        self.assertFalse(response["ok"], response)
        self.reboot.assert_not_called()
        self.assertTrue(all(c.args == (android.GET_BOARD_REVISION,) for c in self.mailbox.call_args_list))

    def test_confirm_revalidates_exact_medium_and_reboots_once(self):
        request = self.offer()
        self.reboot.assert_not_called()
        self.mailbox.assert_called_once_with(android.GET_BOARD_REVISION)
        self.assertTrue(self.action(request)["ok"])
        self.assertEqual(self.mount.call_args_list, [call(self.volumes[0])] * 2)
        self.mailbox.assert_called_with(0x0003808b, 0xf14)
        self.reboot.assert_called_once_with(["/sbin/reboot"], check=True, timeout=8, stdin=subprocess.DEVNULL,
                                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.assertTrue(self.updates.busy)
        self.assertFalse(self.action(request)["ok"])
        self.reboot.assert_called_once()

    def test_cancel_replay_and_wrong_arguments(self):
        self.denied({"action": "android-boot", "confirm": "yes"})
        self.denied({"action": "android-check", "path": "/dev/sdb"})
        for extra in ({"token": "wrong"}, {"confirm": "no"}, {"device": "sdb"}, {"order": "0xf46"}):
            request = self.offer()
            self.denied({**request, **extra})
            self.denied(request)
        request = self.offer()
        with patch.object(android.time, "monotonic", return_value=android._offer[1]):
            self.denied(request)

    def test_ota_and_session_lock(self):
        for marker in (self.run / "tryboot", self.state / "pending", self.state / "ready", self.state / "trial"):
            request = self.offer()
            marker.touch()
            self.denied(request)
            self.denied(SCAN)
            marker.unlink()
        request = self.offer()
        self.updates.busy = True
        self.denied(request)
        self.updates.busy = False
        self.updates.ok = False
        self.denied(SCAN)
        self.updates.ok = True
        request = self.offer()
        with self.system.open("rb") as game:
            android.fcntl.flock(game, android.fcntl.LOCK_SH)
            self.denied(request)

    def test_wrong_board_or_firmware_or_system_disk(self):
        for path, body in ((self.tree / "compatible", b"raspberrypi,4-model-b\0"),
                           (self.loader / "build-timestamp", struct.pack(">I", android.MIN_FIRMWARE - 1)),
                           (self.loader / "boot-mode", struct.pack(">I", 4)), (self.run / "disk", b"sda")):
            old = path.read_bytes()
            path.write_bytes(body)
            self.denied(SCAN)
            path.write_bytes(old)
        self.mount.assert_not_called()

    def test_revision_and_physical_ram(self):
        self.mailbox.return_value = 0xc03110
        self.denied(SCAN)
        self.mailbox.return_value = 0xa04170
        self.denied(SCAN)
        self.mailbox.return_value = 0xf04170
        (self.tree / "chosen/rpi-sdram-size-gbit").write_bytes(struct.pack(">I", 24))
        self.offer()

    def test_ambiguous_missing_changed_and_replugged_media(self):
        request = self.offer()
        second = self.bus / "1-2:1.0"
        second.mkdir()
        (second / "bInterfaceClass").write_text("08")
        self.denied(request)
        (second / "bInterfaceClass").write_text("03")
        (self.block / "sdb").mkdir()
        self.denied(SCAN)
        (self.block / "sdb").rmdir()
        request = self.offer()
        self.volumes[0] = usb.Identity("sda", 13, "sda1", 1)
        self.denied(request)
        request = self.offer()
        (self.boot / "ramdisk.img").write_bytes(bytes(8192))
        self.denied(request)
        self.volumes.clear()
        self.denied(SCAN)

    def test_wrong_config_image_and_firmware_files(self):
        for path in ("recovery.bin", "pieeprom.upd", "autoboot.txt"):
            (self.boot / path).touch()
            self.denied(SCAN)
            (self.boot / path).unlink()
        cfg = self.boot / "config.txt"
        valid = cfg.read_bytes()
        for wrong in (CONFIG, valid + b"dtoverlay=android-sdcard", valid + b"set_reboot_order=0xf14",
                      valid.replace(b"kernel=Image", b"kernel=foo"), bytes(65537)):
            cfg.write_bytes(wrong)
            self.denied(SCAN)
        cfg.write_bytes(valid)
        (self.boot / "Image").write_bytes(bytes(1 << 20))
        self.denied(SCAN)

    def test_refuse_exfat_update_drive(self):
        self.mountinfo.write_text(f"3 4 0:1 / {self.boot} ro - exfat /dev/sda1 ro\n")
        self.denied(SCAN)

    def test_variant_and_conflicting_identity(self):
        cmdline = self.boot / "cmdline.txt"
        cmdline.write_text("androidboot.hardware=rpi4")
        self.denied(SCAN)
        cmdline.write_text("root=/dev/sda2")
        self.denied(SCAN)
        cmdline.write_text("androidboot.verifiedbootstate=orange")
        (self.loader / "build-timestamp").rename(self.loader / "build_timestamp")
        request = self.offer()
        (self.boot / "config_user.txt").write_text("dtparam=spi=on")
        self.denied(request)
        (self.boot / "config_user.txt").write_text("kernel=Other")
        self.denied(SCAN)

    def test_reboot_failure_falls_back_to_sd(self):
        request = self.offer()
        self.reboot.side_effect = subprocess.TimeoutExpired("/sbin/reboot", 8)
        self.assertFalse(self.action(request)["ok"])
        self.assertEqual(self.mailbox.call_args_list[-2:], [call(0x3808b, 0xf14), call(0x3808b, 0xf1)])
        self.assertFalse(self.updates.busy)

    def test_unacknowledged_setting_never_reboots(self):
        request = self.offer()
        self.mailbox.side_effect = [0xc04170, 0xc04170, android.Unavailable("no response"), 0]
        self.assertFalse(self.action(request)["ok"])
        self.reboot.assert_not_called()
        self.mailbox.assert_called_with(0x3808b, 0xf1)


class ProtocolTests(unittest.TestCase):
    def test_vcio_response_must_acknowledge_tag(self):
        with patch.object(android.os, "open", return_value=9999), patch.object(android.os, "close"), \
                patch.object(android.os, "fstat", return_value=SimpleNamespace(st_mode=stat.S_IFCHR)), \
                patch.object(android.fcntl, "ioctl") as ioctl:
            for response in (4, 0x80000002, 0x80000004):
                ioctl.return_value = struct.pack("<7I", 28, 0x80000000, 0x3808b, 4, response, 0xf14, 0)
                if response == 0x80000004:
                    self.assertEqual(android.property_call(0x3808b, 0xf14), 0xf14)
                else:
                    with self.assertRaises(android.Unavailable):
                        android.property_call(0x3808b, 0xf14)
                ioctl.assert_called_with(9999, 0xc0086400, struct.pack("<7I", 28, 0, 0x3808b, 4, 4, 0xf14, 0))


class PreparationTests(unittest.TestCase):
    def image(self):
        # Tiny FAT32 fixture with non-contiguous CONFIG.TXT clusters.
        data = bytearray(512 * 10)
        data[510:512] = data[1022:1024] = b"\x55\xaa"
        data[450] = 0x0c
        struct.pack_into("<II", data, 454, 1, 9)
        struct.pack_into("<HBHB", data, 512 + 11, 512, 1, 1, 1)
        struct.pack_into("<I", data, 512 + 36, 1)
        struct.pack_into("<I", data, 512 + 44, 2)
        data[512+82:512+90] = b"FAT32   "
        struct.pack_into("<4I", data, 1024 + 8, 0x0fffffff, 5, 0, 0x0fffffff)
        data[1536:1547] = b"CONFIG  TXT"
        body = b"#" * 448 + b"\n" + CONFIG
        struct.pack_into("<HI", data, 1536 + 26, 3, len(body))
        data[2048:2560] = body[:512]
        data[3072:3072+len(body)-512] = body[512:]
        return data

    def test_pinned_input_and_exclusive_output(self):
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / "in.zip"
            with zipfile.ZipFile(path, "w") as archive:
                archive.writestr("disk.img", self.image())
            original = path.read_bytes()
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                prepare.prepare(path)
            dest = path.with_name(prepare.OUTPUT)
            self.assertFalse(dest.exists())
            with patch.object(prepare, "SHA256", hashlib.sha256(original).hexdigest()):
                self.assertEqual(prepare.prepare(path), dest)
                with self.assertRaises(FileExistsError):
                    prepare.prepare(path)
            self.assertEqual(original, path.read_bytes())
            result = dest.read_bytes()
            self.assertEqual(result[2048:2560] + result[3072:3584],
                             (b"#" * 448 + b"\n" + prepare.switch_usb(CONFIG)).ljust(1024, b"\0"))
            self.assertEqual(result[2560:3072], bytes(512))

    def test_fat_cycle_and_ambiguous_config_rejected(self):
        image = self.image()
        struct.pack_into("<I", image, 1024 + 12, 3)
        with self.assertRaises(ValueError):
            prepare.patch_copy(io.BytesIO(image))
        with self.assertRaises(ValueError):
            prepare.switch_usb(CONFIG + b"dtoverlay=android-sdcard\n")

    def test_gpt_and_fat16(self):
        image = self.image()
        image[512 + 82:512 + 90] = bytes(8)
        image[512 + 54:512 + 62] = b"FAT16   "
        struct.pack_into("<H", image, 512 + 17, 16)
        struct.pack_into("<H", image, 512 + 22, 1)
        struct.pack_into("<3H", image, 1024 + 4, 4, 0, 0xffff)
        struct.pack_into("<H", image, 1536 + 26, 2)
        image[450] = 0xee
        image[512:512] = bytes(1024)
        image[512:520] = b"EFI PART"
        struct.pack_into("<QII", image, 512 + 72, 2, 1, 128)
        struct.pack_into("<QQ", image, 1024 + 32, 3, 11)
        output = io.BytesIO(image)
        prepare.patch_copy(output)
        data = output.getvalue()
        self.assertIn(prepare.switch_usb(CONFIG), data[3072:3584] + data[4096:4608])


if __name__ == "__main__":
    unittest.main()
