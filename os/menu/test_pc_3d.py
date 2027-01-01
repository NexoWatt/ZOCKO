"""PC-specific graphics requests. Never change any display, game or system setting."""
import fcntl
import json
import os
from pathlib import Path
import subprocess as sp
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import game_sessions
import hardware
import pc_3d as pc
import zocko_os


STATUS = {"action": "pc-3d", "task": "status"}
STOP = dict(STATUS, task="stop")
START = dict(STATUS, task="start", preset="1080p")
RAW = b'{"renderer":"llvmpipe (LLVM)","frames":186,"seconds":3.0}'


class Probe(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, {"DISPLAY": ":0", "XDG_SESSION_TYPE": "x11"}))
        for name in ("getuid", "geteuid"):
            self.enterContext(patch.object(os, name, return_value=1000))
        self.enterContext(patch.object(os, "uname", return_value=SimpleNamespace(machine="x86_64")))
        self.enterContext(patch.object(pc, "_child", None))
        self.enterContext(patch.object(pc, "_status", dict(ok=True, state="idle", running=False)))
        self.sessions = self.enterContext(patch.object(game_sessions, "request",
                                                       return_value=dict(ok=True, sessions=[])))
        self.flock = self.enterContext(patch.object(fcntl, "flock"))
        self.guard = self.enterContext(patch.object(Path, "open")).return_value
        self.spawn = self.enterContext(patch.object(sp, "Popen"))
        self.child = self.spawn.return_value
        self.child.returncode = 0
        self.child.communicate.return_value = (RAW, None)
        self.thread = self.enterContext(patch.object(pc.threading, "Thread"))

    def collect(self):
        task = self.thread.call_args.kwargs
        self.assertTrue(task["daemon"])
        task["target"](*task["args"])
        self.guard.close.assert_called_once()
        self.assertIsNone(pc._child)
        return zocko_os.request(STATUS)

    def test_isolated_program_and_no_simultaneous_runs(self):
        self.assertEqual(zocko_os.request(STATUS)["state"], "idle")
        response = zocko_os.request(START)
        self.assertEqual(response, dict(ok=True, state="running", running=True, preset="1080p"))
        self.assertEqual(zocko_os.request(STATUS), response)
        self.assertFalse(zocko_os.request(START)["ok"])
        self.spawn.assert_called_once()
        command = self.spawn.call_args.args[0]
        self.assertEqual(command, ["/usr/bin/python3", "-IBS", str(Path(pc.__file__).resolve()), "1080p"])
        self.assertNotIn("shell", self.spawn.call_args.kwargs)
        self.assertEqual(self.spawn.call_args.kwargs["env"]["EGL_PLATFORM"], "x11")
        self.assertNotIn("LD_PRELOAD", self.spawn.call_args.kwargs["env"])
        self.flock.assert_called_once_with(self.guard, fcntl.LOCK_SH | fcntl.LOCK_NB)
        result = self.collect()
        self.assertEqual(result["state"], "done")
        self.assertEqual(result["fps"], 62)
        self.assertFalse(result["running"])
        self.assertIs(result["accelerated"], False)
        self.assertEqual(zocko_os.request(STOP), result)

    def test_exact_inputs_local_user_x11_and_pc_only(self):
        for req in (None, {}, dict(START, preset=["720p"]), dict(START, preset="4k"),
                    dict(START, preset="1080p;"), dict(START, env={}), dict(START, driver="mesa"),
                    dict(START, seconds=4), dict(STATUS, task="start"), dict(STOP, pid=42),
                    dict(STATUS, path="/test")):
            self.assertFalse(zocko_os.request(req)["ok"])
        for bad in (patch.object(os, "getuid", return_value=0), patch.object(os, "geteuid", return_value=0),
                    patch.object(os, "uname", return_value=SimpleNamespace(machine="aarch64")),
                    patch.dict(os.environ, {"DISPLAY": ":1"}), patch.dict(os.environ, {"XDG_SESSION_TYPE":"wayland"})):
            with bad:
                for req in (STATUS, START, STOP):
                    self.assertFalse(zocko_os.request(req)["ok"])
        self.sessions.assert_not_called()
        self.spawn.assert_not_called()

    def test_games_and_unavailable_session_or_update_guard(self):
        for kind in ("local","remote","stream",None):
            self.sessions.return_value = dict(ok=True, sessions=[dict(kind=kind)]) if kind else dict(ok=False)
            self.assertFalse(zocko_os.request(START)["ok"])
        self.sessions.return_value = dict(ok=True, sessions=[])
        self.flock.side_effect = BlockingIOError
        self.assertFalse(zocko_os.request(START)["ok"])
        self.guard.close.assert_called_once()
        self.spawn.assert_not_called()

    def test_stop_wins_race_with_completion(self):
        self.assertEqual(zocko_os.request(dict(START, preset="720p"))["preset"], "720p")
        self.assertEqual(zocko_os.request(STOP)["state"], "stopped")
        zocko_os.request(STOP)
        self.child.kill.assert_called_once()
        result = self.collect()
        self.assertEqual(result["state"], "stopped")
        self.assertNotIn("fps", result)

    def test_timeout_and_abnormal_exit(self):
        self.child.communicate.side_effect = [sp.TimeoutExpired("private", pc.TIMEOUT), (b"", None)]
        zocko_os.request(START)
        result = self.collect()
        self.assertEqual(result["state"], "failed")
        self.assertNotIn("private", str(result))
        self.child.kill.assert_called_once()
        self.child.communicate.assert_any_call(timeout=pc.TIMEOUT)

    def test_no_result_on_driver_crash(self):
        self.child.returncode = -11
        zocko_os.request(START)
        result = self.collect()
        self.assertEqual(result["state"], "failed")
        self.assertNotIn("fps", result)

    def test_thread_creation_error_reaps_worker(self):
        self.thread.return_value.start.side_effect = RuntimeError
        self.assertEqual(zocko_os.request(START)["state"], "failed")
        self.child.kill.assert_called_once()
        self.child.communicate.assert_called_once()
        self.guard.close.assert_called_once()
        self.assertIsNone(pc._child)

    def test_reject_bad_frames_and_cross_check_actual_egl_renderer(self):
        for bad in (dict(seconds=0.), dict(seconds=float("nan")), dict(seconds=1.5),
                    dict(frames=True), dict(frames=-5), dict(renderer=""), dict(renderer="GPU\nerror")):
            with self.assertRaises(ValueError):
                pc._result(json.dumps(dict(json.loads(RAW), **bad)))
        with patch.object(hardware, "_probe", return_value="Accelerated: yes\nOpenGL renderer string: Intel UHD"):
            self.assertIs(pc._result(RAW)["accelerated"], False)
            for name, accelerated in (("Intel UHD",True), ("AMD",None), ("SwiftShader",False)):
                self.assertIs(pc._result(json.dumps(dict(json.loads(RAW), renderer=name)))["accelerated"],
                              accelerated)


@unittest.skipUnless(os.environ.get("ZOCKO_TEST_EGL") == "1", "requires Mesa software rendering")
class LocalRender(unittest.TestCase):
    def test_depth_lighting_and_readback_at_both_sizes(self):
        for preset in pc.SIZES:
            raw = sp.check_output([sys.executable, "-IBS", pc.__file__, preset],
                                  env=dict(os.environ, EGL_PLATFORM="surfaceless", LIBGL_ALWAYS_SOFTWARE="1",
                                           LP_NUM_THREADS="2"), timeout=pc.TIMEOUT+2)
            result = pc._result(raw)
            self.assertIs(result["accelerated"], False)
            self.assertGreater(result["frames"], 0)
            self.assertGreater(result["fps"], 0)


if __name__ == "__main__":
    unittest.main()
