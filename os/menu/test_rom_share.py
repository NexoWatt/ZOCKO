"""Integration tests with a loopback-only browser endpoint and disposable ROM partition."""
import fcntl
import http.client
import ipaddress
import json
import os
from pathlib import Path
import socket
import struct
import tempfile
import time
import unittest
from unittest.mock import patch
from urllib.parse import quote

import downloads
import rom_share as share
import zocko_os

CATALOG = Path(__file__).resolve().parents[2] / "linux/catalog.json"
NES = b"NES\x1a\x01" + bytes(11 + 16384)
START = dict(action="share-start", confirm="yes")
STOP = dict(action="share-stop")


class ConsoleDiscs(unittest.TestCase):
    def test_xbox_disc_header(self):
        image = bytes(65536) + b"MICROSOFT*XBOX*MEDIA" + bytes(65536-20)
        for key in ("xbox", "xbox360"):
            self.assertTrue(share._header(image,key,"iso",5*1024**3))
            self.assertFalse(share._header(image,key,"iso",5*1024**3+1))
            self.assertFalse(share._header(bytes(len(image)),key,"iso",5*1024**3))
        self.assertFalse(share._header(image,"ps2","iso",5*1024**3))


class Transfer(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.library = self.home / "ZOCKO/ROMs"
        marker = self.home / "zocko-id"
        marker.write_text("test")
        self.enterContext(patch.object(zocko_os, "OS_ID", marker))
        self.enterContext(patch.object(os, "getuid", return_value=1000))
        self.enterContext(patch.object(os, "geteuid", return_value=1000))
        self.enterContext(patch.multiple(share, CATALOG=CATALOG, LIBRARY=self.library, _current=None))
        # Use a fixed reserve on test environments with small ephemeral disks.
        self.enterContext(patch.object(downloads, "space", return_value=(8 << 30, 12 << 30)))
        self.addCleanup(share.close)

    def serve(self):
        with patch.object(share, "_network", return_value=ipaddress.IPv4Interface("127.0.0.1/8")):
            state = share.request(START)
        self.assertTrue(state["active"], state)
        self.assertRegex(state["code"], "^[0-9]{8}$")
        self.server = share._current
        self.ip, self.port = self.server.server_address
        self.headers = {"Origin": state["url"], "X-Zocko": "1"}
        self.code = state["code"]

    def http(self, route, data=b"", headers=None, method="POST"):
        conn = http.client.HTTPConnection(self.ip, self.port, timeout=3)
        try:
            conn.request(method, route, body=data, headers=headers or {})
            response = conn.getresponse()
            body = response.read()
            self.last_headers = dict(response.getheaders())
            return response.status, body if response.status == 200 and method == 'GET' else json.loads(body)
        finally:
            conn.close()

    def pair(self):
        self.serve()
        code, result = self.http("/pair", self.code, self.headers)
        self.assertEqual(code, 200)
        self.assertIn("nes", result["systems"])
        self.assertNotIn("exe", result["systems"]["psx"]["ext"])
        self.token = result["token"]
        self.upload_headers = {**self.headers, "Content-Type": "application/octet-stream",
                               "Authorization": "Bearer " + self.token, "X-System": "nes", "X-Name": "Test.nes"}

    def upload(self, name="Test.nes", game=NES, system="nes", **overrides):
        return self.http("/upload", game, {**self.upload_headers, "X-Name": quote(name), "X-System": system, **overrides})

    def test_explicit_opt_in(self):
        self.assertFalse(share.request({"action": "share-status"})["active"])
        for request in (None, {}, {"action": "share-start"}, {**START, "port": "8080"},
                        {"action": "share-stop", "who": "other"}):
            self.assertFalse(share.request(request)["ok"])
        with patch.object(os, "geteuid", return_value=0):
            self.assertFalse(share.request(START)["ok"])
        self.assertIsNone(share._current)

    def test_only_private_connected_lan(self):
        for other in ("203.0.113.1/24", "169.254.1.1/16", "127.0.0.1/8", "192.168.1.4/0", "10.1.1.1/32"):
            with patch.object(zocko_os, "nm", side_effect=["wifi:connected:wlan0", "IP4.ADDRESS[1]:" + other]):
                self.assertRaises(share.Refused, share._network)
        with patch.object(zocko_os, "nm", side_effect=["vpn:connected:ppp0\nethernet:connected:eth0",
                                                       "IP4.ADDRESS[1]:192.168.1.4/24"]):
            self.assertEqual(str(share._network()), "192.168.1.4/24")
        self.serve()
        self.assertFalse(self.server.verify_request(None, ("192.168.2.1", 4190)))

    def test_page_and_no_remote_management(self):
        self.serve()
        status, page = self.http("/", method="GET")
        self.assertEqual(status, 200)
        self.assertIn("unverschlüsselt", page.decode())
        self.assertNotIn(self.code.encode(), page)
        self.assertIn("frame-ancestors 'none'", self.last_headers["Content-Security-Policy"])
        self.assertEqual(self.last_headers["Cache-Control"], "no-store")
        self.assertNotIn("Access-Control-Allow-Origin", self.last_headers)
        for route in ("/upload", "/pair", "/ROMs/", "/../", "/api/os", "/?code=12345678"):
            self.assertEqual(self.http(route, method="GET")[0], 404)
        for verb in ("PUT", "DELETE", "PROPFIND", "OPTIONS"):
            self.assertEqual(self.http("/upload", headers=self.headers, method=verb)[0], 501)

    def test_rebinding_and_cross_origin_blocked(self):
        self.serve()
        for bad in ({"Host": "example.org"}, {"Origin": "https://evil.invalid"}, {"Origin": "null"},
                    {"X-Zocko": ""}, {"Content-Encoding": "gzip"}, {"Transfer-Encoding": "chunked"}):
            self.assertEqual(self.http("/pair", self.code, {**self.headers, **bad})[0], 403)
        self.assertEqual(self.server.failures, 0)
        self.assertFalse(self.server.peer)
        self.assertEqual(self.http("/upload", NES, self.headers)[0], 403)

    def test_one_time_code_and_token_bound_to_sender(self):
        self.pair()
        state = share.request({"action": "share-status"})
        self.assertTrue(state["paired"])
        self.assertEqual(state["code"], "")
        self.assertNotIn(self.token, repr(state))
        self.assertEqual(self.http("/pair", self.code, self.headers)[0], 400)
        self.assertEqual(self.upload(Authorization="Bearer invalid")[0], 403)
        self.assertFalse(self.server.authorized("127.0.0.2", "Bearer " + self.token))
        self.assertFalse(self.server.verify_request(None, ("127.0.0.2", 4210)))
        self.assertTrue(self.http("/finish", b"", self.upload_headers)[1]["ok"])
        self.assertTrue(self.server.stopped.wait(1))

    def test_wrong_code_closes_receiver(self):
        self.serve()
        code = "00000001" if self.code == "00000000" else "00000000"
        for _ in range(4):
            self.assertEqual(self.http("/pair", code, self.headers)[0], 400)
        self.assertRaises(share.Refused, self.server.pair, self.ip, code.encode())
        self.assertTrue(self.server.stopped.is_set())
        self.assertEqual(self.server.code, "")

    def test_original_data_no_overwrite_no_enumeration(self):
        self.pair()
        name = "Eigene Kopie #1 – ÄÖ.nes"
        self.assertEqual(self.upload(name)[0], 201)
        file = self.library / "nes" / name
        self.assertEqual(file.read_bytes(), NES)
        self.assertEqual(file.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.upload(name, NES[:-1] + b"X")[0], 409)
        self.assertEqual(file.read_bytes(), NES)
        self.assertEqual(self.http("/nes/" + quote(name), method="GET")[0], 404)
        self.assertEqual(share.request(STOP)["count"], 1)
        self.assertFalse(self.server.worker.is_alive())
        self.assertEqual(file.read_bytes(), NES)

    def test_invalid_filenames_archives_and_headers(self):
        self.pair()
        for bad in ("", ".hidden.nes", "../game.nes", "/var/tmp/a.nes", "C:\\bad.nes", "a\x00.nes", "a.exe.nes",
                    "a.elf", "a.pbp", "a.exe", "game.zip", "a.cue", "a.m3u", "a<script>.nes"):
            with self.subTest(bad=bad):
                self.assertEqual(self.upload(bad)[0], 400)
        for bad in (b"MZ", b"NES\x1a", b"PK\x03\x04", b"#!", b"\x7fELF", b"<html>"):
            self.assertEqual(self.upload(game=bad)[0], 400)
        for system in ("psx", "base", "../", "bad"):
            self.assertEqual(self.upload(system=system)[0], 400)
        self.assertFalse(any(f for f in self.library.rglob("*") if f.is_file()))

    def test_disc_images_and_size_above_fat_limit(self):
        self.pair()
        image = bytearray(64 * 1024)
        image[28:32] = b"\xc2\x33\x9f\x3d"
        self.assertEqual(self.upload("Test.iso", image, "gc")[0], 201)
        self.assertEqual(self.upload("Test.iso", image, "wii")[0], 400)
        image[32768:32775] = b"\x01CD001\x01"
        image[32776:32787] = b"PLAYSTATION"
        self.assertTrue(share._header(bytes(image), "ps2", "iso", 5 * 1024**3))
        self.assertEqual(self.upload("Test.iso", image, "ps2")[0], 201)
        self.assertEqual(self.upload("Wrong.iso", image, "psp")[0], 400)

    def test_xbox_generation_before_publication(self):
        catalog = json.loads(CATALOG.read_text())
        catalog["systems"].extend(dict(id=key,name=key,ext=["iso"]) for key in ("xbox","xbox360"))
        local = self.home / "catalog.json"
        local.write_text(json.dumps(catalog))
        with patch.object(share,"CATALOG",local):
            self.pair()
            for offset, key, ext in [(0,"xbox",b"xbe"),(0x20600,"xbox360",b"xex")]:
                image = bytearray(((offset + 2047) // 2048 + 35) * 2048)
                struct.pack_into("<20sII",image,offset+65536,b"MICROSOFT*XBOX*MEDIA",33,2048)
                struct.pack_into("<HHIIBB11s",image,offset+33*2048,0,0,34,400,0,11,b"default."+ext)
                other = "xbox360" if key=="xbox" else "xbox"
                self.assertEqual(self.upload("bad.iso",image,other)[0],400)
                self.assertFalse((self.library / other / "bad.iso").exists())
                self.assertEqual(self.upload("good.iso",image,key)[0],201)
                self.assertEqual((self.library / key / "good.iso").read_bytes(),image)

    def test_symlinks_and_storage(self):
        self.pair()
        external = self.home / "other"
        external.mkdir()
        self.library.mkdir(parents=True)
        folder = self.library / "nes"
        folder.symlink_to(external)
        self.assertEqual(self.upload()[0], 400)
        self.assertEqual(list(external.iterdir()), [])
        folder.unlink()
        folder.mkdir()
        (folder / "Test.nes").symlink_to(external / "new.nes")
        self.assertEqual(self.upload()[0], 409)
        self.assertFalse((external / "new.nes").exists())
        with patch.object(downloads, "space", return_value=(share.RESERVE + len(NES) - 1, 0)):
            self.assertEqual(self.upload("low.nes")[0], 400)
        with patch.object(share, "MAX_FILE", len(NES)-1):
            self.assertEqual(self.upload("large.nes")[0], 400)
        self.assertEqual(self.server.saved, 0)

    def test_exclusive_lock_during_write_and_cancel(self):
        self.pair()
        with zocko_os.OS_ID.open("rb") as held:
            fcntl.flock(held, fcntl.LOCK_SH)
            self.assertEqual(self.upload()[0], 400)
        with socket.create_connection((self.ip, self.port), timeout=1) as sock:
            fields = {"Host": self.server.host, "Content-Length": str(1024**2), **self.upload_headers}
            raw = "POST /upload HTTP/1.1\r\n" + "".join(f"{k}: {v}\r\n" for k,v in fields.items()) + "\r\n"
            sock.sendall(raw.encode() + NES + bytes(128 * 1024))
            for _ in range(100):
                if self.server.snapshot()["received"]:
                    break
                time.sleep(.01)
            self.assertTrue(self.server.snapshot()["busy"])
            with zocko_os.OS_ID.open("rb") as marker:
                self.assertRaises(BlockingIOError, fcntl.flock, marker, fcntl.LOCK_SH | fcntl.LOCK_NB)
            self.assertEqual(self.upload("parallel.nes")[0], 400)
            state = share.request(STOP)
            self.assertFalse(state["active"])
        self.assertEqual(list(self.library.rglob("*.nes")), [])
        self.assertFalse(self.server.token)
        self.assertFalse(self.server.worker.is_alive())

    @unittest.skipUnless(os.getenv("ZOCKO_CHROMIUM"), "Optionaler Chromium-Test")
    def test_browser_to_library(self):
        from playwright.sync_api import sync_playwright, expect
        self.serve()
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=os.environ["ZOCKO_CHROMIUM"])
            page = browser.new_page(viewport=dict(width=390, height=844))
            page.set_default_timeout(4000)
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(self.server.origin)
            page.locator("#code").fill(self.code)
            page.locator("#connect").click()
            expect(page.locator("#send")).to_be_visible()
            files = [dict(name=name, mimeType="application/octet-stream", buffer=NES)
                     for name in ("Demo 1.nes", "Fußball.nes")]
            page.locator("#files").set_input_files(files)
            page.locator("#upload").click()
            expect(page.locator("#state")).to_contain_text("2 von 2")
            self.assertTrue(page.evaluate("document.body.scrollWidth <= window.innerWidth"))
            page.locator("#finish").click()
            expect(page.locator("#state")).to_contain_text("Empfang beendet")
            self.assertFalse(errors)
            browser.close()
        for item in files:
            self.assertEqual((self.library / "nes" / item["name"]).read_bytes(), NES)

    def test_expiry_without_status_polling(self):
        with patch.object(share, "PAIR_TIME", .05):
            self.serve()
            self.assertTrue(self.server.stopped.wait(2))
            self.server.worker.join(1)
            self.assertFalse(self.server.worker.is_alive())
            self.assertEqual(self.server.code, "")


if __name__ == "__main__":
    unittest.main()
