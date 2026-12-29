"""Simulated capabilities, ISO headers, Flatpak and publisher responses. No hardware/network."""
import hashlib
import io
import os
from pathlib import Path
import struct
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.extend([str(ROOT / "linux"), str(ROOT / "os/steam"), str(ROOT / "os/extra-cores")])
import emulator_pads
import zocko_cores
import xbox as x

STATUS = {"action": "xbox-status"}
INSTALL = {"action": "xbox-install", "confirm": "yes", "system": "xbox"}
ARM = "aarch64"
PC = "x86_64"
GL = b"OpenGL renderer string: Radeon\nAccelerated: yes\nOpenGL core profile version string: 4.6\n"
SOFT = b"OpenGL renderer string: llvmpipe\nAccelerated: no\nOpenGL core profile version string: 4.5\n"
VK = "GPU0:\n deviceName = Radeon\n deviceType = PHYSICAL_DEVICE_TYPE_INTEGRATED_GPU\n apiVersion = 1.3.15"


def disk(version=3):
    header = bytearray(65536)
    struct.pack_into(">4sIQIIQI", header, 0, b"QFI\xfb", version, 0, 0, 16, 8 << 30, 0)
    if version == 3:
        struct.pack_into(">I", header, 100, 104)
        struct.pack_into(">II", header, 104, 0x6803F857, 48)
    return header


def disc(path, ext=b"XBE", start=0):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("wb") as file:
        file.seek(start + 32 * 2048)
        file.write(b"MICROSOFT*XBOX*MEDIA" + struct.pack("<II", 33, 2048))
        file.seek(start + 33 * 2048)
        file.write(struct.pack("<HHIIBB", 0, 12, 0, 0, 0x10, 4) + b"data")
        file.seek(start + 33 * 2048 + 48)
        file.write(struct.pack("<HHIIBB", 0, 0, 34, 128, 0, 11) + b"DEFAULT." + ext)
        file.truncate(start + 35 * 2048)
    return path


