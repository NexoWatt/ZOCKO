"""Offline rollback checks using isolated slot files and simulated boot selectors."""
import contextlib
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import ota
import slots


def rootfs(version):
    data=bytearray(4096)
    data[:4]=b"hsqs"
    struct.pack_into("<Q",data,40,4000)
    data[96:96+len(version)]=version.encode()
    return bytes(data)


def boot_files(arch):
    if arch=="x86_64":
        return {"vmlinuz":b"kernel","initramfs":b"ramdisk"}
    body=bytes(32)+b"raspberrypi,5-model-b\0"
    tree=struct.pack(">II",0xd00dfeed,8+len(body))+body
    files={name:tree for name in ota.PI_FILES}
    files.update({"kernel_2712.img":bytes(56)+b"ARM\x64","initramfs":b"\x1f\x8bdata",
                  "overlays/README":b"README","overlays/extra.dtbo":tree})
    return files


class Rollback(unittest.TestCase):
    request={"action":"ota-rollback","confirm":"yes"}

    def setUp(self):
        stack=contextlib.ExitStack()
        self.addCleanup(stack.close)
        self.work=Path(stack.enter_context(tempfile.TemporaryDirectory()))
        self.boot=self.work/"boot"
        self.state=self.work/"state"
        self.parts={2:self.work/"a",3:self.work/"b"}
        self.active=self.work/"slot"
        self.active.write_text("B")
        self.manifest=self.work/"previous-system.json"
        def path(name):
            return self.work/name[5:] if name.startswith("/run/") else Path(name)
        stack.enter_context(patch.multiple(ota,BOOT=self.boot,STATE=self.state,PREVIOUS=self.manifest,RUN=self.work/"run",
            Path=path,devices=lambda:(None,self.parts,self.active.read_text(),0,0),
            writable=contextlib.nullcontext,ARCH="x86_64"))
        stack.enter_context(patch.object(slots,"VERSION","0.11.8"))
        stack.enter_context(patch.object(ota.os,"sync"))
        stack.enter_context(patch.object(ota,"remote",side_effect=AssertionError("network")))
        self.reboot=stack.enter_context(patch.object(ota.sp,"run"))
        self.service=ota.Updater()

    def legacy(self,arch="x86_64"):
        ota.ARCH=arch
        files=boot_files(arch)
        for key,version in [("A","0.11.7"),("B","0.11.8")]:
            self.parts[slots.SLOTS[key]].write_bytes(rootfs(version))
            for name,data in files.items():
                target=self.boot/key/name
                target.parent.mkdir(exist_ok=True,parents=True)
                target.write_bytes(data)
            if arch=="aarch64":
                (self.boot/key/"cmdline.txt").write_bytes(slots.cmdline(key))
        if arch=="aarch64":
            (self.boot/"config.txt").write_bytes(slots.config("A"))
            (self.boot/"tryboot.txt").write_bytes(slots.config("B"))
        else:
            (self.boot/"grubenv").write_bytes(slots.env("A"))
        spec=dict(version="0.11.7",size=4096,sha256=hashlib.sha256(rootfs("0.11.7")).hexdigest(),
                  boot={name:hashlib.sha256(data).hexdigest() for name,data in files.items()})
        self.manifest.write_text(json.dumps({arch:spec}))
        (self.state/"trial").write_text("B")

    def healthy(self):
        self.service.handle({"action":"ota-healthy"})
        return self.status()

    def status(self):
        return self.service.handle({"action":"ota-status"})

    def test_legacy_pi_rechecks_every_file_and_falls_back(self):
        self.legacy("aarch64")
        with patch.object(ota,"system_hash",side_effect=AssertionError("blocking health check")):
            state=self.healthy()
        self.assertEqual((state["previous"],state["previousSlot"]),("0.11.7","A"))
        self.service.handle(self.request)
        self.reboot.assert_called_once_with(["/sbin/reboot"],check=True,timeout=10)
        self.assertEqual((self.state/"trial").read_bytes(),b"A")
        self.assertTrue((self.work/"tryboot").exists())
        self.assertEqual((self.boot/"config.txt").read_bytes(),slots.config("B"))
        self.assertEqual((self.boot/"tryboot.txt").read_bytes(),slots.config("A"))
        self.assertIn("fehlgeschlagen",ota.confirm())
        self.assertEqual((self.boot/"tryboot.txt").read_bytes(),slots.config("B"))
        self.assertFalse(self.status()["previous"])

    def test_grub_reboots_once_and_can_update_again_from_legacy(self):
        self.legacy()
        self.healthy()
        self.service.handle(self.request)
        self.assertEqual((self.boot/"grubenv").read_bytes(),slots.env("B","A"))
        # 0.11.7 understands the one-letter trial marker and confirms itself.
        self.assertEqual((self.state/"trial").read_text(),"A")
        (self.state/"trial").unlink()
        (self.boot/"grubenv").write_bytes(slots.env("A"))
        self.assertFalse((self.state/"previous.json").exists())
        (self.state/"trial").write_text("B")
        self.service=ota.Updater()
        self.assertEqual(self.healthy()["previous"],"0.11.7")

    def test_no_downgrade_via_untrusted_source(self):
        self.legacy()
        (self.boot/"previous-system.json").write_bytes(self.manifest.read_bytes())
        self.manifest.unlink()
        self.assertFalse(self.healthy()["previous"])
        with self.assertRaises(ota.Failure):
            self.service.handle(self.request)
        self.reboot.assert_not_called()

    def test_disallow_conflicts_and_unconfirmed_requests(self):
        self.legacy()
        with self.assertRaises(ota.Failure):
            self.service.handle(self.request)
        self.healthy()
        for bad in ({"action":"ota-rollback"},dict(self.request,confirm=True),
                    dict(self.request,slot="A"),dict(self.request,version="0.11.7"),
                    dict(self.request,path="/dev/sdb")):
            with self.assertRaises(ota.Failure):
                self.service.handle(bad)
        self.service.busy=True
        with self.assertRaises(ota.Failure):
            self.service.handle(self.request)
        self.service.busy=False
        for marker in ("ready","trial"):
            (self.state/marker).write_text("A")
            self.assertFalse(self.status()["previous"])
            with self.assertRaises(ota.Failure):
                self.service.handle(self.request)
            (self.state/marker).unlink()
        self.reboot.assert_not_called()

    def test_mismatch_and_changed_slot_are_blocked(self):
        self.legacy("aarch64")
        self.healthy()
        marker=self.state/"previous.json"
        saved=marker.read_bytes()
        for path in (self.parts[2],self.boot/"A/overlays/extra.dtbo",self.boot/"A/cmdline.txt",
                     self.boot/"A/kernel_2712.img",self.boot/"config.txt"):
            marker.write_bytes(saved)
            marker.chmod(0o600)
            original=path.read_bytes()
            path.write_bytes(original[:-1]+bytes([original[-1]^1]))
            with self.assertRaises(ota.Failure):
                self.service.handle(self.request)
            path.write_bytes(original)
            self.assertFalse((self.state/"trial").exists())
            self.assertFalse((self.work/"tryboot").exists())
        self.reboot.assert_not_called()

    def test_stale_and_tampered_metadata_hidden(self):
        self.legacy()
        self.healthy()
        marker=self.state/"previous.json"
        original=json.loads(marker.read_text())
        for fields in ({"owner":"0.11.6"},{"slot":"B"},{"version":"0.11.9"},{"arch":"aarch64"},
                       {"sha256":"0"*64},{"version":"0.11.6"},
                       {"boot":dict(original["boot"],**{"../bad":"0"*64})}):
            marker.write_text(json.dumps(dict(original,**fields)))
            self.assertFalse(self.status()["previous"])
            with self.assertRaises(ota.Failure):
                self.service.handle(self.request)
        self.reboot.assert_not_called()

    def test_failed_reboot_disarms_grub(self):
        self.legacy()
        self.healthy()
        self.reboot.side_effect=subprocess.CalledProcessError(1,"reboot")
        with self.assertRaises(ota.Failure):
            self.service.handle(self.request)
        self.assertFalse((self.state/"trial").exists())
        self.assertEqual((self.boot/"grubenv").read_bytes(),slots.env("B"))
        self.assertEqual(self.status()["previous"],"0.11.7")
        self.reboot.side_effect=None
        self.service.handle(self.request)
        self.assertEqual((self.boot/"grubenv").read_bytes(),slots.env("B","A"))

    def test_failed_pi_reboot_disarms_flag_and_allows_retry(self):
        self.legacy("aarch64")
        self.healthy()
        self.reboot.side_effect=OSError("reboot")
        with self.assertRaises(ota.Failure):
            self.service.handle(self.request)
        self.assertFalse((self.work/"tryboot").exists())
        self.assertFalse((self.state/"trial").exists())
        self.assertEqual((self.boot/"config.txt").read_bytes(),slots.config("B"))
        self.assertEqual(self.status()["previous"],"0.11.7")

    def repeated_updates(self,arch):
        self.legacy(arch)
        self.healthy()
        self.manifest.unlink()
        save=self.work/"game.sav"
        save.write_bytes(b"keep")
        for i in range(9,15):
            current=slots.VERSION
            ver=f"0.11.{i}"
            active=self.active.read_text()
            dest="A" if active=="B" else "B"
            source=self.work/"package"
            source.mkdir(exist_ok=True)
            (source/"rootfs").write_bytes(rootfs(ver))
            for name,data in boot_files(arch).items():
                f=source/"boot/A"/name
                f.parent.mkdir(parents=True,exist_ok=True)
                f.write_bytes(data)
            (self.boot/dest/"obsolete.bin").write_bytes(b"previous")
            package=self.work/"next.zip"
            with patch.object(slots,"VERSION",ver):
                slots.bundle(source,arch,package)
            asset=lambda path:dict(size=path.stat().st_size,browser_download_url=str(path))
            sig=self.work/"sig"
            sig.write_bytes(b"simulated")
            self.service.offer=ver,[asset(package),asset(sig)]
            ota.remote.side_effect=lambda url:open(url,'rb')
            # Signature verification with real keys is covered in test_ota.
            with patch.object(ota,"verify") as verify:
                self.service.install()
                verify.assert_called_once()
            package.unlink()
            self.assertFalse((self.boot/dest/"obsolete.bin").exists())
            self.assertEqual(self.parts[slots.SLOTS[active]].read_bytes(),rootfs(current))
            self.assertEqual(self.parts[slots.SLOTS[dest]].read_bytes(),rootfs(ver))
            self.assertEqual({p.name for p in self.boot.iterdir() if p.is_dir()},{"A","B"})
            self.assertEqual((self.state/"ready").read_text(),dest)
            self.assertFalse(any(p.name.startswith(("resume-","download-")) for p in self.state.iterdir()))
            ota.arm()
            self.active.write_text(dest)
            slots.VERSION=ver
            self.service=ota.Updater()
            status=self.healthy()
            self.assertEqual((status["slot"],status["previousSlot"],status["previous"]),(dest,active,current))
            self.assertEqual({p.name for p in self.state.iterdir()}-{"pi-boot.json"},{"previous.json"})
            self.assertEqual(save.read_bytes(),b"keep")

    def test_six_pi_updates_reuse_two_slots(self):
        self.repeated_updates("aarch64")

    def test_six_pc_updates_reuse_two_slots(self):
        self.repeated_updates("x86_64")

    def test_later_update_retains_only_confirmed_predecessor(self):
        self.legacy()
        self.healthy()
        self.manifest.unlink()
        package=self.work/"next.zip"
        (self.work/"rootfs").write_bytes(rootfs("0.11.9"))
        with patch.object(slots,"VERSION","0.11.9"):
            slots.bundle(self.work,ota.ARCH,package)
        def interrupted(*args):
            self.assertFalse((self.state/"previous.json").exists())
            raise ota.Failure("power loss")
        with patch.object(ota,"copy_system",side_effect=interrupted):
            with self.assertRaises(ota.Failure):
                ota.install(package,"0.11.9")
        self.assertFalse(self.status()["previous"])
        ota.install(package,"0.11.9")
        self.assertFalse(self.status()["previous"])
        ota.arm()
        self.active.write_text("A")
        self.service=ota.Updater()
        with patch.object(slots,"VERSION","0.11.9"):
            state=self.healthy()
            self.assertEqual((state["previous"],state["previousSlot"]),("0.11.8","B"))
            self.service.handle(self.request)
        self.assertEqual((self.boot/"grubenv").read_bytes(),slots.env("A","B"))


if __name__=="__main__":
    unittest.main()
