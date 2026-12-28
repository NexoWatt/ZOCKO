"""NetworkManager regression tests without radio hardware or real credentials."""
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import zocko_os as api

LIVE = 'GENERAL.STATE:activated\nIP4.ADDRESS[1]:192.0.2.45/24\n'


class NetworkTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.enterContext(patch.object(api, "NETWORKS", self.root))
        self.nm = self.enterContext(patch.object(api, "nm", return_value=LIVE))
        self.connect = dict(action='connect', ssid='Zocko:Test', kind='wpa-psk', password='Wärme & \\Test')

    def test_scan(self):
        self.nm.side_effect = [
            'wifi:connected:wlan0\nethernet:disconnected:eth0\n', LIVE,
            '*:71:WPA2 WPA3:2437 MHz:Test\\:WLAN\n:89:WPA2 WPA3:5200 MHz:Test\\:WLAN\n'
            ':92:WPA3:2412 MHz:SAE\n:65:WPA2 802.1X:2412 MHz:Enterprise\n:77::2412 MHz:Free\n'
        ]
        data = api.status()
        self.assertEqual(data['ip'], '192.0.2.45')
        self.assertEqual(data['current'], 'Test:WLAN')
        self.assertEqual(data['networks'], [
            dict(ssid='SAE', strength=92, kind='sae'),
            dict(ssid='Test:WLAN', strength=89, kind='wpa-psk', dualBand=True, mixed=True)])

    def test_same_ssid_preserves_security_choices(self):
        rows = [':98:WPA3:5200 MHz:Home', ':81:WPA2 WPA3:2437 MHz:Home',
                ':44:WPA2 WPA3:5200 MHz:Home', ':60:WPA3:5500 MHz:Home']
        for order in (rows, rows[::-1]):
            with self.subTest(order=order):
                self.nm.side_effect = ['wifi:disconnected:wlan0', '\n'.join(order)]
                self.assertEqual(api.status()['networks'], [
                    dict(ssid='Home', strength=98, kind='sae'),
                    dict(ssid='Home', strength=81, kind='wpa-psk', mixed=True, dualBand=True)])

    def test_same_ssid_does_not_merge_bands_across_security_modes(self):
        self.nm.side_effect = ['wifi:disconnected:wlan0',
                               ':92:WPA2:2437 MHz:Home\n:87:WPA3:5200 MHz:Home']
        self.assertEqual(api.status()['networks'], [
            dict(ssid='Home', strength=92, kind='wpa-psk'),
            dict(ssid='Home', strength=87, kind='sae')])

    def test_scan_timeout_keeps_current_connection(self):
        for retry in ('*:90:WPA2:2437 MHz:Test', OSError()):
            self.nm.side_effect = ['wifi:connected:wlan0', LIVE,
                                   subprocess.TimeoutExpired(['nmcli'], 12), retry]
            result = api.status()
            self.assertTrue(result['ok'] and result['wifi'] and result['scanDelayed'])
            self.assertEqual(result['ip'], '192.0.2.45')
            self.assertEqual(self.nm.call_args.args[-1], 'no')
            self.assertEqual(len(result['networks']), int(isinstance(retry, str)))

    def test_automatic(self):
        result = api.dispatch(self.connect)
        self.assertEqual(result, {'ok': True, 'ip': '192.0.2.45'})
        calls = self.nm.call_args_list
        self.assertGreaterEqual(calls[1].kwargs['wait'], 75)
        self.assertEqual(calls[-1].args[-2:], ('connection.autoconnect', 'yes'))
        self.assertNotIn(self.connect['password'], repr(calls))
        profile, = self.root.iterdir()
        self.assertEqual(profile.stat().st_mode & 0o777, 0o600)
        text = profile.read_text()
        self.assertIn('powersave=2\n', text)
        self.assertNotIn('pmf=', text)
        self.assertNotIn('band=', text)
        self.assertIn('proto=rsn;', text)
        self.assertIn('psk=Wärme\\s&\\s\\\\Test\n', text)

    def test_explicit_retries(self):
        self.assertTrue(api.dispatch(dict(self.connect, kind='wpa2-only'))['ok'])
        profile, = self.root.iterdir()
        self.assertIn('pmf=1\n', profile.read_text())
        self.assertIn('key-mgmt=wpa-psk\n', profile.read_text())
        self.assertNotIn('band=', profile.read_text())
        profile.unlink()
        self.assertTrue(api.dispatch(dict(self.connect, band='bg', kind='sae', password='short'))['ok'])
        profile, = self.root.iterdir()
        self.assertIn('band=bg\n', profile.read_text())
        self.assertIn('key-mgmt=sae\n', profile.read_text())
        self.assertNotIn('pmf=', profile.read_text())

    def test_five_ghz_keeps_security(self):
        self.assertTrue(api.dispatch(dict(self.connect, band="a", kind="sae", password="short"))["ok"])
        profile, = self.root.iterdir()
        self.assertIn("band=a\n", profile.read_text())
        self.assertIn("powersave=2\n", profile.read_text())
        self.assertIn("key-mgmt=sae\n", profile.read_text())
        self.assertNotIn("pmf=", profile.read_text())
        self.assertFalse(api.dispatch(dict(self.connect, band="a", kind="wpa2-only"))["ok"])

    def test_invalid_and_hex(self):
        for changes in (dict(kind='wep'), dict(kind='wpa2-only',band='bg'),dict(band='bg\nssid=test'),
                        dict(password='Ä'*32),dict(password='g'*64),dict(password='test123\n'),
                        dict(password='test123'),dict(ssid='0'*33),dict(extra='x')):
            self.assertFalse(api.dispatch(dict(self.connect, **changes))['ok'])
        self.nm.assert_not_called()
        self.assertTrue(api.dispatch(dict(self.connect, password='aB'*32))['ok'])

    def test_safe_errors(self):
        existing = self.root/'older.nmconnection'
        existing.write_text('keep')
        for why, code in ((b'Secrets were required', '03'), (b'IP configuration could not be reserved', '04'),
                          (b'SSID not found', '02'),(b'unknown', '06')):
            failure = subprocess.CalledProcessError(4, ['nmcli'], stderr=why+b' private-value')
            self.nm.side_effect = ['', failure, '', '']
            data = api.dispatch(self.connect)
            self.assertFalse(data['ok'])
            self.assertIn('WLAN '+code, data['error'])
            self.assertNotIn('private-value', str(data))
            self.assertEqual(list(self.root.iterdir()), [existing])
            self.assertEqual(self.nm.call_args.args[1], 'delete')

    def test_no_false_success(self):
        for rows in ('GENERAL.STATE:activating\nIP4.ADDRESS[1]:192.0.2.3/24',
                     'GENERAL.STATE:activated\nIP6.ADDRESS[1]:fe80::a/64\nIP4.ADDRESS[1]:169.254.1.1/16'):
            self.nm.side_effect = ['', '', rows, '']
            self.assertFalse(api.dispatch(self.connect)['ok'])
            self.assertFalse(list(self.root.iterdir()))
        self.assertEqual(api.local_ip('IP6.ADDRESS[1]:2001:db8::1/64'), '2001:db8::1')

    def test_never_delete_a_working_connection(self):
        timeout = subprocess.TimeoutExpired(['nmcli'], 90)
        self.nm.side_effect = ['', timeout, LIVE, OSError()]
        data = api.dispatch(self.connect)
        self.assertTrue(data['ok'])
        self.assertIn('WLAN 09', data['warning'])
        self.assertNotIn('delete', repr(self.nm.call_args_list))
        profile, = self.root.iterdir()
        self.assertTrue(profile.is_file())


if __name__ == '__main__':
    unittest.main()
