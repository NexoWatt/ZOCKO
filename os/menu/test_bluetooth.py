"""Simulate BlueZ without a radio or authority over any host adapters."""
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch, Mock

import zocko_bluetooth as bt
import zocko_os as osmenu

A = "/org/bluez/hci0"
MAC = "11:22:33:44:55:66"
D = A + "/dev_" + MAC.replace(":", "_")


class Radio:
    def __init__(self):
        self.radio = dict(Powered=True, Pairable=True, Discoverable=True)
        self.device = dict(Address=MAC, Name="Controller <1>", Icon="input-gaming")
        self.tree = {A: {bt.ADAPTER: self.radio}, D: {bt.DEVICE: self.device}}
        self.calls = []
        self.pending = []

    def objects(self):
        return self.tree

    def call(self, path, api, action, *args):
        self.calls.append((path, action, args))
        if action == "RemoveDevice":
            self.tree.pop(args[0])

    def set(self, path, api, key, value):
        self.tree[path][api][key] = value

    def invoke(self, path, action, success, failure, timeout):
        self.pending.append((path, action, success, failure))


class Pairing(unittest.TestCase):
    def setUp(self):
        self.io = Radio()
        self.c = bt.Controller(self.io)
        self.ok, self.no = Mock(), Mock()
        self.files = patch.object(bt, "inputs", return_value=[])
        self.files.start()
        self.addCleanup(self.files.stop)
        pads = patch.object(bt.player_slots, "snapshot", return_value=[])
        pads.start()
        self.addCleanup(pads.stop)

    def send(self, cmd, **kwargs):
        return self.c.handle({"action": "bt-" + cmd, **kwargs})

    def test_nintendo_requires_hid_even_with_existing_acl(self):
        for name in ("Nintendo RVL-CNT-01", "Nintendo RVL-CNT-01-TR", "Joy-Con (L)", "Joy-Con (R)"):
            self.assertTrue(bt.nintendo_pad({"Alias": name}))
            self.assertEqual(bt.kind_of({"Name": name}), "pad")
        self.assertFalse(bt.nintendo_pad({"Name": "Joy-Con 2 (L)"}))
        self.io.device.clear()
        self.io.device.update(Name="Nintendo RVL-CNT-01-TR", Address=MAC)
        self.send("scan")
        self.send("pair", id=MAC)
        self.io.device.update(Paired=True, Connected=True)
        self.io.pending[0][2]()
        self.assertEqual([x[1] for x in self.io.pending], ["Pair", "Connect"])
        error = Mock()
        error.get_dbus_name.return_value = "org.bluez.Error.AlreadyConnected"
        self.io.pending[1][3](error)
        self.assertEqual(self.c.message, "Verbunden.")

    def test_two_pro_pads_connect_input_only_for_the_selected_device(self):
        self.assertIsNone(bt.kind_of(dict(Name='GGiking')))
        self.assertIsNone(bt.kind_of(dict(Name='GGiking', UUIDs=['audio'])))
        self.assertEqual(bt.kind_of(dict(Name='GGiking', UUIDs=[bt.HOG])), 'pad')
        for label in ('Pro Controller', 'GGiking Wireless Pro Controller', 'Nintendo Switch Pro Controller'):
            self.assertEqual(bt.kind_of(dict(Alias=label)), 'pad')
            self.assertFalse(bt.reconnectable(dict(Name=label, Trusted=True, Bonded=True)))
            self.assertTrue(bt.reconnectable(dict(Name=label, Trusted=True, Bonded=True, UUIDs=[bt.HID])))
            self.assertEqual(bt.kind_of(dict(Name=label, Icon='input-keyboard')), 'keyboard')
        self.io.device.update(Name="Pro Controller")
        other = dict(self.io.device, Address="11:22:33:44:55:88")
        path = A + "/dev_" + other["Address"].replace(":", "_")
        self.io.tree[path] = {bt.DEVICE: other}
        self.assertEqual(len(self.send("scan")["devices"]), 2)
        self.assertTrue(self.send("pair", id=other["Address"])["busy"])
        other.update(Paired=True, Connected=True)
        self.io.pending[0][2]()
        self.assertEqual([x[:2] for x in self.io.pending], [(path,"Pair"),(path,"Connect")])
        self.assertTrue(other["Trusted"])
        self.assertNotIn("Trusted", self.io.device)
        self.io.pending[1][2]()
        self.assertFalse(self.send("status")["busy"])

    def test_select_known_live_gamepad_completes_hid_directly(self):
        self.io.device.update(Name="Pro Controller", Connected=True, Paired=True, UUIDs=[bt.PNP])
        self.io.tree[D]["org.bluez.Input1"] = {"ReconnectMode": "device"}
        self.send("connect", id=MAC)
        self.assertTrue(self.io.device["Trusted"])
        self.assertEqual(self.io.pending[-1][:2], (D, "ConnectProfile"))
        self.io.pending[-1][2]()
        self.assertFalse(self.send("status")["busy"])

    def test_wireless_controller_pair_starts_one_tracked_input_job_immediately(self):
        self.io.device.update(Name="Wireless Controller", Class=0x2508, UUIDs=[bt.HID])
        self.send("scan")
        self.send("pair", id=MAC)
        self.io.device.update(Connected=True, Paired=True, Bonded=True)
        with patch.object(bt, "input_status", return_value=bt.InputStatus("missing")):
            self.io.pending[0][2]()
            self.c.tick()
            self.assertTrue(self.io.device["Trusted"])
            self.assertEqual([x[:2] for x in self.io.pending], [(D, "Pair"), (D, "ConnectProfile")])
            self.io.pending[1][2]()
            row = self.send("status")["devices"][0]
            self.assertIsNone(row["playerId"])
            self.assertEqual(row["inputAction"], "retry")

    def test_connected_wireless_pair_after_scan_then_cold_boot_and_hotplug(self):
        # A tetherless link can remain after discovery stops. No scan,
        # automatic trust, or controller event is needed to show the action.
        self.io.device.update(Name="Wireless Controller", Class=0x2508, Connected=True,
                              UUIDs=[bt.HID], AddressType="public")
        self.c.tick()
        self.c.started -= 20
        self.c.tick()
        row, = self.send("status")["devices"]
        self.assertEqual((row["inputAction"], row["playerId"], row["paired"]), ("unpaired",None,False))
        self.assertFalse(self.io.pending or self.io.calls)
        self.assertTrue(self.send("pair", id=MAC)["busy"])
        self.assertFalse(self.send("pair", id=MAC)["ok"])
        self.assertNotIn("Trusted",self.io.device)
        self.io.device.update(Paired=True, Bonded=True)
        with patch.object(bt, "input_status", return_value=bt.InputStatus("missing")):
            self.io.pending[0][2]()
            self.assertTrue(self.io.device["Trusted"])
            self.assertEqual([x[:2] for x in self.io.pending], [(D,"Pair"), (D,"ConnectProfile")])
            # Only BlueZ's persisted device survives a kiosk reboot.
            cold = Radio()
            cold.device.update(self.io.device, Connected=False, UUIDs=[bt.PNP])
            boot = bt.Controller(cold)
            boot.tick()
            boot.started -= 5
            boot.tick()
            self.assertEqual([x[:2] for x in cold.pending], [(D,"Connect")])
            cold.device.update(Connected=True, UUIDs=[bt.HID])
            boot.link_changed(D, True)
            boot.tick()
            self.assertEqual(len(cold.pending), 1)
            with patch.object(bt.time, "monotonic", return_value=time.monotonic() + bt.WAKE_GRACE + .1):
                boot.tick()
            self.assertEqual(cold.pending[-1][:2], (D,"ConnectProfile"))
            self.assertIsNone(boot.state()["devices"][0]["playerId"])
            for wired in (False,True):
                pad = dict(bus=5, id="a"*32, address=MAC)
                pads = [dict(bus=3, id="b"*32, address=None),pad] if wired else [pad]
                players = bt.player_slots._resolve(pads,[None]*4,[],None)
                bt.player_slots.snapshot.return_value = players
                boot.tick()
                self.assertEqual(boot.state()["devices"][0]["playerId"], pad["id"])
                self.assertEqual((pad["slot"],pad["master"]), (2,False) if wired else (1,True))
            self.assertFalse(boot.profiles or cold.calls)
            self.assertEqual(len(cold.pending),2)

    def waiting_pad(self, **props):
        self.io.device.update(Name="Wireless Controller", Class=0x2508, Connected=True,
                              AddressType="public", Paired=False, Bonded=False, UUIDs=[bt.HID])
        self.io.device.update(props)
        self.c.tick()

    def pair_error(self, name):
        error = Mock()
        error.get_dbus_name.return_value = name if "." in name else bt.BLUEZ + ".Error." + name
        error.get_dbus_message.return_value = "private device details"
        self.io.pending[-1][3](error)

    @patch.object(bt, "input_status", return_value=bt.InputStatus("missing"))
    def test_explicit_pair_keeps_bondable_only_for_selected_radio(self, _input):
        radio2 = dict(Powered=True, Pairable=True, Discoverable=True)
        self.io.tree["/org/bluez/hci1"] = {bt.ADAPTER: radio2}
        self.waiting_pad()
        for cmd in ("status", "scan"):
            self.send(cmd)
            self.assertFalse(self.io.radio["Pairable"] or radio2["Pairable"])
        self.assertFalse(self.send("pair", id="00:11:22:33:44:55")["ok"])
        self.assertFalse(self.io.radio["Pairable"])
        self.assertEqual(self.send("pair", id=MAC)["pairingId"], MAC)
        self.assertTrue(self.io.radio["Pairable"])
        self.c.tick()
        self.assertFalse(self.c.ask(D+"0", "confirm", done=self.ok))
        self.assertTrue(self.c.ask(D, "confirm", "035271", self.ok, self.no))
        prompt = self.send("status")["prompt"]
        self.assertFalse(radio2["Pairable"] or self.io.radio["Discoverable"])
        self.send("accept", token=prompt["token"])
        self.c.tick()
        # Simulate a pad which retains the key only if the host requests bonding.
        self.io.device.update(Paired=True, Bonded=self.io.radio["Pairable"])
        self.io.pending[0][2]()
        self.assertFalse(self.io.radio["Pairable"])
        row, = self.send("status")["devices"]
        self.assertTrue(row["trusted"] and row["bonded"])
        self.assertIsNone(row["playerId"])
        self.assertEqual([x[1] for x in self.io.pending], ["Pair", "ConnectProfile"])

    def test_pair_window_off_after_abort_timeout_radio_or_device_loss(self):
        for event in ("reject","stop","timeout","power","changed","adapter","blocked","expired"):
            with self.subTest(event=event):
                self.io = Radio()
                self.c = bt.Controller(self.io)
                self.waiting_pad()
                self.assertTrue(self.send("pair", id=MAC)["busy"])
                self.assertTrue(self.io.radio["Pairable"])
                if event == "reject":
                    self.c.ask(D,"confirm","",self.ok,self.no)
                    self.send("reject",token=self.c.challenge[0]["token"])
                elif event == "stop":
                    self.send("stop")
                elif event == "timeout":
                    with patch.object(bt.time, "monotonic",return_value=time.monotonic()+bt.PAIR_WINDOW+1):
                        self.c.tick()
                else:
                    if event == "power":
                        self.io.radio["Powered"]=False
                    elif event == "changed":
                        self.io.device["Address"]="00:11:22:33:44:55"
                    elif event == "adapter":
                        self.io.tree.clear()
                    elif event == "blocked":
                        self.io.device["Blocked"]=True
                    else:
                        self.io.radio["Pairable"]=False
                    self.c.tick()
                self.assertFalse(self.c.pending or self.c.pair_adapter)
                if event != "adapter":
                    self.assertFalse(self.io.radio["Pairable"])
                self.io.device.update(Paired=True,Bonded=True)
                self.io.pending[0][2]()
                self.assertNotIn("Trusted",self.io.device)

    def test_failed_radio_setup_prevents_pair_and_close_failure_recovers(self):
        self.waiting_pad()
        with patch.object(self.io, "set", side_effect=OSError()):
            self.assertEqual(self.send("pair",id=MAC)["pairError"],"Window")
            self.assertFalse(self.io.pending or self.c.pending)
        self.send("pair",id=MAC)
        with patch.object(self.io, "set", side_effect=OSError()):
            self.pair_error("AuthenticationRejected")
        self.assertTrue(self.io.radio["Pairable"])
        state=self.send("status")
        self.assertFalse(self.io.radio["Pairable"])
        self.assertNotIn("private device details",str(state))
        self.assertEqual(state["pairError"],"AuthenticationRejected")
        self.assertFalse(state["busy"] or state["pairingId"])
        self.assertEqual([x[1] for x in self.io.pending],["Pair"])
        self.assertFalse(self.send("scan")["pairError"])

    def test_pair_retry_once_only_for_same_idle_target(self):
        for event in ("busy","abort","same","replaced","input","bonded"):
            with self.subTest(event=event):
                self.io=Radio()
                self.c=bt.Controller(self.io)
                bt.player_slots.snapshot.return_value=[]
                self.waiting_pad()
                self.send("pair",id=MAC)
                self.pair_error("InProgress")
                self.assertEqual(self.c.state()["pairingId"],MAC)
                self.assertTrue(self.io.radio["Pairable"])
                if event=="abort":
                    self.send("stop")
                if event=="input":
                    bt.player_slots.snapshot.return_value=[dict(bus=5,id="a"*32,address=MAC)]
                if event=="replaced":
                    self.io.device["Address"]="00:11:22:33:44:55"
                if event=="bonded":
                    self.io.device.update(Bonded=True,Paired=True)
                with patch.object(bt.time,"monotonic",return_value=time.monotonic()+2):
                    self.c.tick()
                if event in ("same","busy"):
                    self.assertEqual([x[1] for x in self.io.pending],["Pair","Pair"])
                    if event=="busy":
                        self.pair_error("Busy")
                        self.assertEqual(self.c.state()["pairError"],"Busy")
                    else:
                        self.io.device.update(Paired=True,Bonded=True)
                        self.io.pending[-1][2]()
                else:
                    self.assertEqual(sum(call[1]=="Pair" for call in self.io.pending),1)
                self.assertFalse(self.io.radio["Pairable"] or self.c.pending)
                self.assertEqual(bool(self.io.device.get("Trusted")),event in ("same","bonded"))
                self.assertNotIn("CancelPairing",[x[1] for x in self.io.calls])

    def test_no_reply_cancels_only_same_outstanding_pair(self):
        for changed in (False, True):
            self.io=Radio()
            self.c=bt.Controller(self.io)
            self.waiting_pad()
            self.send("pair",id=MAC)
            if changed:
                self.io.device["Address"]="00:11:22:33:44:55"
            self.pair_error("org.freedesktop.DBus.Error.NoReply")
            self.assertFalse(self.c.pending or self.io.radio["Pairable"])
            self.assertEqual([c[1] for c in self.io.calls],[] if changed else ["CancelPairing"])
            self.assertEqual(self.c.state()["pairError"],"Changed" if changed else "NoReply")

    def test_confirmed_bond_survives_timeout_stop_and_expired_window(self):
        for event in ("timeout", "stop", "window", "partial", "challenge"):
            with self.subTest(event=event), patch.object(bt.time, "monotonic", return_value=100) as now:
                self.io = Radio()
                self.c = bt.Controller(self.io)
                self.waiting_pad()
                self.send("pair", id=MAC)
                if event == "challenge":
                    self.assertTrue(self.c.ask(D, "confirm", "", self.ok, self.no))
                self.io.device.update(Paired=event != "partial", Bonded=True)
                if event == "stop":
                    self.send("stop")
                elif event == "window":
                    self.io.radio.update(Pairable=False)
                    self.c.tick()
                else:
                    now.return_value += bt.PAIR_WINDOW
                    self.io.pending[0][3](TimeoutError())
                self.assertFalse(self.io.calls, "CancelPairing can unpair an already bonded pad")
                self.assertEqual(bool(self.io.device.get("Trusted")), event in ("timeout", "window"))
                self.assertFalse(self.c.pending or self.io.radio["Pairable"])

    @patch.object(bt, "input_status", return_value=bt.InputStatus("missing"))
    def test_explicit_pair_rebuilds_only_stale_temporary_wireless_link(self, _status):
        for sparse in (True, False):
            with self.subTest(sparse=sparse):
                self.io = Radio()
                self.c = bt.Controller(self.io)
                self.waiting_pad(Paired=True, Trusted=True, ServicesResolved=True)
                if sparse:
                    self.io.device.pop("Class")
                    self.io.device.pop("Icon")
                row, = self.send("status")["devices"]
                self.assertTrue(row["temporary"] and row["restartPair"])
                self.assertFalse(self.send("connect", id=MAC)["ok"])
                self.assertFalse(self.io.pending)
                self.assertEqual(self.send("pair", id=MAC)["pairingId"], MAC)
                self.assertEqual([x[:2] for x in self.io.pending], [(D, "Disconnect")])
                self.assertFalse(self.io.radio["Pairable"])
                self.io.pending[0][2]()
                self.io.device.update(Connected=False)
                self.c.tick()
                self.assertEqual(len(self.io.pending), 1)
                self.io.device.update(Paired=False)
                self.c.tick()
                self.assertTrue(self.io.radio["Pairable"])
                self.assertEqual([x[:2] for x in self.io.pending], [(D, "Disconnect"), (D, "Pair")])
                self.io.pending[0][3](TimeoutError())  # Late completion cannot cancel the new Pair.
                self.io.device.update(Paired=True, Bonded=True, Connected=True)
                self.io.pending[1][2]()
                self.assertTrue(self.io.device["Trusted"])
                self.assertFalse(self.io.radio["Pairable"] or self.io.calls)
                self.assertFalse(self.c.pair_error)

    @patch.object(bt, "input_status", return_value=bt.InputStatus("missing"))
    def test_temporary_link_rebuild_detects_player_arriving_between_click_and_disconnect(self, _status):
        self.waiting_pad(Paired=True, ServicesResolved=True)
        player = dict(bus=5, id="a"*32, address=MAC)
        bt.player_slots.snapshot.side_effect = [[], [player], [player]]
        result = self.send("pair", id=MAC)
        self.assertEqual(result["pairError"], "Changed")
        self.assertEqual(result["devices"][0]["playerId"], player["id"])
        self.assertFalse(self.io.pending or self.io.calls or self.io.radio["Pairable"])

    @patch.object(bt, "input_status", return_value=bt.InputStatus("missing"))
    def test_temporary_link_rebuild_never_pairs_after_cancellation_or_change(self, _status):
        for event in ("stop", "timeout", "removed", "replacement", "blocked", "bonded", "usb", "failure"):
            with self.subTest(event=event), patch.object(bt.time, "monotonic", return_value=100) as now:
                self.io = Radio()
                self.c = bt.Controller(self.io)
                bt.player_slots.snapshot.return_value = []
                self.waiting_pad(Paired=True, ServicesResolved=True)
                self.send("pair", id=MAC)
                self.io.device.update(Connected=False, Paired=False)
                if event == "stop":
                    self.send("stop")
                elif event == "timeout":
                    now.return_value += 6
                elif event == "removed":
                    self.io.tree.pop(D)
                elif event == "replacement":
                    self.io.device["Address"] = "00:11:22:33:44:55"
                elif event == "blocked":
                    self.io.device["Blocked"] = True
                elif event == "bonded":
                    self.io.device["Bonded"] = True
                elif event == "usb":
                    bt.player_slots.snapshot.return_value = [dict(bus=3, id="a"*32, address=MAC)]
                elif event == "failure":
                    self.io.pending[0][3](RuntimeError())
                self.c.tick()
                self.io.pending[0][2]()
                self.c.tick()
                self.assertEqual([x[:2] for x in self.io.pending], [(D, "Disconnect")])
                self.assertFalse(self.c.pending or self.io.calls or self.io.radio["Pairable"])
                self.assertNotIn("Trusted", self.io.device)

    @patch.object(bt, "input_status")
    def test_temporary_link_rebuild_excludes_other_families_or_partial_inputs(self, status):
        for changes in (dict(Name="Pro Controller"), dict(Name="Xbox Wireless Controller"),
                        dict(UUIDs=[bt.HID, "audio"]), dict(UUIDs=[bt.HID, bt.HOG]),
                        dict(ServicesResolved=False), dict(AddressType="random"), dict(CablePairing=True),
                        dict(Bonded=True), dict(Modalias="usb:v054Cp0CE6d0100"), {}):
            with self.subTest(changes=changes):
                status.return_value = bt.InputStatus("missing" if changes else "initializing")
                self.io = Radio()
                self.c = bt.Controller(self.io)
                self.waiting_pad(**dict({"Paired":True, "ServicesResolved":True}, **changes))
                self.send("pair", id=MAC)
                self.assertFalse(self.io.calls)
                self.assertNotIn("Disconnect", [x[1] for x in self.io.pending])

    @patch.object(bt, "input_status", return_value=bt.InputStatus("missing"))
    def test_classic_session_alone_never_grants_trust_or_starts_background_profiles(self, _status):
        for name in ("Wireless Controller", "GGiking Wireless Pro Controller", "Xbox Wireless Controller"):
            with self.subTest(name=name), patch.object(bt.time, "monotonic", return_value=100) as now:
                self.io = Radio()
                self.c = bt.Controller(self.io)
                self.waiting_pad(Name=name)
                self.io.device.pop("Class")
                self.io.device.pop("Icon")
                self.send("pair", id=MAC)
                self.io.device["Paired"] = True
                self.io.pending[0][2]()
                self.assertNotIn("Trusted", self.io.device)
                self.io.device["Trusted"] = True  # stale flag from an earlier version
                now.return_value += 7
                self.c.tick()
                self.assertEqual(self.c.pair_error, "Bond")
                row, = self.send("status")["devices"]
                self.assertTrue(row["temporary"])
                self.assertEqual(row["inputAction"], "temporary")
                self.io.device["Connected"] = False
                now.return_value += 60
                self.c.tick()
                self.assertEqual([x[1] for x in self.io.pending], ["Pair"])
                self.assertFalse(self.send("connect", id=MAC)["ok"])
                row, = self.send("scan")["devices"]
                self.assertTrue(row["canPair"] and row["temporary"])

    @patch.object(bt, "input_status", return_value=bt.InputStatus("missing"))
    def test_disconnected_temporary_pad_repair_requires_new_scan(self, _input):
        self.waiting_pad(Paired=True,Connected=False)
        self.assertFalse(self.send("pair",id=MAC)["ok"])
        row,=self.send("scan")["devices"]
        self.assertTrue(row["canPair"])
        self.assertTrue(self.send("pair",id=MAC)["busy"])
        self.io.device.update(Paired=True,Bonded=True,Connected=True,UUIDs=[bt.PNP])
        self.io.pending[0][2]()
        self.assertEqual([call[1] for call in self.io.pending],["Pair","Connect"])
        self.assertFalse(self.io.radio["Pairable"])

    def le_pair(self, address_type="random", *, reply=True):
        self.io = Radio()
        self.c = bt.Controller(self.io)
        self.io.device.update(Name="Xbox Controller", AddressType=address_type, UUIDs=[bt.HOG],
                              Paired=False, Bonded=False, Trusted=False, Connected=False)
        self.send("scan")
        self.send("pair", id=MAC)
        self.io.device.update(Connected=True, Paired=True)
        if not reply:
            return
        self.io.pending[0][2]()
        self.assertTrue(self.io.radio["Pairable"])
        self.assertFalse(self.io.device["Trusted"])
        self.assertEqual(self.c.pending[0], "bond")

    def test_le_pair_reply_alone_never_confirms_or_trusts_the_gamepad(self):
        for transport in ("public", "random"):
            for event in ("disconnected", "removed", "timeout", "stop", "reject", "blocked", "expired"):
                with self.subTest(transport=transport, event=event), \
                        patch.object(bt.time, "monotonic", return_value=100) as now:
                    self.le_pair(transport)
                    if event == "disconnected":
                        self.io.device.update(Connected=False, Paired=False)
                        now.return_value += 7
                    elif event == "removed":
                        self.io.tree.pop(D)
                    elif event == "timeout":
                        now.return_value += 7
                    elif event == "stop":
                        self.send("stop")
                    elif event == "blocked":
                        self.io.device["Blocked"] = True
                    elif event == "expired":
                        self.io.radio["Pairable"] = False
                    elif event == "reject":
                        self.assertTrue(self.c.ask(D, "confirm", "", self.ok, self.no))
                        self.send("reject", token=self.c.challenge[0]["token"])
                    self.c.tick()
                    self.assertFalse(self.c.pending or self.c.challenge or self.io.radio["Pairable"])
                    self.assertFalse(self.io.device["Trusted"])
                    self.assertNotEqual(self.c.message, "Gekoppelt.")
                    self.assertEqual([x[1] for x in self.io.pending], ["Pair"])
                    self.assertNotIn("RemoveDevice", [x[1] for x in self.io.calls])

    def test_le_post_pair_challenge_needs_explicit_consent_on_selected_target_and_bond(self):
        with patch.object(bt.time, "monotonic", return_value=100) as now:
            self.le_pair()
            self.assertFalse(self.c.ask(D+"0", "confirm", "", self.ok, self.no))
            self.assertFalse(self.c.ask(D, "display", "123456"))
            self.assertFalse(self.c.hold_hid(D, bt.HID, self.ok, self.no))
            self.assertTrue(self.c.ask(D, "confirm", "123456", self.ok, self.no))
            self.io.device["Bonded"] = True
            now.return_value += 10
            self.c.tick()
            self.assertFalse(self.io.device["Trusted"] or self.ok.called)
            self.assertTrue(self.io.radio["Pairable"])
            self.send("accept", token=self.c.challenge[0]["token"])
            self.ok.assert_called_once()
            self.assertFalse(self.c.ask(D, "confirm", "", self.ok, self.no))
            self.c.tick()
            self.assertTrue(self.io.device["Trusted"])
            self.assertFalse(self.c.pending or self.io.radio["Pairable"])
            self.assertEqual([x[1] for x in self.io.pending], ["Pair"])

    def test_le_challenge_survives_early_reply_but_never_agent_cancel(self):
        for accept in (False, True):
            with self.subTest(accept=accept):
                self.le_pair(reply=False)
                self.assertTrue(self.c.ask(D, "confirm", "", self.ok, self.no))
                token = self.c.challenge[0]["token"]
                self.io.pending[0][2]()
                self.assertEqual(self.c.challenge[0]["token"], token)
                self.assertFalse(self.io.device["Trusted"])
                if accept:
                    self.send("accept", token=token)
                else:
                    self.c.agent_cancelled()
                    self.assertFalse(self.send("accept", token=token)["ok"])
                self.io.device["Bonded"] = True
                self.c.tick()
                self.assertEqual(self.io.device["Trusted"], accept)
                self.assertFalse(self.io.radio["Pairable"])
        self.ok.assert_called_once()

    def test_le_identity_resolution_can_arrive_with_authorization(self):
        for reply in (False, True):
            with self.subTest(reply=reply):
                self.le_pair(reply=reply)
                self.io.device.update(Address="77:22:33:44:55:66", AddressType="public")
                self.assertTrue(self.c.ask(D, "confirm", "", self.ok, self.no))
                token = self.c.challenge[0]["token"]
                self.io.device.update(Address=MAC, Bonded=True)
                self.assertFalse(self.send("accept", token=token)["ok"])
                self.io.pending[0][2]()  # late reply must remain harmless
                self.assertFalse(self.io.device["Trusted"])
        self.ok.assert_not_called()
        self.assertEqual(self.no.call_count, 2)

    def test_delayed_le_bond_accepts_one_identity_resolution_on_same_object_only(self):
        for case in ("resolved", "static", "changed_twice", "duplicate", "moved", "disconnected"):
            with self.subTest(case=case):
                self.le_pair("public" if case == "static" else "random")
                peer = "77:22:33:44:55:66"
                if case != "disconnected":
                    self.io.device.update(Address=peer, AddressType="public")
                if case == "changed_twice":
                    self.c.tick()
                    self.io.device["Address"] = MAC
                elif case == "moved":
                    self.io.tree[D+"0"] = self.io.tree.pop(D)
                elif case == "duplicate":
                    self.io.tree[D+"0"] = {bt.DEVICE: dict(self.io.device)}
                elif case == "disconnected":
                    self.io.device["Connected"] = False
                self.io.device["Bonded"] = True
                self.c.tick()
                self.assertEqual(self.io.device["Trusted"], case in ("resolved","disconnected"))
                self.assertFalse(self.io.radio["Pairable"])
                self.assertEqual([x[1] for x in self.io.pending],
                                 ["Pair", "Connect"] if case == "disconnected" else ["Pair"])

    def test_le_temporary_status_permits_explicit_scan_retry_but_never_disconnects(self):
        self.le_pair()
        self.send("stop")
        row, = self.send("status")["devices"]
        self.assertTrue(row["temporary"])
        self.assertNotIn("restartPair", row)
        self.io.device.update(Connected=False, Trusted=True)
        self.assertFalse(self.send("connect", id=MAC)["ok"])
        self.assertFalse(self.send("pair", id=MAC)["ok"])
        self.assertFalse(bt.reconnectable(self.io.device))
        row, = self.send("scan")["devices"]
        self.assertTrue(row["canPair"])
        self.assertTrue(self.send("pair", id=MAC)["busy"])
        self.assertEqual([x[1] for x in self.io.pending], ["Pair", "Pair"])

    def test_temporary_pair_is_not_persistent_until_bluez_confirms_the_bond(self):
        self.io.device.update(Name="Wireless Controller", Class=0x2508, Connected=True,
                              UUIDs=[bt.HID], Paired=True, Bonded=False)
        row, = self.send("status")["devices"]
        self.assertEqual((row["inputAction"],row["bonded"],row["trusted"]), ("temporary",False,False))
        self.assertTrue(self.send("pair",id=MAC)["busy"])
        self.io.pending[-1][2]()
        self.c.tick()
        self.assertNotIn("Trusted",self.io.device)
        self.assertEqual(self.c.pending[0],"bond")
        self.assertEqual(len(self.io.pending),1)
        self.io.device.update(Bonded=True)
        with patch.object(bt, "input_status", return_value=bt.InputStatus("missing")):
            self.c.tick()
            status = self.send("status")
            row, = status["devices"]
            self.assertTrue(row["bonded"] and row["trusted"])
            self.assertFalse(status["busy"])
            self.assertEqual([x[:2] for x in self.io.pending], [(D,"Pair"),(D,"ConnectProfile")])

    def test_temporary_pair_finishes_on_bond_before_pair_reply(self):
        # Already paired but not yet bonded: the Bonded property can be
        # the only completion signal. The Pair callback may time out later.
        self.io.device.update(Name="Wireless Controller", Class=0x2508, Connected=True,
                              AddressType="public", Paired=True, Bonded=False, UUIDs=[bt.HID])
        with patch.object(bt, "input_status", return_value=bt.InputStatus("missing")):
            self.assertTrue(self.send("pair", id=MAC)["busy"])
            pair = self.io.pending[0]
            self.c.tick()
            self.assertNotIn("Trusted", self.io.device)
            self.io.device["Bonded"] = True
            self.c.tick()
            self.assertTrue(self.io.device.get("Trusted"))
            self.assertFalse(self.c.pending)
            self.assertEqual([x[:2] for x in self.io.pending], [(D, "Pair"), (D, "ConnectProfile")])
            before = self.c.message
            pair[3](TimeoutError())
            self.assertEqual(self.c.message, before)
            self.assertEqual(len(self.io.pending), 2)

    def test_early_bond_never_bypasses_challenge_or_accepts_changed_peer(self):
        self.io.device.update(Name="Wireless Controller", Class=0x2508, Connected=True,
                              AddressType="public", Paired=True, Bonded=False, UUIDs=[bt.HID])
        self.assertTrue(self.send("pair", id=MAC)["busy"])
        self.assertTrue(self.c.ask(D, "confirm", "345678", self.ok, self.no))
        self.io.device["Bonded"] = True
        self.c.tick()
        self.assertNotIn("Trusted", self.io.device)
        self.assertTrue(self.c.challenge)
        self.send("stop")
        self.no.assert_called_once()
        self.io.device["Bonded"] = False
        self.assertTrue(self.send("pair", id=MAC)["busy"])
        self.io.device.update(Bonded=True, Address="AA:BB:CC:DD:EE:FF")
        self.c.tick()
        self.io.pending[-1][2]()
        self.assertNotIn("Trusted", self.io.device)
        self.assertEqual([x[1] for x in self.io.pending], ["Pair", "Pair"])

    def test_stop_wins_over_new_bond_in_same_refresh(self):
        self.io.device.update(Name="Wireless Controller", Class=0x2508, Connected=True,
                              AddressType="public", Bonded=False)
        self.send("pair", id=MAC)
        self.io.pending[0][2]()
        self.assertEqual(self.c.pending[0], "bond")
        self.io.device.update(Paired=True, Bonded=True, Connected=False)
        self.assertFalse(self.send("stop")["busy"])
        self.c.tick()
        self.assertNotIn("Trusted", self.io.device)
        self.assertEqual([x[1] for x in self.io.pending], ["Pair"])
        self.assertFalse(self.io.calls)

    def test_signal_racing_confirmation_cannot_auto_accept_or_cancel_a_replacement(self):
        self.io.device.update(Name="Wireless Controller", Class=0x2508, Connected=True,
                              AddressType="public", Paired=True, Bonded=False, UUIDs=[bt.HID])
        self.send("pair", id=MAC)
        self.io.device.update(Bonded=True)
        self.assertTrue(self.c.ask(D, "confirm", "345678", self.ok, self.no))
        self.assertNotIn("Trusted", self.io.device)
        self.send("stop")
        self.io.device.update(Connected=False)
        self.send("connect", id=MAC)
        self.io.device.update(Address="AA:BB:CC:DD:EE:FF", Connected=True)
        self.send("stop")
        self.assertFalse(self.c.paused)
        self.assertNotIn("Disconnect", [action for _, action, _ in self.io.calls])

    def test_authorize_only_same_fresh_bond_while_input_service_is_arriving(self):
        self.io.device.update(Name="Wireless Controller", Class=0x2508, Connected=True,
                              AddressType="public", Paired=False, Bonded=False, UUIDs=[bt.HID])
        self.send("pair", id=MAC)
        self.io.device.update(Paired=True)
        self.io.pending[-1][2]()
        self.assertFalse(self.c.authorize_input(D,bt.HID))
        self.io.device.update(Bonded=True)
        self.assertFalse(self.c.authorize_input(D + "0",bt.HID))
        self.assertFalse(self.c.authorize_input(D,bt.PNP))
        self.assertNotIn("Trusted",self.io.device)
        self.assertTrue(self.c.authorize_input(D,bt.HID))
        self.assertTrue(self.io.device["Trusted"])
        self.assertFalse(self.c.authorize_input(D,bt.HID))

    def test_queued_authorization_after_bond_is_scoped_to_single_live_link(self):
        for scenario in ("live","blocked","revoked","expired","reconnected"):
            self.c = bt.Controller(self.io)
            self.io.device.update(Name="Wireless Controller", Class=0x2508, Connected=True,
                                  Paired=False, Bonded=False, Trusted=False, Blocked=False, UUIDs=[bt.HID])
            self.send("pair", id=MAC)
            self.io.device.update(Paired=True, Bonded=True)
            self.io.pending[-1][2]()
            if scenario=="blocked":
                self.io.device.update(Blocked=True)
            if scenario=="revoked":
                self.io.device.update(Trusted=False)
            if scenario=="reconnected":
                self.c.link_changed(D,False)
                self.c.link_changed(D,True)
            with patch.object(bt.time, "monotonic",return_value=time.monotonic()+(10 if scenario=="expired" else 0)):
                self.assertFalse(self.c.authorize_input(D+"0",bt.HID))
                self.assertFalse(self.c.authorize_input(D,bt.PNP))
                self.assertEqual(self.c.authorize_input(D,bt.HID),scenario=="live",scenario)
                self.assertFalse(self.c.authorize_input(D,bt.HID))

    def test_early_service_waits_briefly_for_same_bond_without_approving_a_partial_link(self):
        for event in ("confirmed", "stop", "blocked", "reconnect", "expired", "replaced"):
            with self.subTest(event=event), patch.object(bt.time, "monotonic", return_value=100) as now:
                self.io = Radio()
                self.c = bt.Controller(self.io)
                accepted, denied = Mock(), Mock()
                self.waiting_pad()
                self.send("pair", id=MAC)
                self.io.device["Paired"] = True
                self.io.pending[0][2]()
                self.assertFalse(self.c.authorize_input(D, bt.HID))
                self.assertFalse(self.c.hold_hid(D, bt.HOG, accepted, denied))
                self.assertFalse(self.c.hold_hid(D+"0", bt.HID, accepted, denied))
                self.assertTrue(self.c.hold_hid(D, bt.HID, accepted, denied))
                self.c.tick()
                self.assertFalse(accepted.called or denied.called)
                if event == "stop":
                    self.send("stop")
                elif event == "blocked":
                    self.io.device["Blocked"] = True
                elif event == "reconnect":
                    self.c.link_changed(D, False)
                    self.c.link_changed(D, True)
                elif event == "expired":
                    now.return_value += 1
                    self.c.tick()
                elif event == "replaced":
                    self.io.device["Address"] = "00:11:22:33:44:55"
                self.io.device["Bonded"] = True
                self.c.tick()
                self.assertEqual(accepted.call_count, int(event == "confirmed"))
                self.assertEqual(denied.call_count, int(event != "confirmed"))
                self.assertIsNone(self.c.held_hid)
                if event == "confirmed":
                    self.assertFalse(self.c.authorize_input(D, bt.HID))

    def test_stop_wins_over_usb_confirmation_before_and_after_refresh(self):
        self.io.device.update(Modalias="usb:v054Cp09CCd0001", Connected=False)
        with patch.object(bt, "cable_nodes", return_value=[(None, "09cc")]):
            for immediate in (False, True):
                self.io.device["CablePairing"] = False
                self.send("usb")
                self.assertTrue(self.c.ask(D, "usb", "", self.ok, self.no))
                self.send("accept", token=self.c.challenge[0]["token"])
                self.assertEqual(self.c.pending[0], "usb")
                self.io.device["CablePairing"] = immediate
                self.assertFalse(self.send("stop")["busy"])
                self.io.device["CablePairing"] = True
                self.c.tick()
                self.assertNotIn("Trusted", self.io.device)

    def test_stop_after_connected_before_connect_reply_keeps_bonded_pad(self):
        self.io.device.update(Name="Wireless Controller", Class=0x2508, Connected=False,
                              AddressType="public", Paired=True, Bonded=True, Trusted=True, UUIDs=[bt.HID])
        self.assertTrue(self.send("connect", id=MAC)["busy"])
        self.assertEqual(self.io.pending[0][:2], (D, "Connect"))
        self.io.device["Connected"] = True
        self.assertFalse(self.send("stop")["busy"])
        self.io.pending[0][3](TimeoutError())
        self.assertFalse(self.c.paused or self.io.calls)
        self.assertTrue(self.io.device["Trusted"])

    def test_panel_close_after_pair_is_not_manual_cancellation(self):
        self.io.device.update(Name="Wireless Controller", Class=0x2508, AddressType="public",
                              UUIDs=[bt.HID], Connected=False)
        self.send("scan")
        self.send("pair", id=MAC)
        self.io.device.update(Paired=True, Bonded=True)
        self.io.pending[0][2]()
        self.assertEqual(self.io.pending[-1][:2], (D, "Connect"))
        row, = self.send("close")["devices"]
        self.assertEqual(row["autoLink"], "trying")
        self.assertFalse(self.io.radio["Pairable"] or self.c.paused)
        self.assertNotIn("Disconnect", [x[1] for x in self.io.calls])
        self.io.device.update(Connected=True)
        self.io.pending[-1][2]()
        bt.player_slots.snapshot.return_value = [dict(bus=5, id="a"*32, address=MAC)]
        self.c.tick()
        self.assertEqual(self.send("status")["devices"][0]["playerId"], "a"*32)

    def test_close_cancels_unconfirmed_pair_and_explicit_stop_still_pauses(self):
        self.send("scan")
        self.send("pair", id=MAC)
        self.assertFalse(self.send("close")["busy"])
        self.assertFalse(self.io.radio["Pairable"])
        self.io.device.update(Paired=True, Bonded=True)
        self.io.pending[0][2]()
        self.assertNotIn("Trusted", self.io.device)
        self.assertEqual(self.send("status")["devices"][0]["autoLink"], "permission")
        self.send("connect", id=MAC)
        self.assertEqual(self.send("stop")["devices"][0]["autoLink"], "paused")
        self.assertEqual(self.io.calls[-1][1], "Disconnect")

    def test_trust_only_for_connected_bonded_gamepad_without_disturbing_input(self):
        self.io.device.update(Name="Wireless Controller", Class=0x2508, Connected=True,
                              AddressType="public", Paired=True, Bonded=True, Trusted=False, UUIDs=[bt.HID])
        bt.player_slots.snapshot.return_value = [dict(bus=5, id="a"*32, address=MAC)]
        for changes in (dict(Connected=False), dict(Blocked=True), dict(Bonded=False),
                        dict(Paired=False, Bonded=False, CablePairing=True),
                        dict(Class=0x2540, Icon="input-keyboard", Name="Tastatur")):
            with patch.dict(self.io.device, changes):
                self.assertFalse(self.send("trust", id=MAC)["ok"], changes)
                self.assertFalse(self.io.device["Trusted"])
        self.io.device.pop("Bonded")
        self.assertFalse(self.send("trust", id=MAC)["ok"])
        self.io.device["Bonded"] = True
        self.assertTrue(self.send("trust", id=MAC)["ok"])
        self.assertTrue(self.io.device["Trusted"])
        self.assertFalse(self.io.pending or self.io.calls)

    def test_late_bond_does_not_authorize_another_device_or_cancelled_job(self):
        self.io.device.update(Name="Wireless Controller",Class=0x2508,Connected=True,Bonded=False)
        self.send("pair",id=MAC)
        self.io.pending[-1][2]()
        self.send("stop")
        self.io.device.update(Bonded=True)
        self.c.tick()
        self.assertNotIn("Trusted",self.io.device)
        self.io.device.update(Bonded=False)
        self.send("pair",id=MAC)
        self.io.pending[-1][2]()
        self.io.device.update(Bonded=True,Address="AA:BB:CC:DD:EE:FF")
        self.c.tick()
        self.assertNotIn("Trusted",self.io.device)
        self.assertIsNone(self.c.pending)

    def test_no_trust_from_cable_record_or_failed_bond_and_no_scan_replay(self):
        self.io.device.update(Name="Wireless Controller", Class=0x2508, Connected=True, CablePairing=True)
        self.assertTrue(self.send("pair", id=MAC)["busy"])
        self.io.pending[-1][2]()
        self.assertNotIn("Trusted",self.io.device)
        with patch.object(bt.time, "monotonic", return_value=time.monotonic()+10):
            self.c.tick()
        self.assertIn("nicht dauerhaft bestätigt",self.c.message)
        self.io.device.update(CablePairing=False)
        self.assertTrue(self.send("pair",id=MAC)["busy"])
        self.io.pending[-1][3](RuntimeError())
        self.assertNotIn("Trusted",self.io.device)
        self.assertTrue(self.send("disconnect",id=MAC)["busy"])
        self.assertEqual(self.io.pending[-1][:2],(D,"Disconnect"))
        self.io.device.update(Connected=False)
        self.io.pending[-1][2]()
        self.assertFalse(self.send("pair",id=MAC)["ok"])
        self.io.device.update(Connected=True, Bonded=True)
        self.assertFalse(self.send("pair",id=MAC)["ok"])
        self.io.device.update(Bonded=False)
        bt.player_slots.snapshot.return_value=[dict(bus=5, id="a"*32, address=MAC)]
        self.assertFalse(self.send("pair",id=MAC)["ok"])
        self.assertEqual(len(self.io.pending),3)

    def test_idle_hidden_and_disconnect(self):
        self.assertEqual(self.send("status")["devices"], [])
        self.assertEqual(self.io.radio, dict(Powered=True, Pairable=False, Discoverable=False))
        self.assertFalse(self.c.ask(D, "confirm", done=self.ok))
        self.assertFalse(self.send("pair", id=MAC)["ok"])
        self.io.tree.clear()
        self.assertFalse(self.send("status")["available"])
        self.assertFalse(self.send("scan")["ok"])
        self.io.tree[A] = {bt.ADAPTER: dict(Powered=False)}
        self.assertTrue(self.send("enable")["powered"])

    def test_select_confirm_trust_reconnect_forget(self):
        self.assertEqual(self.send("scan")["devices"][0]["id"], MAC)
        self.assertTrue(self.send("pair", id=MAC)["busy"])
        self.assertFalse(self.c.ask(D + "1", "confirm"))
        self.assertTrue(self.c.ask(D, "confirm", "002233", self.ok, self.no))
        prompt = self.send("status")["prompt"]
        self.assertFalse(self.send("accept", token="other")["ok"])
        self.assertEqual(prompt["code"], "002233")
        self.send("accept", token=prompt["token"])
        self.ok.assert_called_once()
        self.assertFalse(self.send("accept", token=prompt["token"])["ok"])
        self.assertNotIn("Trusted", self.io.device)
        self.io.device["Paired"] = True
        self.io.pending[0][2]()
        self.assertEqual([x[1] for x in self.io.pending], ["Pair", "Connect"])
        self.assertTrue(self.io.device["Trusted"])
        self.io.device["Connected"] = True
        self.io.pending[-1][2]()
        self.assertFalse(self.send("status")["busy"])
        self.send("disconnect", id=MAC)
        self.assertEqual(self.io.pending[-1][1], "Disconnect")
        self.io.device["Connected"] = False
        self.io.pending[-1][2]()
        self.c.started -= 15
        self.c.tick()
        self.assertEqual(self.io.pending[-1][1], "Disconnect")
        self.c = bt.Controller(self.io)
        self.c.tick()
        self.c.started -= 15
        self.c.tick()
        self.assertEqual(self.io.pending[-1][1], "Connect")
        self.assertFalse(self.send("forget", id=MAC)["devices"])

    @patch.object(bt, "input_status", return_value=bt.InputStatus("missing"))
    def test_console_switch_can_pair_same_address_while_old_connect_is_outstanding(self, _status):
        for connected in (False, True):
            with self.subTest(connected=connected), patch.object(bt.time, "monotonic", return_value=100):
                self.io = Radio()
                self.c = bt.Controller(self.io)
                self.ok.reset_mock()
                self.waiting_pad(Name="ACEGAMER Wireless Controller", Paired=True, Bonded=True,
                                 Trusted=True, Connected=False)
                self.c.started -= 20
                self.c.tick()
                old, = self.io.pending
                self.assertEqual(old[:2], (D, "Connect"))
                self.assertEqual(self.send("status")["devices"][0]["autoLink"], "trying")
                self.assertFalse(self.send("forget", id=MAC)["devices"])
                self.assertIsNone(self.c.background)
                self.assertIn(MAC, self.c.paused)
                self.send("scan")
                # Same Device1 path, before the next timer poll. Some pads
                # show a temporary key, others already have an incoming ACL.
                fresh = dict(self.io.device, Paired=not connected, Bonded=False,
                             Trusted=False, Connected=connected)
                self.io.tree[D] = {bt.DEVICE: fresh}
                row, = self.send("status")["devices"]
                if not connected:
                    self.assertTrue(row["canPair"])
                self.assertTrue(self.send("pair", id=MAC)["busy"])
                self.assertTrue(self.c.ask(D, "confirm", "000000", self.ok, self.no))
                prompt = self.send("status")["prompt"]
                self.assertEqual(prompt["code"], "000000")
                old[2]()
                self.assertFalse(self.send("accept", token="expired")["ok"])
                self.ok.assert_not_called()
                self.assertFalse(fresh["Trusted"])
                self.assertTrue(self.send("accept", token=prompt["token"])["ok"])
                self.ok.assert_called_once()
                self.no.assert_not_called()
                self.assertFalse(fresh["Trusted"])
                fresh.update(Paired=True, Bonded=True, Connected=True)
                self.io.pending[1][2]()
                self.assertTrue(fresh["Trusted"])
                self.assertNotIn(MAC, self.c.paused)
                self.assertNotIn(MAC, self.c.auth_failed)
                self.assertEqual([x[1] for x in self.io.pending[:2]], ["Connect", "Pair"])
                self.assertEqual([x for x in self.io.calls if x[1] == "RemoveDevice"],
                                 [(A, "RemoveDevice", (D,))])

    def test_late_old_auth_error_cannot_end_new_background_job_on_same_path(self):
        self.waiting_pad(Paired=True, Bonded=True, Trusted=True, Connected=False)
        self.c.started -= 20
        self.c.tick()
        old, = self.io.pending
        self.send("forget", id=MAC)
        self.send("scan")
        fresh = dict(self.io.device, Paired=False, Bonded=False, Trusted=False)
        self.io.tree[D] = {bt.DEVICE: fresh}
        self.send("pair", id=MAC)
        fresh.update(Paired=True, Bonded=True)
        self.io.pending[-1][2]()
        self.io.pending[-1][2]()
        self.c.next_attempt = 0
        self.c.retries.clear()
        self.c.tick()
        new = self.c.background
        self.assertIsNotNone(new)
        self.assertEqual([x[1] for x in self.io.pending], ["Connect", "Pair", "Connect", "Connect"])
        error = Mock()
        error.get_dbus_name.return_value = bt.BLUEZ + ".Error.AuthenticationFailed"
        old[3](error)
        self.assertIs(self.c.background, new)
        self.assertEqual(self.send("status")["devices"][0]["autoLink"], "trying")
        self.io.pending[-1][3](error)
        self.assertEqual(self.send("status")["devices"][0]["autoLink"], "auth")

    @patch.object(bt, "input_status", return_value=bt.InputStatus("missing"))
    def test_failed_or_ambiguous_forget_preserves_selected_link_and_jobs(self, _status):
        self.waiting_pad(Paired=True, Bonded=True, Trusted=True)
        self.c.restore[MAC] = time.monotonic() + 5
        profile = self.c.profiles[MAC] = bt.MissingInput(0, pending=("ConnectProfile", 30))
        job = self.c.background = (D, time.monotonic() + 10)
        self.io.tree[D + "0"] = {bt.DEVICE: dict(self.io.device)}
        self.assertFalse(self.send("forget", id=MAC)["ok"])
        self.assertFalse(self.io.calls)
        del self.io.tree[D + "0"]
        for exception in (OSError("private"), None):
            with self.subTest(error=exception), patch.object(self.io, "call", side_effect=exception):
                result = self.send("forget", id=MAC)
                self.assertFalse(result["ok"])
                self.assertIn("nicht entfernt", result["error"])
                self.assertNotIn("private", result["error"])
                self.assertIs(self.c.background, job)
                self.assertIs(self.c.profiles[MAC], profile)
                self.assertIn(MAC, self.c.restore)
                self.assertNotIn(MAC, self.c.paused)
                self.assertTrue(self.io.device["Trusted"])

    def test_verified_remove_with_lost_status_reply_retires_old_job(self):
        self.waiting_pad(Paired=True, Bonded=True, Trusted=True, Connected=False)
        self.c.started -= 20
        self.c.tick()
        with patch.object(self.io, "objects", side_effect=[self.io.tree, TimeoutError()]):
            result = self.send("forget", id=MAC)
        self.assertFalse(result["ok"])
        self.assertIn("unbekannt", result["error"])
        self.assertIsNone(self.c.background)
        self.assertNotIn(D, self.io.tree)
        self.send("scan")
        self.io.tree[D] = {bt.DEVICE: dict(self.io.device, Trusted=False, Bonded=False)}
        self.assertTrue(self.send("pair", id=MAC)["busy"])

    def test_scan_only_offers_temporary_pair_when_target_is_free(self):
        self.waiting_pad(Paired=True, Connected=False)
        self.c.background = (D, time.monotonic() + 10)
        row, = self.send("scan")["devices"]
        self.assertNotIn("canPair", row)
        self.assertFalse(self.send("pair", id=MAC)["ok"])
        self.c.background = None
        row, = self.send("status")["devices"]
        self.assertTrue(row["canPair"])

    @patch.object(bt, "input_status", return_value=bt.InputStatus("missing"))
    def test_forget_retires_only_selected_address_and_its_last_hid_grant(self, _status):
        self.waiting_pad(Paired=True, Bonded=True, Trusted=True)
        other = "AA:BB:CC:DD:EE:FF"
        path = A + "/dev_" + other.replace(":", "_")
        self.io.tree[path] = {bt.DEVICE: dict(self.io.device, Address=other)}
        self.send("status")
        until = time.monotonic() + 5
        job = self.c.background = (path, until)
        self.c.new_bonds[D + "_old", MAC] = until
        for key, address in ((D, MAC), (path, other)):
            self.c.new_bonds[key, address] = until
            self.c.advertised[address] = self.c.incoming[address] = self.c.restore[address] = until
            self.c.auth_failed.add(address)
            self.c.played.add(address)
            self.c.dropped[address] = bt.DroppedLink("remote", until, 0)
            self.c.retries[address] = (1, until)
            self.c.profiles[address] = bt.MissingInput(until)
        result = self.send("forget", id=MAC)
        self.assertEqual([d["id"] for d in result["devices"]], [other])
        self.assertIs(self.c.background, job)
        for records in (self.c.profiles, self.c.restore, self.c.retries, self.c.advertised,
                        self.c.link_start, self.c.dropped, self.c.incoming, self.c.connected_pads,
                        self.c.auth_failed, self.c.played):
            self.assertEqual(set(records), {other})
        self.assertEqual(self.c.new_bonds, {(path, other): until})
        self.assertEqual(self.c.paused, {MAC})
        self.assertEqual(self.io.calls, [(A, "RemoveDevice", (D,))])

    def test_saved_auth_failure_guides_manual_repair_without_removing_anything(self):
        self.waiting_pad(Paired=True, Bonded=True, Trusted=True, Connected=False)
        for code in ("AuthenticationRejected", "AuthenticationFailed", "AuthenticationTimeout"):
            self.assertTrue(self.send("connect", id=MAC)["ok"])
            self.pair_error(code)
            status = self.send("status")
            failed = code != "AuthenticationTimeout"
            self.assertEqual(status["devices"][0]["autoLink"] == "auth", failed)
            self.assertEqual("Kopplung entfernen" in status["message"], failed)
            self.assertNotIn("private", status["message"])
            self.assertFalse(self.send("pair", id=MAC)["ok"])
            self.assertTrue(self.io.device["Bonded"])
        self.assertFalse(self.io.calls)

    def test_usb_verification_and_timeout(self):
        self.io.device["Modalias"] = "usb:v054Cp09CCd0001"
        with patch.object(bt, "cable_nodes", return_value=[(None, "09cc")]):
            self.assertFalse(self.c.ask(D, "usb"))
            self.assertTrue(self.send("usb")["usbReady"])
            self.io.device["Connected"] = True
            self.assertFalse(self.c.ask(D, "usb"))
            self.io.device["Connected"] = False
            self.assertTrue(self.c.ask(D, "usb", "", self.ok, self.no))
            self.send("accept", token=self.send("status")["prompt"]["token"])
            self.ok.assert_called_once()
            self.assertNotIn("Trusted", self.io.device)
            self.io.device["CablePairing"] = True
            self.assertTrue(self.send("status")["devices"][0]["paired"])
            self.assertTrue(self.io.device["Trusted"])
        self.send("scan")
        self.c.scan_end = time.monotonic() - 1
        self.c.tick()
        self.assertEqual(self.io.calls[-1][1], "StopDiscovery")
        self.assertFalse(self.send("status")["usbReady"])

    def test_no_trust_after_reject_or_failure(self):
        self.send("scan")
        self.send("pair", id=MAC)
        self.c.ask(D, "confirm", "", self.ok, self.no)
        self.send("reject", token=self.send("status")["prompt"]["token"])
        self.no.assert_called_once()
        self.io.pending[0][2]()  # late reply must not trust a cancelled job
        self.assertNotIn("Trusted", self.io.device)
        self.send("scan")
        self.send("pair", id=MAC)
        self.io.pending[-1][3](OSError())
        self.assertFalse(self.send("status")["busy"])
        self.assertNotIn("Trusted", self.io.device)

    def test_keyboard_and_fail_closed(self):
        self.io.device.update(Name="Keyboard", Icon="input-keyboard")
        self.assertEqual(self.send("scan")["devices"][0]["kind"], "keyboard")
        for bad in ({"id": MAC + "\n"}, {"id": None}, {"id": MAC, "arg": "z"}, {"id": D}):
            self.assertFalse(self.send("pair", **bad)["ok"])
        self.send("pair", id=MAC)
        self.assertTrue(self.c.ask(D, "display", "000003"))
        self.assertFalse(self.send("accept", token=self.send("status")["prompt"]["token"])["ok"])
        self.c.challenge = (*self.c.challenge[:-1], 0)
        self.c.tick()
        self.assertFalse(self.send("status")["prompt"])
        self.assertIn("CancelPairing", [row[1] for row in self.io.calls])

    def test_discovery_limits(self):
        for props, expected in (({"Appearance": 962}, "mouse"), ({"Class": 0x2508}, "pad"),
                                ({"Class": 0x2540}, "keyboard"), ({"UUIDs": [bt.HOG]}, "other"),
                                ({"Icon": "phone"}, None)):
            self.assertEqual(bt.kind_of(props), expected)
        self.io.device.update(Name="Other", Icon="phone")
        self.assertFalse(self.send("scan")["devices"])
        self.assertFalse(self.send("pair", id=MAC)["ok"])


