import ast
import subprocess
import sys
import tempfile
from unittest.mock import patch
from pathlib import Path
import unittest
import hardware_manager as hm

OS = Path(__file__).resolve().parents[1]

class HardwareManagerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.db = self.root / "installed"
        self.db.write_text("P:mesa-dri-gallium\nP:mesa-vulkan-intel\nP:linux-firmware-i915\n")
    def device(self, path, values, driver=None):
        d = self.root / path
        d.mkdir(parents=True)
        for k,v in values.items():
            (d/k).write_text(v)
        if driver:
            (d/"driver").symlink_to("/drivers/"+driver)
    def report(self, arch="x86_64", model="PC"):
        return hm.inventory(arch, model, sys=self.root, db=self.db)
    def test_intel_amd_and_unbound(self):
        self.device("bus/pci/devices/0000:01:00.0", {"class":"0x030000","vendor":"0x8086"}, "i915")
        self.device("bus/pci/devices/0000:02:00.0", {"class":"0x030000","vendor":"0x1002"}, "amdgpu")
        self.device("bus/pci/devices/0000:03:00.0", {"class":"0x020000"}, None)
        a,b,c = self.report()["devices"]
        self.assertEqual((a["vendor"],a["status"]),("Intel","gebunden"))
        self.assertIn("linux-firmware-amdgpu",b["missing"])
        self.assertEqual(c["status"],"nicht gebunden")
        self.assertNotIn("0000:",str(self.report()))
    def test_pi_and_usb(self):
        self.device("class/drm/renderD128/device", {}, "v3d")
        self.device("bus/usb/devices/1-2:1.0", {"bInterfaceClass":"03","serial":"private"}, "usbhid")
        r = self.report("aarch64","Raspberry Pi 5")
        self.assertEqual(r["devices"][0]["driver"],"v3d")
        self.assertEqual(r["devices"][1]["kind"],"Eingabe")
        self.assertNotIn("private",str(r))
    def test_unknown_database(self):
        self.db.unlink()
        r = self.report()
        self.assertFalse(r["packageInventory"])
    def test_deduplicate_usb_and_hotplug(self):
        for i in (1,2):
            self.device(f"bus/usb/devices/1-{i}:1.0", {"bInterfaceClass":"e0"}, "btusb")
        self.assertEqual(self.report()["devices"][0]["count"],2)
        self.device("bus/usb/devices/1-3:1.0", {"bInterfaceClass":"01"}, "snd-usb-audio")
        self.assertEqual(len(self.report()["devices"]),2)
    def test_image_driver_baseline(self):
        osdir = OS
        common = set((osdir / "pkgs").read_text().split())
        pc = common | set((osdir / "pkgs.x86_64").read_text().split())
        arm = common | set((osdir / "pkgs.aarch64").read_text().split())
        for _, mapping in hm.GPU.values():
            for needed in mapping.values():
                self.assertTrue(set(needed) <= pc, set(needed)-pc)
        self.assertTrue({"mesa-vulkan-broadcom","mesa-dri-gallium","linux-firmware-brcm"} <= arm)
        self.assertTrue(set(hm.FIRMWARE.values()) <= pc)
        self.assertTrue(set(hm.BT_FIRMWARE.values()) <= pc & arm)
        self.assertTrue({"eudev", "kmod"} <= common)
        self.assertIn("sof-firmware", pc)
        setup = (OS / "bin/setup").read_text()
        self.assertLess(setup.index("udevd --daemon"), setup.index("udevadm trigger --type=devices --action=add"))
    def test_unknown_gpu_no_guess(self):
        self.device("bus/pci/devices/0000:01:00.0", {"class":"0x030000","vendor":"0xffff"}, "other")
        self.assertEqual(self.report()["devices"][0]["missing"],[])

    def test_wifi_bluetooth_ethernet_and_display_on_pi(self):
        self.db.write_text("P:linux-firmware-brcm\nP:mesa-dri-gallium\nP:mesa-vulkan-broadcom\n")
        self.device("class/drm/renderD128/device", {}, "v3d")
        self.device("class/drm/card1/device", {}, "vc4-drm")
        self.device("class/drm/card1-HDMI-A-1/device", {}, "vc4-drm")
        self.device("class/sound/card0/device", {}, "vc4_hdmi")
        self.device("class/net/private-name/device", {}, "macb")
        self.device("bus/sdio/devices/mmc1:0001:1", {"class":"0x07"}, "brcmfmac")
        self.device("bus/serial/devices/serial0-0", {}, "hci_uart_bcm")
        self.device("bus/serial/devices/serial1-0", {}, "other")
        r = self.report("aarch64", "Raspberry Pi 5 Model B")
        drivers = {row["driver"]: row["count"] for row in r["devices"]}
        self.assertEqual(drivers, dict.fromkeys(["v3d", "vc4-drm", "vc4_hdmi", "macb", "brcmfmac", "hci_uart_bcm"], 1))
        self.assertEqual(r["issueCount"], 0)
        self.assertNotIn("private-name", str(r))

    def test_pi_unbound_interfaces_have_actionable_hints(self):
        self.device("class/drm/card0/device", {}, "vc4-drm")
        self.device("bus/sdio/devices/mmc1:0001:1", {"class":"0x07"})
        self.device("bus/serial/devices/serial0-0/of_node", {"compatible":"brcm,bcm43438-bt\0"})
        self.device("bus/usb/devices/1-2:1.0", {"bInterfaceClass":"03"})
        report = self.report("aarch64", "Raspberry Pi 5")
        issues = [row for row in report["devices"] if row["hint"]]
        self.assertEqual(report["issueCount"], 4)
        self.assertEqual({row["kind"] for row in issues}, {"Grafik", "Netzwerk", "Bluetooth/Funk", "Eingabe"})
        self.assertTrue(all(row["status"] == "nicht gebunden" and not row["driver"] for row in issues))
        self.assertIn("anschließen", issues[-1]["hint"])

    def test_usb_network_rndis_and_class_specific_drivers(self):
        self.device("bus/usb/devices/1-1:1.0", {"bInterfaceClass":"ff"}, "r8152")
        self.device("bus/usb/devices/1-2:1.0", {"bInterfaceClass":"ff"}, "mt7921u")
        self.device("bus/usb/devices/1-3:1.0", {"bInterfaceClass":"E0", "bInterfaceSubClass":"01",
                                             "bInterfaceProtocol":"03"})
        self.device("bus/usb/devices/1-4:1.0", {"bInterfaceClass":"02", "bInterfaceSubClass":"06"})
        self.device("bus/usb/devices/1-5:1.0", {"bInterfaceClass":"02", "bInterfaceSubClass":"02"}, "cdc_acm")
        self.device("bus/usb/devices/1-6:1.0", {"bInterfaceClass":"ff"}, "xpad")
        self.device("bus/usb/devices/1-7:1.0", {"bInterfaceClass":"ff"}, "custom")
        self.device("bus/usb/devices/1-7:1.0/net/private", {"address":"secret"})
        report = self.report()
        rtl, mt, unbound, pad, custom = report["devices"]
        self.assertEqual(rtl["missing"], ["linux-firmware-rtl_nic"])
        self.assertEqual(mt["missing"], ["linux-firmware-mediatek"])
        self.assertEqual((unbound["kind"], unbound["count"]), ("Netzwerk", 2))
        self.assertEqual(pad["kind"], "Eingabe")
        self.assertEqual((custom["kind"], custom["missing"]), ("Netzwerk", []))
        self.assertEqual(report["issueCount"], 3)
        self.assertNotIn("secret", str(report))
        self.assertNotIn("private", str(report))

    def test_amd_xe_sof_and_usb_radio_package_mapping(self):
        self.device("bus/pci/devices/1", {"class":"0x030000","vendor":"0x1002"}, "amdgpu")
        self.device("bus/pci/devices/2", {"class":"0x030000","vendor":"0x8086"}, "xe")
        self.device("bus/pci/devices/3", {"class":"0x040300"}, "sof-audio-pci-intel-tgl")
        self.device("bus/usb/devices/1-2", {"idVendor":"0BDA"})
        self.device("bus/usb/devices/1-2:1.0", {"bInterfaceClass":"ff"}, "btusb")
        amd, intel, audio, bt = self.report()["devices"]
        self.assertEqual(amd["missing"], ["linux-firmware-amdgpu", "mesa-vulkan-ati"])
        self.assertEqual(intel["missing"], ["linux-firmware-xe"])
        self.assertEqual(audio["missing"], ["sof-firmware"])
        self.assertEqual(bt["missing"], ["linux-firmware-rtl_bt"])
        self.assertIn("Systemupdate", bt["hint"])
        self.db.write_text("")
        r = self.report()
        self.assertFalse(r["packageInventory"])
        self.assertEqual(r["issueCount"], 0)

    def test_slot_inventory_survives_without_apk_database(self):
        # Exercise the actual build script with a synthetic installed database.
        src = self.root / "x86_64"
        db = src / "lib/apk/db/installed"
        db.parent.mkdir(parents=True)
        names = {f"pkg{i}" for i in range(351)} | {"eudev", "kmod", "mesa-vulkan-intel"}
        db.write_text("".join(f"P:{name}\nV:1.0\nA:x86_64\nL:MIT\n\n" for name in sorted(names)))
        manifest = src / hm.APK_DB.relative_to("/")
        manifest.parent.mkdir(parents=True)
        subprocess.run([sys.executable, "-B", OS / "inventory.py", src, self.root], check=True)
        self.assertEqual(hm.packages(manifest), names)
        self.assertNotIn("MIT", manifest.read_text())
        self.assertIn("MIT", (self.root / "Alpine.tsv").read_text())

        # verify.py is an executable disk checker, isolate the slot verification.
        check, = [node for node in ast.parse((OS / "verify.py").read_text()).body
                  if isinstance(node, ast.FunctionDef) and node.name == "verify_driver_inventory"]
        scope = {"subprocess": subprocess}
        exec(compile(ast.Module(body=[check], type_ignores=[]), "verify.py", "exec"), scope)
        verify = scope["verify_driver_inventory"]
        kernel = src / "lib/modules/linux"
        kernel.mkdir(parents=True)
        for table in ("modules.dep.bin", "modules.alias.bin"):
            (kernel / table).write_bytes(b"index")
        rules = src / "usr/lib/udev/rules.d/80-drivers.rules"
        rules.parent.mkdir(parents=True)
        rules.write_text('ENV{MODALIAS}=="?*", RUN{builtin}+="kmod load"\n')
        with patch.object(subprocess, "check_output", return_value=manifest.read_bytes()) as packed:
            verify(src, self.root, kernel)
            self.assertEqual(packed.call_args.args[0][-1], str(manifest.relative_to(src)))
            rules.write_text("# MODALIAS kmod load")
            with self.assertRaisesRegex(ValueError, "udev"):
                verify(src, self.root, kernel)
            packed.return_value = b"wrong slot"
            with self.assertRaisesRegex(ValueError, "OTA"):
                verify(src, self.root, kernel)
        db.unlink()
        with patch.object(hm, "APK_DB", manifest):
            self.assertTrue(hm.inventory("x86_64", "PC", sys=self.root)["packageInventory"])

if __name__ == "__main__":
    unittest.main()
