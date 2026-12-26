"""Integration tests with real loopback requests and no external programs."""
import http.client
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

import launcher


class LaunchTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        web = Path(tmp.name) / "web"
        web.mkdir()
        (web / "index.html").write_text("<p>Hallo</p>")
        secret = web.parent / "secret.js"
        secret.write_text("x")
        (web / "link.js").symlink_to(secret)
        (web / "internal.py").write_text("y")
        self.s = launcher.Server(web, 0)
        t = threading.Thread(target=self.s.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
        t.start()
        self.addCleanup(self.s.server_close)
        self.addCleanup(self.s.shutdown)
        p = patch.object(launcher, "launch")
        self.spawn = p.start()
        self.addCleanup(p.stop)

    def call(self, route="", body=None, headers=None, raw=None):
        h = {"Content-Type": "application/json", "Origin": self.s.origin}
        h.update(headers or {})
        c = http.client.HTTPConnection(*self.s.server_address, timeout=2)
        try:
            c.request("POST" if body is not None else "GET", self.s.session + route if raw is None else raw,
                      body, h)
            reply = c.getresponse()
            data = reply.read()
            self.assertEqual(reply.getheader("Referrer-Policy"), "no-referrer")
            self.assertIsNone(reply.getheader("Access-Control-Allow-Origin"))
            return reply.status, data
        finally:
            c.close()

    def test_static_scope(self):
        self.assertEqual(self.s.server_address[0], "127.0.0.1")
        self.assertEqual(self.call(), (200, b"<p>Hallo</p>"))
        for route in ["../secret.js", "%2e%2e/secret.js", "link.js", "internal.py", "%00", "/etc/passwd"]:
            self.assertEqual(self.call(route)[0], 404)

    def test_invalid_origins_and_routes(self):
        for h in [{"Host": "example.org"}, {"Origin": "null"}, {"Origin": "https://example.org"},
                  {"Sec-Fetch-Site": "cross-site"}]:
            self.assertEqual(self.call("api/exit", "{}", h)[0], 403)
        self.assertEqual(self.call(raw="/api/apps")[0], 403)
        self.assertEqual(self.call("api/exit")[0], 404)
        self.assertEqual(self.call("api/exit", "{}", {"Content-Type": "text/plain"})[0], 415)
        self.assertFalse(self.s.stop_requested.is_set())

    def test_launch_rejects_untrusted_input(self):
        for body in ["[]", "123", "{}", "x" * 555, '{"id":[]}', '{"id":"steam","args":"x"}',
                     '{"id":"https://example.org"}', '{"id":"moonlight;true"}']:
            self.assertEqual(self.call("api/launch", body)[0], 400)
        self.spawn.assert_not_called()

    @patch.object(launcher, "executable", return_value="/usr/bin/xdg-open")
    def test_allowlist_and_repeat(self, _):
        apps = json.loads(self.call("api/apps")[1])["apps"]
        self.assertEqual({a["id"] for a in apps}, set(launcher.LOCAL) | set(launcher.CLOUD))
        self.assertEqual(self.call("api/launch", '{"id":"xbox"}')[0], 200)
        self.spawn.assert_called_once_with(["/usr/bin/xdg-open", launcher.CLOUD["xbox"][1]])
        self.assertEqual(self.call("api/launch", '{"id":"steam"}')[0], 429)

    @patch.object(launcher, "executable", return_value=None)
    def test_missing_app_and_exit(self, _):
        self.assertEqual(self.call("api/launch", '{"id":"steam"}')[0], 404)
        self.assertEqual(self.call("api/exit", "{}")[0], 200)
        self.assertTrue(self.s.stop_requested.wait(1))


class InstallerTests(unittest.TestCase):
    def test_install_upgrade_and_remove(self):
        with tempfile.TemporaryDirectory(prefix="zocko demo ") as tmp:
            root = Path(tmp)
            (root / "web").mkdir()
            (root / "web/index.html").write_text("demo")
            (root / "linux").mkdir()
            for script in ("launcher.py", "install.py"):
                shutil.copyfile(Path(__file__).with_name(script), root / "linux" / script)
            env = dict(os.environ, HOME=tmp, XDG_CONFIG_HOME=tmp + "/.config")
            desktop = root / ".config/autostart/zocko.desktop"
            installed = root / ".local/share/zocko"
            profile = root / ".local/share/zocko-profile"
            profile.mkdir(parents=True)
            cli = [sys.executable, str(root / "linux/install.py")]
            for flag in ["--autostart", "--no-autostart", "--uninstall"]:
                subprocess.run(cli + [flag], env=env, check=True, stdout=subprocess.PIPE)
                self.assertEqual(desktop.exists(), flag == "--autostart")
                self.assertEqual((installed / "web/index.html").exists(), flag != "--uninstall")
                self.assertTrue(profile.exists())


if __name__ == "__main__":
    unittest.main()