class Reconnect(unittest.TestCase):
    def setUp(self):
        self.now = 1000
        for stub in (patch.object(bt.time, "monotonic", side_effect=lambda: self.now),
                     patch.object(bt, "inputs", return_value=[])):
            stub.start()
            self.addCleanup(stub.stop)
        self.io = Radio()
        self.io.device.update(Trusted=True, Paired=True, UUIDs=[bt.HID])
        controller_list = patch.object(bt.player_slots, "snapshot", return_value=[])
        self.players = controller_list.start()
        self.addCleanup(controller_list.stop)
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.runtime, self.hid = Path(work.name) / "runtime", Path(work.name) / "hid"
        self.runtime.mkdir()
        self.hid.mkdir()
        for stub in (patch.object(bt, "RUNTIME", self.runtime), patch.object(bt, "HID_DEVICES", self.hid)):
            stub.start()
            self.addCleanup(stub.stop)
        self.c = bt.Controller(self.io)
        self.c.tick()

    def tick(self, elapsed):
        self.now += elapsed
        self.c.tick()

    def test_connected_pro_without_evdev_retries_only_missing_twin(self):
        self.io.device.update(Name="Pro Controller", Connected=True, UUIDs=[bt.HID.upper()])
        twin = dict(self.io.device, Address="77:22:33:44:55:66")
        other = A + "/dev_77_22_33_44_55_66"
        self.io.tree[other] = {bt.DEVICE: twin}
        self.players.return_value = [dict(bus=3, id="a"*32, slot=1),
                                     dict(bus=5, id="b"*32, address=twin["Address"], slot=2)]
        self.tick(1)
        rows = self.c.state()["devices"]
        self.assertEqual([(d["id"], d["playerId"]) for d in rows],
                         [(MAC, None), (twin["Address"], "b"*32)])
        self.tick(bt.HID_DELAYS[0] - 1)
        self.assertFalse(self.io.pending)
        self.tick(1)
        self.assertEqual([x[:2] for x in self.io.pending], [(D, "ConnectProfile")])
        self.io.pending[0][2]()
        self.players.return_value.append(dict(bus=3, wireless=True, proxy="ZOCKO Pro Controller 32",
                                              id="c"*32, slot=3, address=MAC))
        self.tick(3600)
        self.assertEqual(self.c.state()["devices"][0]["playerId"], "c"*32)
        self.assertEqual(len(self.io.pending), 1)
        self.assertFalse(self.io.calls)

    def test_live_hid_takes_priority_over_saved_offline_pad(self):
        self.io.device.update(Name="Pro Controller", Connected=True)
        self.tick(1)
        other = A + "/dev_77_22_33_44_55_66"
        self.io.tree[other] = {bt.DEVICE: dict(self.io.device, Address="77:22:33:44:55:66", Connected=False)}
        self.tick(bt.HID_DELAYS[0])
        self.assertEqual(self.io.pending[-1][:2], (D, "ConnectProfile"))
        self.io.pending[-1][2]()
        self.players.return_value = [dict(bus=5, id="a"*32, address=MAC)]
        self.tick(bt.RADIO_GAP)
        self.assertEqual(self.io.pending[-1][:2], (other, "Connect"))

    def test_playable_bluetooth_pad_is_not_paged_on_stale_bluez_disconnect(self):
        self.wireless(Connected=False)
        twin = dict(self.io.device, Address="77:22:33:44:55:66", Connected=True)
        self.io.tree[A + "/dev_77_22_33_44_55_66"] = {bt.DEVICE: twin}
        self.players.return_value = [dict(bus=5, id="a"*32, address=twin["Address"], slot=1),
                                     dict(bus=5, id="b"*32, address=MAC, slot=2)]
        for translated in (False, True):
            if translated:
                self.players.return_value[1].update(bus=3, wireless=True, proxy="ZOCKO Pro Controller 32")
            for _ in range(60):
                self.tick(2)
            self.assertTrue(self.players.call_args.kwargs["refresh"])
            self.assertFalse(self.io.pending or self.io.calls)
        # A real loss on a host-connectable pad still gets its normal retry.
        self.players.return_value.pop()
        self.tick(4)
        self.assertEqual([x[:2] for x in self.io.pending], [(D, "Connect")])

    def test_hotplug_before_first_hid_request_or_retry_is_left_alone(self):
        for retry in (False, True):
            with self.subTest(retry=retry):
                self.c = bt.Controller(self.io)
                self.io.pending.clear()
                self.wireless()
                self.players.side_effect = None
                if retry:
                    self.tick(0)
                    self.io.pending[-1][3](OSError("busy"))
                self.players.side_effect = [[], [dict(bus=5, id="a"*32, address=MAC, slot=2)]]
                self.tick(bt.HID_DELAYS[-1])
                self.assertEqual(self.players.call_args.kwargs, {"refresh":True})
                self.assertEqual([x[1] for x in self.io.pending], ["ConnectProfile"] if retry else [])

    def test_automatic_page_respects_input1_mode_while_wireless_player_is_live(self):
        self.wireless(Connected=False)
        other = "77:22:33:44:55:66"
        self.players.return_value = [dict(bus=5, id="a"*32, address=other, slot=1)]
        for mode in ("none", "device", "host", "any", "unknown"):
            with self.subTest(mode=mode):
                self.c = bt.Controller(self.io)
                self.io.pending.clear()
                self.io.tree[D]["org.bluez.Input1"] = {"ReconnectMode": mode}
                self.io.device["Connected"] = False
                self.tick(0)
                self.tick(30)
                if mode not in ("none", "device"):
                    self.assertEqual([x[:2] for x in self.io.pending], [(D, "Connect")])
                    continue
                self.assertFalse(self.io.pending)
                # The guest can wake and join at any time.
                self.io.device["Connected"] = True
                self.c.link_changed(D, True)
                self.tick(bt.WAKE_GRACE + .1)
                self.assertEqual([x[:2] for x in self.io.pending], [(D, "ConnectProfile")])

    def test_page_suppression_keeps_manual_connection_and_first_pad_fallback(self):
        self.wireless(Connected=False)
        self.io.tree[D]["org.bluez.Input1"] = {"ReconnectMode": "device"}
        self.players.return_value = [dict(bus=5, id="a"*32, address="77:22:33:44:55:66")]
        self.tick(60)
        self.assertFalse(self.io.pending)
        self.assertTrue(self.c.handle({"action":"bt-connect", "id":MAC})["busy"])
        self.assertEqual(self.io.pending[-1][:2], (D, "Connect"))
        self.io.pending[-1][3](OSError("asleep"))
        self.players.return_value = []
        self.tick(60)
        self.assertEqual([x[1] for x in self.io.pending], ["Connect", "Connect"])

    def test_failed_inventory_postpones_background_page_only_until_next_poll(self):
        self.players.side_effect = OSError("inventory busy")
        self.tick(10)
        self.assertFalse(self.io.pending)
        self.players.side_effect = None
        self.tick(2)
        self.assertEqual([x[:2] for x in self.io.pending], [(D, "Connect")])

    def test_scanning_and_slow_page_do_not_block_two_existing_classic_links(self):
        self.tick(4)
        self.assertEqual(self.io.pending[-1][:2], (D, "Connect"))
        self.c.handle({"action": "bt-scan"})
        self.io.radio["Discovering"] = True
        paths = []
        for i in (77, 66):
            address = f"{i}:22:33:44:55:66"
            path = A + "/dev_" + address.replace(":", "_")
            paths.append(path)
            self.io.tree[path] = {bt.DEVICE: dict(self.io.device, Address=address, Connected=True,
                                                   Name="Pro Controller", UUIDs=[bt.PNP], Bonded=True),
                                  "org.bluez.Input1": {"ReconnectMode": "device"}}
        self.tick(0)
        self.tick(1)
        self.assertEqual([x[:2] for x in self.io.pending[1:]], [(p, "ConnectProfile") for p in paths])
        self.assertEqual(self.io.tree[paths[0]][bt.DEVICE]["UUIDs"], [bt.PNP])
        self.assertEqual(self.c.background[0], D)
        self.io.pending[2][2]()
        self.players.return_value = [dict(bus=5, address="66:22:33:44:55:66", id='a'*32)]
        self.tick(1)
        ready = next(d for d in self.c.state()["devices"] if d.get("playerId"))
        self.assertNotIn("inputAction", ready)
        self.assertNotIn("inputStatus", ready)
        self.tick(bt.HID_TIMEOUT)
        self.assertEqual(self.io.pending[-1][:2], (paths[0], "ConnectProfile"))
        self.io.pending[1][2]()  # Late success must not finish the retry.
        self.tick(1)
        self.assertEqual(len(self.io.pending), 4)
        self.tick(4)
        self.assertEqual(self.c.profiles["77:22:33:44:55:66"].action, "failed")

    def test_own_pending_page_does_not_hold_an_established_acl(self):
        self.tick(4)
        self.io.device.update(Connected=True, Name="Generic USB/BT Gamepad")
        self.tick(0)
        self.tick(1)
        self.assertEqual([x[1] for x in self.io.pending], ["Connect", "ConnectProfile"])
        self.io.pending[0][3](OSError())
        self.assertTrue(self.c.profiles[MAC].pending)

    def test_disconnect_and_reconnect_inside_one_poll_reset_terminal_state(self):
        self.io.device.update(Connected=True)
        self.tick(1)
        for delay in bt.HID_DELAYS:
            self.tick(delay)
            self.io.pending[-1][3](OSError())
        self.assertEqual(self.c.state()["devices"][0]["inputAction"], "failed")
        self.c.link_changed(D, False)
        self.c.link_changed(D, True)
        self.tick(0)
        self.assertEqual(self.c.state()["devices"][0]["inputAction"], "request")
        self.tick(1)
        self.assertEqual(len(self.io.pending), len(bt.HID_DELAYS) + 1)

    def test_non_pro_pad_never_reset_even_when_hid_connect_has_no_effect(self):
        self.io.device.update(Connected=True, Bonded=True, ServicesResolved=True, AddressType="public")
        self.tick(0)
        for delay in bt.HID_DELAYS:
            self.tick(delay)
            self.io.pending[-1][2]()
        self.tick(60)
        self.assertEqual(self.c.state()["devices"][0]["inputAction"], "failed")
        self.assertEqual([x[1] for x in self.io.pending], ["ConnectProfile", "ConnectProfile"])
        self.assertFalse(list(self.runtime.iterdir()))

    def wireless(self, **kw):
        self.io.device.update(Name="Wireless Controller", Class=0x2508, Connected=True,
                              Bonded=True, ServicesResolved=True, AddressType="public", UUIDs=[bt.HID, bt.PNP])
        self.io.device.update(kw)

    def ds4_connect(self, *, pi5=True, manual=False, signal_first=True):
        self.c.pi5 = pi5
        self.wireless(Connected=False, Modalias="usb:v054Cp09CCd0100")
        if manual:
            self.assertTrue(self.c.handle({"action":"bt-connect", "id":MAC})["ok"])
        else:
            self.tick(4)
        self.assertEqual([job[:2] for job in self.io.pending], [(D, "Connect")])
        self.io.device["Connected"] = True
        # A poll can see the ACL before the PropertiesChanged callback.
        if not signal_first:
            self.tick(0)
        self.c.link_changed(D, True)
        self.tick(.5)

    def assert_ds4_settling(self):
        row, = self.c.state()["devices"]
        self.assertEqual((row["padModel"], row["inputStatus"], row["inputAction"]),
                         ("054C:09CC", "missing", "settling"))
        self.assertIsNone(row["playerId"])
        self.assertFalse(row.get("canRelink"))

    def test_pi_ds4_signal_first_delayed_player_wins_over_pending_connect(self):
        self.ds4_connect()
        # Previously three competing ConnectProfile requests could exhaust
        # all retries within 6.5s, before the original Connect had replied.
        for delay in (0, 3, 3):
            self.tick(delay)
            self.assert_ds4_settling()
            self.assertEqual([job[1] for job in self.io.pending], ["Connect"])
        self.players.return_value = [dict(bus=5, id="a"*32, address=MAC)]
        self.tick(1)
        self.assertEqual(self.c.state()["devices"][0]["playerId"], "a"*32)
        self.io.pending[0][3](TimeoutError())
        self.tick(60)
        row, = self.c.state()["devices"]
        self.assertEqual(row["playerId"], "a"*32)
        self.assertNotIn("inputAction", row)
        self.assertEqual([job[1] for job in self.io.pending], ["Connect"])

    def test_pi_ds4_poll_first_releases_profile_on_connect_callback(self):
        with patch.object(self.io, "invoke", wraps=self.io.invoke) as invoke:
            self.ds4_connect(signal_first=False)
            self.assertEqual(invoke.call_args.kwargs["timeout"], bt.CONNECT_TIMEOUT)
            self.tick(3)
            self.assert_ds4_settling()
            self.assertEqual(invoke.call_count, 1)
            self.io.pending[0][2]()
            self.tick(0)
            self.tick(3)
            self.assertEqual([job[1] for job in self.io.pending], ["Connect", "ConnectProfile"])
            self.assertEqual(invoke.call_args.kwargs["timeout"], bt.DS4_TIMEOUT)

    def test_pi_ds4_lost_connect_reply_has_a_watchdog(self):
        self.ds4_connect()
        self.tick(bt.CONNECT_TIMEOUT - 1)
        self.assert_ds4_settling()
        self.assertEqual(len(self.io.pending), 1)
        self.tick(4)
        self.tick(3)
        self.assertEqual([job[1] for job in self.io.pending], ["Connect", "ConnectProfile"])
        self.io.pending[0][2]()  # Stale reply must not start another attempt.
        self.tick(1)
        self.assertEqual(len(self.io.pending), 2)

    def test_pi_ds4_manual_connect_remains_protected_after_menu_close(self):
        self.ds4_connect(manual=True, signal_first=False)
        self.assertTrue(self.c.handle({"action":"bt-close"})["ok"])
        self.tick(6)
        self.assert_ds4_settling()
        self.assertEqual([job[1] for job in self.io.pending], ["Connect"])
        self.io.pending[0][2]()
        self.players.return_value = [dict(bus=5, id="a"*32, address=MAC)]
        self.tick(30)
        self.assertEqual(self.c.state()["devices"][0]["playerId"], "a"*32)
        self.assertEqual(len(self.io.pending), 1)

    def test_pi_ds4_relink_waits_for_restore_connect_before_profile(self):
        self.c.pi5 = True
        self.wireless(Modalias="usb:v054Cp09CCd0100")
        self.c.refresh()
        self.c.profiles[MAC] = bt.MissingInput(float("inf"), action="failed", response="error")
        self.assertTrue(self.c.handle({"action":"bt-relink", "id":MAC})["ok"])
        self.assertEqual(self.io.pending[0][:2], (D, "Disconnect"))
        self.io.pending[0][2]()
        self.io.device["Connected"] = False
        self.c.link_changed(D, False)
        self.tick(0)
        self.io.device["Connected"] = True
        self.c.link_changed(D, True)
        self.tick(.5)
        self.tick(5)
        self.assert_ds4_settling()
        self.assertEqual([job[1] for job in self.io.pending], ["Disconnect", "Connect"])
        self.players.return_value = [dict(bus=5, id="a"*32, address=MAC)]
        self.tick(1)
        self.io.pending[1][2]()
        self.tick(30)
        self.assertEqual(self.c.state()["devices"][0]["playerId"], "a"*32)
        self.assertEqual(len(self.io.pending), 2)

    def test_pc_ds4_retains_short_wake_grace_and_profile_timeout(self):
        with patch.object(self.io, "invoke", wraps=self.io.invoke) as invoke:
            self.ds4_connect(pi5=False)
            self.assertEqual([job[1] for job in self.io.pending], ["Connect", "ConnectProfile"])
            self.assertEqual(invoke.call_args.kwargs["timeout"], bt.HID_TIMEOUT)

    def test_splash_only_wakes_known_trusted_bond_and_yields_to_menu(self):
        self.wireless(Connected=False)
        self.assertEqual(bt.boot_target(self.io.tree, []), D)
        for attrs in [dict(Connected=True),dict(Trusted=False),dict(Bonded=False),dict(Blocked=True),
                      dict(Address="77:22:33:44:55:66"),dict(UUIDs=["audio"])]:
            with patch.dict(self.io.device, attrs):
                self.assertIsNone(bt.boot_target(self.io.tree, []))
        for attrs in [dict(Powered=False),dict(PowerState="off-blocked"),dict(Discovering=True)]:
            with patch.dict(self.io.radio, attrs):
                self.assertIsNone(bt.boot_target(self.io.tree, []))
        for pads in [[dict(bus=3,address=MAC)], [dict(bus=5,id="a"*32)]]:
            self.assertIsNone(bt.boot_target(self.io.tree, pads))
        active = self.runtime / "zocko-bt-boot/active"
        active.mkdir(parents=True)
        dbus = Mock()
        dbus.DBusException = type("DBusException", (Exception,), {})
        self.io.interface = Mock()
        with (patch.dict("sys.modules", {"dbus":dbus}), patch.object(bt, "BlueZ", return_value=self.io),
              patch.object(bt.os,"getuid",return_value=1000),patch.object(bt.os,"geteuid",return_value=1000)):
            bt.boot_wake()
            self.io.interface.assert_called_once_with(D, bt.DEVICE)
            self.io.interface.return_value.Connect.assert_called_once_with(timeout=bt.CONNECT_TIMEOUT)
            self.players.side_effect = [[], [dict(bus=3,address=MAC)]]
            bt.boot_wake()
            self.players.side_effect = None
            self.assertEqual(self.io.interface.call_count,1)
        self.c = bt.Controller(self.io)
        self.tick(0)
        self.tick(6)
        self.assertFalse(self.io.pending or self.io.calls)
        self.assertFalse(self.c.handle({"action":"bt-connect","id":MAC})["ok"])
        active.rmdir()
        self.tick(1)
        self.assertEqual([x[:2] for x in self.io.pending], [(D,"Connect")])

    def splash_bus(self):
        self.wireless(Connected=False)
        active = self.runtime / "zocko-bt-boot/active"
        active.mkdir(parents=True)
        dbus = Mock()
        dbus.DBusException = type("DBusException", (Exception,), {})
        self.enterContext(patch.dict("sys.modules", {"dbus": dbus}))
        self.enterContext(patch.object(bt, "BlueZ", return_value=self.io))
        for name in ("getuid", "geteuid"):
            self.enterContext(patch.object(bt.os, name, return_value=1000))
        def wait(seconds):
            self.now += seconds
        self.enterContext(patch.object(bt.time, "sleep", side_effect=wait))
        self.io.objects = Mock(return_value=self.io.tree)
        self.io.interface = Mock()
        self.players.reset_mock()
        return dbus, active

    def test_boot_waits_for_bus_adapter_and_bonds_but_never_retries_connect(self):
        dbus, _ = self.splash_bus()
        first, second = Mock(), Mock()
        dbus.SystemBus.side_effect = [dbus.DBusException(), first, second]
        self.io.objects.side_effect = [dbus.DBusException(), {},
            {A: {bt.ADAPTER: dict(Powered=False, PowerState="off-enabling")}},
            {A: self.io.tree[A]}, self.io.tree, self.io.tree]
        connect = self.io.interface.return_value.Connect
        connect.side_effect = dbus.DBusException()
        bt.boot_wake()
        self.assertEqual(self.now, 1001.25)
        self.assertEqual(self.players.call_count, 2)
        self.io.interface.assert_called_once_with(D, bt.DEVICE)
        connect.assert_called_once_with(timeout=bt.CONNECT_TIMEOUT)
        first.close.assert_called_once_with()
        second.close.assert_called_once_with()
        self.assertFalse(self.io.calls or self.io.pending)

    def test_boot_missing_adapter_deadline_and_blocked_radio(self):
        self.splash_bus()
        self.io.objects.return_value = {}
        bt.boot_wake()
        self.assertEqual(self.now, 1002)
        self.assertEqual(self.io.objects.call_count, 9)
        for state in ("off-blocked", "on-disabling"):
            self.io.objects.return_value = {A: {bt.ADAPTER: dict(Powered=False, PowerState=state)}}
            bt.boot_wake()
        self.assertEqual(self.now, 1002)
        self.players.assert_not_called()
        self.io.interface.assert_not_called()

    def test_boot_keyboard_and_untrusted_peer_are_not_the_last_bond(self):
        self.splash_bus()
        keyboard = A + "/dev_77_22_33_44_55_66"
        early = {A:self.io.tree[A],keyboard:{bt.DEVICE:dict(
            Name="Keyboard", Address="77:22:33:44:55:66", Icon="input-keyboard",
            Connected=True, Trusted=True, Bonded=True, Paired=True, UUIDs=[bt.HID])}}
        untrusted = {**early,D:{bt.DEVICE:dict(self.io.device, Trusted=False)}}
        ready = {**early,D:self.io.tree[D]}
        self.io.objects.side_effect = [early,untrusted,ready,ready]
        bt.boot_wake()
        self.assertEqual(self.now,1000.5)
        self.io.interface.assert_called_once_with(D, bt.DEVICE)
        self.io.interface.return_value.Connect.assert_called_once_with(timeout=bt.CONNECT_TIMEOUT)

    def test_single_bond_short_wake_waits_for_reply_and_stops_once_assigned(self):
        self.wireless(Connected=False)
        self.tick(4)
        self.assertLessEqual(self.c.next_attempt - self.now, 5)
        self.tick(4)
        self.assertEqual(len(self.io.pending),1)
        self.io.pending[0][3](OSError("asleep"))
        self.tick(0)
        self.assertEqual(len(self.io.pending),2)
        self.io.device["Connected"] = True
        self.players.return_value = [dict(bus=5, id="a"*32, address=MAC)]
        self.tick(.1)
        self.tick(3600)
        self.assertEqual(len(self.io.pending),2)
        self.assertEqual(self.c.state()["devices"][0]["playerId"], "a"*32)

    def test_boot_rechecks_splash_owner_deadline_and_discovery_before_connect(self):
        _, active = self.splash_bus()
        def delayed():
            self.now += 1.6
            return self.io.tree
        self.io.objects.side_effect = delayed
        bt.boot_wake()
        busy = {**self.io.tree, "/org/bluez/hci1": {bt.ADAPTER: dict(Discovering=True)}}
        self.io.objects.side_effect = [self.io.tree, busy]
        bt.boot_wake()
        self.io.objects.side_effect = None
        def yield_to_menu(**kwargs):
            if active.is_dir():
                active.rmdir()
            return []
        self.players.side_effect = yield_to_menu
        bt.boot_wake()
        self.io.interface.assert_not_called()

    def test_boot_wake_stale_marker_and_late_power_on(self):
        self.wireless(Connected=False)
        (self.runtime / "zocko-bt-boot/active").mkdir(parents=True)
        self.c = bt.Controller(self.io)
        self.tick(0)
        self.tick(3600)
        self.io.pending.pop()[3](OSError("asleep"))
        self.tick(bt.RADIO_GAP)
        self.assertEqual([x[:2] for x in self.io.pending], [(D, "Connect")])
        self.io.device["Connected"] = True
        self.c.link_changed(D,True)
        self.tick(.08)
        self.players.return_value = [dict(bus=5,address=MAC,id="a"*32)]
        self.tick(bt.WAKE_GRACE)
        self.tick(90)
        self.assertEqual(len(self.io.pending),1)
        self.assertEqual(self.c.state()["devices"][0]["playerId"],"a"*32)

    def test_fresh_advertisement_and_second_adapter_outweigh_connected_keyboard(self):
        other = "/org/bluez/hci1"
        target = other + D[len(A):]
        self.io.tree[other] = {bt.ADAPTER: dict(Powered=True)}
        self.io.tree[target] = {bt.DEVICE: dict(self.io.device, Bonded=True)}
        self.io.device.update(Connected=True,Name="Keyboard",Icon="input-keyboard")
        self.tick(0)
        self.assertEqual(self.c.adapter,other)
        self.assertTrue(self.c.wake_hint(target,{"RSSI":-40}))
        self.tick(.08)
        self.assertEqual([x[:2] for x in self.io.pending],[(target,"Connect")])

    def test_lost_player_local_close_and_two_pad_rejoin(self):
        for cause in ("Local","Remote"):
            self.wireless()
            self.c = bt.Controller(self.io)
            self.io.pending.clear()
            live = dict(bus=5,id="b"*32,address="77:22:33:44:55:66")
            self.players.return_value = [live,dict(bus=5,id="a"*32,address=MAC)]
            self.tick(0)
            self.c.next_attempt = self.now + bt.RADIO_GAP
            self.c.link_changed(D,False)
            self.c.disconnected(D,bt.BLUEZ + ".Reason." + cause)
            self.io.device["Connected"] = False
            self.players.return_value = [live]
            if cause == "Local":
                self.tick(1)
                self.assertFalse(self.io.pending)
            self.tick(bt.LOCAL_SETTLE)
            self.assertEqual([x[:2] for x in self.io.pending],[(D,"Connect")])
            self.io.pending[-1][2]()
            self.tick(1)
            self.assertEqual(len(self.io.pending),1)

    def test_sleeping_peer_cannot_steal_a_players_short_rejoin_window(self):
        for stale in (False, True):
            with self.subTest(stale=stale):
                self.wireless(Name="ACEGAMER Wireless Controller")
                other = A + "/dev_01_22_33_44_55_66"
                self.io.tree[other] = {bt.DEVICE: dict(
                    self.io.device, Address="01:22:33:44:55:66", Connected=False)}
                self.c = bt.Controller(self.io)
                self.io.pending.clear()
                self.players.return_value = [dict(bus=5, address=MAC, id="a"*32)]
                self.tick(0)
                self.now += 5
                reason = "Timeout" if stale else "Local"
                self.c.disconnected(D, bt.BLUEZ + ".Reason." + reason)
                self.c.link_changed(D, False)
                self.io.device["Connected"] = False
                if not stale:
                    self.players.return_value = []
                self.tick(.08)
                self.assertFalse(self.io.pending)
                self.players.return_value = []
                self.tick(bt.LOCAL_SETTLE)
                self.assertEqual([x[:2] for x in self.io.pending], [(D, "Connect")])
                self.io.pending.pop()[2]()
                self.io.device["Connected"] = True
                self.c.link_changed(D, True)
                self.players.return_value = [dict(bus=5, address=MAC, id="a"*32)]
                self.tick(.1)
                self.assertEqual(self.c.state()["devices"][0]["playerId"], "a"*32)
                self.tick(bt.RADIO_GAP)
                self.assertEqual([x[:2] for x in self.io.pending], [(other, "Connect")])
                self.assertFalse(self.io.calls)

    def test_acegamer_already_up_at_startup_waits_for_incoming_input(self):
        self.wireless(Name="ACEGAMER Wireless Controller")
        self.io.tree[D]["org.bluez.Input1"] = {"ReconnectMode": "device"}
        self.c = bt.Controller(self.io)
        self.tick(0)
        self.assertFalse(self.io.pending)
        self.players.return_value = [dict(bus=5, id="a"*32, address=MAC)]
        self.tick(bt.WAKE_GRACE)
        self.tick(3600)
        self.assertFalse(self.io.pending or self.io.calls)
        self.assertEqual(self.c.state()["devices"][0]["playerId"], "a"*32)

    def test_short_link_property_first_or_missing_reason_recovers_once(self):
        for reason in ("Remote", "Timeout", None, "Local", "Authentication", "Suspend"):
            with self.subTest(reason=reason):
                self.wireless(Name="ACEGAMER Wireless Controller")
                self.c = bt.Controller(self.io)
                self.io.pending.clear()
                self.players.return_value = [dict(bus=5, id="b"*32, address=MAC)]
                self.tick(0)
                self.io.device["Connected"] = False
                self.c.link_changed(D, False)
                if reason:
                    self.c.disconnected(D, bt.BLUEZ + ".Reason." + reason)
                self.players.return_value = []
                self.tick(.08)
                self.tick(.08)
                expected = [(D, "Connect")] if reason in ("Remote", "Timeout", None) else []
                self.assertEqual([x[:2] for x in self.io.pending], expected)
                if expected:
                    self.assertEqual(self.c.dropped[MAC].reason, (reason or "unknown").lower())
                self.assertFalse(self.io.calls)

    def test_poll_only_short_loss_waits_for_busy_radio_and_keeps_priority(self):
        self.wireless()
        self.players.return_value = [dict(bus=5, id="b"*32, address=MAC)]
        self.tick(0)
        for prefix in ("01", "02"):
            address = prefix + ":22:33:44:55:66"
            self.io.tree[A + "/dev_" + address.replace(":", "_")] = {
                bt.DEVICE: dict(self.io.device, Address=address, Connected=False)}
        self.tick(4)
        self.assertEqual(self.io.pending[0][:2], (A + "/dev_01_22_33_44_55_66", "Connect"))
        self.io.device["Connected"] = False
        self.players.return_value = []
        self.tick(.1)
        self.tick(bt.REJOIN_WINDOW)
        self.assertEqual(len(self.io.pending), 1)
        self.io.pending[0][3](OSError("other pad asleep"))
        self.tick(2)
        self.assertEqual([j[:2] for j in self.io.pending[1:]], [(D, "Connect")])
        self.assertFalse(self.io.calls)

    def test_late_advertisement_beats_sleeping_peers_but_keeps_radio_gap(self):
        self.wireless(Connected=False)
        other = A + "/dev_01_22_33_44_55_66"
        self.io.tree[other] = {bt.DEVICE: dict(self.io.device, Address="01:22:33:44:55:66")}
        waiting = A + "/dev_02_22_33_44_55_66"
        self.io.tree[waiting] = {bt.DEVICE: dict(self.io.device, Address="02:22:33:44:55:66")}
        self.tick(3600)
        self.assertEqual(self.io.pending[0][:2], (other, "Connect"))
        self.io.pending[0][3](OSError("asleep"))
        self.c.retries[MAC] = (3, self.now + 60)
        self.assertFalse(self.c.wake_hint(D, {"RSSI": -51, "Connectable": False}))
        self.assertTrue(self.c.wake_hint(D, {"RSSI": -55}))
        for _ in range(50):
            self.assertFalse(self.c.wake_hint(D, {"RSSI": -50}))
        self.tick(bt.RADIO_GAP - 1)
        self.assertEqual(len(self.io.pending), 1)
        self.tick(1)
        self.assertEqual(self.io.pending[-1][:2], (D, "Connect"))
        self.io.pending[-1][3](OSError("asleep"))
        self.assertFalse(self.c.wake_hint(D, {"RSSI": -50}))
        self.assertGreater(self.c.retries[MAC][1], self.now)
        self.tick(bt.RADIO_GAP)
        self.assertEqual(self.io.pending[-1][:2], (waiting, "Connect"))

    def test_idle_backoff_skips_inventory_until_due_and_rechecks_wired_pad(self):
        self.tick(4)
        self.players.reset_mock()
        for _ in range(6):
            self.tick(1)
        self.io.pending[0][3](OSError("asleep"))
        for _ in range(bt.BACKOFF[0] - 7):
            self.tick(1)
        self.players.assert_not_called()
        self.players.return_value = [dict(bus=3, id="a"*32, address=MAC)]
        self.tick(1)
        self.players.assert_called_once_with(refresh=True)
        self.assertEqual(len(self.io.pending), 1)

    def test_ambiguous_live_wireless_slot_suppresses_redial(self):
        self.wireless(Connected=False)
        self.players.return_value = [dict(bus=5, id="b"*32)]
        self.tick(3600)
        self.assertTrue(self.c.wake_hint(D, {"Connectable": True}))
        self.tick(60)
        self.assertFalse(self.io.pending)
        self.players.return_value = []
        self.tick(4)
        self.assertEqual([job[:2] for job in self.io.pending], [(D, "Connect")])

    def test_unauthenticated_link_does_not_start_input_repair(self):
        self.wireless()
        self.c.refresh()
        self.c.disconnected(D, bt.BLUEZ + ".Reason.Authentication")
        self.c.link_changed(D, False)
        self.c.link_changed(D, True)
        self.tick(1)
        self.tick(60)
        self.assertFalse(self.io.pending)
        self.assertFalse(self.c.wake_hint(D, {"RSSI": -55}))
        self.players.return_value = [dict(bus=5, id="b"*32, address=MAC)]
        self.tick(1)
        self.assertNotIn(MAC, self.c.auth_failed)

    def test_busy_pnp_discovery_defers_once_unless_input_arrives(self):
        for ready in (False, True):
            with self.subTest(ready=ready):
                self.wireless(Name="ACEGAMER Wireless Controller", UUIDs=[bt.PNP], ServicesResolved=False)
                self.c = bt.Controller(self.io)
                self.io.pending.clear()
                self.players.return_value = []
                self.tick(0)
                self.tick(2)
                error = Mock()
                error.get_dbus_name.return_value = bt.BLUEZ + ".Error.InProgress"
                self.io.pending[-1][3](error)
                if ready:
                    self.players.return_value = [dict(bus=5, id="b"*32, address=MAC)]
                self.tick(bt.HID_DELAYS[-1])
                if not ready:
                    self.io.pending[-1][3](error)
                self.tick(3600)
                self.assertEqual([j[:2] for j in self.io.pending], [(D, "Connect")] * (1 if ready else 2))
                self.assertFalse(self.io.calls or list(self.runtime.iterdir()))

    def test_device_initiated_wake_prefers_input_and_host_mode_remains_immediate(self):
        for mode, ready in (("device", True), ("any", False), ("host", False)):
            self.players.return_value = []
            self.io.pending.clear()
            self.wireless(Connected=False)
            self.io.tree[D]["org.bluez.Input1"] = {"ReconnectMode":mode}
            self.c = bt.Controller(self.io)
            self.tick(0)
            self.io.device.update(Connected=True)
            self.c.link_changed(D, True)
            self.tick(.08)
            if mode != "host":
                self.assertFalse(self.io.pending)
            if ready:
                self.players.return_value = [dict(bus=5,id="a"*32,address=MAC)]
            self.tick(bt.WAKE_GRACE)
            self.assertEqual([x[:2] for x in self.io.pending], [] if ready else [(D,"ConnectProfile")])

    def test_device_wakes_during_and_after_failed_page_with_player_one_on_usb(self):
        self.io.tree[D]["org.bluez.Input1"] = {"ReconnectMode": "device"}
        for timed_out in (False, True):
            with self.subTest(timed_out=timed_out):
                self.wireless(Connected=False)
                self.io.pending.clear()
                self.c = bt.Controller(self.io)
                self.players.return_value = [dict(id="f"*32, slot=1, bus=3)]
                self.tick(0)
                self.tick(60)
                self.assertEqual(self.io.pending[0][:2], (D, "Connect"))
                if timed_out:
                    self.io.pending[0][3](OSError("asleep"))
                self.io.device["Connected"] = True
                self.c.link_changed(D, True)
                self.tick(.08)
                self.assertEqual(len(self.io.pending), 1)
                self.players.return_value.append(dict(bus=5, id="b"*32, address=MAC, slot=2))
                self.tick(bt.WAKE_GRACE)
                self.tick(60)
                self.assertEqual(len(self.io.pending), 1)
                self.assertEqual(self.c.state()["devices"][0]["playerId"], "b"*32)
                self.assertFalse(self.io.calls)

    def test_early_remote_drop_after_slot_two_rejoins_once_without_menu(self):
        self.wireless()
        usb = dict(id="f"*32, slot=1, bus=3)
        pad = dict(bus=5, id="b"*32, address=MAC, slot=2)
        self.players.return_value = [usb, pad]
        self.tick(0)
        for n in range(2):
            self.tick(1)
            self.assertEqual(self.c.state()["devices"][0]["playerId"], pad["id"])
            self.c.disconnected(D, "org.bluez.Reason.Remote")
            self.io.device["Connected"] = False
            self.c.link_changed(D, False)
            self.tick(.08)
            self.assertEqual(len(self.io.pending), n)  # kernel still reports seat
            self.players.return_value = [usb]
            self.tick(1)
            row, = self.c.state()["devices"]
            self.assertEqual((row["autoLink"], row["linkReason"]), ("lost", "remote"))
            self.assertEqual([i[:2] for i in self.io.pending], [(D, "Connect")])
            if not n:
                self.io.pending[0][2]()
                self.io.device["Connected"] = True
                self.c.link_changed(D, True)
                self.players.return_value = [usb, pad]
        self.assertFalse(self.io.calls)
        self.now += bt.LOSS_WINDOW + 1
        self.assertEqual(self.c.handle({"action":"bt-status"})["devices"][0]["autoLink"], "ready")

    def test_early_drop_re_checks_consent_and_other_players(self):
        for mode in ("wired", "auth", "paused", "blocked", "local", "wireless"):
            with self.subTest(mode=mode):
                self.wireless()
                self.io.pending.clear()
                self.io.tree[D]["org.bluez.Input1"] = {"ReconnectMode": "device"}
                self.c = bt.Controller(self.io)
                self.players.return_value = [dict(bus=5, id="b"*32, address=MAC)]
                self.tick(0)
                if mode == "paused":
                    self.c.handle({"action":"bt-disconnect","id":MAC})
                    self.io.pending.pop()[2]()
                reason = {"auth":"Authentication", "local":"Local"}.get(mode, "Remote")
                self.c.disconnected(D, bt.BLUEZ + ".Reason." + reason)
                self.io.device["Connected"] = False
                self.c.link_changed(D, False)
                self.players.return_value = []
                if mode == "wired":
                    self.players.return_value = [dict(bus=3, id="b"*32, address=MAC)]
                elif mode == "wireless":
                    self.players.return_value = [dict(bus=5, id="a"*32, address="11:22:33:44:55:88")]
                elif mode == "blocked":
                    self.io.device["Blocked"] = True
                self.tick(1)
                if mode in ("wired", "auth", "paused"):
                    self.tick(90)
                    self.assertEqual(self.c.state()["devices"][0]["autoLink"], mode)
                self.assertFalse(self.io.pending)
                self.io.device["Blocked"] = False

    def test_working_seat_lost_inside_same_link_never_gets_auto_disconnect(self):
        self.wireless()
        self.players.return_value = [dict(bus=5, id="b"*32, address=MAC)]
        self.tick(0)
        self.players.return_value = []
        for delay in (1, bt.HID_DELAYS[1]):
            self.tick(delay)
            self.io.pending[-1][2]()
        self.tick(bt.HID_GRACE)
        self.assertEqual([job[1] for job in self.io.pending], ["ConnectProfile"] * 2)
        self.assertFalse(list(self.runtime.iterdir()))

    def test_late_timeout_wakes_only_eligible_saved_peer(self):
        self.wireless()
        self.players.return_value = [dict(bus=5, id="b"*32, address=MAC)]
        self.tick(0)
        self.tick(bt.SHORT_LINK + 2)
        self.c.disconnected(D, bt.BLUEZ + ".Reason.Timeout")
        self.io.device["Connected"] = False
        self.c.link_changed(D, False)
        self.players.return_value = []
        self.tick(.08)
        self.assertEqual([job[:2] for job in self.io.pending], [(D, "Connect")])
        self.io.pending.pop()[3](OSError("asleep"))
        for attrs in [dict(Trusted=False),dict(Bonded=False),dict(Blocked=True)]:
            with patch.dict(self.io.device,attrs):
                self.assertFalse(self.c.wake_hint(D))
        self.assertTrue(self.c.wake_hint(D))
        self.io.device["Trusted"] = False
        self.tick(120)
        self.assertFalse(self.io.pending)

    def test_model_only_cold_cache_and_idle_deadlines(self):
        for model in ("usb:v054Cp09ccd0230", "usb:v057Ep2009d0100"):
            self.c = bt.Controller(self.io)
            self.io.pending.clear()
            self.wireless(Connected=False, Name="", Icon="", Class=0,
                          Modalias=model, UUIDs=[bt.PNP], ServicesResolved=False)
            self.tick(0)
            self.tick(4)
            for delay in bt.IDLE_BACKOFF:
                self.assertLessEqual(delay, 12)
                job, = self.io.pending
                self.assertEqual(job[:2], (D,"Connect"))
                self.io.pending.pop()[3](OSError("asleep"))
                self.tick(delay - 1)
                self.assertFalse(self.io.pending)
                self.tick(1)
            self.io.pending[-1][3](OSError("asleep"))
            self.tick(bt.IDLE_BACKOFF[-1] - 1)
            self.assertEqual(len(self.io.pending), 1)
            self.tick(1)
            self.assertEqual(len(self.io.pending), 2)
            self.io.device.update(Connected=True)
            self.c.link_changed(D, True)
            self.tick(0)
            self.tick(2)
            self.assertEqual(len(self.io.pending), 3)
            self.assertFalse(self.io.calls)

    def test_wireless_channel_and_service_failures_do_not_authorize_link_reset(self):
        self.wireless()
        for step, detail, code in ((0,"create-socket","channel"), (bt.HID_DELAYS[1],"sdp-search","services")):
            self.tick(step)
            error = Mock()
            error.get_dbus_name.return_value = bt.BLUEZ + ".Error.Failed"
            error.get_dbus_message.return_value = "br-connection-" + detail
            self.io.pending[-1][3](error)
            self.assertEqual(self.c.state()["devices"][0]["inputReply"], code)
        self.tick(15)
        self.assertEqual([x[1] for x in self.io.pending], ["ConnectProfile"] * 2)

    def test_wireless_pnp_only_wake_connects_once_then_uses_late_input1(self):
        for services in ([], [bt.PNP]):
            self.c = bt.Controller(self.io)
            self.io.pending.clear()
            self.io.tree[D].pop("org.bluez.Input1", None)
            self.wireless(UUIDs=services, ServicesResolved=False)
            self.tick(0)
            self.tick(1)
            self.assertFalse(self.io.pending)
            self.tick(1)
            self.assertEqual([x[:2] for x in self.io.pending], [(D, "Connect")])
            self.io.pending[-1][2]()
            for seconds in (2, 8, 60):
                self.tick(seconds)
            self.assertEqual(len(self.io.pending), 1)
            self.io.tree[D]["org.bluez.Input1"] = {"ReconnectMode":"device"}
            self.tick(1)
            self.assertEqual([x[:2] for x in self.io.pending], [(D, "Connect"), (D, "ConnectProfile")])

    def test_wireless_pnp_only_never_pages_unconfirmed_mixed_or_active_pads(self):
        self.wireless(UUIDs=[bt.PNP])
        for changes in (dict(Bonded=False), dict(Trusted=False), dict(Blocked=True),
                        dict(AddressType="random"), dict(UUIDs=[bt.HOG]), dict(UUIDs=[bt.PNP, "audio"]),
                        dict(Name="Other"), dict(Icon="input-keyboard", Class=0x2540)):
            with patch.dict(self.io.device, changes):
                self.tick(0)
                self.tick(10)
                self.assertFalse(self.io.pending, changes)
        for bus in (3, 5):
            self.players.return_value = [dict(bus=bus, id="a"*32, address=MAC)]
            self.tick(0)
            self.tick(10)
            self.assertFalse(self.io.pending)

    def test_wireless_pad_second_slot_repair_uses_real_input_not_bluez_success(self):
        self.wireless(Modalias="usb:v1234p4321d0100")
        other = "77:22:33:44:55:66"
        self.io.tree[A + "/dev_77_22_33_44_55_66"] = {bt.DEVICE:dict(self.io.device, Address=other)}
        self.players.return_value = [dict(bus=5, id="a"*32, address=other, slot=1)]
        for delay in (0, bt.HID_DELAYS[1]):
            self.tick(delay)
            self.assertEqual(self.io.pending[-1][:2], (D, "ConnectProfile"))
            self.io.pending[-1][2]()
        self.tick(bt.HID_GRACE)
        self.assertEqual(self.io.pending[-1][:2], (D, "DisconnectProfile"))
        row, live = self.c.state()["devices"]
        self.assertEqual((row["playerId"], row["inputAction"], live["playerId"]), (None, "reset", "a"*32))
        self.io.pending[-1][2]()
        self.tick(0)
        self.assertEqual(self.io.pending[-1][:2], (D, "ConnectProfile"))
        self.io.pending[-1][2]()
        self.players.return_value.append(dict(bus=5, id="b"*32, address=MAC, slot=2))
        self.tick(1)
        self.assertEqual([d["playerId"] for d in self.c.state()["devices"]], ["b"*32, "a"*32])
        self.assertFalse(self.c.profiles or self.c.restore)
        self.assertEqual(len(self.io.pending), 4)
        self.assertFalse(self.io.calls)

    def test_wireless_half_open_link_repaired_once_even_with_cached_services(self):
        self.wireless(ServicesResolved=False, UUIDs=[bt.PNP])
        self.io.tree[D]["org.bluez.Input1"] = {"ReconnectMode": "device"}
        for cycle in range(2):
            for delay in (0, bt.HID_DELAYS[1]):
                self.tick(delay)
                self.assertEqual(self.io.pending[-1][:2], (D, "ConnectProfile"))
                error = Mock()
                error.get_dbus_name.return_value = "org.bluez.Error.Failed"
                error.get_dbus_message.return_value = "br-connection-busy"
                self.io.pending[-1][3](error)
            self.tick(bt.HID_GRACE)
            if cycle:
                self.assertEqual(self.c.state()["devices"][0]["inputAction"], "failed")
                break
            self.assertEqual(self.io.pending[-1][:2], (D, "Disconnect"))
            self.io.device.update(Connected=False)
            self.c.link_changed(D, False)
            self.tick(0)
            self.assertEqual(self.io.pending[-1][:2], (D, "Connect"))
            self.io.device.update(Connected=True)
            self.c.link_changed(D, True)
            self.tick(.08)
            self.assertEqual(self.io.pending[-1][:2], (D, "Connect"))
            self.tick(bt.WAKE_GRACE)
        self.tick(3600)
        self.assertEqual([x[1] for x in self.io.pending], ["ConnectProfile"] * 2 +
                         ["Disconnect", "Connect"] + ["ConnectProfile"] * 2)

    def test_wireless_profile_unavailable_uses_one_hid_only_fallback(self):
        self.wireless(Name="Third-party gamepad", Modalias="usb:v054Cp09CCd0100")
        self.tick(0)
        self.assertEqual(self.io.pending[-1][:2], (D, "ConnectProfile"))
        error = Mock()
        error.get_dbus_name.return_value = "org.bluez.Error.NotAvailable"
        self.io.pending[-1][3](error)
        self.tick(bt.HID_DELAYS[1])
        self.assertEqual(self.io.pending[-1][:2], (D, "Connect"))
        self.io.pending[-1][2]()
        self.tick(3600)
        self.assertEqual(self.c.state()["devices"][0]["inputAction"], "failed")
        self.assertEqual(len(self.io.pending), 2)
        self.assertFalse(list(self.runtime.iterdir()))

    def test_wireless_profile_fallback_never_connects_other_services(self):
        self.wireless()
        self.tick(0)
        error = Mock()
        error.get_dbus_name.return_value = "org.bluez.Error.NotAvailable"
        self.io.pending[-1][3](error)
        self.io.device.update(UUIDs=[bt.HID, "audio"])
        self.tick(bt.HID_DELAYS[1])
        self.assertEqual([x[1] for x in self.io.pending], ["ConnectProfile"] * 2)
        self.io.pending[-1][2]()
        self.tick(60)
        self.assertFalse(list(self.runtime.iterdir()))

    def test_wireless_repair_requires_identity_bond_and_unambiguous_input(self):
        self.wireless()
        for change in (dict(Name="Other", Alias="Wireless Controller"), dict(Icon="", Class=0),
                       dict(Modalias="usb:v054Cp0CE6d0100"), dict(Trusted=False), dict(Bonded=False),
                       dict(Class=0x2548), dict(Blocked=True), dict(ServicesResolved=False),
                       dict(UUIDs=[bt.HID, bt.HOG]), dict(UUIDs=[bt.HID,"audio"]), dict(AddressType="random")):
            self.assertFalse(bt.claim_stalled_pad(dict(self.io.device, **change)), change)
        for pad in (dict(bus=3, address=MAC), dict(bus=5), dict(bus=5, address=MAC)):
            self.players.return_value = [dict(pad, id="a"*32)]
            self.tick(3600)
            self.assertFalse(bt.claim_stalled_pad(self.io.device))
        self.assertFalse(self.io.pending)
        self.assertFalse(list(self.runtime.iterdir()))
        self.assertTrue(bt.wireless_controller(dict(Modalias="bluetooth:v054Cp05C4d0100")))
        self.assertTrue(bt.wireless_controller(dict(Name="ACEGAMER Wireless Controller", Class=0x2508)))

    def test_wireless_manual_disconnect_cancels_pending_profile(self):
        self.wireless()
        self.tick(0)
        self.c.handle({"action":"bt-disconnect", "id":MAC})
        self.io.pending[1][2]()
        self.io.pending[0][2]()
        self.tick(60)
        self.assertEqual([x[1] for x in self.io.pending], ["ConnectProfile", "Disconnect"])
        self.assertFalse(self.c.profiles or self.c.restore)

    def test_wireless_pending_input_retry_survives_menu_close(self):
        self.wireless()
        self.c.handle({"action":"bt-connect", "id":MAC})
        self.assertEqual(self.io.pending[-1][:2], (D, "ConnectProfile"))
        # A player seat can become usable before the profile call replies.
        self.players.return_value = [dict(bus=5, id="a"*32, address=MAC)]
        result = self.c.handle({"action":"bt-stop"})
        self.io.pending[-1][2]()
        self.assertFalse(result["busy"] or self.c.paused or self.io.calls)
        self.assertEqual(result["devices"][0]["playerId"], "a"*32)

    def test_wireless_late_service_confirmation_can_still_recover(self):
        self.wireless(ServicesResolved=False)
        for delay in (0, bt.HID_DELAYS[1]):
            self.tick(delay)
            self.io.pending[-1][2]()
        self.tick(bt.HID_GRACE)
        self.assertEqual([x[1] for x in self.io.pending], ["ConnectProfile"] * 2)
        self.assertFalse(list(self.runtime.iterdir()))
        # BlueZ delivered Input1 only after acknowledging both profile requests.
        self.io.tree[D]["org.bluez.Input1"] = {"ReconnectMode":"device"}
        self.tick(0.1)
        self.assertEqual(self.io.pending[-1][:2], (D, "DisconnectProfile"))
        self.io.pending[-1][2]()
        self.tick(1)
        self.assertEqual(self.io.pending[-1][:2], (D, "ConnectProfile"))
        self.players.return_value = [dict(bus=5, id="a"*32, address=MAC)]
        self.tick(1)
        self.assertEqual(self.c.state()["devices"][0]["playerId"], "a"*32)

    def test_wireless_no_late_reset_after_resolution_timeout(self):
        self.wireless(ServicesResolved=False)
        for delay in (0, bt.HID_DELAYS[1]):
            self.tick(delay)
            self.io.pending[-1][2]()
        self.tick(bt.HID_GRACE)
        self.tick(60)
        self.io.device.update(ServicesResolved=True)
        self.tick(1)
        self.assertEqual(self.c.state()["devices"][0]["inputAction"], "failed")
        self.assertEqual([x[1] for x in self.io.pending], ["ConnectProfile"] * 2)
        self.assertFalse(list(self.runtime.iterdir()))

    def test_wireless_busy_then_confirmed_without_device_only_cycles_hid(self):
        self.wireless(Modalias="usb:v054Cp09ccd0100")
        for delay, response, label in ((0,"busy","busy"),(bt.HID_DELAYS[1],"already-connected","accepted")):
            self.tick(delay)
            error = Mock()
            error.get_dbus_name.return_value = "org.bluez.Error.Failed"
            error.get_dbus_message.return_value = "br-connection-" + response
            self.io.pending[-1][3](error)
            row, = self.c.state()["devices"]
            self.assertEqual((row["inputReply"], row["padModel"], row["playerId"]), (label,"054C:09CC",None))
        self.tick(bt.HID_GRACE)
        self.assertEqual([x[1] for x in self.io.pending], ["ConnectProfile"]*2+["DisconnectProfile"])
        self.players.return_value = [dict(bus=5, id="a"*32, address=MAC)]
        self.tick(1)
        row, = self.c.state()["devices"]
        self.assertFalse({"inputReply","padModel","inputStatus"} & row.keys())

    def test_wireless_error_is_never_an_acknowledgement_or_a_ui_message(self):
        self.wireless(Modalias="usb:v1234p09ccd0100/ignored")
        for delay in (0, bt.HID_DELAYS[1]):
            self.tick(delay)
            error = Mock()
            error.get_dbus_name.return_value = "org.bluez.Error.Failed"
            error.get_dbus_message.return_value = "br-connection-busy" if not delay else "private error"
            self.io.pending[-1][3](error)
        self.tick(30)
        row, = self.c.state()["devices"]
        self.assertEqual(row["inputReply"], "error")
        self.assertNotIn("padModel", row)
        self.assertNotIn("private error", str(row))
        self.assertEqual([x[1] for x in self.io.pending], ["ConnectProfile"]*2)

    def test_manual_relink_after_profile_failure_never_uses_stale_slot(self):
        self.wireless()
        self.tick(0)
        request = {"action":"bt-relink","id":MAC}
        self.assertFalse(self.c.handle(request)["ok"])
        for delay in (0, bt.HID_DELAYS[1]):
            self.tick(delay)
            self.io.pending[-1][3](RuntimeError("no profile"))
        row, = self.c.state()["devices"]
        self.assertTrue(row["canRelink"])
        with patch.object(bt, "input_status", return_value=bt.InputStatus("initializing")):
            row, = self.c.state()["devices"]
            self.assertNotIn("canRelink", row)
        self.players.return_value = [dict(bus=5, id="a"*32, address=MAC)]
        self.assertFalse(self.c.handle(request)["ok"])
        self.players.return_value = []
        self.assertTrue(self.c.handle(request)["ok"])
        self.assertFalse(self.c.handle(request)["ok"])
        self.io.device.update(Connected=False)
        self.c.link_changed(D, False)
        self.tick(0)
        self.assertEqual([x[:2] for x in self.io.pending], [(D, "ConnectProfile")]*2+[(D,"Disconnect"),(D,"Connect")])
        self.assertFalse(self.c.restore)

    def test_wireless_async_bluez_already_connected_still_needs_input(self):
        self.wireless()
        for delay in (0, bt.HID_DELAYS[1]):
            self.tick(delay)
            error = Mock()
            error.get_dbus_name.return_value = "org.bluez.Error.Failed"
            error.get_dbus_message.return_value = "br-connection-already-connected"
            self.io.pending[-1][3](error)
        self.tick(bt.HID_GRACE)
        self.assertEqual(self.io.pending[-1][:2], (D, "DisconnectProfile"))
        self.assertIsNone(self.c.state()["devices"][0]["playerId"])

    def test_wireless_late_confirmation_never_disturbs_a_new_player(self):
        self.wireless(ServicesResolved=False)
        for delay in (0, bt.HID_DELAYS[1]):
            self.tick(delay)
            self.io.pending[-1][2]()
        self.tick(bt.HID_GRACE)
        self.io.device.update(ServicesResolved=True)
        self.players.return_value = [dict(bus=5, id="f"*32, address=MAC)]
        self.tick(1)
        self.assertFalse(self.c.profiles or self.c.restore)
        self.assertEqual([x[1] for x in self.io.pending], ["ConnectProfile"] * 2)
        self.assertFalse(list(self.runtime.iterdir()))

    def test_wireless_guide_node_is_not_a_playable_pad(self):
        self.wireless()
        node = self.hid / "0005:054C:09CC.0001"
        source = node / "input/input12"
        (source / "capabilities").mkdir(parents=True)
        (source / "event12").mkdir()
        (node / "uevent").write_text("HID_ID=0005:0000054C:000009CC\nHID_UNIQ=" + MAC + "\n")
        (source / "capabilities/key").write_text("1001000000000000 0 0 0 0")
        with patch.object(bt.player_slots, "_readable", return_value=True):
            self.assertEqual(bt.input_status(MAC).state, "unsupported")
            self.tick(5)
        self.assertFalse(self.io.pending)

    def test_input_action_eligibility_and_no_mixed_bearers(self):
        self.io.device.update(Connected=True, Name="Pro Controller")
        for props, expected in ((dict(Paired=False), "unpaired"), (dict(Trusted=False), "untrusted"),
                                (dict(UUIDs=[bt.PNP]), "no-hid"), (dict(UUIDs=[bt.HID, bt.HOG]), "le"),
                                (dict(UUIDs=[bt.HOG]), "le"), (dict(AddressType="random"), "le"),
                                (dict(Class=0x2548), "no-hid")):
            with patch.dict(self.io.device, props):
                self.tick(2)
                self.tick(12)
                self.assertEqual(self.c.state()["devices"][0]["inputAction"], expected)
        self.io.tree[D]["org.bluez.Input1"] = {"ReconnectMode": "host"}
        self.io.device.update(UUIDs=[bt.HOG])
        self.tick(1)
        self.tick(2)
        self.assertFalse(self.io.pending)
        self.assertEqual(self.c.state()["devices"][0]["inputAction"], "le")
        self.c.handle({"action": "bt-disconnect", "id": MAC})
        self.assertEqual(self.c.state()["devices"][0]["inputAction"], "paused")

    def test_pro_profile_is_bounded_and_manual_disconnect_wins(self):
        self.io.device.update(Name="GGiking Wireless Pro Controller", Connected=True)
        self.tick(1)
        for delay in bt.HID_DELAYS:
            self.tick(delay)
            self.assertEqual(self.io.pending[-1][:2], (D, "ConnectProfile"))
            self.io.pending[-1][3](OSError())
        self.tick(3600)
        self.assertEqual(len(self.io.pending), len(bt.HID_DELAYS))
        self.io.device["Connected"] = False
        self.tick(1)
        self.io.device["Connected"] = True
        self.tick(1)
        self.tick(bt.HID_DELAYS[0])
        job = self.io.pending[-1]
        self.assertEqual(len(self.io.pending), len(bt.HID_DELAYS)+1)
        self.c.handle({"action":"bt-disconnect", "id":MAC})
        self.io.pending[-1][2]()
        job[2]()  # late profile reply
        self.tick(600)
        self.io.device["Connected"] = False
        self.tick(600)
        self.assertEqual(self.io.pending[-1][:2], (D, "Disconnect"))
        self.assertEqual(self.c.message, "Getrennt.")

    def test_pro_no_repair_for_le_or_ambiguous_or_untrusted_devices(self):
        self.io.device.update(Name="Pro Controller", Connected=True)
        for props in (dict(UUIDs=[bt.HOG]), dict(Trusted=False), dict(Paired=False),
                      dict(Blocked=True), dict(Icon="input-keyboard")):
            with patch.dict(self.io.device, props):
                self.tick(60)
                self.tick(60)
        for pads in ([dict(bus=5, id="d"*32)], [dict(bus=5, address=MAC, id=x*32) for x in "ab"]):
            self.players.return_value = pads
            self.tick(60)
            self.tick(60)
            self.assertNotIn("playerId", self.c.state()["devices"][0])
        self.assertFalse(self.io.pending)

    def test_controller_order_survives_reordered_refresh_but_not_disconnect(self):
        twin = dict(self.io.device, Address="77:22:33:44:55:66", Connected=True)
        other = A + "/dev_77_22_33_44_55_66"
        self.io.tree[other] = {bt.DEVICE: twin}
        self.io.tree[A + "/dev_55_22_33_44_55_66"] = {bt.DEVICE: dict(
            Address="55:22:33:44:55:66", Connected=True, Icon="input-keyboard")}
        def order():
            self.c.refresh()
            return {d["id"]: d["connectedOrder"] for d in self.c.state()["devices"] if "connectedOrder" in d}
        self.assertEqual(order(), {twin["Address"]: 1})
        self.io.device.update(Connected=True)
        self.assertEqual(order(), {twin["Address"]: 1, MAC: 2})
        self.io.tree = dict(reversed(self.io.tree.items()))
        self.assertEqual(order(), {twin["Address"]: 1, MAC: 2})
        twin.update(Connected=False)
        self.assertEqual(order(), {MAC: 1})
        twin.update(Connected=True)
        self.assertEqual(order(), {MAC: 1, twin["Address"]: 2})

    def test_signal_order_survives_coalesced_reconciliation(self):
        twin = dict(self.io.device, Address="77:22:33:44:55:66")
        other = A + "/dev_77_22_33_44_55_66"
        self.io.tree[other] = {bt.DEVICE: twin}
        self.c.refresh()
        for path in (other, D):
            self.io.tree[path][bt.DEVICE]["Connected"] = True
            self.c.link_changed(path, True)
        self.tick(0)
        self.assertEqual(list(self.c.connected_pads), [twin["Address"], MAC])
        self.tick(1)
        self.assertEqual([x[0] for x in self.io.pending], [other, D])

    def unbound_ds4(self, product="09CC", **kw):
        self.wireless(**kw)
        node = self.hid / f"0005:054C:{product}.0004"
        node.mkdir()
        (node / "uevent").write_text(f"HID_ID=0005:0000054C:0000{product}\nHID_UNIQ={MAC}\n")
        self.tick(0)
        return node

    def test_unbound_ds4_uses_exact_model_and_only_rebuilds_hid(self):
        node = self.unbound_ds4(Modalias="bluetooth:v054Cp09ccd0100")
        self.assertIsNotNone(bt.input_status(MAC).unbound)
        self.tick(bt.DS4_DRIVER_GRACE - 1)
        self.assertFalse(self.io.pending)
        self.tick(1)
        self.assertEqual(self.io.pending[-1][:2], (D, "DisconnectProfile"))
        self.io.pending[-1][2]()
        (node / "uevent").unlink()
        node.rmdir()
        self.tick(1)
        self.assertEqual(self.io.pending[-1][:2], (D, "ConnectProfile"))
        self.io.pending[-1][2]()
        self.players.return_value = [dict(bus=5, id="a"*32, address=MAC)]
        self.tick(1)
        self.assertEqual(self.c.state()["devices"][0]["playerId"], "a"*32)
        self.assertEqual(len(self.io.pending), 2)
        self.assertFalse(self.io.calls)

    def test_unbound_ds4_no_modalias_shares_reset_limit_with_missing_profile(self):
        node = self.unbound_ds4("05C4")
        self.tick(bt.DRIVER_GRACE)
        self.assertEqual(self.io.pending[-1][:2], (D, "DisconnectProfile"))
        (node / "uevent").unlink()
        node.rmdir()
        # A service restart now sees the same peer without any HID node.
        self.c = bt.Controller(self.io)
        for delay in (0, bt.HID_DELAYS[1]):
            self.tick(delay)
            self.assertEqual(self.io.pending[-1][:2], (D, "ConnectProfile"))
            self.io.pending[-1][2]()
        self.tick(bt.HID_GRACE)
        self.unbound_ds4("05C4")
        self.tick(bt.DRIVER_GRACE)
        self.assertEqual([x[1] for x in self.io.pending],
                         ["DisconnectProfile", "ConnectProfile", "ConnectProfile"])
        self.assertEqual(len(list(self.runtime.iterdir())), 1)

    def test_unbound_ds4_requires_exact_hid_identity_and_exclusive_trusted_link(self):
        node = self.unbound_ds4("05C4")
        identity = bt.input_status(MAC).unbound
        self.assertIsNotNone(identity)
        for changes in (dict(Modalias="usb:v054Cp09CCd0100"), dict(Modalias="usb:v057Ep2009d0100"),
                        dict(Modalias="usb:v1234p4321d0100"), dict(Trusted=False), dict(Bonded=False),
                        dict(ServicesResolved=False), dict(AddressType="random"), dict(Blocked=True),
                        dict(UUIDs=[bt.HID, bt.HOG]), dict(UUIDs=[bt.HID, "audio"])):
            self.assertFalse(bt.claim_stalled_pad(dict(self.io.device, **changes), identity), changes)
        for prefix in ("0003", "0005"):
            duplicate = self.hid / (prefix + ":054C:05C4.0005")
            duplicate.mkdir()
            (duplicate / "uevent").write_text(f"HID_UNIQ={MAC}\n")
            self.assertIsNone(bt.input_status(MAC).unbound)
            (duplicate / "uevent").unlink()
            duplicate.rmdir()
        original = (node / "uevent").read_text()
        for text in (original.replace("05C4", "09CC"), original + "DRIVER=playstation\n",
                     original + f"HID_UNIQ={MAC}\n", original + "HID_ID=0005:0000054C:000005C4\n"):
            (node / "uevent").write_text(text)
            self.assertIsNone(bt.input_status(MAC).unbound)
        (node / "uevent").write_text(original)
        for child in ("driver", "hidraw", "input", "leds", "power_supply"):
            (node / child).mkdir()
            self.assertFalse(bt.claim_stalled_pad(self.io.device, identity))
            (node / child).rmdir()
        self.assertFalse(bt.claim_stalled_pad(self.io.device, (node.name, identity[1] + 1)))
        self.players.side_effect = [[], [dict(bus=5, id="a"*32, address=MAC)]]
        self.tick(bt.DRIVER_GRACE)
        self.assertEqual(self.players.call_args.kwargs, {"refresh":True})
        self.assertFalse(self.io.pending or list(self.runtime.iterdir()))

    def unbound_pro(self):
        self.io.device.update(Name="GGiking Wireless Pro Controller", Connected=True, Bonded=True,
                              ServicesResolved=True, AddressType="public", UUIDs=[bt.HID, bt.PNP])
        node = self.hid / "0005:057E:2009.0004"
        node.mkdir()
        (node / "uevent").write_text("HID_ID=0005:0000057E:00002009\nHID_UNIQ=" + MAC.lower() + "\n")
        self.tick(1)
        return node

    def test_unbound_pro_without_bluez_modalias_resets_only_its_profile_once(self):
        node = self.unbound_pro()
        twin = dict(self.io.device, Address="77:22:33:44:55:66")
        self.io.tree[A + "/dev_77_22_33_44_55_66"] = {bt.DEVICE: twin}
        self.players.return_value = [dict(bus=5, id="a"*32, address=twin["Address"])]
        self.tick(bt.DRIVER_GRACE - 1)
        rows = self.c.state()["devices"]
        self.assertEqual(rows[0]["inputStatus"], "driver")
        self.assertNotIn("inputStatus", rows[1])
        self.assertFalse(self.io.pending)
        self.tick(1)
        self.assertEqual([x[:2] for x in self.io.pending], [(D, "DisconnectProfile")])
        self.io.pending[-1][2]()
        (node / "uevent").unlink()
        node.rmdir()
        self.tick(bt.RADIO_GAP)
        self.assertEqual(self.io.pending[-1][:2], (D, "ConnectProfile"))
        self.io.pending[-1][2]()
        self.c = bt.Controller(self.io)
        self.unbound_pro()
        self.tick(3600)
        self.assertEqual(len(self.io.pending), 2)
        self.assertEqual(len(list(self.runtime.iterdir())), 1)

    def test_unbound_pro_does_not_interrupt_late_input_or_bound_driver(self):
        node = self.unbound_pro()
        for subdir in ("driver", "hidraw", "input"):
            (node / subdir).mkdir()
            self.tick(bt.DRIVER_GRACE)
            (node / subdir).rmdir()
            self.tick(1)
        self.players.side_effect = [[], [dict(bus=5, id="a"*32, address=MAC)]]
        self.tick(bt.DRIVER_GRACE)
        self.assertEqual(self.players.call_args.kwargs, {"refresh":True})
        self.assertFalse(self.io.pending)
        self.assertFalse(list(self.runtime.iterdir()))

    def test_unbound_pro_rechecks_identity_and_services(self):
        node = self.unbound_pro()
        identity = bt.input_status(MAC).unbound
        self.assertIsNotNone(identity)
        for changes in (dict(Modalias="usb:v057ep2006d0001"), dict(UUIDs=[bt.HID, bt.HOG]),
                        dict(UUIDs=[bt.HID, "audio"]), dict(Bonded=False), dict(Trusted=False)):
            self.assertFalse(bt.claim_stalled_pad(dict(self.io.device, **changes), identity))
        other = self.hid / "0005:057E:2009.0005"
        other.mkdir()
        (other / "uevent").write_text((node / "uevent").read_text())
        self.assertIsNone(bt.input_status(MAC).unbound)  # Two nodes claim the same peer.
        self.tick(bt.DRIVER_GRACE)
        (node / "uevent").unlink()
        node.rmdir()
        self.assertFalse(bt.claim_stalled_pad(self.io.device, identity))
        self.tick(1)
        self.tick(bt.DRIVER_GRACE - 1)
        self.assertFalse(self.io.pending)
        self.assertFalse(list(self.runtime.iterdir()))

    def test_unbound_pro_does_not_override_manual_disconnect(self):
        self.unbound_pro()
        self.tick(bt.DRIVER_GRACE)
        job = self.io.pending[-1]
        self.c.handle({"action":"bt-disconnect", "id":MAC})
        self.io.pending[-1][2]()
        job[2]()
        self.tick(60)
        self.assertEqual([x[1] for x in self.io.pending], ["DisconnectProfile", "Disconnect"])

    def test_kernel_identity_without_a_pro_name_and_delayed_profile_reply(self):
        node = self.unbound_pro()
        self.io.device.update(Name="Third-party gamepad")
        self.tick(bt.DRIVER_GRACE)
        (node / "uevent").unlink()
        node.rmdir()
        self.tick(2)
        self.io.pending[-1][2]()
        self.tick(bt.RADIO_GAP)
        self.assertEqual([x[1] for x in self.io.pending], ["DisconnectProfile", "ConnectProfile"])

    def test_other_gamepad_diagnostics_without_profile_changes(self):
        self.io.device.update(Connected=True, Bonded=True, ServicesResolved=True, AddressType="public")
        def status():
            self.tick(60)
            return self.c.state()["devices"][0]["inputStatus"]
        self.assertEqual(status(), "missing")
        node = self.hid / "0005:1234:5678.0001"
        node.mkdir()
        (node / "uevent").write_text("HID_ID=0005:00001234:00005678\nHID_UNIQ=" + MAC + "\n")
        self.assertEqual(status(), "driver")
        self.assertEqual(status(), "driver")
        source = node / "input/input12"
        (source / "capabilities").mkdir(parents=True)
        (source / "event12").mkdir()
        (source / "capabilities/key").write_text("1")
        self.assertEqual(status(), "unsupported")
        (source / "capabilities/key").write_text("f000000000000 0 0 0 0")
        with patch.object(bt.player_slots, "_readable", return_value=False):
            self.assertEqual(status(), "permission")
        with patch.object(bt.player_slots, "_readable", return_value=True):
            self.assertEqual(status(), "initializing")
        self.assertFalse(self.io.pending)

    def stalled(self, reason="br-connection-busy", name="org.bluez.Error.Failed"):
        self.io.device.update(Name="Pro Controller", Connected=True, Modalias="usb:v057Ep2009d0001",
                              Bonded=True, ServicesResolved=True, AddressType="public", UUIDs=[bt.HID, bt.PNP])
        self.tick(1)
        for delay in bt.HID_DELAYS:
            self.tick(delay)
            self.assertEqual(self.io.pending[-1][:2], (D, "ConnectProfile"))
            error = Mock()
            error.get_dbus_name.return_value = name
            error.get_dbus_message.return_value = reason
            self.io.pending[-1][3](error)

    def test_only_one_reset_per_boot_of_confirmed_half_open_link(self):
        self.stalled()
        self.tick(bt.HID_GRACE - 1)
        self.assertEqual(len(self.io.pending), 2)
        self.tick(1)
        self.assertEqual(self.io.pending[-1][:2], (D, "Disconnect"))
        self.io.pending[-1][2]()
        self.io.device.update(Connected=False)
        self.tick(bt.RADIO_GAP)
        self.assertEqual(self.io.pending[-1][:2], (D, "Connect"))
        self.io.pending[-1][2]()
        self.assertFalse(self.c.paused)
        self.assertEqual(len(list(self.runtime.iterdir())), 1)
        self.c = bt.Controller(self.io)  # Restart the agent without a reboot.
        self.stalled()
        self.tick(60)
        self.assertEqual([x[1] for x in self.io.pending].count("Disconnect"), 1)

    def test_cached_input1_busy_recovery_before_next_radio_page(self):
        self.io.tree[D]["org.bluez.Input1"] = {"ReconnectMode":"device"}
        self.stalled()
        self.io.device.update(ServicesResolved=False, UUIDs=[bt.PNP])
        self.tick(bt.HID_GRACE)
        self.assertEqual(self.io.pending[-1][:2], (D, "Disconnect"))
        self.assertEqual(self.c.state()["devices"][0]["inputAction"], "reset")
        self.io.device.update(Connected=False)
        self.c.link_changed(D, False)
        self.tick(0)
        self.assertEqual(self.io.pending[-1][:2], (D, "Connect"))
        self.assertLess(self.now - 1001, bt.RADIO_GAP)

    def test_partial_input1_allows_request_but_not_reset_or_profile_masking(self):
        self.io.tree[D]["org.bluez.Input1"] = {}
        self.stalled()
        self.io.device.update(ServicesResolved=False, UUIDs=[])
        self.tick(bt.HID_GRACE)
        self.assertEqual([t[1] for t in self.io.pending], ["ConnectProfile"] * 2)
        self.assertTrue(bt.classic_pad(self.c.devices[D]))
        self.io.tree[D]["org.bluez.Input1"] = {"ReconnectMode": "device"}
        self.io.device.update(UUIDs=[bt.PNP, "audio"])
        self.c.refresh()
        self.assertIn("audio", self.c.devices[D]["UUIDs"])
        self.assertFalse(bt.claim_stalled_pad(self.c.devices[D]))
        self.assertFalse(list(self.runtime.iterdir()))

    def test_two_successes_without_hid_reset_only_the_pro_profile(self):
        self.io.device.update(Name="Pro Controller", Connected=True, Modalias="usb:v057Ep2009d0001",
                              Bonded=True, ServicesResolved=True, AddressType="public", UUIDs=[bt.HID, bt.PNP])
        self.tick(1)
        for delay in bt.HID_DELAYS:
            self.tick(delay)
            self.io.pending[-1][2]()
            self.assertEqual(self.c.state()["devices"][0]["inputAction"], "retry")
        self.tick(bt.HID_GRACE)
        self.assertEqual(self.io.pending[-1][:2], (D, "DisconnectProfile"))
        self.io.pending[-1][2]()
        self.tick(1)
        self.io.pending[-1][2]()
        self.tick(60)
        self.assertEqual([t[1] for t in self.io.pending],
                         ["ConnectProfile", "ConnectProfile", "DisconnectProfile", "ConnectProfile"])
        self.assertEqual(self.c.state()["devices"][0]["inputAction"], "failed")
        self.assertEqual(len(list(self.runtime.iterdir())), 1)

    def test_in_progress_deferral_has_a_limit(self):
        self.stalled(name="org.bluez.Error.InProgress")
        self.tick(bt.HID_DELAYS[-1])
        error = Mock()
        error.get_dbus_name.return_value = "org.bluez.Error.InProgress"
        self.io.pending[-1][3](error)
        self.tick(60)
        self.assertEqual([t[1] for t in self.io.pending], ["ConnectProfile"] * 3)
        self.assertEqual(self.c.state()["devices"][0]["inputAction"], "failed")

    def test_no_forced_reconnect_over_manual_disconnect(self):
        self.stalled()
        self.tick(bt.HID_GRACE)
        reply = self.io.pending[-1][2]
        self.assertEqual(self.io.pending[-1][:2], (D, "Disconnect"))
        self.c.handle({"action":"bt-disconnect", "id":MAC})
        self.io.pending[-1][2]()
        self.io.device.update(Connected=False)
        reply()
        self.tick(1)
        self.tick(60)
        self.assertEqual([t[1] for t in self.io.pending], ["ConnectProfile", "ConnectProfile",
                                                          "Disconnect", "Disconnect"])
        self.assertFalse(self.c.restore)

    def test_usb_arriving_after_reset_cancels_immediate_restore(self):
        self.stalled()
        self.tick(bt.HID_GRACE)
        self.io.device.update(Connected=False)
        self.players.return_value = [dict(bus=3, address=MAC, id="f"*32)]
        self.tick(1)
        self.tick(60)
        self.assertFalse(self.c.restore)
        self.assertEqual(self.io.pending[-1][:2], (D, "Disconnect"))

    def test_playable_bluetooth_after_reset_cancels_immediate_restore(self):
        self.stalled()
        self.tick(bt.HID_GRACE)
        self.io.device.update(Connected=False)
        self.players.return_value = [dict(bus=5, address=MAC, id="f"*32)]
        self.tick(1)
        self.tick(60)
        self.assertFalse(self.c.restore)
        self.assertEqual(self.io.pending[-1][:2], (D, "Disconnect"))

    def test_stalled_link_does_not_reset_after_other_errors_or_late_input(self):
        self.stalled(reason="br-connection-refused")
        self.tick(60)
        self.c = bt.Controller(self.io)
        self.stalled(name="org.bluez.Error.InProgress")
        self.tick(60)
        self.c = bt.Controller(self.io)
        self.stalled()
        # Input arrives between the periodic check and the final uncached check.
        self.players.side_effect = [[], [dict(bus=5, id="f"*32, address=MAC)]]
        self.tick(60)
        self.assertEqual(self.players.call_args.kwargs, {"refresh":True})
        self.assertTrue(all(x[1] == "ConnectProfile" for x in self.io.pending))
        self.assertFalse(list(self.runtime.iterdir()))

    def test_stalled_link_rejects_raw_hid_unknown_state_and_other_profiles(self):
        self.stalled()
        for changes in (dict(Trusted=False), dict(Blocked=True), dict(Bonded=False),
                        dict(AddressType="random"), dict(Connected=False),
                        dict(UUIDs=[bt.HID, bt.HOG]), dict(Modalias="usb:v057ep2006d0001"),
                        dict(UUIDs=[bt.HID, "audio"]), dict(ServicesResolved=False)):
            self.assertFalse(bt.claim_stalled_pad(dict(self.io.device, **changes)))
        raw = self.hid / "0005:057E:2009.0004"
        raw.mkdir()
        self.assertFalse(bt.claim_stalled_pad(self.io.device))
        for addr in ("", "00:00:00:00:00:00", MAC.lower()):
            (raw / "uevent").write_text("HID_UNIQ=" + addr + "\n")
            self.assertFalse(bt.claim_stalled_pad(self.io.device))
        self.tick(60)
        self.assertTrue(all(x[1] == "ConnectProfile" for x in self.io.pending))
        self.assertFalse(list(self.runtime.iterdir()))

    def test_stalled_link_respects_manual_disconnect(self):
        self.stalled()
        self.c.handle({"action":"bt-disconnect", "id":MAC})
        self.io.pending[-1][2]()
        self.tick(60)
        self.assertEqual([x[1] for x in self.io.pending], ["ConnectProfile", "ConnectProfile", "Disconnect"])
        self.assertFalse(list(self.runtime.iterdir()))

    def test_pro_boot_with_incomplete_cache_and_late_power_on(self):
        self.io.device.pop("UUIDs")
        self.io.device.pop("Icon")
        self.io.device.update(Name="Pro Controller")
        self.tick(5)
        self.assertFalse(self.io.pending)  # a name alone never authorizes reconnect
        self.io.tree[D]["org.bluez.Input1"] = {"ReconnectMode":"any"}
        self.tick(1)
        self.assertEqual(self.io.pending[-1][:2], (D, "Connect"))
        for i, wait in enumerate((*bt.PRO_BACKOFF, bt.PRO_BACKOFF[-1]), 1):
            self.io.pending[-1][3](OSError("asleep"))
            self.tick(wait-1)
            self.assertEqual(len(self.io.pending), i)
            self.tick(1)
            self.assertEqual(len(self.io.pending), i+1)
        self.io.pending[-1][2]()
        self.io.device["Connected"] = True
        self.tick(1)
        self.tick(bt.HID_DELAYS[0]-1)
        self.players.return_value = [dict(bus=5, address=MAC, id="a"*32)]
        self.tick(3600)
        self.assertTrue(all(job[:2] == (D, "Connect") for job in self.io.pending))
        self.assertNotIn("UUIDs", self.io.device)

    def test_pro_usb_precedence_by_address(self):
        self.io.device.update(Name="Pad", Icon="", Modalias="usb:v057Ep2009d0201", UUIDs=[])
        self.players.return_value = [dict(bus=3, address=MAC, id="f"*32)]
        self.tick(60)
        self.io.device.update(UUIDs=[bt.HID], Connected=True)
        self.tick(1)
        self.tick(60)
        self.assertFalse(self.io.pending)
        self.io.device.update(Connected=False, UUIDs=[])
        self.players.return_value = []
        self.tick(4)
        self.assertEqual(self.io.pending[-1][:2], (D, "Connect"))

    def test_idle_for_hours_then_link_loss(self):
        self.tick(3)
        self.assertFalse(self.io.pending)
        self.tick(1)
        for wait in (*bt.BACKOFF, 60, 60, 3600):
            previous = len(self.io.pending)
            self.io.pending[-1][3](OSError("asleep"))
            self.tick(min(wait, 60) - 1)
            self.assertEqual(len(self.io.pending), previous)
            self.tick(wait - min(wait, 60) + 1)
            self.assertEqual(len(self.io.pending), previous + 1)
        self.io.device["Connected"] = True
        self.io.pending[-1][2]()
        self.tick(3600)
        count = len(self.io.pending)
        self.io.device["Connected"] = False
        self.tick(2)
        self.assertEqual(len(self.io.pending), count)
        self.tick(2)
        self.assertEqual(len(self.io.pending), count + 1)
        self.assertEqual(self.c.retries[MAC][1], self.now + bt.BACKOFF[0])
        self.assertFalse(self.io.calls)
        self.assertTrue(all(job[:2] == (D, "Connect") for job in self.io.pending))
        self.assertFalse(self.c.state()["busy"])

    def test_known_hid_only(self):
        for props in (dict(Name="Nintendo RVL-CNT-01-TR"), dict(Alias="Joy-Con (R)"),
                      dict(Name="Wireless Controller", Class=0x2508),
                      dict(Name="Xbox Wireless Controller", UUIDs=[bt.HOG]),
                      dict(Appearance=964), dict(Class=0x2504), dict(Icon="input-gaming"),
                      dict(CablePairing=True, Modalias="usb:v054Cp09CCd0001")):
            self.assertTrue(bt.reconnectable(dict(Trusted=True, Bonded=True, **props)), props)
        for props in (dict(Trusted=False), dict(Paired=False), dict(Blocked=True),
                      dict(Paired=False, CablePairing=True), dict(UUIDs=["audio"]),
                      dict(Icon="input-keyboard"), dict(Icon="input-mouse"), dict(Icon="phone", Name="Phone"),
                      dict(Icon="phone", Name="Controller", UUIDs=[])):
            self.assertFalse(bt.reconnectable({**self.io.device, **props}), props)
        self.io.device.update(Paired=False, CablePairing=True)
        self.tick(60)
        self.assertFalse(self.io.pending)
        self.io.device["Bonded"] = True
        self.tick(5)
        self.assertEqual(self.io.pending[-1][:2], (D, "Connect"))

    def test_no_interference_with_setup_or_radio_off(self):
        self.io.radio["Powered"] = False
        self.tick(60)
        self.io.radio.update(Powered=True, PowerState="off-blocked")
        self.tick(60)
        self.io.radio.update(PowerState="on", Discovering=True)
        self.tick(30)
        self.tick(30)
        self.io.radio["Discovering"] = False
        for cmd in ("bt-scan", "bt-usb"):
            self.c.handle({"action": cmd})
            self.tick(10)
            self.c.handle({"action": "bt-stop"})
        self.io.device["Trusted"] = False
        self.tick(30)
        self.assertFalse(self.io.pending)
        self.io.device["Trusted"] = True
        self.tick(1)
        self.assertEqual(len(self.io.pending), 1)
        self.assertFalse(self.c.handle({"action": "bt-connect", "id": MAC})["ok"])
        self.assertEqual(len(self.io.pending), 1)
        self.c.handle({"action": "bt-forget", "id": MAC})
        self.io.pending[0][2]()
        self.tick(3600)
        self.assertEqual(len(self.io.pending), 1)
        self.assertEqual(self.c.message, "Kopplung gelöscht.")

    def test_explicit_disconnect_then_manual_resume(self):
        self.io.device["Connected"] = True
        self.c.handle({"action": "bt-disconnect", "id": MAC})
        self.io.pending[-1][2]()
        self.io.device["Connected"] = False
        self.tick(600)
        self.io.radio["Powered"] = False
        self.tick(1)
        self.io.radio["Powered"] = True
        self.tick(30)
        self.tick(3600)
        self.assertEqual([x[1] for x in self.io.pending], ["Disconnect"])
        self.c.handle({"action": "bt-connect", "id": MAC})
        self.tick(30)
        self.assertEqual(len(self.io.pending), 2)
        self.io.pending[-1][2]()
        self.io.device["Connected"] = True
        self.tick(5)
        self.io.device["Connected"] = False
        self.tick(5)
        self.assertEqual([x[1] for x in self.io.pending], ["Disconnect", "Connect", "Connect"])

    def test_serial_fair_and_stale_reply(self):
        second = A + "/dev_77_22_33_44_55_66"
        self.io.tree[second] = {bt.DEVICE: dict(self.io.device, Address="77:22:33:44:55:66")}
        self.tick(4)
        self.tick(bt.RADIO_GAP)
        self.assertEqual(len(self.io.pending), 1)
        self.tick(bt.CONNECT_TIMEOUT + 2 - bt.RADIO_GAP)
        self.assertEqual([job[0] for job in self.io.pending], [D, second])
        self.io.pending[0][3](OSError())
        self.tick(bt.RADIO_GAP)
        self.assertEqual(len(self.io.pending), 2)
        self.io.pending[1][3](OSError())
        self.tick(1)
        self.assertEqual(self.io.pending[-1][0], D)

    def test_transport_failure_and_global_cooldown(self):
        second = A + "/dev_77_22_33_44_55_66"
        self.io.tree[second] = {bt.DEVICE: dict(self.io.device, Address="77:22:33:44:55:66")}
        with patch.object(self.io, "invoke", side_effect=OSError()):
            self.tick(10)
        self.tick(bt.RADIO_GAP - 1)
        self.assertFalse(self.io.pending)
        self.tick(1)
        self.assertEqual(self.io.pending[-1][0], second)

    def test_multiple_adapters_prefer_saved_then_connected_but_hold_setup(self):
        second = "/org/bluez/hci1"
        self.io.tree[second] = {bt.ADAPTER: dict(Powered=True)}
        other = dict(self.io.device, Address="77:22:33:44:55:66")
        self.io.tree[second + "/dev_77_22_33_44_55_66"] = {bt.DEVICE: other}
        self.io.device["Paired"] = False
        self.c.refresh()
        self.assertEqual(self.c.adapter, second)
        self.io.device["Paired"] = True
        self.c.refresh()
        self.assertEqual(self.c.adapter, second)
        self.c.handle({"action": "bt-scan"})
        self.io.device["Connected"] = True
        self.tick(5)
        self.assertEqual(self.c.adapter, second)
        self.c.handle({"action": "bt-stop"})
        self.tick(1)
        self.assertEqual(self.c.adapter, A)


    def pi_link(self, model="usb:v054Cp09CCd0100", **changes):
        self.c.pi5 = True
        self.wireless(Modalias=model, **changes)
        self.tick(0)
        self.tick(bt.WAKE_GRACE + .01)

    def reply_error(self, detail, name="org.bluez.Error.Failed"):
        error = Mock()
        error.get_dbus_name.return_value = name
        error.get_dbus_message.return_value = detail
        self.io.pending[-1][3](error)

    def blocked_channel(self):
        self.pi_link()
        self.reply_error("br-connection-bad-socket")
        self.tick(bt.HID_DELAYS[-1])
        self.assertEqual(self.io.pending[-1][:2], (D, "Connect"))
        self.reply_error("br-connection-unknown")
        self.assertEqual(self.c.state()["devices"][0]["inputReply"], "unknown")

    def test_pi_ds4_poll_before_signal_gives_pad_first_chance(self):
        self.c.pi5 = True
        self.wireless(Connected=False, Modalias="bluetooth:v054Cp05C4d0100")
        self.io.tree[D][bt.BLUEZ + ".Input1"] = {"ReconnectMode":"any"}
        self.tick(0)
        self.io.device["Connected"] = True
        self.c.handle({"action":"bt-status"})
        self.tick(.075)
        self.c.link_changed(D, True)
        self.players.return_value = [dict(bus=5, id="a"*32, address=MAC)]
        self.tick(1)
        self.assertFalse(self.io.pending)
        self.assertEqual(self.c.state()["devices"][0]["playerId"], "a"*32)

    def test_pi_ds4_in_progress_does_not_consume_hid_attempts_or_reset(self):
        self.pi_link()
        for i in range(4):
            self.assertEqual(len(self.io.pending), i + 1)
            self.reply_error("br-connection-busy", "org.bluez.Error.InProgress")
            self.assertEqual(self.c.profiles[MAC].attempts, 0)
            self.tick(bt.HID_DELAYS[-1])
        self.tick(120)
        row, = self.c.state()["devices"]
        self.assertTrue(row["canRelink"])
        self.assertEqual(row["inputReply"], "timeout")
        self.assertEqual([x[1] for x in self.io.pending], ["ConnectProfile"] * 4)
        self.assertFalse(list(self.runtime.iterdir()))

    def test_pi_ds4_slow_reply_leaves_time_for_evdev(self):
        self.pi_link()
        self.tick(7)
        self.assertEqual(len(self.io.pending), 1)
        self.io.pending[0][2]()
        self.tick(.08)
        self.players.return_value = [dict(bus=5, id="f"*32, address=MAC)]
        self.tick(2)
        self.assertEqual(len(self.io.pending), 1)
        self.assertEqual(self.c.state()["devices"][0]["playerId"], "f"*32)

    def test_pi_ds4_only_unbound_exact_hid_is_rebuilt_after_driver_grace(self):
        self.c.pi5 = True
        node = self.unbound_ds4(Modalias="bluetooth:v054Cp09ccd0230")
        self.tick(bt.DS4_DRIVER_GRACE - 1)
        self.assertFalse(self.io.pending)
        self.tick(1)
        self.assertEqual([x[:2] for x in self.io.pending], [(D, "Disconnect")])
        self.io.pending[-1][2]()
        (node / "driver").mkdir()  # a probe succeeded while the ACL was up
        self.tick(bt.HID_GRACE)
        self.assertEqual(len(self.io.pending), 1)
        self.assertFalse(self.c.profiles)

    def test_pi_ds4_stale_connect_auth_failure_cannot_mask_new_session(self):
        self.ds4_connect()
        late = self.io.pending[-1][3]
        self.c.link_changed(D, False)
        self.io.device["Connected"] = False
        self.tick(1)
        self.c.handle({"action":"bt-connect", "id":MAC})
        self.io.device["Connected"] = True
        self.c.link_changed(D, True)
        self.tick(.1)
        e = Mock()
        e.get_dbus_name.return_value = "org.bluez.Error.AuthenticationRejected"
        late(e)
        self.tick(1)
        self.assertNotIn(MAC, self.c.auth_failed)
        self.assert_ds4_settling()
        self.assertEqual([x[1] for x in self.io.pending], ["Connect", "Connect"])

    def test_pi_ds4_menu_disconnect_while_waiting_does_not_reopen(self):
        self.ds4_connect()
        self.assertFalse(self.c.handle({"action":"bt-connect", "id": MAC})["ok"])
        self.assertTrue(self.c.handle({"action":"bt-disconnect", "id": MAC})["ok"])
        self.io.device["Connected"] = False
        self.io.pending[-1][2]()
        self.io.pending[0][2]()
        self.tick(60)
        self.assertEqual([t[1] for t in self.io.pending], ["Connect", "Disconnect"])
        self.assertEqual(self.c.state()["devices"][0]["autoLink"], "paused")

    def test_pi_ds4_profile_late_input1_keeps_discovery_and_auth_reply(self):
        self.pi_link(UUIDs=[bt.PNP], ServicesResolved=False)
        self.tick(2)
        self.io.tree[D][bt.BLUEZ + ".Input1"] = {"ReconnectMode":"any"}
        self.tick(1)
        self.assertEqual([x[1] for x in self.io.pending], ["Connect"])
        self.reply_error("br-connection-key-missing")
        self.tick(30)
        row, = self.c.state()["devices"]
        self.assertEqual(row["inputReply"], "auth")
        self.assertFalse(row.get("canRelink"))
        self.assertEqual(len(self.io.pending), 1)

    def test_pi_ds4_transport_errors_get_one_repair_and_late_pnp_restore(self):
        self.blocked_channel()
        self.tick(bt.HID_GRACE)
        self.assertEqual(self.io.pending[-1][:2], (D, "Disconnect"))
        self.io.device.update(UUIDs=[bt.PNP], ServicesResolved=False)
        self.tick(2)
        self.io.pending[-1][2]()
        self.io.device["Connected"] = False
        self.c.link_changed(D, False)
        self.tick(.1)
        self.assertEqual([x[1] for x in self.io.pending],
                         ["ConnectProfile", "Connect", "Disconnect", "Connect"])
        self.io.pending[-1][2]()
        self.io.pending.clear()
        self.blocked_channel()
        self.tick(bt.HID_GRACE)
        self.tick(60)
        self.assertEqual([x[1] for x in self.io.pending], ["ConnectProfile", "Connect"])
        self.assertEqual(len(list(self.runtime.iterdir())), 1)

    def test_pi_ds4_auth_signal_cancels_pending_restore(self):
        self.blocked_channel()
        self.tick(bt.HID_GRACE)
        self.c.disconnected(D, bt.BLUEZ + ".Reason.Authentication")
        self.io.device["Connected"] = False
        self.c.link_changed(D, False)
        self.io.pending[-1][2]()
        self.tick(120)
        self.assertFalse(self.c.restore or self.c.ds4_restore)
        self.assertEqual(self.c.state()["devices"][0]["autoLink"], "auth")
        self.assertEqual(self.io.pending[-1][:2], (D, "Disconnect"))

    def test_pi_ds4_restore_manual_disconnect_usb_and_other_services_win(self):
        for event in ("usb", "other", "disconnect", "late-player", "different-path", "different-model"):
            with self.subTest(event=event):
                self.io = Radio()
                self.io.device.update(Trusted=True, Paired=True)
                self.c = bt.Controller(self.io)
                self.players.return_value = []
                self.blocked_channel()
                if event == "usb":
                    self.players.return_value = [dict(bus=3, id="a"*32, address=MAC)]
                elif event == "other":
                    self.io.device["UUIDs"].append("audio")
                elif event == "disconnect":
                    self.assertTrue(self.c.handle({"action":"bt-disconnect", "id":MAC})["ok"])
                elif event == "late-player":
                    self.players.side_effect = [[], [dict(bus=5,id="b"*32,address=MAC)]]
                elif event == "different-path":
                    self.io.tree[D+"_new"] = self.io.tree.pop(D)
                elif event == "different-model":
                    self.io.device.update(Modalias="usb:v054Cp05C4d0100")
                self.tick(bt.HID_GRACE)
                self.players.side_effect = None
                self.assertEqual(sum(j[1] == "Disconnect" for j in self.io.pending), int(event=="disconnect"))
                self.assertFalse(list(self.runtime.iterdir()))

    def test_pi_ds4_relink_still_connected_checks_hid_once_and_preserves_pairing(self):
        self.pi_link()
        for delay in (0, bt.HID_DELAYS[-1]):
            self.tick(delay)
            self.reply_error("private text")
        self.c.handle({"action":"bt-scan"})
        self.assertTrue(self.c.handle({"action":"bt-relink","id":MAC})["ok"])
        self.assertEqual(self.io.calls[-1][1], "StopDiscovery")
        self.assertEqual(self.io.pending[-1][:2], (D, "Disconnect"))
        self.io.pending[-1][2]()  # no Connected=false observed
        self.tick(bt.HID_GRACE)
        self.assertEqual(self.io.pending[-1][:2], (D, "ConnectProfile"))
        self.io.pending[-1][2]()
        self.players.return_value = [dict(bus=5, id="e"*32, address=MAC)]
        self.tick(1)
        self.assertEqual(self.c.state()["devices"][0]["playerId"], "e"*32)
        self.assertEqual(len(self.io.pending), 4)
        self.assertTrue(self.io.device["Bonded"])
        self.assertFalse(any(j[1]=="RemoveDevice" for j in self.io.calls))

    def test_pi_ds4_no_broad_reset_for_timeouts_rejection_or_unknown_device(self):
        for model, detail, code in (("usb:v054Cp09CCd0100","br-connection-refused","refused"),
                                    ("usb:v054Cp05c4d0100","br-connection-page-timeout","timeout"),
                                    ("usb:v054Cp09CCd0100","private message","error"),
                                    ("usb:v1234p09CCd0100","br-connection-bad-socket","error")):
            with self.subTest(model=model,detail=detail):
                self.c = bt.Controller(self.io)
                self.io.pending.clear()
                self.pi_link(model)
                self.reply_error(detail)
                self.tick(bt.HID_DELAYS[-1])
                self.reply_error(detail)
                self.tick(60)
                row, = self.c.state()["devices"]
                self.assertEqual(row["inputReply"], code)
                self.assertNotIn(detail, str(row))
                self.assertEqual([x[1] for x in self.io.pending], ["ConnectProfile"] * 2)


