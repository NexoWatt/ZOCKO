"""Small public provider news snapshots for the unprivileged ZOCKO launcher.

Only the Cloud view requests snapshots. Network work stays off the request
thread. We fetch fixed public indexes without credentials, browser profiles,
tracking parameters or any device, library or game identifier.
"""
import contextlib
import datetime as dt
from email.utils import parsedate_to_datetime
from html import unescape
import http.client
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
import stat
import tempfile
import threading
import time
import unicodedata
from urllib.parse import urljoin, urlsplit
import xml.etree.ElementTree as ET

CACHE = Path.home() / ".cache/zocko/cloud-news"
TTL = 6 * 3600
RETRY = 15 * 60
MAX_BYTES = 2 * 1024 * 1024
LIMIT = 5
SOURCES = {
    "xbox": "https://news.xbox.com/en-us/xbox-game-pass/feed/",
    "geforcenow": "https://blogs.nvidia.com/blog/category/gaming/feed/",
    "luna": "https://www.amazongamestudios.com/de-de/news",
    "boosteroid": "https://boosteroid.com/blog/",
    "antstream": "https://www.antstream.com/retro-gaming-news",
    "shadow": "https://shadow.tech/de/blog/",
}
# An article is never a launch command. Accept individual articles, not
# URL shorteners, arbitrary same-host routes or query strings.
_PATHS = {
    "xbox": r"/(?:en-us|de-de)/20[0-9]{2}/[0-9]{2}/[0-9]{2}/",
    "geforcenow": r"/blog/",
    "luna": r"/de-de/news/articles/",
    "boosteroid": r"/blog/20[0-9]{2}/[0-9]{2}/[0-9]{2}/",
    "antstream": r"/post/",
    "shadow": r"/de/blog/",
}
_IMAGES = {
    "xbox": ("news.xbox.com", "xboxwire.thesourcemediaassets.com"),
    "geforcenow": ("blogs.nvidia.com",),
    "luna": ("images.ctfassets.net",),
    "boosteroid": ("boosteroid.com",),
    "antstream": ("static.wixstatic.com",),
    "shadow": ("shadow.tech",),
}


def valid_link(provider, url):
    if (provider not in SOURCES or not isinstance(url, str) or len(url) > 512
            or not re.fullmatch(r"https://[A-Za-z0-9./_-]+", url)):
        return False
    parsed = urlsplit(url)
    return (parsed.netloc == urlsplit(SOURCES[provider]).netloc
            and re.fullmatch(_PATHS[provider] + r"[A-Za-z0-9][A-Za-z0-9_-]*/?", parsed.path) is not None)


def _article(provider, href):
    if not href or len(href) > 1024:
        return ""
    try:
        parts = urlsplit(urljoin(SOURCES[provider], href))
        url = parts._replace(query="", fragment="").geturl()
    except ValueError:
        return ""
    return url if valid_link(provider, url) else ""


def _image(provider, url):
    if not isinstance(url, str) or len(url) > 768:
        return ""
    if not re.fullmatch(r"https://[A-Za-z0-9.\-]+/[A-Za-z0-9./_@,~+\-]+", url):
        return ""
    parsed = urlsplit(url)
    if (parsed.netloc in _IMAGES[provider] and "/../" not in parsed.path
            and re.search(r"\.(?:png|webp|jpe?g)$", parsed.path, re.I)):
        return url
    return ""


def _title(text):
    if not isinstance(text, str) or len(text) > 1024:
        return ""
    name = " ".join(text.split())
    if not name or any(unicodedata.category(c) in ("Cc", "Cf", "Cs") or c in "<>" for c in name):
        return ""
    return name[:159] + "…" if len(name) > 160 else name


