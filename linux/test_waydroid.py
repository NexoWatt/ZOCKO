"""Local Waydroid provider with a simulated CLI and real loopback requests."""
import json
import os
import subprocess
import unittest
from unittest.mock import patch

import launcher


CLIENT = "/usr/bin/waydroid"
RUNNING = "Session:\tRUNNING\nContainer:\tRUNNING\nSession user:\tPrivate(1000)\n"
LIST = """Name: <Untrusted Label>
packageName: com.unciv.app
categories:
    android.intent.category.DEFAULT
    android.intent.category.LAUNCHER
Name: Another entry
packageName: com.unciv.app
categories: android.intent.category.LAUNCHER
Name: Missing launcher
packageName: com.supercell.clashroyale
categories:
    android.intent.category.DEFAULT
Name: Private app
packageName: com.private.other
categories:
    android.intent.category.LAUNCHER
"""


@patch.dict(os.environ, {"WAYLAND_DISPLAY": "wayland-0"})
class WaydroidTests(unittest.TestCase):
    def test_only_running_wayland_sessions(self):
        with patch.object(launcher.subprocess, "run") as run:
            with patch.dict(os.environ, {"WAYLAND_DISPLAY": ""}), patch.object(launcher, "executable") as find:
                self.assertIsNone(launcher.waydroid_client())
                find.assert_not_called()
            self.assertEqual(launcher.waydroid_games(None), [])
            run.assert_not_called()
            for state in ("Session: STOPPED\n", "Session: RUNNING\nContainer: STOPPED\n",
                          "Session: STOPPED\nContainer: RUNNING\n", "", RUNNING.replace("RUNNING", "FROZEN")):
                run.return_value.stdout = state.encode()
                self.assertEqual(launcher.waydroid_games(CLIENT), [])
            self.assertTrue(all(call.args[0] == [CLIENT, "status"] for call in run.call_args_list))
            for error in (OSError(), subprocess.TimeoutExpired(CLIENT, 1.5),
                          subprocess.CalledProcessError(1, CLIENT)):
                run.side_effect = error
                self.assertEqual(launcher.waydroid_games(CLIENT), [])

    def test_inventory_and_revalidated_launch(self):
        from test_launcher import LaunchTests
        server = LaunchTests()
        self.addCleanup(server.doCleanups)
        server.setUp()
        apps = LIST

        def fake_cli(argv, **kwargs):
            self.assertIn(argv, ([CLIENT, "status"], [CLIENT, "app", "list"]))
            self.assertGreater(kwargs["timeout"], 0)
            return subprocess.CompletedProcess(argv, 0, (RUNNING if argv[-1] == "status" else apps).encode())

        with patch.object(launcher, "executable", side_effect=lambda *args: CLIENT if args == ("waydroid",) else None), \
                patch.object(launcher, "hardware_info", return_value={"arch": "arm64"}), \
                patch.object(launcher.subprocess, "run", side_effect=fake_cli):
            status, body = server.call("api/apps")
            self.assertEqual(status, 200)
            self.assertEqual(json.loads(body)["androidGames"], [{"id": "waydroid:com.unciv.app", "name": "Unciv"}])
            self.assertNotIn(b"Private", body)
            self.assertNotIn(b"Untrusted Label", body)
            for package in ("com.private.other", "com.unciv.app --extra", "intent:", "", "com.unciv.app\n"):
                self.assertEqual(server.call("api/launch", json.dumps({"id": "waydroid:" + package}))[0], 400)
            server.spawn.assert_not_called()
            request = json.dumps({"id": "waydroid:com.unciv.app"})
            self.assertEqual(server.call("api/launch", request)[0], 200)
            server.spawn.assert_called_once_with([CLIENT, "app", "launch", "com.unciv.app"])
            server.s.next_launch = 0
            apps = ""
            self.assertEqual(server.call("api/launch", request)[0], 404)
            server.spawn.assert_called_once()


if __name__ == "__main__":
    unittest.main()
