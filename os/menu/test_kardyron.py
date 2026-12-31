"""Public tests use synthetic bytes. Private originals are optional and never bundled."""
from contextlib import contextmanager
import hashlib
import io
import os
from pathlib import Path
import stat
import struct
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import zipfile

import game_package as fmt
import kardyron as game
import studio_games
import native_games
import video_driver


def elf():
    header = bytearray(256)
    header[:6] = b"\x7fELF\x02\x01"
    struct.pack_into("<HH", header, 16, 3, 183)
    struct.pack_into("<Q", header, 32, 64)
    struct.pack_into("<HH", header, 54, 56, 1)
    n = len(game._ORIGINAL)
    struct.pack_into("<IIQQQQQQ", header, 64, 3, 4, 192, 0, 0, n, n, 1)
    header[192:192+n] = game._ORIGINAL
    return bytes(header)


def sample(extra=None):
    entry = elf()
    files = {"KARDYRON": entry, "KARDYRON.pck": b"data", "licenses/Godot.txt": b"terms"}
    raw = io.BytesIO()
    with zipfile.ZipFile(raw, "w", zipfile.ZIP_DEFLATED) as z:
        def add(name, data, kind=stat.S_IFREG):
            field = zipfile.ZipInfo("KARDYRON-0.14.0/" + name)
            field.create_system = 3
            field.external_attr = (kind | 0o644) << 16
            z.writestr(field, data)
        for path, data in files.items():
            add(game._SOURCES.get(path, path), data)
        for path in game._SKIP:
            add(path, b"ignored")
        if extra:
            add(extra, b"foreign")
    data = raw.getvalue()
    files["KARDYRON"] = entry.replace(game._ORIGINAL, game._LOADER.ljust(len(game._ORIGINAL), b"\0"))
    meta = dict(next(iter(game.PACKAGES.values()))[1], version="0.14.0",
                payload_size=len(data), payload_sha256=hashlib.sha256(data).hexdigest(),
                size=sum(map(len, files.values())), files=[
                    dict(path=path, size=len(body), sha256=hashlib.sha256(body).hexdigest(),
                         executable=path == "KARDYRON") for path, body in files.items()])
    fmt.validate(meta)
    return data, meta


