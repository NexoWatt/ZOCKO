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
    def test_vaapi_recipe_offline(self):
        helpers = runpy.run_path(str(HERE.parent / 'os/sources.py'))
        revision = 'eae0c5eddcb26fa25049881c0e2a22286d384889'
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            snapshot = folder / 'sources.zip'
            with ZipFile(snapshot, 'w'):
                pass
            with patch.dict(system.__globals__, snapshot=lambda *_: snapshot):
                system(folder)
            package = ('libva-utils', 'community', revision, '')
            get_recipe = helpers['get_recipe']
            with patch.dict(get_recipe.__globals__, urlopen=lambda *_a, **_kw: self.fail('unexpected download')):
                _, items = get_recipe(folder/'sources', package)
                self.assertIn('libva-utils', helpers['NOTICES'])
                self.assertEqual([r[2] for r in items], ['libva-utils-2.24.0.tar.gz'])
                self.assertEqual(items[0][3], '299add13d11354d443422dfe7538d29290339ac3368849c544248b542da442f3'
                                              'a8b6fb50c0beb9b2d5c7f947510e1c480ec0bd99ce869c2ea80a45c3bb800f06')
                with self.assertRaises(ValueError):
                    get_recipe(folder/'sources', ('libva-utils', 'main', revision, ''))

    def test_real_game_recipes_in_source_kit(self):
        get_recipe = runpy.run_path(str(HERE.parent / 'os/sources.py'))['get_recipe']
        games = base64.b64decode((HERE / 'alpine-games.b64').read_bytes())
        with ZipFile(io.BytesIO(games)) as archive, tempfile.TemporaryDirectory() as tmp:
            for file in archive.namelist():
                origin, revision = file.removesuffix('.tar.gz').split('--')
                target = Path(tmp) / file
                target.write_bytes(archive.read(file))
                path, items = get_recipe(Path(tmp), (origin, "main", revision, ""))
                self.assertEqual(path, target)
                if origin == 'alpine-keys':
                    self.assertEqual(items, [])
                    with self.assertRaises(ValueError):
                        get_recipe(Path(tmp), (origin, "community", revision, ""))

    def test_arm_flatpak_recipe(self):
        get_recipe = runpy.run_path(str(HERE.parent / 'os/sources.py'))['get_recipe']
        revision = "5d916651b9d6cc8d0866cafd8cf0c3722e6af4a9"
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            snapshot = folder / 'sources.zip'
            with ZipFile(snapshot, 'w'):
                pass
            with patch.dict(system.__globals__, snapshot=lambda *_: snapshot):
                system(folder)
            _, items = get_recipe(folder/'sources', ('onetbb', 'community', revision, ""))
            self.assertEqual([row[2] for row in items], ['tbb-2023.2.0.tar.gz'])
            with self.assertRaises(ValueError):
                get_recipe(folder/'sources', ('onetbb', 'main', revision, ""))

    def test_exact_wireless_recipe_offline(self):
        get_recipe = runpy.run_path(str(HERE.parent / 'os/sources.py'))['get_recipe']
        revision = "a035abb86237303106f41c29c843288e1a2466d4"
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            snapshot = folder / 'sources.zip'
            with ZipFile(snapshot, 'w'):
                pass
            with patch.dict(system.__globals__, snapshot=lambda *_: snapshot):
                system(folder)
            with patch.dict(get_recipe.__globals__, urlopen=lambda *_a, **_kw: self.fail("unexpected download")):
                _, items = get_recipe(folder/'sources', ('iw', 'main', revision, ""))
            self.assertEqual([row[2] for row in items], ['iw-6.17.tar.xz'])
            with self.assertRaises(ValueError):
                get_recipe(folder/'sources', ('iw', 'community', revision, ""))

    def test_musl_revision_offline(self):
        get_recipe = runpy.run_path(str(HERE.parent / 'os/sources.py'))['get_recipe']
        revision = 'f38c79623bcab99467ca6e99bc76a85f6bdd0ba7'
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            snapshot = folder / 'sources.zip'
            with ZipFile(snapshot, 'w'):
                pass
            with patch.dict(system.__globals__, snapshot=lambda *_: snapshot):
                system(folder)
            with patch.dict(get_recipe.__globals__, urlopen=lambda *_a, **_kw: self.fail("unexpected download")):
                _, items = get_recipe(folder/'sources', ('musl', 'main', revision, ""))
            self.assertEqual([row[2] for row in items], ['musl-1.2.6.tar.gz'])
            with self.assertRaises(ValueError):
                get_recipe(folder/'sources', ('musl', 'community', revision, ""))

    def test_sqlite_revision_offline(self):
        get_recipe = runpy.run_path(str(HERE.parent / 'os/sources.py'))['get_recipe']
        revision = 'eb623da36d9671a3ad661a25d452ce217787c614'
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            snapshot = folder / 'sources.zip'
            with ZipFile(snapshot, 'w'):
                pass
            with patch.dict(system.__globals__, snapshot=lambda *_: snapshot):
                system(folder)
            with patch.dict(get_recipe.__globals__, urlopen=lambda *_a, **_kw: self.fail("unexpected download")):
                _, items = get_recipe(folder/'sources', ('sqlite', 'main', revision, ""))
            self.assertEqual([row[2] for row in items], ['sqlite-autoconf-3540100.tar.gz', 'sqlite-src-3540100.zip'])
            with self.assertRaises(ValueError):
                get_recipe(folder/'sources', ('sqlite', 'community', revision, ""))

    def test_premium_recipes_offline(self):
        helpers = runpy.run_path(str(HERE.parent / 'os/sources.py'))
        get_recipe = helpers['get_recipe']
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            snapshot = folder / 'sources.zip'
            with ZipFile(snapshot, 'w'):
                pass
            with patch.dict(system.__globals__, snapshot=lambda *_: snapshot):
                system(folder)
            with patch.dict(get_recipe.__globals__, urlopen=lambda *_a, **_kw: self.fail("unexpected download")):
                for package, section, revision, version in (
                    ('libqrencode', 'community', '8a658ab8b9cce9bb9194a558afa19bed43df0118', '4.1.1'),
                    ('libseccomp', 'main', '1873f25f664d77b27f5fec97e36e735d41821b31', '2.6.2'),
                ):
                    _, items = get_recipe(folder/'sources', (package, section, revision, ""))
                    self.assertEqual([row[2] for row in items], [f'{package}-{version}.tar.gz'])
                    self.assertIn(package, helpers['BUNDLED_SOURCES'])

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
