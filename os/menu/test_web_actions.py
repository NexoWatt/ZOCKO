"""Offline checks for the one-shot handoff from the fullscreen Web overlay."""
from concurrent.futures import ThreadPoolExecutor
import os
import io
import struct
from pathlib import Path
import stat
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import web_actions as web


class WebActions(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.directory = Path(tmp.name)
        self.path = self.directory / web.FILE
        for obj, name, value in ((web, "RUNTIME", tmp.name), (web, "USER", os.getuid())):
            change = patch.object(obj, name, value)
            change.start()
            self.addCleanup(change.stop)
        run = patch.object(subprocess, "run")
        self.addCleanup(run.stop)
        self.activate = run.start()
        self.activate.return_value.returncode = 0

    def test_consumable_before_focus_and_only_once(self):
        def activate(args, timeout):
            self.assertEqual(args, ["xdotool", "search", "--onlyvisible", "--class",
                                    "^ZockoConsole$", "windowactivate"])
            self.assertLess(timeout, web.TTL)
            self.assertEqual(stat.S_IMODE(self.path.stat().st_mode), 0o600)
            self.assertEqual(self.path.stat().st_size, web.MESSAGE.size)
            self.assertEqual(web.take(), "address")
            return subprocess.CompletedProcess(args, 0)
        self.activate.side_effect = activate
        self.assertTrue(web.return_to("address"))
        self.assertEqual(web.take(), "")
        self.assertEqual(list(self.directory.iterdir()), [])

    def test_latest_intent_and_concurrent_consumers(self):
        self.assertTrue(web.return_to("address"))
        self.assertTrue(web.return_to("downloads"))
        with ThreadPoolExecutor(max_workers=4) as pool:
            result = list(pool.map(lambda _: web.take(), range(10)))
        self.assertEqual(result.count("downloads"), 1)
        self.assertEqual(result.count(""), 9)

    def test_no_arbitrary_actions_or_untrusted_session(self):
        for command in ("", "Downloads", "file://secret", "address\n", [], 1, None):
            self.assertFalse(web.return_to(command))
        for name in ("getuid", "geteuid"):
            with patch.object(os, name, return_value=web.USER + 1):
                self.assertFalse(web.return_to("address"))
                self.assertEqual(web.take(), "")
        self.directory.chmod(0o755)
        self.assertFalse(web.return_to("downloads"))
        self.activate.assert_not_called()

    def test_reject_link_fifo_size_mode_and_unknown_action(self):
        real = self.directory / "fixture"
        real.write_bytes(web.MESSAGE.pack(1, web.time.monotonic(), 0))
        real.chmod(0o600)
        self.path.symlink_to(real)
        self.assertEqual(web.take(), "")
        self.path.unlink()
        os.mkfifo(self.path, 0o600)
        self.assertEqual(web.take(), "")
        self.path.unlink()
        os.link(real, self.path)
        self.assertEqual(web.take(), "")
        self.path.unlink()
        self.path.write_bytes(real.read_bytes())
        self.path.chmod(0o644)
        self.assertEqual(web.take(), "")
        for data in (b"", b"x" * 2048, web.MESSAGE.pack(3, web.time.monotonic(), 0),
                     web.MESSAGE.pack(2, float("nan"), 0)):
            self.path.write_bytes(data)
            self.path.chmod(0o600)
            self.assertEqual(web.take(), "")

    def test_steam_handoff_is_only_a_numeric_review_request(self):
        def read(raw, origin=web.ORIGIN):
            return web.steam_page(origin,io.BytesIO(struct.pack("=I",len(raw))+raw))
        for bad in (b'{"steam":"0"}',b'{"steam":"4294967295"}',b'{"steam":"01"}',b'{"steam":1}',
                    b'{"steam":"7/0"}',b'{"steam":"1","run":1}',b'{"steam":"123"}x'):
            self.assertFalse(read(bad))
        self.assertFalse(read(b'{"steam":"1"}',"other"))
        self.activate.assert_not_called()
        for app in ("1","1815780","4294967294"):
            self.assertTrue(read(('{"steam":"'+app+'"}').encode()))
            self.assertEqual(web.take(),"steam:"+app)
            self.assertEqual(web.take(),"")

    def test_play_handoff_is_only_the_fixed_review(self):
        def read(raw, origin=web.ORIGIN):
            return web.steam_page(origin,io.BytesIO(struct.pack("=I",len(raw))+raw))
        event = b'{"play":"openttd"}'
        self.assertFalse(read(event, "other"))
        for bad in (b'{"play":"other"}', b'{"play":"install"}', event+b'!',
                    b'{"play":"openttd","action":"install"}', b'{"play":"openttd "}', b'{"play":12345}'):
            self.assertFalse(read(bad))
        self.assertFalse(web.return_to("play-openttd", 730))
        self.activate.assert_not_called()
        self.assertTrue(read(event))
        self.assertEqual(web.take(), "play-openttd")
        self.assertEqual(web.take(), "")

    def test_reject_stale_and_future(self):
        for stamp in (95, 101):
            with patch.object(web.time, "monotonic", return_value=stamp):
                self.assertTrue(web.return_to("address"))
            with patch.object(web.time, "monotonic", return_value=100):
                self.assertEqual(web.take(), "")
            self.assertFalse(self.path.exists())

    def test_fallback_and_cleanup_on_failure(self):
        self.activate.side_effect = [subprocess.CompletedProcess([], 1), subprocess.CompletedProcess([], 0)]
        self.assertTrue(web.return_to("downloads"))
        self.assertEqual(self.activate.call_args.args[0], ["xdotool", "key", "--clearmodifiers", "super+z"])
        self.assertEqual(web.take(), "downloads")
        self.activate.side_effect = subprocess.TimeoutExpired("xdotool", 2)
        self.assertFalse(web.return_to("address"))
        self.assertEqual(web.take(), "")
        with patch.object(web.os, "replace", side_effect=OSError):
            self.assertFalse(web.return_to("downloads"))
        self.assertEqual(list(self.directory.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