def _download(url):
    # No implicit redirects, proxy settings, cookie jar or automatic inflation.
    if url not in SOURCES.values():
        raise ValueError("Unrecognised feed")
    parts = urlsplit(url)
    deadline = time.monotonic() + 10
    with contextlib.closing(http.client.HTTPSConnection(parts.netloc, timeout=5)) as client:
        client.request("GET", parts.path, headers={
            "User-Agent": "ZOCKO-OS/1.0 (+https://github.com/NexoWatt/ZOCKO)",
            "Accept": "text/html, application/rss+xml, application/xml",
            "Accept-Encoding": "identity", "Connection": "close"})
        with client.getresponse() as response:
            if (response.status != 200 or response.getheader("Content-Encoding", "identity") != "identity"
                    or int(response.getheader("Content-Length", "0")) > MAX_BYTES):
                raise ValueError("Feed unavailable")
            raw = bytearray()
            while time.monotonic() < deadline:
                block = response.read1(min(65536, MAX_BYTES + 1 - len(raw)))
                if not block:
                    if response.length:
                        raise ValueError("Incomplete feed")
                    return raw.decode("utf-8-sig")
                raw.extend(block)
                if len(raw) > MAX_BYTES:
                    raise ValueError("Oversized feed")
    raise TimeoutError("Feed deadline exceeded")


def _rss(provider, raw):
    rows = []
    if re.search(r"<!\s*(?:DOCTYPE|ENTITY)", raw, re.I) or "\x00" in raw:
        raise ValueError("Unsafe feed")
    try:
        root = ET.fromstring(raw)
    except ET.ParseError as error:
        raise ValueError("Malformed feed") from error
    for node in root.findall("./channel/item")[:40]:
        title = unescape(node.findtext("title", ""))
        url = _article(provider, node.findtext("link", ""))
        if not url:
            continue
        if provider == "geforcenow" and not re.search(r"geforce[ -]now|\bgfn\b", title + " " + url, re.I):
            continue
        try:
            date = int(parsedate_to_datetime(node.findtext("pubDate", "")).timestamp())
        except (ValueError, TypeError, OverflowError, OSError):
            date = 0
        image = ""
        for field in node:
            tag = field.tag.split("}")[-1]
            if tag in ("thumbnail", "content", "enclosure"):
                image = _image(provider, field.get("url"))
            if field.text and tag in ("encoded", "description"):
                for src in re.findall(r'<img\b[^>]{0,2048}?\bsrc=["\x27]([^"\x27]{1,1024})', field.text, re.I)[:8]:
                    image = _image(provider, src.split("?")[0])
                    if image:
                        break
            if image:
                break
        rows.append(dict(title=title, url=url, date=date, image=image))
    return rows


class _Articles(HTMLParser):
    """Public index cards only. No embedded scripts, account or session data."""
    def __init__(self, provider):
        super().__init__()
        self.provider = provider
        self.rows = []
        self.url = self.image = ""
        self.date = 0
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            attr = dict(attrs)
            self.url = _article(self.provider, attr.get("href"))
            self.parts = []
            self.image = ""
        elif tag == "img" and self.url:
            self.image = _image(self.provider, (dict(attrs).get("src") or "").split("?")[0])

    def handle_data(self, data):
        text = data.strip()
        if not text:
            return
        date = re.fullmatch(r"(\d\d?)[./](\d\d?)[./](20\d\d)", text)
        if date and (self.url or self.provider == "luna"):
            day, month, year = map(int, date.groups())
            with contextlib.suppress(ValueError):
                self.date = int(dt.datetime(year, month, day, tzinfo=dt.timezone.utc).timestamp())
        elif self.url and len(self.parts) < 10:
            self.parts.append(text)

    def handle_endtag(self, tag):
        if tag != "a" or not self.url:
            return
        title = self.parts[0] if self.parts else ""
        if self.provider == "luna":
            if not self.date or not title or "luna" not in (title + self.url).lower():
                self.url = ""
                return
        if self.provider != "shadow" or self.date:
            self.rows.append(dict(title=title, url=self.url, date=self.date, image=self.image))
        self.url = ""
        self.date = 0


def _parse(provider, raw):
    if provider in ("xbox", "geforcenow"):
        return _rss(provider, raw)
    parser = _Articles(provider)
    parser.feed(raw)
    parser.close()
    return parser.rows


