"""Offline unit checks. No external files or running emulators required."""
from contextlib import ExitStack
import hashlib
import io
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
import zipfile

import zocko_cores as z
import stage


class Installer(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.name = "citra"
        self.arch = "aarch64"
        self.cancel = threading.Event()
        data = b"\x7fELF\x02\x01" + bytes(10) + b"\x03\x00\xb7\x00" + bytes(40)
        self.payload = data
        spec = dict(size=len(data), so_sha256=hashlib.sha256(data).hexdigest())
        patcher = patch.dict(z.PINS[self.name][self.arch], spec)
        patcher.start()
        self.addCleanup(patcher.stop)

    def archive(self, data, name=None):
        stream = io.BytesIO()
        with zipfile.ZipFile(stream, "w") as archive:
            archive.writestr(name or z.filename(self.name), data)
        stream.seek(0)
        return stream

    def test_hash_and_architecture_before_activation(self):
        dest = self.root / "private"
        z.extract(self.archive(self.payload), self.name, self.arch, dest, self.cancel)
        for data, name in [(self.payload[:-1] + b"1", None), (self.payload, "../escape"),
                           (self.payload.replace(b"\xb7", b"\x3e"), None), (self.payload + b"x", None)]:
            with self.assertRaises(ValueError):
                z.extract(self.archive(data, name), self.name, self.arch, dest, self.cancel)
        self.assertEqual((dest / z.filename(self.name)).read_bytes(), self.payload)
        self.assertFalse((self.root / "escape").exists())

    def test_sd_only_and_tamper(self):
        source = self.root / "Retro" / self.arch
        source.mkdir(parents=True)
        (source / (z.filename(self.name) + ".zip")).write_bytes(self.archive(self.payload).read())
        dest = z.target(self.name, self.arch, self.root / "home")
        with patch.object(z, "download", side_effect=AssertionError):
            z.obtain(self.name, self.arch, dest.parent, source.parent, False, self.cancel)
        with (patch.object(z, "WRAPPER", "/bin/sh"), patch.object(z, "ARCH", self.arch),
              patch.object(z, "HOME", self.root / "home"), patch.object(z, "BUNDLED", self.root / "bundle")):
            self.assertEqual(z.installed(self.name), dest)
            dest.write_bytes(self.payload[:-1] + b"X")
            self.assertIsNone(z.installed(self.name))

    def test_play_preinstalled_even_with_an_old_sd_or_private_copy(self):
        arch = self.arch
        bundle = self.root / "built"
        bundle.mkdir()
        spec = dict(so_sha256=hashlib.sha256(self.payload).hexdigest(), size=len(self.payload))
        (bundle / "bundled.json").write_text(json.dumps({"play": spec}))
        path = bundle / z.filename("play")
        path.write_bytes(self.payload)
        with patch.multiple(z, WRAPPER="/bin/sh", ARCH=arch, BUNDLED=bundle, HOME=self.root / "home",
                            SD=self.root / "sd"):
            old = z.target("play", arch, z.HOME)
            old.parent.mkdir(parents=True)
            old.write_bytes(b"old")
            (z.SD / arch).mkdir(parents=True)
            (z.SD / arch / "play_libretro.so.zip").write_bytes(b"old")
            self.assertNotIn("play", z.required(arch))
            self.assertEqual(z.installed("play"), path)
            with patch.object(z, "obtain", side_effect=AssertionError):
                z.Manager().start(False, wait=True)
            self.assertEqual(old.read_bytes(), b"old")
            path.write_bytes(self.payload[:-1] + b"X")
            self.assertIsNone(z.installed("play"))

    def test_play_build_pins_inner_binary_and_rechecks_cache_before_install(self):
        spec = dict(so_sha256=hashlib.sha256(self.payload).hexdigest(), size=len(self.payload))
        content = self.payload
        def download(name, arch, stream, cancel):
            stream.write(self.archive(content, z.filename(name)).read())
            stream.seek(0)
        with (patch.dict(z.PINS["play"][self.arch], spec),
              patch.object(z, "download", side_effect=download) as get,
              patch.object(stage, "install", return_value=spec) as install):
            cache = self.root / "cache"
            for attempt in range(2):
                self.assertEqual(stage.install_play(self.arch, self.root, cache), spec)
            self.assertEqual(get.call_count, 1)
            self.assertEqual(install.call_count, 2)
            z.target("play", self.arch, cache).write_bytes(b"invalid")
            content = self.payload[:-1] + b"X"
            with self.assertRaisesRegex(ValueError, "Prüfsumme"):
                stage.install_play(self.arch, self.root, cache)
            self.assertEqual(get.call_count, 2)
            self.assertEqual(install.call_count, 2)

    def xbox_session(self):
        context = ExitStack()
        self.addCleanup(context.close)
        context.enter_context(patch.multiple(z, ARCH=self.arch, WRAPPER="/bin/sh",
                                             HOME=self.root / "private", SD=self.root / "Retro",
                                             BUNDLED=self.root / "image/cores"))
        context.enter_context(patch.multiple(z.os, getuid=lambda: 1000, geteuid=lambda: 1000))
        for spec in z.XBOX_PINS.values():
            context.enter_context(patch.dict(spec, size=len(self.payload),
                                              so_sha256=hashlib.sha256(self.payload).hexdigest()))

    def test_xbox_immutable_system_only_offline(self):
        self.xbox_session()
        z.BUNDLED.mkdir(parents=True)
        sd = z.SD / self.arch
        sd.mkdir(parents=True)
        manifest = {n:{k:spec[k] for k in ("size","so_sha256")} for n,spec in z.XBOX_PINS.items()}
        for name in z.XBOX_PINS:
            self.assertNotIn(name, z.PINS)
            self.assertNotIn(name, z.required(self.arch))
            z.check_format(name, ".ISO")
            self.assertRaises(ValueError, z.check_format, name, ".exe")
            old = z.target(name, self.arch, z.HOME)
            old.parent.mkdir(parents=True, exist_ok=True)
            old.write_bytes(self.payload)
            (sd / (old.name + ".zip")).write_bytes(self.archive(self.payload, old.name).read())
        with patch.object(z, "download", side_effect=AssertionError):
            manager = z.Manager()
            manager.start(False, wait=True)
            self.assertEqual(manager.state()["onCard"], 0)
            for name in z.XBOX_PINS:
                path = z.BUNDLED / z.filename(name)
                path.write_bytes(self.payload)
                self.assertIsNone(z.installed(name))  # manifest absent
            (z.BUNDLED / "bundled.json").write_text(json.dumps(manifest))
            z.bundled_specs.cache_clear()
            for name in z.XBOX_PINS:
                path = z.BUNDLED / z.filename(name)
                self.assertEqual(z.installed(name), path)
                with patch.object(z, "ARCH", "x86_64"):
                    self.assertIsNone(z.installed(name))
                    self.assertRaises(ValueError, z.target, name, z.ARCH, z.HOME)
                path.write_bytes(self.payload[:-1] + b"X")
                self.assertIsNone(z.installed(name))
                path.unlink()
                self.assertIsNone(z.installed(name))  # no fallback to older private files
                path.symlink_to(z.target(name, self.arch, z.HOME))
                self.assertIsNone(z.installed(name))

    def test_xbox_reject_bad_core_even_at_build(self):
        self.xbox_session()
        for name in z.XBOX_PINS:
            for data in (self.payload[:-1] + b"x", self.payload.replace(b"\xb7", b"\x3e")):
                archive = self.archive(data, z.filename(name))
                self.assertRaises(ValueError, z.extract, archive, name, self.arch, z.BUNDLED, threading.Event())
                self.assertFalse((z.BUNDLED / z.filename(name)).exists())

    def test_xbox_build_both_arm_binaries_and_check_cache(self):
        self.xbox_session()
        dest = self.root / "image" / "cores"
        dest.mkdir(parents=True)
        libs = dest.parent / "lib"
        libs.mkdir()
        for spec in z.XBOX_PINS.values():
            for lib in spec["needed"]:
                (libs / lib).touch()
        cache = self.root / "cache"
        def download(name, arch, stream, cancel):
            stream.write(self.archive(self.payload, z.filename(name)).read())
            stream.seek(0)
        def needed(binary, arch, folder):
            return z.XBOX_PINS[binary.name.removesuffix("_libretro.so")]["needed"]
        with (patch.object(z, "download", side_effect=download) as get,
              patch.object(stage, "check_binary", side_effect=needed) as check):
            self.assertEqual(stage.install_xbox("x86_64", dest, cache), {})
            get.assert_not_called()
            check.assert_not_called()
            stage.install_xbox(self.arch, dest, cache, audit=True)
            self.assertEqual(get.call_count, 2)
            self.assertEqual(check.call_count, 2)
            for name in ("xemu", "xenia_edge"):
                check.assert_any_call(z.target(name, self.arch, cache / name), self.arch, dest)
            self.assertFalse(list(dest.iterdir()))
            manifest = stage.install_xbox(self.arch, dest, cache)
            self.assertEqual(get.call_count, 2)
            self.assertEqual(set(manifest), set(z.XBOX_PINS))
            for k, spec in manifest.items():
                self.assertTrue(z.verified(dest / z.filename(k), spec))
            with patch.object(stage, "check_binary", return_value=("libbad.so",)):
                self.assertRaisesRegex(ValueError, "Abhängigkeiten", stage.install_xbox, self.arch, dest, cache)
            (libs / "liblz4.so.1").unlink()
            self.assertRaisesRegex(ValueError, "liblz4", stage.install_xbox, self.arch, dest, cache)
            self.assertRaisesRegex(ValueError, "Systemkopie", stage.install_xbox, "x86_64", dest, cache)

    def test_restore_xbox_checks_reference_and_both_libraries_before_caching(self):
        self.xbox_session()
        cache = self.root / "cache"
        package = self.archive(b"fixture", "rootfs").getvalue()
        def commands(argv, *, check, stdout=None):
            self.assertTrue(check)
            if argv[0] == "curl":
                self.assertEqual(argv[-1], stage.PI_OTA)
                argv[-2].write_bytes(package)
            else:
                self.assertEqual(argv[0], "unsquashfs")
                self.assertEqual(argv[-2].read_bytes(), b"fixture")
                stdout.write(binaries[argv[-1]])
        binaries = {"opt/zocko-retro/cores/"+z.filename(n):self.payload for n in z.XBOX_PINS}
        with patch.object(stage.subprocess, "run", side_effect=commands) as run, \
                patch.object(stage, "PI_SIZE", len(package)):
            with self.assertRaisesRegex(ValueError, "Prüfsumme der Pi-Referenz"):
                stage.restore_xbox(cache)
            self.assertEqual(run.call_count, 1)
            with patch.object(stage, "PI_SHA256", hashlib.sha256(package).hexdigest()):
                key = "opt/zocko-retro/cores/" + z.filename("xenia_edge")
                with patch.dict(binaries, {key:self.payload[:-1]+b"X"}):
                    with self.assertRaisesRegex(ValueError, "xenia_edge"):
                        stage.restore_xbox(cache)
                self.assertFalse(list(cache.iterdir()))
                stage.restore_xbox(cache)
                for n, spec in z.XBOX_PINS.items():
                    self.assertTrue(z.verified(z.target(n, self.arch, cache / n), spec))

    def test_xbox_audit_does_not_fall_back_to_reference(self):
        self.xbox_session()
        dest = self.root / "image" / "cores"
        libs = dest.parent / "lib"
        libs.mkdir(parents=True)
        for spec in z.XBOX_PINS.values():
            for lib in spec["needed"]:
                (libs / lib).touch()
        with patch.object(stage, "pinned_binary", side_effect=ValueError("changed")), \
                patch.object(stage, "restore_xbox") as restore:
            with self.assertRaisesRegex(ValueError, "changed"):
                stage.install_xbox(self.arch, dest, self.root / "cache", audit=True)
            restore.assert_not_called()

    def test_xbox_reference_pins(self):
        wrapper = (z.BASE.parent / "retro-runtime/zocko-retro").read_text()
        for name, spec in z.XBOX_PINS.items():
            self.assertEqual(spec["url"], "https://buildbot.libretro.com/nightly/linux/aarch64/latest/"
                             + z.filename(name) + ".zip")
            for field in ("so_sha256", "zip_sha256"):
                self.assertRegex(spec[field], "^[a-f0-9]{64}$")
            self.assertRegex(spec["commit"], "^[a-f0-9]{40}$")
            self.assertTrue(0 < spec["zip_size"] < spec["size"] < 100 * 1024**2)
            pin = z.target(name, self.arch, Path("/home/zocko/.local/share/zocko/retro"))
            self.assertNotIn(str(pin), wrapper)
            self.assertIn(f'"$root/cores/{z.filename(name)}"', wrapper)

    def test_allowlist_and_confirmation(self):
        with patch.object(z.manager, "start", side_effect=AssertionError):
            for req in ({"action":"cores-install"}, {"action":"cores-install","confirm":"yes","url":"any"},
                        {"action":"cores-repair"}, {"action":"cores-repair","confirm":"yes","online":True},
                        {"action":"cores-install","confirm":True}, {"action":"cores-custom"}):
                self.assertFalse(z.manager.request(req)["ok"])
        self.assertRaises(ValueError, z.filename, "../traversal")
        self.assertRaises(ValueError, z.check_format, "play", ".bin")
        self.assertRaises(ValueError, z.check_format, "citra", ".cxi")
        z.check_format("play", ".ELF")

    def test_kiosk_and_manual_repair_without_network(self):
        names = z.required(self.arch)
        with ExitStack() as stack:
            stack.enter_context(patch.multiple(z, SD=self.root / "Retro", HOME=self.root / "home",
                                               ARCH=self.arch, WRAPPER="/bin/sh", manager=z.Manager()))
            stack.enter_context(patch("sys.argv", ["zocko_cores.py", "--import-sd"]))
            network = stack.enter_context(patch.object(z, "download", side_effect=AssertionError))
            z.main()  # Public image with no archives
            self.assertEqual(z.manager.state()["onCard"], 0)
            self.assertFalse(z.HOME.exists())
            source = z.SD / self.arch
            source.mkdir(parents=True)
            for name in names:
                stack.enter_context(patch.dict(z.PINS[name][self.arch], size=len(self.payload),
                    so_sha256=hashlib.sha256(self.payload).hexdigest()))
                (source / (z.filename(name) + ".zip")).write_bytes(self.archive(self.payload, z.filename(name)).read())
            self.assertEqual(z.manager.state()["onCard"], 12)
            # A missing display library may suppress the progress indicator, but
            # it must not return to the launcher before the files are available.
            with patch("sys.argv", ["zocko_cores.py", "--import-sd", "--show-progress"]), \
                    patch.dict(z.os.environ, DISPLAY=":0"), patch.object(z, "show_import", side_effect=ImportError):
                z.main()
            self.assertFalse(z.manager.busy)
            self.assertEqual(z.manager.progress, (12, 12))
            self.assertEqual(z.manager.state()["missing"], [])
            with patch.object(z, "obtain", wraps=z.obtain) as obtain:
                z.main()
                obtain.assert_not_called()
                dest = z.installed(self.name)
                dest.write_bytes(self.payload[:-1] + b"X")
                z.main()
                self.assertEqual(z.installed(self.name), dest)
                obtain.assert_called_once()

            # A corrupt card entry cannot activate code or trigger a download.
            dest.unlink()
            source_file = source / (z.filename(self.name) + ".zip")
            source_file.write_bytes(self.archive(self.payload[:-1] + b"X").read())
            z.installed(names[-1] if names[-1] != self.name else names[0]).unlink()
            with patch("builtins.print"):
                z.main()
            self.assertFalse(dest.exists())
            self.assertEqual(z.manager.state()["missing"], [z.PINS[self.name]["name"]])
            self.assertEqual(len(z.manager.state()["failed"]), 1)
            source_file.write_bytes(self.archive(self.payload).read())
            state = z.manager.request({"action":"cores-repair", "confirm":"yes"})
            deadline = time.monotonic() + 5
            while state["busy"] and time.monotonic() < deadline:
                time.sleep(0.01)
                state = z.manager.request({"action":"cores-status"})
            self.assertTrue(state["offline"])
            self.assertFalse(state["busy"] or state["failed"] or state["missing"])
            self.assertEqual(z.installed(self.name), dest)
            network.assert_not_called()

    def test_pcsx_source_only_and_bundled_integrity(self):
        import opensource
        key = "pcsx_rearmed"
        pin = z.PINS[key]
        original = json.loads((z.BASE.parents[1] / "nativecores/cores.json").read_text())[key]
        self.assertEqual((pin["commit"], pin["source"], opensource.ARCHIVES[key]),
                         (original["commit"], original["repository"], original["source_sha256"]))
        self.assertIn("PCSX", (z.BASE / "licenses/PCSX-ReARMed.txt").read_text())
        self.assertEqual(z.SYSTEMS["psx"], key)
        core = self.root / z.filename(key)
        manifest = {key: {"size": len(self.payload), "so_sha256": hashlib.sha256(self.payload).hexdigest()}}
        (self.root / "bundled.json").write_text(json.dumps(manifest))
        with patch.object(z, "BUNDLED", self.root), patch.object(z.os, "access", return_value=True):
            for arch in ("aarch64", "x86_64"):
                with patch.object(z, "ARCH", arch):
                    self.assertNotIn(key, z.required(arch))
                    core.write_bytes(self.payload)
                    self.assertEqual(z.installed(key), core)
                    core.write_bytes(self.payload[:-1] + b"X")
                    self.assertIsNone(z.installed(key))

    def test_profiles(self):
        systems = json.loads((z.BASE.parents[1] / "linux/catalog.json").read_text())["systems"]
        self.assertEqual(len(systems), 56)
        self.assertEqual(len(z.SYSTEMS), 22)
        for row in systems:
            if row["id"] in z.SYSTEMS:
                self.assertIn(z.SYSTEMS[row["id"]], row["cores"])
                self.assertIn("retroarch", row["emulators"])
        for arch in ("aarch64", "x86_64"):
            self.assertEqual(len(z.required(arch)), 12)
            for name in z.PINS:
                if z.PINS[name].get("evidence") == "source":
                    self.assertIn(name, z.PUBLIC)
                    continue
                info = z.PINS[name][arch]
                self.assertEqual(info["url"], "https://buildbot.libretro.com/nightly/linux/" + arch +
                                 "/latest/" + z.filename(name) + ".zip")
                self.assertRegex(info["so_sha256"], "^[a-f0-9]{64}$")
                self.assertTrue(0 < info["size"] < 200 * 1024**2)


if __name__ == "__main__":
    unittest.main()
