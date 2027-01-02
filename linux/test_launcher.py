"""Integration tests with real loopback requests and no external programs."""
import base64
import http.client
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from zipfile import ZipFile, ZIP_DEFLATED
import zlib

import launcher


def cover_png(width=1, height=1, color=b"\xff\xff\xff"):
    def chunk(tag, data):
        return len(data).to_bytes(4, "big") + tag + data + zlib.crc32(tag + data).to_bytes(4, "big")
    header = width.to_bytes(4, "big") + height.to_bytes(4, "big") + b"\x08\x02\0\0\0"
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) +
            chunk(b"IDAT", zlib.compress(b"\0" + color)) + chunk(b"IEND", b""))


# Two white pixels encoded as JPEG and both WebP variants.
COVER_JPEG = base64.b64decode(
    "/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAAgGBgcGBQgHBwcJCQgKDBQNDAsLDBkSEw8UHRofHh0aHBwg"
    "JC4nICIsIxwcKDcpLDAxNDQ0Hyc5PTgyPC4zNDL/2wBDAQkJCQwLDBgNDRgyIRwhMjIyMjIyMjIyMjIy"
    "MjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjL/wAARCAABAAIDASIAAhEBAxEB/8QA"
    "FQABAQAAAAAAAAAAAAAAAAAAAAf/xAAUEAEAAAAAAAAAAAAAAAAAAAAA/8QAFAEBAAAAAAAAAAAAAAAA"
    "AAAAAP/EABQRAQAAAAAAAAAAAAAAAAAAAAD/2gAMAwEAAhEDEQA/AL+AD//Z")
COVER_WEBP = base64.b64decode("UklGRiQAAABXRUJQVlA4IBgAAAAwAQCdASoCAAEAAUAmJaQAA3AA/vz0AAA=")
COVER_WEBP_LOSSLESS = base64.b64decode("UklGRh4AAABXRUJQVlA4TBEAAAAvAQAAAAfQ//73v/+BiOh/AAA=")


def release_fixture(version="0.11.1", prefix="v"):
    tag = prefix + version
    base = f"https://github.com/NexoWatt/ZOCKO/releases/download/{tag}/"
    return {"draft": False, "prerelease": False, "tag_name": tag,
            "assets": [{"name": name, "state": "uploaded", "browser_download_url": base + name}
                       for name in (f"ZOCKO-{version}.zip", f"zocko_{version}_all.deb",
                                    f"ZOCKO-{version}.zip.sig", f"zocko_{version}_all.deb.sig")]}