class BusLifecycle(unittest.TestCase):
    def test_bus_late_start_restart_and_signal_coalescing(self):
        worker = bt.Bluetooth()
        dbus, glib = Mock(), Mock()
        dbus.DBusException = type("DBusException", (Exception,), {})
        first, second = Mock(), Mock()
        dbus.SystemBus.side_effect = [dbus.DBusException(), first, second]
        glib.timeout_add.side_effect = [1, 2, 3, 4]
        radios = [Radio(), Radio()]
        for radio in radios:
            radio.owner = None
            radio.interface = Mock()
            radio.device.update(Trusted=True, Bonded=True, Paired=True, UUIDs=[bt.HID])

        def run_first():
            self.assertTrue(worker.online)
            changed, = [call.args[0] for call in first.add_signal_receiver.call_args_list
                        if call.args[1] == "PropertiesChanged"]
            changed(bt.DEVICE, {"RSSI": -41}, (), path=D)
            self.assertIn(MAC, worker.service.advertised)
            for _ in range(10):
                changed(bt.DEVICE, {"Connected": False}, (), path=D)
            self.assertEqual([x.args[0] for x in glib.timeout_add.call_args_list], [2000, 75])
            worker.service.paused.add(MAC)
            first.call_on_disconnection.call_args.args[0](first)

        def run_second():
            self.assertTrue(worker.online)
            self.assertIn(MAC, worker.service.paused)
            self.assertFalse(worker.service.advertised)
            self.assertFalse(worker.service.wake_hint(D, {"RSSI": -51}))
            self.assertFalse(radios[1].pending)
            second.call_on_disconnection.call_args.args[0](second)

        sessions = iter((run_first, run_second))
        glib.MainLoop.return_value.run.side_effect = lambda: next(sessions)()
        modules = {"dbus": dbus, "dbus.mainloop.glib": Mock(), "gi.repository": Mock(GLib=glib)}
        with patch.dict("sys.modules", modules), patch.object(bt, "BlueZ", side_effect=radios), \
                patch.object(bt, "register_agent"), patch.object(bt.player_slots, "snapshot", return_value=[]), \
                patch.object(bt.time, "sleep", side_effect=[None, None, StopIteration]) as sleep:
            with self.assertRaises(StopIteration):
                worker._run()
        self.assertEqual([x.args[0] for x in sleep.call_args_list], [2, 2, 2])
        self.assertEqual([x.args[0] for x in glib.source_remove.call_args_list], [1, 2, 3])
        self.assertEqual(glib.MainLoop.return_value.quit.call_count, 2)
        for bus in (first, second):
            bus.set_exit_on_disconnect.assert_called_once_with(False)
            bus.close.assert_called_once_with()
        self.assertFalse(worker.online or worker.loop or worker.service)


