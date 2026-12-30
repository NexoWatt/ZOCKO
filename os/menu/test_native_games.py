"""Offline regression tests for fixed game recipes, trust boundaries and staging."""
from dataclasses import replace
import hashlib
import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import zipfile

import native_games as games
import zocko_os


class NativeTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        home = Path(work.name).resolve()
        self.home = home
        self.store = home / "library"
        self.apk = home / "apk"
        self.apk.touch(mode=0o755)
        self.keys = home / "keys"
        self.keys.mkdir()
        (self.keys / "test.pub").touch()
        for attr, value in (("APK", self.apk), ("KEYS", self.keys), ("STORE", self.store),
                            ("HOME", home), ("_state", dict(busy=False, current="", progress=0, message="")),
                            ("_cancel", threading.Event())):
            self.enterContext(patch.object(games, attr, value))
        self.enterContext(patch.object(games.os, "getuid", return_value=1000))
        self.euid = self.enterContext(patch.object(games.os, "geteuid", return_value=1000))
        self.cpu = SimpleNamespace(machine="aarch64")
        self.enterContext(patch.object(games.os, "uname", return_value=self.cpu))
        self.space = self.enterContext(patch.object(games.shutil, "disk_usage",
                                                  return_value=SimpleNamespace(free=3000 * games.MIB)))
        self.launch = self.enterContext(patch.object(zocko_os, "launch_native"))
        self.packages = self.enterContext(patch.object(games, "_packages", side_effect=self.provision))
        self.enterContext(patch.dict(games.GAMES))
        self.download = self.enterContext(patch.object(games.urllib.request, "urlopen"))

    @staticmethod
    def provision(game, root, arch):
        exe = root / "usr/bin" / game.executable
        exe.parent.mkdir(parents=True)
        elf = b"\x7fELF\x02\x01" + bytes(12) + games.MACHINES[arch].to_bytes(2, "little")
        exe.write_bytes(elf)
        exe.chmod(0o755)
        if not game.digest:
            (root / game.data).mkdir(parents=True)
        if game.executable == "openttd":
            for name in ("lang/english.lng", "baseset/openttd.grf", "data/opengfx.obg", "data/ogfx1_base.grf"):
                path = root / game.data / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b"fixture")
            for name in ("usr/lib/libicuuc.so.78.3", "usr/share/icu/78.3/icudt78l.dat"):
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b"fixture")

    @staticmethod
    def package_bytes(key):
        stream = io.BytesIO()
        with zipfile.ZipFile(stream, "w") as archive:
            member = games.GAMES[key].payload or f"{key}/{key}.love"
            archive.writestr(member + ("main.lua" if member.endswith("/") else ""), b"fixture")
            archive.writestr("../escaped", b"denied")
            archive.writestr("run.sh", b"denied")
        return stream.getvalue()

    def prepare_port(self, key):
        data = self.package_bytes(key)
        games.GAMES[key] = replace(games.GAMES[key], size=len(data), digest=hashlib.sha256(data).hexdigest())
        self.download.return_value = io.BytesIO(data)
        return data

    def request(self, action="status", **data):
        return games.request({"action": "native-" + action, **data})

    def finish(self):
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            response = self.request()
            if not response["busy"]:
                return response
            time.sleep(.005)
        self.fail("worker did not terminate")

    def change(self, key, action="install"):
        result = self.request(action, id=key, confirm="yes")
        self.assertTrue(result["ok"], result)
        return self.finish()

    @unittest.skipUnless(sys.platform == "linux", "Linux per-thread priorities")
    def test_priority_isolated_to_installer_and_its_child(self):
        before = os.getpriority(os.PRIO_PROCESS, 0)
        seen = []

        def capture(*args, **kwargs):
            child = subprocess.check_output([sys.executable, "-I", "-B", "-c",
                                             "import os; print(os.getpriority(os.PRIO_PROCESS, 0))"])
            seen.append((os.getpriority(os.PRIO_PROCESS, 0), int(child)))

        def install(*args):
            capture()
            self.provision(*args)

        self.packages.side_effect = install
        self.launch.side_effect = capture
        self.assertEqual(self.change("supertux")["progress"], 100)
        self.assertTrue(self.request("play", id="supertux")["ok"])
        lowered = max(before, 5)
        self.assertEqual(seen, [(lowered, lowered), (before, before)])
        self.assertEqual(os.getpriority(os.PRIO_PROCESS, 0), before)

    @unittest.skipUnless(sys.platform == "linux", "Linux per-thread priorities")
    def test_installer_priority_optional_and_never_raised(self):
        for key, inherited in (("supertux", 0), ("openttd", 5), ("luanti", 9)):
            with self.subTest(inherited=inherited), \
                    patch.object(os, "getpriority", return_value=inherited), \
                    patch.object(os, "setpriority", side_effect=PermissionError) as adjust:
                self.assertEqual(self.change(key)["progress"], 100)
                if inherited < 5:
                    adjust.assert_called_once_with(os.PRIO_PROCESS, 0, 5)
                else:
                    adjust.assert_not_called()
                adjust.reset_mock()
                self.assertEqual(self.change(key, "remove")["progress"], 100)
                adjust.assert_not_called()

    @unittest.skipUnless(sys.platform == "linux", "Linux per-thread priorities")
    def test_synchronous_install_leaves_main_thread_alone(self):
        with patch.object(os, "getpriority", return_value=0), patch.object(os, "setpriority") as adjust:
            games._worker("supertux", games.GAMES["supertux"], self.home / "supertux", "aarch64", False)
            self.packages.assert_called_once()
            adjust.assert_not_called()

    def test_strict_requests_and_user(self):
        for data in ({"action": "native-install", "id": "supertux"},
                     {"action": "native-install", "id": "../supertux", "confirm": "yes"},
                     {"action": "native-play", "id": "supertux", "cmd": "extra"},
                     {"action": "native-play", "id": ["supertux"]},
                     {"action": "native-remove", "id": "supertux", "confirm": True},
                     {"action": "native-status", "id": "openttd"},
                     {"action": "native-cancel", "id": "openttd"}, None):
            self.assertFalse(games.request(data)["ok"])
        self.euid.return_value = 0
        self.assertFalse(self.request()["ok"])
        self.packages.assert_not_called()
        self.launch.assert_not_called()

    def test_storage_and_architecture_gate(self):
        self.cpu.machine = "armv7l"
        self.assertFalse(self.request()["ok"])
        self.cpu.machine = "x86_64"
        self.space.return_value = SimpleNamespace(free=5 * games.MIB)
        self.assertFalse(any(g["available"] for g in self.request()["games"]))
        self.assertIn("Speicher", self.request("install", id="openttd", confirm="yes")["error"])
        self.space.return_value = SimpleNamespace(free=2000 * games.MIB)
        (self.keys / "test.pub").unlink()
        self.assertIn("Signatur", self.request("install", id="openttd", confirm="yes")["error"])
        self.packages.assert_not_called()

    def test_all_recipes_on_arm_and_pc(self):
        for arch in games.MACHINES:
            self.cpu.machine = arch
            for key, game in games.GAMES.items():
                if key == "aschorbit":
                    # The premium ZIP has its own integration test with real offline packages.
                    root = self.store / arch / key
                    self.assertTrue(game.premium_required)
                    self.assertEqual(games._argv(game, root), games.aschorbit.command(root, arch))
                    self.assertIn("--zocko", games._argv(game, root))
                    self.assertEqual("--pi" in games._argv(game, root), arch == "aarch64")
                    self.assertFalse(self.request("install", id=key, confirm="download")["ok"])
                    self.assertFalse(self.request("play", id=key)["ok"])
                    continue
                if game is games.KIPU:
                    # The offline recipe is exercised on both CPUs in check_kipu_install.py.
                    continue
                with self.subTest(arch=arch, key=key):
                    if game.digest:
                        self.assertRegex(game.digest, r"^[0-9a-f]{64}$")
                        self.prepare_port(key)
                    self.assertEqual(self.change(key)["progress"], 100)
                    self.assertTrue(self.request("play", id=key)["ok"])
                    argv, = self.launch.call_args.args
                    root = self.store / arch / key
                    self.assertIn(str(games._executable(game, root)), argv)
                    libraries = f"LD_LIBRARY_PATH={root}/usr/lib:{root}/lib"
                    if key == "openttd":
                        libraries += f":{root}/usr/lib/pulseaudio"
                        self.assertIn(f"ICU_DATA={root}/usr/share/icu/78.3", argv)
                        self.assertTrue((root / "usr/bin/openttd").samefile(argv[-1]))
                    self.assertIn(libraries, argv)
                    if key == "supertuxkart":
                        self.assertIn(f"SUPERTUXKART_DATADIR={root}/usr/share/supertuxkart", argv)
                    if game.digest:
                        self.assertEqual(argv[-1], str(root / "game.love"))
                        if game.payload.endswith("/"):
                            with zipfile.ZipFile(root / "game.love") as f:
                                self.assertEqual(f.namelist(), ["main.lua"])
                                self.assertEqual(f.read("main.lua"), b"fixture")
                        else:
                            self.assertEqual((root / "game.love").read_bytes(), b"fixture")
                        self.assertFalse((root.parent / "escaped").exists())
                        self.assertFalse((root / "run.sh").exists())
                        self.assertFalse((root / "port.zip").exists())
                        self.download.assert_called_with(
                            f"{games.PORTS}/{game.release}/{game.archive or key}.zip", timeout=30)
                    self.assertEqual(self.change(key, "remove")["progress"], 100)
                    self.assertFalse(root.exists())

    def test_openttd_rejects_missing_graphics_and_uses_matching_local_icu(self):
        self.assertEqual(self.change("openttd")["progress"], 100)
        root = self.store / "aarch64/openttd"
        (root / "usr/lib/libicuuc.so.78.3").rename(root / "usr/lib/libicuuc.so.79.1")
        icu = root / "usr/share/icu/79.1"
        icu.mkdir()
        (icu / "icudt79l.dat").write_bytes(b"fixture")
        self.assertTrue(self.request("play", id="openttd")["ok"])
        self.assertIn(f"ICU_DATA={icu}", self.launch.call_args.args[0])
        self.launch.reset_mock()
        (root / games.GAMES["openttd"].data / "data/opengfx.obg").unlink()
        self.assertFalse(self.request("play", id="openttd")["ok"])
        self.launch.assert_not_called()
        entry = next(g for g in self.request()["games"] if g["id"] == "openttd")
        self.assertTrue(entry["removable"])
        self.assertIn("beschädigt", entry["reason"])

    def test_reject_modified_port_before_extraction(self):
        data = self.prepare_port("mrrescue")
        for changed in (data[:-1], data + b"x", b"x" + data[1:]):
            self.download.return_value = io.BytesIO(changed)
            self.assertEqual(self.change("mrrescue")["progress"], 0)
            self.assertFalse(self.request("play", id="mrrescue")["ok"])
            self.assertEqual(list((self.store / "aarch64").iterdir()), [])

    def test_refuse_wrong_binary_and_symlink(self):
        self.change("supertux")
        target = self.store / "aarch64/supertux"
        game = games.GAMES["supertux"]
        exe = games._executable(game, target)
        exe.write_bytes(b"#!/bin/sh")
        self.assertFalse(self.request("play", id="supertux")["ok"])
        exe.write_bytes(b"\x7fELF\x02\x01" + bytes(12) + b"\x3e\x00")
        self.assertFalse(self.request("play", id="supertux")["ok"])
        outside = self.home / "outside"
        target.rename(outside)
        target.symlink_to(outside, target_is_directory=True)
        self.assertFalse(self.request("play", id="supertux")["ok"])
        self.assertFalse(self.request("remove", id="supertux", confirm="yes")["ok"])
        self.assertTrue(outside.exists())
        self.launch.assert_not_called()

    def test_interrupted_install_can_be_removed_even_when_full(self):
        stage = self.store / "aarch64/luanti.partial"
        stage.mkdir(parents=True)
        self.space.return_value = SimpleNamespace(free=0)
        item = next(g for g in self.request()["games"] if g["id"] == "luanti")
        self.assertTrue(item["removable"])
        self.assertFalse(item["available"])
        self.assertEqual(self.change("luanti", "remove")["progress"], 100)
        self.assertFalse(stage.exists())
        self.packages.assert_not_called()
        stage.symlink_to(stage.parent, target_is_directory=True)
        self.assertFalse(self.request("remove", id="luanti", confirm="yes")["ok"])
        self.assertTrue(stage.is_symlink())

    def test_unavailable_store_and_worker_start_error(self):
        self.space.side_effect = OSError("private")
        self.assertFalse(self.request()["ok"])
        self.space.side_effect = None
        with patch.object(threading.Thread, "start", side_effect=RuntimeError("busy")):
            response = self.request("install", id="luanti", confirm="yes")
        self.assertFalse(response["ok"])
        self.assertFalse(response["busy"])
        self.assertEqual(self.change("luanti")["progress"], 100)

    def test_failure_cancel_and_retry(self):
        def interrupted(*args):
            games._cancel.wait(2)
            games._check()
        self.packages.side_effect = interrupted
        self.assertTrue(self.request("install", id="mrrescue", confirm="yes")["busy"])
        self.assertFalse(self.request("install", id="openttd", confirm="yes")["ok"])
        self.assertTrue(self.request("cancel")["ok"])
        self.assertIn("abgebrochen", self.finish()["message"])
        self.download.assert_not_called()
        self.packages.side_effect = OSError("private")
        self.assertNotIn("private", self.change("openttd")["message"])
        self.assertEqual(list((self.store / "aarch64").iterdir()), [])
        self.packages.side_effect = self.provision
        self.assertEqual(self.change("openttd")["progress"], 100)
        with patch.object(games, "_running", return_value=True):
            self.assertFalse(self.request("remove", id="openttd", confirm="yes")["ok"])

    def test_signed_package_command_and_progress(self):
        # Exercise the actual subprocess I/O on a local stand-in, never the network.
        self.apk.write_text("""#!/bin/sh
printf '%s\\n' "$@" > "$0.args"
echo '1/3 Installing'
echo '3/3 Installing'
""")
        self.original_packages(games.GAMES["openttd"], self.home, "aarch64")
        args = self.apk.with_suffix(".args").read_text().splitlines()
        for arg in ("--no-scripts", "--usermode", "--initdb", "--no-cache", "--keys-dir",
                    str(self.keys), "--repositories-file", "/dev/null", "openttd-opengfx", "aarch64"):
            self.assertIn(arg, args)
        self.assertNotIn("--allow-untrusted", args)
        self.assertEqual(self.request()["progress"], 98)
        self.apk.write_text("#!/bin/sh\necho 'UNTRUSTED signature' >&2\nexit 1\n")
        with self.assertRaisesRegex(games.Failure, "Signatur"):
            self.original_packages(games.GAMES["supertux"], self.home, "x86_64")

    original_packages = staticmethod(games._packages)


if __name__ == "__main__":
    unittest.main()
