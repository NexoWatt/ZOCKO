"""Offline Kipu & Taro integration tests. KIPU_PACKAGES enables the actual ZOCKO ZIPs."""
from contextlib import contextmanager
import hashlib
import io
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import zipfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.extend([str(ROOT / "linux"), str(ROOT / "os/steam")])
import gaming
import native_games as games
import zocko_games as packages
import zocko_os


class InstallTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.cpu = SimpleNamespace(machine="aarch64")
        self.boot = self.home / "card"
        self.usb = self.home / "stick/ROMs"
        for field, value in (("APK", self.home / "no-apk"), ("HOME", self.home),
                             ("STORE", self.home / ".local/share/zocko-native"),
                             ("_state", dict(busy=False, current="", progress=0, message="")),
                             ("_cancel", threading.Event())):
            self.enterContext(patch.object(games, field, value))
        self.enterContext(patch.object(os, "uname", return_value=self.cpu))
        self.enterContext(patch.object(os, "getuid", return_value=1000))
        self.enterContext(patch.object(os, "geteuid", return_value=1000))
        self.enterContext(patch.object(packages, "BOOT", self.boot))
        self.enterContext(patch.object(packages, "BUNDLED", self.home / "system"))
        self.enterContext(patch.object(packages, "FREE_HOST", ""))
        self.enterContext(patch.dict(packages.PACKAGES))
        self.enterContext(patch.object(packages.usb_games, "_mounted", self.mount))
        self.enterContext(patch.object(gaming, "wine", return_value=False))
        self.enterContext(patch.object(games, "_packages", side_effect=AssertionError))
        self.enterContext(patch.object(games.urllib.request, "urlopen", side_effect=AssertionError))
        self.launch = self.enterContext(patch.object(zocko_os, "launch_native"))
        self.launch.return_value.wait.side_effect = subprocess.TimeoutExpired("Spielen.sh", 2)

    @contextmanager
    def mount(self):
        fd = os.open(self.usb, packages.downloads.DIR)
        try:
            yield fd, None
        finally:
            os.close(fd)

    @property
    def root(self):
        return games.STORE / self.cpu.machine / "kipu"

    @property
    def package(self):
        return packages.PACKAGES[self.cpu.machine]

    def request(self, action="status", **extra):
        data = {"action": "native-" + action}
        if action in ("install", "remove", "play"):
            data["id"] = "kipu"
        if action in ("install", "remove"):
            data["confirm"] = "yes"
        return games.request({**data, **extra})

    def status(self):
        return next(g for g in self.request()["games"] if g["id"] == "kipu")

    def change(self, action="install"):
        result = self.request(action)
        self.assertTrue(result["ok"], result["error"])
        end = time.monotonic() + 30
        while result["busy"] and time.monotonic() < end:
            time.sleep(.01)
            result = self.request()
        self.assertFalse(result["busy"])
        return result

    def fixture(self, folder=None, extra=None):
        arch = self.cpu.machine
        cpu = "arm64" if arch == "aarch64" else "x64"
        launcher = b"#!/bin/sh\nexit 0\n"
        self.enterContext(patch.object(packages, "LAUNCHER_SHA", hashlib.sha256(launcher).hexdigest()))
        elf = b"\x7fELF\x02\x01" + bytes(12) + games.MACHINES[arch].to_bytes(2, "little")
        stream = io.BytesIO()
        with zipfile.ZipFile(stream, "w") as archive:
            for name in ("Spielen.sh", "run/musl/node", "game/main.cjs",
                         "game/windtal.pak", "game/sound/intro.pcm",
                         f"game/node_modules/@napi-rs/canvas-linux-{cpu}-musl/skia.linux-{cpu}-musl.node",
                         f"game/node_modules/koffi/build/koffi/musl_{cpu}/koffi.node"):
                member = zipfile.ZipInfo(packages.PREFIX + "/" + name)
                member.external_attr = (stat.S_IFREG | 0o777) << 16
                archive.writestr(member, launcher if name == "Spielen.sh" else elf)
            if extra:
                member = zipfile.ZipInfo(packages.PREFIX + "/" + extra[0])
                member.external_attr = extra[1] << 16
                archive.writestr(member, "ignored")
        data = stream.getvalue()
        path = (folder or self.home / packages.FOLDER) / self.package.name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        packages.PACKAGES[arch] = packages.Package(path.name, len(data), hashlib.sha256(data).hexdigest())
        return path

    def roundtrip(self, package):
        game = self.status()
        self.assertEqual((game["source"], game["version"], game["mb"]), ("ZOCKO", "1.7.0", 256))
        self.assertTrue(game["freeGame"] and game["available"] and game["packageAvailable"])
        self.assertFalse(game["installed"])
        result = self.change()
        self.assertEqual(result["progress"], 100, result["message"])
        self.assertTrue(package.exists())
        package.unlink()
        self.assertTrue(self.status()["installed"])
        self.assertFalse(self.status()["packageAvailable"])
        self.assertEqual([g["id"] for g in gaming.inventory()], ["native:kipu"])
        self.assertTrue(self.request("play")["ok"])
        self.launch.assert_called_once_with([str(self.root / "Spielen.sh")], session_id="zlocal:native:kipu")
        self.launch.reset_mock()
        self.assertFalse(self.request("install")["ok"])
        self.assertEqual({p.relative_to(self.root).as_posix() for p in self.root.rglob("*")
                          if p.is_file() and os.access(p, os.X_OK)},
                         {"Spielen.sh", "run/musl/node"})
        with patch.object(os, "readlink", return_value=str(self.root / "run/musl/node")):
            self.assertTrue(games._running(games.KIPU, self.root))
        saves = self.home / ".local/share/kipu-und-taro/spielstaende"
        saves.mkdir(parents=True, exist_ok=True)
        for slot in range(1, 4):
            (saves / f"platz-{slot}.json").write_text(str(slot))
        with patch.object(games, "_running", return_value=True):
            self.assertFalse(self.request("remove")["ok"])
        self.assertEqual(self.change("remove")["progress"], 100)
        self.assertFalse(self.root.exists())
        self.assertEqual(gaming.inventory(), [])
        self.assertEqual([p.read_text() for p in sorted(saves.glob("*"))], ["1", "2", "3"])

    def test_roundtrip(self):
        for arch in games.MACHINES:
            self.cpu.machine = arch
            for folder in (packages.BUNDLED / packages.FOLDER, self.usb / packages.FOLDER, self.boot / packages.FOLDER,
                           self.home / packages.FOLDER, self.home / "ZOCKO/Downloads"):
                with self.subTest(arch=arch, folder=folder):
                    self.roundtrip(self.fixture(folder))

    def test_pc_requires_exact_launch_recipe(self):
        with patch.dict(os.environ, {"XDG_SESSION_TYPE": "x11", "DISPLAY": ":0"}, clear=True):
            self.cpu.machine = "x86_64"
            argv = games._argv(games.KIPU, self.root)
            env = zocko_os._pairing_environment(argv)
            self.assertEqual(env["SDL_APP_ID"], "ZockoKipu")
            self.assertNotIn("NAPI_RS_NATIVE_LIBRARY_PATH", env)
            self.assertIsNone(zocko_os._pairing_environment([str(self.home / "Spielen.sh")]))
            self.assertIsNone(zocko_os._pairing_environment([*argv, "--fenster"]))

    def test_pc_early_exit_is_not_a_success_or_a_retry(self):
        self.cpu.machine = "x86_64"
        self.fixture()
        self.assertEqual(self.change()["progress"], 100)
        proc = self.launch.return_value
        proc.wait.side_effect = None
        for code, hint in ((1, "3D-Test"), (127, "Laufzeit"), (-4, "CPU"), (-11, "Signal 11")):
            with self.subTest(code=code):
                self.launch.reset_mock()
                proc.wait.return_value = code
                result = self.request("play")
                self.assertFalse(result["ok"])
                self.assertIn(hint, result["error"])
                self.launch.assert_called_once()
                proc.wait.assert_called_once_with(timeout=2)
                self.assertTrue(self.status()["installed"])
        self.launch.return_value = None  # The session guard brought a running game back.
        self.assertTrue(self.request("play")["ok"])

    def test_cpu_flag_detection(self):
        for data, expected in (("flags  : sse4_2 aes popcnt\n", True), ("flags : sse4_2 avx avx2", False),
                               ("model name: AVX\n", False), ("", False)):
            with self.subTest(data=data), patch.object(Path, "read_text", return_value=data):
                self.assertIs(packages._without_avx(), expected)

    def test_no_avx_uses_only_the_pinned_binding_and_installed_runtime(self):
        self.cpu.machine = "x86_64"
        self.fixture()
        self.assertEqual(self.change()["progress"], 100)
        libs = self.root / "run/musl/lib"
        libs.mkdir()
        (self.root / "game/node_modules/@napi-rs/canvas").mkdir()
        binding = self.root / "game/node_modules/@napi-rs/canvas/js-binding.js"
        binding.write_bytes(b"test")
        runtime = {name: hashlib.sha256((self.root / name).read_bytes()).hexdigest()
                   for name in packages.PC_RUNTIME}
        compat = self.home / "system/skia.node"
        compat.parent.mkdir(exist_ok=True)
        compat.write_bytes(b"fixed")
        self.enterContext(patch.multiple(packages, PC_RUNTIME=runtime, PC_CANVAS=compat,
                                         PC_CANVAS_SIZE=5, PC_CANVAS_SHA256=hashlib.sha256(b"fixed").hexdigest()))
        self.enterContext(patch.object(zocko_os, "OS_ID", self.root / packages.MARKER))
        flags = self.enterContext(patch.object(packages, "_without_avx", return_value=True))
        inherited = dict(DISPLAY=":0", XDG_SESSION_TYPE="x11", NODE_OPTIONS="never",
                         NAPI_RS_NATIVE_LIBRARY_PATH="never", LD_PRELOAD="never", HOME=str(self.home),
                         XDG_DATA_HOME=str(self.home / ".local/share"), SDL_GAMECONTROLLERCONFIG="preserved")
        self.enterContext(patch.dict(os.environ, inherited, clear=True))
        files = {f: f.read_bytes() for f in self.root.rglob("*") if f.is_file()}
        start = games._argv(games.KIPU, self.root)
        with patch.object(subprocess, "Popen") as spawn:
            zocko_os._launch_native(start)
            spawn.assert_called_once()
            kwargs = spawn.call_args.kwargs
            self.assertEqual(spawn.call_args.args[0], [str(self.root / "run/musl/node"), str(self.root / "game/main.cjs")])
            self.assertEqual(kwargs["cwd"], self.root)
            child = kwargs["env"]
            self.assertEqual(child["NAPI_RS_NATIVE_LIBRARY_PATH"], str(compat))
            self.assertEqual(child["LD_LIBRARY_PATH"], str(libs))
            self.assertEqual(child["SDL_VIDEO_FORCE_EGL"], "1")
            self.assertEqual(child["SDL_VIDEO_X11_FORCE_EGL"], "1")
            self.assertNotIn("LIBGL_ALWAYS_SOFTWARE", child)
            self.assertNotIn("NODE_OPTIONS", child)
            self.assertNotIn("LD_PRELOAD", child)
            for key in ("HOME", "XDG_DATA_HOME", "SDL_GAMECONTROLLERCONFIG"):
                self.assertEqual(child[key], inherited[key])
            self.assertEqual(dict(os.environ), inherited)
            self.assertEqual(files, {f: f.read_bytes() for f in self.root.rglob("*") if f.is_file()})
            spawn.reset_mock()
            binding.write_bytes(b"fake")
            with self.assertRaisesRegex(ValueError, "PC-Laufzeit"):
                zocko_os._launch_native(start)
            binding.write_bytes(b"test")
            compat.write_bytes(b"wrong")
            with self.assertRaisesRegex(ValueError, "PC-Grafikbibliothek"):
                zocko_os._launch_native(start)
            compat.unlink()
            with self.assertRaisesRegex(ValueError, "PC-Grafikbibliothek"):
                zocko_os._launch_native(start)
            spawn.assert_not_called()
            flags.return_value = False
            zocko_os._launch_native(start)
            self.assertEqual(spawn.call_args.args[0], start)
            self.assertNotIn("cwd", spawn.call_args.kwargs)
            self.assertNotIn("SDL_VIDEO_FORCE_EGL", spawn.call_args.kwargs["env"])

    def test_verified_launch_keeps_pc_auto_and_pi5_full_hd(self):
        import hardware
        marker = self.home / "slot"
        marker.touch()
        self.enterContext(patch.object(zocko_os, "OS_ID", marker))
        self.enterContext(patch.object(hardware, "_model", return_value="Raspberry Pi 5"))
        self.enterContext(patch.dict(os.environ, {"XDG_SESSION_TYPE": "x11", "DISPLAY": ":0"}, clear=True))
        for arch in games.MACHINES:
            self.cpu.machine = arch
            argv = games._argv(games.KIPU, self.root)
            for studio in (True, False):
                with self.subTest(arch=arch, studio=studio):
                    env = dict(os.environ, ZOCKO_GAME_ID="kipu", ZOCKO_SAVE_DIR="test", SDL_APP_ID="ZockoKipu")
                    bundle = (self.root, env) if studio else None
                    with patch.object(games.studio_games, "launch", return_value=bundle), \
                            patch.object(subprocess, "Popen") as spawn:
                        zocko_os._launch_native(argv)
                        spawn.assert_called_once()
                        args, child = spawn.call_args.args[0], spawn.call_args.kwargs["env"]
                        self.assertEqual(child["SDL_APP_ID"], "ZockoKipu")
                        if studio:
                            self.assertEqual(child["ZOCKO_SAVE_DIR"], "test")
                        if arch == "aarch64":
                            self.assertEqual(args, [*argv, "--aufloesung=1080"])
                            self.assertNotIn("SDL_VIDEO_FORCE_EGL", child)
                        else:
                            self.assertEqual(args, argv)
                            self.assertNotIn("SDL_VIDEO_FORCE_EGL", child)

    @unittest.skipUnless(os.environ.get("KIPU_PACKAGES"), "optional ZOCKO release archives")
    def test_real_archives(self):
        folder = self.usb / packages.FOLDER
        folder.mkdir(parents=True)
        for arch in games.MACHINES:
            self.cpu.machine = arch
            with self.subTest(arch=arch):
                path = Path(os.environ["KIPU_PACKAGES"]) / self.package.name
                self.roundtrip(Path(shutil.copyfile(path, folder / path.name)))

    def test_bundled_package_takes_precedence(self):
        bundled = self.fixture(packages.BUNDLED / packages.FOLDER)
        path = self.usb / packages.FOLDER / self.package.name
        path.parent.mkdir(parents=True)
        path.write_bytes(b"X" * bundled.stat().st_size)
        with patch.object(packages.http.client, "HTTPSConnection", side_effect=AssertionError):
            self.assertEqual(self.status()["sourceMode"], "local")
            self.assertEqual(self.change()["progress"], 100)
            self.assertEqual(self.change("remove")["progress"], 100)
        self.assertTrue(bundled.is_file())

    def test_missing_low_space_and_fixed_requests(self):
        self.assertEqual(self.request("install")["error"], packages.MISSING)
        self.fixture()
        for data in (dict(confirm=False), dict(path="/tmp/x"), dict(url="https://invalid"), dict(id="../kipu")):
            self.assertFalse(self.request("install", **data)["ok"])
        with patch.object(shutil, "disk_usage", return_value=SimpleNamespace(free=255 * games.MIB)):
            self.assertIn("256 MiB", self.request("install")["error"])
        self.assertFalse(self.root.exists())

    def test_tampering_and_symlinks(self):
        path = self.fixture()
        original = path.read_bytes()
        path.write_bytes(original[:10])
        self.assertFalse(self.status()["available"])
        path.write_bytes(original[:-1] + bytes([original[-1] ^ 1]))
        self.assertIn("Prüfsumme", self.change()["message"])
        other = path.rename(self.home / "other")
        path.symlink_to(other)
        self.assertFalse(self.request("install")["ok"])
        path.unlink()
        self.fixture()
        self.assertEqual(self.change()["progress"], 100)
        (self.root / "Spielen.sh").write_bytes(b"#!/bin/sh\nexit 1\n")
        self.assertFalse(self.request("play")["ok"])
        self.launch.assert_not_called()
        self.assertTrue(self.status()["removable"])

    def test_reject_unsafe_members(self):
        for extra in (("../outside", stat.S_IFREG), ("game/link", stat.S_IFLNK),
                      ("game/pipe", stat.S_IFIFO), ("game\\evil", stat.S_IFREG)):
            self.fixture(extra=extra)
            self.assertEqual(self.change()["progress"], 0)
            self.assertEqual(list(self.root.parent.iterdir()), [])

    def previous(self):
        launcher = b"#!/bin/sh\n# old version\nexit 0\n"
        self.enterContext(patch.object(packages, "PREVIOUS_LAUNCHER_SHA", hashlib.sha256(launcher).hexdigest()))
        (self.root / packages.LAUNCHER).write_bytes(launcher)
        marker = self.root / packages.MARKER
        marker.write_text("1.6.0\n" + packages.PREVIOUS_SHA[self.cpu.machine] + "\n")
        return marker

    def test_atomic_upgrade_and_cancellation(self):
        for arch in games.MACHINES:
            self.cpu.machine = arch
            with self.subTest(arch=arch), patch.object(packages.http.client, "HTTPSConnection", side_effect=AssertionError):
                path = self.fixture(packages.BUNDLED / packages.FOLDER)
                self.assertEqual(self.change()["progress"], 100)
                marker = self.previous()
                old = marker.read_bytes()
                saves = self.home / ".local/share/kipu-und-taro/spielstaende"
                saves.mkdir(parents=True, exist_ok=True)
                for slot in range(1, 4):
                    (saves / f"platz-{slot}.json").write_text(str(slot))
                status = self.status()
                self.assertEqual(status["installedVersion"], "1.6.0")
                self.assertTrue(status["installed"] and status["updateAvailable"])
                self.assertEqual(status["sourceMode"], "local")
                self.assertTrue(gaming.inventory()[0]["updateAvailable"])
                with patch.object(games, "_running", return_value=True):
                    self.assertIn("beenden", self.request("install")["error"])
                with patch.object(shutil, "disk_usage", return_value=SimpleNamespace(free=255 * games.MIB)):
                    self.assertIn("256 MiB", self.request("install")["error"])
                    self.assertTrue(self.request("play")["ok"])
                original = path.read_bytes()
                path.write_bytes(b"X" + original[1:])
                self.assertEqual(self.change()["progress"], 0)
                self.assertEqual(marker.read_bytes(), old)
                path.write_bytes(original)
                with patch.object(packages, "_extract", side_effect=lambda *a: (games._cancel.set(), games._check())):
                    self.assertIn("abgebrochen", self.change()["message"])
                with patch.object(packages.ctypes, "CDLL", return_value=SimpleNamespace()):
                    self.assertIn("bleibt erhalten", self.change()["message"])
                self.assertEqual(marker.read_bytes(), old)
                self.assertTrue(self.request("play")["ok"])
                self.assertIn("1.7.0 aktualisiert", self.change()["message"])
                self.assertEqual(marker.read_bytes(), packages._stamp(self.package))
                self.assertEqual(self.status()["installedVersion"], "1.7.0")
                self.assertFalse(self.status()["updateAvailable"])
                self.assertTrue(self.request("play")["ok"])
                self.assertEqual([p.read_text() for p in sorted(saves.glob("*"))], ["1", "2", "3"])
                self.assertEqual(list(self.root.parent.iterdir()), [self.root])

    def test_skip_version_from_verified_150(self):
        for arch in games.MACHINES:
            self.cpu.machine = arch
            self.fixture()
            self.assertEqual(self.change()["progress"], 100)
            marker = self.root / packages.MARKER
            marker.write_text("1.5.0\n" + packages.LEGACY_SHA[arch] + "\n")
            self.assertFalse(self.request("play")["ok"])
            with patch.object(packages, "LEGACY_LAUNCHER_SHA", packages.LAUNCHER_SHA):
                self.assertTrue(self.request("play")["ok"])
                self.assertTrue(self.status()["updateAvailable"])
                self.assertEqual(self.status()["installedVersion"], "1.5.0")
                self.assertEqual(self.change()["progress"], 100)
                self.assertEqual(self.status()["installedVersion"], "1.7.0")

    def test_pi_preview_migration_only(self):
        for arch in games.MACHINES:
            self.cpu.machine = arch
            self.fixture()
            self.assertEqual(self.change()["progress"], 100)
            marker = self.root / packages.MARKER
            marker.write_text("1.5.0\n" + packages.PREVIEW_ARM_SHA + "\n")
            self.assertFalse(self.request("play")["ok"])
            with patch.object(packages, "PREVIEW_LAUNCHER_SHA", packages.LAUNCHER_SHA):
                self.assertEqual(self.request("play")["ok"], arch == "aarch64")
                self.assertEqual(self.status()["updateAvailable"], arch == "aarch64")
                if arch == "aarch64":
                    self.assertEqual(self.change()["progress"], 100)
                    self.assertEqual(self.status()["installedVersion"], "1.7.0")
                else:
                    self.assertFalse(self.request("install")["ok"])

    def test_unrecognized_old_installation_cannot_be_started_or_overwritten(self):
        self.fixture()
        self.assertEqual(self.change()["progress"], 100)
        marker = self.previous()
        (self.root / packages.LAUNCHER).write_bytes(b"#!/bin/sh\nexit 1\n")
        self.assertFalse(self.request("play")["ok"])
        self.assertTrue(self.status()["updateAvailable"])
        for stamp in ("1.6.0\nunknown\n", "1.6.0\n" + packages.PREVIOUS_SHA["x86_64"] + "\n",
                      "1.6.1\n" + self.package.sha + "\n"):
            marker.write_text(stamp)
            self.assertFalse(self.request("play")["ok"])
            self.assertFalse(self.status()["updateAvailable"])
            self.assertFalse(self.request("install")["ok"])
            self.assertEqual(marker.read_text(), stamp)
        self.launch.assert_not_called()

    @unittest.skipUnless(os.environ.get("KIPU_PACKAGES") and os.environ.get("KIPU_LEGACY"),
                         "optional current and previous ZOCKO release archives")
    def test_real_upgrade(self):
        folder = packages.BUNDLED / packages.FOLDER
        folder.mkdir(parents=True)
        for arch, tag in (("aarch64", "ARM64"), ("x86_64", "x86_64")):
            self.cpu.machine = arch
            name = f"Kipu-und-Taro-1.6.0-{tag}.zip"
            older = Path(os.environ["KIPU_LEGACY"]) / name
            pkg = packages.Package(name, older.stat().st_size, packages.PREVIOUS_SHA[arch])
            with self.subTest(arch=arch), patch.object(packages.http.client, "HTTPSConnection", side_effect=AssertionError):
                with patch.dict(packages.PACKAGES, {arch: pkg}), \
                     patch.object(packages, "VERSION", "1.6.0"), \
                     patch.object(packages, "PREFIX", "Kipu-und-Taro-1.6.0"), \
                     patch.object(packages, "LAUNCHER_SHA", packages.PREVIOUS_LAUNCHER_SHA):
                    shutil.copyfile(older, folder / name)
                    self.assertEqual(self.change()["progress"], 100)
                    (folder / name).unlink()
                self.assertTrue(self.request("play")["ok"])
                self.assertTrue(self.status()["updateAvailable"])
                shutil.copyfile(Path(os.environ["KIPU_PACKAGES"]) / self.package.name, folder / self.package.name)
                result = self.change()
                self.assertEqual(result["progress"], 100, result["message"])
                self.assertEqual(self.status()["installedVersion"], "1.7.0")
                self.assertTrue(self.request("play")["ok"])
                self.assertEqual(self.change("remove")["progress"], 100)
                (folder / self.package.name).unlink()


if __name__ == "__main__":
    unittest.main()