class Devices(unittest.TestCase):
    def test_bluez_only_profile_calls_take_the_classic_hid_uuid(self):
        blue = bt.BlueZ(None, None)
        ready, failed = Mock(), Mock()
        with patch.object(blue, "interface") as interface:
            for action, args in (("ConnectProfile", (bt.HID,)), ("DisconnectProfile", (bt.HID,)),
                                 ("Connect", ()), ("Pair", ()), ("Disconnect", ())):
                blue.invoke(D, action, ready, failed, timeout=10)
                interface.assert_called_with(D, bt.DEVICE)
                getattr(interface.return_value, action).assert_called_once_with(
                    *args, reply_handler=ready, error_handler=failed, timeout=10)

    def test_sysfs_cable_and_inputs(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            for i, hid in enumerate(["0003:0000054C:000009CC", "0005:0000054C:000009CC", "0003:0000054C:00000CE6"]):
                node = root / ("hidraw" + str(i)) / "device"
                node.mkdir(parents=True)
                (node / "uevent").write_text("HID_ID=" + hid + "\n")
            self.assertEqual(list(bt.cable_nodes(root)), [(root / "hidraw0", "09cc")])
            for i, t in enumerate(("MOUSE", "JOYSTICK", "KEYBOARD", "JOYSTICK")):
                node = root / ("event" + str(i))
                (node / "device/id").mkdir(parents=True)
                (node / "dev").write_text("13:" + str(i))
                (node / "device/id/bustype").write_text("0005" if i == 1 else "0003")
                (node / "device/name").write_text("ZOCKO Pro Controller 2\n" if i == 3 else "Gerät\n")
                (root / ("c13:" + str(i))).write_text("E:ID_INPUT_" + t + "=1\n")
            self.assertEqual([(x["kind"], x["bus"]) for x in bt.inputs(root, root)],
                             [("mouse", "usb"), ("pad", "bluetooth"), ("keyboard", "usb")])
            with patch.object(bt, "cable_nodes", return_value=[(root / "hidraw0", "09cc")]), \
                 patch.object(osmenu, "last_usb", -100):
                self.assertFalse(osmenu.dispatch({"action":"usb-announce", "path":"/tmp"})["ok"])
                self.assertTrue(osmenu.dispatch({"action":"usb-announce"})["ok"])
                self.assertEqual((root / "hidraw0/uevent").read_text(), "add\n")
                self.assertFalse(osmenu.dispatch({"action":"usb-announce"})["ok"])

    def test_no_pairing_commands_in_root_service(self):
        self.assertFalse(osmenu.dispatch({"action":"bt-usb"})["ok"])
        with patch.object(osmenu, "_system") as rpc, patch.object(osmenu, "bluetooth") as blue:
            blue.request.return_value = {"ok": True, "usbReady": True}
            self.assertFalse(osmenu.request({"action":"usb-announce"})["ok"])
            osmenu.request({"action":"bt-scan"})
            rpc.assert_not_called()
            osmenu.request({"action":"bt-usb"})
            rpc.assert_called_once_with({"action":"usb-announce"})


if __name__ == "__main__":
    unittest.main()
