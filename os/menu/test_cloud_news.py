"""Offline regression tests for provider news, refreshes and cached failures."""
import io
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

import cloud_news as news

NOW = 1_798_500_000
ACTION = {"action": "cloud-news"}
XBOX = "https://news.xbox.com/en-us/2026/10/09/cloud-game-pass/"
ART = "https://xboxwire.thesourcemediaassets.com/sites/2/2026/10/test.jpg"
ITEM = dict(title="Game Pass", date=NOW - 86400, url=XBOX, image=ART)
RSS = """<?xml version="1.0" encoding="UTF-8"?>
<rss xmlns:content="http://purl.org/rss/1.0/modules/content/">
 <channel>
  <item>
   <title>New cloud games &amp; more</title>
   <link>""" + XBOX + """?campaign=ignored</link>
   <pubDate>Fri, 9 Oct 2026 14:25:00 +0000</pubDate>
   <content:encoded><![CDATA[<img src="https://ads.invalid/p.png"><img src='""" + ART + """?src=ad'>]]></content:encoded>
  </item>
  <item><title>Repeated</title><link>""" + XBOX + """</link></item>
  <item><title>Skip</title><link>https://unrelated.invalid/</link></item>
 </channel>
</rss>"""


class Feeds(unittest.TestCase):
    def fetch(self, provider, data):
        with patch.object(news, "_download", return_value=data), patch.object(news.time, "time", return_value=NOW), \
                patch.object(news, "_luna", news._LunaIndex()):
            return news.fetch(provider)

    def test_rss_titles_images_and_tracking_parameters(self):
        items = self.fetch("xbox", RSS)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["url"], XBOX)
        self.assertEqual(items[0]["title"], "New cloud games & more")
        self.assertEqual(items[0]["image"], ART)
        self.assertGreater(items[0]["date"], 0)

    def test_nvidia_only_cloud_news(self):
        rss = RSS.replace(XBOX, "https://blogs.nvidia.com/blog/geforce-now-thursday-sample/")
        rss = rss.replace("</channel>", "<item><title>GPU launch</title>"
                          "<link>https://blogs.nvidia.com/blog/gpu-launch/</link></item></channel>")
        items = self.fetch("geforcenow", rss)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["image"], "")

    def test_antstream_uses_only_public_articles_and_preserves_undated_state(self):
        body = """<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
        <url><loc>https://www.antstream.com/gameslist</loc></url>
        <url><loc>https://www.antstream.com/post/arcade-classics-arrive</loc>
             <lastmod>2026-10-10</lastmod></url>
        <url><loc>https://another.invalid/post/test</loc></url>
        <url><loc>https://www.antstream.com/post/classic-racing</loc></url></urlset>"""
        first, second = self.fetch("antstream", body)
        self.assertEqual(first["title"], "Arcade Classics Arrive")
        self.assertEqual(first["date"], 0)
        self.assertEqual(second["title"], "Classic Racing")

    def test_boosteroid_fallback_uses_only_official_category_and_dated_articles(self):
        body = """<a href="/blog/category/gaming/">Info</a>
        <a href="/blog/2026/10/09/fresh-games/">Jetzt spielen</a>
        <a href="/blog/2026/10/09/fresh-games/">Mehr erfahren</a>"""
        with patch.object(news, "_download", side_effect=[ValueError(), body]) as mock:
            row, = news.fetch("boosteroid")
            self.assertEqual([call.args[0] for call in mock.call_args_list],
                             [news.SOURCES["boosteroid"], news._BOOST_GAMES])
            self.assertEqual(row["title"], "Jetzt spielen")
            self.assertEqual(row["date"], 1791504000)

    def test_luna_cards_match_only_luna_and_ignore_duplicates(self):
        data = """<span>02.10.2026</span><a href="/de-de/news/articles/other-project">Developer Interview</a>
        <a href="/de-de/news/articles/luna-october?tag=luna">
        <picture><source srcset="//images.ctfassets.net/5lpapfxq15sk/test/monthly.jpg?fm=webp"></picture></a>
        <span>08.10.2026</span><a href="/de-de/news/articles/luna-october">
          <span>Luna – Oktober-Update</span></a>
        <a href="/de-de/news/articles/luna-october">Weiterlesen</a>
        <span>09.10.2026</span><a href="/de-de/news/articles/new-launch">Jetzt auf Luna</a>"""
        items = self.fetch("luna", data)
        self.assertEqual([row["title"] for row in items], ["Jetzt auf Luna", "Luna – Oktober-Update"])
        self.assertGreater(items[0]["date"], items[1]["date"])
        self.assertEqual(items[1]["image"], "https://images.ctfassets.net/5lpapfxq15sk/test/monthly.jpg")
        self.assertEqual(items[0]["image"], "")

    def test_shadow_only_dated_cards(self):
        data = """<a href="/de/blog/start/">Other</a>
          <a href="/de/blog/my-new-game/"><img src="https://shadow.tech/app/uploads/2026/10/story.webp">
          <h3>Neues Spiel</h3><span>Beschreibung</span><time>03/10/2026</time></a>"""
        item, = self.fetch("shadow", data)
        self.assertEqual(item["title"], "Neues Spiel")
        self.assertGreater(item["date"], 0)
        self.assertTrue(item["image"].endswith("story.webp"))

    def test_no_dtd_entities_scripts_crafted_links_or_feed_errors(self):
        for bad in ("<html>login required</html>", "<rss>", "<rss/>", RSS.replace(XBOX, "https://evil.invalid"),
                    RSS.replace("<rss", "<!DOCTYPE rss><rss"), RSS.replace("<rss", "<!ENTITY foo 'bar'><rss"),
                    RSS.replace("cloud-game-pass", "%2e%2e"), RSS.replace("cloud-game-pass", "nested/script")):
            with self.assertRaises(ValueError):
                self.fetch("xbox", bad)
        for link in (None, {}, XBOX + "?url=https://evil.invalid", XBOX + "#fragment",
                     XBOX.replace("news.", "news.@"), XBOX.replace("xbox.com", "xbox.com.evil.invalid"),
                     XBOX.replace("https:", "http:"), XBOX.replace("/en", ":9090/en"), XBOX.replace("/", "\\"),
                     XBOX.replace("cloud-game-pass", "x"*600), XBOX + "\n"):
            self.assertFalse(news.valid_link("xbox", link))
        for title in ("\u202eRTL", "<img src=broken>", "nul\0", "", None):
            self.assertFalse(news._items("xbox", [dict(ITEM, title=title)], NOW))

    def test_limit_genuinely_distinct_rows_and_order(self):
        items = news._items("xbox", [dict(ITEM, url=XBOX[:-1] + str(i), date=NOW-i) for i in range(10,0,-1)], NOW)
        self.assertEqual([r["date"] for r in items], list(range(NOW-1, NOW-6, -1)))


