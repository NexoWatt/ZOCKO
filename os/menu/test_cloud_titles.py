"""Public catalogue parsing and launch-token boundaries without network access."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

import cloud_news as news
import cloud_titles as titles
import stream_bridge as bridge

ACTION = {"action": "cloud-news"}
XBOX = "https://play.xbox.com/de-de/products/9ABCDEF12345/game-one"
AMAZON = "https://luna.amazon.com/game/game-one/B0ABCD1234"
LUNA = AMAZON.replace("amazon.com", "amazon.de")
MONTH = "https://www.amazongamestudios.com/de-de/news/articles/luna-october-2026"
INDEX = """
<span>10.09.2026</span><a href="/de-de/news/articles/luna-september-2026">Luna September</a>
<span>05.10.2026</span><a href="/de-de/news/articles/luna-october-2026?tag=luna">Luna Oktober</a>
<span>06.10.2026</span><a href="/de-de/news/articles/luna-other-launch">New Game on Luna</a>
<span>07.10.2026</span><a href="https://invalid.invalid/de-de/news/articles/luna-december-2026">Luna Dezember</a>
"""
ARTICLE = f"""
<a href="https://luna.amazon.de/game/---/0123456789"></a>
<a href="https://luna.amazon.com.invalid/game/game-one/B0ABCD1234">Host</a>
<a href="{AMAZON}?session=private">Private</a>
<a href="{AMAZON}">Game One</a><a href="{LUNA}">Repeated</a>
"""
META = """
<meta property="og:image" content="https://m.media-amazon.com/images/I/TEST+ABCD.png">
<meta property="og:title" content="Play Sample &amp; More | Amazon Luna - Stream">
"""


class Cards(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(news, "_luna", news._LunaIndex()))

    def test_xbox_gallery_canonical_product_ids_and_art(self):
        html = """
        <a href="/de-de/products/9ABCDEF12345/game-one" aria-label="Sample &amp; Friends">
        <img src="/media/images/v1/product/image/apps.test-1234567.png?imwidth=24&amp;q=70"></a>
        <a href="/de-de/products/9ABCDEF12345/alias">Duplicate ID</a>
        <a href="/de-de/products/9ABCDEF12346/game-two"><img alt="Second" src="https://invalid.invalid/b.png"></a>
        <a href="/de-de/products/9ABCDEF12347/game?ref=tag">Tracked</a>
        <a href="https://play.xbox.com.invalid/de-de/products/9ABCDEF12348/game">Invalid</a>
        <a href="/de-de/products/9ABCDEF12349/game" aria-label="&lt;img src=x&gt;"></a>
        """
        with patch.object(news, "_get_document", return_value=html) as fetch:
            first, second = titles.fetch("xbox")
        fetch.assert_called_once_with(titles.GALLERY)
        self.assertEqual(first["url"], XBOX)
        self.assertEqual(first["id"], bridge.title("xbox", XBOX)["id"])
        self.assertEqual(first["name"], "Sample & Friends")
        self.assertEqual(first["productId"], "9ABCDEF12345")
        self.assertEqual(first["image"], "https://store-images.s-microsoft.com/image/apps.test-1234567.png?w=480&h=480&q=85")
        self.assertEqual(second["name"], "Second")
        self.assertEqual(second["image"], "")

    def test_luna_workers_share_index_and_select_newest_monthly_post_only(self):
        start = threading.Barrier(2)
        requests = []
        docs = {news.SOURCES["luna"]: INDEX, MONTH: ARTICLE, AMAZON: META}

        def document(url):
            requests.append(url)
            return docs[url]

        def run(worker):
            start.wait(timeout=2)
            return worker("luna")

        with patch.object(news, "_get_document", side_effect=document), ThreadPoolExecutor(max_workers=2) as pool:
            recent, games = pool.map(run, [news.fetch, titles.fetch])
        self.assertEqual(requests, [news.SOURCES["luna"], MONTH, AMAZON])
        self.assertEqual(recent[0]["title"], "New Game on Luna")
        game, = games
        self.assertEqual(game["url"], LUNA)
        self.assertEqual(game["name"], "Sample & More")
        self.assertEqual(game["productId"], "B0ABCD1234")
        self.assertEqual(game["image"], "https://m.media-amazon.com/images/I/TEST+ABCD._SX480_.png")
        self.assertEqual(game["id"], bridge.title("luna", LUNA)["id"])

    def test_shared_index_failure_then_refresh(self):
        with patch.object(news, "_get_document", side_effect=[TimeoutError(), INDEX]) as fetch:
            with self.assertRaises(TimeoutError):
                titles.fetch("luna")
            with self.assertRaises(ValueError):
                news.fetch("luna")
            self.assertEqual(fetch.call_count, 1)
            news._luna.until = 0
            self.assertTrue(news.fetch("luna"))
            self.assertEqual(fetch.call_count, 2)

    def test_optional_metadata_does_not_change_launch_or_accept_untrusted_image(self):
        for bad in (TimeoutError(), """
            <meta property="og:image" content="https://m.media-amazon.com.invalid/images/I/TEST+ABCD.png">
            <meta property="og:title" content="Play &lt;script&gt; | Amazon Luna">"""):
            with patch.object(news, "_get_document", side_effect=[bad]):
                game = dict(name="Game", url=LUNA, image="")
                titles._luna_image(game)
                self.assertEqual(game, dict(name="Game", url=LUNA, image=""))
        with patch.object(news, "_get_document") as fetch:
            titles._luna_image(dict(url=AMAZON))
            fetch.assert_not_called()

    def test_unsupported_catalogues_and_empty_provider_responses(self):
        with patch.object(news, "_get_document", return_value="<html>Login</html>") as doc:
            for provider in ("other", "xbox", "luna"):
                with self.assertRaises(ValueError):
                    titles.fetch(provider)
            self.assertEqual(doc.call_count, 2)

    def test_malformed_links_and_cache_fields_do_not_bypass_the_provider(self):
        unsafe = [None, {}, dict(name="X",url=AMAZON), dict(name="X",url=XBOX),
                  dict(name="X",url=LUNA+"?token=hidden"), dict(name="X",url=LUNA+"#"),
                  dict(name="X",url=LUNA.replace("https", "http")), dict(name="X",url=LUNA+"../"),
                  dict(name="X",url=LUNA.replace("amazon.de", "amazon.de:1234")),
                  dict(name="X",url=LUNA.replace("game-one", "---")), dict(name=["unsafe"],url=LUNA)]
        self.assertEqual(titles._items("luna",unsafe,0), [])
        many = [dict(name="Game", url=LUNA[:-4]+f"{i:04d}") for i in range(90)]
        self.assertEqual(len(titles._items("luna",many,0)), 32)


class Lookup(unittest.TestCase):
    def setUp(self):
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(titles, "CACHE", tmp / "games"))
        self.sender = self.enterContext(patch.object(titles, "_snapshot", titles.Titles()))
        self.enterContext(patch.object(titles.os, "getuid", return_value=1000))
        self.enterContext(patch.object(titles.os, "geteuid", return_value=1000))
        self.news = self.enterContext(patch.object(news, "request",
                                                   return_value=dict(ok=True, refreshing=False, providers=[])))

    def test_only_exact_local_requests(self):
        for body in (None, {}, {"action":"cloud-titles"}, dict(ACTION,url=XBOX), dict(ACTION,force=True)):
            self.assertFalse(titles.request(body)["ok"])
        for attr in ("getuid", "geteuid"):
            with patch.object(titles.os, attr, return_value=0):
                self.assertFalse(titles.request(ACTION)["ok"])
        self.news.assert_not_called()

    def test_id_only_lookup_from_validated_cache_and_isolation_from_browser(self):
        for key, url in (("xbox", XBOX), ("luna", LUNA)):
            self.sender.save(dict(id=key,updated=int(time.time()),failed=False,
                                  items=[dict(id="forged",name="Sample",url=url,provider="bad",
                                              image="https://tracker.invalid/",productId="forged")]))
        with patch.object(titles, "fetch") as fetch:
            reply = titles.request(ACTION)
            self.assertFalse(reply["refreshing"])
            self.assertNotIn(XBOX, str(reply))
            self.assertNotIn(LUNA, str(reply))
            self.assertNotIn("forged",str(reply))
            self.assertNotIn("tracker",str(reply))
            for bad in (None, [], "forged", XBOX, LUNA, "a"*24):
                self.assertIsNone(titles.lookup(bad))
            for record in reply["catalogues"]:
                item, = record["items"]
                url = LUNA if record["id"] == "luna" else XBOX
                self.assertEqual(item["provider"],record["id"])
                self.assertNotIn("url",item)
                launch = titles.lookup(item["id"])
                self.assertEqual(launch["url"], url)
                launch["url"] = "changed"
                self.assertEqual(titles.lookup(item["id"])["url"], url)
            self.sender.rows.clear()
            self.assertIsNone(titles.lookup(item["id"]))
            fetch.assert_not_called()


if __name__ == "__main__":
    unittest.main()
