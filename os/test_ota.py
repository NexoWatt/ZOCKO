"""Offline system update tests. No mounts, real block devices, network or root."""
import contextlib
import hashlib
import os
from pathlib import Path
import shutil
import struct
import subprocess as sp
import tempfile
import unittest
from unittest.mock import patch
import zipfile
import ota
import slots
import usb_update


class Updates(unittest.TestCase):
    def setUp(self):
        # Model a fixed upgrade path even after the checkout moves past 0.12.0.
        installed=patch.object(slots,"VERSION","0.11.0")
        installed.start()
        self.addCleanup(installed.stop)
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work=Path(tmp.name)
        self.state=self.work/"ota"
        self.state.mkdir()
        self.boot=self.work/"boot"
        self.boot.mkdir()
        self.parts={i:self.work/f"part{i}" for i in range(1,5)}
        for path in self.parts.values():path.write_bytes(b"untouched")
        self.v="0.12.0"
        self.arch="x86_64"
        self.new=self.work/"new.zip"
        self.slot="A"
        for k,value in dict(ARCH=self.arch,BOOT=self.boot,STATE=self.state,
                            devices=lambda:(None,self.parts,self.slot,0,0),
                            writable=contextlib.nullcontext).items():
            context=patch.object(ota,k,value)
            context.start()
            self.addCleanup(context.stop)
        (self.boot/"grubenv").write_bytes(slots.env('A'))
        (self.boot/"A").mkdir()
        (self.boot/"A/vmlinuz").write_bytes(b"old")
        (self.boot/"A/initramfs").write_bytes(b"ram")
        self.root=b"hsqs"+b"system"*8192
        (self.work/"rootfs").write_bytes(self.root)
        slots.bundle(self.work,self.arch,self.new)

    def test_select(self):
        def release(v,beta):
            n=slots.name(self.arch,v)
            assets=[dict(name=file,browser_download_url=ota.RELEASES+"v"+v+"/"+file,
                         size=1024,state="uploaded") for file in (n,n+".sig")]
            return dict(tag_name="v"+v,prerelease=beta,draft=False,assets=assets)
        r=release("0.12.0",False)
        b=release("0.13.0",True)
        self.assertEqual(ota.select([r,b],False,self.arch)[0],"0.12.0")
        self.assertEqual(ota.select([r,b],True,self.arch)[0],"0.13.0")
        self.assertIsNone(ota.select([r,b],True,"aarch64"))
        self.assertIsNone(ota.select([release("0.10.0",False)],True,self.arch))
        self.assertIsNone(ota.select([dict(r,draft=True)],True,self.arch))
        r["assets"][0]["browser_download_url"]="https://example.org"
        b["assets"].pop()
        self.assertIsNone(ota.select([r,b],True,self.arch))

    def test_signature(self):
        key=self.work/"private"
        pub=self.work/"public"
        sig=self.work/"sig"
        sp.run(["openssl","genpkey","-quiet","-algorithm","RSA","-out",key],check=True)
        sp.run(["openssl","pkey","-in",key,"-pubout","-out",pub],check=True)
        sp.run(["openssl","dgst","-sha256","-sign",key,"-out",sig,self.new],check=True)
        ota.verify(self.new,sig,pub)
        self.new.write_bytes(self.new.read_bytes()+b"x")
        with self.assertRaises(ota.Failure):ota.verify(self.new,sig,pub)

    def test_layout(self):
        raw=bytearray(512)
        raw[-2:]=b"\x55\xaa"
        tag=slots.marker(self.arch).encode()
        for i,(start,length,kind) in enumerate(slots.PARTS):
            struct.pack_into("<B3xII",raw,450+i*16,kind,start*2048,length*2048)
        used,limit=ota.layout(raw,2**28,tag,self.arch)
        self.assertLess(used,limit)
        with self.assertRaises(ota.Failure):ota.layout(raw,2**28,tag,"aarch64")
        raw[454]=1
        with self.assertRaises(ota.Failure):ota.layout(raw,2**28,tag,self.arch)

    def update(self):
        with patch.object(slots,"VERSION",self.v):
            self.new.unlink()
            slots.bundle(self.work,self.arch,self.new)
        ota.install(self.new,self.v)
        self.assertEqual(self.parts[3].read_bytes(),self.root)
        for i in (1,2,4):self.assertEqual(self.parts[i].read_bytes(),b"untouched")
        self.assertEqual((self.boot/"grubenv").read_bytes(),slots.env("A"))
        ota.arm()
        self.assertEqual((self.boot/"grubenv").read_bytes(),slots.env("A","B"))
        (self.boot/"grubenv").write_bytes(slots.env("A"))

    def test_boot_success(self):
        self.update()
        self.slot="B"
        self.assertIn("bestätigt",ota.confirm())
        self.assertEqual((self.boot/"grubenv").read_bytes(),slots.env("B"))

    def test_boot_failure(self):
        self.update()
        self.assertIn("fehlgeschlagen",ota.confirm())
        self.assertEqual((self.boot/"grubenv").read_bytes(),slots.env("A"))

    def test_reject(self):
        with self.assertRaises(ota.Failure):ota.install(self.new,slots.VERSION)
        with self.assertRaises(ValueError):ota.install(self.new,self.v)
        with zipfile.ZipFile(self.new,'a') as z:z.writestr("../test","x")
        with zipfile.ZipFile(self.new) as z:
            with self.assertRaises(ValueError):slots.validate(z,self.arch,slots.VERSION)
        self.assertFalse((self.state/"ready").exists())
        self.assertEqual(self.parts[3].read_bytes(),b"untouched")

    def test_pi_selectors(self):
        self.assertEqual(len(slots.config("A")),len(slots.config("B")))
        self.assertIn(b"os_prefix=B/",slots.config("B"))
        self.assertIn(b"zocko.slot=B",slots.cmdline("B"))
        self.assertEqual(len(slots.env("A","B")),1024)

    def usb_source(self):
        stick=self.work/"stick"
        stick.mkdir()
        identity=usb_update.Identity("sdb",8,"sdb1",os.makedev(8,17))
        self.attached=[identity]
        name=slots.name(self.arch,self.v)
        with patch.object(slots,"VERSION",self.v):
            slots.bundle(self.work,self.arch,stick/name)
        priv,pub=self.work/"private",self.work/"public"
        sp.run(["openssl","genpkey","-quiet","-algorithm","RSA","-out",priv],check=True)
        sp.run(["openssl","pkey","-in",priv,"-pubout","-out",pub],check=True)
        sp.run(["openssl","dgst","-sha256","-sign",priv,"-out",stick/(name+".sig"),stick/name],check=True)
        patchers=[
            patch.object(usb_update,"devices",lambda:tuple(self.attached)),
            patch.object(usb_update,"_mounted",lambda source:contextlib.nullcontext(stick)),
            patch.object(ota,"remote",side_effect=AssertionError("network access")),
            patch.object(ota,"verify",wraps=lambda p,s,verify=ota.verify:verify(p,s,pub)),
            patch.object(ota,"Path",side_effect=lambda p:self.work/"active" if p=="/run/slot" else Path(p)),
        ]
        for item in patchers:
            item.start()
            self.addCleanup(item.stop)
        (self.work/"active").write_text("A")
        self.service=ota.Updater()
        self.service.ok=True
        # Execute scheduled jobs synchronously. Keep the real worker error paths.
        thread=patch.object(ota.threading.Thread,"start",lambda t:t.run())
        thread.start()
        self.addCleanup(thread.stop)
        self.confirm=dict(action="ota-usb-install",confirm="yes",version=self.v)
        self.package=stick/name
        return self.service.handle

    def test_usb_offline_install_and_manual_test(self):
        call=self.usb_source()
        with patch.object(usb_update,"_mounted",side_effect=AssertionError("mounted on detection")):
            self.assertTrue(call(dict(action="ota-usb-status"))["usbPresent"])
        self.service.offer=("0.99.0",[])
        result=call(dict(action="ota-usb"))
        self.assertEqual((result["source"],result["version"]),("usb",self.v))
        self.assertEqual(call(dict(action="ota-poll"))["source"],"usb")
        for req in (dict(self.confirm,action="ota-install"),dict(self.confirm,version="0.13.0"),
                    dict(self.confirm,confirm="no"),dict(self.confirm,path="/tmp/x"),
                    dict(action="ota-usb",device="sda"),dict(action="ota-usb-status",path="foo")):
            with self.assertRaises(ota.Failure):call(req)
        self.assertEqual(self.parts[3].read_bytes(),b"untouched")
        result=call(self.confirm)
        self.assertTrue(result["ready"],result)
        self.assertEqual((self.state/"ready").read_text(),"B")
        self.assertEqual((self.boot/"grubenv").read_bytes(),slots.env("A"))
        self.assertEqual(self.parts[3].read_bytes(),self.root)
        for i in [1,2,4]: self.assertEqual(self.parts[i].read_bytes(),b"untouched")
        self.assertFalse(list(self.state.glob("download-*")))
        ota.verify.assert_called_once()
        ota.remote.assert_not_called()
        with self.assertRaises(ota.Failure):call(dict(action="ota-usb"))
        self.assertFalse((self.state/"trial").exists())

    def test_usb_tamper_cannot_reach_installer(self):
        call=self.usb_source()
        call(dict(action="ota-usb"))
        self.package.write_bytes(b"X"+self.package.read_bytes()[1:])
        with patch.object(ota,"install") as install:
            result=call(self.confirm)
            self.assertIn("Signatur",result["message"])
            install.assert_not_called()
        self.assertFalse(result["ready"])
        self.assertFalse(list(self.state.iterdir()))
        ota.remote.assert_not_called()

    def test_usb_unplug_busy_and_space(self):
        call=self.usb_source()
        self.service.busy=True
        with self.assertRaises(ota.Failure):call(dict(action="ota-usb"))
        self.service.busy=False
        call(dict(action="ota-usb"))
        with patch.object(ota.shutil,"disk_usage",return_value=shutil.disk_usage(self.work)._replace(free=0)):
            self.assertIn("Speicher",call(self.confirm)["message"])
        call(dict(action="ota-usb"))
        self.attached.clear()
        self.assertFalse(call(dict(action="ota-usb-status"))["usbPresent"])
        with self.assertRaises(ota.Failure):call(self.confirm)
        self.assertFalse(list(self.state.iterdir()))
        ota.verify.assert_not_called()


if __name__=="__main__":
    unittest.main()