class Download(unittest.TestCase):
    def test_fixed_target_tls_and_bounded_body(self):
        with patch.object(news.http.client, "HTTPSConnection") as https:
            with self.assertRaises(ValueError):
                news._download("https://news.xbox.com/other/")
            for url in ("http://play.xbox.com/", "https://127.0.0.1/", "https://news.xbox.com:443/",
                        "https://news.xbox.com@another.invalid/", "https://other.invalid/"):
                with self.assertRaises(ValueError):
                    news._get_document(url)
            https.assert_not_called()
            connection = https.return_value
            response = connection.getresponse.return_value.__enter__.return_value
            response.status = 200
            response.length = 0
            headers = {}
            response.getheader.side_effect = headers.get
            url = news.SOURCES["xbox"]
            response.read1.side_effect = io.BytesIO(RSS.encode()).read1
            self.assertEqual(news._download(url), RSS)
            https.assert_called_once_with("news.xbox.com", timeout=5)
            request = connection.request.call_args
            self.assertEqual(request.args, ("GET", "/en-us/xbox-game-pass/feed/"))
            self.assertNotIn("Cookie", request.kwargs["headers"])
            response.status = 307
            with self.assertRaises(ValueError):
                news._download(url)
            self.assertEqual(https.call_count, 2)
            response.status = 200
            for key, value in (("Content-Encoding","gzip"), ("Content-Length", str(news.MAX_BYTES+5))):
                headers[key] = value
                with self.assertRaises(ValueError):
                    news._download(url)
                headers.clear()
            with patch.object(news, "MAX_BYTES", 64):
                response.read1.side_effect = io.BytesIO(b"x"*65).read1
                with self.assertRaises(ValueError):
                    news._download(url)
            response.length = 12
            with self.assertRaises(ValueError):
                news._download(url)


