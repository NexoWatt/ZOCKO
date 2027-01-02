"""Offline tests for private on-device stream history and public snapshots."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import stream_library as library


NOW = 1_798_500_000_000


def title(provider, n):
    url = (f"https://luna.amazon.de/game/race-{n}" if provider == "luna" else
           f"https://play.xbox.com/de-de/products/9ABCDEF12345/race-{n}")
    return library.bridge.title(provider, url)


class LibraryTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        self.store = root / "private" / "stream-recent.json"
        self.enterContext(patch.object(library, "STORE", self.store))
        self.clock = self.enterContext(patch.object(library.time, "time", return_value=NOW / 1000))
        self.bridge_request = self.enterContext(patch.object(library.bridge, "request", return_value={"ok": True}))
        self.live, self.stats = [], {}

        def inventory(stats):
            stats.update(self.stats)
            return self.live

        self.inventory = self.enterContext(patch.object(library.bridge, "inventory", side_effect=inventory))

    def snapshot(self):
        data = library.request({"action": "stream-library"})
        self.assertTrue(data["ok"])
        self.assertNotIn('"url"', json.dumps(data))
        self.assertNotIn("https://", json.dumps(data))
        return data

    def test_preview_video_and_sign_in_hint_are_session_only(self):
        preview = title("luna", 1)
        self.live = [preview]
        self.stats = {"lunaHint": True, "luna": [60, 2]}
        result = self.snapshot()
        self.assertEqual(result["games"][0]["id"], preview["id"])
        self.assertTrue(result["lunaHint"])
        self.assertEqual(result["video"], {"luna": [60, 2]})
        self.assertEqual(result["played"], [])
        self.assertEqual(result["fresh"], [])
        self.assertFalse(self.store.exists())

    def test_only_exact_product_ids_are_derived_for_artwork(self):
        examples = [
            ("xbox", "https://play.xbox.com/de-de/products/9ABCDEF12345/game", "9ABCDEF12345"),
            ("xbox", "https://www.xbox.com/en-us/play/games/game/9abcdef12345", "9ABCDEF12345"),
            ("luna", "https://luna.amazon.de/game/test/B0ABCD1234", "B0ABCD1234"),
            ("luna", "https://luna.amazon.com/game/B0ABCD1234", None),
        ]
        self.live = [dict(library.bridge.title(p, url), image="https://invalid/", productId="spoof")
                     for p, url, _ in examples]
        self.live[0]["played"] = NOW
        self.stats = {"fresh": [self.live[2]]}
        data = self.snapshot()
        self.assertEqual([g.get("productId") for g in data["games"]], [i for _, _, i in examples])
        self.assertEqual(data["played"][0]["productId"], examples[0][2])
        self.assertEqual(data["fresh"][0]["productId"], examples[2][2])
        self.assertNotIn("productId", self.store.read_text())
        self.assertNotIn("image", json.dumps(data))
        for bad in (examples[0][1] + "?query", "https://luna.amazon.de.invalid/game/test/B0ABCD1234"):
            self.assertNotIn("productId", library.public({"provider": "luna", "url": bad}))

    def test_playing_is_live_per_provider_even_if_history_is_unavailable(self):
        x, l = title("xbox", 1), title("luna", 2)
        self.live = [dict(x, played=NOW - 20), dict(l, played=NOW - 10)]
        active = {"xbox":x["id"], "luna":l["id"]}
        self.stats = {"playing":active, "xbox":[59,2], "luna":[60,1]}
        result = self.snapshot()
        self.assertEqual(result["playing"],active)
        self.assertEqual(result["video"],{"xbox":[59,2], "luna":[60,1]})
        self.assertNotIn("playing",self.store.read_text())
        self.stats = {"playing":{"luna":l["id"]}, "luna":[60,1]}
        with patch.object(library,"_exclusive",side_effect=OSError("no lock")):
            result = self.snapshot()
            self.assertTrue(result["storageError"])
            self.assertEqual(result["playing"],{"luna":l["id"]})
        self.live, self.stats = [], {}
        result = self.snapshot()
        self.assertEqual(result["playing"],{})
        self.assertEqual(len(result["played"]),2)

    def test_health_only_in_memory_even_when_storage_unavailable(self):
        self.live = [dict(title("luna",1),played=NOW-50), dict(title("xbox",2),played=NOW)]
        health = {"luna":[15,10,3,1920,1080,60,-1,0,132], "xbox":[2,0,4,1280,720,30,37,5]}
        self.stats = {"luna":[59,1], "xbox":[30,0], "networkHealth":health,
                      "decoder":{"luna":[2,1],"xbox":[1,2]},
                      "displayDelay":{"luna":32}, "displayPeak":{"luna":87}}
        result = self.snapshot()
        self.assertEqual(result["networkHealth"],health)
        self.assertEqual(result["decoder"],self.stats["decoder"])
        self.assertEqual(result["video"],{"luna":[59,1],"xbox":[30,0]})
        self.assertEqual(result["displayDelay"],{"luna":32})
        self.assertEqual(result["displayPeak"],{"luna":87})
        self.assertNotIn("displayDelay",self.store.read_text())
        self.assertNotIn("displayPeak",self.store.read_text())
        self.assertNotIn("networkHealth",self.store.read_text())
        self.assertNotIn("decoder",self.store.read_text())
        self.assertNotIn("1920",self.store.read_text())
        with patch.object(library,"_exclusive",side_effect=OSError("no lock")):
            result = self.snapshot()
            self.assertTrue(result["storageError"])
            self.assertEqual(result["networkHealth"],health)
            self.assertEqual(result["decoder"],self.stats["decoder"])
            self.assertEqual(result["displayPeak"],{"luna":87})
        self.stats.clear()
        self.assertNotIn("networkHealth", self.snapshot())

    def test_confirmed_plays_keep_newest_time_and_survive_window_close(self):
        first, second = title("xbox", 1), title("luna", 2)
        self.live = [dict(first, played=NOW - 20), dict(second, played=NOW - 10)]
        self.stats = {"fresh": [second], "luna": [60, 1], "lunaHint": True}
        self.snapshot()
        self.live = [dict(first, played=NOW), dict(second, played=NOW - 30)]
        self.stats = {}
        self.snapshot()
        self.live = []
        result = self.snapshot()
        self.assertEqual(result["games"], [])
        self.assertEqual(result["video"], {})
        self.assertFalse(result["lunaHint"])
        self.assertEqual([(r["id"], r["played"]) for r in result["played"]],
                         [(first["id"], NOW), (second["id"], NOW - 10)])
        self.assertEqual(library.lookup(second["id"])["url"], second["url"])
        rows = json.loads(self.store.read_text())
        self.assertEqual(len(rows), 2)
        for row in rows:
            self.assertLessEqual(set(row), {"provider", "url", "played", "added"})
        self.assertEqual(self.store.stat().st_mode & 0o077, 0)

    def test_native_hosts_record_before_kiosk_regains_focus(self):
        games = [dict(title("luna" if i % 2 else "xbox", i), played=NOW - i) for i in range(8)]
        with ThreadPoolExecutor(2) as workers:
            list(workers.map(library.record, games))
        library.record(games[0])
        self.inventory.assert_not_called()
        self.assertEqual(library.lookup(games[0]["id"])["url"], games[0]["url"])
        self.assertEqual([g["id"] for g in self.snapshot()["played"]], [g["id"] for g in games])

    def test_discovery_age_does_not_reset_and_expiry_preserves_played_games(self):
        preview, game = title("luna", 2), title("xbox", 3)
        self.live = [dict(game, played=NOW)]
        self.stats = {"fresh": [preview, game]}
        self.snapshot()
        self.clock.return_value = (NOW + library.MAX_AGE - 1000) / 1000
        self.assertEqual([r["added"] for r in self.snapshot()["fresh"]], [NOW, NOW])
        self.live, self.stats = [], {}
        self.clock.return_value += 1
        # A direct start can precede the first library refresh at boot.
        self.assertIsNone(library.lookup(preview["id"]))
        self.assertEqual(self.snapshot()["fresh"], [])
        self.assertEqual(library.lookup(game["id"])["played"], NOW)
        self.assertEqual(len(json.loads(self.store.read_text())), 1)

    def test_limits_apply_per_provider_for_discovery_and_globally_for_plays(self):
        for i in range(34):
            self.clock.return_value = NOW / 1000 + i
            self.live = [dict(title("luna", i), played=NOW + i * 1000)]
            self.stats = {"fresh": [title(p, i) for p in ("luna", "xbox")]}
            result = self.snapshot()
        self.assertEqual([r["played"] for r in result["played"]],
                         [NOW + i * 1000 for i in range(33, 3, -1)])
        for provider in ("luna", "xbox"):
            self.assertEqual([r["id"] for r in result["fresh"] if r["provider"] == provider],
                             [title(provider, i)["id"] for i in range(33, 25, -1)])

    def test_clear_removes_disk_and_live_history_even_if_bridge_reports_failure(self):
        for ok in (True, False):
            self.live = [dict(title("xbox", 1), played=NOW)]
            self.stats = {"fresh": [title("luna", 2)]}
            self.snapshot()
            self.assertTrue(self.store.exists())
            self.bridge_request.return_value = {"ok": ok}
            cmd = {"action": "stream-clear"}
            self.assertEqual(library.request(cmd)["ok"], ok)
            self.bridge_request.assert_called_with(cmd)
            self.assertFalse(self.store.exists())
            self.assertIsNone(library.lookup(self.live[0]["id"]))

    def test_rejects_malformed_files_and_untrusted_fields(self):
        self.store.parent.mkdir()
        for raw in ("not json", "{}", "[]".ljust(65537)):
            self.store.write_text(raw)
            self.assertEqual(self.snapshot()["played"], [])
        game = title("luna", 1)
        self.store.write_text(json.dumps([
            None, {"provider": "untrusted", "url": game["url"], "played": NOW},
            dict(title("luna", 2), played=True), dict(title("luna", 3), added=NOW + 120000),
            dict(game, id="f" * 24, name="spoof", played=NOW, cookie="private")
        ]))
        result = self.snapshot()
        self.assertEqual(result["played"], [dict(library.public(game), played=NOW)])
        self.assertEqual(result["fresh"], [])
        self.assertNotIn("spoof", json.dumps(result))
        self.assertIsNone(library.lookup("f" * 24))

    def test_write_failure_still_returns_safe_live_data(self):
        self.live = [dict(title("xbox", 2), played=NOW)]
        self.stats = {"lunaHint": True, "fresh": [title("luna", 1)], "xbox": [58, 1]}
        with patch.object(library, "_save", side_effect=OSError("read only")):
            result = self.snapshot()
        self.assertTrue(result["storageError"])
        self.assertEqual(len(result["played"]), 1)
        with patch.object(library, "_exclusive", side_effect=OSError("no lock")):
            result = self.snapshot()
        self.assertTrue(result["storageError"])
        self.assertTrue(result["lunaHint"])
        self.assertEqual(result["video"], {"xbox": [58, 1]})
        self.assertEqual(result["fresh"], [])

    def test_requests_accept_no_caller_supplied_paths_or_urls(self):
        for cmd in ("stream-library", "stream-clear"):
            self.assertFalse(library.request({"action": cmd, "url": title("luna", 1)["url"]})["ok"])
        self.inventory.assert_not_called()
        self.bridge_request.assert_not_called()


if __name__ == "__main__":
    unittest.main()
