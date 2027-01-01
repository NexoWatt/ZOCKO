"""Exercise the kiosk's real GLib + D-Bus service on a private session bus.
The remote radio and sysfs inputs are simulated. No system devices are touched.
"""
import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path
import tempfile
from unittest.mock import patch

import dbus
import dbus.service
from dbus.mainloop.glib import DBusGMainLoop
from gi.repository import GLib

sys.path.insert(0,str(Path(__file__).resolve().parent))
import zocko_bluetooth as bt
from test_player_slots import PlayerSlotsTests

mac = "11:22:33:44:55:66"
radio = "/org/bluez/hci0"
pad = radio + "/dev_" + mac.replace(":","_")
manager = "org.bluez.AgentManager1"
control = "org.zocko.Test"

class AdapterTree(dbus.service.Object):
    @dbus.service.method(bt.OBJECTS, in_signature="", out_signature="a{oa{sa{sv}}}")
    def GetManagedObjects(self):
        return {radio: {bt.ADAPTER: dict(Powered=True, PowerState="on")},
                pad: {bt.DEVICE: dict(Address=mac, AddressType="public", Paired=True, Bonded=True,
                       Trusted=True, Name="ACEGAMER Wireless Controller", Class=0x2508, Connected=dev.up,
                       UUIDs=dbus.Array([bt.HID,bt.PNP],signature="s")),
                      "org.bluez.Input1":dict(ReconnectMode="any")}}

class Manager(dbus.service.Object):
    @dbus.service.method(manager,in_signature="os",out_signature="")
    def RegisterAgent(self, path, mode): pass
    @dbus.service.method(manager,in_signature="o",out_signature="")
    def UnregisterAgent(self,path): pass
    @dbus.service.method(manager,in_signature="o",out_signature="")
    def RequestDefaultAgent(self,path): pass

class Controller(dbus.service.Object):
    up=False
    calls=[]
    @dbus.service.signal(bt.PROPS, signature="sa{sv}as")
    def PropertiesChanged(self,interface,changed,invalid): pass
    @dbus.service.signal(bt.DEVICE, signature="ss")
    def Disconnected(self,reason,description): pass
    @dbus.service.method(bt.DEVICE,in_signature="",out_signature="")
    def Connect(self):
        self.calls.append("Connect")
        self.up=True
        self.PropertiesChanged(bt.DEVICE,{"Connected":True},[])
    @dbus.service.method(bt.DEVICE,in_signature="s",out_signature="")
    def ConnectProfile(self,uuid):
        self.calls.append("ConnectProfile")
    @dbus.service.method(bt.DEVICE,in_signature="",out_signature="")
    def Pair(self):
        self.calls.append("Pair")
    @dbus.service.method(control,in_signature="",out_signature="as")
    def Calls(self): return self.calls
    @dbus.service.method(control,in_signature="",out_signature="")
    def Wake(self):
        self.PropertiesChanged(bt.DEVICE,{"RSSI": dbus.Int16(-44)},[])
    @dbus.service.method(control,in_signature="",out_signature="")
    def Drop(self):
        self.up=False
        self.Disconnected(bt.BLUEZ+".Reason.Local","test")
        self.PropertiesChanged(bt.DEVICE,{"Connected":False},[])

def wait(test,timeout=8):
    until=time.monotonic()+timeout
    while time.monotonic()<until:
        v=test()
        if v:return v
        time.sleep(.04)
    raise RuntimeError("timeout at "+str(test))

if __name__=="__main__" and sys.argv[1:]==["--radio"]:
    DBusGMainLoop(set_as_default=True)
    bus=dbus.SessionBus(private=True)
    owner=dbus.service.BusName(bt.BLUEZ,bus)
    tree=AdapterTree(bus,"/")
    manager_obj=Manager(bus,"/org/bluez")
    dev=Controller(bus,pad)
    print("ready",flush=True)
    GLib.MainLoop().run()
elif __name__=="__main__":
    assert os.environ.get('DBUS_SESSION_BUS_ADDRESS')
    assert not os.environ.get("DBUS_SYSTEM_BUS_ADDRESS")
    mock=subprocess.Popen([sys.executable,"-B",__file__,"--radio"],stdout=subprocess.PIPE)
    try:
        assert mock.stdout.readline().strip()==b"ready"
        test=PlayerSlotsTests()
        test.setUp()
        test.sys.mkdir()
        bt.RUNTIME=test.root
        bt.HID_DEVICES=test.root/'hid'
        bt.HID_DEVICES.mkdir()
        bt.player_slots.DEV=test.root/'dev'
        bt.player_slots.DEV.mkdir()
        # A real private D-Bus instance carries typed signals and method replies.
        dbus.SystemBus=dbus.SessionBus
        client=dbus.SessionBus(private=True)
        device=dbus.Interface(client.get_object(bt.BLUEZ,pad,introspect=False),control)
        worker=bt.Bluetooth()
        worker.start()
        wait(lambda:worker.online)
        def status():
            return worker.request(dict(action="bt-status"))["devices"][0]
        assert status()["autoLink"]=="ready"
        device.Wake()
        wait(lambda:device.Calls(),3)
        test.add(7,serial=mac,bus=5)
        (bt.player_slots.DEV/"event7").touch()
        first=wait(lambda:status().get("playerId"))
        wait(lambda:mac in worker.service.played)
        assert bt.player_slots.snapshot()[0]["slot"]==1
        print("D-Bus connected on wake, playable player 1",flush=True)
        device.Drop()
        shutil.rmtree(test.sys/"event7")
        (bt.player_slots.DEV/"event7").unlink()
        wait(lambda:status().get("autoLink")=="lost")
        wait(lambda:len(device.Calls())>=2,6)
        test.add(2,serial=mac,bus=5)
        (bt.player_slots.DEV/"event2").touch()
        assert wait(lambda:status().get("playerId"))==first
        time.sleep(3)
        assert device.Calls()==["Connect","Connect"],list(device.Calls())
        assert status()["playerId"]==first and bt.player_slots.snapshot()[0]["slot"]==1
        print("OK D-Bus restored same player with new event index. No new pairing.",flush=True)
    finally:
        mock.terminate()
        mock.wait()
