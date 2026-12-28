"""Steam requests are built from fixed verbs and bounded game IDs only."""
from datetime import date
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"menu"))
import steam_game as game
import arm_steam


class Game(unittest.TestCase):
    def setUp(self):
        self.launcher=Mock()
        self.launcher.steam_id.side_effect=game.steam_requirements.valid
        self.launcher.native_command.return_value=["/usr/bin/steam"]
        self.launcher.steam_games.return_value={}
        self.request={"action":"install","id":"1815780","confirm":"yes"}
        self.read=self.enterContext(patch.object(game.steam_requirements,"read"))
        self.read.return_value=dict(free=True,date=date.today().isoformat())

    def test_strict_request(self):
        for extra in (dict(id="1 -silent"),dict(id="steam://run/1"),dict(id="1/2"),dict(id=123),
                      dict(action="play"),dict(confirm=True),dict(url="https://example.org")):
            self.assertRaises(ValueError,game.command,self.launcher,dict(self.request,**extra))
        self.read.assert_not_called()
        self.assertEqual(game.command(self.launcher,self.request),["/usr/bin/steam","steam://install/1815780"])
        self.assertEqual(game.command(self.launcher,dict(self.request,action="store")),
                         ["/usr/bin/steam","steam://store/1815780"])
        self.launcher.steam_games.return_value={"steam:1815780":{}}
        self.assertRaises(ValueError,game.command,self.launcher,self.request)
        self.launcher.native_command.return_value=None
        self.assertRaises(ValueError,game.command,self.launcher,dict(self.request,action="store"))

    def test_no_unknown_free_status(self):
        for verdict in (None, {}, dict(free=True,date="2024-01-01"),dict(free=1,date=date.today().isoformat()),
                        dict(free=False,date=date.today().isoformat())):
            self.read.return_value=verdict
            self.assertRaises(ValueError,game.command,self.launcher,self.request)

    def test_forwarding(self):
        with patch.object(arm_steam,"forward_uri",return_value=True,create=True) as send,patch.object(os,"uname") as platform:
            platform.return_value.machine="x86_64"
            self.assertFalse(game.forward(["client","steam://install/1815780"]))
            send.assert_not_called()
            platform.return_value.machine="aarch64"
            self.assertTrue(game.forward(["client","steam://install/1815780"]))
            send.assert_called_once_with("steam://install/1815780")
            self.assertTrue(game.forward(["client","-applaunch","1815780"]))
            send.assert_called_with("steam://run/1815780",installed_id="1815780")


if __name__=="__main__":
    unittest.main()