class Snapshot(unittest.TestCase):
    def setUp(self):
        self.temp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.cache = self.temp / "cloud-news"
        self.enterContext(patch.object(news, "CACHE", self.cache))
        self.enterContext(patch.object(news, "SOURCES", {"xbox":news.SOURCES["xbox"]}))
        self.enterContext(patch.object(news.time, "time", return_value=NOW))
        self.enterContext(patch.object(news, "_snapshots", news.Snapshots()))
        self.fetch = self.enterContext(patch.object(news, "fetch", return_value=[ITEM]))
        self.sender = news._snapshots
        self.addCleanup(self.wait)

    def wait(self):
        deadline = time.monotonic() + 3
        while self.sender.running:
            if time.monotonic() > deadline:
                self.fail("worker did not finish")
            time.sleep(.005)

    def test_no_user_controlled_request_or_network_while_invalid(self):
        for bad in (None, [], {}, dict(ACTION,url=XBOX), dict(ACTION,force=True), dict(ACTION,path="foo")):
            self.assertEqual(news.request(bad), {"ok":False})
        self.fetch.assert_not_called()

    def test_compact_news_and_catalogue_share_slots_and_only_lower_worker_priority(self):
        import cloud_titles
        with patch.object(news.hardware, "intel_compact", return_value=True):
            self.sender = news._snapshots = news.Snapshots()
            catalog = cloud_titles.Titles()
        self.assertIs(self.sender.slots, catalog.slots)
        with patch.object(news.os, "getpriority", return_value=0), \
                patch.object(news.os, "setpriority", side_effect=PermissionError) as adjust:
            with self.sender.slots, catalog.slots:
                self.assertFalse(self.sender.slots.acquire(blocking=False))
                self.assertTrue(news.request(ACTION)["refreshing"])
                self.fetch.assert_not_called()
            self.wait()
            adjust.assert_called_once()
            self.assertNotEqual(adjust.call_args.args[1], threading.get_native_id())
            self.assertEqual(adjust.call_args.args[2], 10)
        self.fetch.assert_called_once_with("xbox")

    def test_coalesces_nonblocking_and_reuses_persistent_snapshot(self):
        event = threading.Event()
        self.fetch.side_effect = lambda provider: [ITEM] if event.wait(2) else []
        try:
            for _ in range(12):
                reply = news.request(ACTION)
                self.assertTrue(reply["refreshing"])
                self.assertFalse(reply["providers"][0]["items"])
        finally:
            event.set()
        self.wait()
        snapshot = news.request(ACTION)
        self.assertFalse(snapshot["refreshing"])
        self.assertEqual(snapshot["providers"][0]["items"], [ITEM])
        self.assertEqual(news.Snapshots().snapshot(), snapshot)
        self.fetch.assert_called_once_with("xbox")
        self.assertEqual([p.name for p in self.cache.iterdir()], ["xbox.json"])

    def test_failed_or_empty_response_preserves_stale_snapshot_and_backoff(self):
        old = dict(id="xbox", updated=NOW-news.TTL, items=[ITEM], failed=False)
        news._save(old)
        self.fetch.side_effect = TimeoutError
        self.assertEqual(news.request(ACTION)["providers"], [old])
        self.wait()
        snapshot = news.request(ACTION)
        self.assertEqual(snapshot["providers"], [dict(old, failed=True)])
        self.assertFalse(snapshot["refreshing"])
        self.assertEqual(news._load("xbox", NOW), old)
        self.fetch.assert_called_once()
        self.sender.retry_after.clear()
        self.fetch.side_effect = None
        news.request(ACTION)
        self.wait()
        self.assertEqual(news.request(ACTION)["providers"], [dict(old, updated=NOW)])

    def test_incomplete_refresh_does_not_replace_old_items(self):
        old = dict(id="xbox", updated=NOW-news.TTL, items=[ITEM], failed=False)
        news._save(old)
        self.fetch.return_value = []
        news.request(ACTION)
        self.wait()
        self.assertEqual(news.request(ACTION)["providers"], [dict(old, failed=True)])
        self.assertEqual(news._load("xbox", NOW), old)

    def test_refreshes_only_due_providers_independently(self):
        news._save(dict(id="xbox", updated=NOW-news.TTL+1, items=[ITEM], failed=False))
        with patch.dict(news.SOURCES, {"luna":"https://www.amazongamestudios.com/de-de/news?tag=luna"}):
            self.fetch.side_effect = TimeoutError
            news.request(ACTION)
            self.wait()
            self.fetch.assert_called_once_with("luna")
            row, other = news.request(ACTION)["providers"]
            self.assertFalse(row["failed"])
            self.assertEqual(row["items"], [ITEM])
            self.assertTrue(other["failed"])
            self.assertEqual(other["items"], [])

    def test_bad_cache_no_symlink_traversal_and_read_only_cache(self):
        self.cache.mkdir()
        path = self.cache / "xbox.json"
        for data in ("[", "z"*32769, json.dumps(dict(items=[dict(ITEM,url="https://invalid.invalid")],updated=NOW)),
                     json.dumps(dict(items=[ITEM],updated=NOW+1))):
            path.write_text(data)
            self.assertFalse(news._load("xbox", NOW)["items"])
        path.unlink()
        sentinel = self.temp / "sentinel"
        sentinel.write_text("unchanged")
        path.symlink_to(sentinel)
        self.assertFalse(news._load("xbox", NOW)["items"])
        with patch.object(news, "_save", side_effect=PermissionError):
            news.request(ACTION)
            self.wait()
            self.assertEqual(news.request(ACTION)["providers"][0]["items"], [ITEM])
        self.assertEqual(sentinel.read_text(), "unchanged")


if __name__ == "__main__":
    unittest.main()