class KARDYRON(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()

    def install(self, data, meta, cancel=lambda: None):
        progress = []
        with patch.object(game, "PACKAGES", {"test.zip": (b"example", meta)}):
            game.extract(io.BytesIO(data), self.root, cancel, progress.append, meta)
        self.assertEqual(progress, sorted(set(progress)))
        self.assertEqual(progress[-1], 100)

    def test_inventory(self):
        self.assertEqual(len(game.PACKAGES), 2)
        self.assertEqual(len({receipt for receipt, _ in game.PACKAGES.values()}), len(game.PACKAGES))
        for name, (receipt, m) in game.PACKAGES.items():
            fmt.validate(m)
            self.assertEqual(name, f'KARDYRON-{m["version"]}-ARM64.zip')
            self.assertEqual((m["id"], m["entry"], m["arch"], m["runtime"], m["access"], m["channel"]),
                             ("kardyron", "KARDYRON", "aarch64", "godot", "premium", "dev"))
            self.assertFalse(receipt.startswith(fmt.MAGIC))
            self.assertTrue(receipt.endswith(bytes.fromhex(m["payload_sha256"])))
            self.assertEqual([x["path"] for x in m["files"] if x["executable"]], ["KARDYRON"])

    def test_only_the_pinned_build_is_accepted(self):
        data, meta = sample()
        with self.assertRaises(ValueError):
            game.extract(io.BytesIO(data), self.root, lambda: None, lambda _: None, meta)
        for bad in (b"", data[:-1], data + b"x", b"a"+data[1:]):
            with self.assertRaises(ValueError), patch.object(game.zipfile, "ZipFile", side_effect=AssertionError):
                self.install(bad, meta)
        self.assertFalse(any(self.root.iterdir()))

    def test_only_verified_game_files_remain(self):
        data, meta = sample()
        self.install(data, meta)
        self.assertTrue(fmt.verify_tree(self.root, meta))
        self.assertFalse((self.root / "Spielen.sh").exists())
        self.assertFalse((self.root / "lib").exists())
        self.assertNotIn(game._ORIGINAL, (self.root / "KARDYRON").read_bytes())
        self.assertIn(game._LOADER, (self.root / "KARDYRON").read_bytes())
        (self.root / "KARDYRON.pck").write_bytes(b"evil")
        self.assertFalse(fmt.verify_tree(self.root, meta))

    def test_elf_validation(self):
        _, meta = sample()
        for offset, value in ((18, 62), (54, 57), (56, 0), (64, 4), (72, 0), (96, 8), (192, 0)):
            head = bytearray(elf())
            head[offset] = value
            with self.subTest(offset=offset), self.assertRaises(ValueError):
                game._interpreter(bytes(head), meta)

    def test_bad_inventory_and_cancel(self):
        with self.assertRaises(ValueError):
            self.install(*sample("../other"))
        data, meta = sample()
        def cancel():
            raise InterruptedError
        with self.assertRaises(InterruptedError):
            self.install(data, meta, cancel)
        self.assertFalse(any(self.root.iterdir()))
        (self.root / "licenses").symlink_to(self.root)
        with self.assertRaises(ValueError):
            self.install(data, meta)

    def test_usb_catalogue_only_recognizes_known_archives_and_rechecks_at_install(self):
        @contextmanager
        def usb():
            fd = os.open(self.root, studio_games.downloads.DIR)
            try:
                yield fd
            finally:
                os.close(fd)

        # Sparse placeholders exercise the cheap USB scan without game assets.
        # Neither the exact name nor even a matching size grants installation.
        self.enterContext(patch.object(studio_games, "directory", usb))
        warnings = []
        (self.root / "Unknown-ARM64.zip").touch()
        self.assertEqual(studio_games.scan("aarch64", warnings.append), {})
        for name, (_, meta) in game.PACKAGES.items():
            with (self.root / name).open("xb") as f:
                f.truncate(meta["payload_size"])
        key = "zg-kardyron"
        offer = studio_games.scan("aarch64", warnings.append)[key]
        self.assertFalse(warnings)
        self.assertEqual(offer.meta["version"], "1.0.0")
        self.assertEqual(studio_games.scan("x86_64", warnings.append), {})
        self.assertTrue(warnings)
        os_fd = self.enterContext(usb())
        with studio_games.source(os_fd, offer.name) as (stream, item):
            self.assertEqual(stream.tell(), 0)
            self.assertEqual(item, offer)
        with self.assertRaises(ValueError), studio_games.source(os_fd, "Unknown-ARM64.zip"):
            pass
        path = self.root / key
        path.mkdir()
        product = studio_games.Product(key, path, "aarch64", None, offer, None, "")
        self.assertGreater(product.budget * studio_games.MiB, offer.meta["payload_size"] + offer.meta["size"])
        (self.root / offer.name).write_bytes(b"changed")
        with patch.object(studio_games, "require_access"), self.assertRaises(studio_games.zocko_games.InvalidPackage):
            product.install(self.root, path, "aarch64", lambda: None, lambda *_: None)
        self.assertFalse(any(path.iterdir()))
        self.assertEqual(studio_games.scan("aarch64", warnings.append)[key].meta["version"], "0.14.0")

    def test_receipt_selects_the_pi_godot_driver_only_for_matching_launch(self):
        # Exercise the OS dispatch without a Pi, USB mount or game assets.
        kiosk = SimpleNamespace(**vars(os))
        kiosk.uname = lambda: SimpleNamespace(machine="aarch64")
        self.enterContext(patch.multiple(native_games, STORE=self.root, os=kiosk))
        path = self.root / "aarch64/zg-kardyron"
        path.mkdir(parents=True)
        for receipt, meta in game.PACKAGES.values():
            marker = path / studio_games.RECEIPT
            marker.write_bytes(receipt)
            marker.chmod(0o600)
            argv = studio_games.command(path, meta)
            self.assertEqual(argv[0], str(path / "KARDYRON"))
            self.assertEqual(argv[1:3], ["--resolution", "1920x1080"])
            self.assertIn("opengl3_es", argv)
            self.assertEqual(argv[-2:], ["--", "--pi"])
            env = dict(ZOCKO_GAME_ID="kardyron", ZOCKO_GAME_VERSION=meta["version"],
                       ZOCKO_ORBIT_SESSION="11", LD_LIBRARY_PATH=str(video_driver.RETRO),
                       LIBGL_DRIVERS_PATH=str(video_driver.RETRO / "dri"))
            self.assertEqual(video_driver._godot_game(env, argv), "zg-kardyron")
            self.assertFalse(video_driver._godot_game(dict(env, ZOCKO_GAME_VERSION="0.0.0"), argv))
            with self.assertRaises(ValueError):
                studio_games.resolve_command([*argv[:2], "1280x720", *argv[3:]])
            # The receipt alone must never suffice for starting the game.
            self.assertFalse(fmt.verify_tree(path, meta, with_receipt=True))

    @unittest.skipUnless(os.getenv("ZOCKO_KARDYRON_ZIP"), "Private game archive not provided")
    def test_originals(self):
        for path in map(Path, os.environ["ZOCKO_KARDYRON_ZIP"].split(os.pathsep)):
            with self.subTest(name=path.name), tempfile.TemporaryDirectory(dir=self.root) as work:
                dest = Path(work)
                receipt, meta = game.PACKAGES[path.name]
                progress = []
                with path.open("rb") as stream:
                    game.extract(stream, dest, lambda: None, progress.append, meta)
                self.assertEqual(progress, sorted(set(progress)))
                self.assertEqual(progress[-1], 100)
                self.assertFalse((dest / ".zocko-receipt").exists())
                marker = dest / ".zocko-receipt"
                marker.write_bytes(receipt)
                marker.chmod(0o600)
                self.assertTrue(fmt.verify_tree(dest, meta, full=True, with_receipt=True))
                with (dest / meta["entry"]).open("rb") as program:
                    self.assertIn(game._LOADER, program.read(4096))


if __name__ == "__main__":
    unittest.main()
