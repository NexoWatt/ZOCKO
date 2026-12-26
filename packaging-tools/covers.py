"""Populate the optional, untracked cover cache before building ZOCKO."""
import argparse
import json
import re
import sys
from dataclasses import dataclass
from http.client import HTTPException
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.request import HTTPRedirectHandler, Request, build_opener

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / 'build/covers'
LIMIT = 400_000  # exclusive, also enforced by build.py
STEAM = 'https://shared.fastly.steamstatic.com/store_item_assets/steam/apps/{}/header.jpg'
XBOX = re.compile(r'https://store-images\.s-microsoft\.com/image/apps\.[0-9]+\.[0-9]+'
                  r'(?:\.[0-9a-f-]{36}){2}\?w=600&h=338&q=85')


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


@dataclass(frozen=True)
class Cover:
    key: str
    url: str

    def __post_init__(self):
        if self.steam:
            if self.url == STEAM.format(self.key):
                return
        elif re.fullmatch('[A-Z0-9]{12}', self.key) and XBOX.fullmatch(self.url):
            return
        raise ValueError(f'Invalid cover ID or source: {self.key}')

    @property
    def steam(self):
        return bool(re.fullmatch('[1-9][0-9]{0,9}', self.key))

    @property
    def path(self):
        return CACHE / (self.key + ('.jpg' if self.steam else '.img'))

    @property
    def size(self):
        return (460, 215) if self.steam else (600, 338)

    def verify(self, data):
        if len(data) >= LIMIT or not data.startswith(b'\xff\xd8') or not data.endswith(b'\xff\xd9'):
            raise ValueError('Not a complete JPEG under 400 kB')
        # Skip length-delimited metadata. Searching raw bytes for SOF could hit a thumbnail.
        pos = 2
        while pos + 4 < len(data) and data[pos] == 0xff:
            marker = data[pos+1]
            length = int.from_bytes(data[pos+2:pos+4], 'big')
            end = pos + 2 + length
            if length < 2 or end >= len(data) or marker == 0xda:
                break
            if marker in (0xc0, 0xc1, 0xc2) and length >= 11:
                height = int.from_bytes(data[pos+5:pos+7], 'big')
                width = int.from_bytes(data[pos+7:pos+9], 'big')
                if (width, height) != self.size:
                    raise ValueError(f'Wrong dimensions {width}x{height}, expected {self.size}')
                if data.find(b'\xff\xda', end) >= 0:
                    return
                break
            pos = end
        raise ValueError('Missing JPEG frame or image data')

    def check(self):
        with self.path.open('rb') as f:
            self.verify(f.read(LIMIT))

    def download(self, opener):
        request = Request(self.url, headers={'Accept': 'image/jpeg', 'User-Agent': 'ZOCKO-Covers/1'})
        with opener.open(request, timeout=20) as response:
            if response.status != 200 or response.geturl() != self.url:
                raise ValueError('Unexpected HTTP response')
            if response.headers.get_content_type() != 'image/jpeg':
                raise ValueError('Expected image/jpeg')
            data = response.read(LIMIT)
            advertised = response.headers.get('Content-Length')
            if advertised and int(advertised) != len(data):
                raise ValueError('Unexpected image length')
        self.verify(data)
        # Keep the previous image if a refresh fails while receiving or writing.
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temp = None
        try:
            with NamedTemporaryFile(dir=self.path.parent, delete=False) as f:
                temp = Path(f.name)
                f.write(data)
            temp.replace(self.path)
        finally:
            if temp is not None:
                temp.unlink(missing_ok=True)


def manifest():
    apps = json.loads((ROOT / 'linux/catalog.json').read_text(encoding='utf-8'))['apps']
    xbox = json.loads((ROOT / 'design/cover-links.json').read_text(encoding='utf-8'))
    products = {a['url'].split('/products/')[1].split('/')[0] for a in apps if a['kind'] == 'Stream'}
    if set(xbox) != products:
        raise ValueError('Xbox artwork and cloud catalog do not match')
    result = {key: Cover(key, url) for key, url in xbox.items()}
    for app in apps:
        if app.get('steamId'):
            key = app['steamId']
            result[key] = Cover(key, STEAM.format(key))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument('--check', action='store_true', help='Verify every cached image offline')
    modes.add_argument('--refresh', action='store_true', help='Download even valid cached images again')
    args = parser.parse_args()
    covers = manifest()
    opener = build_opener(NoRedirect())
    failed = 0
    for cover in covers.values():
        try:
            if not args.refresh:
                try:
                    cover.check()
                    continue
                except (OSError, ValueError):
                    if args.check:
                        raise
            cover.download(opener)
        except (OSError, HTTPException, ValueError) as err:
            print(f'{cover.key}: {err}', file=sys.stderr)
            failed += 1
    print(f'{len(covers) - failed}/{len(covers)} cover images verified in {CACHE}')
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
