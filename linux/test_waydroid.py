"""Local Waydroid provider with a simulated CLI and real loopback requests."""
import json
import os
import subprocess
import unittest
from unittest.mock import patch

import launcher


CLIENT = "/usr/bin/waydroid"
EMPTY = {"androidGames": [], "androidClients": [], "androidRuntime": False}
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
            self.assertEqual(launcher.waydroid_inventory(None), EMPTY)
            run.assert_not_called()
            for state in ("Session: STOPPED\n", "Session: RUNNING\nContainer: STOPPED\n",
                          "Session: STOPPED\nContainer: RUNNING\n", "", RUNNING.replace("RUNNING", "FROZEN")):
                run.return_value.stdout = state.encode()
                self.assertEqual(launcher.waydroid_inventory(CLIENT), EMPTY)
            self.assertTrue(all(call.args[0] == [CLIENT, "status"] for call in run.call_args_list))
            for error in (OSError(), subprocess.TimeoutExpired(CLIENT, 1.5),
                          subprocess.CalledProcessError(1, CLIENT)):
                run.side_effect = error
                self.assertEqual(launcher.waydroid_inventory(CLIENT), EMPTY)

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
            self.assertEqual(json.loads(body)["androidClients"], [])
            self.assertTrue(json.loads(body)["androidRuntime"])
            self.assertFalse(json.loads(body)["androidAppsEnabled"])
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

    def test_play_and_media_share_scan_with_games(self):
        from test_launcher import LaunchTests
        server = LaunchTests()
        self.addCleanup(server.doCleanups)
        server.setUp()
        clients = {"com.android.vending": "Google Play"}
        clients.update({a["mediaPackage"]: a["name"] for a in launcher.APPS.values() if a.get("mediaPackage")})
        self.assertTrue({"com.google.android.youtube", "com.netflix.mediaclient",
                         "com.disney.disneyplus", "com.amazon.avod.thirdpartyclient"} <= clients.keys())
        records = "".join(f"Name: Private label\npackageName: {package}\n"
                          "categories: android.intent.category.LAUNCHER\n" for package in clients)
        apps = LIST + records * 2

        def fake_cli(argv, **kwargs):
            return subprocess.CompletedProcess(argv, 0, (RUNNING if argv[-1] == "status" else apps).encode())

        with patch.object(launcher, "executable", side_effect=lambda *args: CLIENT if args == ("waydroid",) else None), \
                patch.object(launcher, "hardware_info", return_value={"arch": "x86_64"}), \
                patch.object(launcher.subprocess, "run", side_effect=fake_cli) as cli:
            status, body = server.call("api/apps")
            self.assertEqual(status, 200)
            self.assertEqual([call.args[0] for call in cli.call_args_list],
                             [[CLIENT, "status"], [CLIENT, "app", "list"]])
            self.assertEqual(json.loads(body)["androidGames"], [{"id": "waydroid:com.unciv.app", "name": "Unciv"}])
            self.assertCountEqual(json.loads(body)["androidClients"], [
                {"id": "waydroid:" + package, "name": name} for package, name in clients.items()])
            self.assertNotIn(b"Private", body)
            self.assertNotIn(b"com.private.other", body)

            def launch(package):
                return server.call("api/launch", json.dumps({"id": "waydroid:" + package}))[0]

            for package in ("com.android.vending?foo", "com.android.vending\n", "com.android.vending.shadow",
                            "com.google.android.youtube --extra", "com.private.other"):
                self.assertEqual(launch(package), 400)
            self.assertEqual(cli.call_count, 2)
            for package in clients:
                self.assertEqual(launch(package), 200)
                server.spawn.assert_called_once_with([CLIENT, "app", "launch", package])
                server.s.next_launch = 0
                server.spawn.reset_mock()
            apps = records.replace("category.LAUNCHER", "category.DEFAULT")
            for package in clients:
                self.assertEqual(launch(package), 404)
            cli.reset_mock()
            with patch.dict(os.environ, {"WAYLAND_DISPLAY": ""}):
                data = json.loads(server.call("api/apps")[1])
                self.assertEqual(data["androidClients"], [])
                self.assertFalse(data["androidRuntime"])
                self.assertEqual(server.call("api/android-apps", '{"enabled":true}')[0], 503)
                self.assertEqual(launch("com.android.vending"), 404)
            cli.assert_not_called()
            server.spawn.assert_not_called()

    def test_explicit_opt_in_and_session_only_app_ids(self):
        from test_launcher import LaunchTests
        server = LaunchTests()
        self.addCleanup(server.doCleanups)
        server.setUp()
        off = {"ok": True, "enabled": False, "apps": []}

        def scan(request="{}", expected=200):
            status, body = server.call("api/android-apps", request)
            self.assertEqual(status, expected)
            self.assertNotIn(b"com.private", body)
            self.assertNotIn(b"waydroid:", body)
            return json.loads(body)

        def launch(key):
            return server.call("api/launch", json.dumps({"id": "wayapp:" + key}))[0]

        record = "Name: {}\npackageName: {}\ncategories: android.intent.category.LAUNCHER\n"
        apps = LIST + record.format("YouTube guest", "com.google.android.youtube")
        apps += record.format("App\u202e\u0000  2", "local.example.music")
        apps += record.format("com.private.test", "com.private.test")
        for invalid in ("", "com.private.other --arg", "com.android.vending", "com.android.settings",
                        "org.zocko.launcher", "com.google.android.packageinstaller", "a..b", ".a.b",
                        "intent://myapp", "com.bad\npackageName: another.bad", "x." + "a" * 255):
            apps += record.format("Forbidden", invalid)

        def fake_cli(argv, **kwargs):
            return subprocess.CompletedProcess(argv, 0, (RUNNING if argv[-1] == "status" else apps).encode())

        with patch.object(launcher, "executable", side_effect=lambda *args: CLIENT if args == ("waydroid",) else None), \
                patch.object(launcher, "hardware_info", return_value={"arch": "arm64"}), \
                patch.object(launcher.subprocess, "run", side_effect=fake_cli) as cli:
            for invalid in ('[]', 'null', '{"enabled":"true"}', '{"enabled":1}', '{"enabled":null}',
                            '{"enabled":false,"enabled":true}', '{"enabled":true,"name":"x"}'):
                scan(invalid, 400)
            self.assertEqual(server.call("api/android-apps", '{"enabled":true}', {"Origin": "https://example.org"})[0], 403)
            self.assertEqual(scan(), off)
            self.assertEqual(launch("com.private.other"), 404)
            cli.assert_not_called()
            result = scan('{"enabled":true}')
            self.assertTrue(result["enabled"])
            rows = {a["name"]: a for a in result["apps"]}
            self.assertCountEqual(rows, ["Private app", "Unciv", "YouTube", "App 2", "Android-App"])
            self.assertEqual(len(result["apps"]), len(rows))
            self.assertTrue(rows["Unciv"]["game"])
            self.assertTrue(rows["YouTube"]["stream"])
            self.assertEqual(rows["YouTube"]["service"], "media_youtube")
            for row in rows.values():
                self.assertRegex(row["id"], r"^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$")
            self.assertEqual(scan(), result)
            public = server.call("api/apps")[1]
            self.assertTrue(json.loads(public)["androidAppsEnabled"])
            self.assertNotIn(b"Private app", public)
            self.assertNotIn(b"com.private", public)
            key = rows["Private app"]["id"]
            self.assertNotIn(key.encode(), public)
            for invalid in (key + "\n", key + ";echo", "com.private.other", "waydroid:com.private.other"):
                self.assertEqual(launch(invalid), 404)
            server.spawn.assert_not_called()
            self.assertEqual(launch(key), 200)
            server.spawn.assert_called_once_with([CLIENT, "app", "launch", "com.private.other"])
            server.s.next_launch = 0
            apps = LIST.replace("com.private.other", "com.private.renamed")
            self.assertEqual(launch(key), 404)
            apps = LIST
            self.assertEqual(launch(key), 404)
            new = next(a["id"] for a in scan()["apps"] if a["name"] == "Private app")
            self.assertNotEqual(key, new)
            cli.reset_mock()
            self.assertEqual(scan('{"enabled":false}'), off)
            self.assertEqual(scan(), off)
            self.assertEqual(launch(new), 404)
            cli.assert_not_called()
            self.assertNotIn(new, [a["id"] for a in scan('{"enabled":true}')["apps"]])
            apps = ""
            self.assertFalse(scan("{}", 503)["enabled"])
            self.assertEqual(scan(), off)
            server.spawn.assert_called_once()


if __name__ == "__main__":
    unittest.main()
