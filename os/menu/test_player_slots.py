"""Player slots over synthetic sysfs nodes, without reading any input events."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))
import player_slots as ps


def bitmap(keys):
    bits = sum(1 << key for key in set(keys))
    return " ".join(f"{(bits >> (64 * word)) & ((1 << 64) - 1):x}"
                    for word in reversed(range((bits.bit_length() + 63) // 64)))


class PlayerSlotsTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.sys = self.root / "input"
        self.file = self.root / "zocko" / ps.FILE
        self.enterContext(mock.patch.dict(os.environ, XDG_CONFIG_HOME=tmp.name))
        self.enterContext(mock.patch.multiple(ps, SYS=self.sys, _readable=lambda p: True,
                                              _cache=(), _expires=0))

    def add(self, n, *, bus=3, vendor=0x054c, product=0x09cc, serial="", phys=None,
            name="Wireless Controller", keys=(304, 305, 307, 308, 315, 316), axes=(0, 1, 16, 17)):
        base = self.sys / f"event{n}" / "device"
        for key, value in {"id/vendor": f"{vendor:04x}", "id/product": f"{product:04x}",
                           "id/bustype": f"{bus:04x}", "name": name, "uniq": serial,
                           "phys": f"usb/port-{n}" if phys is None else phys,
                           "capabilities/key": bitmap(keys), "capabilities/abs": bitmap(axes)}.items():
            path = base / key
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(value + "\n")
        return base

    def test_live_discovery_hint_tracks_device_and_manual_slot_changes(self):
        devices = self.root / "dev"
        devices.mkdir()
        with mock.patch.object(ps, "DEV", devices):
            # Avoid relying on the test filesystem's timestamp resolution.
            os.utime(devices, (1, 1))
            empty = ps.generation()
            (devices / "event7").touch()
            plugged = ps.generation()
            self.assertNotEqual(empty, plugged)
            self.file.parent.mkdir()
            self.file.write_text("{}")
            first = ps.generation()
            self.assertNotEqual(first, plugged)
            self.assertEqual(ps.generation(), first)
            other = self.file.with_suffix(".tmp")
            other.write_text("{}")
            other.replace(self.file)
            self.assertNotEqual(first, ps.generation())

    def test_radio_hotplug_and_manual_assignment_invalidate_live_cache(self):
        devices = self.root / "dev"
        devices.mkdir()
        with mock.patch.object(ps,"DEV",devices),mock.patch.object(ps.time,"monotonic",return_value=100):
            self.add(7,bus=5,serial="01:02:03:04:05:06")
            one, = ps.snapshot()
            (self.sys / "event7").rename(self.root / "removed")
            os.utime(devices,(1,1))
            self.assertEqual(ps.snapshot(),[])
            self.add(3,bus=5,serial=one["address"])
            self.add(5,bus=5,serial="01:02:03:04:05:07")
            os.utime(devices,(2,2))
            restored, two = ps.snapshot()
            self.assertEqual((restored["id"],restored["slot"],restored["path"]),
                             (one["id"],1,str(devices/"event3")))
            # Another process saves a manual swap without a USB or Bluetooth event.
            with mock.patch.object(ps,"_cache",()),mock.patch.object(ps,"_cache_generation",None):
                ps.assign(two["id"],1)
            self.assertEqual(ps.snapshot()[0]["id"],two["id"])

    def test_radio_returns_on_another_event_mid_scan_without_an_empty_cached_seat(self):
        devices = self.root / "dev"
        devices.mkdir()
        address = "01:02:03:04:05:06"
        self.add(7, bus=5, serial=address)
        with mock.patch.object(ps, "DEV", devices), mock.patch.object(ps.time, "monotonic", return_value=100):
            one, = ps.snapshot()
            (self.sys / "event7").rename(self.root / "gone")
            os.utime(devices,(1,1))
            scan = ps._scan
            def reappear():
                rows = list(scan())
                if not rows:
                    self.add(2, bus=5, serial=address)
                    os.utime(devices,(2,2))
                return rows
            with mock.patch.object(ps,"_scan",side_effect=reappear) as probe:
                restored, = ps.snapshot(refresh=True)
                self.assertEqual((restored["id"],restored["slot"],restored["path"]),
                                 (one["id"],1,str(devices/"event2")))
                self.assertEqual(ps.snapshot(), [restored])
                self.assertEqual(probe.call_count, 2)

    def test_genuine_wii_and_virtual_joycon_without_auxiliary_nodes(self):
        self.add(1, vendor=0x057e, product=0x2006)
        self.add(2, vendor=0x057e, product=0x2007)
        self.add(3, vendor=0x057e, product=0x0330, bus=5, keys=ps.WII_KEYS,
                 name="Nintendo Wii Remote TR", axes=())
        self.add(4, vendor=0x057e, product=0x0330, bus=5, name="Nintendo Wii Remote Classic Controller")
        self.add(5, vendor=0x045e, product=0x028e, name="ZOCKO Joy-Con", phys="")
        self.add(6, keys=(30, 44, 304, 305))
        self.add(7, keys=(272, 273, 304, 305))
        self.add(8, keys=(), name="Motion Sensors")
        devices = ps.snapshot()
        self.assertEqual([(p["kind"], p["slot"]) for p in devices], [("wii", 1), ("gamepad", 2)])
        self.assertEqual(ps.master_path(), "/dev/input/event3")
        self.assertEqual(ps.by_path(), {"/dev/input/event3": 1, "/dev/input/event5": 2})

    def test_usb_bluetooth_switch_event_renumbering_and_no_raw_ids(self):
        self.add(2, serial="aa-bb-cc-dd-ee-ff")
        self.add(10, vendor=0x045e, product=0x028e)
        first = ps.snapshot()
        self.assertEqual(first[0]["path"], "/dev/input/event2")
        (self.sys / "event2").rename(self.sys / "gone")
        self.add(21, serial="AA:BB:CC:DD:EE:FF", bus=5)
        (self.sys / "event10").rename(self.sys / "event1")
        restored = ps.snapshot(refresh=True)
        # Identity survives the transport change. The remaining USB pad now
        # takes the first seat, even though its previous number was two.
        self.assertEqual([p["id"] for p in restored], [p["id"] for p in reversed(first)])
        self.assertEqual(ps.master_path(), "/dev/input/event1")
        data = self.file.read_text()
        for field in ("aa-bb", "aa:bb", "usb/port", "Wireless Controller", "/dev/input"):
            self.assertNotIn(field, data)
        self.assertEqual(self.file.stat().st_mode & 0o777, 0o600)

    def test_legacy_usb_gets_seat_but_home_only_stays_a_recovery_shortcut(self):
        self.add(1, keys=(304, 316))
        self.add(2, keys=(288, 289, 310, 311, 315))
        self.add(3, keys=(304, 305), axes=())
        self.assertTrue(ps.gamepad((1 << 304) | (1 << 316)))
        self.assertEqual(ps.by_path(), {"/dev/input/event2": 1})

    def test_partial_usb_handoff_never_hides_a_playable_wireless_controller(self):
        # A USB shortcut node may arrive before the full controls and outlive
        # them at unplug. Two identical pads have distinct Bluetooth addresses.
        self.add(4, bus=5, serial="01:02:03:04:05:11")
        self.add(5, bus=5, serial="01:02:03:04:05:12")
        first, second = ps.snapshot()

        def seats():
            return [(p["slot"], p["id"], Path(p["path"]).name) for p in ps.snapshot(refresh=True)]

        wireless = [(1, first["id"], "event4"), (2, second["id"], "event5")]
        self.add(7, bus=3, keys=(304, 316), axes=(), serial="01-02-03-04-05-12")
        self.assertEqual(seats(), wireless)
        self.add(8, bus=3, serial="01-02-03-04-05-12")
        self.assertEqual(seats(), [(1, second["id"], "event8"), (2, first["id"], "event4")])
        (self.sys / "event8").rename(self.sys / "gone")
        self.assertEqual(seats(), wireless)
        (self.sys / "event7").rename(self.sys / "removed")
        self.add(7, bus=3, keys=(304, 310, 311, 315), axes=())
        self.assertEqual(seats(), wireless)

    def test_two_button_with_directions_and_composite_touch_rejection(self):
        self.add(1, keys=(288,289), axes=(0,1))
        self.add(2, keys=(304,305), axes=(16,17))
        self.add(3, keys=(304,305,103,105,106,108), axes=())
        self.add(4, keys=(288,289,544,545,546,547), axes=())
        self.add(5, keys=(304,305,330), axes=(0,1))
        self.add(6, keys=(288,289), axes=(0,1,53,54))
        self.assertEqual(ps.by_path(), {f"/dev/input/event{n}":n for n in range(1,5)})

    def test_hid_parent_and_identical_serialless_controllers(self):
        dev = self.add(7, bus=5)
        (dev / "device").mkdir()
        (dev / "device/uevent").write_text("HID_UNIQ=01:02:03:04:05:06\n")
        before = ps.snapshot()[0]["id"]
        self.add(7, serial="010203040506", bus=3)
        self.add(8, phys="")
        self.add(9, phys="")
        pads = ps.snapshot(refresh=True)
        self.assertEqual(pads[0]["id"], before)
        self.assertEqual(len({p["id"] for p in pads}), 3)

    def test_wireless_controller_reappears_with_guide_motion_touch_and_game_nodes(self):
        def attach(event, joined, hid, **options):
            base = self.add(event, bus=5, serial="00:00:00:00:00:00", **options)
            node = hid / "input" / f"input{joined}"
            node.parent.mkdir(parents=True, exist_ok=True)
            base.rename(node)
            base.symlink_to(node)
            (node / "device").symlink_to(hid)
            (hid / "uevent").write_text("HID_UNIQ=01:02:03:04:05:AB\n")

        hid = self.root / "0005:054C:09CC.0004"
        attach(4, 20, hid, keys=(304, 316), axes=())
        attach(5, 21, hid, keys=(), axes=range(6))
        attach(6, 22, hid, keys=(272, 330), axes=(0, 1, 53, 54))
        self.assertEqual(ps.snapshot(), [])
        self.assertFalse(self.file.exists())
        self.assertTrue(ps.gamepad((1 << 304) | (1 << 316)))
        attach(9, 23, hid)
        game, = ps.snapshot(refresh=True)
        self.assertEqual(game["address"], "01:02:03:04:05:AB")
        self.assertEqual(ps.by_path(), {"/dev/input/event9": 1})
        self.assertFalse(any(key.startswith("_") for key in game))
        # A second playable collection of this HID must not consume P2.
        # Its lower event number should not hide the full controls either.
        attach(2, 25, hid, keys=(304, 305, 316), axes=())
        self.assertEqual(ps.snapshot(refresh=True), [game])
        # A separate HID with the same placeholder identity is not a sibling.
        attach(1, 24, self.root / "0005:054C:09CC.0005")
        one, two = ps.snapshot(refresh=True)
        self.assertEqual((one["path"], two["path"]), ("/dev/input/event9", "/dev/input/event1"))
        self.assertNotEqual(one["id"], two["id"])

    def test_wireless_guide_never_steals_the_other_pads_seat(self):
        # A clone may send a placeholder serial, or give Guide a different
        # HID parent from the controls. Both cases must work without pairing
        # two unrelated devices by name or by connection order.
        self.add(1, bus=5, keys=(304,316), axes=(), serial="00:00:00:00:00:00")
        self.add(2, bus=5, serial="01:02:03:04:05:12")
        first, = ps.snapshot()
        self.assertEqual(ps.master_path(), "/dev/input/event2")
        self.add(3, bus=5, keys=(288,289), axes=(16,17), serial="01:02:03:04:05:13")
        one, two = ps.snapshot(refresh=True)
        self.assertEqual((one["id"], two["slot"]), (first["id"], 2))
        ps.assign(two["id"], 1)
        self.assertEqual(ps.master_path(), "/dev/input/event3")
        (self.sys / "event3").rename(self.sys / "stale")
        self.assertEqual(ps.snapshot(refresh=True)[0]["id"], first["id"])
        self.assertEqual(ps.by_path(), {"/dev/input/event2": 1})
        (self.sys / "stale").rename(self.sys / "event9")
        self.assertEqual(ps.snapshot(refresh=True)[0]["id"], two["id"])
        self.assertEqual(ps.master_path(), "/dev/input/event9")

    def test_two_same_name_pro_pads_with_motion_nodes_and_reversed_reconnect(self):
        # Synthetic HID identities, not an assumed vendor or product ID.
        pair = dict(vendor=0x1234, product=0x5678, name='Pro Controller', bus=5)
        for n in (2, 4):
            serial = f'01:02:03:04:05:0{n}'
            self.add(n, **pair, serial=serial)
            self.add(n+1, **pair, serial=serial, keys=(), axes=(0, 1, 2, 3, 4, 5))
        one, two = ps.snapshot()
        self.assertNotEqual(one["id"],two["id"])
        ps.assign(two["id"],1)
        (self.sys / "event4").rename(self.sys / "gone")
        self.assertEqual(ps.snapshot(refresh=True)[0]["id"],one["id"])
        self.add(1, **dict(pair,bus=3),serial='01-02-03-04-05-04')
        restored=ps.snapshot(refresh=True)
        self.assertEqual([(p["id"],p["slot"]) for p in restored],[(two["id"],1),(one["id"],2)])
        self.assertNotIn("01:02:03",self.file.read_text())

    def test_late_usb_does_not_displace_wired_player_unless_manually_selected(self):
        self.add(1)
        self.add(2)
        original, backup = ps.snapshot()
        saved = self.file.read_bytes()
        (self.sys / "event1").rename(self.sys / "gone")
        self.assertEqual(ps.snapshot(refresh=True), [dict(backup, slot=1, master=True)])
        self.assertEqual(self.file.read_bytes(), saved)
        (self.sys / "gone").rename(self.sys / "event8")
        self.assertEqual([p["id"] for p in ps.snapshot(refresh=True)], [backup["id"], original["id"]])
        ps.assign(original["id"], 1)
        self.assertEqual(ps.snapshot(refresh=True)[0]["id"], original["id"])
        (self.sys / "event8").rename(self.sys / "gone")
        ps.assign(backup["id"], 1)
        (self.sys / "gone").rename(self.sys / "event9")
        restored = ps.snapshot(refresh=True)
        self.assertEqual([p["id"] for p in restored], [backup["id"], original["id"]])

    def test_cold_start_then_late_wireless_master_and_temporary_usb_twin(self):
        for event in (1, 2):
            self.add(event, bus=5, serial=f"01:02:03:04:05:0{event}")
        one, two = ps.snapshot()
        ps.assign(two["id"], 1)
        saved = self.file.read_bytes()
        self.sys.rename(self.root / "previous-boot")
        ps._cache, ps._expires = (), 0
        self.assertEqual(ps.snapshot(), [])
        self.add(7, bus=5, serial=one["address"])
        self.assertTrue(ps.snapshot(refresh=True)[0]["master"])
        self.add(8, bus=5, serial=two["address"])
        ps.snapshot(refresh=True)
        self.assertEqual(ps.by_path(), {"/dev/input/event8": 1, "/dev/input/event7": 2})
        self.add(4, bus=3, serial=one["address"])
        ps.snapshot(refresh=True)
        self.assertEqual(ps.by_path(), {"/dev/input/event4": 1, "/dev/input/event8": 2})
        (self.sys / "event4").rename(self.root / "cable")
        ps.snapshot(refresh=True)
        self.assertEqual(ps.by_path(), {"/dev/input/event8": 1, "/dev/input/event7": 2})
        self.assertEqual(self.file.read_bytes(), saved)

    def test_hotplug_usb_always_first_then_radio_by_registration_not_event_number(self):
        def attach(event, joined):
            device = self.add(event, bus=5, vendor=0x057e, product=0x2009,
                              serial=f"12:34:56:78:90:{joined:02x}", name="Pro Controller")
            real = self.root / f"input{joined}"
            device.rename(real)
            device.symlink_to(real)
        attach(7, 12)
        one, = ps.snapshot()
        attach(1, 21)
        ps.snapshot(refresh=True)
        self.assertEqual(ps.by_path(),
                         {"/dev/input/event7": 1, "/dev/input/event1": 2})
        self.add(9, vendor=0x045e, product=0x028e)
        usb, a, b = ps.snapshot(refresh=True)
        self.assertEqual((usb["slot"], a["slot"], b["slot"]), (1, 2, 3))
        self.assertEqual((one["id"], a["kind"]), (a["id"], "pro"))
        with self.assertRaises(ValueError):
            ps.assign(b["id"], 1)
        with self.assertRaises(ValueError):
            ps.assign(usb["id"], 3)
        self.assertEqual(ps.assign(b["id"], 2)[1]["id"], b["id"])
        self.assertTrue(ps.snapshot()[0]["manual"])
        (self.sys / "event9").rename(self.sys / "offline")
        self.assertEqual([(p["id"], p["slot"]) for p in ps.snapshot(refresh=True)],
                         [(b["id"], 1), (a["id"], 2)])
        (self.sys / "offline").rename(self.sys / "event9")
        self.assertEqual([p["id"] for p in ps.snapshot(refresh=True)],
                         [usb["id"], b["id"], a["id"]])
        self.assertEqual(ps.automatic()[1]["id"], a["id"])
        self.assertFalse(ps.snapshot()[0]["manual"])
        (self.sys / "event9").rename(self.sys / "offline")
        self.assertEqual(ps.snapshot(refresh=True)[0]["id"], a["id"])
        (self.sys / "event7").rename(self.sys / "gone")
        self.assertEqual(ps.snapshot(refresh=True)[0]["id"], b["id"])
        attach(0, 29)
        self.assertEqual([(p["id"] == b["id"], p["slot"]) for p in ps.snapshot(refresh=True)],
                         [(True, 1), (False, 2)])

    def test_legacy_history_does_not_reserve_radio_seats_or_duplicate_a_usb_twin(self):
        pair = dict(vendor=0x057e, product=0x2009, name="Pro Controller")
        self.add(21, **pair, serial="01:02:03:04:05:06", bus=5)
        self.add(22, **pair, serial="01:02:03:04:05:07", bus=5)
        a, b = ps.snapshot()
        data = {"order": ["f"*32,b["id"],a["id"]], "seats": ["f"*32,None,b["id"],a["id"]]}
        self.file.write_text(json.dumps(data))
        self.assertEqual([p["slot"] for p in ps.snapshot(refresh=True)], [1,2])
        self.add(23, **pair, serial="01-02-03-04-05-07")
        usb, radio = ps.snapshot(refresh=True)
        self.assertEqual((usb["id"],usb["bus"],radio["id"]), (b["id"],3,a["id"]))
        self.assertEqual(usb["address"],"01:02:03:04:05:07")
        self.assertNotIn("01:02",self.file.read_text())

    def test_pro_bridge_is_one_player_even_with_real_xbox_and_bad_firmware_address(self):
        sysfs = self.root / "sys"
        self.sys = sysfs / "class/input"
        with mock.patch.object(ps, "SYS", self.sys):
            def register(n, index, **options):
                base = self.add(n, **options)
                target = sysfs / "devices/virtual/input" / f"input{index}"
                target.parent.mkdir(parents=True, exist_ok=True)
                base.rename(target)
                base.symlink_to(target)
                return target
            pro = register(1, 9, vendor=0x057e, product=0x2009, name="Pro Controller",
                           serial="00:00:00:00:00:00", bus=5)
            (pro / "device").mkdir()
            (pro / "device/uevent").write_text("HID_UNIQ=01:02:03:04:AB:EF\n")
            original, = ps.snapshot()
            xbox = dict(vendor=0x045e, product=0x028e)
            register(2, 10, **xbox, name="ZOCKO Pro Controller 9", phys="zocko-pro/input9")
            register(3, 11, **xbox, name="Microsoft X-Box 360 pad")
            # A remaining proxy whose source was unplugged is not a new player.
            register(4, 12, **xbox, name="ZOCKO Pro Controller 8", phys="zocko-pro/input8")
            for slot in range(1,5):
                register(4+slot, 12+slot, **xbox, name=f"ZOCKO Player {slot}",
                         phys=f"zocko-player/input{slot}")
            first, radio = ps.snapshot(refresh=True)
            self.assertEqual(first["path"], "/dev/input/event3")
            self.assertEqual(radio["id"], original["id"])
            self.assertEqual(radio["address"], "01:02:03:04:AB:EF")
            self.assertTrue(radio["wireless"])
            self.assertEqual(radio["source"], "/dev/input/event1")
            self.assertEqual(radio["path"], "/dev/input/event2")
            self.assertEqual(radio["proxy"], "ZOCKO Pro Controller 9")
            self.assertNotIn("01:02", self.file.read_text())
            self.assertEqual((radio["joined"], radio["event_input"]), (9, "input10"))
            # During restart the previous virtual output can still be present.
            register(0, 30, **xbox, name="ZOCKO Pro Controller 9", phys="zocko-pro/input9")
            wired, restarted = ps.snapshot(refresh=True)
            self.assertEqual(wired, first)
            self.assertEqual(restarted, dict(radio, event_input="input30", path="/dev/input/event0"))
            self.assertTrue(ps.same_input(restarted))
            self.assertFalse(ps.same_input(dict(restarted, event_input="input10")))

    def test_browser_rank_after_keyboard_unplug_and_wireless_pad_replug(self):
        import zocko_os

        def attach(event, joined, js, address):
            source = self.add(event, serial=address, bus=5)
            node = self.root / f"input{joined}"
            source.rename(node)
            source.symlink_to(node)
            (node / f"js{js}").mkdir()

        def order():
            rows = zocko_os.player_request({"action": "players"})["players"]
            self.assertTrue(all(not {"path", "address", "joined"} & row.keys() for row in rows))
            return [(row["slot"], row["order"]) for row in rows]

        # A keyboard frees event1. The next identical pad is js1, not js0.
        attach(5, 12, 0, "01:02:03:04:05:11")
        attach(1, 21, 1, "01:02:03:04:05:12")
        master, other = ps.snapshot()
        self.assertEqual(order(), [(1, 0), (2, 1)])
        self.assertEqual(ps.master_path(), "/dev/input/event5")
        (self.sys / "event5").rename(self.root / "gone")
        self.assertEqual(order(), [(1, 0)])
        attach(7, 26, 0, "01:02:03:04:05:11")
        self.assertEqual(order(), [(1, 1), (2, 0)])
        self.assertEqual(ps.master_path(), other["path"])
        ps.assign(master["id"], 1)
        self.assertEqual(order(), [(1, 0), (2, 1)])
        self.assertEqual(ps.master_path(), "/dev/input/event7")

    def test_browser_rank_uses_proxy_and_ignores_stale_or_partial_joystick(self):
        def attach(event, joined, js, **fields):
            node = self.root / f"input{joined}"
            event_path = self.sys / f"event{event}" / "device"
            event_path.parent.mkdir(parents=True)
            event_path.symlink_to(node)
            node.mkdir()
            if js is not None:
                (node / f"js{js}").mkdir()
            return dict(path=f"/dev/input/event{event}", joined=joined, **fields)

        # Chromium sees the bridge's js2, not its physical source js0.
        attach(7, 10, 0)
        pro = attach(1, 18, 2, source="/dev/input/event7", proxy="ZOCKO Pro Controller 10")
        pro["joined"] = 10
        (self.root / "input18/name").write_text(pro["proxy"])
        wii = attach(2, 19, None)
        xbox = attach(5, 23, 1)
        paths = [p["path"] for p in (pro, wii, xbox)]
        self.assertEqual(ps.browser_order([pro, wii, xbox]), paths[::-1])
        self.assertEqual(ps.browser_order([pro, wii, dict(xbox, joined=24)]), paths)
        with mock.patch.object(ps, "_readable", return_value=False):
            self.assertEqual(ps.browser_order([pro, wii, xbox]), paths)
        (self.root / "input23/js1").rename(self.root / "input23/js2")
        self.assertEqual(ps.browser_order([pro, wii, xbox]), paths)

    def test_unplug_or_reuse_during_probe_cannot_create_a_wired_master(self):
        self.add(1, vendor=0x057e, product=0x2009, bus=5, name="Pro Controller")
        player, = ps.snapshot()
        read = ps._text
        for reuse in (False, True):
            with self.subTest(reuse=reuse):
                proxy = self.add(3, vendor=0x045e, product=0x028e,
                                 name="ZOCKO Pro Controller 2", phys="zocko-pro/input2")
                def disconnect(path):
                    value = read(path)
                    if path == proxy / "id/product":
                        proxy.rename(self.root / f"removed-{reuse}")
                        if reuse:
                            replacement = self.add(7, name="New pad", bus=5)
                            replacement.rename(self.root / "input77")
                            proxy.symlink_to(self.root / "input77")
                    return value
                with mock.patch.object(ps, "_text", side_effect=disconnect):
                    self.assertEqual(ps.snapshot(refresh=True), [player])
        first, second = ps.snapshot(refresh=True)
        self.assertEqual((first["id"], second["slot"], second["bus"]), (player["id"], 2, 5))

    def test_swap_standby_and_remove_all(self):
        for n in range(5):
            self.add(n)
        players = ps.snapshot()
        self.assertEqual([p["slot"] for p in players], [1, 2, 3, 4, 0])
        moved = ps.assign(players[2]["id"], 1)
        self.assertEqual(moved[2]["id"], players[0]["id"])
        moved = ps.assign(players[4]["id"], 4)
        self.assertEqual(moved[3]["id"], players[4]["id"])
        self.assertEqual(moved[4]["id"], players[3]["id"])
        self.assertEqual(sum(p["master"] for p in moved), 1)
        self.sys.rename(self.root / "removed")
        self.assertEqual(ps.snapshot(refresh=True), [])
        self.assertIsNone(ps.master_path())
        self.assertEqual(ps.by_path(), {})

    def test_move_master_to_vacant_seat_and_reboot(self):
        self.add(3)
        self.add(4)
        a, b = ps.snapshot()
        moved = ps.assign(a["id"], 4)
        self.assertEqual([(p["id"], p["slot"]) for p in moved], [(b["id"], 1), (a["id"], 4)])
        self.assertEqual(ps.snapshot(refresh=True), moved)

    def test_only_pad_remembers_vacant_seat_without_losing_menu_control(self):
        serial = "01:02:03:04:05:06"
        self.add(6, bus=5, serial=serial)
        a, = ps.snapshot()
        moved, = ps.assign(a["id"], 4)
        self.assertEqual((moved["slot"], moved["preferred"], moved["master"]), (1, 4, True))
        # A cold boot changes input numbers. The saved seat must survive
        # whether the other controller starts first or arrives later.
        self.sys.rename(self.root / "old-boot")
        ps._cache, ps._expires = (), 0
        self.add(8, bus=5, serial=serial)
        self.assertEqual(ps.snapshot()[0]["preferred"], 4)
        for bus in (5, 3):
            with self.subTest(bus=bus):
                self.add(9, bus=bus, serial="01:02:03:04:05:07")
                b, restored = ps.snapshot(refresh=True)
                self.assertEqual((b["slot"], b["master"]), (1, True))
                self.assertEqual((restored["id"], restored["slot"]), (a["id"], 4))
                (self.sys / "event9").rename(self.root / f"removed-{bus}")
                alone, = ps.snapshot(refresh=True)
                self.assertEqual((alone["slot"], alone["preferred"], alone["master"]), (1, 4, True))
                self.assertEqual(json.loads(self.file.read_text())["seats"], [None, None, None, a["id"]])
        (self.sys / "event8").rename(self.root / "unplugged")
        self.add(9, bus=5, serial="01:02:03:04:05:07")
        b, = ps.snapshot(refresh=True)
        self.assertTrue(b["master"])
        self.add(11, bus=5, serial=serial)
        self.assertEqual([(p["id"], p["slot"]) for p in ps.snapshot(refresh=True)],
                         [(b["id"], 1), (a["id"], 4)])
        self.assertEqual([(p["id"], p["slot"]) for p in ps.automatic()], [(b["id"], 1), (a["id"], 2)])

    def test_validate_only_connected_ids_and_strict_integer_slots(self):
        self.add(0)
        key = ps.snapshot()[0]["id"]
        for bad in (True, False, 0, 5, "1", 1.0, None, []):
            with self.assertRaises(ValueError):
                ps.assign(key, bad)
        for bad in ("0" * 32, "0" * 31, "../escape", [], None, key.upper()):
            with self.assertRaises(ValueError):
                ps.assign(bad, 1)
        self.sys.rename(self.root / "gone")
        with self.assertRaises(ValueError):
            ps.assign(key, 1)

    def test_corrupt_storage_recovers_and_links_are_never_followed(self):
        self.add(1)
        self.file.parent.mkdir()
        self.file.write_text('{"seats":[[1]],"order":false}')
        player = ps.snapshot()[0]
        self.assertEqual(json.loads(self.file.read_text())["seats"][0], player["id"])
        self.file.unlink()
        outside = self.root / "other"
        outside.write_text("unchanged")
        self.file.symlink_to(outside)
        with self.assertRaises(ValueError):
            ps.assign(player["id"], 2)
        self.assertEqual(outside.read_text(), "unchanged")
        self.file.unlink()
        self.file.parent.rmdir()
        self.file.parent.symlink_to(self.sys)
        self.assertTrue(ps.snapshot(refresh=True)[0]["master"])
        self.assertFalse((self.sys / ps.FILE).exists())

    def test_cache_returns_copies_and_idle_scans_do_not_rewrite(self):
        self.add(1)
        with mock.patch.object(ps, "_scan", wraps=ps._scan) as scan:
            snapshot = ps.snapshot()
            snapshot[0]["slot"] = 0
            self.assertEqual(ps.snapshot()[0]["slot"], 1)
            self.assertEqual(scan.call_count, 1)
            with mock.patch.object(ps, "_save") as save:
                ps.snapshot(refresh=True)
                save.assert_not_called()

    def test_busy_or_read_only_storage_preserves_last_master(self):
        self.add(1)
        self.add(2)
        a, b = ps.snapshot()
        ps.assign(b["id"], 1)
        with mock.patch.object(ps, "_directory", side_effect=BlockingIOError()):
            self.assertEqual(ps.snapshot(refresh=True)[0]["id"], b["id"])
        self.add(3)
        with mock.patch.object(ps, "_save", side_effect=OSError()):
            self.assertEqual(ps.snapshot(refresh=True)[0]["id"], b["id"])
            with self.assertRaises(ValueError):
                ps.assign(a["id"], 1)

    def test_bounded_history_does_not_rotate_active_or_standby_devices(self):
        pads = [dict(id=f"{i:032x}") for i in range(ps.HISTORY + 5)]
        with mock.patch.object(ps, "_scan", return_value=pads):
            before = ps.snapshot()
            self.assertEqual(len(json.loads(self.file.read_text())["order"]), ps.HISTORY)
            with mock.patch.object(ps, "_save") as save:
                self.assertEqual(ps.snapshot(refresh=True), before)
                save.assert_not_called()

    def test_concurrent_processes_do_not_lose_disjoint_swaps(self):
        for n in range(4):
            self.add(n)
        original = [p["id"] for p in ps.snapshot()]
        code = ("import sys, player_slots as p; p.SYS=p.Path(sys.argv[1]); "
                "p._readable=lambda path:True; p.assign(sys.argv[2], int(sys.argv[3]))")
        children = [subprocess.Popen([sys.executable, "-B", "-c", code, str(self.sys), original[i], str(i)],
                                     cwd=Path(__file__).parent) for i in (1, 3)]
        self.assertEqual([child.wait(timeout=10) for child in children], [0, 0])
        self.assertEqual([p["id"] for p in ps.snapshot(refresh=True)],
                         [original[1], original[0], original[3], original[2]])


if __name__ == "__main__":
    unittest.main()
