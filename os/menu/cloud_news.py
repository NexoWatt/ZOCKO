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

import hardware

# Titles and news normally have independent queues. On these small PCs they
# share a cap, including while a launch overlaps a catalogue refresh.
_intel_slots = threading.BoundedSemaphore(2)

CACHE = Path.home() / ".cache/zocko/cloud-news"
TTL = 6 * 3600
RETRY = 15 * 60
MAX_BYTES = 2 * 1024 * 1024
LIMIT = 5
SOURCES = {
    "xbox": "https://news.xbox.com/en-us/xbox-game-pass/feed/",
    "geforcenow": "https://blogs.nvidia.com/blog/category/gaming/feed/",
    "luna": "https://www.amazongamestudios.com/de-de/news?tag=luna",
    "boosteroid": "https://boosteroid.com/blog/",
    "antstream": "https://www.antstream.com/sitemap.xml",
    "shadow": "https://shadow.tech/de/blog/",
}
_BOOST_GAMES = "https://boosteroid.com/blog/category/gaming/"
_HOSTS = {urlsplit(url).netloc for url in SOURCES.values()} | {"luna.amazon.com", "play.xbox.com"}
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
    "xbox": "https://xboxwire.thesourcemediaassets.com/sites/",
    "geforcenow": "https://blogs.nvidia.com/wp-content/uploads/",
    "luna": "https://images.ctfassets.net/5lpapfxq15sk/",
    "shadow": "https://shadow.tech/app/uploads/",
}


