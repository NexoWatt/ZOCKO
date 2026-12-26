"""PC setup tests. Never call a package manager or a desktop client."""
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
import pcsetup


class SetupTests(unittest.TestCase):
    def setUp(self):
        def replace(obj, name, **kwargs):
            context = patch.object(obj, name, **kwargs)
            self.addCleanup(context.stop)
            return context.start()

        self.uid = replace(os, "getuid", return_value=1000)
        self.euid = replace(os, "geteuid", return_value=1000)
        self.hardware = replace(launcher, "hardware_info", return_value={"arch": "x86_64"})
        self.clients = {}
        self.programs = set()
        self.system = {pcsetup.APT, pcsetup.PKEXEC}
        replace(launcher, "native_command", side_effect=self.clients.get)
        replace(launcher, "executable",
                side_effect=lambda *keys: next((k for k in keys if k in self.programs), None))
        replace(pcsetup, "system_tool", side_effect=self.system.__contains__)
        self.release = replace(Path, "read_text", return_value='ID="debian"\n')
        self.query = replace(pcsetup, "output", return_value="")
        self.run = replace(subprocess, "run", return_value=subprocess.CompletedProcess([], 0))
        self.launch = replace(launcher, "launch")
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        replace(Path, "home", return_value=self.home)
        self.setup = pcsetup.PCSetup(launcher)

    def finish(self, action):
        started = self.setup.start(action)
        self.assertTrue(started["busy"])
        self.assertEqual(started["job"]["state"], "running")
        self.assertFalse(any(t["available"] for t in started["tools"].values()))
        deadline = time.monotonic() + 2
        while time.monotonic() < deadline:
            status = self.setup.status()
            if not status["busy"]:
                self.assertEqual(status["job"]["action"], action)
                return status
            time.sleep(.005)
        self.fail("Setup did not finish")

    def test_api_only_routes_fixed_actions_with_local_origin(self):
        server = launcher.Server(self.home, 0, config=self.home / "sd.json")
        self.addCleanup(server.server_close)
        threading.Thread(target=server.serve_forever, args=(.01,), daemon=True).start()
        self.addCleanup(server.shutdown)

        def request(data=None, origin=None):
            connection = http.client.HTTPConnection(*server.server_address, timeout=2)
            try:
                body = None if data is None else json.dumps(data)
                connection.request("GET" if data is None else "POST", server.session + "api/pc", body,
                                   {"Origin": origin or server.origin, "Content-Type": "application/json"})
                response = connection.getresponse()
                return response.status, json.loads(response.read())
            finally:
                connection.close()

        code, result = request()
        self.assertEqual(code, 200)
        self.assertTrue(result["ok"])
        self.assertFalse(result["busy"])
        self.assertNotIn(str(self.home), json.dumps(result))
        self.assertEqual(request({"action": "wine"}, "https://example.org")[0], 403)
        for data in ({"action": "wine", "argv": "extra"}, {"action": "wine; other"}, {"action": 1}):
            self.assertEqual(request(data)[0], 400)
        self.run.assert_not_called()
        self.clients["app_steam"] = ["/usr/games/steam"]
        code, result = request({"action": "proton"})
        self.assertEqual(code, 200)
        self.assertEqual(result["job"]["state"], "running")
        for _ in range(100):
            code, result = request()
            if not result["busy"]:
                break
            time.sleep(.005)
        self.assertEqual(result["job"]["state"], "done")
        self.launch.assert_called_once_with(["/usr/games/steam", "steam://install/1493710"])

    def test_denies_root_non_pc_and_unknown_requests(self):
        for action in (None, {}, ["steam"], "", "Steam", "wine -y", "--user", "app_steam", "steam://run/1"):
            with self.assertRaises(ValueError):
                self.setup.start(action)
        for setting, value in ((self.hardware, {"arch": "arm64"}), (self.uid, 0), (self.euid, 0)):
            default = setting.return_value
            setting.return_value = value
            status = self.setup.status()
            self.assertFalse(status["supported"])
            self.assertTrue(status["reason"])
            for name in pcsetup.NAMES:
                with self.assertRaises(ValueError):
                    self.setup.start(name)
            setting.return_value = default
        self.launch.assert_not_called()
        self.run.assert_not_called()
        self.query.assert_not_called()

    def test_apt_only_on_supported_systems_with_desktop_authorization(self):
        self.release.return_value = "ID=fedora\n"
        self.assertFalse(self.setup.status()["tools"]["wine"]["available"])
        self.release.return_value = "ID=ubuntu\n"
        self.system.remove(pcsetup.PKEXEC)
        for name in ("wine", "flatpak", "flathub", "steam", "heroic", "proton"):
            with self.assertRaises(ValueError):
                self.setup.start(name)
        self.system.add(pcsetup.PKEXEC)
        self.assertTrue(self.setup.status()["tools"]["wine"]["available"])
        self.run.assert_not_called()

    def test_apt_commands_and_detection(self):
        def install(argv, **kwargs):
            self.assertNotIn("shell", kwargs)
            self.assertEqual(kwargs["stdin"], subprocess.DEVNULL)
            if "wine" in argv:
                self.programs.update({"wine", "zenity"})
            else:
                self.system.add(pcsetup.FLATPAK)
            return subprocess.CompletedProcess(argv, 0)

        self.run.side_effect = install
        for key, packages in (("wine", ["wine", "zenity"]), ("flatpak", ["flatpak"])):
            result = self.finish(key)
            self.assertTrue(result["tools"][key]["installed"])
            self.assertEqual(result["job"]["state"], "done")
            self.assertEqual(self.run.call_args.args[0], ["/usr/bin/pkexec", "--disable-internal-agent",
                             "/usr/bin/apt-get", "install", "-y", "--no-remove", "--no-upgrade", *packages])
            with self.assertRaises(ValueError):
                self.setup.start(key)
        self.assertTrue(result["tools"]["wine"]["picker"])
        self.assertEqual(self.run.call_count, 2)

    def test_apt_cancellation_and_no_unnecessary_picker(self):
        self.programs.add("kdialog")
        self.run.return_value = subprocess.CompletedProcess([], 126)
        result = self.finish("wine")
        self.assertEqual(result["job"]["state"], "error")
        self.assertIn("Systemfreigabe", result["job"]["message"])
        self.assertNotIn("zenity", self.run.call_args.args[0])
        self.assertFalse(result["tools"]["wine"]["installed"])

    def test_existing_wine_without_picker(self):
        with self.assertRaises(ValueError):
            self.setup.start("picker")
        self.programs.add("wine64")
        self.assertTrue(self.setup.status()["tools"]["picker"]["available"])

        def install(argv, **kwargs):
            self.programs.add("zenity")
            return subprocess.CompletedProcess(argv, 0)

        self.run.side_effect = install
        result = self.finish("picker")
        self.assertTrue(result["tools"]["picker"]["installed"])
        self.assertTrue(result["tools"]["wine"]["picker"])
        self.assertEqual(self.run.call_args.args[0], ["/usr/bin/pkexec", "--disable-internal-agent",
                         "/usr/bin/apt-get", "install", "-y", "--no-remove", "--no-upgrade", "zenity"])

    def test_concurrent_jobs_and_failed_postcheck(self):
        wait = threading.Event()
        self.addCleanup(wait.set)

        def hold(argv, **kwargs):
            wait.wait(2)
            return subprocess.CompletedProcess(argv, 0)

        self.run.side_effect = hold
        self.setup.start("wine")
        try:
            self.assertTrue(self.setup.status()["busy"])
            with self.assertRaises(ValueError):
                self.setup.start("flatpak")
        finally:
            wait.set()
        for _ in range(200):
            status = self.setup.status()
            if not status["busy"]:
                break
            time.sleep(.005)
        self.assertEqual(status["job"]["state"], "error")
        self.assertFalse(status["tools"]["wine"]["installed"])
        self.assertEqual(self.run.call_count, 1)
        self.run.side_effect = FileNotFoundError("/private_path")
        failed = self.finish("flatpak")
        self.assertEqual(failed["job"]["state"], "error")
        self.assertNotIn("/private_path", json.dumps(failed))

    def test_only_enabled_user_flathub_with_signature_checks(self):
        self.system.add(pcsetup.FLATPAK)
        good = "flathub\thttps://dl.flathub.org/repo/\tuser"
        for remote in (None, "flathub", good + ",no-gpg-verify", good + ",disabled",
                       good + ", filtered, no-gpg-verify", good + ", no-enumerate", good + ", oci",
                       good + "\n" + good, "flathub\thttp://dl.flathub.org/repo/",
                       "flathub\thttps://dl.flathub.org/repo/other/", "flathub\tfile:///private"):
            self.query.return_value = remote
            self.assertNotIn("/private", json.dumps(self.setup.status()))
            for name in ("flathub", "steam", "heroic", "chiaki", "moonlight"):
                with self.assertRaises(ValueError):
                    self.setup.start(name)
        self.query.assert_called_with([pcsetup.FLATPAK, "remotes", "--user", "--show-disabled",
                                       "--columns=name,url,options"])
        for flags in ("", "user", "filtered", "user, filtered"):
            self.query.return_value = "flathub\thttps://dl.flathub.org/repo/\t" + flags
            self.assertTrue(self.setup.status()["tools"]["steam"]["available"])
        self.run.assert_not_called()

    def test_flathub_requires_explicit_step_and_packages_are_fixed(self):
        self.system.add(pcsetup.FLATPAK)
        self.query.return_value = "other\thttps://example.invalid/repo/\tuser"
        for name in ("steam", "heroic", "chiaki", "moonlight"):
            with self.assertRaises(ValueError):
                self.setup.start(name)
        self.run.assert_not_called()

        def apply(argv, **kwargs):
            if argv[1] == "remote-add":
                self.query.return_value = "flathub\thttps://dl.flathub.org/repo/\n"
            else:
                app = argv[-1].split("/")[1]
                target = "app_steam" if app == "com.valvesoftware.Steam" else "app_heroic"
                self.clients[target] = [pcsetup.FLATPAK, "run", app]
            return subprocess.CompletedProcess(argv, 0)

        self.run.side_effect = apply
        self.assertEqual(self.finish("flathub")["job"]["state"], "done")
        self.assertEqual(self.run.call_args.args[0],
                         ["/usr/bin/flatpak", "remote-add", "--user", "--if-not-exists", "flathub",
                          "https://dl.flathub.org/repo/flathub.flatpakrepo"])
        for name in ("steam", "heroic"):
            result = self.finish(name)
            package = launcher.LOCAL["app_" + name]["flatpak"]
            self.assertEqual(self.run.call_args.args[0], ["/usr/bin/flatpak", "install", "--user",
                             "--noninteractive", "--assumeyes", "flathub", f"app/{package}/x86_64/stable"])
            self.assertEqual(result["job"]["state"], "done")
            self.assertTrue(result["tools"][name]["installed"])
        self.assertEqual(self.run.call_count, 3)

    def test_remote_clients_are_optional_and_use_fixed_user_packages(self):
        packages = {"chiaki": "io.github.streetpea.Chiaki4deck",
                    "moonlight": "com.moonlight_stream.Moonlight"}
        self.system.add(pcsetup.FLATPAK)
        self.query.return_value = "flathub\thttps://dl.flathub.org/repo/\tuser"
        self.clients["app_heroic"] = ["/usr/bin/heroic"]
        for key, package in packages.items():
            self.assertTrue(self.setup.status()["tools"][key]["available"])
            with self.assertRaises(ValueError):
                self.setup.start(package)

            def install(argv, **kwargs):
                self.clients[key] = [pcsetup.FLATPAK, "run", package]
                return subprocess.CompletedProcess(argv, 0)

            self.run.side_effect = install
            result = self.finish(key)
            self.assertEqual(self.run.call_args.args[0], ["/usr/bin/flatpak", "install", "--user",
                             "--noninteractive", "--assumeyes", "flathub", f"app/{package}/x86_64/stable"])
            self.assertEqual(result["job"]["state"], "done")
            self.assertTrue(result["tools"][key]["installed"])
            with self.assertRaises(ValueError):
                self.setup.start(key)
        self.assertEqual(self.run.call_count, 2)
        self.launch.assert_not_called()

    def test_existing_remote_clients_need_no_flatpak_or_setup(self):
        self.clients.update(chiaki=["/usr/bin/chiaki-ng"], moonlight=["/usr/bin/moonlight-qt"])
        for key in ("chiaki", "moonlight"):
            self.assertTrue(self.setup.status()["tools"][key]["installed"])
            with self.assertRaises(ValueError):
                self.setup.start(key)
        self.run.assert_not_called()
        self.launch.assert_not_called()

    def test_steam_request_and_proton_detection_scoped_to_active_client(self):
        self.clients["app_steam"] = ["/usr/games/steam"]
        apps = self.home / ".local/share/Steam/steamapps"
        location = apps / "common/Proton - Experimental"
        location.mkdir(parents=True)
        executable = location / "proton"
        executable.write_bytes(b"fixture")
        executable.chmod(0o700)
        manifest = apps / "appmanifest_1493710.acf"
        body = '"AppState" { "appid" "1493710" "StateFlags" "4" "installdir" "Proton - Experimental" }'
        manifest.write_text(body.replace('"4"', '"6"'))
        self.assertFalse(self.setup.status()["tools"]["proton"]["installed"])
        manifest.write_text(body)
        self.assertTrue(self.setup.status()["tools"]["proton"]["installed"])
        with self.assertRaises(ValueError):
            self.setup.start("proton")
        executable.unlink()
        executable.symlink_to(manifest)
        self.assertFalse(self.setup.status()["tools"]["proton"]["installed"])
        executable.unlink()
        executable.write_bytes(b"fixture")
        executable.chmod(0o700)
        client = [pcsetup.FLATPAK, "run", "com.valvesoftware.Steam"]
        self.clients["app_steam"] = client
        result = self.finish("proton")
        self.launch.assert_called_once_with(client + ["steam://install/1493710"])
        self.assertFalse(result["tools"]["proton"]["installed"])
        self.assertEqual(result["job"]["state"], "done")
        self.run.assert_not_called()
        extra = self.home / ".var/app/com.valvesoftware.Steam/data/Steam/steamapps"
        extra.mkdir(parents=True)
        (extra / "libraryfolders.vdf").write_text('"libraryfolders" { "0" { "path" "' + str(apps.parent) + '" } }')
        self.assertTrue(self.setup.status()["tools"]["proton"]["installed"])

    def test_vulkan_hardware_requires_gpu(self):
        self.system.add("/usr/bin/vulkaninfo")
        for value, outcome in ((None, "unknown"), ("", "unknown"), ("deviceType = PHYSICAL_DEVICE_TYPE_CPU", "software"),
                               ("deviceType = PHYSICAL_DEVICE_TYPE_CPU\n deviceType = VK_PHYSICAL_DEVICE_TYPE_DISCRETE_GPU", "hardware"),
                               ("deviceType = PHYSICAL_DEVICE_TYPE_INTEGRATED_GPU", "hardware")):
            self.query.return_value = value
            self.assertEqual(pcsetup.vulkan_status(), outcome)
