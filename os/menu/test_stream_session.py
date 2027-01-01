"""Simulated Openbox clients and a temporary, NUL-delimited Chromium procfs."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

import stream_session as session


class Resume(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home = Path(tmp.name)
        self.enterContext(patch.multiple(session, PROFILES=home / ".local/share", PROC=home / "proc"))
        self.clients = {}
        self.focus = None
        self.commands = []
        self.enterContext(patch.object(session.subprocess, "run", side_effect=self.run_x11))
        self.original_fullscreen = session._fullscreen
        self.fullscreen = self.enterContext(patch.object(session, "_fullscreen"))

    def argv(self, provider):
        return ["/usr/bin/chromium", "--user-data-dir=" + str(session.PROFILES / ("zocko-" + provider)),
                "--profile-directory=Default", "--no-first-run", "--no-default-browser-check",
                "--class=ZockoStream", "--start-fullscreen", "--new-window", "--ozone-platform=x11",
                "--", "https://example.invalid/"]

    def window(self, xid, pid, provider, *, state="", kind="NORMAL", wmclass="ZockoStream"):
        cmd = self.argv(provider)
        cmd[0] = "/usr/lib/chromium/chromium"
        proc = session.PROC / str(pid)
        proc.mkdir(parents=True, exist_ok=True)
        (proc / "cmdline").write_bytes(os.fsencode("\0".join(cmd) + "\0"))
        self.clients[str(xid)] = (f'WM_CLASS = "chromium", "{wmclass}"\n_NET_WM_PID = {pid}\n'
                                  f'_NET_WM_WINDOW_TYPE = _NET_WM_WINDOW_TYPE_{kind}\n'
                                  f'WM_TRANSIENT_FOR: not found.\n_NET_WM_STATE = {state}\n').encode()

    def run_x11(self, args, **kw):
        self.commands.append(args)
        self.assertLessEqual(kw["timeout"], 1)
        if args == ["xdotool", "search", "--class", "^ZockoStream$"]:
            out = "\n".join(self.clients).encode()
            return subprocess.CompletedProcess(args, 0 if out else 1, out)
        if args[:3] == ["xprop", "-notype", "-id"]:
            self.assertEqual(args[4:], ["WM_CLASS", "_NET_WM_PID", "_NET_WM_WINDOW_TYPE",
                                         "WM_TRANSIENT_FOR", "_NET_WM_STATE", "WM_WINDOW_ROLE"])
            out = self.clients[args[3]]
        elif args[:3] == ["xdotool", "windowactivate", "--sync"]:
            self.focus = args[3]
            out = b""
        elif args == ["xdotool", "getactivewindow"]:
            out = self.focus.encode() + b"\n"
        else:
            self.fail(f"unexpected X11 command {args[0]}")
        return subprocess.CompletedProcess(args, 0, out)

    def test_luna_and_compatibility_profile_do_not_resume_each_other(self):
        self.window(501, 201, "luna")
        self.assertFalse(session.resume(self.argv("luna-compat")))
        self.window(502, 202, "luna-compat")
        self.assertTrue(session.resume(self.argv("luna")))
        self.assertEqual(self.focus, "501")
        self.assertTrue(session.resume(self.argv("luna-compat")))
        self.assertEqual(self.focus, "502")
        self.assertIsNone(session._profile(self.argv("luna-compat-other")))

    def test_exclusive_owner_requires_proven_dedicated_browser_profile(self):
        inbox = session.PROFILES / 'Downloads'
        inbox.mkdir(parents=True)
        self.enterContext(patch.object(session, 'INBOX', inbox))
        profile = session.PROFILES/'zocko-xbox'
        profile.mkdir()
        lock = profile/'SingletonLock'
        argv = self.argv('xbox')
        argv.insert(2, '--disable-background-mode')
        args = self.enterContext(patch.object(session, '_arguments',return_value=argv))
        self.assertFalse(session.exclusive_owner(72,'screen:xbox'))
        lock.symlink_to('kiosk-72')
        self.assertTrue(session.exclusive_owner(72,'screen:xbox'))
        self.assertFalse(session.exclusive_owner(72,'screen:luna'))
        for flag in ('--type=renderer','--user-data-dir=/tmp/web','--profile-directory=Guest',
                     '--class=ZockoBrowser','--class=ZockoStream'):
            args.return_value = [*argv[:-2],flag,*argv[-2:]]
            self.assertFalse(session.exclusive_owner(72,'screen:xbox'))
        args.return_value = self.argv('xbox')
        self.assertFalse(session.exclusive_owner(72,'screen:xbox'))

    def test_one_way_pad_hint_never_activates_or_targets_another_window(self):
        self.window(501, 201, "luna")
        self.window(502, 202, "luna-compat")
        self.window(503, 201, "luna", kind="DIALOG")
        self.window(504, 201, "luna", state="_NET_WM_STATE_HIDDEN")
        self.window(505, 203, "xbox")
        self.window(506, 201, "luna")
        self.clients["506"] += b'WM_WINDOW_ROLE = "pop-up"\n'
        keyboard = Mock()
        for xid in (None,502,503,504,505,506):
            keyboard._active_window.return_value = xid
            self.assertFalse(session.game_ready("luna", keyboard))
        keyboard._active_window.side_effect = [501, 505]
        self.assertFalse(session.game_ready("luna", keyboard))
        keyboard._active_window.side_effect = [505, 501]
        self.assertFalse(session.game_ready("xbox", keyboard, remote_setup=True))
        keyboard._post.assert_not_called()
        keyboard._active_window.side_effect = None
        keyboard._active_window.return_value = 501
        for provider in ("xbox", "luna"):
            self.assertFalse(session.game_ready(provider, keyboard, remote_setup=True))
        keyboard._post.assert_not_called()
        for provider,xid in (("luna",501), ("xbox",505)):
            keyboard._active_window.return_value = xid
            keyboard._post.return_value = True
            self.assertTrue(session.game_ready(provider, keyboard))
            keyboard._post.assert_called_with(b"g", xid)
        self.assertTrue(session.game_ready("xbox", keyboard, remote_setup=True))
        keyboard._post.assert_called_with(b"r", 505)
        self.assertTrue(all(c[0] == "xprop" for c in self.commands))
        self.assertIsNone(self.focus)
        with patch.object(session,"_window",side_effect=subprocess.TimeoutExpired("xprop",1)):
            self.assertFalse(session.game_ready("xbox", keyboard))

    def test_select_provider_not_last_window_or_login_popup(self):
        self.window(4097, 101, "luna")
        self.window(4098, 102, "geforcenow")
        self.window(4099, 101, "luna", kind="DIALOG")
        self.window(4100, 103, "xbox")
        self.assertTrue(session.resume(self.argv("luna")))
        self.assertEqual(self.focus, "4097")
        self.fullscreen.assert_called_once_with("4097")

    def test_already_fullscreen_and_class_from_wm_even_without_process_flag(self):
        self.window(6221, 200, "luna", state="_NET_WM_STATE_FULLSCREEN, _NET_WM_STATE_FOCUSED")
        proc = session.PROC / "200/cmdline"
        proc.write_bytes(proc.read_bytes().replace(b"--class=ZockoStream\0", b""))
        self.assertTrue(session.resume(self.argv("luna")))
        self.assertEqual(self.focus, "6221")
        self.fullscreen.assert_not_called()

    def test_visible_first_then_minimized(self):
        self.window(11, 100, "shadow")
        self.window(12, 100, "shadow", state="_NET_WM_STATE_HIDDEN")
        self.assertTrue(session.resume(self.argv("shadow")))
        self.assertEqual(self.focus, "11")
        del self.clients["11"]
        self.assertTrue(session.resume(self.argv("shadow")))
        self.assertEqual(self.focus, "12")

    def test_first_launch_and_different_provider(self):
        self.assertFalse(session.resume(self.argv("antstream")))
        self.window(150, 500, "boosteroid")
        self.assertFalse(session.resume(self.argv("antstream")))
        self.assertIsNone(self.focus)
        self.assertTrue(session.resume(self.argv("boosteroid")))

    def test_normal_web_unknown_paths_and_hostile_arguments(self):
        args = self.argv("luna")
        # A switch-looking positional argument after '--' is ignored.
        self.assertEqual(session._profile(args + [args[1]]), session.PROFILES / "zocko-luna")
        for argv in ([], self.argv("web"), self.argv("../luna"),
                     [*args[:2], "--type=renderer", *args[2:]],
                     ["not-chromium", *args[1:]], [*args[:2], args[1], *args[2:]],
                     [a.replace("ZockoStream", "ZockoBrowser") for a in args]):
            self.assertFalse(session.resume(argv))
        self.assertFalse(self.commands)

    def test_prefix_spoof_renderer_title_and_pid_dont_authorize_focus(self):
        self.window(110, 125, "luna")
        proc = session.PROC / "125/cmdline"
        original = proc.read_bytes()
        for invalid in (original.replace(b"zocko-luna", b"zocko-luna-temp"), original[:-1],
                        original.replace(b"--profile-directory", b"--type=renderer\0--profile-directory"),
                        b"chromium\0--\0" + os.fsencode(self.argv("luna")[1]) + b"\0",
                        original.replace(b"\0--\0", b"\0--user-data-dir=/other\0--\0")):
            proc.write_bytes(invalid)
            self.assertFalse(session.resume(self.argv("luna")))
        self.window(110, 125, "luna", wmclass="ZockoStreamX")
        self.assertFalse(session.resume(self.argv("luna")))
        self.clients["110"] = b'WM_NAME = "ZockoStream"\n_NET_WM_PID = 125\n'
        self.assertFalse(session.resume(self.argv("luna")))
        self.assertIsNone(self.focus)

    def test_background_browser_can_open_again_without_focusing_download(self):
        self.window(21, 333, "luna")
        profile = session.PROFILES / "zocko-luna"
        profile.mkdir(parents=True)
        (profile / "SingletonLock").symlink_to("zocko-pi-333")
        self.clients["21"] += b'WM_WINDOW_ROLE = "pop-up"\n'
        self.assertFalse(session.resume(self.argv("luna")))
        self.assertIsNone(self.focus)
        self.clients.clear()
        self.assertFalse(session.resume(self.argv("luna")))
        (session.PROC / "333/cmdline").unlink()
        with self.assertRaises(OSError):
            session.resume(self.argv("luna"))

    def test_live_lock_vetoes_duplicate_but_never_selects_window(self):
        self.window(21, 333, "luna")
        self.window(22, 400, "xbox")
        profile = session.PROFILES / "zocko-luna"
        profile.mkdir(parents=True)
        (profile / "SingletonLock").symlink_to("zocko-pi-333")
        self.clients["21"] = self.clients["21"].replace(b"_NET_WM_PID = 333", b"_NET_WM_PID: not found.")
        with self.assertRaises(OSError):
            session.resume(self.argv("luna"))
        self.window(21, 333, "luna")
        (session.PROC / "333/cmdline").unlink()
        with self.assertRaises(OSError):
            session.resume(self.argv("luna"))
        self.assertIsNone(self.focus)
        del self.clients["21"]
        (session.PROC / "333").rmdir()
        self.assertFalse(session.resume(self.argv("luna")))

    def test_lost_focus_and_activation_errors_do_not_spawn_or_send_keys(self):
        self.window(991, 403, "geforcenow")
        for effect in (subprocess.TimeoutExpired("xdotool", 1), OSError()):
            with patch.object(session, "_run", side_effect=effect), self.assertRaises(OSError):
                session.resume(self.argv("geforcenow"))
        with patch.object(session, "_window", side_effect=[
                (session.PROFILES / "zocko-geforcenow", 403, set()),
                (session.PROFILES / "zocko-geforcenow", 404, set())]), self.assertRaises(OSError):
            session.resume(self.argv("geforcenow"))
        self.fullscreen.assert_not_called()

    def test_fullscreen_is_an_add_request_to_openbox_and_never_a_toggle(self):
        x = Mock()
        x.XOpenDisplay.return_value = 22
        x.XDefaultRootWindow.return_value = 31
        x.XInternAtom.side_effect = [177, 182]
        x.XSendEvent.return_value = 1
        with patch.object(session.c, "CDLL", return_value=x):
            self.original_fullscreen("983")
        args = x.XSendEvent.call_args.args
        self.assertEqual(args[1].value, 31)
        self.assertEqual(args[3], 0x180000)
        event = args[4]._obj
        self.assertEqual((event.type, event.window, event.message, event.format), (33, 983, 177, 32))
        self.assertEqual(list(event.data), [1, 182, 0, 2, 0])
        x.XCloseDisplay.assert_called_once()


if __name__ == "__main__":
    unittest.main()
