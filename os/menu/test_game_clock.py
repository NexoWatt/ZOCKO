"""One-shot game start tests using an isolated home and a simulated service."""
import hashlib
import json
import os
from pathlib import Path
import tempfile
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
                                         supported=lambda:True,_expected_clock_test=None,
                                         _probe_info=dict(ok=True,running=False,lines=[]),_probe_job=None))
        self.enterContext(patch.multiple(clock,_staged=False,_waiting=None,_attached=False))
        self.native = Mock()
        self.native.request.return_value = dict(ok=True, busy=False,
                games=[dict(id="kipu",installed=True),dict(id="zg-robot",installed=True),
                       dict(id="aschorbit",usbPlayable=True,premiumRequired=True,entitled=True)])
        self.enterContext(patch.dict(sys.modules,native_games=self.native))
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
            clock.observe("zlocal:native:kipu",Mock())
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
            clock.observe("1080",Mock())
            self.assertFalse(self.attached())
            with patch.object(clock.time,"monotonic",return_value=10):
                self.bind(ROM)
            with patch.object(clock.time,"monotonic",return_value=220):
                clock.observe(ROM["id"],Mock())
            self.assertFalse(self.attached())
            self.bind(ROM)
            clock.observe(ROM["id"],None)
            self.assertFalse(self.attached())
            clock.observe(ROM["id"],Mock())
            thread.assert_not_called()

    def test_failed_launch_cannot_attach_to_a_manual_retry(self):
        self.bind(ROM)
        clock.observe(ROM["id"], None)
        clock.observe(ROM["id"], Mock())
        self.assertFalse(self.attached())

    def test_missing_acknowledgement_expires(self):
        with patch.object(clock.time,"monotonic",return_value=10):
            self.bind(ROM)
            self.assertFalse(self.stage()["ok"])
        with patch.object(clock.time,"monotonic",return_value=191):
            self.assertTrue(self.stage()["ok"])
        self.assertNotIn(RETURN,self.calls)

    def test_return_from_clock_test_restores_a_read_only_result_once(self):
        self.bind(BENCH)
        self.assertEqual(driver._expected_clock_test,"1080")
        lines=["P95 in ms · Werk / Basis / ZGE · kürzer ist besser",
               "OpenGL ES   7.47 / 5.23 / 5.17 ms · ZGE -30.8 % zu Werk",
               "Render-FPS   178.8 / 192.9 / 194.9",
               "Vulkan   6.51 / 4.28 / 4.23 ms · ZGE -35.0 % zu Werk",
               "Render-FPS   214.7 / 236.5 / 238.5",
               "GLES über Zink · Werk · EGL-Start fehlgeschlagen",
               "Max. · ARM nicht lesbar · CPU-Soll 2800 MHz · V3D nicht lesbar · 55 °C",
               "3 Runden · 12 s · 2/3 Grafikwege · Schutzwerte erfasst"]
        session=self.path.parent/"system"
        session.touch()
        proc=Mock(returncode=2)
        proc.communicate.return_value=("\n".join(lines),"")
        sessions=Mock()
        sessions.request.return_value={"ok":True,"sessions":[]}
        with patch.dict(sys.modules,game_sessions=sessions), \
                patch.object(driver,"SYSTEM",session), patch.object(driver,"available",return_value=True), \
                patch.object(driver,"_safe",return_value=True), patch.object(driver.threading,"Thread") as thread, \
                patch.object(driver.subprocess,"Popen",return_value=proc) as spawn:
            data={"action":"video-driver-benchmark","task":"1080"}
            self.assertTrue(driver.bench_request(data)["running"])
            args=thread.call_args.kwargs["args"]
            self.assertTrue(args[2])
            driver._probe_done(*args)
            self.assertIsNone(driver._expected_clock_test)
            record=self.path.parent/driver._RETURN
            self.assertEqual(record.stat().st_mode & 0o777,0o600)
            self.assertNotIn("result",self.start())  # Runtime restarted in boost.
            self.active=False
            driver._probe_info=dict(ok=True,running=False,lines=[])
            self.assertNotIn("result",self.start())  # No verified profile.
            self.assertTrue(record.exists())
            self.status.update(active=False,bootProfile="werk")
            answer=self.start()
            self.assertIsNone(answer["plan"])
            self.assertEqual(answer["result"],dict(ok=True,restored=True,running=False,
                                                   height="1080",lines=lines,stress=False))
            self.assertFalse(record.exists())
            self.assertNotIn("result",self.start())
            self.assertEqual(driver.bench_request(dict(data,task="status")),answer["result"])
            spawn.assert_called_once()
            self.assertNotIn(RETURN,self.calls)
            self.assertTrue(driver.bench_request(data)["running"])
            args=thread.call_args.kwargs["args"]
            self.assertFalse(args[2])
            driver._probe_done(*args)
            self.assertFalse(record.exists())

    def test_comparison_is_not_a_command_and_never_opens_links(self):
        self.path.parent.mkdir(mode=0o700)
        record=self.path.parent/driver._RETURN
        self.status.update(active=False,bootProfile="werk")
        lines=["P95 in ms"]+["foo"]*6
        data=dict(driver=driver.DIGEST,height="1080",lines=lines)
        for invalid in [dict(data,action="oc-stage"),dict(data,height="stress1080"),
                        dict(data,lines=lines+["a"*500]),dict(data,driver="old"),
                        dict(data,lines=lines+["unterminated\n"]),[],{"plan":BENCH}]:
            record.write_text(json.dumps(invalid))
            record.chmod(0o600)
            self.assertNotIn("result",self.start())
        record.write_text(json.dumps(data))
        record.chmod(0o666)
        self.assertNotIn("result",self.start())
        self.path.write_text(json.dumps(data))
        self.path.chmod(0o600)
        record.symlink_to(self.path)
        self.assertNotIn("result",self.start())
        self.assertEqual(json.loads(self.path.read_text()),data)
        self.assertTrue(all(c["action"] in ("oc-status","oc-resume") for c in self.calls))
        self.assertNotIn(RETURN,self.calls)

    def test_first_game_attaches_once_without_any_exit_hook(self):
        for plan, key in [(NATIVE,"zlocal:native:kipu"),(ROM,ROM["id"])]:
            with self.subTest(key=key):
                self.bind(plan)
                with patch.object(clock.threading,"Thread") as thread:
                    proc = Mock()
                    for other in ("kipu","zlocal:native:kipu2",None):
                        clock.observe(other,proc)
                    self.assertFalse(clock._attached)
                    clock.observe(key,proc)
                    self.assertTrue(self.attached())
                    # The normal launcher handles process exit and cleanup.
                    proc.returncode = 0
                    clock.observe(key,proc)
                    clock.observe("zlocal:native:aschorbit",Mock())
                    self.assertFalse(self.attached())
                    thread.assert_not_called()
                    proc.wait.assert_not_called()
                self.assertNotIn(RETURN,self.calls)
                self.assertIsNone(self.start()["plan"])

    def test_reloaded_kiosk_keeps_verified_profile_without_replaying(self):
        self.bind(NATIVE)
        clock.observe("zlocal:native:kipu",Mock())
        self.assertTrue(self.attached())
        self.status.update(supported=True,gameOnly=True,canDisable=True,canEnable=False,
                           bootProfile="cpu2800-v3d1050")
        expected = {"ok":True,"active":True,"plan":None,"session":True}
        self.assertEqual(self.start(),expected)
        self.assertEqual(self.start(),expected)
        for malformed in (None, 0, ""):
            with patch.dict(self.status, fixed=malformed):
                self.assertNotIn("session", self.start())
        with patch.dict(self.status,bootProfile="fixed2800-v3d1050",fixed=True,continuous=True):
            self.assertEqual(self.start(),expected)
            for key in ("fixed","continuous","verified"):
                with patch.dict(self.status,{key:False}):
                    self.assertNotIn("session",self.start())
        for key in tuple(self.status):
            with patch.dict(self.status, {key:None}):
                self.assertEqual(self.start(),{"ok":True,"active":True,"plan":None})
        self.assertNotIn(RETURN,self.calls)
        self.assertEqual([d["action"] for d in self.calls].count("oc-game"),1)


if __name__ == "__main__":
    unittest.main()
