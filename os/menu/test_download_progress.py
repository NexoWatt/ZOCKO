"""Synthetic download metadata only. Never open an actual browsing profile."""
import contextlib
from pathlib import Path
import sqlite3
import tempfile
import time
import unittest
from unittest.mock import patch

from download_progress import browser_progress
from transfers import combined


SCHEMA = """CREATE TABLE downloads (
    id INTEGER PRIMARY KEY, target_path TEXT, received_bytes INTEGER, total_bytes INTEGER,
    state INTEGER, start_time INTEGER, end_time INTEGER, referrer TEXT
)"""


def ticks(seconds):
    return (seconds + 11644473600) * 1_000_000


class Progress(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.inbox = self.root / "Übung_100%" / "ZOCKO" / "Downloads"
        self.inbox.mkdir(parents=True)
        self.profile = self.root / "zocko-web #1?"
        self.history = self.create(self.profile)
        self.now = int(time.time())

    def create(self, profile, schema=SCHEMA):
        file = profile / "Default" / "History"
        file.parent.mkdir(parents=True)
        with contextlib.closing(sqlite3.connect(file)) as db:
            db.executescript(schema)
        return file

    def add(self, name, received=64, total=100, state=0, start=None, end=0, dbfile=None):
        target = str(self.inbox) + "/" + name
        with contextlib.closing(sqlite3.connect(dbfile or self.history)) as db:
            db.execute("INSERT INTO downloads VALUES(NULL,?,?,?,?,?,?,?)", (
                target, received, total, state, ticks(self.now if start is None else start),
                ticks(end) if end else 0, "private fixture"))
            db.commit()

    def records(self):
        return browser_progress(self.inbox, [self.profile])

    def test_exact_metadata_and_no_side_effects(self):
        self.add("Übung 01.nes")
        self.add("cancel.gb", total=-1, state=2, start=self.now-75, end=self.now)
        self.add("partial.gg", state=4, start=self.now-20)
        self.add("done.md", state=1, received=100)
        self.add("unknown.nes", state=9)
        self.add("negative.nes", received=-1)
        self.add("not-an-int.nes", received="a")
        def fingerprint():
            return [(p.name, p.stat().st_mtime_ns, p.read_bytes()) for p in self.history.parent.iterdir()]
        before = fingerprint()
        data = {item["name"]: item for item in self.records()}
        self.assertEqual(fingerprint(), before)
        self.assertEqual(len(data), 4)
        self.assertEqual(data["Übung 01.nes"], dict(
            name="Übung 01.nes", state="running", received=64, total=100, time=self.now))
        self.assertEqual(data["cancel.gb"], dict(
            name="cancel.gb", state="cancelled", received=64, total=0, time=self.now))
        self.assertEqual(data["partial.gg"]["state"], "partial")
        self.assertEqual(data["done.md"]["state"], "complete")
        self.assertEqual(list(self.inbox.iterdir()), [])

    def test_only_exact_directory_and_safe_names(self):
        for name in ("", "child/name.nes", "../name.nes", "/name.nes", "s\\x", "bad\x00.nes",
                     "-flag", ".hidden", "trailing ", "script.sh.nes", "unsafe\nname",
                     "file.crdownload", "file.NES.PART", "x" * 256, "<tag>"):
            self.add(name)
        outside = str(self.inbox).replace("Übung_100%", "ÜbungA100other")
        with contextlib.closing(sqlite3.connect(self.history)) as db:
            for path in (outside, str(self.inbox).lower(), str(self.inbox) + "Backup"):
                db.execute("INSERT INTO downloads VALUES(NULL,?,12,15,0,10,0,NULL)", (path+"/x.nes",))
            db.commit()
        self.assertEqual(self.records(), [])

    def test_missing_database_links_and_views(self):
        missing = self.root / "missing"
        self.assertEqual(browser_progress(self.inbox, [missing]), [])
        self.assertFalse(missing.exists())
        self.add("download.nes")
        alias = self.root / "alias"
        alias.symlink_to(self.profile)
        self.assertEqual(browser_progress(self.inbox, [alias]), [])
        self.history.rename(self.root / "alternate")
        self.history.symlink_to(self.root / "alternate")
        self.assertEqual(self.records(), [])
        other = self.root / "other"
        file = self.create(other, SCHEMA.replace("downloads", "other") +
                           "; CREATE VIEW downloads AS SELECT * FROM other")
        with contextlib.closing(sqlite3.connect(file)) as db:
            db.execute("INSERT INTO other VALUES(1,?,12,15,0,10,0,NULL)",
                       (str(self.inbox / "from-view.nes"),))
            db.commit()
        self.assertEqual(browser_progress(self.inbox, [other]), [])

    def test_limit_results_and_fail_closed_when_busy(self):
        with contextlib.closing(sqlite3.connect(self.history)) as db:
            db.executemany("INSERT INTO downloads VALUES(NULL,?,12,15,0,?,0,NULL)",
                           [(str(self.inbox / f"{n}.nes"), ticks(self.now + n)) for n in range(250)])
            db.commit()
        rows = self.records()
        self.assertEqual(len(rows), 128)
        self.assertEqual(rows[0]["name"], "249.nes")
        with patch("download_progress.time.monotonic", side_effect=[0, 0, 1]):
            self.assertEqual(self.records(), [])

    def test_lock_corrupt_or_unexpected_database(self):
        self.add("x.md")
        with contextlib.closing(sqlite3.connect(self.history)) as db:
            db.execute("BEGIN EXCLUSIVE")
            self.assertEqual(self.records(), [])
            db.rollback()
        self.assertEqual(len(self.records()), 1)
        self.history.write_bytes(b"damaged")
        self.assertEqual(self.records(), [])
        other = self.root / "old"
        self.create(other, "CREATE TABLE downloads(unsupported TEXT)")
        self.assertEqual(browser_progress(self.inbox, [other]), [])

    def test_wal_mode_does_not_create_companions(self):
        self.add("x.md")
        with contextlib.closing(sqlite3.connect(self.history)) as db:
            db.execute("PRAGMA journal_mode=WAL").fetchone()
        self.assertEqual(self.records(), [])
        self.assertEqual(list(self.history.parent.iterdir()), [self.history])

    def test_no_end_time_and_cross_profile_deduplication(self):
        other = self.root / "old"
        file = self.create(other, SCHEMA.replace(", end_time INTEGER", ""))
        self.add("one.rom", state=4, start=self.now-80)
        with contextlib.closing(sqlite3.connect(file)) as db:
            db.execute("INSERT INTO downloads VALUES(NULL,?,100,100,1,?,NULL)",
                       (str(self.inbox / "one.rom"), ticks(self.now)))
            db.commit()
        rows = browser_progress(self.inbox, [other, self.profile])
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["state"], "complete")

    def test_only_download_columns_are_read(self):
        import download_progress as progress
        self.add("safe.nes")
        with patch.object(progress, "_authorize", wraps=progress._authorize) as watch:
            self.assertEqual(len(self.records()), 1)
        fields = {(call.args[1], call.args[2].lower()) for call in watch.call_args_list
                  if call.args[0] == sqlite3.SQLITE_READ}
        self.assertEqual({name for name, _ in fields}, {"downloads"})
        self.assertNotIn(("downloads", "referrer"), fields)
        self.assertIn(("downloads", "total_bytes"), fields)

    def test_merge_uses_real_size_and_preserves_local_status(self):
        self.add("name.nes", received=32, total=640)
        self.add("done.nes", state=1)
        self.add("cancel.gb", state=2)
        self.add("stalled.md", state=4)
        self.add("already-deleted.nes", state=1)
        snapshot = dict(free=999, total=4096, revision=2, items=[
            dict(name="name.nes.crdownload", received=320, total=0, state="running", time=self.now),
            dict(name="unknown.gg.crdownload", received=12, total=0, state="running", time=self.now),
            dict(name="done.nes", received=100, total=100, state="library", system="nes", time=self.now)
        ])
        result = combined(snapshot, self.records())
        by_name = {row["name"].removesuffix(".crdownload"): row for row in result["items"]}
        self.assertEqual(len(result["items"]), 5)
        self.assertEqual(by_name["name.nes"]["received"], 320)
        self.assertEqual(by_name["name.nes"]["total"], 640)
        self.assertEqual(by_name["unknown.gg"]["total"], 0)
        self.assertEqual(by_name["cancel.gb"]["state"], "cancelled")
        self.assertEqual(by_name["stalled.md"]["state"], "partial")
        self.assertEqual(by_name["done.nes"]["state"], "library")
        self.assertNotIn("already-deleted.nes", by_name)
        self.assertEqual(snapshot["items"][0]["total"], 0)


if __name__ == "__main__":
    unittest.main()
