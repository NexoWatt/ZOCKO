"""Reproduce the overlap with 0.11.0 without downloading a release."""
import base64
import io
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

HERE = Path(__file__).parent
system = runpy.run_path(str(HERE / 'ci-build-inputs.py'))['system']


class RecipeTests(unittest.TestCase):
    def test_pinned_base_overlaps_game_recipes(self):
        games = base64.b64decode((HERE / 'alpine-games.b64').read_bytes())
        with ZipFile(io.BytesIO(games)) as archive:
            entries = {name: archive.read(name) for name in archive.namelist()}
        self.assertEqual(len(entries), 2)
        for overlap in ([], list(entries)[:1], list(entries)):
            with self.subTest(overlap=overlap), tempfile.TemporaryDirectory() as tmp:
                folder = Path(tmp)
                snapshot = folder / 'sources.zip'
                with ZipFile(snapshot, 'w') as archive:
                    for name in overlap:
                        archive.writestr('aports/' + name, b'original')
                with patch.dict(system.__globals__, snapshot=lambda *_: snapshot):
                    system(folder)
                for name, body in entries.items():
                    self.assertEqual((folder / 'sources' / name).read_bytes(), b'original' if name in overlap else body)


if __name__ == '__main__':
    unittest.main()
