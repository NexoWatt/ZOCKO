"""Offline PortMaster index and content safety checks. No external downloads."""
import hashlib
import io
import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch
import zipfile

import native_games
import ports
import zocko_os


def record(title, arch=None, complete=True, size=1, genres=None):
    return {"attr": {"title": title, "arch": arch or ["aarch64"], "rtr": complete,
                     "genres": genres or ["arcade"], "desc": "SKIP" * 800, "inst": "private text"},
            "source": {"url": "https://invalid.invalid/untrusted.zip", "size": size}}


class PortsTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        for name, value in (("CACHE", self.home / "cache/list.json"), ("BUNDLE", self.home / "portmaster.json"),
                            ("_catalogue", None), ("_loading", False), ("_message", "")):
            self.enterContext(patch.object(ports, name, value))
        self.enterContext(patch.object(ports.os, "getuid", return_value=1000))
        self.uid = self.enterContext(patch.object(ports.os, "geteuid", return_value=1000))
        self.available = dict(ok=True, arch="aarch64", free=5000, games=[
            dict(id=key, name=g.name, source="PortMaster" if g.digest else "Alpine Linux",
                 installed=key == "mrrescue", reason="", available=True)
            for key, g in native_games.GAMES.items()])
        self.enterContext(patch.object(native_games, "request", return_value=self.available))
        self.download = self.enterContext(patch.object(ports.urllib.request, "urlopen"))
        self.records = {"mrrescue.zip": record("Mr. Rescue"), "banana.duck.zip": record("Banana Duck"),
                        "minetest.zip": record("Luanti / Minetest"), "SuperTuxKart.zip": record("SuperTuxKart"),
                        "unknown.zip": record("Unbekannt", ["x86_64"], False),
                        "one.zip": record("LÖWE am See", genres=["simulation"])}
        self.raw = json.dumps({"ports": self.records}).encode()
        self.enterContext(patch.object(ports, "SIZE", len(self.raw)))
        self.enterContext(patch.object(ports, "SHA256", hashlib.sha256(self.raw).hexdigest()))
        self.download.return_value = io.BytesIO(self.raw)

    def call(self, cmd="list", **kwargs):
        return zocko_os.request(dict(action="ports-" + cmd, **kwargs))

    def fetch(self):
        self.call("fetch")
        for _ in range(250):
            response = self.call()
            if not response["loading"]:
                return response
            time.sleep(.01)
        self.fail("catalogue worker did not terminate")

    def test_strict_bridge(self):
        for data in ({"action": "ports-install"}, {"action": "ports-list", "url": "override"},
                     {"action": "ports-fetch", "page": True}, {"action": "ports-list", "page": -1},
                     {"action": "ports-list", "mode": ["arch"]}, {"action": "ports-list", "query": "q" * 65},
                     {"action": "ports-list", "query": "line\nfeed"}, {"action": "ports-list", "query": None}):
            self.assertFalse(ports.request(data)["ok"])
        self.uid.return_value = 0
        self.assertFalse(self.call("fetch")["ok"])
        self.download.assert_not_called()

    def test_offline_fallback_and_pinned_fetch(self):
        initial = self.call()
        self.assertFalse(initial["complete"])
        self.assertEqual(initial["total"], sum(bool(g.digest) for g in native_games.GAMES.values()))
        self.download.assert_not_called()
        result = self.fetch()
        self.assertTrue(result["complete"])
        self.assertEqual(result["total"], 6)
        self.assertEqual(result["supported"], 4)
        self.assertEqual(ports.CACHE.read_bytes(), self.raw)
        self.download.assert_called_once_with(ports.URL, timeout=20)
        ports._catalogue = None
        self.assertEqual(self.call()["entries"], result["entries"])
        self.assertEqual(self.download.call_count, 1)
        self.assertNotIn("private", str(result))
        self.assertNotIn("https:", str(result))

    def test_filters_architecture_and_revalidated_mapping(self):
        ports._catalogue = ports._facts(self.raw)
        self.assertEqual(self.call(mode="installed")["entries"][0]["game"], "mrrescue")
        self.assertEqual(self.call(mode="supported")["count"], 4)
        self.assertEqual(self.call(mode="complete")["count"], 5)
        unavailable, = self.call(mode="data")["entries"]
        self.assertFalse(unavailable["game"])
        self.assertIn("Spieldaten", unavailable["reason"])
        self.assertIn("aarch64", unavailable["reason"])
        self.assertEqual(self.call(query="lowe sim")["count"], 1)
        self.assertEqual(self.call(query="Banana")["entries"][0]["game"], "bananaduck")
        self.assertEqual(self.call(query="SuperTuxKart")["entries"][0]["game"], "supertuxkart")
        self.assertIn("Mineclonia", self.call(query="minetest")["entries"][0]["reason"])
        self.available["arch"] = "x86_64"
        self.assertEqual(self.call(mode="arch")["count"], 1)
        self.assertEqual(self.call(query="rescue")["entries"][0]["status"], "Installiert")

    def test_full_catalogue_pagination_and_unknown_metadata(self):
        rows = {f"game{i}.zip": record(f"Name {i}") for i in range(1552)}
        rows["unknown.zip"] = {}
        raw = json.dumps({"ports": rows}).encode()
        with patch.object(ports, "SIZE", len(raw)), patch.object(ports, "SHA256", hashlib.sha256(raw).hexdigest()):
            ports._catalogue = ports._facts(raw)
        first = self.call()
        self.assertEqual(first["total"], 1553)
        self.assertEqual(first["pages"], 195)
        self.assertEqual(len(first["entries"]), ports.PAGE)
        last = self.call(page=999)
        self.assertEqual(last["page"], 194)
        self.assertEqual(last["entries"][0]["name"], "unknown")
        self.assertEqual(self.call(query="no match")["entries"], [])

    def test_bad_cache_digest_download_and_failed_retry(self):
        self.fetch()
        previous = ports.CACHE.read_bytes()
        for data in (self.raw[:-1], self.raw + b"x", b"!" + self.raw[1:]):
            self.download.return_value = io.BytesIO(data)
            result = self.fetch()
            self.assertTrue(result["message"])
            self.assertTrue(result["complete"])
            self.assertEqual(ports.CACHE.read_bytes(), previous)
        ports._catalogue = None
        ports.CACHE.write_bytes(b"corrupt")
        self.assertFalse(self.call()["complete"])
        ports.CACHE.unlink()
        (self.home / "decoy").write_bytes(self.raw)
        ports.CACHE.symlink_to(self.home / "decoy")
        self.assertFalse(self.call()["complete"])

    def test_bundled_facts_only_and_offline(self):
        ports.bundle(self.home)
        text = ports.BUNDLE.read_text()
        self.assertIn("MIT License", text)
        self.assertNotIn("private text", text)
        self.assertNotIn("untrusted.zip", text)
        self.assertNotIn("SKIP", text)
        self.download.reset_mock()
        self.assertEqual(self.call()["total"], len(self.records))
        self.download.assert_not_called()

    def test_love_directory_rejects_unsafe_members(self):
        for member in ("../escape", "/absolute", "sub/../../escape", "launch.sh", "native.so"):
            with self.subTest(member=member):
                stream = io.BytesIO()
                with zipfile.ZipFile(stream, "w") as archive:
                    archive.writestr("game/main.lua", b"")
                    archive.writestr("game/" + member, b"")
                with zipfile.ZipFile(stream) as archive, self.assertRaises(native_games.Failure):
                    native_games._pack_love(archive, "game/", io.BytesIO())
        self.assertEqual(list(self.home.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
