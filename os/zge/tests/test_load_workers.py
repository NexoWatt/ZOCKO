"""Short-lived local subprocesses only. No Pi firmware or GPU access."""
import os
from pathlib import Path
import signal
import subprocess
import sys
import unittest
from unittest.mock import patch

ZGE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ZGE))
from engine import load_workers as load


class WorkersTest(unittest.TestCase):
    def assert_reaped(self, children):
        for proc in children:
            self.assertIsNotNone(proc.returncode)
            self.assertTrue(proc.stdin.closed and proc.stdout.closed)

    def test_only_while_active(self):
        workers = load.LoadWorkers()
        with self.assertRaises(load.LoadError):
            workers.check()
        with workers:
            children = list(workers._children)
            self.assertEqual(len({p.pid for p in children}), 3)
            for proc in children:
                self.assertEqual(os.getpriority(os.PRIO_PROCESS, proc.pid), min(os.nice(0) + 10, 19))
            with self.assertRaises(load.LoadError):
                workers.__enter__()
            workers.check()
        self.assert_reaped(children)
        self.assertTrue(all(p.returncode == 0 for p in children))

    def test_lost_worker(self):
        with self.assertRaises(load.LoadError), load.LoadWorkers() as workers:
            children = list(workers._children)
            children[1].kill()
            children[1].wait(timeout=2)
            workers.check()
        self.assert_reaped(children)

    def test_deadline(self):
        with self.assertRaisesRegex(load.LoadError, "Zeitlimit"), load.LoadWorkers() as workers:
            children = list(workers._children)
            workers._deadline = 0
            workers.check()
        self.assert_reaped(children)

    def test_partial_start(self):
        popen = subprocess.Popen
        children = []

        def spawn(*args, **kwargs):
            if children:
                raise OSError("no process slots")
            children.append(popen(*args, **kwargs))
            return children[0]

        with patch.object(load.subprocess, "Popen", spawn), self.assertRaises(load.LoadError):
            with load.LoadWorkers():
                self.fail("Incomplete load started")
        self.assert_reaped(children)

    def single(self, setup):
        # Keep the control pipe open so EOF cannot mask a watchdog failure.
        code = (f"import os, sys; sys.path.insert(0, {str(ZGE)!r}); "
                "from engine import load_workers as w; parent = os.getppid(); "
                + setup + "; sys.exit(w._worker(parent))")
        with subprocess.Popen([sys.executable, "-IBS", "-c", code],
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE) as proc:
            try:
                proc.stdin.write(b"+")
                proc.stdin.flush()
                result = proc.wait(timeout=3)
                self.assertEqual(proc.stdout.read(), b"+")
                return result
            finally:
                if proc.poll() is None:
                    proc.kill()

    def test_reparented(self):
        self.assertEqual(self.single("os.getppid = iter((parent, 1)).__next__"), 0)

    def test_independent_watchdog(self):
        self.assertEqual(self.single("w.LIMIT = 1"), -signal.SIGALRM)

    def test_sensors_stopped(self):
        self.assertEqual(self.single("w.HEARTBEAT = 0.1"), 2)


if __name__ == "__main__":
    unittest.main()
