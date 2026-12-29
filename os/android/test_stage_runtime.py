"""Offline tests for the Pi-only host image, without mounting or starting Android."""
from pathlib import Path
import tempfile
import unittest
from xml.etree import ElementTree

import stage_runtime as runtime


class StageRuntime(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "aarch64"
        for path in (*runtime.AUTOSTART, runtime.POLICY, "usr/bin/waydroid"):
            self.write(path, "from Alpine")

    def write(self, name, contents):
        target = self.root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(contents)
        return target

    def test_only_on_demand_with_an_offline_image_path(self):
        runtime.install(self.root)
        runtime.install(self.root)
        self.assertEqual((self.root / runtime.IMAGES).readlink(), Path("/var/lib/waydroid/images"))
        for name in (*runtime.AUTOSTART, "var/lib/waydroid", "data/waydroid"):
            self.assertFalse((self.root / name).exists())
        self.assertFalse(list(self.root.rglob("*.img")))
        (self.root / runtime.IMAGES).unlink()
        (self.root / runtime.IMAGES).symlink_to("/tmp/images")
        with self.assertRaises(ValueError):
            runtime.install(self.root)

    def test_pc_stays_independent(self):
        pc = self.root.parent / "x86_64"
        pc.mkdir()
        with self.assertRaises(ValueError):
            runtime.install(pc)
        runtime.verify(pc)
        self.assertFalse(list(pc.iterdir()))

    def test_bus_allows_container_introspection_but_no_remote_initialization(self):
        runtime.install(self.root)
        conf = ElementTree.parse(self.root / runtime.POLICY)
        service = "id.waydro.Container"
        self.assertEqual([p.get("user") for p in conf.findall("policy") if p.find("allow[@own]") is not None],
                         ["root"])
        self.assertIsNotNone(conf.find("policy[@context='default']/deny[@send_path='/Initializer']"))
        for user in ("root", "zocko"):
            rules = conf.findall(f"policy[@user='{user}']/allow[@send_destination]")
            self.assertEqual([rule.attrib for rule in rules],
                             [{"send_destination": service, "send_path": "/ContainerManager"}])

    def test_network_filter_is_local_to_the_android_bridge(self):
        runtime.install(self.root)
        rules = (self.root / runtime.FIREWALL).read_text()
        self.assertNotIn("flush ruleset", rules)
        self.assertIn("type filter hook forward", rules)
        self.assertIn('oifname "waydroid0" tcp dport 5555 drop', rules)
        self.assertLess(rules.index("ct state established,related accept"),
                        rules.index('oifname "waydroid0" drop'))
        self.write(runtime.FIREWALL, "")
        with self.assertRaisesRegex(ValueError, "waydroid.nft"):
            runtime.verify(self.root)

    def test_built_in_binder_and_actual_module_files(self):
        release = "6.18.68-0-rpi"
        features = ("ARM64_4K_PAGES ANDROID_BINDER_IPC ANDROID_BINDERFS MEMFD_CREATE "
                    "CGROUPS NAMESPACES USER_NS NET_NS SECCOMP_FILTER EXT4_FS_POSIX_ACL "
                    "BLK_DEV_LOOP NF_TABLES_INET OVERLAY_FS FUSE_FS BRIDGE NF_TABLES NFT_CT "
                    "NFT_MASQ NF_NAT NF_CONNTRACK")
        flags = "".join(f"CONFIG_{key}=y\n" for key in features.split())
        config = self.write("boot/config-" + release, flags)
        folder = "lib/modules/" + release
        self.write(folder + "/modules.dep", "kernel/drivers/net/veth.ko.xz:\n")
        module = self.write(folder + "/kernel/drivers/net/veth.ko.xz", "module")
        runtime.verify_kernel(self.root)
        config.write_text(flags.replace("CONFIG_ANDROID_BINDER_IPC=y", ""))
        with self.assertRaisesRegex(ValueError, "BINDER_IPC"):
            runtime.verify_kernel(self.root)
        config.write_text(flags.replace("CONFIG_FUSE_FS=y", "CONFIG_FUSE_FS=m"))
        with self.assertRaisesRegex(ValueError, "fuse"):
            runtime.verify_kernel(self.root)
        config.write_text(flags)
        module.unlink()
        with self.assertRaisesRegex(ValueError, "veth"):
            runtime.verify_kernel(self.root)


if __name__ == "__main__":
    unittest.main()