class ProviderTest(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.source = self.home / "card/BIOS/xbox"
        self.source.mkdir(parents=True)
        self.patch(x, "HOME", self.home)
        self.patch(x, "BIOS", self.source)
        self.patch(x, "_task", dict(busy=False, message=""))
        self.patch(x.os, "getuid", return_value=1000)
        self.patch(x.os, "geteuid", return_value=1000)
        self.arch = self.patch(x.os, "uname", return_value=SimpleNamespace(machine=PC)).return_value
        self.patch(x.pcsetup, "system_tool", return_value=True)
        self.patch(x.hardware, "_read", return_value="flags : avx avx2 sse\n")
        self.vk = self.patch(x.hardware, "_probe", return_value=VK)
        self.gl = self.patch(x.subprocess, "run", return_value=SimpleNamespace(stdout=GL))
        self.install = self.patch(x.zocko_deck, "install_flatpak")
        self.origin = self.patch(x.pcsetup, "output", return_value="flathub\n")
        self.patch(x.shutil, "disk_usage", return_value=SimpleNamespace(free=12 << 30))
        self.download = self.patch(x.urllib.request, "build_opener").return_value.open
        x.capability.cache_clear()
        self.addCleanup(x.capability.cache_clear)
        self.rom = self.home / "ZOCKO/ROMs/xbox/game & test.iso"
        self.game360 = self.home / "ZOCKO/ROMs/xbox360/game.iso"
        self.profile = self.home / x.PROFILE

    def patch(self, parent, name, *args, **kwargs):
        return self.enterContext(patch.object(parent, name, *args, **kwargs))

    def activate(self, key):
        (self.home / ".local/share/flatpak" / x.ref(key, self.arch.machine) / "active").mkdir(parents=True)

    def inputs(self):
        (self.source / "bios.bin").write_bytes(bytes(256*1024))
        (self.source / "mcpx_1.0.bin").write_bytes(bytes(512))
        (self.source / "xbox_hdd.qcow2").write_bytes(disk())

    def response(self, data):
        file = io.BytesIO(data)
        file.status = 200
        self.download.return_value = file

    def test_api_only_confirmed_user_fixed_action(self):
        thread = self.patch(x.threading, "Thread")
        for data in (None, {}, {"action": "xbox-install", "system": "xbox"},
                     dict(INSTALL, system="custom"), dict(INSTALL, system=[]), dict(INSTALL, confirm=True),
                     dict(INSTALL, url="other"), dict(STATUS, system="xbox")):
            self.assertFalse(x.request(data)["ok"])
        thread.assert_not_called()
        self.assertTrue(x.request(INSTALL)["busy"])
        thread.assert_called_once_with(target=x.worker, args=("xbox", PC), daemon=True)
        self.assertFalse(x.request(INSTALL)["ok"])
        with patch.object(x.os, "geteuid", return_value=0):
            self.assertFalse(x.request(STATUS)["ok"])
            self.assertFalse(x.request(INSTALL)["ok"])
            self.assertRaises(ValueError, x.command, "xbox", self.rom)

    def test_status_is_local_and_cached(self):
        self.patch(x.time, "monotonic", return_value=625)
        for _ in range(4):
            answer = x.request(STATUS)
            self.assertTrue(answer["ok"])
            self.assertFalse(answer["devices"]["xbox"]["ready"])
            self.assertTrue(answer["devices"]["xbox360"]["available"])
            self.assertIn("mcpx_1.0.bin", answer["devices"]["xbox"]["detail"])
        self.assertEqual(self.gl.call_count, 1)
        self.assertEqual(self.vk.call_count, 1)
        self.install.assert_not_called()
        self.download.assert_not_called()

    def arm(self):
        self.arch.machine = ARM
        self.vk.return_value = VK.replace("Radeon", "V3D 7.1.10.2")
        self.patch(x.pcsetup, "system_tool", return_value=False)
        self.enterContext(patch.dict(os.environ, XDG_RUNTIME_DIR=str(self.home / "run")))
        self.pads = self.patch(emulator_pads, "configure",
                              side_effect=lambda a, *_: [a[0], "--appendconfig", "pads.cfg", *a[1:]])
        self.core = self.patch(zocko_cores, "installed", return_value=None)

    def test_pi_vulkan_gate(self):
        self.arm()
        valid = self.vk.return_value
        for wrong in ("", VK, valid.replace("1.3.15", "1.0.15"), valid.replace("7.1", "4.2"),
                      valid.replace("INTEGRATED_GPU", "CPU")):
            x.capability.cache_clear()
            self.vk.return_value = wrong
            for key in ("xbox", "xbox360"):
                self.assertFalse(x.request(dict(INSTALL, system=key))["ok"])
                self.assertFalse(x.request(STATUS)["devices"][key]["available"])
        self.gl.assert_not_called()
        self.core.assert_not_called()
        self.install.assert_not_called()

    def arm_options(self, argv):
        self.assertEqual(argv[:2], [zocko_cores.WRAPPER, "--appendconfig"])
        pads, cfg = argv[2].split("|")
        self.assertEqual(pads, "pads.cfg")
        config = Path(cfg).read_text()
        self.assertIn(f'system_directory = "{self.home / x.ARM_ROOT}"', config)
        self.assertIn('video_fullscreen = "true"', config)
        return Path(config.split('core_options_path = "')[1].split('"')[0]).read_text()

    def test_arm_has_no_download_or_install_path(self):
        self.arm()
        with patch.object(x.threading, "Thread") as thread:
            for key in x.SYSTEMS:
                self.assertFalse(x.request(dict(INSTALL, system=key))["ok"])
                x.worker(key, ARM)
            thread.assert_not_called()
        self.install.assert_not_called()
        self.download.assert_not_called()
        self.assertFalse((self.home / x.ARM_ROOT).exists())
        self.assertFalse(x._task["busy"])

    def test_arm_360_bundled_core_and_launch(self):
        self.arm()
        self.patch(x.time, "monotonic", return_value=625)
        for state in x.request(STATUS)["devices"].values():
            self.assertTrue(state["available"])
            self.assertFalse(state["installed"])
            self.assertFalse(state["ready"])
            self.assertIn("Softwareupdate", state["detail"])
        with self.assertRaisesRegex(ValueError, "Softwareupdate"):
            x.command("xbox360", self.game360)
        core = self.home / "xenia_edge_libretro.so"
        self.core.return_value = core
        state = x.request(STATUS)["devices"]["xbox360"]
        self.vk.assert_called_once_with("/usr/bin/vulkaninfo", "--summary")
        self.assertTrue(state["ready"] and state["installed"])
        self.assertEqual(state["engine"], "Xenia Edge")
        self.assertRaises(ValueError, x.command, "xbox360", None)
        self.assertRaises(ValueError, x.command, "xbox360", disc(self.game360))
        self.assertFalse((self.home / x.ARM_ROOT).exists())
        argv = x.command("xbox360", disc(self.game360, b"XEX", 0x20600))
        self.assertEqual(argv[-3:], ["-L",str(core),str(self.game360)])
        self.assertTrue((self.home / x.ARM_ROOT / "Xenia-Edge").is_dir())
        options = self.arm_options(argv)
        self.assertIn('xenia_license_mask = "0"', options)
        self.assertIn('xenia_graphics_api = "vulkan"', options)
        self.assertNotIn('xemu_renderer', options)
        self.assertEqual(self.pads.call_args.args[1:], ("xbox360", "retroarch"))
        self.core.side_effect = [core, None]
        with self.assertRaisesRegex(ValueError, "Softwareupdate"):
            x.command("xbox360", self.game360)
        self.install.assert_not_called()
        self.download.assert_not_called()

    def test_arm_profile_requires_space_only_for_first_copy(self):
        self.arm()
        self.core.return_value = self.home / "xemu_libretro.so"
        self.inputs()
        disc(self.rom)
        with patch.object(x.shutil, "disk_usage", return_value=SimpleNamespace(free=0)):
            state = x.request(STATUS)["devices"]["xbox"]
            self.assertFalse(state["ready"])
            self.assertIn("Zu wenig Platz", state["detail"])
            self.assertRaises(ValueError, x.command, "xbox", self.rom)
            self.assertFalse(x.profile(True).exists())
        x.command("xbox", self.rom)
        with patch.object(x.shutil, "disk_usage", return_value=SimpleNamespace(free=0)):
            self.assertTrue(x.request(STATUS)["devices"]["xbox"]["ready"])

    def test_arm_disc_checked_before_automatic_profile(self):
        self.arm()
        self.core.return_value = self.home / "xemu_libretro.so"
        self.inputs()
        folder = x.profile(True)
        self.assertTrue(x.request(STATUS)["devices"]["xbox"]["ready"])
        self.assertFalse(folder.exists())
        with self.assertRaisesRegex(ValueError, "default.xbe"):
            x.command("xbox", disc(self.rom, b"XEX"))
        self.assertFalse(folder.exists())
        self.core.side_effect = [self.core.return_value, OSError()]
        with self.assertRaisesRegex(ValueError, "Softwareupdate"):
            x.command("xbox", disc(self.rom))
        self.assertFalse(folder.exists())
        self.core.side_effect = None
        argv = x.command("xbox", self.rom)
        self.assertEqual(argv[-3:], ["-L",str(self.core.return_value),str(self.rom)])
        self.assertEqual(folder.stat().st_mode & 0o777, 0o700)
        for key, name in x.FILES.items():
            self.assertEqual((self.source/name).read_bytes(), (folder/x.ARM_FILES[key]).read_bytes())
            self.assertFalse((self.source/name).samefile(folder/x.ARM_FILES[key]))
        x.shutil.rmtree(self.source)
        self.assertTrue(x.request(STATUS)["devices"]["xbox"]["ready"])
        self.assertEqual(x.command("xbox", self.rom)[-3:], argv[-3:])
        self.install.assert_not_called()
        self.download.assert_not_called()

    def test_arm_failed_copy_or_existing_invalid_profile_never_overwritten(self):
        self.arm()
        self.core.return_value = self.home / "xemu_libretro.so"
        self.inputs()
        folder = x.profile(True)
        with patch.object(x.shutil, "copyfile", side_effect=OSError("disk full")):
            self.assertRaises(OSError, x.command, "xbox", disc(self.rom))
        self.assertFalse(folder.exists())
        folder.mkdir()
        save = folder/"xbox_hdd.qcow2"
        save.write_bytes(b"existing save")
        self.assertFalse(x.request(STATUS)["devices"]["xbox"]["ready"])
        self.assertRaises(ValueError, x.command, "xbox", self.rom)
        self.assertEqual(list(folder.iterdir()), [save])
        self.assertEqual(save.read_bytes(), b"existing save")

    def test_arm_original_open_dashboard_and_saves(self):
        self.arm()
        core = self.home / "xemu_libretro.so"
        self.core.return_value = core
        state = x.request(STATUS)["devices"]["xbox"]
        self.assertIn("mcpx_1.0.bin", state["detail"])
        self.assertFalse(state["ready"])
        self.inputs()
        (self.source / "bios.bin").write_bytes(bytes(512*1024))
        self.assertRaises(ValueError, x.command, "xbox", None)
        self.inputs()
        (self.source / "xbox_hdd.qcow2").unlink()
        self.assertTrue(x.request(STATUS)["devices"]["xbox"]["ready"])
        folder = self.home / x.ARM_ROOT / "xemu"
        self.assertFalse(folder.exists())
        argv = x.command("xbox", None)
        self.install.assert_not_called()
        self.download.assert_not_called()
        self.assertTrue((folder / "Complex_4627v1.03.bin").is_file())
        hdd = folder / "xbox_hdd.qcow2"
        self.assertFalse(hdd.exists())
        self.assertEqual(argv[-2:], ["-L",str(core)])
        self.assertIn('xemu_network_backend = "disabled"', self.arm_options(argv))
        hdd.write_bytes(disk()+b"save")
        self.inputs()
        x.prepare(True)
        self.assertTrue(hdd.read_bytes().endswith(b"save"))
        argv = x.command("xbox", disc(self.rom))
        self.assertEqual(argv[-3:], ["-L",str(core),str(self.rom)])
        (folder / "xbox_eeprom.bin").symlink_to(self.source / "bios.bin")
        self.assertFalse(x.request(STATUS)["devices"]["xbox"]["ready"])

    def test_pc_limits(self):
        self.gl.return_value.stdout = SOFT
        self.vk.return_value = VK.replace("INTEGRATED_GPU", "CPU")
        state = x.request(STATUS)["devices"]
        self.assertFalse(state["xbox360"]["available"])
        self.assertFalse(state["xbox"]["available"])
        self.gl.return_value.stdout = GL.replace(b"4.6", b"3.3")
        with patch.object(x.hardware, "_read", return_value="flags : avx2 fpu sse"):
            x.capability.cache_clear()
            state = x.request(STATUS)["devices"]
            self.assertIn("AVX", state["xbox360"]["detail"])
            self.assertFalse(state["xbox"]["available"])

    def test_firmware_preflight(self):
        x.worker("xbox", PC)
        self.install.assert_not_called()
        self.assertFalse(self.profile.exists())
        self.inputs()
        (self.source / "mcpx_1.0.bin").write_bytes(b"bad")
        self.assertRaises(ValueError, x.prepare)
        self.inputs()
        (self.source / "bios.bin").unlink()
        (self.source / "bios.bin").symlink_to(self.source / "mcpx_1.0.bin")
        self.assertRaises(ValueError, x.prepare)
        self.assertFalse(self.profile.exists())

    def test_reject_external_dependencies_qcow2(self):
        self.inputs()
        image = self.source / "xbox_hdd.qcow2"
        for version in (2, 3):
            data = disk(version)
            image.write_bytes(data)
            self.assertTrue(x.standalone_disk(image, len(data)))
        for offset, raw in [(0, b"RAW!"), (15, b"\x80"), (19, b"\x01"), (35, b"\x02"),
                            (79, b"\x04"), (95, b"\x02"), (104, b"DATA"), (103, b"\x08")]:
            data = disk()
            data[offset:offset+len(raw)] = raw
            image.write_bytes(data)
            self.assertRaises(ValueError, x.prepare)
        self.assertFalse(self.profile.exists())

    def test_first_install_and_profile_preservation(self):
        self.inputs()
        self.install.side_effect = lambda *args: self.activate("xbox")
        x.worker("xbox", PC)
        self.assertEqual(self.install.call_args.args[:2], ("install", "app/app.xemu.xemu/x86_64/stable"))
        hdd = self.profile / "xbox_hdd.qcow2"
        with hdd.open("ab") as out:
            out.write(b"save")
        x.shutil.rmtree(self.source)
        self.install.side_effect = None
        x.worker("xbox", PC)
        self.assertEqual(self.install.call_args.args[0], "update")
        self.assertTrue(hdd.read_bytes().endswith(b"save"))
        self.assertTrue(x.request(STATUS)["devices"]["xbox"]["ready"])
        cmd = x.command("xbox", disc(self.rom))
        self.assertIn("--nofilesystem=host:reset", cmd)
        self.assertIn("--unshare=network", cmd)
        self.assertIn("--filesystem=" + str(self.rom) + ":ro", cmd)
        self.assertEqual(cmd[-6:], [x.XEMU, "-full-screen", "-config_path", str(self.profile / "xemu.toml"),
                                    "-dvd_path", str(self.rom)])
        self.assertFalse(any("llvmpipe" in arg for arg in cmd))
        self.origin.return_value = "other"
        self.assertRaises(ValueError, x.command, "xbox", self.rom)
        (self.profile / "xemu.toml").write_text("[sys.files]\nhdd_path='elsewhere'\n")
        self.assertFalse(x.request(STATUS)["devices"]["xbox"]["ready"])

    def test_one_file_only_and_correct_generation(self):
        x.disc("xbox", disc(self.rom))
        self.assertRaises(ValueError, x.disc, "xbox360", self.rom)
        for start in (0, 0x02080000, 0x0FD90000):
            x.disc("xbox360", disc(self.game360, b"XEX", start))
            self.assertRaises(ValueError, x.disc, "xbox", self.game360)
        for name in ("bad:file.iso", "x.exe", "game.xex", "game.xbe", "game.zip"):
            self.assertRaises(ValueError, x.disc, "xbox", disc(self.rom.with_name(name)))
        link = self.rom.with_name("link.iso")
        link.symlink_to(self.rom)
        self.assertRaises(ValueError, x.disc, "xbox", link)
        self.rom.write_bytes(b"\x7fELF")
        self.assertRaises(ValueError, x.disc, "xbox", self.rom)

    def test_xenia_pinned_integrity_and_isolated_argv(self):
        self.assertIn(x.XENIA, x.URL)
        self.assertNotIn("/latest/", x.URL)
        data = b"synthetic"
        self.patch(x, "SIZE", len(data))
        self.patch(x, "SHA256", hashlib.sha256(data).hexdigest())
        for wrong in (data[:-1], data+b"x", b"0"*len(data)):
            self.response(wrong)
            self.assertRaises(ValueError, x.get_xenia)
            self.assertFalse(x.binary().exists())
        self.response(data)
        self.install.side_effect = lambda *args: self.activate("xbox360")
        x.worker("xbox360", PC)
        self.assertEqual(self.install.call_args.args[1], "runtime/org.freedesktop.Platform/x86_64/26.08")
        self.assertEqual(self.download.call_args.args[0].full_url, x.URL)
        self.assertTrue(x.request(STATUS)["devices"]["xbox360"]["ready"])
        cmd = x.command("xbox360", disc(self.game360, b"xex"))
        self.assertIn("--command=" + str(x.binary()), cmd)
        self.assertIn("--env=APPIMAGE_EXTRACT_AND_RUN=1", cmd)
        self.assertIn("--fullscreen=true", cmd)
        self.assertIn("--gpu=vulkan", cmd)
        self.assertIn("--hid=sdl", cmd)
        self.assertEqual(cmd[-1], str(self.game360))
        x.binary().write_bytes(b"0"*len(data))
        self.assertFalse(x.request(STATUS)["devices"]["xbox360"]["ready"])
        self.assertRaises(ValueError, x.command, "xbox360", self.game360)
        self.assertRaises(ValueError, x.command, "other", self.game360)

    def test_download_redirects(self):
        for url in ("http://release-assets.githubusercontent.com/a", "https://evil.example/a",
                    "https://release-assets.githubusercontent.com.evil.example/a"):
            self.assertRaises(ValueError, x.ReleaseRedirect().redirect_request, None, None, 302, "", {}, url)


if __name__ == "__main__":
    unittest.main()
