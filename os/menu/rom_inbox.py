"""Remove an individual completed game download that was never imported."""
from contextlib import suppress
import hashlib
import os
from pathlib import Path
import re
import secrets
import stat
import time

import downloads
import rom_delete as removal
from rom_delete import check
from usb_games import FORMATS


class Inbox:
    """The launcher holds files.guard across listing, preview and removal requests."""

    def __init__(self, root, files):
        self.root = Path(root)
        self.files = files
        self.pending = {}
        self.ext = FORMATS.intersection(files.extensions) | {"zip", "7z"}

    def _entries(self, folder):
        # The importer has seen a stable file at least twice and decided against
        # publishing it. Never take names or paths from submitted form fields.
        for name, (cached, result) in self.files.cache.items():
            if not result or result[0] not in ("unknown", "error") or not downloads.safe(name):
                continue
            path = Path(name)
            if path.suffix[1:].lower() not in self.ext or name.lower().endswith(".ota.zip"):
                continue
            stem = downloads.NUMBER.sub("", name)
            if (removal.SAVE_SUFFIX.search(Path(stem).stem) or
                    re.sub(r"[ ._-]|\d+$", "", Path(stem).stem.casefold()) in removal.PROTECTED):
                continue
            try:
                meta = os.stat(name, dir_fd=folder, follow_symlinks=False)
            except OSError:
                continue
            if (stat.S_ISREG(meta.st_mode) and not meta.st_mode & 0o111 and meta.st_nlink == 1
                    and meta.st_uid == os.getuid() and meta.st_size and cached == downloads.identity(meta)):
                identity = removal.stamp(meta)
                key = "inbox:" + hashlib.sha256(os.fsencode(name) + repr(identity).encode()).hexdigest()[:32]
                yield key, name, identity

    def request(self, data):
        try:
            return self._request(data)
        except removal.Refused as exc:
            return dict(ok=False, error=str(exc))
        except (OSError, ValueError, TypeError, KeyError, RuntimeError):
            return dict(ok=False, error=removal.CHANGED)

    def _request(self, data):
        root = self.files.inbox
        check(self.root.is_absolute() and ".." not in self.root.parts and self.root == self.files.library
              and self.root.parts[-2:] == ("ZOCKO", "ROMs") and root == self.root.parent / "Downloads",
              removal.UNSAFE)
        check(type(data) is dict, removal.INVALID)
        now = time.monotonic()
        self.pending = {token: item for token, item in self.pending.items() if item[0] > now}
        with removal.directory(root, Path("item")) as (folder, chain):
            if data == {"action": "rom-inbox"}:
                return dict(ok=True, items=[dict(id=k, name=n, size=s[4]) for k, n, s in self._entries(folder)])
            key = data.get("id")
            check(type(key) is str and re.fullmatch("inbox:[a-f0-9]{32}", key), removal.INVALID)
            if data.get("action") == "n64-import":
                check(set(data) == {"action", "id"}, removal.INVALID)
                selected = next((item for item in self._entries(folder) if item[0] == key), None)
                check(selected and selected[1].lower().endswith((".zip", ".7z")))
                _, name, stamp = selected
                import n64_file
                try:
                    report = n64_file.inspect(root / name)
                except n64_file.Invalid as exc:
                    return dict(ok=False, error=str(exc))
                with os.fdopen(os.open(name, downloads.READ, dir_fd=folder), "rb") as file:
                    fd = file.fileno()
                    check(removal.stamp(os.fstat(fd)) == stamp and removal._mount(fd) == chain[0])
                    with downloads.directory(self.root / "n64") as dest:
                        check(removal._mount(dest) == chain[0])
                        try:
                            os.link("/proc/self/fd/" + str(fd), name, dst_dir_fd=dest, follow_symlinks=True)
                        except FileExistsError:
                            return dict(ok=False, error="Der Dateiname ist in ROMs/n64 schon belegt.")
                        os.fsync(dest)
                    self.files.cache.pop(name, None)
                return dict(ok=True, **report)
            preview = data.get("action") == "rom-delete-preview"
            if preview:
                check(set(data) == {"action", "id"}, removal.INVALID)
            else:
                check(data.get("action") == "rom-delete" and set(data) == {"action", "id", "token", "confirm"}
                      and data["confirm"] == "yes" and type(data["token"]) is str, removal.INVALID)
                offer = self.pending.pop(data["token"], None)
                check(offer and offer[1:] == (key, chain), removal.INVALID)
            selected = next((item for item in self._entries(folder) if item[0] == key), None)
            check(selected)
            _, name, stamp = selected
            with os.fdopen(os.open(name, downloads.READ, dir_fd=folder), "rb") as file:
                fd = file.fileno()
                check(removal.stamp(os.fstat(fd)) == stamp and removal._mount(fd) == chain[0])
                removal.check_disc(root, {}, Path(name), folder)
                result = dict(ok=True, size=stamp[4], path="Downloads/" + name, downloads=[])
                if preview:
                    if len(self.pending) >= 16:
                        self.pending.pop(next(iter(self.pending)))
                    token = secrets.token_hex(24)
                    self.pending[token] = time.monotonic() + removal.TTL, key, chain
                    return dict(result, token=token)
                with removal.exclusive(fd), removal.directory(root, Path(name)) as (current, actual):
                    check(actual == chain and time.monotonic() < offer[0] and removal.stamp(os.fstat(fd)) == stamp)
                    removal.remove_file(current, name, fd)
                    with suppress(OSError):
                        os.fsync(current)
                    self.files.cache.pop(name, None)
                return result