def _items(provider, candidates, now):
    """Apply the same limits and validation to network and cached data."""
    by_url = {}
    if isinstance(candidates, list):
        for row in candidates[:100]:
            if not isinstance(row, dict):
                continue
            url = row.get("url")
            title = _title(row.get("title"))
            if not title or not valid_link(provider, url):
                continue
            date = row.get("date", 0)
            if type(date) is not int or not 0 <= date <= now + 86400:
                date = 0
            key = url.rstrip("/")
            item = dict(title=title, url=url, date=date, image=_image(provider, row.get("image")))
            by_url.setdefault(key, item)
    return sorted(by_url.values(), key=lambda row: -row["date"])[:LIMIT]


def fetch(provider):
    raw = _download(SOURCES[provider])
    rows = _items(provider, _parse(provider, raw), time.time())
    if not rows:
        raise ValueError("No matching provider announcements")
    return rows


def _load(provider, now):
    record = dict(id=provider, updated=0, failed=False, items=[])
    path = CACHE / (provider + ".json")
    try:
        if path.resolve() != path:
            return record
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as stream:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or info.st_size > 32768:
                return record
            saved = json.loads(stream.read(32769))
        updated = saved.get("updated") if isinstance(saved, dict) else None
        if type(updated) is int and 0 < updated <= now:
            items = _items(provider, saved.get("items"), now)
            if items:
                record.update(updated=updated, items=items)
    except (OSError, ValueError, RecursionError, RuntimeError):
        pass
    return record


def _save(record):
    CACHE.mkdir(parents=True, mode=0o700, exist_ok=True)
    if CACHE.resolve() != CACHE:
        raise ValueError("Unsafe cache directory")
    path = CACHE / (record["id"] + ".json")
    tmp = tempfile.NamedTemporaryFile(mode="w", dir=CACHE, delete=False, encoding="utf-8")
    try:
        with tmp:
            json.dump(record, tmp, ensure_ascii=False)
        os.replace(tmp.name, path)
    finally:
        Path(tmp.name).unlink(missing_ok=True)


class Snapshots:
    def __init__(self):
        self.lock = threading.Lock()
        self.rows = {}
        self.retry_after = {}
        self.running = set()
        self.slots = threading.BoundedSemaphore(3)

    def refresh(self, provider):
        record = None
        try:
            with self.slots:
                items = fetch(provider)
            record = dict(id=provider, updated=int(time.time()), failed=False, items=items)
            # A full or read-only cache must not spoil a usable network response.
            with contextlib.suppress(OSError, ValueError, RuntimeError):
                _save(record)
        except (OSError, http.client.HTTPException, ValueError, RuntimeError, OverflowError):
            pass
        finally:
            with self.lock:
                if record is None:
                    record = dict(self.rows[provider], failed=True)
                self.rows[provider] = record
                self.running.discard(provider)
                self.retry_after[provider] = time.monotonic() + RETRY

    def snapshot(self):
        with self.lock:
            now = int(time.time())
            for provider in SOURCES:
                if provider not in self.rows:
                    self.rows[provider] = _load(provider, now)
                row = self.rows[provider]
                if (provider in self.running or time.monotonic() < self.retry_after.get(provider, 0)
                        or row["updated"] and 0 <= now - row["updated"] < TTL):
                    continue
                self.running.add(provider)
                worker = threading.Thread(target=self.refresh, args=(provider,), daemon=True,
                                          name="cloud-news-" + provider)
                try:
                    worker.start()
                except RuntimeError:
                    self.running.discard(provider)
                    self.retry_after[provider] = time.monotonic() + RETRY
                    self.rows[provider] = dict(row, failed=True)
            return dict(ok=True, refreshing=bool(self.running), providers=list(self.rows.values()))


_snapshots = Snapshots()


def request(data):
    if type(data) is not dict or data != {"action": "cloud-news"}:
        return {"ok": False}
    return _snapshots.snapshot()
