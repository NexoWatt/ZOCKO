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


class Devices(unittest.TestCase):
    def test_sysfs_cable_and_inputs(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            for i, hid in enumerate(["0003:0000054C:000009CC", "0005:0000054C:000009CC", "0003:0000054C:00000CE6"]):
                node = root / ("hidraw" + str(i)) / "device"
                node.mkdir(parents=True)
                (node / "uevent").write_text("HID_ID=" + hid + "\n")
            self.assertEqual(list(bt.cable_nodes(root)), [(root / "hidraw0", "09cc")])
            for i, t in enumerate(("MOUSE", "JOYSTICK", "KEYBOARD")):
                node = root / ("event" + str(i))
                (node / "device/id").mkdir(parents=True)
                (node / "dev").write_text("13:" + str(i))
                (node / "device/id/bustype").write_text("0005" if i == 1 else "0003")
                (node / "device/name").write_text("Gerät\n")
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
