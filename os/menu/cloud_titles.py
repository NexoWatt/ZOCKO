"""Public Xbox gallery and Luna monthly picks, isolated from account history."""
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
import http.client
import os
from pathlib import Path
import re
import time

import cloud_news as news
import stream_bridge as bridge

CACHE = Path.home() / ".cache/zocko/cloud-titles"
GALLERY = "https://play.xbox.com/de-de/gallery/recently-added"
XBOX = re.compile(r"https://play\.xbox\.com/de-de/products/([A-Z0-9]{12})/[a-zA-Z0-9_-]{1,100}")
LUNA = re.compile(r"https://luna\.amazon\.de/game/[a-zA-Z0-9_-]{1,100}/([A-Z0-9]{10})")
MONTH = re.compile(r"/luna-[a-z]+-20[0-9]{2}/?$")
COVER = {
    "xbox": re.compile(r"https://store-images\.s-microsoft\.com/image/apps\.[a-zA-Z0-9.-]{8,200}\?w=480&h=480&q=85"),
    "luna": re.compile(r"https://m\.media-amazon\.com/images/I/[a-zA-Z0-9+_-]{5,64}\._SX480_\.(?:png|jpg)"),
}


def _items(provider, rows, now):
    found = {}
    if not isinstance(rows, list) or provider not in COVER:
        return []
    for row in rows[:60]:
        if not isinstance(row, dict):
            continue
        url = row.get("url")
        if not isinstance(url, str):
            continue
        match = (LUNA if provider == "luna" else XBOX).fullmatch(url)
        game = bridge.title(provider, url) if match else None
        name = news._title(row.get("name"))
        if not name or not game:
            continue
        image = row.get("image")
        if not isinstance(image, str) or not COVER[provider].fullmatch(image):
            image = ""
        game.update(name=name[:100], productId=match[1], image=image)
        found.setdefault(match[1], game)
    return list(found.values())[:32]


class Cards(HTMLParser):
    def __init__(self, provider):
        super().__init__()
        self.provider = provider
        self.rows = []
        self.game = None
        self.label = []

    def handle_starttag(self, tag, attrs):
        if tag not in ("a", "img"):
            return
        fields = dict(attrs)
        if tag == "a":
            self.game = None
            self.label = []
            link = fields.get("href") or ""
            if self.provider == "xbox":
                if link.startswith("/de-de/products/"):
                    link = "https://play.xbox.com" + link
                if XBOX.fullmatch(link):
                    self.game = dict(url=link, name=fields.get("aria-label") or "", image="")
            else:
                link = link.replace("https://luna.amazon.com/game/", "https://luna.amazon.de/game/", 1)
                if LUNA.fullmatch(link):
                    self.game = dict(url=link, name="", image="")
        elif self.game and self.provider == "xbox":
            path = (fields.get("src") or "").partition("?")[0]
            match = re.fullmatch(r"/media/images/v1/product/image/(apps\.[A-Za-z0-9.-]{8,200})", path)
            if match:
                self.game["image"] = "https://store-images.s-microsoft.com/image/" + match[1] + "?w=480&h=480&q=85"
            if not self.game["name"]:
                self.game["name"] = fields.get("alt") or ""

    def handle_data(self, data):
        if self.game and len(self.label) < 12:
            self.label.append(data[:120])

    def handle_endtag(self, tag):
        if tag == "a" and self.game:
            game = self.game
            if not game["name"]:
                name = "".join(self.label).strip()
                if len(name) > 2 and not name.startswith("http"):
                    game["name"] = name
                else:
                    game["name"] = (bridge.title(self.provider, game["url"]) or {}).get("name", "")
            if game["name"] and len(self.rows) < 64:
                self.rows.append(game)
            self.game = None


class Metadata(HTMLParser):
    def __init__(self):
        super().__init__()
        self.image = self.name = ""

    def handle_starttag(self, tag, attrs):
        if tag != "meta":
            return
        fields = dict(attrs)
        content = fields.get("content") or ""
        if fields.get("property") == "og:image":
            match = re.fullmatch(r"https://m\.media-amazon\.com/images/I/([a-zA-Z0-9+_-]{5,64})\.(png|jpg)", content)
            if match:
                self.image = f"https://m.media-amazon.com/images/I/{match[1]}._SX480_.{match[2]}"
        if fields.get("property") == "og:title":
            match = re.match(r"Play (.{1,100}) \| Amazon Luna", content)
            if match:
                self.name = news._title(match[1])


def _luna_image(game):
    # Only public, validated monthly picks. Never request a player's history.
    if not LUNA.fullmatch(game["url"]):
        return
    try:
        meta = Metadata()
        meta.feed(news._get_document(game["url"].replace("amazon.de/", "amazon.com/", 1)))
        if meta.image:
            game["image"] = meta.image
        if meta.name:
            game["name"] = meta.name
    except (OSError, ValueError, http.client.HTTPException):
        pass


def fetch(provider):
    cards = Cards(provider)
    if provider == "xbox":
        cards.feed(news._get_document(GALLERY))
    elif provider == "luna":
        # Select the actual monthly update linked by Amazon, never guess the slug.
        index = news._luna.read()
        posts = [p for p in index if news.valid_link("luna", p.get("url")) and MONTH.search(p["url"])]
        if not posts:
            raise ValueError("No current Luna update")
        cards.feed(news._get_document(max(posts, key=lambda p:p.get("date", 0))["url"]))
    else:
        raise ValueError("Unsupported provider")
    cards.close()
    games = _items(provider, cards.rows, time.time())
    if not games:
        raise ValueError("No verified game cards")
    if provider == "luna":
        if news.hardware.intel_compact():
            # Keep metadata requests within the shared background budget.
            for game in games[:10]:
                _luna_image(game)
        else:
            with ThreadPoolExecutor(max_workers=2) as pool:
                list(pool.map(_luna_image, games[:10]))
    return games


class Titles(news.Snapshots):
    sources = ("xbox", "luna")

    def fetch(self, provider):
        return fetch(provider)

    def load(self, provider, now):
        return news._load(provider, now, CACHE, _items)

    def save(self, record):
        news._save(record, CACHE)


_snapshot = Titles()


def lookup(ident):
    # The client may supply only a token from a live, validated snapshot.
    with _snapshot.lock:
        for record in _snapshot.rows.values():
            for game in record["items"]:
                if game["id"] == ident:
                    return game.copy()


def request(data):
    if (type(data) is not dict or data != {"action": "cloud-news"} or
            os.getuid() != 1000 or os.geteuid() != 1000):
        return {"ok": False}
    result = news.request(data)
    titles = _snapshot.snapshot()
    result["refreshing"] |= titles["refreshing"]
    result["catalogues"] = [
        dict(row, items=[{k:v for k,v in item.items() if k != "url"} for item in row["items"]])
        for row in titles["providers"]]
    return result
