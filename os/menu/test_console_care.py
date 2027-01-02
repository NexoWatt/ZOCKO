"""Anonymous diagnostics and opt-in updates, with isolated storage and no network."""
from contextlib import nullcontext
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, Mock, call

import console_report as report
import measurement_copy
import measurement_watch as usb
import native_games as games
import zocko_os as kiosk


class Maintenance(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        report.EVENTS.clear()
        for change in (patch.object(report, "SYS", self.root),
                       patch.object(report, "_last_pair_error", None),
                       patch.object(os, "getuid", return_value=1000),
                       patch.object(os, "geteuid", return_value=1000)):
            change.start()
            self.addCleanup(change.stop)

    def test_driver_status_is_a_hint_and_private(self):
        for name,value in (("bus/pci/devices/1/class","0x030000"), ("bus/pci/devices/2/class","0x040300"),
                           ("bus/usb/devices/1:1/bInterfaceClass","03"), ("class/drm/card1-HDMI-A-1/status","connected")):
            path=self.root/name
            path.parent.mkdir(parents=True)
            path.write_text(value)
        (self.root/"bus/pci/devices/1/driver").mkdir()
        (self.root/"class/bluetooth/hci0").mkdir(parents=True)
        self.assertEqual(report._devices(self.root),{"Grafik":[1,1],"Audio":[1,0],"USB-Eingabe":[1,0]})
        system=Mock()
        private="sensitive:12:34:56:78:90"
        report.observe("bt-connect",dict(ok=False,error=private))
        report.observe(private,dict(ok=False))
        with patch("pc_fan.cpu_rpm",return_value=0), patch("hardware.request",return_value=dict(
             accelerated=True,display=dict(width=1920,height=1080,hz=60),model=private)), patch(
             "audio_output.request",return_value=dict(ok=True,outputs=[dict(id=private,hdmi=False)],
                                                      selected=private,muted=False,volume=70)):
            result=report.request(dict(action="console-report"),lambda:dict(pads=1,email=private,cpu=float("nan")),system)
        self.assertTrue(result["ok"])
        self.assertNotIn(private,json.dumps(result,allow_nan=False))
        data=result["report"]
        self.assertEqual((data["bluetooth"],data["luefter"],data["bild"]["hz"]),(1,0,60))
        self.assertIn("HDMI-Bild erkannt, HDMI-Audio fehlt",data["hinweise"])
        self.assertEqual(data["ereignisse"][0]["ereignis"],"Bluetooth fehlgeschlagen")
        system.assert_not_called()

    def test_diagnostics_export_only_driver_groups_and_reviewed_packages(self):
        private = "private-serial-123"
        inventory = dict(packageInventory=True, devices=[
            dict(kind="Audio", driver="snd_hda_intel", vendor=private, missing=["sof-firmware",private]),
            dict(kind="Netzwerk", driver=None, count=2, missing=[]),
            dict(kind=private, driver=None, count=1)])
        with patch("hardware.request", return_value=dict(hardwareManager=inventory)), \
                patch("audio_output.request", return_value={}), patch("pc_fan.cpu_rpm", return_value=None):
            data = report.collect({})
        self.assertNotIn(private, json.dumps(data))
        self.assertEqual(data["hardwareManager"],dict(gruppen={"Netzwerk":[2,0],"Audio":[1,1]},
                          fehlendePakete=["sof-firmware"],paketliste=True))
        self.assertIn("Treiberpakete fehlen · sof-firmware", data["hinweise"])

    def test_bounded_history(self):
        for i in range(50):
            report.observe(["bt-connect","audio-test"][i%2],dict(ok=False))
        report.observe("audio-test",dict(ok=False))
        self.assertEqual(len(report.EVENTS),32)

    def test_pairing_failure_only_once_across_status_polls_and_no_identifiers(self):
        private = "11:22:33:44:55:66"
        request = dict(action="bt-pair",id=private)
        pending = dict(ok=True, busy=True, pairingId=private, pairError="")
        failed = dict(ok=True, busy=False, pairError="AuthenticationFailed", message=private,
                      prompt=dict(code="012345",token="private-token"),devices=[dict(id=private,name="private-name")])
        service = Mock()
        with patch.object(kiosk,"bluetooth",service), patch.object(kiosk,"player_request",return_value=dict(ok=False)), \
                patch.object(report.time,"monotonic",return_value=100) as clock:
            service.request.return_value = dict(ok=False,error=private)
            self.assertFalse(kiosk.request(request)["ok"])
            self.assertEqual(report.EVENTS[-1]["ereignis"],"Bluetooth-Kopplung fehlgeschlagen")
            service.request.return_value = pending
            self.assertEqual(kiosk.request(request),pending)
            self.assertEqual(len(report.EVENTS),1)
            service.request.return_value = failed
            for now in (101,102,200,600):
                clock.return_value = now
                result = kiosk.request(dict(action="bt-status"))
                self.assertEqual(result["pairError"],"AuthenticationFailed")
                if now == 102:
                    report.observe("audio-test",dict(ok=False))
            self.assertEqual(len(report.EVENTS),3)
            self.assertEqual(report.EVENTS[1],dict(sekunde=101,ereignis="Bluetooth · Gerätebestätigung fehlgeschlagen (AuthenticationFailed)"))
            # A fresh attempt can fail identically without waiting for a timer.
            service.request.return_value = pending
            kiosk.request(request)
            service.request.return_value = failed
            kiosk.request(dict(action="bt-status"))
            self.assertEqual(len(report.EVENTS),4)
            self.assertEqual(report.EVENTS[3]["ereignis"],report.EVENTS[1]["ereignis"])
            for datum in (private,"012345","private-token","private-name"):
                self.assertNotIn(datum,json.dumps(list(report.EVENTS)))

    def test_pairing_only_accepts_declared_actions_and_fixed_failures(self):
        for action in (None, {}, "bt-other","console-report","bt-forget","audio-test"):
            report.observe(action,dict(ok=True,pairError="Storage"))
        for reason in (None, [], {}, True, "012345", "Bond private", "00:11:22:33:44:55"):
            report.observe("bt-status",dict(ok=True,pairError=reason))
        self.assertFalse(report.EVENTS)
        report.observe("bt-pair",dict(ok=True,pairError="Storage"))
        report.observe("bt-status",dict(ok=True,pairError="Storage"))
        self.assertEqual(len(report.EVENTS),1)
        self.assertIn("(Storage)",report.EVENTS[0]["ereignis"])

    def test_report_requires_confirmation_for_usb(self):
        emit=Mock()
        for req in (dict(action="console-export"),dict(action="console-export",confirm="yes",path="/tmp/file"),
                    dict(action="console-report",confirm="yes")):
            self.assertFalse(report.request(req,emit,emit)["ok"])
        with patch.object(os,"getuid",return_value=0):
            self.assertFalse(report.request(dict(action="console-export",confirm="yes"),emit,emit)["ok"])
        emit.assert_not_called()

    def test_export_temporary_or_existing(self):
        ready=dict(ok=True,active=True,measurements=True)
        for temporary in (True,False):
            system=Mock(side_effect=[dict(ready,measurements=not temporary),ready,dict(ok=True)])
            with patch.object(usb,"_target",return_value=nullcontext((3,(b"id",())))), \
                 patch.object(measurement_copy,"_copy",return_value="copied") as copy:
                result=report.export(dict(schema=1),system)
            self.assertTrue(result["ok"] and result["restored"])
            self.assertRegex(result["file"],r"^ZOCKO-Diagnose-[0-9-]+[a-f0-9]{8}\.json$")
            fd,mid,name,raw=copy.call_args.args
            self.assertEqual((fd,mid,name,json.loads(raw)),(3,b"id",result["file"],dict(schema=1)))
            self.assertEqual(system.call_args_list,[call(usb.STATUS)]+([call(usb.START),call(usb.STOP)] if temporary else []))

    def test_unplug_and_no_write(self):
        with patch.object(measurement_copy,"_copy") as copy:
            self.assertFalse(report.export({},Mock(return_value=dict(ok=True,active=False)))["ok"])
            system=Mock(side_effect=[dict(ok=True,active=True),dict(ok=True,active=True,measurements=True),dict(ok=True)])
            with patch.object(usb,"_target",side_effect=OSError("unplugged")),self.assertRaises(OSError):
                report.export({},system)
            self.assertEqual(system.call_args,call(usb.STOP))
            copy.assert_not_called()

    def test_update_policy(self):
        entry=dict(source="ZOCKO",sourceMode="local",installed=True,available=True,packageAvailable=True,
                   version="1.10.0",installedVersion="1.9.9",updateAvailable=True)
        self.assertTrue(games._eligible(entry,False))
        for fields in [dict(installed=False),dict(version="1.9.9"),dict(version="1.9.8"),dict(version="1.10.0-beta"),
                       dict(channel="dev"),dict(developerRequired=True),dict(entitled=False),dict(packageAvailable=False),
                       dict(sourceMode="package",packageToken="bad"),dict(sourceMode="cloud",premiumRequired=True),
                       dict(sourceMode="unexpected"),dict(source="Alpine Linux"),dict(reason="failed")]:
            self.assertFalse(games._eligible(dict(entry,**fields),True),fields)
        self.assertTrue(games._eligible(dict(entry,sourceMode="package",packageToken="a"*64),False))
        self.assertFalse(games._eligible(dict(entry,sourceMode="cloud"),False))
        self.assertTrue(games._eligible(dict(entry,sourceMode="cloud"),True))

    def test_no_session_no_downgrade(self):
        req=dict(action="native-update-next")
        with patch("game_sessions.request",return_value=dict(ok=True,sessions=[dict(kind="native")])) as state, \
             patch.object(games,"_dispatch") as dispatch:
            for body in (req,dict(req,confirm="yes"),dict(req,confirm="local",id="kipu")):
                self.assertFalse(games.request(body)["ok"])
            state.assert_not_called()
            self.assertFalse(games.request(dict(req,confirm="local"))["ok"])
            dispatch.assert_not_called()

    def test_real_dispatch(self):
        game=games.GAMES["kipu"]
        offer=dict(source="ZOCKO",sourceMode="cloud",packageAvailable=True,version="1.10.0",
                   installedVersion="1.9.9",updateAvailable=True)
        with patch.object(games.studio_games,"catalogue",return_value=({"kipu":game},[])), \
             patch.object(game.distribution,"status",return_value=(offer,"")), patch.object(games,"_valid",return_value=True), \
             patch.object(games,"_running",return_value=False) as active,patch.object(games.threading,"Thread") as thread, \
             patch.dict(games._state,busy=False):
            args=("native-update-next",None,"x86_64",self.root,10000,True)
            self.assertFalse(games._dispatch(*args,False)["started"])
            active.return_value=True
            self.assertFalse(games._dispatch(*args,True)["ok"])
            thread.assert_not_called()
            active.return_value=False
            result=games._dispatch(*args,True)
            self.assertTrue(result["busy"] and result["ok"])
            thread.return_value.start.assert_called_once()
            self.assertEqual(thread.call_args.kwargs["args"],("kipu",game,self.root/"kipu","x86_64",False,True))


if __name__=="__main__":
    unittest.main()
