from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, Mock
import os
import sys
import json
import struct
import cloud_boost as cloud
from types import SimpleNamespace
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
                          ('ENABLED','enabled'),('DT','compatible'),('CPUINFO','cpuinfo')]:
            self.enterContext(patch.object(boost,key,d/file))
        self.enterContext(patch.multiple(cloud, ENABLED=d/'cloud', PROC=d/'proc', DRM=d/'drm',
                                          GROUP_RECORD=d/'group-restore', GPU_RECORD=d/'gpu-restore',
                                          USER=os.getuid()))
        self.enterContext(patch.multiple(cloud.cloud_gpu, DEVFREQ=d/'devfreq', RECORD=d/'v3d-poll'))
        self.enterContext(patch.object(cloud.cloud_memory, 'PROC', d/'proc'))
        boost.DT.write_bytes(b'raspberrypi,5-model-b\0brcm,bcm2712\0')
        boost.GOV.write_text('schedutil')
        (d/'scaling_available_governors').write_text('schedutil performance powersave')
        (d/'scaling_cur_freq').write_text('1800000')
        (d/'scaling_min_freq').write_text('1500000')
        (d/'scaling_max_freq').write_text('2400000')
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

    def dynamic(self, current="powersave", governors="schedutil ondemand performance powersave"):
        boost.GOV.write_text(current)
        for key, value in (("min_freq", "1500000"), ("max_freq", "2800000"),
                           ("available_governors", governors)):
            (self.path/("scaling_"+key)).write_text(value)
        return api.dispatch(dict(action="boost-dynamic", confirm="yes"))

    def test_adaptive_marker_corruption_never_enables_performance(self):
        for text in ("dyn", "unknown", "dynamic", "dynamic\nextra"):
            boost.ENABLED.write_text(text)
            self.assertFalse(boost.Controller().enabled)
        boost.ENABLED.unlink()
        boost.ENABLED.symlink_to(boost.GOV)
        self.assertFalse(boost.Controller().enabled)

    def test_adaptive_restores_on_home_and_safety_loss(self):
        reply = self.dynamic()
        self.assertTrue(reply['canDynamic'] and reply['dynamic'])
        self.assertEqual((reply["minMHz"],reply["maxMHz"]),(1500,2800))
        self.assertEqual(boost.read(boost.GOV), "powersave")
        api.dispatch(dict(action="boost-play"))
        self.service.tick()
        self.assertEqual(boost.read(boost.GOV), "schedutil")
        self.assertEqual(boost.read(boost.RESTORE), "powersave schedutil")
        for t, flags, expected in ((75,0,"powersave"),(68,0,"powersave"),(66,0,"schedutil"),
                                   (60,1,"powersave"),(60,None,"powersave"),(60,0,"schedutil")):
            self.temp.return_value=t
            self.power.return_value=flags
            self.service.tick()
            self.assertEqual(boost.read(boost.GOV),expected)
        api.dispatch(dict(action="boost-stop"))
        self.service.tick()
        self.assertFalse(self.service.active)
        self.assertEqual(boost.read(boost.GOV),"powersave")
        self.assertFalse(boost.RESTORE.exists())
        self.assertEqual(boost.cpu_range(), (1_500_000,2_800_000))

    def test_adaptive_ondemand_and_service_restart(self):
        self.dynamic("performance", "ondemand performance")
        self.assertTrue(boost.Controller().dynamic)
        api.dispatch(dict(action="boost-play"))
        self.service.tick()
        self.assertEqual(boost.read(boost.GOV),"ondemand")
        self.assertTrue(boost.Controller().restore())
        self.assertEqual(boost.read(boost.GOV),"performance")
        self.assertFalse(boost.RESTORE.exists())
        boost.RESTORE.write_text("ondemand")
        self.assertTrue(boost.Controller().restore())
        self.assertEqual(boost.read(boost.GOV),"ondemand")

    def test_adaptive_no_switch_if_already_active_external_choice_wins(self):
        self.dynamic("schedutil")
        with patch.object(boost, "set_policy") as change:
            api.dispatch(dict(action="boost-play"))
            self.service.tick()
            self.assertTrue(self.service.active)
            self.assertFalse(boost.RESTORE.exists())
            boost.GOV.write_text("powersave")
            for _ in range(3):
                api.dispatch(dict(action="boost-play"))
                self.service.tick()
            self.assertFalse(self.service.active)
            change.assert_not_called()
        self.assertEqual(boost.read(boost.GOV),"powersave")

    def test_adaptive_preserves_cloud_and_honours_expiry(self):
        self.dynamic()
        self.stream_fixture()
        self.cloud_play()
        self.assertEqual(boost.read(boost.GOV), "schedutil")
        self.assertTrue(self.service.cloud_enabled)
        self.assertTrue(self.service.dynamic)
        self.assertTrue(api.dispatch(dict(action="boost-on",confirm="yes"))["ok"])
        self.service.tick()
        self.assertEqual(boost.read(boost.GOV), "performance")
        self.assertFalse(boost.Controller().dynamic)
        api.dispatch(dict(action="boost-dynamic", confirm="yes"))
        self.service.tick()
        self.assertEqual(boost.read(boost.GOV), "schedutil")
        self.clock.return_value += boost.LEASE + 1
        self.service.tick()
        self.assertEqual(boost.read(boost.GOV), "powersave")
        self.assertTrue(self.service.cloud_enabled)
        self.assertFalse(api.dispatch(dict(action="boost-off",confirm="yes"))["dynamic"])
        self.assertFalse(boost.Controller().enabled)

    def test_adaptive_reject_fixed_unknown_and_unconfirmed(self):
        request = dict(action="boost-dynamic",confirm="yes")
        (self.path/"scaling_min_freq").unlink()
        self.assertFalse(api.dispatch(request)["ok"])
        self.assertFalse(self.dynamic("performance","performance powersave")["ok"])
        self.assertFalse(boost.ENABLED.exists())
        (self.path/"scaling_available_governors").write_text("performance schedutil")
        self.assertFalse(boost.Controller(fixed=True).handle(request)["ok"])
        for bad in (dict(action="boost-dynamic"), dict(request,path="unused"), dict(request,mhz="2800")):
            self.assertFalse(api.dispatch(bad)["ok"])
        for value in ("1500000","1200000","0","invalid"):
            (self.path/"scaling_max_freq").write_text(value)
            self.assertFalse(api.dispatch(request)["ok"])
        self.assertFalse(boost.ENABLED.exists())

    def test_adaptive_priority_only_suppresses_implicit_reboot(self):
        self.dynamic()
        handler=Mock(return_value={"ok":True,"enabled":True,"active":False})
        with patch.object(api,"updates",Mock()), patch.dict(sys.modules,oc_testboot=SimpleNamespace(handle=handler)):
            reply=api.dispatch({"action":"oc-status"})
            self.assertTrue(reply["dynamicGames"])
            self.assertTrue(reply["enabled"])
            handler.assert_called_once_with({"action":"oc-status"},api.updates)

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

    def test_performance_rejects_fixed_limits_and_unrestorable_governor(self):
        enable = dict(action='boost-on',confirm='yes')
        self.assertFalse(boost.Controller(fixed=True).handle(enable)['ok'])
        (self.path/'scaling_available_governors').write_text('performance powersave')
        self.assertFalse(api.dispatch(enable)['ok'])
        (self.path/'scaling_available_governors').write_text('schedutil performance')
        self.start_play()
        (self.path/'scaling_max_freq').write_text('1500000')
        self.service.tick()
        self.assertFalse(self.service.active)
        self.assertEqual(boost.read(boost.GOV),'schedutil')
        self.assertFalse(api.dispatch(enable)['ok'])

    def test_restore_failure_cannot_become_a_new_lease(self):
        self.start_play()
        with patch.object(boost,'set_policy',return_value=False):
            self.temp.return_value = boost.HOT
            self.service.tick()
            self.temp.return_value = boost.COOL
            self.service.tick()
            self.assertFalse(self.service.active)
            self.assertTrue(boost.RESTORE.exists())
        self.service.tick()
        self.assertTrue(self.service.active)
        api.dispatch(dict(action='boost-stop'))
        self.service.tick()
        self.assertEqual(boost.read(boost.GOV),'schedutil')

    def test_failed_gpu_cleanup_never_strands_cpu(self):
        self.start_play()
        api.dispatch(dict(action='boost-stop'))
        with patch.object(self.service.cloud, 'stop', side_effect=RuntimeError()):
            self.service.tick()
            self.assertTrue(self.service.recovery)
            self.assertEqual(boost.read(boost.GOV),'schedutil')
        self.service.tick()
        self.assertFalse(self.service.recovery)

    def test_sensor_exception_keeps_hysteresis_and_allows_disable(self):
        self.start_play()
        self.temp.side_effect = OSError()
        self.service.tick()
        self.temp.side_effect = None
        self.temp.return_value = 70
        self.service.tick()
        self.assertFalse(self.service.active)
        self.temp.return_value = 64
        self.service.tick()
        self.assertTrue(self.service.active)
        self.temp.side_effect = OSError()
        self.assertFalse(api.dispatch(dict(action='boost-off',confirm='yes'))['enabled'])
        self.assertEqual(boost.read(boost.GOV),'schedutil')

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
            pulse.assert_called_with(stop=True)
            lease.update(False, 103.25)
            self.assertEqual(pulse.call_count, 3)
            lease.update(True, 103.44, 250)
            lease.update(True, 103.55, 251)
            pulse.assert_called_with(251)
            self.assertEqual(pulse.call_count, 5)
            lease.update(False, 120)
            self.assertEqual(pulse.call_count, 6)

    def test_pulse(self):
        with patch.object(browser_bar.os.path,'isfile',return_value=True), patch.object(browser_bar.socket,'socket') as sock:
            channel=sock.return_value.__enter__.return_value
            browser_bar.game_pulse()
            channel.send.assert_called_once_with(b'{"action":"boost-play"}')
            browser_bar.game_pulse(709)
            data=json.loads(channel.send.call_args.args[0])
            self.assertEqual((data['pid'],data['action']),('709','boost-stream'))
            browser_bar.game_pulse(stop=True)
            channel.send.assert_called_with(b'{"action":"boost-stop"}')
            channel.connect.side_effect=BlockingIOError()
            browser_bar.game_pulse()
            self.assertEqual(channel.send.call_count,3)



    def stream_fixture(self):
        pid=701
        self.proc=proc=cloud.PROC/str(pid)
        proc.mkdir(parents=True)
        self.args=[cloud.BROWSER,'--user-data-dir=/home/zocko/.local/share/zocko-luna',
                   '--class=ZockoStream','--ozone-platform=x11','--','https://example.test/']
        (proc/'cmdline').write_bytes(('\0'.join(self.args)+'\0').encode())
        (proc/'exe').symlink_to(cloud.BROWSER)
        (proc/'cgroup').write_text('0::/\n')
        (proc/'autogroup').write_text('/autogroup-27 nice 0\n')
        (cloud.PROC/'sys/kernel').mkdir(parents=True)
        (cloud.PROC/'sys/kernel/sched_autogroup_enabled').write_text('1')
        self.enterContext(patch.object(cloud.os,'getsid',return_value=pid))
        self.enterContext(patch.object(cloud.os,'getpgid',return_value=pid))
        self.measure=self.enterContext(patch.object(cloud,'measured_clock',return_value=826))
        self.power_dir=gpu=cloud.DRM/'renderD128/device/power'
        gpu.mkdir(parents=True)
        (gpu.parent/'uevent').write_text('DRIVER=v3d\n')
        (gpu/'runtime_status').write_text('active')
        self.delay=gpu/'autosuspend_delay_ms'
        self.delay.write_text('50\n')
        self.control=gpu/'control'
        self.control.write_text('auto')
        # Real procfs shows the group number even after writing a bare nice value.
        write=Path.write_text
        def proc_write(path,text,*args,**kw):
            if path.name=='autogroup':
                text=path.read_text().split(' nice ')[0]+' nice '+text
            return write(path,text,*args,**kw)
        self.enterContext(patch.object(Path,'write_text',proc_write))
        self.packet={'action':'boost-stream','pid':str(pid),'at':str(boost.time.monotonic_ns())}

    def cloud_play(self):
        self.packet['at']=str(boost.time.monotonic_ns())
        self.assertTrue(api.dispatch({'action':'boost-cloud-on','confirm':'yes'})['cloud'])
        self.assertTrue(api.dispatch(self.packet)['ok'])
        self.service.tick()

    def test_exact_stream_messages_and_freshness(self):
        self.stream_fixture()
        for bad in [dict(self.packet,pid='0'),dict(self.packet,pid='../1'),dict(self.packet,pid='9999999'),
                    dict(self.packet,extra='on'),dict(self.packet,at='1'),dict(self.packet,at='9'*19),
                    {'action':'boost-stop','pid':'701'},{'action':'boost-cloud-on'},
                    {'action':'boost-cloud-off','confirm':'no'}]:
            self.assertFalse(api.dispatch(bad)['ok'],bad)
        self.assertFalse(api.request(self.packet)['ok'])
        self.assertFalse(api.request({'action':'boost-stop'})['ok'])
        self.assertFalse(self.service.enabled)
        self.start_play()
        api.dispatch(self.packet)
        self.service.tick()
        self.assertEqual(cloud.group(self.proc),('27',0))
        self.assertEqual(cloud.read(self.control),'auto')

    def test_home_and_faults_restore_scoped_changes(self):
        self.stream_fixture()
        for fault in ('home','time','temp','missing','power','cpu','disable','restart'):
            self.temp.return_value=60
            self.power.return_value=0
            self.cloud_play()
            status=api.dispatch({'action':'boost-status'})
            self.assertTrue(status['cloudActive'],fault)
            self.assertEqual(status['lastCloud'],{'priority':True,'gpu':True,'mhz':826})
            self.assertEqual(cloud.group(self.proc),('27',-3))
            self.assertEqual(cloud.read(self.control),'auto')
            self.assertEqual(cloud.read(self.delay),'100')
            self.service.event.clear()
            if fault=='home':
                api.dispatch({'action':'boost-stop'})
                self.assertTrue(self.service.event.is_set())
            elif fault=='power': self.power.return_value=1
            elif fault=='temp': self.temp.return_value=75
            elif fault=='missing': self.temp.return_value=None
            elif fault=='time': self.clock.return_value+=boost.LEASE+1
            elif fault=='disable': api.dispatch({'action':'boost-off','confirm':'yes'})
            elif fault=='cpu': api.dispatch({'action':'boost-play'})
            elif fault=='restart':
                self.service=boost.Controller()
                api.booster=self.service
                self.assertTrue(self.service.restore())
            self.service.tick()
            self.assertEqual(cloud.read(self.control),'auto',fault)
            self.assertEqual(cloud.read(self.delay),'50',fault)
            self.assertEqual(cloud.group(self.proc),('27',0),fault)
            self.assertFalse(cloud.GPU_RECORD.exists() or cloud.GROUP_RECORD.exists())
            self.assertEqual(boost.read(boost.GOV),'performance' if fault=='cpu' else 'schedutil')
            if fault=='temp':
                self.temp.return_value=70
                self.service.tick()
                self.assertFalse(self.service.active)
                self.assertEqual(cloud.read(self.control),'auto')
        self.assertTrue(self.service.cloud_enabled)

    def test_devfreq_and_memory_scoped_to_verified_stream(self):
        self.stream_fixture()
        with patch.object(cloud.cloud_gpu,'enable',return_value=16) as clock, \
                patch.object(cloud.cloud_gpu,'restore') as restore, \
                patch.object(self.service.cloud.memory,'sample',return_value=True) as memory:
            self.cloud_play()
            clock.assert_called_once_with(cloud.DRM/'renderD128')
            self.assertEqual(self.service.cloud.last['gpuPollMs'],16)
            self.assertTrue(self.service.cloud.last['memoryHint'])
            self.clock.return_value += 1
            self.service.tick()
            memory.assert_called_once()
            self.clock.return_value += 4
            self.service.tick()
            self.assertEqual(memory.call_count,2)
            restore.reset_mock()
            self.temp.return_value=75
            self.service.tick()
            restore.assert_called_once()
            self.assertFalse(self.service.active)
            self.assertIsNone(self.service.cloud.pid)
            self.assertEqual(memory.call_count,2)

    def test_not_our_process_or_not_our_session(self):
        self.stream_fixture()
        for args in [self.args[:-2]+['--type=gpu-process',*self.args[-2:]],
                     self.args[:-2]+['--class=ZockoStream',*self.args[-2:]],
                     [*self.args[:2],'--class=ZockoConsole',*self.args[3:]],
                     [self.args[0],self.args[1]+'-compat',*self.args[2:]],
                     [*self.args[:3],'--ozone-platform=wayland',*self.args[4:]]]:
            (self.proc/'cmdline').write_bytes(('\0'.join(args)+'\0').encode())
            self.cloud_play()
            self.assertIsNone(self.service.cloud.pid)
        (self.proc/'cmdline').write_bytes(('\0'.join(self.args)+'\0').encode())
        with patch.object(cloud.os,'getsid',return_value=700):
            self.cloud_play()
            self.assertIsNone(self.service.cloud.pid)
        with patch.object(cloud,'USER',-1):
            self.cloud_play()
            self.assertIsNone(self.service.cloud.pid)
        self.assertEqual(cloud.read(self.control),'auto')
        self.measure.assert_not_called()

    def test_autosuspend_preserves_other_settings_and_missing_interfaces(self):
        self.stream_fixture()
        for value in ('0','-1','250','','bad','100',None):
            if value is None:
                self.delay.unlink()
            else:
                self.delay.write_text(value)
            self.cloud_play()
            self.assertFalse(self.service.cloud.last['gpu'])
            self.assertTrue(self.service.cloud.last['priority'])
            self.service.restore()
            self.assertEqual(cloud.read(self.control),'auto')
            self.assertFalse(cloud.GPU_RECORD.exists())
            self.assertEqual(self.delay.read_text() if self.delay.exists() else None,value)
        self.delay.write_text('50')
        self.cloud_play()
        self.delay.write_text('30')
        self.service.restore()
        self.assertEqual(cloud.read(self.delay),'30')
        self.delay.write_text('50')
        self.cloud_play()
        self.delay.rename(self.power_dir/'old')
        self.delay.write_text('100')
        self.service.restore()
        self.assertEqual(cloud.read(self.delay),'100')
        self.assertFalse(cloud.GPU_RECORD.exists())

    def test_external_settings_and_reused_pid(self):
        self.stream_fixture()
        self.cloud_play()
        (self.proc/'autogroup').write_text('4')
        self.service.restore()
        self.assertEqual(cloud.group(self.proc),('27',4))
        (self.proc/'autogroup').write_text('0')
        self.control.write_text('on')
        self.cloud_play()
        self.assertFalse(cloud.GPU_RECORD.exists())
        self.proc.rename(cloud.PROC/'702')
        self.proc.mkdir()
        (self.proc/'autogroup').write_bytes(b'/autogroup-28 nice -3')
        self.service.restore()
        self.assertEqual(cloud.group(self.proc),('28',-3))
        self.assertEqual(cloud.group(cloud.PROC/'702'),('27',0))
        self.assertEqual(cloud.read(self.control),'on')

    def test_optional_features_fail_closed_and_retry_restore(self):
        self.stream_fixture()
        self.cloud_play()
        uevent=self.power_dir.parent/'uevent'
        uevent.write_text('DRIVER=vc4')
        api.dispatch({'action':'boost-stop'})
        self.service.tick()
        self.assertEqual(cloud.read(self.control),'auto')
        self.assertEqual(cloud.read(self.delay),'100')
        self.assertTrue(self.service.recovery)
        self.assertEqual(cloud.group(self.proc),('27',0))
        self.assertEqual(boost.read(boost.GOV),'schedutil')
        uevent.write_text('DRIVER=v3d')
        self.service.tick()
        self.assertFalse(self.service.recovery)
        self.assertEqual(cloud.read(self.control),'auto')
        (self.proc/'cgroup').write_text('0::/other')
        (self.power_dir/'runtime_status').write_text('unsupported')
        self.cloud_play()
        self.assertTrue(self.service.active)
        self.assertEqual(self.service.cloud.last,dict(priority=False,gpu=False,mhz=826))
        self.assertTrue(api.dispatch({'action':'boost-cloud-off','confirm':'yes'})['enabled'])
        self.assertFalse(self.service.cloud_enabled)
        self.assertFalse(cloud.ENABLED.exists())

    def test_firmware_read_only_clock_and_invalid_tags(self):
        with patch.dict(sys.modules,android_boot=SimpleNamespace(VCIO='/dev/null',IOCTL_PROPERTY=1)), \
                patch.object(cloud.fcntl,'ioctl') as ioctl:
            for tag,clock,hz,answer in [(0x30047,5,800000000,800),(0x30047,3,800000000,None),
                    (0x30047,5,0,None),(0x30002,5,500000000,None)]:
                ioctl.return_value=struct.pack('<8I',32,0x80000000,tag,8,0x80000008,clock,hz,0)
                self.assertEqual(cloud.measured_clock(),answer)
                self.assertEqual(struct.unpack('<8I',ioctl.call_args.args[2]),(32,0,0x30047,8,4,5,0,0))
            ioctl.side_effect=OSError()
            self.assertIsNone(cloud.measured_clock())

    def test_group_read_failure_keeps_record_even_on_cpu_only_renewal(self):
        self.stream_fixture()
        self.cloud_play()
        with patch.object(cloud, 'group',side_effect=PermissionError()):
            disabled=api.dispatch({'action':'boost-cloud-off','confirm':'yes'})
            self.assertIn('zurückgesetzt',disabled['message'])
            self.service.tick()
            self.assertTrue(self.service.active)
            self.assertTrue(self.service.recovery)
            self.assertTrue(cloud.GROUP_RECORD.exists())
            self.assertEqual(cloud.read(self.control),'auto')
        self.service.tick()
        self.assertFalse(self.service.recovery)
        self.assertFalse(cloud.GROUP_RECORD.exists())
        self.assertEqual(cloud.group(self.proc),('27',0))

    def test_early_browser_exit_and_pid_replacement(self):
        self.stream_fixture()
        self.cloud_play()
        self.proc.rename(cloud.PROC/'702')
        self.proc.mkdir()
        (self.proc/'autogroup').write_bytes(b'/autogroup-283 nice -3')
        self.service.tick()
        self.assertIsNone(self.service.cloud.pid)
        self.assertEqual(cloud.read(self.control),'auto')
        self.assertEqual(cloud.group(cloud.PROC/'702'),('27',0))
        self.assertEqual(cloud.group(self.proc),('283',-3))

    def test_pid_from_same_xprop_spy_resets_on_invalid_input_and_eof(self):
        with patch.object(browser_bar.subprocess,'Popen'),patch.object(os,'set_blocking'), \
                patch.object(os,'read',side_effect=[b'_NET_WM_PID = 7',b'01\n_NET_WM_STATE = _NET_WM_STATE_FULLSCREEN\n',
                                                 b'_NET_WM_PID = 999 bad\n',b'_NET_WM_PID = 658\n',b'']):
            watcher=browser_bar.StreamState(100)
            for pid in (0,701,0,658,0):
                watcher.changed()
                self.assertEqual(watcher.pid,pid)


class PcBoostTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        d = self.path = Path(folder.name)
        first = d/'cpufreq/policy0'
        self.enterContext(patch.multiple(boost, POLICY=first, GOV=first/'scaling_governor',
                                        CPUINFO=d/'cpuinfo', DT=d/'dt', RESTORE=d/'recover',
                                        ENABLED=d/'enabled'))
        self.enterContext(patch.object(cloud, 'ENABLED', d/'cloud'))
        self.enterContext(patch.object(boost.os, 'uname', return_value=SimpleNamespace(machine='x86_64')))
        self.clock = self.enterContext(patch.object(boost.time, 'monotonic', return_value=100))
        self.temp = self.enterContext(patch.object(boost, 'temperature', return_value=53))
        self.enterContext(patch.object(boost, 'flags', side_effect=AssertionError('Pi firmware access')))
        self.enterContext(patch.object(cloud.Cloud, 'stop', side_effect=AssertionError('Pi V3D access')))
        boost.CPUINFO.write_text("processor : 0\nvendor_id\t: GenuineIntel\n")
        self.first = self.policy('policy0', 'powersave')
        self.second = self.policy('policy2', 'schedutil')
        self.already = self.policy('policy3', 'performance')
        self.service = boost.Controller()
        self.enterContext(patch.object(api, 'booster', self.service))

    def policy(self, name, original):
        path = boost.POLICY.parent/name
        path.mkdir(parents=True)
        for key, value in (('min_freq', '800000'), ('max_freq', '2400000'), ('cur_freq', '1500000'),
                           ('available_governors', 'powersave schedutil performance'), ('governor', original)):
            (path/('scaling_'+key)).write_text(value)
        return path/'scaling_governor'

    def assert_profiles(self, first='powersave', second='schedutil'):
        self.assertEqual([boost.read(f) for f in (self.first, self.second, self.already)],
                         [first, second, 'performance'])

    def play(self):
        self.assertTrue(api.dispatch(dict(action='boost-on',confirm='yes'))['ok'])
        self.assertTrue(api.dispatch(dict(action='boost-play'))['ok'])
        self.service.tick()

    def test_confirmed_pc_policies_and_lease(self):
        status = api.dispatch(dict(action='boost-status'))
        self.assertTrue(status['pc'] and status['available'])
        self.assertFalse(status['dynamic'] or status['canDynamic'] or status['cloud'] or status['enabled'])
        self.assertEqual((status['minMHz'], status['maxMHz'], status['mhz']), (800,2400,1500))
        for action in ('boost-dynamic', 'boost-cloud-on', 'boost-cloud-off'):
            self.assertFalse(api.dispatch(dict(action=action,confirm='yes'))['ok'])
        self.assertFalse(api.dispatch(dict(action='boost-on'))['ok'])
        api.dispatch(dict(action='boost-play'))
        self.service.tick()
        self.assert_profiles()
        self.play()
        self.assertTrue(self.service.active)
        self.assert_profiles('performance','performance')
        self.assertEqual(boost.ENABLED.read_bytes(), b'pc\n')
        self.assertFalse(boost.game_mode())
        self.assertEqual(len(list(self.path.glob('recover-*'))), 2)
        with patch.object(boost, 'set_policy') as change:
            self.service.tick()
            change.assert_not_called()
        self.clock.return_value += boost.LEASE + 1
        self.service.tick()
        self.assert_profiles()
        self.assertFalse(list(self.path.glob('recover-*')))
        self.assertEqual(boost.cpu_range(), (800000,2400000))

    def test_amd_recovery_after_service_restart_and_missing_policy(self):
        boost.CPUINFO.write_text("vendor_id : AuthenticAMD")
        self.play()
        self.second.rename(self.path/'missing')
        rebooted = boost.Controller()
        self.assertTrue(rebooted.pc and rebooted.enabled)
        self.assertFalse(rebooted.restore())
        self.assertEqual(boost.read(self.first), 'powersave')
        self.assertEqual(len(list(self.path.glob('recover-*'))), 1)
        (self.path/'missing').rename(self.second)
        rebooted.tick()
        self.assert_profiles()
        self.assertFalse(list(self.path.glob('recover-*')))

    def test_unavailable_policy_or_missing_sensor_blocks_all_changes(self):
        original = (self.second.parent/'scaling_available_governors')
        for file, value in ((original, 'schedutil'), (original,'performance powersave'),
                            (self.second, 'userspace'), (self.second.parent/'scaling_min_freq','2400000'),
                            (self.second.parent/'scaling_max_freq', 'broken')):
            with self.subTest(file=file, value=value):
                before = file.read_text()
                file.write_text(value)
                self.assertFalse(api.dispatch(dict(action='boost-on',confirm='yes'))['ok'])
                file.write_text(before)
        for invalid in (None, float('nan'), 0, 'bad', False):
            self.temp.return_value = invalid
            self.assertFalse(api.dispatch(dict(action='boost-on',confirm='yes'))['ok'])
        self.assertFalse(boost.ENABLED.exists())
        self.assert_profiles()

    def test_partial_activation_failure_restores_earlier_changes(self):
        change = boost.set_policy
        def fail_second(value, policy):
            if policy == self.second.parent:
                return False
            return change(value, policy)
        with patch.object(boost, 'set_policy', side_effect=fail_second):
            self.play()
        self.assert_profiles()
        self.assertFalse(self.service.active or list(self.path.glob('recover-*')))

    def test_temperature_and_external_policy_override(self):
        self.play()
        for temp, active in ((75,False), (70,False), (67,True), (None,False), (60,True)):
            self.temp.return_value = temp
            self.service.tick()
            self.assertEqual(self.service.active, active)
            if not active:
                self.assert_profiles()
        self.second.write_text('powersave')
        for _ in range(2):
            self.service.tick()
            self.assertFalse(self.service.active)
            self.assert_profiles(second='powersave')
        api.dispatch(dict(action='boost-stop'))
        self.service.tick()
        self.play()
        self.assertTrue(self.service.active)
        api.dispatch(dict(action='boost-off',confirm='yes'))
        self.assert_profiles(second='powersave')
        self.assertFalse(boost.ENABLED.exists())

    def test_platform_markers_and_vendor_detection(self):
        for marker in (b'', b'dynamic\n', b'pc', b'pc\nmore'):
            boost.ENABLED.write_bytes(marker)
            self.assertFalse(boost.Controller().enabled)
        boost.ENABLED.write_bytes(b'pc\n')
        boost.CPUINFO.write_text("vendor_id : Unknown")
        other = boost.Controller()
        self.assertFalse(other.pc or other.enabled)
        self.assertFalse(other.handle(dict(action='boost-on',confirm='yes'))['ok'])


if __name__ == '__main__':
    unittest.main()
