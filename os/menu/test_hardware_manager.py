import tempfile
from pathlib import Path
import unittest
import hardware_manager as hm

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
    def report(self, arch="x86_64", model="PC", ram=16384, compact=False):
        return hm.inventory(arch, model, ram, compact, sys=self.root, db=self.db)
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
        r = self.report("aarch64","Raspberry Pi 5",8192)
        self.assertEqual(r["devices"][0]["driver"],"v3d")
        self.assertEqual(r["devices"][1]["kind"],"Eingabe")
        self.assertNotIn("private",str(r))
        self.assertEqual(r["recommendedProfile"],"Performance")
    def test_unknown_database_and_compact(self):
        self.db.unlink()
        r = self.report(compact=True)
        self.assertFalse(r["packageInventory"])
        self.assertEqual(r["recommendedProfile"],"Performance")
    def test_deduplicate_usb_and_hotplug(self):
        for i in (1,2):
            self.device(f"bus/usb/devices/1-{i}:1.0", {"bInterfaceClass":"e0"}, "btusb")
        self.assertEqual(self.report()["devices"][0]["count"],2)
        self.device("bus/usb/devices/1-3:1.0", {"bInterfaceClass":"01"}, "snd-usb-audio")
        self.assertEqual(len(self.report()["devices"]),2)
    def test_image_driver_baseline(self):
        osdir = Path(__file__).resolve().parents[1]
        common = set((osdir / "pkgs").read_text().split())
        pc = common | set((osdir / "pkgs.x86_64").read_text().split())
        arm = common | set((osdir / "pkgs.aarch64").read_text().split())
        for _, mapping in hm.GPU.values():
            for needed in mapping.values():
                self.assertTrue(set(needed) <= pc, set(needed)-pc)
        self.assertTrue({"mesa-vulkan-broadcom","mesa-dri-gallium","linux-firmware-brcm"} <= arm)
        self.assertTrue({v for v in hm.FIRMWARE.values() if v} <= pc)
    def test_unknown_gpu_no_guess(self):
        self.device("bus/pci/devices/0000:01:00.0", {"class":"0x030000","vendor":"0xffff"}, "other")
        self.assertEqual(self.report()["devices"][0]["missing"],[])

if __name__ == "__main__":
    unittest.main()
