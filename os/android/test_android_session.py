"""Simulate the Pi compositor, OS bus and Android CLI. No real accounts or devices."""
import ctypes as c
import os
from pathlib import Path
import subprocess as sp
import sys
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch, call

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "menu"))
import android_session as session
import game_sessions as games
import zocko_os
import install

PLAY = b"Name: Google Play\npackageName: com.android.vending\ncategories:\n\tandroid.intent.category.LAUNCHER\n"
RUNNING = dict(ok=True, available=True, installed=True, state="running", progress=100)


class Android(unittest.TestCase):
    def setUp(self):
        self.scope = session.Session()
        self.host = Mock(side_effect=lambda body: RUNNING.copy())
        self.enterContext(patch.dict(os.environ, {"XDG_RUNTIME_DIR": str(session.RUNTIME),
            "DISPLAY": ":0", "DBUS_SESSION_BUS_ADDRESS": "unix:path=/run/test"}))
        self.enterContext(patch.object(os, "getuid", return_value=1000))
        self.enterContext(patch.object(os, "geteuid", return_value=1000))
        self.enterContext(patch.object(Path, "is_file", return_value=True))
        self.guard = self.enterContext(patch.object(games, "guard", return_value=False))
        self.register = self.enterContext(patch.object(games, "register"))
        self.addCleanup(self.scope.close)

    def send(self, action, **more):
        return self.scope.handle(dict(action="droid-" + action, **more), self.host)

    def live(self):
        self.scope.display = Mock(pid=63)
        self.scope.guest = Mock(pid=64)
        self.scope.display.poll.return_value = self.scope.guest.poll.return_value = None
        self.scope.started = True
        self.scope.env = dict(WAYLAND_DISPLAY="zocko-android-test")

    def test_strict_user_requests_and_pi_gate(self):
        for action in ("install", "stop", "bogus", "install --force"):
            self.assertFalse(self.send(action)["ok"])
        self.assertFalse(self.send("start", env="x")["ok"])
        self.assertFalse(self.send("show", package="com.android.vending")["ok"])
        self.assertFalse(self.send("install", confirm=True)["ok"])
        with patch.object(os, "geteuid", return_value=0):
            self.assertFalse(self.send("status")["ok"])
        with patch.object(Path, "is_file", return_value=False):
            self.assertFalse(self.send("start")["ok"])
        self.host.assert_not_called()
        self.send("install", confirm="yes")
        self.host.assert_called_once_with(dict(action="droid-install", confirm="yes"))

    def test_root_boundary(self):
        with patch.object(session, "current", self.scope), patch.object(zocko_os, "_system", self.host):
            self.assertFalse(zocko_os.request(dict(action="droid-store"))["ok"])
            self.assertFalse(zocko_os.request(dict(action="droid-execute", path="/foo"))["ok"])
            self.host.assert_not_called()
            self.assertEqual(zocko_os.request(dict(action="droid-status"))["state"], "ready")
        import android_host
        with patch.object(zocko_os, "updates", object()), patch.object(android_host, "handle") as handle:
            self.assertFalse(zocko_os.dispatch({"action": "droid-show"})["ok"])
            handle.assert_not_called()
            zocko_os.dispatch({"action": "droid-status"})
            handle.assert_called_once()

    def test_on_demand_background_and_cleanup(self):
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        marker = tmp / "os"
        marker.touch()
        self.enterContext(patch.object(zocko_os, "OS_ID", marker))
        self.enterContext(patch.object(Path, "is_socket", return_value=True))
        self.enterContext(patch.object(session, "_find_window", return_value=42))
        done = threading.Event()
        def execute(*args, env=None, **kw):
            if "status" in args:
                return b"Session: RUNNING\nContainer: FROZEN\nWayland display: " + env["WAYLAND_DISPLAY"].encode()
            if "prop" in args:
                return b"1\n"
            if "list" in args:
                done.set()
                return PLAY
            return b""
        cli = self.enterContext(patch.object(session, "_run", side_effect=execute))
        weston, guest = Mock(pid=470), Mock(pid=471)
        weston.poll.return_value = guest.poll.return_value = None
        spawn = self.enterContext(patch.object(session, "_spawn", side_effect=[weston, guest]))
        prior = os.environ.get("WAYLAND_DISPLAY")
        self.assertEqual(self.send("status")["state"], "ready")
        spawn.assert_not_called()
        self.assertEqual(self.send("start")["state"], "starting")
        self.assertFalse(self.send("start")["ok"])
        self.assertTrue(done.wait(5))
        self.assertEqual(self.scope.client(), session.CLIENT)
        self.assertEqual(os.environ.get("WAYLAND_DISPLAY"), prior)
        self.assertIn("--socket=" + self.scope.env["WAYLAND_DISPLAY"], spawn.call_args_list[0].args[0])
        self.assertEqual(spawn.call_args_list[1].args[0], [session.CLIENT, "session", "start"])
        self.assertIn(call("xdotool", "windowminimize", "--sync", "42"), cli.mock_calls)
        self.assertTrue(self.send("status")["session"])
        self.register.assert_not_called()
        self.assertTrue(self.send("stop", confirm="yes")["ok"])
        self.assertIsNone(self.scope.client())
        guest.terminate.assert_called_once()
        weston.terminate.assert_called_once()

    def test_only_real_launcher_entry_for_store(self):
        self.live()
        for bad in (b"", PLAY.replace(b"vending", b"vending.fake"),
                    PLAY.replace(b"LAUNCHER", b"DEFAULT"), PLAY.replace(b"categories:", b"packageName: evil\ncategories:")):
            with patch.object(session, "_run", return_value=bad):
                self.assertFalse(self.send("store")["ok"])
        self.register.assert_not_called()
        with patch.object(session, "_ready", return_value=True), patch.object(session, "_run", return_value=PLAY) as cli:
            self.guard.side_effect = [False, True, True, True]
            self.assertTrue(self.send("store")["ok"])
            self.register.assert_called_once_with(self.scope.display, "local", session.KEY)
            self.assertEqual(cli.call_args.args, (session.CLIENT, "app", "launch", session.STORE))
            self.scope.show("org.example.OtherGame")
            self.assertEqual(cli.call_args.args, (session.CLIENT, "app", "launch", "org.example.OtherGame"))
            self.assertEqual(self.register.call_count, 1)
            with self.assertRaises(ValueError):
                self.scope.show("--command")
            cli.side_effect = sp.TimeoutExpired("waydroid", 9)
            self.assertFalse(self.send("show")["ok"])

    def test_registration_never_puts_an_id_in_the_qr(self):
        self.assertFalse(self.send("gsf", confirm="yes")["ok"])
        self.live()
        self.assertFalse(self.send("gsf")["ok"])
        self.host.assert_not_called()
        self.host.side_effect = lambda _: {"ok": True, "gsfId": "987654321"}
        with patch.object(session, "_run", return_value=b"\x89PNG\r\n\x1a\n") as encode:
            self.assertIn("qr", self.send("gsf", confirm="yes"))
            self.assertEqual(encode.call_args.args[-1], "https://www.google.com/android/uncertified")
            self.assertNotIn("987654321", repr(encode.call_args))

    def test_other_active_game_and_manager_error(self):
        self.guard.side_effect = ValueError(games.OTHER)
        self.assertFalse(self.send("start")["ok"])
        self.host.assert_not_called()
        self.guard.side_effect = None
        self.host.side_effect = lambda _: dict(ok=False, error="Test")
        self.assertFalse(self.send("start")["ok"])
        self.assertFalse(self.scope.active())

    def test_wrong_display_and_failed_launch(self):
        with patch.object(session, "_run", return_value=b"Session: RUNNING\nContainer: RUNNING\nWayland display: other"):
            self.assertFalse(session._ready({"WAYLAND_DISPLAY": "test"}))
        with patch.object(session, "_spawn", side_effect=OSError()), patch.object(zocko_os, "OS_ID", Path(__file__)):
            self.scope._worker(self.host)
        self.assertEqual(self.send("status")["state"], "error")
        self.assertFalse(self.scope.client())

    def test_real_xres_reply_layout_and_wrong_masks(self):
        header = (c.c_uint32 * 12)(1, 4, 1, 0, 0, 0, 0, 0, 1024, 2, 4, 149)
        x, res, libc = Mock(), Mock(), Mock()
        x.xcb_connect.return_value = 10
        x.xcb_connection_has_error.return_value = 0
        res.xcb_res_query_client_ids.return_value = 5
        res.xcb_res_query_client_ids_reply.return_value = c.addressof(header)
        with patch.object(c, "CDLL", side_effect=lambda n: {"libxcb.so.1": x, "libxcb-res.so.0": res, None: libc}[n]):
            self.assertEqual(session.window_pid(31), 149)
            header[9] = 1
            self.assertIsNone(session.window_pid(31))
            header[1] = 1
            self.assertIsNone(session.window_pid(31))
            self.assertEqual(libc.free.call_count, 3)
            self.assertEqual(x.xcb_disconnect.call_count, 3)
            self.assertIsNone(session.window_pid(0))

    def test_weston_pid_is_server_owned_and_private(self):
        props = b'WM_CLASS = "weston-1", "Weston Compositor"\n_NET_WM_PID = 222\n'
        with patch.object(games.stream_session, "_run", return_value=props), \
                patch.object(session, "window_pid", return_value=30) as owner, \
                patch.object(games, "_process", return_value=(30, 1111)):
            self.assertEqual(games._window(345).pid, 30)
            owner.return_value = None
            self.assertIsNone(games._window(345))

    def test_staged_launcher_uses_managed_display_and_scoped_ids(self):
        root = Path(__file__).resolve().parents[2]
        txt = install.backend((root / "linux/launcher.py").read_text())
        compile(txt, "staged-launcher", "exec")
        self.assertIn("return android_session.current.client()", txt)
        self.assertIn("android_session.current.show(package)", txt)
        self.assertIn('if not available or package not in available:', txt)
        self.assertIn('self.server.android_ids or {}', txt)


if __name__ == "__main__":
    unittest.main()
