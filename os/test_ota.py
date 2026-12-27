"""Offline system update tests. No mounts, real block devices, network or root."""
import contextlib
import hashlib
from pathlib import Path
import struct
import subprocess as sp
import tempfile
import unittest
from unittest.mock import patch
import zipfile
import ota
import slots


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


if __name__=="__main__":
    unittest.main()
