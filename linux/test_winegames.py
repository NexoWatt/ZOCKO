"""Wine actions with fake PE headers and mocked desktop programs. No installation."""
import http.client
import json
import os
from pathlib import Path
import subprocess
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

import launcher
from winegames import WineGames


def exe(folder, name="Spiel.exe", arch=0x8664, flags=2):
    folder.mkdir(parents=True, exist_ok=True)
    file = folder / name
    # Inert, truncated header fixture. Never passed to a real executable.
    file.write_bytes(b"MZ" + bytes(58) + bytes([64, 0, 0, 0]) + b"PE\0\0" +
                     arch.to_bytes(2, "little") + bytes(16) + flags.to_bytes(2, "little"))
    return file


class WineGameTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.game = exe(self.home, "Spiel & Spaß.EXE")
        self.tools = {"wine", "zenity"}
        self.setup_patch(patch.dict(os.environ, HOME=tmp.name, XDG_CONFIG_HOME=str(self.home / ".config"),
                                    WINEPREFIX="/tmp/unused", WINEARCH="win32"))
        self.machine = self.setup_patch(patch.object(launcher, "hardware_info", return_value={"arch": "x86_64"}))
        self.setup_patch(patch.object(launcher, "executable", side_effect=lambda *names:
                                      next(("/usr/bin/" + name for name in names if name in self.tools), None)))
        self.dialog = self.setup_patch(patch.object(subprocess, "run"))
        self.spawn = self.setup_patch(patch.object(subprocess, "Popen"))
        self.spawn.return_value.wait.return_value = 0
        self.wine = WineGames(launcher)

    def setup_patch(self, patcher):
        result = patcher.start()
        self.addCleanup(patcher.stop)
        return result

    @staticmethod
    def answer(value="", code=0):
        return subprocess.CompletedProcess([], code, stdout=os.fsencode(value) + b"\n")

    def wait(self):
        deadline = time.monotonic() + 2
        while self.wine.status()["busy"] and time.monotonic() < deadline:
            time.sleep(.005)
        state = self.wine.status()
        self.assertFalse(state["busy"])
        return state

    def request(self, cmd, path=None, fail=False):
        if path is not None:
            self.dialog.side_effect = [self.answer(path), self.answer()]
        self.wine.next_start = 0
        self.wine.start(cmd)
        result = self.wait()
        self.assertEqual(bool(result["error"]), fail, result)
        self.assertNotIn(str(self.home), json.dumps(result))
        return result

    def test_portable_persistence_play_and_forget(self):
        state = self.request("portable", self.game)
        row, = state["games"]
        self.assertTrue(row["ready"])
        self.assertEqual(row["name"], "Spiel & Spaß")
        self.assertRegex(row["id"], r"^wine:[a-f0-9]{32}$")
        self.assertEqual(self.wine.config.stat().st_mode & 0o777, 0o600)
        launch = self.spawn.call_args
        self.assertEqual(launch.args[0], ["/usr/bin/wine", str(self.game)])
        self.assertEqual(launch.kwargs["cwd"], str(self.home))
        prefix = self.home / "ZOCKO" / "Wine" / row["id"][5:]
        self.assertEqual(launch.kwargs["env"]["WINEPREFIX"], str(prefix))
        self.assertNotIn("WINEARCH", launch.kwargs["env"])
        self.assertFalse(launch.kwargs.get("shell"))
        self.wine = WineGames(launcher)
        self.assertEqual(self.wine.status()["games"], [row])
        self.tools.remove("zenity")
        self.request("play:" + row["id"])
        self.assertEqual(self.spawn.call_count, 2)
        self.assertEqual(self.dialog.call_count, 2)
        self.tools.remove("wine")
        self.assertFalse(self.wine.status()["games"][0]["ready"])
        self.assertEqual(self.request("forget:" + row["id"])["games"], [])
        self.assertTrue(prefix.exists() and self.game.exists())
        self.assertFalse(WineGames(launcher).status()["games"])

    def test_installer_select_and_play(self):
        self.tools = {"wine64", "kdialog"}
        row, = self.request("install", exe(self.home, "setup.exe", arch=0x14c))["games"]
        self.assertFalse(row["ready"])
        self.assertIn("--getopenfilename", self.dialog.call_args_list[0].args[0])
        self.assertIn("--warningcontinuecancel", self.dialog.call_args_list[1].args[0])
        prefix = Path(self.spawn.call_args.kwargs["env"]["WINEPREFIX"])
        target = exe(prefix / "drive_c" / "Program Files" / "Rennen", "Rennen.exe")
        self.wine = WineGames(launcher)
        key = row["id"]
        with self.assertRaises(ValueError):
            self.wine.start("play:" + key)
        self.request("select:" + key, self.game, fail=True)
        status = self.request("select:" + key, target)
        self.assertEqual(status["games"], [{"id": key, "name": "Rennen", "ready": True}])
        self.assertEqual(self.spawn.call_count, 1)
        self.wine = WineGames(launcher)
        self.request("play:" + key)
        self.assertEqual(self.spawn.call_args.args[0], ["/usr/bin/wine64", str(target)])
        self.assertEqual(self.spawn.call_args.kwargs["env"]["WINEPREFIX"], str(prefix))
        self.request("portable", self.game)
        self.assertNotEqual(self.spawn.call_args.kwargs["env"]["WINEPREFIX"], str(prefix))

    def test_cancel_timeout_and_bad_files(self):
        self.dialog.side_effect = [self.answer(code=1)]
        self.request("install")
        self.dialog.side_effect = [self.answer(self.game), self.answer(code=1)]
        self.request("portable")
        self.dialog.side_effect = subprocess.TimeoutExpired("zenity", 300)
        self.request("install", fail=True)
        bad = self.home / "Falsch.exe"
        bad.write_text("text")
        link = self.home / "link.exe"
        link.symlink_to(self.game)
        folder = self.home / "link"
        folder.symlink_to(self.home)
        pipe = self.home / "pipe.exe"
        os.mkfifo(pipe)
        for path in (bad, link, folder / self.game.name, pipe, "../Spiel.exe", "Datei.exe",
                     exe(self.home, "ARM.exe", arch=0xaa64), exe(self.home, "DLL.exe", flags=0x2002),
                     exe(self.home, "sonst.sh")):
            self.request("portable", path, fail=True)
        self.spawn.assert_not_called()
        self.assertFalse(self.wine.config.exists())
        self.assertFalse(self.wine.root.exists())

    def test_replaced_game_prefix_and_index(self):
        key = self.request("portable", self.game)["games"][0]["id"]
        self.spawn.reset_mock()
        self.game.write_bytes(self.game.read_bytes() + b"updated")
        self.assertFalse(self.request("play:" + key, fail=True)["games"][0]["ready"])
        self.assertTrue(self.request("select:" + key, self.game)["games"][0]["ready"])
        prefix = self.wine.root / key[5:]
        prefix.rmdir()
        prefix.symlink_to(self.home)
        self.request("play:" + key, fail=True)
        self.spawn.assert_not_called()
        config = self.wine.config
        config.write_text('{"../../etc/passwd": {}}')
        self.wine = WineGames(launcher)
        self.assertTrue(self.wine.status()["error"])
        with self.assertRaises(ValueError):
            self.wine.start("portable")
        config.unlink()
        config.symlink_to(self.game)
        self.assertTrue(WineGames(launcher).status()["error"])

    def test_strict_actions_eligibility_and_errors(self):
        for request in ("", "play:../../x", "play:wine:" + "a" * 32, "install:cmd", "select:portable",
                        "portable:/tmp/test.exe", None, {}, "forget:wine:abc"):
            with self.assertRaises(ValueError):
                self.wine.start(request)
        self.machine.return_value = {"arch": "arm64"}
        with self.assertRaises(ValueError):
            self.wine.start("install")
        self.machine.return_value = {"arch": "x86_64"}
        with patch.object(os, "geteuid", return_value=0), self.assertRaises(ValueError):
            self.wine.start("portable")
        for self.tools in ({"zenity"}, {"wine"}):
            with self.assertRaises(ValueError):
                self.wine.start("install")
        self.dialog.assert_not_called()
        self.spawn.assert_not_called()
        self.tools = {"wine", "zenity"}
        self.spawn.return_value.wait.return_value = 1
        self.assertIn("Installer", self.request("install", self.game, fail=True)["error"])

    def test_busy_and_changed_selection(self):
        block = threading.Event()

        def run(*args, **kwargs):
            if self.dialog.call_count == 1:
                return self.answer(self.game)
            block.wait(timeout=2)
            self.game.write_bytes(self.game.read_bytes() + b"change")
            return self.answer()

        self.dialog.side_effect = run
        try:
            self.assertTrue(self.wine.start("portable")["busy"])
            self.wine.next_start = 0
            with self.assertRaises(ValueError):
                self.wine.start("portable")
        finally:
            block.set()
        self.assertTrue(self.wait()["error"])
        self.spawn.assert_not_called()

    def test_api_uses_ids_and_never_accepts_or_exposes_paths(self):
        server = launcher.Server(self.home, 0, config=self.home / "sd.json")
        self.addCleanup(server.server_close)
        threading.Thread(target=server.serve_forever, kwargs={"poll_interval": .01}, daemon=True).start()
        self.addCleanup(server.shutdown)
        self.wine = server.wine

        def call(data=None, endpoint="api/wine", origin=server.origin, code=200):
            connection = http.client.HTTPConnection(*server.server_address, timeout=2)
            try:
                connection.request("POST" if data else "GET", server.session + endpoint,
                                   json.dumps(data) if data else None,
                                   {"Content-Type": "application/json", "Origin": origin})
                response = connection.getresponse()
                self.assertEqual(response.status, code)
                result = json.loads(response.read())
                self.assertNotIn(str(self.home), json.dumps(result))
                return result
            finally:
                connection.close()

        call({"action": "portable"}, origin="https://example.net", code=403)
        call({"action": "install", "path": str(self.game)}, code=400)
        call({"action": "play:" + str(self.game)}, code=400)
        self.dialog.assert_not_called()
        self.dialog.side_effect = [self.answer(self.game), self.answer()]
        self.assertTrue(call({"action": "portable"})["ok"])
        self.wait()
        row, = call()["games"]
        self.assertTrue(row["ready"])
        with patch.object(launcher, "ROM_HOME", self.home / "ROMs"):
            self.assertEqual(call(endpoint="api/apps")["wineGames"], [row])
        self.wine.next_start = 0
        call({"action": "play:" + row["id"]})
        self.assertFalse(self.wait()["error"])
        self.assertEqual(self.spawn.call_count, 2)
