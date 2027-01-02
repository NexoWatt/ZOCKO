"""Offline system update tests. No mounts, real block devices, network or root."""
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess as sp
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch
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
        self.writable=ota.writable
        for k,value in dict(ARCH=self.arch,BOOT=self.boot,STATE=self.state,RUN=self.work/"run",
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

    def test_restart_reclaims_only_owned_staging_and_keeps_one_resume(self):
        ota.RUN.mkdir()
        orphan=ota.RUN/"zocko-ota-fk085ac_"
        orphan.mkdir(mode=0o700)
        (orphan/"system.zip").write_bytes(b"interrupted")
        for name in ("download-0011","download-offline"):
            (self.state/name).mkdir()
            (self.state/name/"system.zip").write_bytes(b"archived")
        old,latest=[self.state/("resume-"+s*64) for s in ("a","b")]
        old.write_bytes(b"old")
        os.utime(old,(1,1))
        latest.write_bytes(b"current")
        personal=self.work/"Downloads"
        personal.mkdir()
        game=personal/"game.zip"
        game.write_bytes(b"keep")
        (self.state/"download-link").symlink_to(personal)
        (ota.RUN/"zocko-ota-abcdefgh").symlink_to(personal)
        (self.state/".system-abcdefgh").write_bytes(b"incomplete")
        (self.state/"preferences").write_bytes(b"{}")
        ota.Updater()
        self.assertEqual({p.name for p in self.state.iterdir()}, {latest.name,"preferences","download-link"})
        self.assertFalse(orphan.exists())
        self.assertEqual(latest.read_bytes(),b"current")
        (self.state/"trial").write_text("B")
        ota.Updater()
        self.assertFalse(latest.exists())
        self.assertEqual(game.read_bytes(),b"keep")
        self.assertEqual((self.state/"trial").read_bytes(),b"B")

    def test_release_source_pinned_across_rename(self):
        new,old="NexoWatt/GALAXIO","NexoWatt/ZOCKO"
        def metadata(project):
            return io.BytesIO(json.dumps(dict(id=1512853468,owner=dict(id=237103456),
                                             full_name=project)).encode())
        def missing():
            return ota.urllib.error.HTTPError(ota.API+new,404,"",{},None)
        for project,answers in ((new,[]),(old,[missing()])):
            with patch.object(ota,"remote",side_effect=answers+[metadata(project),io.BytesIO(b"[]")]) as get:
                self.assertEqual(ota.releases(),([],project))
                self.assertEqual([x.args[0] for x in get.call_args_list],
                                 [ota.API+new]+([ota.API+old] if project==old else [])+
                                 [ota.API+project+"/releases?per_page=30"])
        for answers in ([metadata(old)], [io.BytesIO(b'{"id":123}')], [metadata(new),missing()],
                        [ota.urllib.error.HTTPError(ota.API+new,403,"",{},None)]):
            with patch.object(ota,"remote",side_effect=answers) as get, self.assertRaises(ota.Failure):
                ota.releases()
            self.assertEqual(get.call_count,len(answers))
        request=ota.urllib.request.Request(ota.API+new)
        with self.assertRaises(ota.Failure):
            ota.Redirects().redirect_request(request,None,302,"",{},"https://release-assets.githubusercontent.com/x")

    def test_select(self):
        def release(v,beta):
            n=slots.name(self.arch,v)
            assets=[dict(name=file,browser_download_url="https://github.com/NexoWatt/ZOCKO/releases/download/"+"v"+v+"/"+file,
                         size=1024,state="uploaded") for file in (n,n+".sig")]
            return dict(tag_name="v"+v,prerelease=beta,draft=False,assets=assets)
        r=release("0.12.0",False)
        b=release("0.13.0",True)
        self.assertEqual(ota.select([r,b],False,self.arch,"NexoWatt/ZOCKO")[0],"0.12.0")
        self.assertEqual(ota.select([r,b],True,self.arch,"NexoWatt/ZOCKO")[0],"0.13.0")
        self.assertIsNone(ota.select([r,b],True,"aarch64","NexoWatt/ZOCKO"))
        self.assertIsNone(ota.select([release("0.10.0",False)],True,self.arch,"NexoWatt/ZOCKO"))
        self.assertIsNone(ota.select([dict(r,draft=True)],True,self.arch,"NexoWatt/ZOCKO"))
        new="NexoWatt/GALAXIO"
        for a in r["assets"]:
            self.assertIsNone(ota.select([r],False,self.arch,new))
            a["browser_download_url"]=a["browser_download_url"].replace("NexoWatt/ZOCKO",new)
        self.assertEqual(ota.select([r],False,self.arch,new)[0],"0.12.0")
        self.assertIsNone(ota.select([r],False,self.arch,"NexoWatt/ZOCKO"))
        r["assets"][0]["browser_download_url"]="https://example.org"
        b["assets"].pop()
        self.assertIsNone(ota.select([r,b],True,self.arch,"NexoWatt/ZOCKO"))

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

    def test_transfer_guard(self):
        marker = self.work / "disk-activity"
        marker.touch()
        service = ota.Updater(marker)
        with marker.open("rb") as session:
            ota.fcntl.flock(session, ota.fcntl.LOCK_EX)
            with self.assertRaises(ota.Failure), service.transfer_guard():
                self.fail("overlap")
            ota.fcntl.flock(session, ota.fcntl.LOCK_UN)
            with service.transfer_guard(), self.assertRaises(BlockingIOError):
                ota.fcntl.flock(session, ota.fcntl.LOCK_EX | ota.fcntl.LOCK_NB)
            ota.fcntl.flock(session, ota.fcntl.LOCK_EX | ota.fcntl.LOCK_NB)

    def test_storage_actual_capacity_and_expansion(self):
        service=ota.Updater()
        info=shutil.disk_usage(self.work)
        values={self.state:info._replace(free=46671*ota.MIB+4096,total=54886*ota.MIB),
                self.boot:info._replace(free=1306*ota.MIB,total=3072*ota.MIB)}
        with patch.object(ota.shutil,"disk_usage",side_effect=values.__getitem__), \
             patch.object(ota,"devices",return_value=(None,self.parts,"B",110000000,120000000)):
            data=service.handle(dict(action="ota-storage"))
        self.assertEqual((data["freeBytes"],data["totalBytes"]),(values[self.state].free,values[self.state].total))
        self.assertEqual((data["bootFreeBytes"],data["bootTotalBytes"]),(1306*ota.MIB,3072*ota.MIB))
        self.assertEqual(data["expandableBytes"],10000000*512)
        self.assertEqual(data["slot"],"B")
        self.assertTrue(data["expand"])
        self.assertFalse(data["cleanupBytes"] or data["cleanupToken"])

    def test_storage_removes_only_confirmed_incomplete_offer_and_preserves_everything_else(self):
        self.online()
        self.partial.write_bytes(b"partial")
        protected=[self.state/"preferences",self.state/"game-clock.json",self.state/"previous.json",self.state/"retained.json",
                   self.state/"pi-boot.json",self.state/("resume-"+"0"*64),self.state/"rom.zip",
                   self.work/"savegame",self.boot/"game.zip"]
        for file in protected:file.write_bytes(b"user-data")
        protected.extend(self.parts.values())
        before={file:file.read_bytes() for file in protected}
        info=self.service.handle(dict(action="ota-storage"))
        allocated=self.partial.stat().st_blocks*512
        self.assertEqual(info["cleanupBytes"],allocated)
        self.assertRegex(info["cleanupToken"],r"^[a-f0-9]{64}$")
        req=dict(action="ota-clean",confirm="yes",token=info["cleanupToken"])
        for bad in [dict(action="ota-clean"),dict(req,token="0"*64),dict(req,confirm="no"),
                    dict(req,filename="game.zip"),dict(req,token=None)]:
            with self.assertRaises(ota.Failure):self.service.handle(bad)
            self.assertTrue(self.partial.is_file())
        self.assertTrue(self.service.handle(dict(action="ota-status"))["resume"])
        reply=self.service.handle(req)
        self.assertEqual(reply["removedBytes"],allocated)
        self.assertFalse(self.partial.exists())
        self.assertFalse(reply["cleanupToken"] or reply["cleanupBytes"])
        self.assertFalse(self.service.handle(dict(action="ota-status"))["resume"])
        self.assertEqual(self.service.offer,self.online_offer)
        with self.assertRaises(ota.Failure):self.service.handle(req)
        self.assertEqual({file:file.read_bytes() for file in protected},before)
        ota.remote.assert_not_called()

    def test_storage_refuses_stale_preview_and_untrusted_files(self):
        self.online()
        self.partial.write_bytes(b"partial")
        token=self.service.storage()["cleanupToken"]
        req=dict(action="ota-clean",confirm="yes",token=token)
        def blocked():
            with self.assertRaises(ota.Failure):self.service.handle(req)
            self.assertTrue(os.path.lexists(self.partial))
        self.partial.write_bytes(b"changed")
        blocked()
        self.partial.write_bytes(self.package.read_bytes())
        self.assertFalse(self.service.storage()["cleanupToken"])
        blocked()
        user=self.work/"save"
        user.write_bytes(b"important")
        self.partial.unlink()
        self.partial.symlink_to(user)
        self.assertFalse(self.service.storage()["cleanupBytes"])
        blocked()
        self.partial.unlink()
        self.partial.hardlink_to(user)
        self.assertFalse(self.service.storage()["cleanupBytes"])
        blocked()
        self.partial.unlink()
        self.partial.mkdir()
        self.assertFalse(self.service.storage()["cleanupBytes"])
        blocked()
        self.partial.rmdir()
        self.partial.write_bytes(b"partial")
        self.partial.chmod(0o666)
        self.assertFalse(self.service.storage()["cleanupBytes"])
        blocked()
        self.partial.chmod(0o600)
        with patch.object(ota.os,"geteuid",return_value=os.geteuid()+1):
            self.assertFalse(self.service.storage()["cleanupBytes"])
            blocked()
        alias=self.work/"alias"
        alias.symlink_to(self.state,target_is_directory=True)
        with patch.object(ota,"STATE",alias):
            self.assertFalse(self.service.storage()["cleanupBytes"])
            blocked()
        self.assertEqual(user.read_bytes(),b"important")

    def test_storage_refuses_active_pending_trial_usb_or_locked_operation(self):
        self.online()
        self.partial.write_bytes(b"partial")
        marker=self.work/"session"
        marker.touch()
        self.service.session_marker=marker
        req=dict(action="ota-clean",confirm="yes",token=self.service.storage()["cleanupToken"])
        self.assertTrue(req["token"])
        def blocked():
            self.assertFalse(self.service.storage()["cleanupToken"])
            with self.assertRaises(ota.Failure):self.service.handle(req)
            self.assertEqual(self.partial.read_bytes(),b"partial")
        for field,value in (("busy",True),("ok",False),("usb_offer",object()),("offer",None)):
            with patch.object(self.service,field,value):blocked()
        for name in ("ready","pending","trial"):
            path=self.state/name
            path.write_text("A")
            blocked()
            self.assertEqual(path.read_text(),"A")
            path.unlink()
            path.symlink_to("missing")
            blocked()
            path.unlink()
        with marker.open("rb") as session:
            for mode in (ota.fcntl.LOCK_SH,ota.fcntl.LOCK_EX):
                ota.fcntl.flock(session,mode|ota.fcntl.LOCK_NB)
                blocked()
        self.assertTrue(self.service.storage()["cleanupToken"])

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

    def test_fresh_pc_uses_5_gib_while_pi_remains_unchanged(self):
        old=((1,3072,12),(3073,1024,131),(4097,1024,131),(5121,2047,131))
        pc=((1,5120,12),(5121,5120,131),(10241,5120,131),(15361,2047,131))
        self.assertEqual(slots.image_parts("aarch64"),old)
        self.assertEqual(slots.image_bytes("aarch64"),7*1024**3)
        self.assertEqual(slots.image_parts("x86_64"),pc)
        self.assertEqual(slots.image_bytes("x86_64"),17*1024**3)
        self.assertEqual(slots.card_parts(3072,"x86_64"),old)
        self.assertEqual(slots.card_parts(5120,"x86_64",1024),
                         ((1,5120,12),(5121,1024,131),(6145,1024,131),(7169,2047,131)))
        for fat,arch,slot in ((3072,"x86_64",5120),(3072,"aarch64",5120),(40960,"aarch64",5120),
                              (5120,"x86_64",4096),(5120,"x86_64",5121)):
            with self.assertRaises(ValueError):
                slots.card_parts(fat,arch,slot)
        for size in (3071,3073,4096,5119,5121,8192,40960):
            with self.assertRaises(ValueError):
                slots.card_parts(size,"x86_64")
        with self.assertRaises(ValueError):
            slots.card_parts(5120,"aarch64")
        with self.assertRaises(ValueError):
            slots.image_parts("unknown")

    def test_pc_ota_accepts_only_consistent_old_and_new_layouts(self):
        tag=slots.marker("x86_64").encode()
        for fat,slot in ((3072,1024),(5120,1024),(5120,5120)):
            parts=slots.card_parts(fat,"x86_64",slot)
            raw=bytearray(512)
            raw[-2:]=b"\x55\xaa"
            for i,(start,length,kind) in enumerate(parts):
                struct.pack_into("<B3xII",raw,450+i*16,kind,start*2048,length*2048)
            sectors=(fat+2*slot+2048)*2048
            used=2047*2048
            self.assertEqual(ota.layout(raw,sectors,tag,"x86_64"),(used,used))
            with self.assertRaises(ota.Failure):
                ota.layout(raw,sectors-1,tag,"x86_64")
            extended=sectors+8192*2048
            limit=used+8192*2048
            self.assertEqual(ota.layout(raw,extended,tag,"x86_64"),(used,limit))
            struct.pack_into("<I",raw,506,limit)
            self.assertEqual(ota.layout(raw,extended,tag,"x86_64"),(limit,limit))
            for pos in (450,454,458,466,470,474,482,486,490,498,502):
                bad=bytearray(raw)
                bad[pos]^=1
                with self.assertRaises(ota.Failure):
                    ota.layout(bad,extended,tag,"x86_64")
            # Only changing the boot partition length must never move live slots.
            struct.pack_into("<I",raw,458,(5120 if fat==3072 else 3072)*2048)
            with self.assertRaises(ota.Failure):
                ota.layout(raw,extended,tag,"x86_64")

    def test_large_pc_rootfs_must_fit_the_actual_target_before_changes(self):
        gib=1024**3
        # A signed PC archive can be valid but too big for an older installation.
        with patch.object(slots,"VERSION",self.v):
            self.new.unlink()
            slots.bundle(self.work,self.arch,self.new)
        def verify_large(z,arch,version):
            names=validate(z,arch,version)
            z.getinfo("rootfs").file_size=gib+4096
            return names
        validate=slots.validate
        with self.parts[3].open("r+b") as f:f.truncate(gib)
        with patch.object(slots,"validate",side_effect=verify_large), \
             patch.object(ota,"retain_active") as retain,patch.object(ota,"copy_system") as copy:
            with self.assertRaisesRegex(ota.Failure,"zu groß"):
                ota.install(self.new,self.v)
            retain.assert_not_called()
            copy.assert_not_called()
        self.assertFalse((self.state/"ready").exists())
        with self.parts[3].open("r+b") as f:f.truncate(5*gib)
        ota.check_slot_fit(self.parts[3],gib+4096)
        with self.assertRaises(ota.Failure):ota.check_slot_fit(self.parts[3],5*gib)
        with patch.object(ota,"ARCH","aarch64"),self.assertRaises(ota.Failure):
            ota.check_slot_fit(self.parts[3],gib+4096)

    def test_rollback_size_must_fit_physical_slot(self):
        gib=1024**3
        header=bytearray(96)
        header[:4]=b"hsqs"
        struct.pack_into("<Q",header,40,gib+123)
        with self.parts[2].open("wb") as f:
            f.write(header)
            f.truncate(gib)
        with self.assertRaises(ota.Failure):ota.system_size(self.parts[2])
        with self.parts[2].open("r+b") as f:f.truncate(5*gib)
        self.assertEqual(ota.system_size(self.parts[2]),gib+4096)
        with patch.object(ota,"ARCH","aarch64"),self.assertRaises(ota.Failure):
            ota.system_size(self.parts[2])

    def test_windows_large_rom_cards_only_exact_contiguous_pi_layouts(self):
        for size in (3,8,16,40,88,176):
            raw=bytearray(512)
            raw[-2:]=b"\x55\xaa"
            parts=slots.card_parts(1024*size,"aarch64")
            self.assertEqual(parts[0],(1,1024*size,12))
            self.assertEqual([p[1] for p in parts[1:]],[1024,1024,2047])
            cursor=1
            for i,(start,length,kind) in enumerate(parts):
                self.assertEqual(cursor,start)
                struct.pack_into("<B3xII",raw,450+i*16,kind,start*2048,length*2048)
                cursor+=length
            sectors=cursor*2048+7*1024*2048
            tag=slots.marker("aarch64").encode()
            self.assertEqual(ota.layout(raw,sectors,tag,"aarch64"),(2047*2048,(2047+7168)*2048))
            with self.assertRaises(ota.Failure):
                ota.layout(raw,cursor*2048-1,tag,"aarch64")
            for pos in (450,454,458,466,470,474,482,486,490,498,502):
                bad=bytearray(raw)
                bad[pos]^=1
                with self.assertRaises(ota.Failure):
                    ota.layout(bad,sectors,tag,"aarch64")
            struct.pack_into("<I",raw,506,(2047+7168)*2048)
            self.assertEqual(ota.layout(raw,sectors,tag,"aarch64"),((2047+7168)*2048,)*2)
            if size!=3:
                with self.assertRaises(ota.Failure):
                    ota.layout(raw,sectors,slots.marker("x86_64").encode(),"x86_64")
        for size in (0, 2048, 16383, 16385, 20480, 9999999):
            with self.assertRaises(ValueError):
                slots.card_parts(size,"aarch64")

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

    def pi_bundle(self):
        ota.ARCH="aarch64"
        files=self.boot/"A"
        (files/"vmlinuz").unlink()
        (files/"kernel_2712.img").write_bytes(bytes(56)+b"ARM\x64"+b"x"*(4*slots.MIB-60))
        (files/"initramfs").write_bytes(b"\x1f\x8btest")
        body=bytes(32)+b"raspberrypi,5-model-b\0"
        tree=struct.pack(">II",0xd00dfeed,8+len(body))+body
        for name in ota.PI_TREES:(files/name).write_bytes(tree)
        (files/"overlays").mkdir()
        (files/"overlays/README").write_bytes(b"ZOCKO")
        for name in ["vc4-kms-v3d-pi5.dtbo","vc4-kms-v3d.dtbo","overlay_map.dtb"]+[f"{i}.dtbo" for i in range(387)]:
            (files/"overlays"/name).write_bytes(tree)
        (self.boot/"config.txt").write_bytes(slots.config("A"))
        (self.boot/"tryboot.txt").write_bytes(slots.config("A"))
        with patch.object(slots,"VERSION",self.v):
            self.new.unlink()
            slots.bundle(self.work,ota.ARCH,self.new)

    def test_batch_and_verify_pi_firmware(self):
        self.pi_bundle()
        events=[]
        with patch.object(ota,"sync_boot",wraps=ota.sync_boot) as barrier, \
                patch.object(ota.os,"sync",side_effect=AssertionError("global sync")), \
                patch.object(ota.os,"fsync",wraps=os.fsync) as flush:
            ota.install(self.new,self.v,events.append)
        self.assertEqual(barrier.call_count,2)
        # Root, cmdline, tryboot, Pi manifest, readiness marker and directory.
        self.assertEqual(flush.call_count,6)
        for name in ("System schreiben","System prüfen","Startdateien"):
            self.assertIn(name+" 0 %",events)
            self.assertIn(name+" 100 %",events)
        self.assertEqual(events[-1],"Startdateien 100 %")
        with zipfile.ZipFile(self.new) as package:
            names=slots.validate(package,ota.ARCH,self.v)
            self.assertEqual(len(names),396)
            for name in names:
                self.assertEqual((self.boot/"B"/name[5:]).read_bytes(),package.read(name))
        self.assertEqual((self.boot/"config.txt").read_bytes(),slots.config("A"))
        self.assertEqual((self.boot/"tryboot.txt").read_bytes(),slots.config("B"))
        self.assertEqual((self.state/"ready").read_text(),"B")
        self.assertFalse((self.state/"trial").exists())

    def test_pi_recheck_missing_or_modified_tree_before_reboot(self):
        self.pi_bundle()
        ota.save_record("game-clock.json",{"enabled":True})
        clock=self.state/"game-clock.json"
        saved=clock.read_bytes()
        dtb=self.boot/"B/bcm2712-rpi-5-b.dtb"
        dtb.parent.mkdir()
        shutil.copyfile(self.boot/"A"/dtb.name,dtb)
        original=dtb.stat().st_ino
        ota.install(self.new,self.v)
        self.assertEqual(original,dtb.stat().st_ino)
        for alteration in ("missing","changed","selector"):
            if alteration=="missing":dtb.unlink()
            elif alteration=="changed":
                data=bytearray(dtb.read_bytes())
                data[20]=1
                dtb.write_bytes(data)
            else:(self.boot/"tryboot.txt").write_bytes(slots.config("A"))
            with self.assertRaisesRegex(ota.Failure,"bcm2712-rpi-5-b.dtb|Teststart-Datei"):
                ota.arm()
            self.assertFalse((self.state/"ready").exists())
            self.assertFalse((self.state/"trial").exists())
            self.assertEqual((self.boot/"config.txt").read_bytes(),slots.config("A"))
            self.assertEqual(self.parts[2].read_bytes(),b"untouched")
            self.assertEqual(clock.read_bytes(),saved)
            ota.install(self.new,self.v)
        with patch.object(ota.Path,'touch') as touch, patch.object(ota.os,"sync"):
            ota.arm()
            touch.assert_called_once()
            self.assertEqual((self.state/"trial").read_text(),"B")
            self.slot="B"
            self.assertIn("bestätigt",ota.confirm())
            self.assertEqual((self.boot/"config.txt").read_bytes(),slots.config("B"))
            self.assertEqual(clock.read_bytes(),saved)

    def test_pi_bad_tree_fails_before_writing(self):
        self.pi_bundle()
        (self.boot/"A/bcm2712-rpi-5-b.dtb").write_bytes(b"truncated")
        with patch.object(slots,"VERSION",self.v):
            self.new.unlink()
            slots.bundle(self.work,ota.ARCH,self.new)
        with self.assertRaisesRegex(ota.Failure,"bcm2712-rpi-5-b.dtb"):
            ota.install(self.new,self.v)
        self.assertEqual(self.parts[3].read_bytes(),b"untouched")
        self.assertFalse((self.state/"ready").exists())

    def test_batch_failure_never_marks_ready(self):
        self.pi_bundle()
        def corrupt(fd):
            (self.boot/"B/kernel_2712.img").write_bytes(b"broken")
        for failure in (ota.Failure("syncfs"),corrupt):
            with patch.object(ota,"sync_boot",side_effect=failure), \
                    patch.object(ota,"writable",self.writable), \
                    patch.object(ota.sp,"run") as mount:
                with self.assertRaises(ota.Failure):
                    ota.install(self.new,self.v)
            self.assertIn("remount,ro,",mount.call_args.args[0][2])
            self.assertFalse((self.state/"ready").exists())
            self.assertEqual((self.boot/"config.txt").read_bytes(),slots.config("A"))
            self.assertEqual((self.boot/"tryboot.txt").read_bytes(),slots.config("A"))
            self.assertEqual(self.parts[2].read_bytes(),b"untouched")

    def test_ready_waits_for_durable_marker(self):
        with patch.object(ota.os,"fsync",side_effect=[None,OSError("directory flush")]):
            with self.assertRaises(OSError):
                ota.publish_ready("B")
        self.assertFalse((self.state/"ready").exists())

    def test_worker_launch_failure_does_not_leave_console_busy(self):
        service=ota.Updater()
        with patch.object(threading.Thread,"start",side_effect=RuntimeError("busy")):
            with self.assertRaises(ota.Failure):service.start(service.install)
        self.assertFalse(service.busy)

    def usb_source(self,synchronous=True):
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
        if synchronous:
            thread=patch.object(ota.threading.Thread,"start",lambda t:t.run())
            thread.start()
            self.addCleanup(thread.stop)
        self.confirm=dict(action="ota-usb-install",confirm="yes",version=self.v)
        self.package=stick/name
        return self.service.handle

    def online(self):
        self.usb_source()
        def asset(path):
            return dict(size=path.stat().st_size,browser_download_url=str(path),
                        digest="sha256:"+hashlib.sha256(path.read_bytes()).hexdigest())
        self.online_offer=self.v,[asset(self.package),asset(Path(str(self.package)+".sig"))]
        self.service.offer=self.online_offer
        self.download=self.online_offer[1][0]
        self.partial=ota.resume_path(self.download)
        self.confirm["action"]="ota-install"
        self.offsets=[]

    def serve(self,url,offset=0):
        if url.endswith(".sig"):return open(url,"rb")
        self.offsets.append(offset)
        data=self.package.read_bytes()
        reply=io.BytesIO(data[offset:])
        reply.status=206 if offset else 200
        reply.headers={"Content-Range":f"bytes {offset}-{len(data)-1}/{len(data)}",
                       "Content-Length":str(len(data)-offset)}
        return reply

    @contextlib.contextmanager
    def limited_space(self,free=32,boot=192,can_stage=True):
        run=self.work/"ram"
        run.mkdir(exist_ok=True)
        usage=shutil.disk_usage(self.work)
        def capacity(where):
            mib={self.state:free,self.boot:boot,run:3072}[where]
            return usage._replace(free=mib*ota.MIB)
        with patch.object(ota,"RUN",run), patch.object(ota,"ram_fits",return_value=can_stage), \
                patch.object(ota.shutil,"disk_usage",side_effect=capacity), \
                patch.object(ota,"memory_available",return_value=2048*ota.MIB):
            yield run

    def boost_source(self,usb=False):
        # Use the Pi firmware tree, a throwaway signing key and real OpenSSL.
        # Keep the clock checks and final machine restart off the host.
        self.pi_bundle()
        self.arch=ota.ARCH
        self.tryboot=slots.config("A").replace(b"# ZOCKO OS",b"# BOOST ON",1)
        (self.boot/"tryboot.txt").write_bytes(self.tryboot)
        if usb:
            self.usb_source()
            self.service.handle(dict(action="ota-usb"))
        else:
            self.online()
            ota.remote.side_effect=self.serve
        self.stage=dict(self.confirm,action="ota-boost-usb-stage" if usb else "ota-boost-stage")
        self.staged,self.signature=(self.state/name for name in ota.STAGED)
        self.clock=Mock(spec=["check_boost_update","restart_update","check_stock_update"])
        self.clock.check_stock_update.side_effect=ota.Failure("Boost aktiv")
        self.stock_restart=Mock()
        self.installer=Mock(wraps=ota.install)
        run=sp.run
        def verify_only(cmd,**kwargs):
            if cmd[:2]!=["openssl","dgst"]:
                raise AssertionError(cmd)
            return run(cmd,**kwargs)
        self.commands=Mock(side_effect=verify_only)
        for stub in (patch.dict("sys.modules",oc_testboot=self.clock),
                     patch.object(ota,"install",self.installer),
                     patch.object(ota.Updater,"apply_ready",self.stock_restart),
                     patch.object(ota.sp,"run",self.commands)):
            stub.start()
            self.addCleanup(stub.stop)
        ota.save_record("game-clock.json",{"enabled":True})
        self.saved_clock=(self.state/"game-clock.json").read_bytes()

    def assert_boost_untouched(self):
        self.installer.assert_not_called()
        self.clock.restart_update.assert_not_called()
        self.stock_restart.assert_not_called()
        for call in self.commands.call_args_list:
            self.assertEqual(call.args[0][:2],["openssl","dgst"])
        for part in self.parts.values():self.assertEqual(part.read_bytes(),b"untouched")
        self.assertEqual((self.boot/"config.txt").read_bytes(),slots.config("A"))
        self.assertEqual((self.boot/"tryboot.txt").read_bytes(),self.tryboot)
        self.assertEqual((self.state/"game-clock.json").read_bytes(),self.saved_clock)
        self.assertFalse(any((self.state/name).exists() for name in ("ready","trial",ota.MAINTENANCE)))

    def prepare_boost(self):
        result=self.service.handle(self.stage)
        self.assertEqual(result["prepared"],self.v,result)
        self.assertFalse(result["ready"] or result["busy"])
        self.clock.check_boost_update.assert_called_once_with(self.service)
        self.clock.check_stock_update.assert_not_called()
        ota.verify.assert_called_once()
        self.assertEqual(self.staged.read_bytes(),self.package.read_bytes())
        self.assertEqual(self.signature.read_bytes(),Path(str(self.package)+".sig").read_bytes())
        for path in (self.staged,self.signature):
            self.assertEqual(path.stat().st_mode&0o777,0o600)
        self.assert_boost_untouched()

    def stock_resume(self):
        # The boot service has consumed the user's one-time maintenance plan.
        self.tryboot=slots.config("A")
        (self.boot/"tryboot.txt").write_bytes(self.tryboot)
        self.clock.check_stock_update.side_effect=None
        self.service.prepared=""
        self.service.resuming=self.v
        self.service.start(self.service.install_staged)
        self.assertFalse(self.service.resuming or self.service.busy)
        self.assertFalse(self.staged.exists() or self.signature.exists())
        self.assertEqual(ota.verify.call_count,2)
        self.assertEqual(ota.verify.call_args.args,(self.staged,self.signature))

    def test_boost_online_continues_download_and_rechecks_at_stock(self):
        self.boost_source()
        self.partial.write_bytes(self.package.read_bytes()[:7777])
        self.prepare_boost()
        self.assertFalse(self.partial.exists())
        ota.remote.reset_mock()
        self.stock_resume()
        self.assertEqual(self.offsets,[7777])
        ota.remote.assert_not_called()
        self.assertEqual(self.clock.check_stock_update.call_count,2)
        self.installer.assert_called_once()
        self.assertEqual(self.parts[3].read_bytes(),self.root)
        self.assertEqual((self.state/"ready").read_text(),"B")
        self.stock_restart.assert_called_once()

    def test_boost_usb_cancel_requires_matching_confirmation(self):
        self.boost_source(usb=True)
        self.prepare_boost()
        self.attached.clear()
        cancel=dict(self.stage,action="ota-boost-cancel")
        for invalid in (dict(cancel,confirm="no"),dict(cancel,version="0.11.0"),dict(cancel,path="x")):
            with self.assertRaises(ota.Failure):self.service.handle(invalid)
        self.assertTrue(self.staged.exists() and self.signature.exists())
        result=self.service.handle(cancel)
        self.assertFalse(result["prepared"] or self.staged.exists() or self.signature.exists())
        with self.assertRaises(ota.Failure):self.service.handle(dict(cancel,action="ota-boost-apply"))
        self.assert_boost_untouched()
        ota.remote.assert_not_called()

    def test_boost_cannot_resume_installation_before_stock_boot(self):
        self.boost_source()
        self.prepare_boost()
        self.service.resuming=self.v
        self.service.start(self.service.install_staged)
        self.clock.check_stock_update.assert_called_once_with(self.service)
        ota.verify.assert_called_once()
        self.assertFalse(self.service.resuming or self.staged.exists() or self.signature.exists())
        self.assert_boost_untouched()

    def test_boost_usb_bad_signature_cannot_prepare(self):
        self.boost_source(usb=True)
        self.package.write_bytes(b"X"+self.package.read_bytes()[1:])
        result=self.service.handle(self.stage)
        self.assertIn("Signatur",result["message"])
        ota.verify.assert_called_once()
        self.assertFalse(result["prepared"] or self.staged.exists() or self.signature.exists())
        self.assert_boost_untouched()

    def test_boost_rejects_signed_package_for_different_version(self):
        self.boost_source()
        self.service.offer="0.13.0",self.online_offer[1]
        with patch.object(slots,"validate",wraps=slots.validate) as validate:
            result=self.service.handle(dict(self.stage,version="0.13.0"))
            validate.assert_called_once()
        ota.verify.assert_called_once()
        self.assertFalse(result["prepared"] or self.staged.exists() or self.signature.exists())
        self.assert_boost_untouched()

    def test_boost_cannot_use_volatile_ram_for_staging(self):
        self.boost_source()
        with self.limited_space():
            result=self.service.handle(self.stage)
        self.assertTrue(result["storageHelp"])
        self.assertFalse(result["prepared"] or self.staged.exists() or self.signature.exists())
        ota.remote.assert_not_called()
        self.assert_boost_untouched()

    def test_boost_usb_tamper_before_stock_resume_fails_signature(self):
        self.boost_source(usb=True)
        self.prepare_boost()
        self.attached.clear()
        # The ZIP still parses, but the original signature no longer matches.
        with self.staged.open("ab") as package:package.write(b"X")
        self.stock_resume()
        self.assertIn("Signatur",self.service.message)
        self.assert_boost_untouched()
        ota.remote.assert_not_called()

    def test_ram_stages_online_resume_before_overwriting_inactive_slot(self):
        self.online()
        self.partial.write_bytes(self.package.read_bytes()[:7777])
        ota.remote.side_effect=self.serve
        with self.limited_space() as ram:
            result=self.service.handle(self.confirm)
            self.assertTrue(result["ready"],result)
            self.assertFalse(result["storageHelp"])
            self.assertEqual(self.offsets,[7777])
            self.assertEqual(ota.verify.call_args.args[0].parent.parent,ram)
            self.assertEqual(list(ram.iterdir()),[])
            self.assertFalse(self.partial.exists())
            self.assertEqual(self.parts[2].read_bytes(),b"untouched")
            self.assertEqual(self.parts[3].read_bytes(),self.root)
            self.assertEqual((self.state/"ready").read_text(),"B")

    def test_ram_stages_usb_from_b_to_a(self):
        ota.save_record("game-clock.json",{"enabled":True})
        clock=self.state/"game-clock.json"
        saved=clock.read_bytes()
        call=self.usb_source()
        self.slot="B"
        (self.work/"active").write_text("B")
        call(dict(action="ota-usb"))
        with self.limited_space() as ram:
            result=call(self.confirm)
            self.assertTrue(result["ready"],result)
            self.assertEqual(ota.verify.call_args.args[0].parent.parent,ram)
            self.assertFalse(list(ram.iterdir()))
            self.assertEqual(self.parts[2].read_bytes(),self.root)
            self.assertEqual(self.parts[3].read_bytes(),b"untouched")
            self.assertEqual((self.state/"ready").read_text(),"A")
            self.assertEqual(clock.read_bytes(),saved)
            ota.remote.assert_not_called()

    def test_ram_staging_fails_closed_on_bad_signature(self):
        call=self.usb_source()
        Path(str(self.package)+".sig").write_bytes(b"broken")
        call(dict(action="ota-usb"))
        with self.limited_space() as ram:
            result=call(self.confirm)
            self.assertIn("Signatur",result["message"])
            self.assertFalse(list(ram.iterdir()))
            self.assertFalse(result["ready"])
            self.assertEqual(self.parts[2].read_bytes(),b"untouched")
            self.assertEqual(self.parts[3].read_bytes(),b"untouched")

    def test_stop_before_slot_write_if_resource_pressure_or_boot_full(self):
        self.online()
        ota.remote.side_effect=self.serve
        with self.limited_space(boot=1) as ram:
            result=self.service.handle(self.confirm)
            self.assertTrue(result["storageHelp"])
            self.assertIn("Startpartition",result["message"])
            self.assertFalse(list(ram.iterdir()))
        self.service.offer=self.online_offer
        with self.limited_space() as ram:
            ota.memory_available.side_effect=[2048*ota.MIB,256*ota.MIB]
            result=self.service.handle(self.confirm)
            self.assertTrue(result["storageHelp"])
            self.assertIn("Arbeitsspeicher",result["message"])
            self.assertFalse(list(ram.iterdir()))
        self.assertEqual(self.parts[2].read_bytes(),b"untouched")
        self.assertEqual(self.parts[3].read_bytes(),b"untouched")

    def test_space_error_keeps_offer_and_reports_correct_partition(self):
        self.online()
        for free,possible in [(1,True),(39,False)]:
            with self.limited_space(free=free,can_stage=possible):
                result=self.service.handle(self.confirm)
                self.assertTrue(result["storageHelp"])
                self.assertIn("Datenpartition",result["message"])
                self.assertEqual(result["version"],self.v)
                info=self.service.handle(dict(action="ota-storage"))
                self.assertEqual((info["slot"],info["freeMiB"],info["bootFreeMiB"]),("A",free,192))
                ota.remote.assert_not_called()
        ota.remote.side_effect=self.serve
        self.assertTrue(self.service.handle(self.confirm)["ready"])
        self.assertFalse(self.service.handle(dict(action="ota-status"))["storageHelp"])

    def test_ram_staging_is_bounded_and_only_for_tmpfs(self):
        mount=self.work/"mountinfo"
        mem=self.work/"meminfo"
        def proc(path):
            return {"/proc/meminfo":mem,"/proc/self/mountinfo":mount}[path]
        usage=shutil.disk_usage(self.work)
        with patch.object(ota,"Path",side_effect=proc), patch.object(ota.shutil,"disk_usage") as disk:
            disk.return_value=usage._replace(free=3072*ota.MIB)
            mount.write_text(f"34 1 0:27 / {ota.RUN} rw - tmpfs tmpfs rw\n")
            mem.write_text("MemAvailable: 3145728 kB\n")
            self.assertTrue(ota.ram_fits(640*ota.MIB))
            disk.return_value=usage._replace(free=680*ota.MIB)
            self.assertFalse(ota.ram_fits(640*ota.MIB))
            disk.return_value=usage._replace(free=3072*ota.MIB)
            mem.write_text("MemAvailable: 1024000 kB\n")
            self.assertFalse(ota.ram_fits(640*ota.MIB))
            mem.write_text("MemAvailable: 3145728 kB\n")
            mount.write_text(f"34 1 0:27 / {ota.RUN} rw - ext4 data rw\n")
            self.assertFalse(ota.ram_fits(640*ota.MIB))

    def test_interrupted_ram_download_drops_scratch_and_preserves_disk_prefix(self):
        self.online()
        prefix=self.package.read_bytes()[:7777]
        self.partial.write_bytes(prefix)
        ota.remote.side_effect=TimeoutError
        with self.limited_space() as ram,patch.object(ota.time,"sleep"):
            result=self.service.handle(self.confirm)
            self.assertIn("RAM freigegeben",result["message"])
            self.assertTrue(result["resume"])
            self.assertEqual(self.partial.read_bytes(),prefix)
            self.assertFalse(list(ram.iterdir()))
        self.assertEqual(self.parts[3].read_bytes(),b"untouched")

    def test_ram_pressure_while_copying_resume_keeps_disk_and_slots(self):
        self.online()
        prefix=self.package.read_bytes()[:7777]
        self.partial.write_bytes(prefix)
        with self.limited_space() as ram:
            ota.memory_available.side_effect=[2048*ota.MIB,256*ota.MIB]
            result=self.service.handle(self.confirm)
            self.assertTrue(result["storageHelp"])
            self.assertIn("Arbeitsspeicher",result["message"])
            self.assertFalse(list(ram.iterdir()))
        ota.remote.assert_not_called()
        self.assertEqual(self.partial.read_bytes(),prefix)
        self.assertEqual(self.parts[3].read_bytes(),b"untouched")

    def test_partial_timeout_retry_restart_and_real_signature(self):
        self.online()
        def drop(url,offset=0):
            if url.endswith(".sig"):return self.serve(url)
            self.offsets.append(offset)
            if not offset:return io.BytesIO(self.package.read_bytes()[:7777])
            raise TimeoutError
        ota.remote.side_effect=drop
        with patch.object(ota,"time",wraps=ota.time) as clock:
            pause=clock.sleep=unittest.mock.Mock()
            result=self.service.handle(self.confirm)
            self.assertEqual(pause.call_count,len(ota.DELAYS))
            self.assertIn("unterbrochen",result["message"])
            self.assertTrue(result["resume"])
            self.assertFalse(result["ready"])
        self.assertEqual(self.partial.stat().st_size,7777)
        self.assertEqual(self.parts[3].read_bytes(),b"untouched")
        ota.verify.assert_not_called()
        service=ota.Updater()
        service.ok=True
        service.offer=self.online_offer
        ota.remote.side_effect=self.serve
        free=128*ota.MIB+self.download["size"]-7777+1
        usage=shutil.disk_usage(self.work)._replace(free=free)
        with patch.object(ota.shutil,"disk_usage",return_value=usage):
            # The boot partition has different requirements.
            with patch.object(ota,"install") as install:
                result=service.handle(self.confirm)
                install.assert_called_once()
        self.assertEqual(self.offsets,[0]+[7777]*(len(ota.DELAYS)+1))
        self.assertFalse(self.partial.exists())
        ota.verify.assert_called_once()

    def test_short_download_automatic_resume_and_apply_failure(self):
        self.online()
        def cut(url,offset=0):
            if not offset and not url.endswith(".sig"):
                self.offsets.append(offset)
                return io.BytesIO(self.package.read_bytes()[:123])
            return self.serve(url,offset)
        ota.remote.side_effect=cut
        with patch.object(ota,"DELAYS",(0,0)):
            self.assertTrue(self.service.handle(self.confirm)["ready"])
        self.assertEqual(self.offsets,[0,123])
        self.assertEqual(self.parts[3].read_bytes(),self.root)
        ota.verify.assert_called_once()
        with patch.object(ota.sp,"run",side_effect=OSError),self.assertRaises(ota.Failure):
            self.service.handle(dict(action="ota-apply",confirm="yes"))
        self.assertEqual((self.state/"ready").read_text(),"B")
        self.assertFalse((self.state/"trial").exists())
        self.assertEqual((self.boot/"grubenv").read_bytes(),slots.env('A'))

    def test_ignore_range_replaces_partial_and_stale_file(self):
        self.online()
        self.partial.write_bytes(b"bad")
        stale=ota.resume_path(dict(self.download,digest="changed"))
        stale.write_bytes(b"obsolete")
        ota.remote.side_effect=lambda url,offset=0: self.serve(url)
        self.assertTrue(self.service.handle(self.confirm)["ready"])
        self.assertFalse(stale.exists())
        self.assertFalse(self.partial.exists())
        self.assertEqual(self.parts[3].read_bytes(),self.root)

    def test_broken_persisted_prefix_is_reloaded(self):
        self.online()
        self.partial.write_bytes(b"bad")
        ota.remote.side_effect=self.serve
        with patch.object(ota,"DELAYS",(0,0)):
            self.assertTrue(self.service.handle(self.confirm)["ready"])
        self.assertEqual(self.offsets,[3,0])

    def test_reject_wrong_range(self):
        self.online()
        self.partial.write_bytes(b"old")
        def wrong(url,offset=0):
            reply=self.serve(url,offset)
            if offset:reply.headers["Content-Range"]="bytes 0-1/2"
            return reply
        ota.remote.side_effect=wrong
        result=self.service.handle(self.confirm)
        self.assertFalse(result["ready"])
        self.assertIn("Abschnitt",result["message"])
        self.assertEqual(self.partial.read_bytes(),b"old")
        ota.verify.assert_not_called()

    def test_no_retry_local_error_or_untrusted_redirect(self):
        self.online()
        self.partial.symlink_to(self.parts[2])
        result=self.service.handle(self.confirm)
        self.assertFalse(result["ready"])
        self.assertEqual(self.parts[2].read_bytes(),b"untouched")
        ota.remote.assert_not_called()
        with self.assertRaises(ota.Failure):
            ota.Redirects().redirect_request(None,None,302,"",{},"http://github.com/download")
        with self.assertRaises(ota.Failure):
            ota.Redirects().redirect_request(None,None,302,"",{},"https://other.invalid/download")

    def test_temporary_server_failure_and_rejected_range(self):
        self.online()
        self.partial.write_bytes(b"partial")
        offsets=[]
        def unavailable(url,offset=0):
            if url.endswith(".sig"):return self.serve(url)
            offsets.append(offset)
            if len(offsets)<=2:
                code=503 if len(offsets)==1 else 416
                raise ota.urllib.error.HTTPError(url,code,"",{},None)
            return self.serve(url,offset)
        ota.remote.side_effect=unavailable
        with patch.object(ota,"time",wraps=ota.time) as clock:
            pause=clock.sleep=unittest.mock.Mock()
            self.assertTrue(self.service.handle(self.confirm)["ready"])
            self.assertEqual(pause.call_count,2)
        self.assertEqual(offsets,[7,7,0])
        ota.verify.assert_called_once()

    def test_bad_whole_digest_never_writes_inactive_slot(self):
        self.online()
        self.download["digest"]="sha256:"+"0"*64
        ota.remote.side_effect=self.serve
        result=self.service.handle(self.confirm)
        self.assertIn("Prüfsumme",result["message"])
        self.assertFalse(result["ready"])
        self.assertEqual(self.parts[3].read_bytes(),b"untouched")
        self.assertFalse(list(self.state.glob("resume-*")))
        ota.verify.assert_not_called()

    def test_range_header_preserved_by_github_redirect(self):
        url="https://github.com/NexoWatt/ZOCKO/releases/download/"+"v0.12.0/test"
        with patch.object(ota.urllib.request,"build_opener") as factory:
            ota.remote(url,321)
            req=factory.return_value.open.call_args.args[0]
        dest="https://release-assets.githubusercontent.com/download"
        follow=ota.Redirects().redirect_request(req,None,302,"",{},dest)
        self.assertEqual(follow.get_header("Range"),"bytes=321-")
        self.assertEqual(follow.get_header("Accept-encoding"),"identity")

    def test_background_status_during_download(self):
        call=self.usb_source(synchronous=False)
        def asset(path):
            return dict(size=path.stat().st_size,browser_download_url=str(path))
        self.service.offer=self.v,[asset(self.package),asset(Path(str(self.package)+".sig"))]
        paused,release=threading.Event(),threading.Event()
        worker=[]
        def download(url):
            if url==str(self.package):
                worker.append(threading.current_thread())
                paused.set()
                if not release.wait(5):raise TimeoutError
            return open(url,"rb")
        ota.remote.side_effect=download
        try:
            started=call(dict(self.confirm,action="ota-install"))
            self.assertTrue(started["installing"])
            self.assertTrue(paused.wait(2))
            status=call(dict(action="ota-status"))
            self.assertTrue(status["busy"] and status["installing"])
            self.assertFalse(status["ready"])
            self.assertIn("Download 0 %",status["message"])
            with self.assertRaises(ota.Failure):call(dict(action="ota-apply",confirm="yes"))
        finally:
            release.set()
            if worker:worker[0].join(5)
        done=call(dict(action="ota-status"))
        self.assertFalse(done["busy"] or done["installing"])
        self.assertTrue(done["ready"],done)
        self.assertEqual((self.boot/"grubenv").read_bytes(),slots.env("A"))

    def test_usb_offline_install_and_manual_test(self):
        call=self.usb_source()
        self.assertFalse((self.state/"game-clock.json").exists())
        with patch.object(usb_update,"_mounted",side_effect=AssertionError("mounted on detection")):
            self.assertTrue(call(dict(action="ota-usb-status"))["usbPresent"])
        self.service.offer=("0.99.0",[])
        find=usb_update.find
        def scanning(arch,current):
            status=call(dict(action="ota-status"))
            self.assertTrue(status["busy"])
            self.assertFalse(status["installing"])
            return find(arch,current)
        with patch.object(usb_update,"find",scanning):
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
        self.assertFalse((self.state/"game-clock.json").exists())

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
