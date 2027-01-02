"""First-party package tests. No network, customer or paid product required."""
from dataclasses import replace
import hashlib
import io
import os
from pathlib import Path
import sys
import time
import unittest
from unittest.mock import patch, Mock

from check_kipu_install import InstallTests as _Fixture
import gaming
import game_graphics
import hardware
import native_games as games
import premium_service
import studio_games
import zge_live
import zocko_games as packages
import zocko_os
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'bin'))
import browser_bar

HOST = "raw.githubusercontent.com"
REV = "0123456789abcdef0123456789abcdef01234567"


class Response(io.BytesIO):
    def __init__(self, content, status=200):
        super().__init__(content)
        self.status = status
        self.headers = {"Content-Length": str(len(content))}

    def getheader(self, name, default=None):
        return self.headers.get(name, default)


class GameStore(unittest.TestCase):
    # Reuse the two-architecture fixtures without inheriting their test methods.
    setUp = _Fixture.setUp
    mount = _Fixture.mount
    package = _Fixture.package
    root = _Fixture.root
    status = _Fixture.status
    request = _Fixture.request
    fixture = _Fixture.fixture
    change = _Fixture.change
    previous = _Fixture.previous

    def wait(self):
        for _ in range(500):
            result = self.request()
            if not result["busy"]:
                return result
            time.sleep(.01)
        self.fail("Installer did not exit")

    def test_every_zocko_title_has_unique_local_artwork(self):
        import install
        import tempfile
        catalogue = {k: g for k, g in games.GAMES.items() if g.distribution is not None}
        self.assertIn("kipu", catalogue)
        builtins = install.game_covers(games.GAMES)
        self.assertEqual(set(builtins), set(catalogue))
        self.assertEqual(builtins["aschorbit"], "")
        self.assertFalse((install.HERE / "covers/aschorbit.webp").exists())
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            extra = dict(kipu=games.KIPU, nextgame=replace(games.KIPU, premium_required=True))
            data = (install.HERE / "covers/kipu.webp").read_bytes()
            (folder / "kipu.webp").write_bytes(data)
            for value in (None, b"not a webp" * 20, data):
                if value is not None:
                    (folder / "nextgame.webp").write_bytes(value)
                with self.assertRaises(ValueError):
                    install.game_covers(extra, folder)

    def test_free_works_without_premium_or_network(self):
        with patch.object(premium_service, "handle", side_effect=AssertionError), \
             patch.object(packages.http.client, "HTTPSConnection", side_effect=AssertionError):
            self.assertFalse(self.status()["packageAvailable"])
            self.fixture()
            self.assertEqual(self.status()["sourceMode"], "local")
            self.assertFalse(self.request("install", confirm="download")["ok"])
            self.assertEqual(self.change()["progress"], 100)
            self.assertTrue(self.request("play")["ok"])
            self.assertEqual(self.change("remove")["progress"], 100)

    def test_free_cloud_only_on_explicit_confirmation(self):
        path = self.fixture()
        data = path.read_bytes()
        with patch.object(packages, "FREE_HOST", HOST), patch.object(packages, "DISTRIBUTION_REV", REV), \
             patch.object(packages.http.client, "HTTPSConnection") as https:
            self.assertEqual(self.status()["sourceMode"], "local")
            path.unlink()
            self.assertEqual(self.status()["sourceMode"], "cloud")
            self.assertFalse(self.request("install")["ok"])
            self.assertFalse(self.request("install", confirm="download", url="https://invalid/")["ok"])
            https.assert_not_called()
            connection = https.return_value
            for status, content in ((302, data), (200, data[:-1]), (200, data[:-1]+b"!"), (200, data)):
                connection.getresponse.return_value = Response(content, status)
                self.assertTrue(self.request("install", confirm="download")["ok"])
                done = self.wait()
                ok = status == 200 and content == data
                self.assertEqual(done["progress"] == 100, ok, done["message"])
                self.assertEqual(self.status()["installed"], ok)
            self.assertEqual(connection.close.call_count, 4)
            self.assertEqual(connection.request.call_args.args,
                             ("GET", f"/NexoWatt/ZOCKO/{REV}/Kipu-und-Taro-1.7.0-ARM64.zip.001"))
            self.assertNotIn("Authorization", connection.request.call_args.kwargs["headers"])
            https.assert_called_with(HOST, timeout=15)

    def test_only_immutable_revision_is_accepted(self):
        with patch.object(packages, "FREE_HOST", HOST), \
             patch.object(packages.http.client, "HTTPSConnection", side_effect=AssertionError):
            for name in ("", "main", "refs/heads/games", REV[:12], REV + "?token=bad"):
                with patch.object(packages, "DISTRIBUTION_REV", name):
                    self.assertFalse(self.status()["packageAvailable"])
                    self.assertFalse(self.request("install", confirm="download")["ok"])

    def test_cloud_stream_checked_without_length(self):
        self.cpu.machine = "x86_64"
        path = self.fixture()
        data = path.read_bytes()
        path.unlink()
        with patch.object(packages, "FREE_HOST", HOST), patch.object(packages, "DISTRIBUTION_REV", REV), \
             patch.object(packages.http.client, "HTTPSConnection") as https:
            client = https.return_value
            for content, headers, success in (
                (data[:-1], {}, False),
                (data + b"!", {}, False),
                (b"!" + data[1:], {}, False),
                (data, {"Content-Encoding": "gzip"}, False),
                (data, {"Transfer-Encoding": "chunked", "Content-Length": str(len(data))}, False),
                (data, {"Transfer-Encoding": "chunked"}, True),
                (data, {}, True),
            ):
                with self.subTest(length=len(content), headers=headers):
                    response = Response(content)
                    response.headers = headers
                    client.getresponse.return_value = response
                    self.assertTrue(self.request("install", confirm="download")["ok"])
                    done = self.wait()
                    self.assertEqual(done["progress"] == 100, success, done["message"])
                    self.assertEqual(self.status()["installed"], success)
                    self.assertTrue(response.closed)
                    if success:
                        self.assertEqual(self.change("remove")["progress"], 100)
            self.assertEqual(client.request.call_args.args,
                             ("GET", f"/NexoWatt/ZOCKO/{REV}/Kipu-und-Taro-1.7.0-x86_64.zip.001"))

    def cloud_parts(self, size):
        self.enterContext(patch.object(packages, "FREE_HOST", HOST))
        self.enterContext(patch.object(packages, "DISTRIBUTION_REV", REV))
        self.enterContext(patch.object(packages, "PART_BYTES", size))
        return self.enterContext(patch.object(packages.http.client, "HTTPSConnection")).return_value

    def test_move_rebuilds_pinned_url_without_following_location(self):
        client = self.cloud_parts(4)
        package = packages.PACKAGES['x86_64']
        suffix = f"/{REV}/{package.name}.001"
        for code in (301, 308, 404):
            with self.subTest(code=code):
                client.reset_mock()
                first = Response(b"", code)
                first.headers["Location"] = "https://example.invalid/anything"
                client.getresponse.side_effect = [first, Response(b"data")]
                with packages._part(package, 1, 4) as part:
                    self.assertTrue(first.closed)
                    self.assertEqual(part.read(), b"data")
                self.assertEqual([c.args for c in client.request.call_args_list],
                                 [("GET", "/NexoWatt/" + repo + suffix) for repo in ("ZOCKO", "GALAXIO")])
                self.assertEqual(client.close.call_count, 2)
        client.getresponse.side_effect = [Response(b"", 404), Response(b"short")]
        with self.assertRaises(packages.InvalidPackage):
            with packages._part(package, 1, 4):
                self.fail("unexpected size")

    def test_pc_upgrade_download_explicit_and_retryable(self):
        self.cpu.machine = "x86_64"
        path = self.fixture()
        self.assertEqual(self.change()["progress"], 100)
        old = self.previous().read_bytes()
        data = path.read_bytes()
        path.unlink()
        size = len(data) // 3
        client = self.cloud_parts(size)
        self.assertTrue(self.status()["updateAvailable"])
        self.assertTrue(self.request("play")["ok"])
        self.assertFalse(self.request("install")["ok"])
        client.request.assert_not_called()
        for corrupt in (True, False):
            parts = [Response(data[i:i+size]) for i in range(0, len(data), size)]
            if corrupt:
                parts[1] = Response(b"!" * size)
            client.getresponse.side_effect = parts
            self.assertTrue(self.request("install", confirm="download")["ok"])
            result = self.wait()
            self.assertEqual(result["progress"] == 100, not corrupt, result)
            self.assertEqual(self.status()["updateAvailable"], corrupt)
            self.assertEqual((self.root / packages.MARKER).read_bytes(),
                             old if corrupt else packages._stamp(self.package))
            self.assertTrue(self.request("play")["ok"])

    def test_cloud_reads_across_multiple_parts(self):
        client = self.cloud_parts(4)
        for data in (b"abcdefgh", b"abcdefghij"):
            with self.subTest(total=len(data)):
                client.reset_mock()
                package = replace(self.package, size=len(data), sha=hashlib.sha256(data).hexdigest())
                parts = [Response(data[i:i+4]) for i in range(0, len(data), 4)]
                parts[1].headers = {"Transfer-Encoding": "chunked"}
                client.getresponse.side_effect = parts
                with packages._cloud(package) as stream:
                    self.assertEqual(stream.read(0), b"")
                    client.request.assert_not_called()
                    self.assertEqual(stream.read(5), data[:5])
                    self.assertEqual(stream.read(), data[5:])
                    self.assertEqual(stream.read1(10), b"")
                self.assertEqual([call.args for call in client.request.call_args_list],
                                 [("GET", f"/NexoWatt/ZOCKO/{REV}/{package.name}.{i:03d}")
                                  for i in range(1, len(parts)+1)])
                self.assertEqual(client.close.call_count, len(parts))
                self.assertTrue(all(part.closed for part in parts))

    def test_cloud_cancellation_closes_active_part_without_prefetch(self):
        client = self.cloud_parts(4)
        for count in (1, 4):
            with self.subTest(consumed=count):
                client.reset_mock()
                response = Response(b"abcd")
                client.getresponse.return_value = response
                with self.assertRaises(games.Failure):
                    with packages._cloud(replace(self.package, size=8)) as stream:
                        self.assertEqual(stream.read1(count), b"abcd"[:count])
                        raise games.Failure("Installation abgebrochen.")
                self.assertTrue(response.closed)
                self.assertTrue(stream.closed)
                client.close.assert_called_once()
                client.request.assert_called_once()

    def test_cloud_verifies_each_part_and_reassembled_package(self):
        path = self.fixture()
        data = path.read_bytes()
        path.unlink()
        size = len(data) // 3
        client = self.cloud_parts(size)
        for case in ("short", "long", "encoding", "redirect", "swapped", "valid"):
            with self.subTest(case=case):
                client.reset_mock()
                parts = [Response(data[i:i+size]) for i in range(0, len(data), size)]
                if case == "swapped":
                    parts[0], parts[1] = parts[1], parts[0]
                elif case == "short":
                    parts[1] = Response(data[size:2*size-1])
                    parts[1].headers = {}
                elif case == "long":
                    parts[1] = Response(data[size:2*size+1])
                    parts[1].headers = {"Transfer-Encoding": "chunked"}
                elif case == "encoding":
                    parts[1].headers["Content-Encoding"] = "gzip"
                elif case == "redirect":
                    parts[1].status = 302
                client.getresponse.side_effect = parts
                self.assertTrue(self.request("install", confirm="download")["ok"])
                done = self.wait()
                self.assertEqual(self.status()["installed"], case == "valid", done["message"])
                self.assertEqual(self.root.exists(), case == "valid")
                if case == "swapped":
                    self.assertIn("Prüfsumme", done["message"])
                used = len(parts) if case in ("valid", "swapped") else 2
                self.assertEqual(client.request.call_count, used)
                self.assertEqual(client.close.call_count, used)
                self.assertTrue(all(part.closed for part in parts[:used]))

    def test_private_catalog_access_checked_on_device(self):
        self.fixture()
        extra = replace(games.KIPU, name="Test", premium_required=True)
        with patch.dict(games.GAMES, {"probe": extra}), patch.object(premium_service, "handle") as check:
            def entry():
                return next(g for g in self.request()["games"] if g["id"]=="probe")
            for reply in ({"ok": False, "active": True}, {"ok": True}, {"ok": True, "active": False}):
                check.return_value = reply
                self.assertFalse(entry()["entitled"])
                self.assertFalse(self.request("install", id="probe")["ok"])
                self.assertFalse(self.request("install", id="probe", entitled=True)["ok"])
                self.assertTrue(self.status()["freeGame"])
            check.return_value = {"ok": True, "active": True}
            self.assertTrue(entry()["entitled"])
            self.assertFalse(entry()["freeGame"])
            self.assertFalse(self.request("install", id="probe", confirm="download")["ok"])
            self.assertTrue(self.request("install", id="probe")["ok"])
            self.assertEqual(self.wait()["progress"], 100)
            self.assertTrue(self.request("play", id="probe")["ok"])
            check.return_value = {"ok": True, "active": False}
            self.assertFalse(self.request("play", id="probe")["ok"])
            game = gaming.inventory()[0]
            self.assertTrue(game["premiumRequired"])
            self.assertFalse(game["entitled"])
            self.assertTrue(self.request("remove", id="probe")["ok"])
            self.assertEqual(self.wait()["progress"], 100)
            self.assertEqual(gaming.inventory(), [])

    def test_kipu_pi5_full_hd_after_package_and_driver_checks(self):
        marker = self.home / "os-id"
        marker.touch()
        self.enterContext(patch.object(zocko_os, "OS_ID", marker))
        model = self.enterContext(patch.object(hardware, "_model", return_value="Raspberry Pi 5 Model B Rev 1.0"))
        prepare = self.enterContext(patch.object(zocko_os, "_zge_prepare", wraps=zocko_os._zge_prepare))
        live = self.enterContext(patch.object(zge_live, "create", return_value=None))
        run = self.enterContext(patch.object(zocko_os.subprocess, "Popen"))
        cmd = games._argv(games.KIPU, self.root)
        original = cmd.copy()
        for _ in range(2):
            zocko_os._launch_native(cmd)
            self.assertEqual(prepare.call_args.args[2], original)
            self.assertEqual(live.call_args.args[0], tuple(original))
            self.assertEqual(run.call_args.args[0], [*original, "--aufloesung=1080"])
            self.assertEqual(run.call_args.kwargs["env"]["SDL_APP_ID"], "ZockoKipu")
            self.assertEqual(cmd, original)

        # A USB installation authenticates the unmodified command before launch.
        meta = dict(id="kipu", version="1.7.0", runtime="script", entry="Spielen.sh", channel="release", access="free")
        with patch.object(studio_games, "installed", return_value=Mock(meta=meta)), \
             patch.object(studio_games.fmt, "verify_tree", return_value=True) as verify:
            zocko_os._launch_native(cmd)
            verify.assert_called_once_with(self.root, meta, full=True, with_receipt=True)
            self.assertEqual(run.call_args.kwargs["cwd"], self.root)
            self.assertEqual(run.call_args.args[0], [*original, "--aufloesung=1080"])
            with self.assertRaises(ValueError):
                zocko_os._launch_native([*cmd, "--aufloesung=720"])
            self.assertEqual(run.call_count, 3)

        for other in (["/tmp/Spielen.sh"], [*cmd, "--extra"]):
            zocko_os._launch_native(other, "native:kipu")
            self.assertEqual(run.call_args.args[0], other)
        model.return_value = "Raspberry Pi 4 Model B"
        zocko_os._launch_native(cmd)
        self.assertEqual(run.call_args.args[0], original)
        self.cpu.machine = "x86_64"
        pc = games._argv(games.KIPU, self.root)
        zocko_os._launch_native(pc)
        self.assertEqual(run.call_args.args[0], pc)

    def test_start_preserves_game_recipe_and_classifies_only_its_window(self):
        cmd = games._argv(games.KIPU, self.root)
        env = zocko_os._pairing_environment(cmd)
        self.assertEqual(env["SDL_VIDEO_X11_WMCLASS"], "ZockoKipu")
        self.assertIsNone(zocko_os._pairing_environment(["/tmp/Spielen.sh"]))
        self.assertIsNone(zocko_os._pairing_environment(cmd + ["--extra"]))
        self.assertEqual(game_graphics._identify(cmd, None), ("native:kipu", ""))
        self.assertIsNone(game_graphics._identify(["/tmp/Spielen.sh"], None)[0])
        with patch.object(game_graphics, "_mode", side_effect=AssertionError):
            self.assertEqual(game_graphics.prepare(cmd), cmd)
        with patch.object(browser_bar.subprocess, "run") as run:
            run.return_value = Mock(returncode=0, stdout=b'WM_CLASS = "node", "ZockoKipu"')
            self.assertEqual(browser_bar.external_window(1), "Game")
            run.return_value.stdout = b'WM_CLASS = "node", "node"'
            self.assertIsNone(browser_bar.external_window(1))

del _Fixture
if __name__ == "__main__":
    unittest.main()
