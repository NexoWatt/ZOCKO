"""One-shot game start tests using an isolated home and a simulated service."""
import hashlib
import json
import os
from pathlib import Path
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
import sys

import game_clock as clock
import video_driver as driver


NATIVE = dict(kind="native",id="kipu")
ROM = dict(kind="rom",id="rom:"+"c"*32,key="retroarch@mupen64plus_next",n64="smooth")
BENCH = dict(kind="benchmark",id="1080")
RETURN = {"action":"oc-return","confirm":"yes"}


class Clock(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home = Path(tmp.name).resolve()
        self.path = home / ".zge-driver" / clock._FILE
        self.enterContext(patch.multiple(driver,USER=os.getuid(),STORE=self.path.parent,
                                         supported=lambda:True))
        self.enterContext(patch.multiple(clock,_staged=False,_waiting=None,_attached=False))
        self.native = Mock()
        self.native.request.return_value = dict(ok=True, busy=False,
                games=[dict(id="kipu",installed=True),dict(id="zg-robot",installed=True),
                       dict(id="aschorbit",usbPlayable=True,premiumRequired=True,entitled=True)])
        self.sessions = Mock(LOCK=threading.RLock())
        self.sessions.request.return_value = {"ok":True,"sessions":[]}
        self.enterContext(patch.dict(sys.modules,native_games=self.native,game_sessions=self.sessions))
        self.calls = []
        self.token = ""
        self.active = False
        self.status = dict(ok=True,active=True,enabled=True,verified=True)
        self.stage_answer = self.return_answer = {"ok":True,"reboot":True}

    def system(self, data):
        self.calls.append(data)
        if data.get("action") == "oc-game":
            self.assertEqual(set(data),{"action","confirm","token"})
            self.assertEqual(data["confirm"],"yes")
            self.assertEqual(data["token"],hashlib.sha256(self.path.read_bytes()).hexdigest())
            self.token = data["token"]
            return self.stage_answer
        if data == {"action":"oc-resume"}:
            token,self.token = self.token,""
            return {"ok":True,"active":self.active,"token":token if self.active else ""}
        if data == {"action":"oc-status"}:
            return self.status
        self.assertEqual(data,RETURN)
        return self.return_answer

    def stage(self, plan=NATIVE):
        return clock.request(dict(action="oc-stage",confirm="yes",**plan),self.system)

    def start(self):
        return clock.request({"action":"oc-startup"},self.system)

    def reboot(self):
        self.active = True
        clock._staged = False
        return self.start()

    def attached(self):
        return clock.request({"action":"oc-attached"},self.system)["attached"]

    def bind(self, plan=NATIVE):
        self.assertEqual(self.stage(plan),self.stage_answer)
        self.assertEqual(self.reboot(),{"ok":True,"active":True,"plan":plan})

    def test_digest_only_and_consumption(self):
        self.assertTrue(self.stage()["ok"])
        self.assertEqual(self.path.stat().st_mode & 0o777,0o600)
        self.assertNotIn("kipu",str(self.calls))
        self.assertFalse(self.stage()["ok"])
        self.assertEqual(self.reboot()["plan"],NATIVE)
        self.assertFalse(self.path.exists())
        self.assertIsNone(self.start()["plan"])
        self.assertFalse(self.attached())
        self.assertNotIn(RETURN,self.calls)

    def test_fresh_salt_and_cleanup_on_refusal(self):
        self.stage_answer = {"ok":False,"error":"disabled"}
        self.assertEqual(self.stage(),self.stage_answer)
        old = self.token
        self.assertFalse(self.path.exists())
        self.assertEqual(self.stage(),self.stage_answer)
        self.assertNotEqual(old,self.token)
        self.assertFalse(self.path.exists())
        self.assertIsNone(self.reboot()["plan"])

    def test_ids_only(self):
        for plan in (dict(NATIVE,id="../play"),dict(NATIVE,id="unknown"),dict(NATIVE,path="/tmp"),
                     dict(NATIVE,id=["kipu"]),dict(NATIVE,kind="other"),dict(ROM,n64="probe"),
                     dict(ROM,n64="check"),dict(ROM,key="dolphin"),dict(ROM,key="/bad",n64="auto"),
                     dict(ROM,key="retroarch@../core",n64="auto"),dict(ROM,id="rom:1"),
                     dict(ROM,id="pack:unknown",n64="auto"),dict(ROM,id="steam:1"),
                     dict(BENCH,id="4k"),dict(BENCH,id="stress720"),dict(BENCH,id=720)):
            with self.subTest(plan=plan):
                self.assertFalse(self.stage(plan)["ok"])
        for request in (None, [], {"action":"oc-stage",**NATIVE},
                        {"action":"oc-startup","id":"kipu"},{"action":"oc-attached","pid":"1"},
                        {"action":"oc-game","confirm":"yes","token":"a"*64}):
            self.assertFalse(clock.request(request,self.system)["ok"])
        self.assertFalse(self.calls)

    def test_available_native_and_rom_choices(self):
        self.stage_answer = {"ok":False,"error":"simulated"}
        for plan in (NATIVE,dict(NATIVE,id="zg-robot"),dict(NATIVE,id="aschorbit"),
                     dict(ROM,key="xemu",n64="auto"),dict(ROM,key="xenia",n64="auto"),
                     dict(ROM,key="ppsspp",n64="auto"),
                     dict(ROM,id="pack:blitzlicht",key="retroarch@play",n64="auto"),
                     dict(ROM,id="pack:sternwache",key="retroarch@pcsx_rearmed",n64="auto"),
                     *(dict(ROM,n64=mode) for mode in ("video","smooth","quality","cpu","auto")),
                     BENCH,dict(BENCH,id="720")):
            with self.subTest(plan=plan):
                self.assertEqual(self.stage(plan),self.stage_answer)

    def test_licence_and_installation(self):
        for game in (dict(installed=False),dict(installed=True,developerRequired=True),
                     dict(installed=True,premiumRequired=True,entitled=False)):
            self.native.request.return_value = dict(ok=True,games=[dict(id="zg-robot",**game)])
            self.assertFalse(self.stage(dict(NATIVE,id="zg-robot"))["ok"])
        self.assertFalse(self.calls)

    def test_inactive_mismatched_and_bad_plans_do_not_watch(self):
        self.assertEqual(self.start(),{"ok":True,"active":False,"plan":None})
        self.assertTrue(self.stage()["ok"])
        self.path.write_bytes(self.path.read_bytes()+b" ")
        self.assertEqual(self.reboot(),{"ok":True,"active":True,"plan":None})
        self.assertFalse(self.path.exists())
        for data in (b"{",b"."*513,b'{"plan":{},"salt":"bad"}',
                     json.dumps(dict(salt="a"*64,plan=dict(NATIVE,argv="/tmp"))).encode()):
            self.path.write_bytes(data)
            self.path.chmod(0o600)
            self.token = hashlib.sha256(data).hexdigest()
            self.assertIsNone(self.start()["plan"])
            self.assertFalse(self.path.exists())
        with patch.object(clock.threading,"Thread") as thread:
            clock.observe("zlocal:native:kipu",Mock(),self.system)
            thread.assert_not_called()
        self.assertFalse(self.attached())
        self.assertNotIn(RETURN,self.calls)

    def test_misplaced_or_insecure_user_state(self):
        self.assertTrue(self.stage()["ok"])
        safe = self.path.with_name("safe")
        self.path.rename(safe)
        self.path.symlink_to(safe)
        self.assertIsNone(self.reboot()["plan"])
        self.assertTrue(safe.read_bytes())
        self.assertFalse(self.path.exists())
        os.mkfifo(self.path)
        self.token = "0"*64
        self.assertIsNone(self.start()["plan"])
        self.path.write_bytes(safe.read_bytes())
        self.path.chmod(0o644)
        self.token = hashlib.sha256(self.path.read_bytes()).hexdigest()
        self.assertIsNone(self.start()["plan"])
        self.path.parent.chmod(0o755)
        self.assertFalse(self.stage()["ok"])
        self.assertNotIn(RETURN,self.calls)

    def test_non_kiosk_never_calls_service(self):
        with patch.object(driver,"supported",return_value=False):
            self.assertFalse(self.stage()["ok"])
        with patch.object(clock.os,"geteuid",return_value=0):
            self.assertFalse(self.stage()["ok"])
        self.assertFalse(self.calls)

    def test_benchmark_missing_process_and_expired_window(self):
        self.bind(BENCH)
        with patch.object(clock.threading,"Thread") as thread:
            clock.observe("1080",Mock(),self.system)
            self.assertFalse(self.attached())
            with patch.object(clock.time,"monotonic",return_value=10):
                self.bind(ROM)
            with patch.object(clock.time,"monotonic",return_value=220):
                clock.observe(ROM["id"],Mock(),self.system)
            self.assertFalse(self.attached())
            self.bind(ROM)
            clock.observe(ROM["id"],None,self.system)
            self.assertFalse(self.attached())
            clock.observe(ROM["id"],Mock(),self.system)
            thread.assert_not_called()
        self.assertNotIn(RETURN,self.calls)

    def test_only_the_expected_issuer_binds_once(self):
        self.bind(NATIVE)
        with patch.object(clock.threading,"Thread") as thread:
            proc = Mock()
            for key in ("kipu","zlocal:native:kipu2",ROM["id"],None):
                clock.observe(key,proc,self.system)
            thread.assert_not_called()
            clock.observe("zlocal:native:kipu",proc,self.system)
            clock.observe("zlocal:native:kipu",proc,self.system)
            thread.return_value.start.assert_called_once_with()
            self.assertEqual(thread.call_args.kwargs["args"][1],proc)
            self.assertTrue(self.attached())

    def test_wait_for_real_exit_before_return(self):
        self.bind(ROM)
        waiting,exited,finished = threading.Event(),threading.Event(),threading.Event()
        def wait():
            waiting.set()
            exited.wait(5)
            return 0
        def system(data):
            answer = self.system(data)
            if data == RETURN:
                finished.set()
            return answer
        with patch.object(clock.time,"sleep"):
            clock.observe(ROM["id"],SimpleNamespace(wait=wait),system)
            try:
                self.assertTrue(waiting.wait(3))
                self.assertTrue(self.attached())
                self.assertNotIn(RETURN,self.calls)
                self.sessions.request.assert_not_called()
            finally:
                exited.set()
            self.assertTrue(finished.wait(3))
        self.assertEqual(self.calls.count(RETURN),1)

    def test_no_return_for_other_sessions_or_unverified_clock(self):
        self.bind(ROM)
        with patch.object(clock.time,"sleep"):
            for session in ({"ok":False},{"ok":True},
                            {"ok":True,"sessions":[{"kind":"web","game":"browser"}]},
                            {"ok":True,"sessions":[{"kind":"local","game":"another"}]}):
                self.sessions.request.return_value=session
                clock._watch(ROM["id"],Mock(),self.system)
            self.sessions.request.return_value={"ok":True,"sessions":[]}
            for flag in ("enabled","verified","active","ok"):
                self.status[flag] = False
                clock._watch(ROM["id"],Mock(),self.system)
                self.status[flag] = True
            broken=Mock()
            broken.wait.side_effect = OSError()
            clock._watch(ROM["id"],broken,self.system)
        self.assertNotIn(RETURN,self.calls)

    def test_return_is_bounded_and_only_retries_known_lock(self):
        self.bind(ROM)
        self.return_answer={"ok":False,"error":"Zuerst Spiele, Apps und Übertragungen beenden."}
        with patch.object(clock.time,"sleep") as pause:
            clock._watch(ROM["id"],Mock(),self.system)
            self.assertEqual(pause.call_count,12)
            self.assertEqual(self.calls.count(RETURN),12)
            self.return_answer={"ok":False,"error":"Dienst nicht erreichbar"}
            clock._watch(ROM["id"],Mock(),self.system)
            self.assertEqual(self.calls.count(RETURN),13)


if __name__ == "__main__":
    unittest.main()
