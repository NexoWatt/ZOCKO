"""Small synthetic FAT images. No downloads, release keys or real emulator binaries."""
import hashlib
import json
from pathlib import Path
import shutil
import struct
import subprocess as sp
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import prepare_image as prep
from prepare_image import cores, slots


class PrivateImageTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.pins = {name: {} for name in cores.required("aarch64")}
        for mod, key, value in (
                (slots, "PARTS", ((1, 64, 12), (65, 1, 131), (66, 1, 131), (67, 1, 131))),
                (slots, "PC_FAT_MIB", 80),
                (slots, "PC_SLOT_MIB", 5),
                (cores, "PINS", self.pins), (prep, "KEY", self.root / "dummy.pub")):
            change = patch.object(mod, key, value)
            change.start()
            self.addCleanup(change.stop)

    def fake_archives(self, arch):
        folder = self.root / arch
        folder.mkdir()
        for name, spec in self.pins.items():
            raw = b"\x7fELF\x02\x01" + bytes(10) + struct.pack(
                "<HH", 3, 183 if arch == "aarch64" else 62) + name.encode()
            archive = folder / (cores.filename(name) + ".zip")
            with zipfile.ZipFile(archive, "x") as z:
                z.writestr(cores.filename(name), raw)
            spec[arch] = dict(zip_size=archive.stat().st_size, zip_sha256=prep.digest(archive),
                              size=len(raw), so_sha256=hashlib.sha256(raw).hexdigest())
        return folder

    def test_bad_zip_and_inner_digest(self):
        folder = self.fake_archives("aarch64")
        name, spec = next(iter(self.pins.items()))
        path = folder / (cores.filename(name) + ".zip")
        spec["aarch64"]["so_sha256"] = "0"*64
        with self.assertRaisesRegex(ValueError, "Prüfsumme"):
            prep.archives(folder, "aarch64", self.root)
        path.write_bytes(bytes(path.stat().st_size))
        with self.assertRaisesRegex(ValueError, "fehlt"):
            prep.archives(folder, "aarch64", self.root)
        path.unlink()
        with self.assertRaisesRegex(ValueError, "fehlt"):
            prep.archives(folder, "aarch64", self.root)

    def test_guard_output(self):
        src = self.root / f"ZOCKO-OS-{slots.VERSION}-RPi5-arm64.img.xz"
        src.write_bytes(b"untouched")
        with self.assertRaises(FileExistsError):
            prep.build(src, self.root, src)
        with self.assertRaises(ValueError):
            prep.build(src, self.root, self.root / "wrong.img.zst")
        self.assertEqual(src.read_bytes(), b"untouched")

    def fixture(self, arch, preinstall=False, format_boot=True):
        files = {"A/initramfs": b"init", "Retro/arch.txt": arch.encode(),
                 "Retro/provenance.json": json.dumps(self.pins).encode(),
                 "ZOCKO.txt": f"ZOCKO OS {slots.VERSION} / Testbild 1\r\n".encode("utf-8-sig")}
        if arch == "aarch64":
            files.update({"config.txt": slots.config("A"), "tryboot.txt": slots.config("A"),
                          "A/kernel_2712.img": b"kernel", "A/cmdline.txt": slots.cmdline("A")})
            for name in prep.DTBS:
                files["A/" + name] = files["B/" + name] = b"dtb"
        else:
            files.update({"grubenv": slots.env("A"), "EFI/BOOT/BOOTX64.EFI": b"MZ",
                          "boot.cfg": b"menu", "A/vmlinuz": b"pc"})
        tree = self.root / "tree"
        for name, data in files.items():
            file = tree / name
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(data)
        if arch == "aarch64":
            (tree / "ROMs/n64").mkdir(parents=True)
        fat = self.root / "fat"
        with fat.open("xb") as out:
            out.truncate(slots.image_parts(arch)[0][1] * slots.MIB)
        if format_boot:
            sp.run(["mformat", "-i", fat, "-F", "-v", "ZOCKO", "::"], check=True)
            sp.run(["mcopy", "-i", fat, "-s", *tree.iterdir(), "::/"], check=True)
        header = bytearray(slots.MIB)
        for i, (start, size, kind) in enumerate(slots.image_parts(arch)):
            struct.pack_into("<B3xB3xII", header, 446 + 16*i, 0 if i else 128,
                             kind, start*2048, size*2048)
        header[510:512] = b"\x55\xaa"
        header[2047*512:2047*512+32] = slots.marker(arch).encode()
        data = b"D" * slots.MIB
        if preinstall:
            datafile = self.root / "empty.ext4"
            with datafile.open("xb") as f:
                f.truncate(24 * slots.MIB)
            slots.PARTS = (*slots.PARTS[:3], (67, 24, 131))
            struct.pack_into("<I", header, 446 + 16 * 3 + 12, 24 * 2048)
            sp.run(["mke2fs", "-q", "-F", "-t", "ext4", "-L", "ZOCKODATA", datafile], check=True)
            data = datafile.read_bytes()
        slot_size = slots.image_parts(arch)[1][1] * slots.MIB
        tail = b"A" * slot_size + b"B" * slot_size + data
        suffix, codec, _ = prep.FORMATS[arch]
        src = self.root / f"ZOCKO-OS-{slots.VERSION}-{slots.MODELS[arch]}{suffix}"
        with src.open("xb") as out:
            sp.run([codec, "-1", "-c"], input=header + fat.read_bytes() + tail, stdout=out, check=True)
        return src, self.root / ("private" + suffix), header, tail

    @unittest.skipUnless(shutil.which("openssl") and shutil.which("zstd"), "openssl and zstd required")
    def test_pc_split_preserves_both_large_slots_without_mounting(self):
        # 80 MiB FAT and 5 MiB per PC slot in the scaled fixture. The Pi
        # baseline still uses 1 MiB per slot. This split needs no FAT tools.
        src, _, header, tail = self.fixture("x86_64", format_boot=False)
        key = self.root / "dummy"
        sig = Path(str(src) + ".sig")
        sp.run(["openssl", "genrsa", "-out", key, "2048"], check=True, stderr=sp.DEVNULL)
        sp.run(["openssl", "rsa", "-in", key, "-pubout", "-out", prep.KEY],
               check=True, stderr=sp.DEVNULL)
        sp.run(["openssl", "dgst", "-sha256", "-sign", key, "-out", sig, src], check=True)
        first, boot, systems, data = prep.unpack(src, "x86_64", self.root)
        self.assertEqual(first.read_bytes(), header)
        self.assertEqual(boot.stat().st_size, 80 * slots.MIB)
        self.assertEqual(systems.stat().st_size, 10 * slots.MIB)
        self.assertEqual(systems.read_bytes() + data.read_bytes(), tail)

    def roundtrip(self, arch, preinstall=False):
        for tool in ("openssl", "mformat", "mcopy", "mmd", prep.FORMATS[arch][1]):
            if not shutil.which(tool):
                self.skipTest(f"{tool} missing")
        if preinstall and any(not shutil.which(t) for t in ("debugfs", "mke2fs", "e2fsck")):
            self.skipTest("e2fsprogs missing")
        folder = self.fake_archives(arch)
        src, out, header, tail = self.fixture(arch, preinstall)
        initial = prep.digest(src)
        key = self.root / "dummy"
        sig = Path(str(src) + ".sig")
        sp.run(["openssl", "genrsa", "-out", key, "2048"], check=True, stderr=sp.DEVNULL)
        sp.run(["openssl", "rsa", "-in", key, "-pubout", "-out", prep.KEY],
               check=True, stderr=sp.DEVNULL)
        sig.write_bytes(bytes(256))
        with self.assertRaisesRegex(ValueError, "Signatur"):
            prep.build(src, folder, out)
        self.assertFalse(out.exists())
        sp.run(["openssl", "dgst", "-sha256", "-sign", key, "-out", sig, src], check=True)
        prep.build(src, folder, out, archives_only=not preinstall)
        self.assertEqual(prep.digest(src), initial)
        self.assertEqual(Path(str(out)+".sha256").read_text(), f"{prep.digest(out)}  {out.name}\n")
        raw = sp.check_output([prep.FORMATS[arch][1], "-dc", out])
        self.assertEqual(raw[:len(header)], header)
        if preinstall:
            both_slots = 2 * slots.image_parts(arch)[1][1] * slots.MIB
            self.assertEqual(raw[-len(tail):][:both_slots], tail[:both_slots])
            datafile = self.root / "preinstalled.ext4"
            datafile.write_bytes(raw[-24 * slots.MIB:])
            sp.run(["e2fsck", "-fn", datafile], check=True)
            sp.run(["debugfs", "-R", "rdump /home .", datafile], cwd=self.root, check=True)
            home = self.root / "home/.local/share/zocko/retro"
            with (patch.object(cores, "ARCH", arch), patch.object(cores, "HOME", home),
                  patch.object(cores, "WRAPPER", shutil.which("openssl")),
                  patch.object(cores, "SD", self.root / "no-card"),
                  patch.object(cores, "obtain", side_effect=AssertionError) as fetch):
                manager = cores.Manager()
                manager.start(False, wait=True)
                self.assertEqual(manager.state()["missing"], [])
                self.assertEqual(manager.state()["total"], 12)
                fetch.assert_not_called()
            with self.assertRaisesRegex(ValueError, "bereits"):
                prep.preinstall(datafile, arch, folder, self.root)
        else:
            self.assertEqual(raw[-len(tail):], tail)
        fat = self.root / "recovered"
        fat.write_bytes(raw[len(header):-len(tail)])
        copied = prep.snapshot(fat, self.root / "readback")
        for path in folder.iterdir():
            self.assertEqual(copied[f"Retro/{arch}/{path.name}"], prep.digest(path))
        for path in (self.root / "tree").rglob("*"):
            if path.is_file():
                self.assertEqual(copied[path.relative_to(self.root / "tree").as_posix()], prep.digest(path))
        self.assertEqual("ROMs/n64" in copied, arch == "aarch64")
        if arch == "aarch64":
            # Reproduce the Pi firmware problem with one mismatched trial-slot DTB.
            bad = self.root / "readback" / "B" / prep.DTBS[0]
            bad.write_bytes(b"broken")
            with self.assertRaisesRegex(ValueError, "Startdateien"):
                prep.check_boot(self.root / "readback", arch)

    def test_pi(self):
        self.roundtrip("aarch64")

    def test_pc(self):
        self.roundtrip("x86_64")

    def test_preinstalled_pi(self):
        self.roundtrip("aarch64", True)

    def test_preinstalled_pc(self):
        self.roundtrip("x86_64", True)


if __name__ == "__main__":
    unittest.main()