def valid_link(provider, url):
    if (not isinstance(provider, str) or provider not in SOURCES or not isinstance(url, str) or len(url) > 512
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
    if (provider in _IMAGES and url.startswith(_IMAGES[provider]) and "/../" not in parsed.path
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
    if url not in SOURCES.values() and url != _BOOST_GAMES:
        raise ValueError("Unrecognised feed")
    return _get_document(url)


def _get_document(url):
    """The calling feed must check its own fixed URL or validated article path."""
    # No implicit redirects, proxy settings, cookie jar or automatic inflation.
    parts = urlsplit(url)
    if (parts.scheme != "https" or not parts.path.startswith("/") or parts.fragment
            or parts.netloc not in _HOSTS):
        raise ValueError("Not a public HTTPS document")
    deadline = time.monotonic() + 10
    with contextlib.closing(http.client.HTTPSConnection(parts.netloc, timeout=5)) as client:
        target = parts.path + ("?" + parts.query if parts.query else "")
        client.request("GET", target, headers={
            "User-Agent": "ZOCKO-OS/1.0 (+https://github.com/NexoWatt/ZOCKO)",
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


def _xml(raw):
    if re.search(r"<!\s*(?:DOCTYPE|ENTITY)", raw, re.I) or "\x00" in raw:
        raise ValueError("Unsafe feed")
    try:
        return ET.fromstring(raw)
    except ET.ParseError as error:
        raise ValueError("Malformed feed") from error


def _antstream(raw):
    # The news page is client-rendered. Use only its first-party article
    # index. A sitemap lastmod is NOT the date a game or article appeared.
    rows = []
    for node in _xml(raw).iterfind("./{*}url/{*}loc"):
        url = _article("antstream", node.text)
        if url:
            title = url.rstrip("/").split("/")[-1].replace("-", " ").title()
            rows.append(dict(title=title, url=url, date=0, image=""))
            if len(rows) == LIMIT:
                break
    return rows


def _rss(provider, raw):
    rows = []
    for node in _xml(raw).findall("./channel/item")[:40]:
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
        self.images = {}
        self.url = self.image = ""
        self.tagged = self.art_only = False
        self.date = 0
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            attr = dict(attrs)
            href = attr.get("href") or ""
            self.url = _article(self.provider, href)
            self.parts = []
            self.image = self.images.get(self.url, "")
            if self.provider == "luna":
                self.art_only = "imageContainer" in (attr.get("class") or "")
                self.tagged = href.endswith("?tag=luna")
        elif tag in ("source", "img") and self.url and not self.image:
            attr = dict(attrs)
            source = (attr.get("src") or attr.get("srcset") or "").split("?")[0]
            self.image = _image(self.provider, ("https:" if source.startswith("//") else "") + source)
            if self.image:
                # Luna renders separate artwork and headline links for the same article.
                self.images[self.url] = self.image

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
        if self.provider == "luna" and (self.art_only or not self.date or
                not self.tagged and "luna" not in (title + self.url).lower()):
            self.url = ""
            self.date = 0
            return
        if self.provider == "boosteroid":
            # Only URLs matching the dated Boosteroid article pattern can get here.
            with contextlib.suppress(ValueError):
                y, m, d = map(int, urlsplit(self.url).path.split("/")[2:5])
                self.date = int(dt.datetime(y, m, d, tzinfo=dt.timezone.utc).timestamp())
        if self.provider != "shadow" or self.date:
            self.rows.append(dict(title=title, url=self.url, date=self.date, image=self.image))
        self.url = ""
        self.date = 0


def _parse(provider, raw):
    if provider == "antstream":
        return _antstream(raw)
    if provider in ("xbox", "geforcenow"):
        return _rss(provider, raw)
    parser = _Articles(provider)
    parser.feed(raw)
    parser.close()
    return parser.rows


class _LunaIndex:
    """Share one in-flight index fetch between the news and game workers."""
    def __init__(self):
        self.lock = threading.Lock()
        self.until = 0
        self.rows = []

    def read(self):
        # This lock is never taken by the launcher or another provider.
        with self.lock:
            if time.monotonic() >= self.until:
                self.rows = []
                try:
                    self.rows = _parse("luna", _download(SOURCES["luna"]))[:64]
                finally:
                    # Briefly coalesce failures too. Keep only parsed cards,
                    # not a raw document or an exception with its traceback.
                    self.until = time.monotonic() + 60
            if not self.rows:
                raise ValueError("No current Luna index")
            return [row.copy() for row in self.rows]


_luna = _LunaIndex()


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
    url = SOURCES[provider]
    try:
        raw_items = _luna.read() if provider == "luna" else _parse(provider, _download(url))
        rows = _items(provider, raw_items, time.time())
        if rows:
            return rows
    except ValueError:
        if provider != "boosteroid":
            raise
    if provider == "boosteroid":
        # A fixed second public index, never a server-provided Location URL.
        rows = _items(provider, _parse(provider, _download(_BOOST_GAMES)), time.time())
        if rows:
            return rows
    raise ValueError("No matching provider announcements")


def _load(provider, now, cache=None, validate=None):
    record = dict(id=provider, updated=0, failed=False, items=[])
    path = (cache or CACHE) / (provider + ".json")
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
            items = (validate or _items)(provider, saved.get("items"), now)
            if items:
                record.update(updated=updated, items=items)
    except (OSError, ValueError, RecursionError, RuntimeError):
        pass
    return record


def _save(record, cache=None):
    directory = cache or CACHE
    directory.mkdir(parents=True, mode=0o700, exist_ok=True)
    if directory.resolve() != directory:
        raise ValueError("Unsafe cache directory")
    path = directory / (record["id"] + ".json")
    tmp = tempfile.NamedTemporaryFile(mode="w", dir=directory, delete=False, encoding="utf-8")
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
        self.compact = hardware.intel_compact()
        self.slots = _intel_slots if self.compact else threading.BoundedSemaphore(3)

    @property
    def sources(self):
        return SOURCES

    def fetch(self, provider):
        return fetch(provider)

    def load(self, provider, now):
        return _load(provider, now)

    def save(self, record):
        _save(record)

    def refresh(self, provider):
        record = None
        try:
            if self.compact and threading.current_thread().name == "cloud-news-" + provider:
                # Only this disposable Linux worker, never the launching thread.
                with contextlib.suppress(AttributeError, OSError):
                    tid = threading.get_native_id()
                    if tid != os.getpid() and os.getpriority(os.PRIO_PROCESS, tid) < 10:
                        os.setpriority(os.PRIO_PROCESS, tid, 10)
            with self.slots:
                items = self.fetch(provider)
                if not items:
                    raise ValueError("Empty provider response")
            record = dict(id=provider, updated=int(time.time()), failed=False, items=items)
            # A full or read-only cache must not spoil a usable network response.
            with contextlib.suppress(OSError, ValueError, RuntimeError):
                self.save(record)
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
            for provider in self.sources:
                if provider not in self.rows:
                    self.rows[provider] = self.load(provider, now)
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
