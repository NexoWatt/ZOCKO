"""Heroic native and Flatpak fixtures. No account data, installs or processes."""
import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import heroicgames as heroic


NATIVE = ["/usr/bin/heroic"]
FLATPAK = ["/usr/bin/flatpak", "run", heroic.FLATPAK]
EPIC = "legendaryConfig/legendary/installed.json"
GOG = "gog_store/installed.json"
AMAZON = "nile_config/nile/installed.json"


class HeroicTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.home = Path(work.name).resolve()
        self.root = self.home / ".config/heroic"
        self.flat = self.home / ".var/app" / heroic.FLATPAK / "config/heroic"
        self.game = self.home / "Games/Ein Spiel"
        self.game.mkdir(parents=True)
        for context in (patch.dict(os.environ, HOME=str(self.home), XDG_CONFIG_HOME=""),
                        patch.object(os, "uname", return_value=SimpleNamespace(machine="x86_64"))):
            context.start()
            self.addCleanup(context.stop)

    def write(self, name, data, root=None):
        path = (root or self.root) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data), encoding="utf-8")
        return path

    def test_installed_in_each_store_and_direct_launch(self):
        for root, client in ((self.root, NATIVE), (self.flat, FLATPAK)):
            self.write(EPIC, {"Sample_1": {"app_name": "Sample_1", "title": "Bühne",
                                            "install_path": str(self.game), "is_dlc": False,
                                            "executable": "ignored", "launch_parameters": "--foo"}}, root)
            self.write(GOG, {"installed": [{"appName": "123", "install_path": str(self.game)}]}, root)
            self.write("store_cache/gog_library.json",
                       {"games": [{"app_name": "123", "title": "Schach"},
                                  {"app_name": "456", "title": "Nicht installiert"}]}, root)
            self.write(AMAZON, [{"id": "test-87", "path": str(self.game)}], root)
            self.write("nile_config/nile/library.json",
                       [{"product": {"id": "test-87", "title": "Karussell"}},
                        {"product": {"id": "test-99", "title": "Nur im Konto"}}], root)
            result = heroic.games(client)
            self.assertEqual(len(result), 3)
            for key, entry in result.items():
                self.assertRegex(key, r"^heroic:[0-9a-f]{32}$")
                name, app, runner = {"GOG": ("Schach", "123", "gog"),
                                     "Amazon Games": ("Karussell", "test-87", "nile"),
                                     "Epic Games": ("Bühne", "Sample_1", "legendary")}[entry["store"]]
                self.assertEqual(entry, {"id": key, "name": name, "store": entry["store"]})
                self.assertEqual(heroic.command(client, key),
                                 [*client, f"heroic://launch?appName={app}&runner={runner}"])

    def test_selected_client_only_and_xdg(self):
        self.write(AMAZON, [{"id": "demo", "path": str(self.game)}], self.flat)
        self.assertEqual(heroic.games(NATIVE), {})
        self.assertEqual(heroic.games(None), {})
        self.assertEqual(len(heroic.games(FLATPAK)), 1)
        other = self.home / "other"
        self.write(GOG, {"installed": [{"appName": "170", "install_path": str(self.game)}]},
                   other / "heroic")
        with patch.dict(os.environ, XDG_CONFIG_HOME=str(other)):
            native = next(iter(heroic.games(NATIVE).values()))
            self.assertEqual((native["store"], native["name"]), ("GOG", self.game.name))
            self.assertEqual(next(iter(heroic.games(FLATPAK).values()))["store"], "Amazon Games")
        with patch.object(os, "uname", return_value=SimpleNamespace(machine="aarch64")):
            self.assertEqual(heroic.games(FLATPAK), {})

    def test_recheck_on_launch_and_opaque_ids(self):
        path = self.write(EPIC, {"Example": {"title": "Spiel", "install_path": str(self.game)}})
        key = next(iter(heroic.games(NATIVE)))
        for value in (None, {}, "legendary:Example", "heroic:Example", key + "?runner=gog",
                      "heroic://launch?appName=Example&runner=legendary", str(self.game)):
            with self.assertRaises(ValueError):
                heroic.command(NATIVE, value)
        for client in (None, FLATPAK):
            with self.assertRaises(FileNotFoundError):
                heroic.command(client, key)
        self.game.rmdir()
        with self.assertRaises(FileNotFoundError):
            heroic.command(NATIVE, key)
        self.game.mkdir()
        path.unlink()
        with self.assertRaises(FileNotFoundError):
            heroic.command(NATIVE, key)

    def test_api_lists_and_launches_only_current_opaque_games(self):
        # Reuse the loopback fixture, including its mocked launcher and isolated ROM folder.
        from test_launcher import LaunchTests
        import launcher

        service = LaunchTests()
        self.addCleanup(service.doCleanups)
        service.setUp()
        self.write(EPIC, {"PrivateStoreKey": {"title": "Bühne", "install_path": str(self.game),
                                              "executable": "/private/hidden/game.exe",
                                              "launch_parameters": "--hidden-option"}})
        with patch.object(launcher, "native_command",
                          side_effect=lambda app: NATIVE if app == "app_heroic" else None):
            code, response = service.call("api/apps")
            self.assertEqual(code, 200)
            for value in (str(self.home), "PrivateStoreKey", "/private/hidden", "game.exe", "--hidden-option"):
                self.assertNotIn(value, response.decode("utf-8"))
            items = json.loads(response)["heroicGames"]
            self.assertEqual(len(items), 1)
            key = items[0]["id"]
            self.assertRegex(key, r"^heroic:[a-f0-9]{32}$")
            self.assertEqual(items[0], {"name": "Bühne", "id": key, "store": "Epic Games"})
            for body in ({"id": "heroic:PrivateStoreKey"}, {"id": key, "path": str(self.game)},
                         {"id": "heroic://launch?appName=PrivateStoreKey&runner=legendary"}):
                self.assertEqual(service.call("api/launch", json.dumps(body))[0], 400)
            service.spawn.assert_not_called()
            body = json.dumps({"id": key})
            self.assertEqual(service.call("api/launch", body)[0], 200)
            service.spawn.assert_called_once_with([*NATIVE, "heroic://launch?appName=PrivateStoreKey&runner=legendary"])
            self.game.rmdir()
            service.s.next_launch = 0
            code, error = service.call("api/launch", body)
            self.assertEqual(code, 404)
            self.assertNotIn(str(self.home), error.decode("utf-8"))
            self.assertEqual(json.loads(service.call("api/apps")[1])["heroicGames"], [])
            service.spawn.assert_called_once()

    def test_invalid_records_are_excluded(self):
        game = {"install_path": str(self.game), "title": "Spiel"}
        self.write(EPIC, {"mismatch": dict(game, app_name="other"), "DLC": dict(game, is_dlc=True),
                          "lost": dict(game, is_installed=False), "empty": dict(game, title="   "),
                          "parent": dict(game, install_path=str(self.game / "../Ein Spiel")),
                          "relative": dict(game, install_path="relative"), "invalid": None,
                          "unprintable": dict(game, title="x\ny"), "key&runner=gog": game,
                          "foo/../x": game, "test?1": game, "x" * 129: game, "--test": game})
        self.write(GOG, {"installed": [dict(game, appName=[]), dict(game, appName="x"), None]})
        self.write(AMAZON, [{"id": "foo%20", "path": str(self.game)}, {}, {"id": "a", "path": []}])
        self.assertEqual(heroic.games(NATIVE), {})

    def test_unfinished_gog_installations_and_links_are_skipped(self):
        self.write(GOG, {"installed": [dict(appName="7", install_path=str(self.game))]})
        marker = self.game / ".gogdl-resume"
        marker.touch()
        self.assertEqual(heroic.games(NATIVE), {})
        marker.unlink()
        self.assertEqual(len(heroic.games(NATIVE)), 1)
        self.game.rmdir()
        self.game.symlink_to(self.home, target_is_directory=True)
        self.assertEqual(heroic.games(NATIVE), {})
        self.game.unlink()
        self.game.mkdir()
        actual = self.root / GOG
        other = actual.rename(actual.with_suffix(".other"))
        actual.symlink_to(other)
        self.assertEqual(heroic.games(NATIVE), {})
        actual.unlink()
        other.rename(actual)
        moved = self.root.rename(self.root.with_name("real"))
        self.root.symlink_to(moved, target_is_directory=True)
        self.assertEqual(heroic.games(NATIVE), {})

    def test_bounded_reads_and_unavailable_store_isolated(self):
        path = self.write(EPIC, {})
        self.write(AMAZON, [{"id": "blue", "path": str(self.game)}])
        for content in (b"\xff", b"[]", b"{", b"[" * 1200 + b"]" * 1200):
            path.write_bytes(content)
            self.assertEqual(len(heroic.games(NATIVE)), 1)
        with path.open("wb") as file:
            file.truncate(heroic.MAX_BYTES + 1)
        self.assertEqual(len(heroic.games(NATIVE)), 1)
        path.unlink()
        os.mkfifo(path)
        self.assertEqual(len(heroic.games(NATIVE)), 1)
        with patch.object(heroic, "MAX_GAMES", 1):
            self.write(AMAZON, [{"id": key, "path": str(self.game)} for key in ("first", "second")])
            self.assertEqual(len(heroic.games(NATIVE)), 1)


if __name__ == "__main__":
    unittest.main()
