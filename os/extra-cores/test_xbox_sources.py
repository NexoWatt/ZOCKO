"""Source provenance and offline packaging tests. No network or core execution."""
import hashlib
import io
from pathlib import Path
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from zipfile import ZipFile

import xbox_sources as x
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import sources


class XboxSourcesTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.cache = self.root / "cache"
        self.cache.mkdir()
        self.enterContext(patch.object(sources, "urlopen", side_effect=AssertionError("unexpected network")))

    def archive(self, commit, files):
        data = io.BytesIO()
        with tarfile.open(fileobj=data, mode="w:gz", pax_headers={"comment": commit}) as archive:
            for name, content in files.items():
                item = tarfile.TarInfo("src/" + name)
                item.size = len(content)
                archive.addfile(item, io.BytesIO(content))
        digest = hashlib.sha256(data.getvalue()).hexdigest()
        dest = self.cache / digest
        dest.write_bytes(data.getvalue())
        return dest

    def test_gitlab_snapshots_match_archive_pins_and_source_revisions(self):
        gitlab = {p: (d, u) for p, d, u in x.dependencies() if u.startswith("https://gitlab.freedesktop.org/")}
        self.assertEqual(gitlab.keys(), x.LOCAL)
        for name, (digest, url) in gitlab.items():
            path = x.source_file(name, digest, url, self.cache, sources.obtain)
            self.assertEqual(sources.digest(path), digest)
            with tarfile.open(path, 'r:bz2' if name.endswith('.bz2') else 'r:gz') as archive:
                commit = ("83d0cfd00d7d37af4b4349511d29f1f0512621b3" if "libffi" in name else
                          "3ad1710a96678fe79066b1469cead4058713a1d9")
                self.assertEqual(archive.pax_headers.get("comment"), commit)
            with patch.object(x, "SNAPSHOTS", self.root):
                copy = self.root / path.name
                for bad in (None, b"wrong", path):
                    if bad == path:
                        copy.unlink()
                        copy.symlink_to(path)
                    elif bad:
                        copy.write_bytes(bad)
                    with self.assertRaisesRegex(ValueError, "Invalid source snapshot"):
                        x.source_file(name, digest, url, self.cache, sources.obtain)

    def test_pins_cover_build_inputs(self):
        rows = list(x.dependencies())
        files = {path for path, digest, url in rows}
        self.assertEqual(len(files), len(rows))
        self.assertTrue(x.FILTER <= files)
        submodules = {path.split("/")[2] for path in files if path.startswith("xenia_edge/third_party/")}
        self.assertEqual(len(submodules), 33)
        for prefix in ("xemu/deps/glib-", "xemu/deps/libslirp-", "xemu/deps/libffi-", "xemu/deps/pcre2-",
                       "xemu/deps/xemu-dashboard-", "xemu/deps/dsp56300-", "xemu/ubuntu-24.04/glslang_",
                       "xemu/ubuntu-24.04/spirv-tools_", "xenia_edge/third_party/FFmpeg."):
            self.assertTrue(any(path.startswith(prefix) for path in files), prefix)

    def test_archive_rejects_mismatched_commit_missing_license_and_traversal(self):
        source = self.archive("revision", {"src.c": b"text"})
        with self.assertRaises(ValueError):
            x.filtered(source, "wrong")
        with self.assertRaises(ValueError):
            x.filtered(source, "revision", xemu=True)
        with self.assertRaises(ValueError):
            x.filtered(self.archive("revision", {"../escape": b"text"}))

    def test_checksum_and_size_of_cached_input(self):
        data = self.archive("id", {"libretro.c": b"src"})
        with self.assertRaisesRegex(ValueError, "too large"):
            sources.obtain(data, "https://example.invalid", data.name, limit=1)
        with self.assertRaisesRegex(ValueError, "Cache mismatch"):
            sources.obtain(data, "https://example.invalid", "0" * 64)

    def test_source_bundle_matches_both_staged_binaries(self):
        pins, hashes = {}, {}
        self.enterContext(patch.object(x, "dependencies", return_value=[]))
        hdd = b"dashboard"
        self.enterContext(patch.object(x, "DASHBOARD", hashlib.sha256(hdd).hexdigest()))
        for key, spec in x.cores.XBOX_PINS.items():
            contents = {"src.c": b"src", "pc-bios/bios.bin": b"excluded", "tools/sample.exe": b"excluded"}
            if key == "xemu":
                contents.update({"data/xbox_hdd.qcow2": hdd, "data/xbox_hdd-LICENSE.txt":
                                 (x.HERE / "licenses/xemu-dashboard.txt").read_bytes()})
            hashes[key] = self.archive(spec["commit"], contents).name
            data = key.encode()
            (self.root / x.cores.filename(key)).write_bytes(data)
            pins[key] = dict(spec, size=len(data), so_sha256=hashlib.sha256(data).hexdigest())
        self.enterContext(patch.object(x, "SOURCES", hashes))
        self.enterContext(patch.object(x.cores, "XBOX_PINS", pins))
        entries = x.source_entries(self.root, self.cache, sources.obtain)
        self.assertEqual(entries, x.source_entries(self.root, self.cache, sources.obtain))
        # Simulate both upstream tarballs being unavailable after retries.
        backup = self.cache / "backup"
        with ZipFile(backup, "w") as archive:
            for path, data in entries.items():
                archive.writestr(path, data)
        sha = sources.digest(backup)
        backup.rename(self.cache / sha)
        offline = HTTPError("https://example.invalid", 502, "gateway", {}, None)
        with patch.object(x, "BACKUP_SHA", sha), patch.object(x, "source_file", side_effect=offline):
            self.assertEqual(entries, x.source_entries(self.root, self.cache, sources.obtain))
            with patch.dict(x.SOURCES, {"xemu":"0"*64}):
                with self.assertRaisesRegex(ValueError, "Different source revision"):
                    x.source_entries(self.root, self.cache, sources.obtain)
            (self.cache / sha).write_bytes(b"corrupt")
            with self.assertRaisesRegex(ValueError, "Cache mismatch"):
                x.source_entries(self.root, self.cache, sources.obtain)
        with patch.object(x, "source_file", side_effect=ValueError("Checksum mismatch")):
            with self.assertRaisesRegex(ValueError, "Checksum mismatch"):
                x.source_entries(self.root, self.cache, sources.obtain)
        index = entries.pop("RetroArch/Xbox-aarch64/Herkunft.tsv").decode()
        self.assertEqual(len(entries), 2)
        for path, data in entries.items():
            key = path.split("/")[2]
            self.assertIn(pins[key]["commit"], path)
            self.assertIn(pins[key]["so_sha256"], index)
            self.assertIn(hashlib.sha256(data).hexdigest(), index)
            with tarfile.open(fileobj=io.BytesIO(data)) as archive:
                self.assertIn("src/src.c", archive.getnames())
                self.assertNotIn("src/pc-bios/bios.bin", archive.getnames())
                self.assertNotIn("src/tools/sample.exe", archive.getnames())
        (self.root / x.cores.filename("xemu")).write_bytes(b"bad!")
        with self.assertRaisesRegex(ValueError, "Staged"):
            x.source_entries(self.root, self.cache, sources.obtain)


if __name__ == "__main__":
    unittest.main()
