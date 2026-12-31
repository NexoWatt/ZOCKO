"""Use real Linux packet pairs and credentials, with no Pi or root required."""
import json
import os
from pathlib import Path
import queue
import socket
import stat
import sys
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, MagicMock, patch

import zocko_os as service

SAMPLE = b'{"action":"oc-sample"}'


class SensorSocket(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.path = root / "sensors.sock"
        self.oc = Mock()
        self.oc._board.return_value = True
        self.oc.handle.return_value = {"ok": True, "throttled": 0}
        self.enterContext(patch.dict(sys.modules, oc_testboot=self.oc))
        self.enterContext(patch.multiple(service, SENSOR_SOCKET=self.path, USER=os.getuid(), updates=object()))
        self.dispatch = self.enterContext(patch.object(service, "dispatch", return_value={"ok": True}))
        # The sandbox can restrict bind(). Replace only the named listener.
        # Its accepted sockets below still implement SO_PEERCRED and timeouts.
        self.pending = queue.Queue()
        self.ready = threading.Event()
        self.listener = MagicMock()
        self.listener.__enter__.return_value = self.listener
        self.listener.bind.side_effect = lambda name: Path(name).touch()
        self.listener.listen.side_effect = lambda backlog: self.ready.set()
        self.listener.accept.side_effect = self.accept
        proxy = SimpleNamespace(AF_UNIX=socket.AF_UNIX, SOCK_SEQPACKET=socket.SOCK_SEQPACKET,
                                SOL_SOCKET=socket.SOL_SOCKET, SO_PEERCRED=socket.SO_PEERCRED,
                                socket=Mock(return_value=self.listener))
        self.enterContext(patch.object(service, "socket", proxy))
        self.chown = self.enterContext(patch.object(service.os, "chown"))

    def accept(self):
        peer = self.pending.get(timeout=5)
        if peer is None:
            raise OSError("test completed")
        return peer, None

    def start(self):
        worker = service._start_sensors()
        self.addCleanup(self.stop, worker)
        self.assertTrue(self.ready.wait(2))
        self.assertTrue(worker.daemon)
        self.assertEqual(stat.S_IMODE(self.path.stat().st_mode), 0o600)
        self.chown.assert_called_once_with(self.path, service.USER, -1)
        self.oc.handle.assert_not_called()

    def stop(self, worker):
        self.pending.put(None)
        worker.join(timeout=2)
        self.assertFalse(worker.is_alive())
        self.assertFalse(self.path.exists())

    def connect(self):
        client, peer = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        client.settimeout(2)
        self.pending.put(peer)
        return client

    def ask(self, packet=SAMPLE):
        with self.connect() as client:
            client.sendall(packet)
            return json.loads(client.recv(1024))

    def test_normal_request_can_stay_blocked_during_fresh_samples(self):
        self.start()
        entered, release = threading.Event(), threading.Event()

        def blocked(request):
            entered.set()
            return {"ok": release.wait(4)}

        self.dispatch.side_effect = blocked
        self.oc.handle.side_effect = [{"ok": True, "throttled": 0}, {"ok": True, "throttled": 1}]
        client, peer = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        with client, peer:
            client.sendall(b'{"action":"status"}')
            main = threading.Thread(target=service.handle, args=(peer,))
            main.start()
            try:
                self.assertTrue(entered.wait(2))
                self.assertEqual(self.ask()["throttled"], 0)
                self.assertEqual(self.ask()["throttled"], 1)
                self.assertTrue(main.is_alive())
                self.oc.handle.assert_called_with({"action": "oc-sample"}, service.updates)
                self.dispatch.assert_called_once_with({"action": "status"})
            finally:
                release.set()
                main.join(timeout=2)
            self.assertFalse(main.is_alive())

    def test_no_other_action_arguments_or_invalid_packets(self):
        self.start()
        for invalid in (b'{"action":"oc-off"}', b'{"action":"off","confirm":"yes"}',
                        b'{"action":"oc-sample","tag":1}', b'{"action":"oc-on","action":"oc-sample"}',
                        b'[["action","oc-sample"]]', b'\xff', b'{', SAMPLE + b' ' * service.LIMIT):
            self.assertEqual(self.ask(invalid), {"ok": False})
        self.dispatch.assert_not_called()
        self.oc.handle.assert_not_called()
        self.assertTrue(self.ask()["ok"])

    def test_wrong_peer_and_idle_client_cannot_trigger_a_read(self):
        self.start()
        with patch.object(service, "USER", os.getuid() + 1), self.connect() as unauthorized:
            self.assertEqual(unauthorized.recv(1024), b"")
        with self.connect() as idle:
            self.assertFalse(json.loads(idle.recv(1024))["ok"])
        self.oc.handle.assert_not_called()
        self.oc.handle.side_effect = [OSError("unavailable"), {"ok": True, "throttled": 4}]
        self.assertEqual(self.ask(), {"ok": False})
        self.assertEqual(self.ask()["throttled"], 4)
        self.dispatch.assert_not_called()

    def test_other_boards_and_unavailable_sensor_listener(self):
        self.oc._board.return_value = False
        self.assertIsNone(service._start_sensors())
        self.listener.bind.assert_not_called()
        self.oc._board.return_value = True
        self.listener.listen.side_effect = OSError("no listener")
        worker = service._start_sensors()
        worker.join(timeout=2)
        self.assertFalse(worker.is_alive())
        self.assertFalse(self.path.exists())
        with patch.object(service.threading.Thread, "start", side_effect=RuntimeError):
            self.assertIsNone(service._start_sensors())
        client, peer = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        with client, peer:
            client.sendall(SAMPLE)
            service.handle(peer)
            self.assertTrue(json.loads(client.recv(1024))["ok"])
        self.dispatch.assert_called_once_with({"action": "oc-sample"})


if __name__ == "__main__":
    unittest.main()
