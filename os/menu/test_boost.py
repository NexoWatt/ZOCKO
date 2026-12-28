from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, Mock
import sys
import boost
import zocko_os as api

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'bin'))
import browser_bar


class BoostTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        d = self.path = Path(folder.name)
        for key, file in [('POLICY','.'),('GOV','scaling_governor'),('RESTORE','recover'),
                          ('ENABLED','enabled'),('DT','compatible')]:
            self.enterContext(patch.object(boost,key,d/file))
        boost.DT.write_bytes(b'raspberrypi,5-model-b\0brcm,bcm2712\0')
        boost.GOV.write_text('schedutil')
        (d/'scaling_available_governors').write_text('schedutil performance powersave')
        (d/'scaling_cur_freq').write_text('1800000')
        self.clock=self.enterContext(patch.object(boost.time,'monotonic',return_value=100))
        self.temp=self.enterContext(patch.object(boost,'temperature',return_value=59))
        self.power=self.enterContext(patch.object(boost,'flags',return_value=0))
        self.service=boost.Controller()
        self.enterContext(patch.object(api,'booster',self.service))

    def start_play(self):
        self.assertTrue(api.dispatch(dict(action='boost-on',confirm='yes'))['enabled'])
        self.assertFalse(self.service.active)
        self.assertTrue(api.dispatch(dict(action='boost-play'))['ok'])
        self.service.tick()
        self.assertTrue(self.service.active)
        self.assertEqual(boost.read(boost.GOV),'performance')

    def test_explicit_and_bounded(self):
        for req in [dict(action='boost-on'),dict(action='boost-on',confirm='no'),
                    dict(action='boost-on',confirm='yes',path='/etc'),
                    dict(action='boost-play',governor='performance')]:
            self.assertFalse(api.dispatch(req)['ok'])
        api.dispatch(dict(action='boost-play'))
        self.service.tick()
        self.assertEqual(boost.read(boost.GOV),'schedutil')
        self.start_play()
        self.assertEqual(api.dispatch(dict(action='boost-status'))['mhz'],1800)
        self.clock.return_value += 6
        api.dispatch(dict(action='boost-play'))
        self.clock.return_value += 5
        self.service.tick()
        self.assertTrue(self.service.active)
        self.clock.return_value += 5
        self.service.tick()
        self.assertEqual(boost.read(boost.GOV),'schedutil')
        self.assertFalse(boost.RESTORE.exists())
        self.assertFalse(self.service.active)

    def test_disabled_on_non_pi(self):
        boost.DT.write_text('raspberrypi,4-model-b')
        self.assertFalse(api.dispatch(dict(action='boost-on',confirm='yes'))['ok'])
        self.assertFalse(boost.ENABLED.exists())

    def test_hysteresis(self):
        self.start_play()
        for value,active in [(75,False),(70,False),(67,True),(None,False),(60,True)]:
            self.temp.return_value=value
            self.service.tick()
            self.assertEqual(self.service.active,active)
            self.assertEqual(boost.read(boost.GOV),'performance' if active else 'schedutil')

    def test_voltage_throttle_and_failed_probe(self):
        self.start_play()
        for value in (1,2,4,8,None):
            self.power.return_value=value
            self.service.tick()
            self.assertEqual(boost.read(boost.GOV),'schedutil')
            self.power.return_value=0
            self.service.tick()
            self.assertTrue(self.service.active)
        self.temp.side_effect=OSError()
        self.service.tick()
        self.assertEqual(boost.read(boost.GOV),'schedutil')

    def test_daemon_restart(self):
        self.start_play()
        service=boost.Controller()
        self.assertTrue(service.enabled)
        self.assertTrue(service.restore())
        self.assertEqual(boost.read(boost.GOV),'schedutil')

    def test_disable_and_external_setting(self):
        self.start_play()
        boost.GOV.write_text('powersave')
        state=api.dispatch(dict(action='boost-off',confirm='yes'))
        self.assertFalse(state['enabled'])
        self.assertEqual(boost.read(boost.GOV),'powersave')
        self.assertFalse(boost.ENABLED.exists())

    def test_unavailable_and_readonly(self):
        (self.path/'scaling_available_governors').write_text('schedutil')
        self.assertFalse(api.dispatch(dict(action='boost-on',confirm='yes'))['ok'])
        (self.path/'scaling_available_governors').write_text('schedutil performance')
        with patch.object(boost,'set_policy',return_value=False):
            api.dispatch(dict(action='boost-on',confirm='yes'))
            api.dispatch(dict(action='boost-play'))
            self.service.tick()
        self.assertFalse(self.service.active)
        self.assertFalse(boost.RESTORE.exists())

    def test_already_in_performance(self):
        boost.GOV.write_text('performance')
        self.start_play()
        api.dispatch(dict(action='boost-off',confirm='yes'))
        self.assertEqual(boost.read(boost.GOV),'performance')

    def test_game_classes(self):
        with patch.object(browser_bar.subprocess,'run') as run:
            for name,expected in [('RetroArch','Game'),('steam_app_123','Game'),('ZockoStream','ZockoStream'),
                                  ('ZockoBrowser','ZockoBrowser'),('steam_app_123;cmd',None),('ZockoConsole',None)]:
                run.return_value=Mock(returncode=0,stdout=f'WM_CLASS = "app", "{name}"'.encode())
                self.assertEqual(browser_bar.external_window(45),expected)

    def test_focus_does_not_wait_for_diagnostic_pulse(self):
        lease = browser_bar.GameLease()
        with patch.object(browser_bar, 'game_pulse') as pulse:
            lease.update(False, 100)
            pulse.assert_not_called()
            lease.update(True, 100.03)
            lease.update(True, 100.06)
            lease.update(True, 103.02)
            pulse.assert_called_once()
            lease.update(True, 103.04)
            self.assertEqual(pulse.call_count, 2)
            lease.update(False, 103.24)
            lease.update(True, 103.44)
            self.assertEqual(pulse.call_count, 3)
            lease.update(False, 120)
            self.assertEqual(pulse.call_count, 3)

    def test_pulse(self):
        with patch.object(browser_bar.os.path,'isfile',return_value=True), patch.object(browser_bar.socket,'socket') as sock:
            channel=sock.return_value.__enter__.return_value
            browser_bar.game_pulse()
            channel.send.assert_called_once_with(b'{"action":"boost-play"}')
            channel.connect.side_effect=BlockingIOError()
            browser_bar.game_pulse()
            self.assertEqual(channel.send.call_count,1)


if __name__ == '__main__':
    unittest.main()
