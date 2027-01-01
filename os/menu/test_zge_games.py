"""Central ARM64 and x86-64 game launches with throwaway keys, synthetic data and no GPU."""
from contextlib import contextmanager
import os
from pathlib import Path
import struct
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.extend(str(ROOT / p) for p in ("linux", "os/steam", "os"))
from test_game_package import cli
import game_graphics
import game_package as pkg
import native_games as store
import studio_games as games
import zocko_os

ARM = "aarch64"
PC = "x86_64"
PCK = struct.pack("<4s5I", b"GDPC", 4, 4, 8, 0, 2).ljust(104, b"\0")
ELF = b"\x7fELF\x02\x01".ljust(16, b"\0") + struct.pack("<HH", 3, 183) + bytes(44)


class CentralGames(unittest.TestCase):
    arch = ARM
    other = PC

    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory(dir="/tmp", prefix="zge-test-")
        cls.addClassCleanup(temp.cleanup)
        base = Path(temp.name)
        cls.public = base / "pub.pem"
        private = base / "key.pem"
        cli("keygen", "--private", private, "--public", cls.public)
        cls.archives = {}
        cls.elf = ELF[:18] + struct.pack("<H", pkg.MACHINES[cls.arch]) + ELF[20:]
        for game, runtime in (("aschorbit-free", "zge1"), ("kardyron", "zge1"), ("kardyron", "godot")):
            title = pkg.ZGE_TITLES[game]
            entry = title + ".pck" if runtime == "zge1" else title
            src = base / entry
            src.mkdir()
            (src / entry).write_bytes(PCK if runtime == "zge1" else cls.elf)
            archive = base / (entry + ".zgame")
            cli("pack", "--id", game, "--name", title, "--version", "1.2.3",
                "--arch", cls.arch, "--channel", "release", "--access", "free",
                "--runtime", runtime, "--entry", entry, "--private", private,
                "--source", src, "--out", archive)
            cls.archives[game, runtime] = archive.read_bytes()

    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.usb = self.home / "usb"
        self.usb.mkdir()
        self.osdir = self.home / "zge1"
        self.osdir.mkdir(mode=0o755)
        self.core = self.osdir / "core.gd"
        self.core.write_bytes(b"extends RefCounted\n")
        self.core.chmod(0o644)
        kiosk = SimpleNamespace(**vars(os))
        kiosk.getuid = kiosk.geteuid = lambda: 1000
        kiosk.uname = lambda: SimpleNamespace(machine=self.arch)
        self.enterContext(patch.multiple(store, os=kiosk, HOME=self.home, STORE=self.home / "store"))
        self.enterContext(patch.multiple(games, PUBLIC=self.public, ZGE_DIR=self.osdir,
                                         ZGE_OWNER=os.geteuid(), directory=self.directory))
        self.premium = self.enterContext(patch.object(store, "_premium_access", return_value=False))
        self.enterContext(patch.dict(os.environ, ZOCKO_ENGINE_ABI="wrong", ZOCKO_KARDYRON_QUALITY="1",
                                     ZOCKO_PC_PROFILE="high", XDG_CURRENT_DESKTOP="ZOCKO"))
        runner = self.osdir / "ASCHORBIT"
        runner.write_bytes(self.elf)
        runner.chmod(0o755)
        os.link(runner, self.osdir / "KARDYRON")
        for game, title in pkg.ZGE_TITLES.items():
            name = title + ".pck"
            (self.osdir / name).symlink_to(games.zge_root(game) / name)
        # Exercise the real session/environment checks without executing a fake binary.
        runtime = self.home / "runtime"
        self.enterContext(patch.object(games.aschorbit, "RUNTIME", runtime))
        (runtime / "lib/dri").mkdir(parents=True)
        for lib in (*games.aschorbit.REQUIRED, "dri/v3d_dri.so"):
            (runtime / "lib" / lib).touch()
        (runtime / "50_mesa.json").touch()
        (runtime / "ld-app").touch(mode=0o755)
        self.session = self.enterContext(tempfile.TemporaryFile())
        self.session.write(games.aschorbit.MARKERS[self.arch].encode())
        self.session.flush()

    @contextmanager
    def directory(self):
        fd = os.open(self.usb, games.downloads.DIR)
        try:
            yield fd
        finally:
            os.close(fd)

    def install(self, game="kardyron", runtime="zge1"):
        source = self.usb / "test.zgame"
        source.write_bytes(self.archives[game, runtime])
        key = "zg-" + game
        offer = games.scan(self.arch, self.fail)[key]
        root = store.STORE / self.arch / key
        root.mkdir(parents=True, mode=0o700)
        product = games.Product(key, root, self.arch, None, offer, None, "")
        product.install(self.home, root, self.arch, lambda: None, lambda *_: None)
        source.unlink()
        self.assertTrue(games.quick(root, offer.meta))
        self.assertTrue(pkg.verify_tree(root, offer.meta, full=True, with_receipt=True))
        return root, offer.meta, games.command(root, offer.meta)

    def test_signed_data_launch_and_graphics_identification(self):
        for game, title in pkg.ZGE_TITLES.items():
            with self.subTest(game=game):
                root, meta, argv = self.install(game)
                self.assertEqual((root / meta["entry"]).stat().st_mode & 0o777, 0o600)
                self.assertEqual(argv, [str(self.osdir / title), "--resolution", "1920x1080",
                                        "--fullscreen", "--display-driver", "x11", "--rendering-method",
                                        "gl_compatibility", "--rendering-driver", "opengl3_es" if self.arch == ARM else "opengl3",
                                        "--audio-driver", "PulseAudio", "--", "--zocko"] + (["--pi"] if self.arch == ARM else []))
                self.assertEqual(game_graphics._identify(argv, None), ("native:zg-" + game, ""))
                self.assertEqual(zocko_os._zge_kind(argv, None), "local")
                cwd, env = games.launch(argv, self.session)
                self.assertEqual(cwd, root)
                self.assertEqual(env["ZOCKO_ENGINE_ABI"], "1")
                self.assertNotIn("ZOCKO_PC_PROFILE", env)
                self.assertEqual(env["ZOCKO_GAME_ID"], game)
                self.assertEqual(env["ZOCKO_GAME_VERSION"], meta["version"])
                self.assertEqual(env["ZOCKO_ORBIT_SESSION"], str(self.session.fileno()))
                self.assertNotIn("ZOCKO_KARDYRON_QUALITY", env)
                self.premium.return_value = True
                granted = games.launch(argv, self.session)[1]
                self.assertEqual("ZOCKO_KARDYRON_QUALITY" in granted, game == "kardyron")
                self.premium.return_value = False

    def test_manifest_and_pck_constraints(self):
        _, meta, _ = self.install()
        entry = meta["files"][0]
        for changes in (dict(id="other"), dict(arch="riscv64"), dict(runtime="godot"),
                        dict(files=[dict(entry, executable=True)]),
                        dict(files=[entry, dict(entry, path="runner", executable=True)], size=2 * meta["size"]),
                        dict(entry="other.pck", files=[dict(entry, path="other.pck")])):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                pkg.validate(dict(meta, **changes))
        for head in (ELF, PCK[:-1], PCK.replace(b"GDPC", b"XXXX"),
                     struct.pack("<4s5I", b"GDPC", 4, 4, 7, 0, 2).ljust(104, b"\0"),
                     struct.pack("<4s5I", b"GDPC", 4, 4, 8, 0, 3).ljust(104, b"\0")):
            with self.assertRaises(ValueError):
                pkg.check_entry(head, meta)

    def test_missing_engine_hides_offer_and_blocks_existing_install(self):
        _, _, argv = self.install()
        self.core.unlink()
        (self.usb / "update.zgame").write_bytes(self.archives["kardyron", "zge1"])
        errors = []
        self.assertEqual(games.scan(self.arch, errors.append), {})
        self.assertIn(games.ZGE_ABSENT, errors)
        with self.assertRaisesRegex(ValueError, "Engine"):
            games.launch(argv, self.session)

    def test_unsafe_runtime_and_wrong_data_link(self):
        root, meta, argv = self.install()
        with patch.object(games, "ZGE_OWNER", os.geteuid() + 1):
            self.assertFalse(games.zge_ready(meta))
        self.osdir.chmod(0o777)
        self.assertFalse(games.zge_ready(meta))
        self.osdir.chmod(0o755)
        self.core.chmod(0o666)
        self.assertFalse(games.zge_ready(meta))
        self.core.unlink()
        self.core.touch(mode=0o644)
        self.assertFalse(games.zge_ready(meta))
        self.core.unlink()
        self.core.symlink_to(self.osdir / "KARDYRON")
        self.assertFalse(games.zge_ready(meta))
        self.core.unlink()
        self.core.write_bytes(b"extends RefCounted\n")
        self.core.chmod(0o644)
        self.assertTrue(games.zge_ready(meta))
        link = self.osdir / meta["entry"]
        link.unlink()
        link.symlink_to(root / "other.pck")
        with self.assertRaisesRegex(ValueError, "Engine"):
            games.launch(argv, self.session)
        link.unlink()
        link.symlink_to(root / meta["entry"])
        (self.osdir / "KARDYRON").unlink()
        (self.osdir / "KARDYRON").symlink_to(self.osdir / "ASCHORBIT")
        self.assertFalse(games.zge_ready(meta))

    def test_no_launch_without_matching_receipt_and_exact_command(self):
        root, meta, argv = self.install()
        for bad in (argv + ["--main-pack", "other.pck"], [str(root / meta["entry"]), *argv[1:]],
                    [str(self.osdir / "other"), *argv[1:]], [str(self.osdir / "ASCHORBIT"), *argv[1:]]):
            self.assertEqual(game_graphics._identify(bad, None), (None, ""))
            with self.assertRaises(ValueError):
                games.launch(bad, self.session)
        with patch.object(store.os, "uname", return_value=SimpleNamespace(machine=self.other)):
            with self.assertRaises(ValueError):
                games.launch(argv, self.session)
        with tempfile.TemporaryFile() as wrong_session, self.assertRaises(ValueError):
            games.launch(argv, wrong_session)
        receipt = root / games.RECEIPT
        data = receipt.read_bytes()
        receipt.write_bytes(data[:-1] + bytes([data[-1] ^ 1]))
        with self.assertRaises(ValueError):
            games.launch(argv, self.session)
        receipt.unlink()
        with self.assertRaises(ValueError):
            games.launch(argv, self.session)

    def test_recheck_data_even_when_size_and_header_unchanged(self):
        root, meta, argv = self.install()
        pack = root / meta["entry"]
        pack.write_bytes(PCK[:-1] + b"X")
        with self.assertRaises(ValueError):
            games.launch(argv, self.session)
        pack.rename(self.home / "copy")
        pack.symlink_to(self.home / "copy")
        self.assertFalse(games.quick(root, meta))
        with self.assertRaises(ValueError):
            games.launch(argv, self.session)

    def test_legacy_signed_godot_remains_independent(self):
        self.core.unlink()
        root, _, argv = self.install(runtime="godot")
        self.assertEqual(argv[0], str(root / "KARDYRON"))
        self.premium.return_value = True
        _, env = games.launch(argv, self.session)
        self.assertNotIn("ZOCKO_ENGINE_ABI", env)
        self.assertEqual(env["ZOCKO_KARDYRON_QUALITY"], "1")
        with self.assertRaises(ValueError):
            games.launch([str(self.osdir / "KARDYRON"), *argv[1:]], self.session)


    def test_only_local_architecture_is_offered(self):
        (self.usb / "other.zgame").write_bytes(self.archives["kardyron", "zge1"])
        errors = []
        self.assertEqual(games.scan(self.other, errors.append), {})
        self.assertTrue(any("Prozessor" in error for error in errors))
        _, meta, argv = self.install()
        self.assertFalse(games.zge_ready(dict(meta, arch=self.other)))
        with self.assertRaises(ValueError):
            games.launch(argv[:-1] if self.arch == ARM else argv + ["--pi"], self.session)


class DesktopGames(CentralGames):
    arch = PC
    other = ARM


if __name__ == "__main__":
    unittest.main()
