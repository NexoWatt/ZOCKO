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
import boost
import game_sessions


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
            send.assert_called_once_with("steam://install/1815780",tv=False)
            self.assertTrue(game.forward(["client","-applaunch","1815780"]))
            send.assert_called_with("steam://run/1815780",installed_id="1815780")

    def test_pi_tv_client_and_uri_handoffs(self):
        prefix=[arm_steam.BWRAP,"--die-with-parent","--clearenv","--",
                *arm_steam._entry("/home/zocko/"+arm_steam.STEAM)]
        with patch.dict(os.environ,ZOCKO_SESSION="1",DISPLAY=":0",XDG_SESSION_TYPE="x11"), \
                patch.object(os,"uname") as platform, patch.object(boost,"pi5",return_value=True) as pi, \
                patch.object(game_sessions,"_arm_steam",None), patch.object(arm_steam,"_send") as send:
            platform.return_value.machine="aarch64"
            for tail, cold, uri, tv in (
                    ([game.ui_flag(prefix)],["-gamepadui"],"steam://open/bigpicture",False),
                    (["steam://install/42"],["-gamepadui","steam://install/42"],"steam://install/42",True),
                    (["steam://store/42"],["-gamepadui","steam://store/42"],"steam://store/42",True),
                    (["-applaunch","42"],["-applaunch","42"],"steam://run/42",False)):
                for running in (True,False):
                    with self.subTest(tail=tail,running=running):
                        send.reset_mock()
                        send.return_value=running
                        argv=game.prepare_uri(prefix+tail)
                        self.assertEqual(game.forward(argv),running)
                        self.assertEqual(argv,prefix+cold)
                        send.assert_called_once()
                        self.assertEqual(send.call_args.args,(uri,))
                        self.assertIs(send.call_args.kwargs.get("tv",False),tv)
            send.reset_mock()
            for request in ("steam://install/42\nsteam -exitsteam","steam://run/42","steam://store/0"):
                with self.assertRaises(ValueError):
                    game.forward(game.prepare_uri(prefix+[request]))
            send.assert_not_called()
            for override in (dict(ZOCKO_SESSION="0"),dict(DISPLAY=":3"),dict(XDG_SESSION_TYPE="wayland")):
                with patch.dict(os.environ,override):
                    argv=prefix+[game.ui_flag(prefix)]
                    self.assertFalse(game.forward(argv))
                    self.assertEqual(argv,prefix+["-bigpicture"])
            pi.return_value=False
            argv=game.prepare_uri(prefix+["steam://store/42"])
            self.assertFalse(game.forward(argv))
            self.assertEqual(argv,prefix+["steam://store/42"])
            send.assert_called_with("steam://store/42",tv=False)
            pi.return_value=True
            platform.return_value.machine="x86_64"
            client=["/usr/bin/flatpak","run","--user","com.valvesoftware.Steam"]
            flatpak=client+[game.ui_flag(client)]
            send.reset_mock()
            self.assertFalse(game.forward(flatpak))
            self.assertEqual(flatpak[-1],"-bigpicture")
            send.assert_not_called()

    def test_big_picture_reuses_arm_client_and_blocks_duplicate_during_updates(self):
        argv=["client","-bigpicture"]
        with patch.object(arm_steam,"open_big_picture",return_value=False) as send, \
                patch.object(game_sessions,"_arm_steam",None), patch.object(os,"uname") as platform:
            platform.return_value.machine="x86_64"
            self.assertFalse(game.forward(argv))
            send.assert_not_called()
            platform.return_value.machine="aarch64"
            self.assertFalse(game.forward(argv))
            client=Mock()
            client.poll.return_value=None
            game_sessions.remember_steam(client)
            self.assertRaisesRegex(ValueError,"läuft bereits",game.forward,argv)
            with patch.object(arm_steam,"forward_uri",return_value=False):
                self.assertRaisesRegex(ValueError,"läuft bereits",game.forward,["client","-applaunch","42"])
            send.return_value=True
            self.assertTrue(game.forward(argv))
            send.assert_called_with()
            send.return_value=False
            client.poll.return_value=0
            self.assertFalse(game.forward(argv))


if __name__=="__main__":
    unittest.main()
