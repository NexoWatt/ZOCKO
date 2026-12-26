"""Session lifecycle tests without logging out, launching Chromium or taking over a display."""
import configparser
import os
from pathlib import Path
import signal
import subprocess
import unittest
from unittest.mock import Mock, patch
from xml.etree import ElementTree

from console import session


class ConsoleTests(unittest.TestCase):
    def setUp(self):
        def replace(target, name, **options):
            replacement = patch.object(target, name, **options)
            self.addCleanup(replacement.stop)
            return replacement.start()

        self.uid = replace(os, "getuid", return_value=1000)
        self.euid = replace(os, "geteuid", return_value=1000)
        self.execv = replace(os, "execv", side_effect=SystemExit)
        self.spawn = replace(subprocess, "Popen")
        self.signal = replace(signal, "signal")
        self.env = {"DISPLAY": ":555", "XDG_SESSION_TYPE": "x11", "DBUS_SESSION_BUS_ADDRESS": "unix:path=/dummy"}

    def test_rejects_root_nested_and_wayland(self):
        for uid, euid, change in [(0, 1000, {}), (1000, 0, {}), (1000, 1000, {"DISPLAY": ""}),
                                  (1000, 1000, {"ZOCKO_SESSION": "1"}),
                                  (1000, 1000, {"WAYLAND_DISPLAY": "wayland-0"}),
                                  (1000, 1000, {"XDG_SESSION_TYPE": "wayland"})]:
            self.uid.return_value, self.euid.return_value = uid, euid
            with patch.dict(os.environ, {**self.env, **change}, clear=True), self.assertRaises(SystemExit):
                session.main()
        self.spawn.assert_not_called()
        self.execv.assert_not_called()

    def test_dbus_fallback_and_session_environment(self):
        with patch.dict(os.environ, {"DISPLAY": ":554"}, clear=True), patch.object(os, "access", return_value=True), \
                patch.object(os.path, "isfile", return_value=True), patch.object(session, "run_session") as run:
            with self.assertRaises(SystemExit):
                session.main()
            self.execv.assert_called_once_with(session.DBUS, [session.DBUS, "--", session.SESSION])
            run.assert_not_called()
            os.environ["DBUS_SESSION_BUS_ADDRESS"] = self.env["DBUS_SESSION_BUS_ADDRESS"]
            session.main()
            env = run.call_args.args[0]
            self.assertEqual(env["XDG_CURRENT_DESKTOP"], "ZOCKO")
            self.assertEqual(env["ZOCKO_SESSION"], "1")
            self.assertEqual(env["DISPLAY"], ":554")
            self.assertNotIn("ZOCKO_SESSION", os.environ)
            self.assertEqual({call.args[0] for call in self.signal.call_args_list},
                             {signal.SIGHUP, signal.SIGTERM, signal.SIGINT})

    def test_start_once_and_clean_up_own_helpers(self):
        wm, agent, launcher = Mock(), Mock(), Mock()
        wm.poll.return_value = agent.poll.return_value = None
        launcher.poll.return_value = 0

        def start(argv, env):
            self.assertEqual(env, self.env)
            if argv[0] == session.OPENBOX:
                self.assertNotIn("--replace", argv)
                self.assertIn(session.CONFIG, argv)
                touch, path = argv[argv.index("--startup") + 1].split()
                self.assertEqual(touch, "/usr/bin/touch")
                self.assertTrue(path.startswith("/tmp/zocko-session-"))
                Path(path).touch()
                return wm
            return {session.POLKIT: agent, session.LAUNCHER: launcher}[argv[0]]

        self.spawn.side_effect = start
        stop = Mock()
        stop.wait.return_value = stop.is_set.return_value = False
        with patch.object(os, "access", return_value=True):
            self.assertEqual(session.run_session(self.env, stop), 0)
        self.assertEqual([call.args[0][0] for call in self.spawn.call_args_list],
                         [session.OPENBOX, session.POLKIT, session.LAUNCHER])
        for child in (wm, agent):
            child.terminate.assert_called_once()
            child.wait.assert_called_once()
            child.kill.assert_not_called()
        launcher.terminate.assert_not_called()

    def test_no_desktop_takeover_on_window_manager_failure(self):
        manager = self.spawn.return_value
        manager.poll.return_value = 1
        stop = Mock()
        stop.wait.return_value = False
        with self.assertRaisesRegex(SystemExit, "Openbox"):
            session.run_session(self.env, stop)
        self.assertEqual(self.spawn.call_count, 1)
        manager.terminate.assert_not_called()
        manager.kill.assert_not_called()

    def test_login_menu_and_shortcuts(self):
        root = Path(__file__).parent / "console"
        path = root / "zocko.desktop"
        desktop = configparser.ConfigParser()
        desktop.read(path)
        fields = desktop["Desktop Entry"]
        self.assertEqual(fields["Name"], "ZOCKO")
        self.assertEqual(fields["Exec"], session.SESSION)
        self.assertEqual(fields["TryExec"], session.OPENBOX)
        doc = ElementTree.parse(root / "openbox.xml")
        keys = {el.get("key"): el for el in doc.findall(".//{*}keybind")}
        self.assertEqual(set(keys), {"W-z", "A-Tab", "A-S-Tab", "A-F4"})
        self.assertEqual(keys["W-z"].findtext(".//{*}class"), "ZockoConsole")
        self.assertIn("Raise", [el.get("name") for el in keys["W-z"].iter()])
        self.assertNotIn("Execute", [el.get("name") for el in doc.iter()])