class LaunchTests(unittest.TestCase):
    def setUp(self):
        # The mocked GitHub responses describe an installation at 0.11.0.
        installed = patch.object(launcher, "VERSION", "0.11.0")
        installed.start()
        self.addCleanup(installed.stop)
        source = patch("secureupdate.release_project", return_value="NexoWatt/ZOCKO")
        self.project = source.start()
        self.addCleanup(source.stop)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        web = Path(tmp.name) / "web"
        web.mkdir()
        (web / "index.html").write_text("<p>Hallo</p>")
        secret = web.parent / "secret.js"
        secret.write_text("x")
        (web / "link.js").symlink_to(secret)
        (web / "internal.py").write_text("y")
        self.config = web.parent / ".config/zocko/sd.json"
        self.card = web.parent / "SD Karte/ZOCKO/ROMs"
        self.s = launcher.Server(web, 0, config=self.config)
        t = threading.Thread(target=self.s.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
        t.start()
        self.addCleanup(self.s.server_close)
        self.addCleanup(self.s.shutdown)
        p = patch.object(launcher, "launch")
        self.spawn = p.start()
        self.addCleanup(p.stop)
        self.roms = web.parent / "ZOCKO/ROMs"
        self.browser = web.parent / "Chromium Data/zocko-profile"
        self.web_profile = self.browser.with_name("zocko-web")
        self.prefs = self.web_profile / "Default/Preferences"
        root = patch.object(launcher, "ROM_HOME", self.roms)
        root.start()
        self.addCleanup(root.stop)
        self.cache = web.parent / ".cache/zocko/starter"
        cache = patch.object(launcher, "STARTER_CACHE", self.cache)
        cache.start()
        self.addCleanup(cache.stop)

    def call(self, route="", body=None, headers=None, raw=None):
        h = {"Content-Type": "application/json", "Origin": self.s.origin}
        h.update(headers or {})
        c = http.client.HTTPConnection(*self.s.server_address, timeout=2)
        try:
            c.request("POST" if body is not None else "GET", self.s.session + route if raw is None else raw,
                      body, h)
            reply = c.getresponse()
            data = reply.read()
            self.assertEqual(reply.getheader("Referrer-Policy"), "no-referrer")
            self.assertIsNone(reply.getheader("Access-Control-Allow-Origin"))
            return reply.status, data
        finally:
            c.close()

    @patch.object(launcher, "hardware_info", return_value={"arch": "x86_64"})
    @patch.object(launcher, "executable", return_value="/usr/bin/xdg-open")
    def test_protondb_catalog_only(self, _, hardware):
        for value in ("1240440", "app_heroic", "stream_halo?foo", "/etc", "https://example.org"):
            self.assertEqual(self.call("api/launch", json.dumps({"id": "protondb:" + value}))[0], 400)
        request = '{"id":"protondb:stream_halo"}'
        hardware.return_value = {"arch": "arm64"}
        self.assertEqual(self.call("api/launch", request)[0], 400)
        self.spawn.assert_not_called()
        hardware.return_value = {"arch": "x86_64"}
        self.assertEqual(self.call("api/launch", request)[0], 200)
        self.spawn.assert_called_once_with(["/usr/bin/xdg-open", "https://www.protondb.com/app/1240440"])

    @patch.object(launcher, "executable", return_value="/usr/bin/chromium-browser")
    def test_chromium_snap_profile(self, browser):
        with patch.object(Path, "is_file", return_value=True), patch.object(os, "access", return_value=True):
            self.assertEqual(launcher.chromium_profile(),
                             ("/snap/bin/chromium", Path.home() / "snap/chromium/common/zocko-profile"))
            browser.return_value = "/usr/bin/chromium"
            self.assertEqual(launcher.chromium_profile(), ("/usr/bin/chromium", launcher.PROFILE))

    @patch.object(launcher, "chromium_profile", return_value=("/usr/bin/chromium", Path("/test/profile")))
    def test_console_stream_window(self, profile):
        with patch.dict(os.environ, {"ZOCKO_SESSION":"1"}):
            self.assertTrue(json.loads(self.call("api/apps")[1])["consoleSession"])
            streams = [key for key, app in launcher.APPS.items() if app["kind"] == "Stream"]
            self.assertEqual(len(streams), 21)
            self.assertEqual(len({launcher.CLOUD[key][1] for key in streams}), len(streams))
            for key in ("../file", "app_steam", "https://play.xbox.com/", "xboxremote?fake"):
                self.assertEqual(self.call("api/launch", json.dumps({"id": "screen:" + key}))[0], 400)
            self.spawn.assert_not_called()
            providers = [key for key, app in launcher.APPS.items() if app["kind"] == "Cloud"]
            for key in streams + providers + ["xbox_all", "xboxremote"]:
                self.s.next_launch = 0
                self.assertEqual(self.call("api/launch", json.dumps({"id": "screen:" + key}))[0], 200)
                args = self.spawn.call_args.args[0]
                scope = key if key in providers else "xbox"
                self.assertIn("--user-data-dir=/test/zocko-" + scope, args)
                self.assertEqual(args[-2:], ["--", launcher.CLOUD[key][1]])
                self.assertIn("--class=ZockoStream", args)
                self.assertIn("--force-dark-mode", args)
                self.assertIn("--start-fullscreen", args)
                self.assertNotIn("--start-maximized", args)
                self.assertIn("--new-window", args)
                self.assertFalse(any(arg.startswith(("--app=", "--kiosk")) for arg in args))
                self.assertIn("--ozone-platform=x11", args)
                self.assertNotIn(self.s.session, " ".join(args))
            with patch.dict(os.environ, {"ZOCKO_SESSION": "0"}):
                args = launcher.stream_window("luna")
                self.assertIn("--start-fullscreen", args)
                self.assertNotIn("--ozone-platform=x11", args)
                self.assertIn("--user-data-dir=/test/zocko-luna", args)
                self.assertEqual(args[-2:], ["--", launcher.CLOUD["luna"][1]])
            profile.return_value = (None, Path("/test/profile"))
            with self.assertRaises(ValueError):
                launcher.stream_window("xboxremote")

    @patch.object(launcher, "executable", return_value="/usr/bin/xdg-open")
    def test_removed_services_cannot_launch_from_saved_ids(self, _):
        for key in ("app_play", "shop_play", "play_apps", "play_devices", "play_pc",
                    "play_media_youtube", "playfor_game_openttd", "app_nintendo", "shop_nintendo",
                    "playfor_pick_zara"):
            for prefix in ("", "web:", "setup:"):
                request = json.dumps({"id": prefix + key})
                self.assertEqual(self.call("api/launch", request)[0], 400, request)
        self.spawn.assert_not_called()

    @patch.object(launcher, "chromium_profile")
    def test_browser_desktop_and_console(self, profile):
        profile.return_value = ("/snap/bin/chromium", self.browser)
        url = "https://shop.example.org:8443/games?q=abc%20xyz&lang=de#details"
        request = json.dumps({"url": url})
        with patch.dict(os.environ, {"ZOCKO_SESSION": "1"}):
            status, data = self.call("api/browser", request)
            self.assertEqual(status, 200)
            self.assertEqual(json.loads(data), {"ok": True})
            self.spawn.assert_called_once_with([
                "/snap/bin/chromium", "--user-data-dir=" + str(self.web_profile), "--profile-directory=Default",
                "--no-first-run", "--no-default-browser-check", "--class=ZockoBrowser",
                "--start-maximized", "--new-window", "--ozone-platform=x11", "--force-dark-mode",
                "--disable-features=Translate", "--", url])
            self.assertEqual(self.call("api/browser", request)[0], 429)
            self.assertEqual(self.call("api/launch", '{"id":"steam"}')[0], 429)
            self.assertEqual(self.spawn.call_count, 1)
        with patch.dict(os.environ, {"ZOCKO_SESSION": "0"}):
            self.s.next_launch = 0
            long_url = "https://xn--bcher-kva.example/%C3%A4".ljust(2048, "a")
            self.assertEqual(self.call("api/browser", json.dumps({"url": long_url}))[0], 200)
            args = self.spawn.call_args.args[0]
            self.assertEqual(args[-1], long_url)
            self.assertNotIn("--ozone-platform=x11", args)

    @patch.object(launcher, "chromium_profile")
    def test_browser_save_as_and_both_libraries(self, profile):
        profile.return_value = ("/usr/bin/chromium", self.browser)
        game = self.card / "nes/Example.nes"
        game.parent.mkdir(parents=True)
        game.write_bytes(b"existing")
        self.assertEqual(self.pick(self.card)["count"], 1)
        self.assertEqual(self.call("api/browser", '{"url":"https://example.org/"}')[0], 200)
        self.assertEqual(json.loads(self.prefs.read_bytes())["download"],
                         {"prompt_for_download": True, "default_directory": str(self.roms)})
        self.assertEqual(self.prefs.stat().st_mode & 0o777, 0o600)
        self.assertFalse(self.browser.exists())
        self.assertEqual({p.name for p in self.roms.iterdir() if p.is_dir()}, set(launcher.SYSTEMS))
        target = self.roms / "nes/Example.nes"
        partial = target.with_suffix(".nes.crdownload")
        partial.write_bytes(b"download")
        self.assertEqual([g["source"] for g in self.games()], ["sd"])
        partial.rename(target)
        games = self.games()
        self.assertEqual({g["source"] for g in games}, {"sd", "local"})
        self.assertEqual(len({g["id"] for g in games}), 2)
        self.assertEqual(game.read_bytes(), b"existing")
        self.assertEqual(list(self.card.iterdir()), [game.parent])
        self.assertEqual(self.spawn.call_count, 1)

    def test_browser_prefs_preserve_destination_and_refuse_active_profile_writes(self):
        self.prefs.parent.mkdir(parents=True)
        setting = {"download": {"prompt_for_download": False, "default_directory": "/media/card"},
                   "other": {"value": "custom"}}
        self.prefs.write_text(json.dumps(setting))
        lock = self.web_profile / "SingletonLock"
        lock.symlink_to("host-12345")
        with self.assertRaises(ValueError):
            launcher.browser_downloads(self.web_profile)
        self.assertEqual(json.loads(self.prefs.read_bytes()), setting)
        lock.unlink()
        launcher.browser_downloads(self.web_profile)
        setting["download"]["prompt_for_download"] = True
        self.assertEqual(json.loads(self.prefs.read_bytes()), setting)
        lock.symlink_to("host-12345")
        inode = self.prefs.stat().st_ino
        launcher.browser_downloads(self.web_profile)
        self.assertEqual(self.prefs.stat().st_ino, inode)

    @patch.object(launcher, "chromium_profile")
    def test_browser_refuses_unsafe_preferences(self, profile):
        profile.return_value = ("/usr/bin/chromium", self.browser)
        self.prefs.parent.mkdir(parents=True)
        for contents in ("invalid", "[]", '{"download":42}'):
            self.prefs.write_text(contents)
            self.assertEqual(self.call("api/browser", '{"url":"https://example.org/"}')[0], 400)
            self.assertEqual(self.prefs.read_text(), contents)
        self.prefs.unlink()
        self.prefs.symlink_to(self.s.web / "index.html")
        self.assertEqual(self.call("api/browser", '{"url":"https://example.org/"}')[0], 400)
        self.assertTrue(self.prefs.is_symlink())
        self.spawn.assert_not_called()

    @patch.object(launcher, "chromium_profile", return_value=(None, Path("/test/profile")))
    def test_browser_access_and_failures(self, profile):
        request = '{"url":"https://example.org/"}'
        self.assertEqual(self.call("api/browser")[0], 404)
        self.assertEqual(self.call("api/browser", request, raw="/api/browser")[0], 403)
        for headers in ({"Origin": "null"}, {"Host": "example.org"}, {"Sec-Fetch-Site": "cross-site"}):
            self.assertEqual(self.call("api/browser", request, headers)[0], 403)
        self.assertEqual(self.call("api/browser", request, {"Content-Type": "text/plain"})[0], 415)
        for route in ("api/launch", "api/folder", "api/browser?x", "api/browser/"):
            self.assertEqual(self.call(route, request)[0], 400)
        for value in ("https://example.org/", "browser:https://example.org/", "screen:https://example.org/"):
            self.assertEqual(self.call("api/launch", json.dumps({"id": value}))[0], 400)
        profile.assert_not_called()
        self.assertEqual(self.call("api/browser", request)[0], 404)
        self.spawn.assert_not_called()
        profile.return_value = ("/usr/bin/chromium", self.browser)
        self.spawn.side_effect = OSError
        self.assertEqual(self.call("api/browser", request)[0], 503)

    @patch.object(launcher, "chromium_profile")
    def test_browser_rejects_malformed_and_nonpublic_addresses(self, profile):
        for body in ("{}", "[]", '{"url":null}', '{"url":42}', '{"url":["https://example.org"]}',
                     '{"url":"https://one.org","url":"https://two.org"}',
                     '{"url":"https://example.org/","args":"--kiosk"}', "[" * 1500 + "]" * 1500):
            self.assertEqual(self.call("api/browser", body)[0], 400)
        for url in (
            "", "--kiosk", "http://example.org/", "//example.org/", "file:///etc/passwd",
            "javascript:alert(0)", "https://", "https:///example.org", "https://example.org:0",
            "https://example.org:65536", "https://example.org:", "https://example.org:q",
            "https://user:pass@example.org", "https://@example.org/", "https://example.org\\@localhost",
            "https://localhost", "https://foo.LOCALHOST", "https://printer.local", "https://device.home.arpa",
            "https://127.0.0.1", "https://[::1]", "https://192.168.10.1:8080/", "https://[fd00::1]",
            "https://127.1", "https://2130706433", "https://0177.0.0.01", "https://0x7f.0x1/",
            "https://%31%32%37.0.0.1", "https://example..org", "https://-bad.org", "https://bad-.org",
            "https://example.org/a b", "https://example.org/\x00", "https://ex\tample.org/",
            "https://example.org/\r\n--kiosk", "https://example.org/%0a", "https://example.org/%7F",
            "https://example.org/%x", "https://example.org/".ljust(2049, "a")
        ):
            with self.subTest(url=url):
                self.assertEqual(self.call("api/browser", json.dumps({"url": url}))[0], 400)
        profile.assert_not_called()
        self.spawn.assert_not_called()

    def test_static_scope(self):
        self.assertEqual(self.s.server_address[0], "127.0.0.1")
        self.assertEqual(self.call(), (200, b"<p>Hallo</p>"))
        for route in ["../secret.js", "%2e%2e/secret.js", "link.js", "internal.py", "%00", "/etc/passwd"]:
            self.assertEqual(self.call(route)[0], 404)

    def test_invalid_origins_and_routes(self):
        for h in [{"Host": "example.org"}, {"Origin": "null"}, {"Origin": "https://example.org"},
                  {"Sec-Fetch-Site": "cross-site"}]:
            self.assertEqual(self.call("api/exit", "{}", h)[0], 403)
        self.assertEqual(self.call(raw="/api/apps")[0], 403)
        self.assertEqual(self.call("api/exit")[0], 404)
        self.assertEqual(self.call("api/exit", "{}", {"Content-Type": "text/plain"})[0], 415)
        self.assertFalse(self.s.stop_requested.is_set())

    def test_launch_rejects_untrusted_input(self):
        for body in ["[]", "123", "{}", "x" * 555, '{"id":[]}', '{"id":"steam","args":"x"}',
                     '{"id":"https://example.org"}', '{"id":"moonlight;true"}']:
            self.assertEqual(self.call("api/launch", body)[0], 400)
        self.spawn.assert_not_called()

    def update_response(self, connection, data, status=200):
        response = connection.return_value.getresponse.return_value.__enter__.return_value
        response.status = status
        response.read.return_value = data if isinstance(data, bytes) else json.dumps(data).encode()
        self.s.update.expires = 0
        code, result = self.call("api/update")
        self.assertEqual(code, 200)
        return json.loads(result)

    @patch.object(launcher, "HTTPSConnection")
    def test_update_after_rename_rejects_stale_urls(self, connection):
        self.s.update = launcher.ReleaseCheck(Path("/usr/share/zocko"))
        self.project.return_value = "NexoWatt/GALAXIO"
        data = release_fixture()
        self.assertEqual(self.update_response(connection, data)["state"], "error")
        self.assertIsNone(self.s.update.url)
        for asset in data["assets"]:
            asset["browser_download_url"] = asset["browser_download_url"].replace("/ZOCKO/", "/GALAXIO/")
        self.assertEqual(self.update_response(connection, data)["state"], "available")
        self.assertEqual(connection.return_value.request.call_args.args[1], "/repos/NexoWatt/GALAXIO/releases/latest")
        self.assertEqual(self.s.update.url, "https://github.com/NexoWatt/GALAXIO/releases/download/"
                                            "v0.11.1/zocko_0.11.1_all.deb")

    @patch.object(launcher, "HTTPSConnection")
    @patch("secureupdate.install")
    def test_update_checked_deb_and_expiry(self, install, connection):
        self.s.update = launcher.ReleaseCheck(Path("/usr/share/zocko"))
        request = '{"version":"0.11.1"}'
        self.assertEqual(self.call("api/update", headers={"Origin": "null"})[0], 403)
        self.assertEqual(self.call("api/update-open", request)[0], 400)
        connection.assert_not_called()
        result = self.update_response(connection, release_fixture())
        self.assertEqual(result, {"ok": True, "state": "available", "version": "0.11.1", "format": "DEB"})
        self.assertEqual(json.loads(self.call("api/update")[1]), result)
        connection.assert_called_once_with("api.github.com", timeout=5)
        call = connection.return_value.request.call_args
        self.assertEqual(call.args, ("GET", "/repos/NexoWatt/ZOCKO/releases/latest"))
        self.assertEqual(set(call.kwargs["headers"]), {"User-Agent", "Accept", "X-GitHub-Api-Version"})
        connection.return_value.close.assert_called_once()
        for bad in [{"version": "0.4.0"}, {"version": "v0.11.1"}, {"version": "0.11.1", "url": "https://example.org"},
                    {"version": ["0.11.1"]}, {"version": "0.11.1;echo"}, {"url": "file:///tmp/test"}]:
            self.assertEqual(self.call("api/update-open", json.dumps(bad))[0], 400)
        self.assertEqual(self.call("api/update-open", request, {"Origin": "null"})[0], 403)
        self.spawn.assert_not_called()
        self.assertEqual(self.call("api/update-open", '{"version":"0.11.1","channel":"beta"}')[0], 400)
        self.s.update.expires = 0
        self.assertEqual(self.call("api/update-open", request)[0], 202)
        self.assertEqual(connection.call_count, 2)
        self.assertEqual(self.wait_for_job()["state"], "installed")
        self.assertEqual(self.call("api/update-open", request)[0], 409)
        self.assertEqual(install.call_args.args[:3], ("DEB", "0.11.1",
            "https://github.com/NexoWatt/ZOCKO/releases/download/v0.11.1/zocko_0.11.1_all.deb"))
        self.spawn.assert_not_called()
        self.s.update = launcher.ReleaseCheck(Path("/usr/share/zocko"))
        self.update_response(connection, release_fixture())
        self.s.update.expires = 0
        response = connection.return_value.getresponse.return_value.__enter__.return_value
        response.read.return_value = json.dumps(release_fixture("1.0.0")).encode()
        self.assertEqual(self.call("api/update-open", request)[0], 400)
        self.assertEqual(install.call_count, 1)
        self.assertEqual(json.loads(self.call("api/update")[1])["version"], "1.0.0")

    def wait_for_job(self):
        for _ in range(100):
            code, data = self.call("api/update-status")
            self.assertEqual(code, 200)
            result = json.loads(data)
            if result.get("state") != "loading":
                return result
            time.sleep(.01)
        self.fail("update worker never completed")

    @patch.object(launcher, "HTTPSConnection")
    @patch("secureupdate.install", side_effect=OSError("private path"))
    def test_update_managed_zip_and_install_failure(self, install, connection):
        (self.s.web.parent / ".zocko-managed").touch()
        self.s.update = launcher.ReleaseCheck(self.s.web.parent)
        release = release_fixture("2.0.0", "")
        self.assertEqual(self.update_response(connection, release),
                         {"ok": True, "state": "available", "version": "2.0.0", "format": "ZIP"})
        request = '{"version":"2.0.0","channel":"stable"}'
        self.assertEqual(self.call("api/update-open", request)[0], 202)
        result = self.wait_for_job()
        self.assertEqual(result["state"], "error")
        self.assertNotIn("private", result["error"])
        self.assertEqual(install.call_args.args[:3], ("ZIP", "2.0.0",
            "https://github.com/NexoWatt/ZOCKO/releases/download/2.0.0/ZOCKO-2.0.0.zip"))
        self.assertEqual(self.call("api/update-open", request)[0], 400)
        self.spawn.assert_not_called()

    @patch.object(launcher, "HTTPSConnection")
    @patch("secureupdate.install")
    def test_update_beta_channel_and_signed_assets(self, install, connection):
        self.s.update = launcher.ReleaseCheck(Path("/usr/share/zocko"))
        stable = release_fixture("0.12.0")
        self.assertEqual(self.update_response(connection, stable)["version"], "0.12.0")
        response = connection.return_value.getresponse.return_value.__enter__.return_value
        response.read.return_value = json.dumps([stable, dict(release_fixture("0.13.0"), prerelease=True),
                                                 dict(release_fixture("0.14.0"), draft=True), {}]).encode()
        self.assertEqual(json.loads(self.call("api/update-beta")[1])["version"], "0.13.0")
        self.assertEqual(connection.return_value.request.call_args.args[1], "/repos/NexoWatt/ZOCKO/releases?per_page=20")
        self.assertEqual(self.call("api/update-open", '{"version":"0.13.0"}')[0], 400)
        request = '{"version":"0.13.0","channel":"beta"}'
        self.assertEqual(self.call("api/update-open", request)[0], 202)
        self.assertEqual(self.wait_for_job()["state"], "installed")
        self.assertEqual(install.call_args.args[1], "0.13.0")
        self.s.update = launcher.ReleaseCheck(Path("/usr/share/zocko"))
        bad_sig = dict(stable["assets"][-1], browser_download_url="https://invalid.example/file.sig")
        for attachments in ([], [bad_sig], [stable["assets"][-1]]*2):
            bad = dict(stable, assets=stable["assets"][:-1]+attachments)
            self.assertEqual(self.update_response(connection, bad)["state"], "error")

    @patch.object(launcher, "HTTPSConnection")
    def test_update_does_not_change_installation_format(self, connection):
        request = '{"version":"0.11.1"}'
        release = release_fixture()
        self.assertEqual(self.update_response(connection, release),
                         {"ok": True, "state": "available", "version": "0.11.1", "format": "SOURCE"})
        self.assertEqual(self.call("api/update-open", request)[0], 400)
        (self.s.web.parent / ".zocko-managed").touch()
        for root, missing in ((self.s.web.parent, 0), (Path("/usr/share/zocko"), 1)):
            self.s.update = launcher.ReleaseCheck(root)
            self.assertEqual(self.update_response(connection, release)["state"], "available")
            partial = release_fixture()
            partial["assets"].pop(missing)
            response = connection.return_value.getresponse.return_value.__enter__.return_value
            response.read.return_value = json.dumps(partial).encode()
            self.s.update.expires = 0
            self.assertEqual(self.call("api/update-open", request)[0], 400)
            self.assertEqual(json.loads(self.call("api/update")[1])["state"], "error")
        self.spawn.assert_not_called()

    @patch.object(launcher, "HTTPSConnection")
    def test_update_no_release_current_or_older(self, connection):
        self.assertEqual(self.update_response(connection, {}, 404),
                         {"ok": True, "state": "none", "version": "", "format": ""})
        for version in (launcher.VERSION, "0.3.80"):
            result = self.update_response(connection, release_fixture(version))
            self.assertEqual(result["state"], "current")
            self.assertEqual(self.call("api/update-open", json.dumps({"version": version}))[0], 400)
        self.spawn.assert_not_called()

    @patch.object(launcher, "HTTPSConnection")
    def test_update_rejects_untrusted_release_data(self, connection):
        self.s.update = launcher.ReleaseCheck(Path("/usr/share/zocko"))
        release = release_fixture()
        bad = [[], {}, b"invalid json", b" " * (launcher.RELEASE_LIMIT + 1),
               dict(release, prerelease=True), dict(release, draft=True), dict(release, assets=None)]
        for tag in ("v2", "V1.0.1", "v2.0.0-alpha", "v02.0.0", "1.1.1/../file", "1.0.0\n", [], 4):
            bad.append(dict(release, tag_name=tag))
        asset = release["assets"][1]
        url = asset["browser_download_url"]
        for altered in (url.replace("github.com", "github.com.example.org"), url.replace("https:", "http:"),
                        url.replace("NexoWatt", "other"), url.replace("/v0.", "/0."), url + "?url=elsewhere"):
            bad.append(dict(release, assets=[dict(asset, browser_download_url=altered)]))
        for altered in (dict(asset, state="starter"), dict(asset, name="zocko_0.11.1_all.sh")):
            bad.append(dict(release, assets=[altered]))
        for invalid in bad:
            self.assertEqual(self.update_response(connection, invalid)["state"], "error")
            self.assertEqual(self.call("api/update-open", '{"version":"0.11.1"}')[0], 400)
        self.spawn.assert_not_called()

    @patch.object(launcher, "HTTPSConnection")
    def test_update_failures_are_cached_and_clear_previous_link(self, connection):
        self.s.update = launcher.ReleaseCheck(Path("/usr/share/zocko"))
        self.update_response(connection, release_fixture())
        for status in (301, 403, 429, 500):
            result = self.update_response(connection, b"private details", status)
            self.assertEqual(result["state"], "error")
            self.assertNotIn("private", result["error"])
            self.assertEqual(self.call("api/update-open", '{"version":"0.11.1"}')[0], 400)
        connection.reset_mock()
        connection.return_value.request.side_effect = TimeoutError("private details")
        error = self.update_response(connection, {})
        self.assertFalse(error["ok"])
        self.assertNotIn("private", error["error"])
        self.assertEqual(json.loads(self.call("api/update")[1]), error)
        connection.assert_called_once()
        self.spawn.assert_not_called()

    @patch.object(launcher, "executable", return_value="/usr/bin/xdg-open")
    def test_allowlist_and_repeat(self, _):
        apps = json.loads(self.call("api/apps")[1])["apps"]
        self.assertEqual({a["id"] for a in apps}, set(launcher.APPS))
        self.assertEqual(self.call("api/launch", '{"id":"xbox"}')[0], 200)
        self.spawn.assert_called_once_with(["/usr/bin/xdg-open", launcher.CLOUD["xbox"][1]])
        self.assertEqual(self.call("api/launch", '{"id":"steam"}')[0], 429)

    @patch.object(os, "sysconf", side_effect={"SC_PHYS_PAGES": 2097152, "SC_PAGE_SIZE": 4096}.get)
    @patch.object(os, "uname")
    def test_device_class_only(self, uname, _):
        board = self.s.web.parent / "model"
        with patch.object(launcher, "BOARD_MODEL", board):
            for machine, label, arch, model in [
                ("aarch64", b"Raspberry Pi 5 Model B Rev 1.0\0private", "arm64", "Raspberry Pi 5"),
                ("armv7l", b"Raspberry Pi 4 Model B Rev 1.4", "arm", "Raspberry Pi 4"),
                ("arm64", b"Raspberry Pi Zero 2 W", "arm64", "Raspberry Pi"),
                ("x86_64", b"Some vendor private 001", "x86_64", "Linux-PC"),
                ("i686", b"", "x86", "Linux-PC"),
                ("riscv64", b"Unknown", "other", "Linux-Gerät"),
            ]:
                with self.subTest(machine=machine):
                    board.write_bytes(label)
                    uname.return_value.machine = machine
                    info = json.loads(self.call("api/apps")[1])["hardware"]
                    self.assertEqual(info, {"arch": arch, "model": model, "ramMiB": 8192})
            board.unlink()
            uname.return_value.machine = "aarch64"
            with patch.object(os, "sysconf", side_effect=OSError):
                self.assertEqual(launcher.hardware_info(),
                                 {"arch": "arm64", "model": "Linux-Gerät", "ramMiB": 0})

    @patch.object(launcher, "executable", return_value="/usr/bin/xdg-open")
    @patch.object(launcher, "native_command", side_effect=lambda app: ["/bin/steam"] if app == "steam" else None)
    def test_installed_is_separate_from_browser_fallback(self, native, executable):
        apps = {a["id"]: a for a in json.loads(self.call("api/apps")[1])["apps"]}
        self.assertEqual(native.call_count, len(launcher.LOCAL))
        executable.assert_called_once_with("xdg-open")
        for key in ("xbox", "geforcenow"):
            self.assertTrue(apps[key]["available"])
            self.assertFalse(apps[key]["native"])
        self.assertTrue(apps["steam"]["native"])
        self.assertTrue(apps["steam"]["available"])
        self.assertFalse(apps["duckstation"]["available"])
        executable.return_value = None
        apps = {a["id"]: a for a in json.loads(self.call("api/apps")[1])["apps"]}
        self.assertFalse(apps["geforcenow"]["available"])
        self.assertTrue(apps["steam"]["native"])

    @patch.object(launcher, "executable", return_value="/usr/bin/xdg-open")
    @patch.object(launcher, "native_command", return_value=["/usr/bin/client"])
    def test_web_launch_bypasses_installed_client_and_only_accepts_catalog_ids(self, native, opener):
        for key in ("web:https://example.org", "web:setup:steam", "web:geforcenow;id",
                    "web:duckstation", "web:web:xbox", "web:../../"):
            self.assertEqual(self.call("api/launch", json.dumps({"id": key}))[0], 400)
        self.spawn.assert_not_called()
        self.assertEqual(self.call("api/launch", '{"id":"web:geforcenow"}')[0], 200)
        self.spawn.assert_called_once_with(["/usr/bin/xdg-open", launcher.CLOUD["geforcenow"][1]])
        native.assert_not_called()
        self.s.next_launch = 0
        opener.return_value = None
        self.assertEqual(self.call("api/launch", '{"id":"web:geforcenow"}')[0], 404)
        self.assertEqual(self.call("api/launch", '{"id":"geforcenow"}')[0], 200)
        self.spawn.assert_called_with(["/usr/bin/client"])

    @patch.object(launcher, "executable", return_value=None)
    def test_missing_app_and_exit(self, _):
        self.assertEqual(self.call("api/launch", '{"id":"steam"}')[0], 404)
        self.assertEqual(self.call("api/exit", "{}")[0], 200)
        self.assertTrue(self.s.stop_requested.wait(1))

    def steam_home(self, flatpak=False):
        home = self.s.web.parent / "home"
        home.mkdir()
        client = (["/usr/bin/flatpak", "run", "com.valvesoftware.Steam"] if flatpak else
                  ["/usr/games/steam"])
        for stub in (patch.object(Path, "home", return_value=home),
                     patch.object(launcher, "hardware_info", return_value={"arch": "x86_64"}),
                     patch.object(launcher, "native_command",
                                  side_effect=lambda app: client if app == "app_steam" else None)):
            stub.start()
            self.addCleanup(stub.stop)
        if flatpak:
            home /= ".var/app/com.valvesoftware.Steam"
        steam = home / ".local/share/Steam/steamapps"
        steam.mkdir(parents=True)
        return steam, client

    @staticmethod
    def manifest(steam, number, name="Testspiel", state="4", folder="Spielordner", appid=None):
        path = steam / f"appmanifest_{number}.acf"
        path.write_text(f'''// Steam manifest
"AppState"
{{
    "appid" "{appid or number}"
    "name" "{name}"
    "StateFlags" "{state}"
    "installdir" "{folder}"
    "LastOwner" "PRIVATE_USER_ID"
    "LauncherPath" "/untrusted/program"
    "InstalledDepots" {{ "111" {{ "manifest" "333" }} }}
}}
''', encoding="utf-8")
        return path

    def test_steam_libraries_launch_and_rescan(self):
        steam, client = self.steam_home()
        second = self.s.web.parent / "Spiele SSD/steamapps"
        for folder in (steam, second):
            (folder / "common/Spielordner").mkdir(parents=True)
        (steam / "libraryfolders.vdf").write_text(
            '"libraryfolders" { "0" { "path" "' + str(steam.parent) + '" } "1" { "path" "' +
            str(second.parent) + '" "apps" { "456" "1000" } } }', encoding="utf-8")
        self.manifest(steam, 123, "Zweiter Titel")
        path = self.manifest(second, 456, 'Abenteuer & Rätsel')
        status, response = self.call("api/apps")
        self.assertEqual(status, 200)
        for private in [os.fsencode(steam), os.fsencode(second), b"PRIVATE_USER_ID", b"/untrusted/program"]:
            self.assertNotIn(private, response)
        games = json.loads(response)["steamGames"]
        self.assertEqual([game["id"] for game in games], ["steam:456", "steam:123"])
        self.assertEqual(games[0], {"id": "steam:456", "name": "Abenteuer & Rätsel",
                                    "available": True, "native": True, "kind": "Steam"})
        self.assertEqual(self.call("api/launch", '{"id":"steam:456"}')[0], 200)
        self.spawn.assert_called_once_with(client + ["-applaunch", "456"])
        path.unlink()
        self.s.next_launch = 0
        self.assertEqual(self.call("api/launch", '{"id":"steam:456"}')[0], 404)
        self.spawn.assert_called_once()

    def test_steam_catalog_installations(self):
        _, client = self.steam_home()
        titles = [a for a in launcher.APPS.values() if "steamId" in a]
        self.assertTrue(titles)
        for game in titles:
            with self.subTest(title=game["id"]):
                self.s.next_launch = 0
                req = json.dumps({"id": "install:" + game["id"]})
                self.assertEqual(self.call("api/launch", req)[0], 200)
                self.spawn.assert_called_with(client + ["steam://install/" + game["steamId"]])

    def test_flatpak_steam_install_and_play(self):
        steam, client = self.steam_home(flatpak=True)
        with patch.dict(launcher.APPS, {"sample": {"steamId": "123"}}):
            self.assertEqual(self.call("api/launch", '{"id":"install:sample"}')[0], 200)
            self.spawn.assert_called_once_with(client + ["steam://install/123"])
        self.s.next_launch = 0
        self.assertEqual(self.call("api/launch", '{"id":"steam:123"}')[0], 404)
        (steam / "common/Spielordner").mkdir(parents=True)
        self.manifest(steam, 123)
        self.assertEqual(json.loads(self.call("api/apps")[1])["steamGames"][0]["id"], "steam:123")
        self.assertEqual(self.call("api/launch", '{"id":"steam:123"}')[0], 200)
        self.spawn.assert_called_with(client + ["-applaunch", "123"])

    def test_steam_rejects_bad_manifests_and_paths(self):
        steam, _ = self.steam_home()
        real = steam / "common/Spielordner"
        real.mkdir(parents=True)
        (real.parent / "link").symlink_to(real)
        self.manifest(steam, 101, state="6")
        self.manifest(steam, 102, appid=111)
        self.manifest(steam, 103, folder="..")
        self.manifest(steam, 104, folder="link")
        self.manifest(steam, 105, folder="fehlend")
        self.manifest(steam, 106, folder=str(real))
        (steam / "appmanifest_107.acf").symlink_to(self.manifest(steam, 108, appid=107))
        os.mkfifo(steam / "appmanifest_109.acf")
        with self.manifest(steam, 110).open("ab") as huge:
            huge.truncate(1024 * 1024 + 1)
        with self.manifest(steam, 111).open("ab") as broken:
            broken.write(b'"AppState" {')
        other = self.s.web.parent / "other/steamapps"
        (other / "common/Spielordner").mkdir(parents=True)
        self.manifest(other, 112)
        link = other.parent.with_name("extern")
        link.symlink_to(other.parent)
        (steam / "libraryfolders.vdf").write_text(
            '"LibraryFolders" { "1" "' + str(link) + '" "2" "' + str(other / "..") + '" }')
        self.assertEqual(json.loads(self.call("api/apps")[1])["steamGames"], [])
        self.assertEqual(self.call("api/launch", '{"id":"steam:112"}')[0], 404)
        self.spawn.assert_not_called()

    def test_steam_rejects_invalid_ids_and_unavailable_clients(self):
        self.steam_home()
        for action in ("install:12345678", "install:app_steam", "install:../../a", "steam:",
                       "steam:0", "steam:012", "steam:123;bad", "steam:4294967295", "steam:-123",
                       "steam:１２", "steam:123 -foo", "steam:steam://install/123"):
            self.assertEqual(self.call("api/launch", json.dumps({"id": action}))[0], 400)
        for appid in (123, None, "01", "123?bad", "123\n", "1/2", "4294967296"):
            with patch.dict(launcher.APPS, {"sample": {"steamId": appid}}):
                self.assertEqual(self.call("api/launch", '{"id":"install:sample"}')[0], 400)
        with patch.dict(launcher.APPS, {"sample": {"steamId": "123"}}):
            with patch.object(launcher, "native_command", return_value=None):
                self.assertEqual(self.call("api/launch", '{"id":"install:sample"}')[0], 404)
                self.assertEqual(self.call("api/launch", '{"id":"steam:123"}')[0], 404)
            with patch.object(launcher, "hardware_info", return_value={"arch": "arm64"}):
                self.assertEqual(self.call("api/launch", '{"id":"install:sample"}')[0], 400)
                self.assertEqual(self.call("api/launch", '{"id":"steam:123"}')[0], 400)
        self.spawn.assert_not_called()

    def games(self):
        status, body = self.call("api/apps")
        self.assertEqual(status, 200)
        self.assertNotIn(str(self.roms).encode(), body)
        self.assertNotIn(str(self.card).encode(), body)
        return json.loads(body)["games"]

    def sd(self, action):
        return self.call("api/sd", json.dumps({"action": action}))

    def sd_ready(self):
        deadline = time.monotonic() + 2
        while time.monotonic() < deadline:
            code, data = self.call("api/sd")
            self.assertEqual(code, 200)
            self.assertNotIn(str(self.card).encode(), data)
            result = json.loads(data)["sd"]
            if not result["busy"]:
                return result
            time.sleep(.005)
        self.fail("SD scan did not finish")

    def pick(self, folder, cancel=False):
        with patch.object(launcher, "chooser_command", return_value=["zenity"]), \
                patch.object(subprocess, "Popen") as process:
            process.return_value.returncode = 1 if cancel else 0
            process.return_value.communicate.return_value = (os.fsencode(folder) + b"\n", None)
            self.assertEqual(self.sd("pick")[0], 200)
            return self.sd_ready()

    def check_cover(self, key, data=b"", kind="png"):
        status, response = self.call("api/rom-cover", json.dumps({"id": key}))
        self.assertEqual(status, 200)
        uri = "data:image/" + kind + ";base64," + base64.b64encode(data).decode() if data else ""
        self.assertEqual(json.loads(response), {"ok": True, "image": uri})
        self.spawn.assert_not_called()

    def test_cover_by_id_no_rescan_or_rom_read(self):
        pictures = {"nes": cover_png(), "snes": cover_png(color=b"\x03\x02\x01")}
        for system, ext in (("nes", "nes"), ("snes", "sfc")):
            folder = self.roms / system / "A"
            folder.mkdir(parents=True)
            (folder / ("Jörg (USA)." + ext)).touch()
            (folder / "Jörg (USA).png").write_bytes(pictures[system])
        games = self.games()
        self.assertEqual(len(games), 2)
        self.s.next_launch = time.monotonic() + 60
        with patch.object(launcher, "scan_games", side_effect=AssertionError), \
                patch.object(os, "scandir", side_effect=AssertionError), \
                patch.object(os, "open", wraps=os.open) as opened:
            for game in games:
                self.check_cover(game["id"], pictures[game["system"]])
            self.assertFalse(any(str(c.args[0]).endswith((".sfc", ".nes")) for c in opened.call_args_list))

    def test_cover_filenames_and_formats(self):
        folder = self.roms / "NES"
        folder.mkdir(parents=True)
        (folder / "Spiel.nes").touch()
        key = self.games()[0]["id"]
        for filename, image, kind in (("Spiel.nes.png", cover_png(), "png"),
                                      ("covers/Spiel.JPG", COVER_JPEG, "jpeg"),
                                      ("images/Spiel-image.jpeg", COVER_JPEG, "jpeg"),
                                      ("Named_Boxarts/Spiel.webp", COVER_WEBP, "webp"),
                                      ("Named_Snaps/Spiel.webp", COVER_WEBP_LOSSLESS, "webp")):
            with self.subTest(filename=filename):
                path = folder / filename
                path.parent.mkdir(exist_ok=True)
                path.write_bytes(image)
                self.check_cover(key, image, kind)
                path.unlink()

    def test_cover_only_for_listed_ids_and_same_origin(self):
        folder = self.roms / "nes"
        folder.mkdir(parents=True)
        (folder / "Spiel.nes").touch()
        (folder / "Spiel.png").write_bytes(cover_png())
        key = next(iter(launcher.scan_games()[0]))
        self.check_cover(key)
        self.games()
        for body in ({"id": "../Spiel.png"}, {"id": key, "path": str(folder / "Spiel.png")},
                     {"id": "rom:" + "G" * 32}, {"id": key + "/.."}, {"id": ["rom"]}, {}):
            self.assertEqual(self.call("api/rom-cover", json.dumps(body))[0], 400)
        req = json.dumps({"id": key})
        duplicate = '{"id":"../", "id":"' + key + '"}'
        self.assertEqual(self.call("api/rom-cover", duplicate)[0], 400)
        self.assertEqual(self.call("api/rom-cover", req, {"Origin": "https://evil.example"})[0], 403)
        self.assertEqual(self.call("api/rom-cover", req, raw="/api/rom-cover")[0], 403)
        self.check_cover("rom:" + "0" * 32)
        self.check_cover(key, cover_png())

    def test_cover_ignores_non_images_and_limits_size_and_pixels(self):
        folder = self.roms / "NES"
        folder.mkdir(parents=True)
        (folder / "Spiel.nes").touch()
        key = self.games()[0]["id"]
        for ext, data in (("png", b"<svg></svg>"), ("jpg", cover_png()), ("webp", COVER_WEBP[:-1]),
                          ("png", cover_png()[:-1]), ("png", cover_png(0, 1)), ("png", cover_png(5000, 1)),
                          ("png", cover_png(4096, 4096)), ("webp", COVER_WEBP.replace(b"\x02\0\x01\0", b"\xff\x3f\x01\0")),
                          ("jpeg", COVER_JPEG.replace(b"\xff\xc0\0\x11\x08\0\x01", b"\xff\xc0\0\x11\x08\xff\xff"))):
            with self.subTest(ext=ext, length=len(data)):
                path = folder / ("Spiel." + ext)
                path.write_bytes(data)
                self.check_cover(key)
                path.unlink()
        with (folder / "Spiel.png").open("wb") as file:
            file.truncate(launcher.COVER_LIMIT + 1)
        with patch.object(launcher, "cover_image", side_effect=AssertionError):
            self.check_cover(key)

    def test_cover_no_links_special_files_or_stale_game(self):
        folder = self.roms / "NES"
        folder.mkdir(parents=True)
        rom = folder / "Spiel.nes"
        rom.touch()
        key = self.games()[0]["id"]
        outside = self.roms.parent / "Spiel.png"
        outside.write_bytes(cover_png())
        candidate = folder / outside.name
        candidate.symlink_to(outside)
        self.check_cover(key)
        candidate.unlink()
        os.link(outside, candidate)
        self.check_cover(key)
        candidate.unlink()
        os.mkfifo(candidate)
        self.check_cover(key)
        candidate.unlink()
        (folder / "covers").symlink_to(outside.parent)
        self.check_cover(key)
        candidate.write_bytes(cover_png())
        rom.rename(folder / "old.nes")
        rom.touch()
        self.check_cover(key)
        self.games()
        self.check_cover(key, cover_png())
        folder.rename(folder.with_name("old"))
        folder.symlink_to(folder.with_name("old"))
        self.check_cover(key)

    def test_cover_sd_swapped_and_disconnected(self):
        folder = self.card / "NES"
        folder.mkdir(parents=True)
        (folder / "Spiel.nes").touch()
        (folder / "Spiel.png").write_bytes(cover_png())
        self.assertEqual(self.pick(self.card)["count"], 1)
        key = self.games()[0]["id"]
        self.check_cover(key, cover_png())
        old = self.card.with_name("ejected")
        self.card.rename(old)
        shutil.copytree(old, self.card)
        self.check_cover(key)
        self.assertEqual(self.pick(self.card)["count"], 1)
        self.check_cover(key)
        self.games()
        self.check_cover(key, cover_png())
        self.assertEqual(self.sd("disconnect")[0], 200)
        self.check_cover(key)

    def test_cover_changed_during_read_is_not_returned(self):
        folder = self.roms / "NES"
        art = folder / "covers"
        art.mkdir(parents=True)
        (folder / "Spiel.nes").touch()
        (art / "Spiel.png").write_bytes(cover_png())
        key = self.games()[0]["id"]

        def move_folder(data, kind):
            art.rename(folder / "removed")
            art.symlink_to(folder / "removed")
            return True

        with patch.object(launcher, "cover_image", side_effect=move_folder) as validate:
            self.check_cover(key)
            validate.assert_called_once()

    @patch.object(launcher, "native_command", return_value=["/usr/bin/duckstation"])
    def test_sd_picker_and_safe_eject(self, _):
        for folder in (self.card, self.roms):
            (folder / "PS1").mkdir(parents=True)
            (folder / "PS1/Test.CHD").write_bytes(b"fixture")
        for name in ("ps2/Game.iso", "N64/Classic.v64", "UNKNOWN/Skip.v64"):
            (self.card / name).parent.mkdir()
            (self.card / name).touch()
        state = self.pick(self.card)
        self.assertEqual(state, {"busy": False, "connected": True, "count": 3, "error": ""})
        self.assertEqual(launcher.load_folder(self.config), self.card)
        self.assertEqual(self.config.stat().st_mode & 0o777, 0o600)
        games = self.games()
        self.assertEqual({game["system"] for game in games}, {"psx", "ps2", "n64"})
        self.assertEqual(len({game["id"] for game in games}), 4)
        game = next(g for g in games if g["source"] == "sd" and g["system"] == "psx")
        req = json.dumps({"id": game["id"], "emulator": "duckstation"})
        self.assertEqual(self.call("api/rom", req)[0], 200)
        self.spawn.assert_called_once_with(["/usr/bin/duckstation", "-batch", "--", str(self.card / "PS1/Test.CHD")])
        self.assertEqual(self.sd("disconnect")[0], 200)
        self.assertFalse(self.sd_ready()["connected"])
        self.assertFalse(self.config.exists())
        self.assertEqual((self.card / "PS1/Test.CHD").read_bytes(), b"fixture")
        self.s.next_launch = 0
        self.assertEqual(self.call("api/rom", req)[0], 404)
        self.assertEqual([g["source"] for g in self.games()], ["local"])

    def test_sd_rescan_cancel_and_removal(self):
        data = self.card / "NES"
        data.mkdir(parents=True)
        (data / "test.nes").touch()
        self.assertEqual(self.pick(self.card)["count"], 1)
        self.assertEqual(self.pick("", cancel=True)["count"], 1)
        (data / "second.nes").touch()
        self.assertEqual(len(self.games()), 1)
        self.assertEqual(self.sd("rescan")[0], 200)
        self.assertEqual(self.sd_ready()["count"], 2)
        self.card.rename(self.card.with_name("ejected"))
        self.assertEqual(self.sd("rescan")[0], 200)
        missing = self.sd_ready()
        self.assertTrue(missing["connected"])
        self.assertTrue(missing["error"])
        self.assertEqual(missing["count"], 0)
        self.assertEqual(self.games(), [])

    def test_sd_busy_and_restored_after_restart(self):
        rom = self.card / "Nintendo 64/demo.z64"
        rom.parent.mkdir(parents=True)
        rom.touch()
        unblock = threading.Event()

        def wait_for_picker(timeout):
            self.assertTrue(unblock.wait(2))
            return os.fsencode(self.card) + b"\n", None

        with patch.object(launcher, "chooser_command", return_value=["zenity"]), \
                patch.object(subprocess, "Popen") as process:
            process.return_value.returncode = 0
            process.return_value.communicate.side_effect = wait_for_picker
            try:
                status, response = self.sd("pick")
                self.assertEqual(status, 200)
                self.assertTrue(json.loads(response)["sd"]["busy"])
                self.assertFalse(self.config.exists())
                self.assertEqual(self.sd("pick")[0], 400)
                self.assertEqual(self.games(), [])
            finally:
                unblock.set()
            self.assertEqual(self.sd_ready()["count"], 1)
        self.assertEqual(self.games()[0]["system"], "n64")
        restored = launcher.SDLibrary(self.config)
        self.addCleanup(restored.close)
        deadline = time.monotonic() + 2
        while restored.snapshot()[0]["busy"] and time.monotonic() < deadline:
            time.sleep(.005)
        self.assertEqual(restored.lookup(self.games()[0]["id"]), (self.card, rom.relative_to(self.card)))

    def test_sd_no_direct_paths_or_symbolic_links(self):
        with patch.object(launcher, "executable", return_value=None):
            self.assertEqual(self.sd("pick")[0], 400)
        for invalid in [{"action": "pick", "folder": "/tmp"}, {"action": "/tmp"}, {"action": "rescan"}]:
            self.assertEqual(self.call("api/sd", json.dumps(invalid))[0], 400)
        self.assertEqual(self.call("api/sd", '{"action":"pick"}', {"Origin": "null"})[0], 403)
        (self.card / "PS2").mkdir(parents=True)
        aka = self.card.parent / "shortcut"
        aka.symlink_to(self.card)
        self.assertTrue(self.pick(aka)["error"])
        self.assertFalse(self.config.exists())
        file = self.card / "PS2/game.iso"
        file.touch()
        self.assertEqual(self.pick(self.card)["count"], 1)
        game = self.games()[0]
        file.unlink()
        file.symlink_to(self.config)
        self.assertEqual(self.call("api/rom", json.dumps({"id": game["id"], "emulator": "pcsx2"}))[0], 404)
        self.spawn.assert_not_called()
        self.assertEqual(self.sd("rescan")[0], 200)
        self.assertEqual(self.sd_ready()["count"], 0)

    def test_scan_by_system_not_from_web(self):
        folder = self.roms / "nes/Homebrew"
        folder.mkdir(parents=True)
        real = folder / "Düsenflug.NES"
        real.write_bytes(b"fixture only")
        for name in (".hidden.nes", "malformed\n.nes", "other.gba", "script.js"):
            (folder / name).touch()
        os.mkfifo(folder / "fifo.nes")
        (folder / "via-link.nes").symlink_to(real)
        (folder.parent / "via-dir").symlink_to(folder)
        (self.roms / "unknown").mkdir()
        (self.roms / "unknown/ignored.nes").touch()
        self.assertEqual(1, len(self.games()))
        self.assertEqual(self.games()[0]["name"], "Düsenflug")
        self.assertEqual(self.games()[0]["system"], "nes")
        self.assertRegex(self.games()[0]["id"], r"^rom:[a-f0-9]{32}$")
        self.assertEqual(self.call("../ZOCKO/ROMs/nes/Homebrew/D%C3%BCsenflug.NES")[0], 404)

    def starter_zip(self, files):
        with ZipFile(self.s.web / "starter.zip", "w", compression=ZIP_DEFLATED) as archive:
            for name, data in files.items():
                archive.writestr("ZOCKO/ROMs/" + name, data)

    @patch.object(launcher, "native_command", side_effect=lambda app: ["/usr/bin/" + app])
    def test_starter_launch_and_cache(self, _):
        elf = b"\x7fELF\x01\x01" + bytes(12) + b"\x08\x00" + bytes(32)
        files = {"psx/sternwache.exe": b"PS-X EXE 1", "psx/schaltwerk.exe": b"PS-X EXE 2",
                 "ps2/funkfeuer.elf": elf + b"1", "ps2/blitzlicht.elf": elf + b"2"}
        self.starter_zip(files)
        self.assertEqual(self.call("starter.zip")[0], 404)
        for name, data in files.items():
            with self.subTest(name=name):
                app = "duckstation" if name.startswith("psx/") else "pcsx2"
                req = json.dumps({"id": "pack:" + Path(name).stem, "emulator": app})
                self.s.next_launch = 0
                self.spawn.reset_mock()
                self.assertEqual(self.call("api/rom", req)[0], 200)
                path = Path(self.spawn.call_args.args[0][-1])
                self.assertTrue(path.is_relative_to(self.cache))
                self.assertEqual(path.relative_to(path.parents[1]), Path(name))
                self.assertEqual(path.read_bytes(), data)
                self.assertEqual(path.stat().st_mode & 0o777, 0o600)
                self.assertEqual(path.parent.stat().st_mode & 0o777, 0o700)
                self.spawn.assert_called_once_with(["/usr/bin/" + app, "-batch", "--", str(path)])
                self.assertEqual(self.call("api/rom", req)[0], 429)
        # A new build must not remove the file a running emulator still uses.
        self.starter_zip({name: data + b"new"})
        self.s.next_launch = 0
        self.assertEqual(self.call("api/rom", req)[0], 200)
        updated = Path(self.spawn.call_args.args[0][-1])
        self.assertNotEqual(path, updated)
        self.assertEqual(path.read_bytes(), data)
        self.assertEqual(updated.read_bytes(), data + b"new")
        self.assertFalse(self.roms.exists())
        self.assertFalse(self.card.exists())

    @patch.object(launcher, "native_command", side_effect=lambda app: ["/usr/bin/" + app])
    def test_starter_invalid_requests_and_archives(self, _):
        item = {"id": "pack:sternwache", "emulator": "duckstation"}
        req = json.dumps(item)
        name = "psx/sternwache.exe"
        self.assertEqual(self.call("api/rom", req)[0], 400)
        (self.s.web / "starter.zip").write_bytes(b"bad")
        self.assertEqual(self.call("api/rom", req)[0], 400)
        for files in ({"psx/../../../x.exe": b"PS-X EXE"}, {name: b"MZ"},
                      {name: b"PS-X EXE" + bytes(launcher.CART_LIMIT)}):
            self.starter_zip(files)
            self.assertEqual(self.call("api/rom", req)[0], 400)
        self.starter_zip({name: b"PS-X EXE", "ps2/funkfeuer.elf": b"\x7fELF" + bytes(48)})
        for bad in (dict(item, id="pack:../sternwache"), dict(item, path="/tmp/something"),
                    dict(item, emulator="pcsx2"), dict(item, emulator="steam"),
                    {"id": "pack:funkfeuer", "emulator": "pcsx2"}):
            self.assertEqual(self.call("api/rom", json.dumps(bad))[0], 400)
        self.assertEqual(self.call("api/cart", '{"id":"pack:sternwache"}')[0], 400)
        self.assertEqual(self.call("api/rom", req, {"Origin": "null"})[0], 403)
        self.assertFalse((self.s.web / "x.exe").exists())
        self.spawn.assert_not_called()

    @patch.object(launcher, "native_command", return_value=["/usr/bin/duckstation"])
    def test_starter_rejects_symlink_cache_or_archive(self, _):
        req = '{"id":"pack:sternwache","emulator":"duckstation"}'
        self.starter_zip({"psx/sternwache.exe": b"PS-X EXE"})
        self.cache.parent.mkdir(parents=True)
        self.cache.symlink_to(self.s.web)
        self.assertEqual(self.call("api/rom", req)[0], 404)
        self.cache.unlink()
        archive = self.s.web / "starter.zip"
        outside = archive.rename(self.s.web.parent / "outside.zip")
        archive.symlink_to(outside)
        self.assertEqual(self.call("api/rom", req)[0], 400)
        self.assertFalse(self.cache.exists())
        self.spawn.assert_not_called()

    def test_internal_cart_local_and_sd(self):
        nes = self.roms / "NES/Test.NES"
        gb = self.card / "gb/Spiel.gb"
        nes.parent.mkdir(parents=True)
        gb.parent.mkdir(parents=True)
        nes.write_bytes(b"NES\x1a\x01" + bytes(11 + 16384))
        demo = bytearray(32768)
        demo[0x14d] = (-25) & 255
        gb.write_bytes(demo)
        self.assertEqual(self.pick(self.card)["count"], 1)
        games = self.games()
        self.assertEqual(len(games), 2)
        for game in games:
            self.assertTrue(game["internal"])
            req = json.dumps({"id": game["id"]})
            status, body = self.call("api/cart", req)
            self.assertEqual(status, 200)
            expected = nes if game["system"] == "nes" else gb
            self.assertEqual(base64.b64decode(json.loads(body)["data"], validate=True), expected.read_bytes())
            self.assertEqual(self.call("api/cart", req, {"Origin": "https://example.org"})[0], 403)
            self.assertEqual(self.call("api/cart", req, raw="/api/cart")[0], 403)
        self.assertEqual(self.call("api/cart")[0], 404)
        self.spawn.assert_not_called()

    def test_internal_cart_rejects_bad_headers_types_and_files(self):
        valid = b"NES\x1a\x01" + bytes(11 + 16384)
        for path, data in [("nes/wrong.nes", b"not a game"), ("NES/wrong.unif", valid),
                           ("gb/wrong.gb", bytes(32768)), ("ps2/wrong.iso", valid),
                           ("nes/short.nes", valid[:140]), ("nes/oversized.nes", valid)]:
            game = self.card / path
            game.parent.mkdir(exist_ok=True, parents=True)
            game.write_bytes(data)
        with game.open("r+b") as output:
            output.truncate(launcher.CART_LIMIT + 1)
        self.assertEqual(self.pick(self.card)["count"], 6)
        for entry in self.games():
            status, body = self.call("api/cart", json.dumps({"id": entry["id"]}))
            self.assertEqual(status, 400)
            self.assertNotIn("data", json.loads(body))
        for params in [{"path": str(game)}, {"id": "../game.nes"}, {"id": "rom:../game.nes"},
                       {"id": entry["id"], "path": str(game)}, {"id": entry["id"], "emulator": "retroarch"}]:
            self.assertEqual(self.call("api/cart", json.dumps(params))[0], 400)
        game.unlink()
        os.mkfifo(game)
        req = json.dumps({"id": next(g["id"] for g in self.games() if g["name"] == "oversized")})
        self.assertEqual(self.call("api/cart", req)[0], 400)
        game.unlink()
        other = self.card.parent / "outside.nes"
        other.write_bytes(valid)
        game.symlink_to(other)
        self.assertEqual(self.call("api/cart", req)[0], 400)
        self.spawn.assert_not_called()

    @patch.object(launcher, "GAME_LIMIT", 1)
    def test_scan_bounded(self):
        directory = self.roms / "nes"
        directory.mkdir(parents=True)
        for name in ["one.nes", "two.nes"]:
            (directory / name).touch()
        response = json.loads(self.call("api/apps")[1])
        self.assertEqual(1, len(response["games"]))
        self.assertTrue(response["gamesTruncated"])

    def test_all_catalog_systems_map_to_installed_fixture_cores(self):
        cores = self.roms.parent.parent / "cores"
        cores.mkdir()
        for system, profile in launcher.SYSTEMS.items():
            directory = self.roms / system
            directory.mkdir(parents=True)
            (directory / ("sample." + profile["ext"][0])).touch()
            self.assertTrue(set(profile["emulators"]).issubset(launcher.APPS))
            if profile.get("internalOnly"):
                self.assertEqual(profile["emulators"], [])
                self.assertTrue(launcher.internal_cart(Path(system) / ("sample." + profile["ext"][0])))
            else:
                self.assertTrue(set(profile["emulators"]) & launcher.ROM_APPS)
            if "retroarch" in profile["emulators"]:
                (cores / (profile["cores"][0] + "_libretro.so")).touch()
        found, truncated = launcher.scan_games()
        self.assertFalse(truncated)
        self.assertEqual(len(found), len(launcher.SYSTEMS))
        with patch.object(launcher, "native_command", side_effect=lambda app: ["/bin/" + app]), \
                patch.object(launcher, "core_paths", return_value=[cores]):
            for entry in found.values():
                profile = launcher.SYSTEMS[entry.parts[0]]
                for app in set(profile["emulators"]) & launcher.ROM_APPS:
                    with self.subTest(system=profile["id"], emulator=app):
                        cmd = launcher.rom_command(entry, app)
                        self.assertEqual(cmd[0], "/bin/" + app)
                        if app == "retroarch":
                            core = str(cores / (profile["cores"][0] + "_libretro.so"))
                            self.assertEqual(cmd[1:], ["-L", core, str(self.roms / entry)])

    @patch.object(launcher, "executable", return_value="/usr/bin/xdg-open")
    def test_create_and_open_system_folder(self, _):
        for folder in ("../", "nes/../gb", "invalid", "nes;id", "/etc", [], None):
            self.assertEqual(self.call("api/folder", json.dumps({"system": folder}))[0], 400)
        self.assertFalse(self.roms.exists())
        self.assertEqual(self.call("api/folder", '{"system":"nes"}')[0], 200)
        self.assertTrue((self.roms / "nes").is_dir())
        self.spawn.assert_called_once_with(["/usr/bin/xdg-open", str(self.roms / "nes")])

    @patch.object(launcher, "executable", return_value="/usr/bin/xdg-open")
    def test_symlink_at_any_level_blocks_folder_and_scan(self, _):
        elsewhere = self.roms.parent.parent / "elsewhere"
        elsewhere.mkdir()
        (elsewhere / "outside.nes").touch()
        for slot in (self.roms.parent, self.roms, self.roms / "nes"):
            slot.symlink_to(elsewhere)
            self.assertEqual(self.call("api/folder", '{"system":"nes"}')[0], 400)
            self.assertEqual(self.games(), [])
            slot.unlink()
            slot.mkdir()
        self.spawn.assert_not_called()
        self.assertEqual(list(elsewhere.iterdir()), [elsewhere / "outside.nes"])

    @patch.object(launcher, "native_command", return_value=["/usr/bin/retroarch"])
    def test_retroarch_core_and_opaque_launch(self, _):
        test = self.roms / "nes" / "Test & -x; one.nes"
        test.parent.mkdir(parents=True)
        test.touch()
        key = self.games()[0]["id"]
        for bad in [{"id": str(test), "emulator": "retroarch"},
                    {"id": key, "emulator": "pcsx2"}, {"id": key, "emulator": "steam"},
                    {"id": key, "emulator": "retroarch", "core": "foo.so"},
                    {"id": key, "emulator": []}, {"id": key, "emulator": "retroarch;uname"}]:
            self.assertEqual(self.call("api/rom", json.dumps(bad))[0], 400)
        req = json.dumps({"id": key, "emulator": "retroarch"})
        with patch.object(launcher, "core_paths", return_value=[test.parent.parent.parent]):
            status, body = self.call("api/rom", req)
            self.assertEqual(status, 400)
            self.assertIn(launcher.SYSTEMS["nes"]["name"], json.loads(body)["error"])
            self.spawn.assert_not_called()
            core = test.parent.parent.parent / (launcher.SYSTEMS["nes"]["cores"][0] + "_libretro.so")
            core.touch()
            self.assertEqual(self.call("api/rom", req)[0], 200)
            self.spawn.assert_called_once_with(["/usr/bin/retroarch", "-L", str(core), str(test)])
            self.assertEqual(self.call("api/rom", req)[0], 429)
            self.s.next_launch = 0
            test.unlink()
            test.symlink_to(core)
            self.assertEqual(self.call("api/rom", req)[0], 404)
            self.spawn.assert_called_once()

    @patch.object(launcher, "native_command", return_value=["/usr/bin/flatpak", "run", "org.test.Emulator"])
    def test_flatpak_rom(self, _):
        game = self.roms / "gba/Game & Other/test.gba"
        game.parent.mkdir(parents=True)
        game.touch()
        req = json.dumps({"id": self.games()[0]["id"], "emulator": "mgba"})
        self.assertEqual(self.call("api/rom", req)[0], 200)
        self.spawn.assert_called_once_with(["/usr/bin/flatpak", "run", "--filesystem=" + str(game.parent) + ":ro",
                                            "org.test.Emulator", str(game)])

    @patch.object(launcher, "executable", return_value="/usr/bin/xdg-open")
    def test_setup_only_opens_catalog_urls(self, _):
        for value in ("setup:https://example.org", "setup:../../", "setup:moonlight;id"):
            self.assertEqual(self.call("api/launch", json.dumps({"id": value}))[0], 400)
        url = launcher.SETUPS["setup:retroarch"]
        self.assertTrue(url.startswith("https://"))
        self.assertEqual(self.call("api/launch", '{"id":"setup:retroarch"}')[0], 200)
        self.spawn.assert_called_once_with(["/usr/bin/xdg-open", url])

    @patch.object(launcher, "native_command", side_effect=lambda app: ["/usr/games/" + app])
    def test_direct_emulator_arguments(self, _):
        examples = {"dolphin": ["-b", "-e"], "duckstation": ["-batch", "--"],
                    "pcsx2": ["-batch", "--"], "ppsspp": [], "flycast": [], "mgba": [], "melonds": []}
        entry = Path("test/Game 1;2.iso")
        with patch.dict(launcher.SYSTEMS, {"test": {"emulators": list(examples)}}):
            for emulator, flags in examples.items():
                with self.subTest(emulator=emulator):
                    self.assertEqual(launcher.rom_command(entry, emulator),
                                     ["/usr/games/" + emulator, *flags, str(self.roms / entry)])

    @patch.object(launcher, "native_command", side_effect=lambda app: ["/usr/games/" + app])
    def test_directory_launchers(self, _):
        systems = {"arcade": {"emulators": ["mame"]}, "adventures": {"emulators": ["scummvm"]}}
        with patch.dict(launcher.SYSTEMS, systems):
            self.assertEqual(launcher.rom_command(Path("arcade/set01.zip"), "mame"),
                             ["/usr/games/mame", "-rompath", str(self.roms / "arcade"), "set01"])
            for name in ("-foo.zip", "foo;bar.zip", "foo.txt", "foo;bar/x.zip"):
                with self.assertRaises(ValueError):
                    launcher.rom_command(Path("arcade") / name, "mame")
            self.assertEqual(launcher.rom_command(Path("adventures/one/title.scummvm"), "scummvm"),
                             ["/usr/games/scummvm", "-p", str(self.roms / "adventures/one"), "--auto-detect"])


class InstallerTests(unittest.TestCase):
    def test_install_upgrade_and_remove(self):
        with tempfile.TemporaryDirectory(prefix="zocko demo ") as tmp:
            root = Path(tmp)
            (root / "web").mkdir()
            (root / "web/index.html").write_text("demo")
            with ZipFile(root / "web/starter.zip", "w") as archive:
                archive.writestr("ZOCKO/ROMs/psx/sternwache.exe", b"PS-X EXE")
            (root / "linux").mkdir()
            for script in ("launcher.py", "install.py", "catalog.json", "winegames.py", "heroicgames.py", "pcsetup.py"):
                shutil.copyfile(Path(__file__).with_name(script), root / "linux" / script)
            env = dict(os.environ, HOME=tmp, XDG_CONFIG_HOME=tmp + "/.config")
            desktop = root / ".config/autostart/zocko.desktop"
            installed = root / ".local/share/zocko"
            profile = root / ".local/share/zocko-profile"
            profile.mkdir(parents=True)
            cli = [sys.executable, str(root / "linux/install.py")]
            for flag in ["--autostart", "--no-autostart", "--uninstall"]:
                subprocess.run(cli + [flag], env=env, check=True, stdout=subprocess.PIPE)
                self.assertEqual(desktop.exists(), flag == "--autostart")
                self.assertEqual((installed / "web/index.html").exists(), flag != "--uninstall")
                self.assertEqual((installed / "web/starter.zip").exists(), flag != "--uninstall")
                self.assertEqual((installed / "linux/catalog.json").exists(), flag != "--uninstall")
                if flag != "--uninstall":
                    subprocess.run([sys.executable, installed / "linux/launcher.py", "--help"],
                                   env=env, check=True, stdout=subprocess.PIPE)
                self.assertTrue(profile.exists())


if __name__ == "__main__":
    unittest.main()
