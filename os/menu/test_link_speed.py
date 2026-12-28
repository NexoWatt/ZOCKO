"""Simulated sysfs, kernel routes and local NetworkManager replies."""
from pathlib import Path
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import link_speed as api


class LinkTests(unittest.TestCase):
    def setUp(self):
        work = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(api, "NET", work / "net"))
        self.enterContext(patch.object(api, "PROC", work / "proc"))
        self.enterContext(patch.object(api, "_previous", {}))
        self.enterContext(patch.object(api.os, "getuid", return_value=1000))
        self.uid = self.enterContext(patch.object(api.os, "geteuid", return_value=1000))
        self.clock = self.enterContext(patch.object(api.time, "monotonic", return_value=20))
        self.run = self.enterContext(patch.object(api.subprocess, "run", side_effect=self.probe))
        self.nm = "ethernet:connected:eth0\nwifi:connected:wlan0\n"
        self.iw = ("Connected to aa:bb:cc:dd:ee:ff (on wlan0)\n\tSSID: private-name\n"
                   "\tfreq: 5180\n\tsignal: -59 [-59, -63] dBm\n"
                   "\trx bitrate: 866.7 MBit/s VHT-MCS 9\n\ttx bitrate: 433.3 MBit/s\n")
        self.signal = ":91:2412 MHz\n*:78:5180 MHz\n"

    def probe(self, argv, **kwargs):
        self.assertNotIn("shell", kwargs)
        self.assertEqual(kwargs["stdin"], subprocess.DEVNULL)
        self.assertEqual(kwargs["stderr"], subprocess.DEVNULL)
        self.assertLessEqual(kwargs["timeout"], .25)
        self.assertEqual(set(kwargs["env"]), {"LC_ALL", "PATH"})
        if argv == (*api.NM, "TYPE,STATE,DEVICE", "device", "status"):
            text = self.nm
        elif argv == (api.IW, "dev", "wlan0", "link"):
            if self.iw is None:
                raise FileNotFoundError("missing")
            text = self.iw
        elif argv == (*api.NM, "IN-USE,SIGNAL,FREQ", "device", "wifi", "list",
                      "ifname", "wlan0", "--rescan", "no"):
            text = self.signal
        elif argv == (*api.BUS, "/org/freedesktop/NetworkManager",
                     "org.freedesktop.NetworkManager.GetDeviceByIpIface", "string:wlan0"):
            text = 'object path "/org/freedesktop/NetworkManager/Devices/5"'
        elif argv == (*api.BUS, "/org/freedesktop/NetworkManager/Devices/5",
                     "org.freedesktop.DBus.Properties.Get",
                     "string:org.freedesktop.NetworkManager.Device.Wireless", "string:Bitrate"):
            text = "variant    uint32 72200"
        else:
            self.fail(f"unexpected command {argv}")
        return SimpleNamespace(stdout=text.encode())

    def adapter(self, name, wifi=False, real=True):
        folder = api.NET / name
        (folder / "statistics").mkdir(parents=True)
        if real:
            (folder / "device").mkdir()
        if wifi:
            (folder / "wireless").mkdir()
        for key, value in (("ifindex", "5"), ("type", "1"), ("carrier", "1"),
                           ("speed", "1000"), ("duplex", "full")):
            (folder / key).write_text(value)
        for key in api.COUNTERS:
            (folder / "statistics" / key).write_text("0")
        return folder

    def routes(self, lan=100, wifi=600, ipv6="wlan0"):
        api.PROC.mkdir(exist_ok=True)
        (api.PROC / "route").write_text(
            "Iface Destination Gateway Flags RefCnt Use Metric Mask\n"
            f"wlan0 00000000 0101A8C0 0003 0 0 {wifi} 00000000\n"
            f"eth0 00000000 0201A8C0 0003 0 0 {lan} 00000000\n"
            "eth0 00000000 0201A8C0 0201 0 0 1 00000000\n"
            "eth0 01010101 0201A8C0 0001 0 0 0 FFFFFFFF\n")
        (api.PROC / "ipv6_route").write_text(
            f"{'0'*32} 00 {'0'*32} 00 {'f'*32} 000000ff 0 0 00000003 {ipv6}\n"
            f"{'0'*32} 00 {'0'*32} 00 {'0'*32} 00000000 0 0 00200200 lo\n")

    def test_speeds_dual_default_and_privacy(self):
        self.adapter("eth0")
        self.adapter("wlan0", wifi=True)
        self.routes()
        result = api.status()
        lan, wifi = result["links"]
        self.assertEqual(lan["label"], "LAN")
        self.assertEqual(lan["speed"], "1000 Mbit/s")
        self.assertIn("Vollduplex", lan["detail"])
        self.assertTrue(lan["active"] and wifi["active"])
        self.assertIn("IPv4", lan["detail"])
        self.assertIn("IPv6", wifi["detail"])
        self.assertEqual(wifi["speed"], "RX 866,7 Mbit/s · TX 433,3 Mbit/s")
        for value in ("5 GHz", "5180 MHz", "-59 dBm", "78 %"):
            self.assertIn(value, wifi["detail"])
        for value in ("eth0", "wlan0", "aa:bb", "private-name", "0101A8C0", "2412", "ffff"):
            self.assertNotIn(value, str(result))
        self.assertIn("Internetgeschwindigkeit", result["note"])
        self.assertEqual(wifi["quality"], "Signal stark")
        self.assertEqual(lan["quality"], "")
        self.assertEqual(wifi["recent"], "")

    def test_delta_error_and_reset(self):
        stats = self.adapter("eth0") / "statistics"
        self.routes(ipv6="eth0")
        self.assertIn("gemessen", api.status()["links"][0]["traffic"])
        self.clock.return_value += .1
        api.status()  # A concurrent UI poll must not lose the sampling window.
        self.clock.return_value = 22
        for key, value in (("rx_bytes", "2500000"), ("tx_bytes", "125000"), ("tx_errors", "2"),
                           ("rx_dropped", "3")):
            (stats / key).write_text(value)
        result = api.status()
        self.assertEqual(result["links"][0]["traffic"], "↓ 10 Mbit/s · ↑ 0,5 Mbit/s · Fehler 2 · Verworfen 3")
        self.assertEqual(result["links"][0]["recent"], "Fehler +2 · Verworfen +3")
        self.assertIn("nehmen zu", result["note"])
        self.clock.return_value += 2
        (stats / "rx_bytes").write_text("1")
        self.assertIn("gemessen", api.status()["links"][0]["traffic"])
        self.clock.return_value += 35
        self.assertIn("gemessen", api.status()["links"][0]["traffic"])
        self.clock.return_value += 2
        self.assertIn("↓ 0 Mbit/s", api.status()["links"][0]["traffic"])

    def test_wireless_default_weak_signal_and_cache_fallback(self):
        self.adapter("eth0")
        self.adapter("wlan0", wifi=True)
        self.routes(lan=600, wifi=100)
        self.iw = "signal: -80 dBm\n\ttx bitrate: 36.0 MBit/s\n"
        result = api.status()
        wifi, lan = result["links"]
        self.assertTrue(wifi["active"])
        self.assertFalse(lan["active"])
        self.assertEqual(wifi["speed"], "TX 36 Mbit/s")
        self.assertIn("schwach", result["note"])
        self.iw = None
        self.signal = "*:70:2437 MHz\n"
        result = api.status()
        self.assertEqual(result["links"][0]["speed"], "72,2 Mbit/s")
        self.assertIn("2,4 GHz", result["links"][0]["detail"])
        self.assertIn("5-GHz", result["note"])

    def test_signal_levels_bands_and_stale_networkmanager_cache(self):
        self.adapter("wlan0", wifi=True)
        self.routes(lan=600, wifi=100)
        for freq, dbm, band, expected in (
                (2437, -70, "2,4 GHz", "schwach"), (5180, -69, "5 GHz", "mittel"),
                (5925, -61, "6 GHz", "mittel"), (6115, -60, "6 GHz", "stark")):
            with self.subTest(freq=freq, dbm=dbm):
                self.iw = f"freq: {freq}.0 MHz\nsignal: {dbm} dBm"
                self.signal = "*:15:2462 MHz\n"  # Cached before roaming.
                result = api.status()
                link, = result["links"]
                self.assertEqual(link["quality"], "Signal " + expected)
                self.assertIn(band, link["detail"])
                self.assertNotIn("15 %", link["detail"])
                self.assertIn("LAN", result["note"])
                self.assertEqual("schwach" in result["note"], expected == "schwach")
        self.iw = "freq: 5180\nsignal: -55 dBm"
        self.signal = "*:27:5180 MHz\n"
        link, = api.status()["links"]
        self.assertEqual(link["quality"], "Signal stark")
        self.assertNotIn("27 %", link["detail"])

    def test_only_cached_signal_and_missing_strength(self):
        self.adapter("wlan0", wifi=True)
        self.routes(lan=600, wifi=100)
        self.iw = None
        for strength, expected in ((49, "schwach"), (50, "mittel"), (74, "mittel"), (75, "stark")):
            self.signal = f"*:{strength}:6135 MHz\n"
            link, = api.status()["links"]
            self.assertIn("6 GHz", link["detail"])
            self.assertEqual(link["quality"], "Signal " + expected)
        self.signal = ":95:2462 MHz\n*:210:6135 MHz\n"
        result = api.status()
        self.assertEqual(result["links"][0]["quality"], "")
        self.assertNotIn("schwach", result["note"])

    def test_warnings_on_secondary_default_route_and_counter_reset(self):
        self.adapter("eth0")
        stats = self.adapter("wlan0", wifi=True) / "statistics"
        self.routes()  # IPv4 on LAN, IPv6 on WLAN.
        self.iw = "freq: 5180\nsignal: -78 dBm"
        self.signal = ""
        (stats / "rx_bytes").write_text("3000")
        (stats / "tx_errors").write_text("8")
        result = api.status()
        self.assertIn("schwach", result["note"])
        self.assertEqual(result["links"][1]["recent"], "")
        self.clock.return_value += 4
        (stats / "rx_errors").write_text("2")
        result = api.status()
        self.assertIn("WLAN-Fehler", result["note"])
        self.assertEqual(result["links"][1]["recent"], "Fehler +2")
        self.clock.return_value += 4
        (stats / "rx_bytes").write_text("20")
        (stats / "rx_errors").write_text("3")
        result = api.status()
        self.assertEqual(result["links"][1]["recent"], "")
        self.assertIn("schwach", result["note"])
        self.routes(ipv6="eth0")
        self.clock.return_value += 4
        (stats / "rx_errors").write_text("4")
        result = api.status()
        self.assertEqual(result["links"][1]["recent"], "Fehler +1")
        self.assertNotIn("WLAN", result["note"])

    def test_local_drops_are_not_stream_errors(self):
        stats = self.adapter("eth0") / "statistics"
        self.routes(ipv6="eth0")
        api.status()
        self.clock.return_value += 4
        (stats / "rx_dropped").write_text("2")
        (stats / "tx_dropped").write_text("5")
        (stats / "tx_errors").unlink()
        (stats / "rx_errors").write_text("3")
        result = api.status()
        self.assertEqual(result["links"][0]["recent"], "Verworfen +7")
        self.assertIn("lokal", result["note"])
        self.assertNotIn("Fehler", result["note"])
        self.clock.return_value += 4
        self.assertEqual(api.status()["links"][0]["recent"], "")

    def test_no_active_physical_interface_or_untrusted_name(self):
        self.nm += "wifi:connected:--debug\nwifi:connected:../../path\nwifi:disconnected:wlan1\n"
        self.adapter("--debug", wifi=True)
        self.adapter("wlan1", wifi=True)
        self.adapter("virtual", real=False)
        (self.adapter("eth0") / "carrier").write_text("0")
        self.assertEqual(api.status()["links"], [])
        self.run.assert_called_once()
        self.uid.return_value = 0
        self.assertFalse(api.status()["ok"])
        self.run.assert_called_once()

    def test_missing_probes_keep_known_physical_link(self):
        path = self.adapter("wlan0", wifi=True)
        (path / "statistics/rx_bytes").unlink()
        self.run.side_effect = subprocess.TimeoutExpired(["private"], .25)
        result = api.status()
        link, = result["links"]
        self.assertFalse(link["active"])
        self.assertEqual(link["speed"], "Funkrate unbekannt")
        self.assertIn("unbekannt", link["traffic"])
        self.assertNotIn("private", str(result))
        self.assertNotIn("1000", str(result))

    def test_read_budget_and_removed_adapter(self):
        path = self.adapter("wlan0", wifi=True)
        self.clock.side_effect = [20, 20.86, 20.87, 20.88, 20.89, 20.90]
        self.assertEqual(len(api.status()["links"]), 1)
        self.run.assert_not_called()
        self.clock.side_effect = None
        (path / "carrier").write_text("0")
        self.assertEqual(api.status()["links"], [])
        self.assertEqual(api._previous, {})


if __name__ == "__main__":
    unittest.main()
