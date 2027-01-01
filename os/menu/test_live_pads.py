"""Hotplug regression tests. No root privileges, devices, games or display."""
import contextlib
import os
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import Mock, patch

import emulator_pads as ep
import live_pads as live
import pro_recovery
import virtual_pad
import zocko_os


def output(i):
    return dict(name=f'ZOCKO Player {i}', slot=i, live=True, version=0x5a00+i, bus=3,
                vendor=0x045e, product=0x028e, path=f'/dev/input/event{i+4}', index=i-1,
                axes=tuple(virtual_pad.AXES), axis_ranges=virtual_pad.AXES, west=307,
                kind='gamepad', keys=virtual_pad.BUTTONS)


class Launch(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(Path, 'home', return_value=self.home))
        self.enterContext(patch.multiple(ep, RUNTIME=self.home, PROFILES=self.home/'profiles'))
        self.pads = [output(n) for n in range(1, 5)]
        self.release = Mock()

        def devices(stack, system):
            stack.callback(self.release)
            return self.pads
        self.connect = self.enterContext(patch.object(live, 'connect', side_effect=devices))
        self.paths = self.enterContext(patch.object(ep, '_udev_paths', return_value=[
            '/dev/input/event1', *(p['path'] for p in reversed(self.pads))]))
        self.enterContext(patch.object(ep, 'inventory', return_value=[]))
        self.argv = ['retroarch', '-L', 'mupen64plus_next_libretro.so', 'test.z64']

    def test_synthetic_devices_before_first_join_preserve_real_udev_order(self):
        with patch.object(os, 'access', return_value=True):
            cmd = ep.plan(self.argv, 'n64', 'retroarch')
        self.connect.assert_not_called()
        self.assertEqual(zocko_os.emulator_name(cmd), 'mupen64plus_next')
        with contextlib.ExitStack() as stack:
            result = cmd.prepare(stack)
            self.assertEqual(result[1], '--appendconfig')
            cfg = Path(result[2])
            ports = ep._settings(cfg.read_text())
            self.assertEqual([ports[f'input_player{i}_joypad_index'] for i in range(1, 5)],
                             ['4','3','2','1'])
            self.assertEqual(ports['input_max_users'], '4')
            # Identical commercial IDs must never select a foreign layout.
            self.assertEqual(len(list((cfg.parent/'udev').glob('zocko-*.cfg'))), 4)
            self.release.assert_not_called()
        self.release.assert_called_once()

    def test_arm_xbox_extra_config_survives_and_ports_are_not_duplicated(self):
        cmd = ['zocko-retro', '-L', 'xemu_libretro.so', 'disc.iso']
        with patch.object(os, 'access', return_value=True):
            planned = ep.plan(cmd, 'xbox', 'retroarch', extra='/tmp/options.cfg')
            self.assertIs(planned, ep.plan(planned, 'xbox', 'xemu'))
        with contextlib.ExitStack() as stack:
            prepared = planned.prepare(stack)
            self.assertTrue(prepared[2].endswith('pads.cfg|/tmp/options.cfg'))
            self.assertEqual(prepared.count('--appendconfig'), 1)
        self.release.assert_called_once()

    def test_manual_ports_special_devices_and_desktop_launch_are_preserved(self):
        for config in ({'input_max_users':'1'}, {'input_player2_joypad_index':'0'},
                       {'input_player1_reserved_device':'Original'},
                       {'input_autodetect_enable':'false'}, {'input_joypad_driver':'sdl2'}):
            with patch.object(ep, '_options', return_value=config), contextlib.ExitStack() as stack:
                ep.start_session(self.argv, 'n64','retroarch', stack)
        self.assertFalse(ep._supported(['flatpak','run','retroarch','-L'],'n64','retroarch'))
        self.assertFalse(ep._supported(['retroarch'],'','retroarch'))
        self.assertFalse(ep._supported(['PPSSPPQt','a.iso'],'psp','ppsspp'))
        self.connect.assert_not_called()

    def test_missing_port_releases_all_before_direct_fallback(self):
        self.paths.return_value.pop()
        with contextlib.ExitStack() as stack:
            with patch.object(ep, 'configure', return_value=self.argv) as old:
                self.assertEqual(ep.start_session(self.argv, 'n64','retroarch', stack), self.argv)
                old.assert_called_once()
            self.release.assert_called_once()

    def test_failed_launch_releases_outputs(self):
        with patch.object(os, 'access', return_value=True):
            cmd = ep.plan(['retroarch', '-L', 'nes_libretro.so', 'test.nes'], 'nes', 'retroarch')
        with patch.object(zocko_os, 'OS_ID', self.home/'missing'):
            with self.assertRaises(FileNotFoundError):
                zocko_os._launch_native(cmd, 'rom:abc')
        self.release.assert_called_once()

    def test_n64_hotplug_during_unpack_uses_final_device_order(self):
        import n64_session
        def unpack(args, *a, **kw):
            self.connect.assert_not_called()
            self.paths.return_value.insert(0, '/dev/input/event2')
            return ['retroarch', '--appendconfig', '/tmp/session.cfg', '-L', args[-2], 'unpacked.z64']
        marker = self.home/'os-id'
        marker.touch()
        cmd = ep.Launch(self.argv, 'n64', 'retroarch', None)
        with patch.object(zocko_os, 'OS_ID', marker), \
                patch.object(n64_session, 'command', side_effect=unpack), \
                patch.object(zocko_os.subprocess, 'Popen', side_effect=OSError) as launch:
            with self.assertRaises(OSError):
                zocko_os._launch_native(cmd)
        args = launch.call_args.args[0]
        self.assertEqual(args[-1], 'unpacked.z64')
        cfg, session = args[2].split('|')
        self.assertEqual(session, '/tmp/session.cfg')
        self.assertEqual(ep._settings(Path(cfg).read_text())['input_player1_joypad_index'], '5')
        self.release.assert_called_once()

    def test_lock_and_partial_failure(self):
        # Exercise the real connect cleanup, without going near /dev/uinput.
        first = Mock()
        with patch.object(live, 'Virtual', side_effect=[first, OSError()]):
            with self.assertRaises(OSError), contextlib.ExitStack() as stack:
                self.real(stack, 'n64')
        first.close.assert_called_once()
        self.assertFalse(live._LOCK.locked())
        with live._LOCK, contextlib.ExitStack() as stack:
            with self.assertRaises(OSError):
                self.real(stack, 'n64')

    real = staticmethod(live.connect)


class Reports(unittest.TestCase):
    def setUp(self):
        data = output(1)
        self.device = Mock()
        self.keys = 0
        self.x = 0
        self.enterContext(patch.object(ep,'_read',return_value=data))
        self.enterContext(patch.object(live, '_identity',return_value=42))
        # Non-blocking pipe for event records; no real key state or controller.
        r,self.w = os.pipe2(os.O_NONBLOCK)
        self.addCleanup(os.close,self.w)
        self.addCleanup(os.close,r)
        def ioctl(fd,code,buf):
            if code == 0x80604518:
                return self.keys.to_bytes(96,'little')
            return struct.pack('6i',self.x if code == 0x80184540 else 0,0,0,0,0,0)
        self.enterContext(patch.object(live.fcntl,'ioctl',side_effect=ioctl))
        with patch.object(os,'open',return_value=os.dup(r)):
            self.reader = live.Reader(data, ('pad',data['path'],42), 'n64', self.device)
        self.addCleanup(self.reader.close)
        self.device.reset_mock()

    def send(self,*records):
        os.write(self.w,b''.join(live.EVENT.pack(0,0,*record) for record in records))
        self.reader.read()

    def test_sync_reports_no_home_or_repeat_injection(self):
        self.send((1,316,1),(1,304,2),(0,0,0))
        self.device.send.assert_not_called()
        self.send((1,304,1),(3,0,20000))
        self.device.send.assert_not_called()
        self.send((0,0,0))
        pressed,axes=self.device.send.call_args.args[0]
        self.assertEqual((pressed,axes[0]),({304},20000))

    def test_overrun_neutralizes_then_resynchronizes_current_state(self):
        self.keys=1<<305
        self.x=-17000
        self.send((1,304,1),(0,3,0),(3,0,32000),(0,0,0))
        self.assertEqual(self.device.send.call_args_list[0].args[0],live.neutral())
        pressed,axes=self.device.send.call_args.args[0]
        self.assertEqual((pressed,axes[0]),({305},-17000))

    def test_reassignment_and_disconnect_neutralize_original_port_first(self):
        router=live.Router('n64',{1:Mock(),2:Mock()})
        router.selector=Mock()
        one,two=Mock(identity='a'),Mock(identity='b')
        router.readers={1:one,2:two}
        with patch.object(live,'Reader') as new:
            router.update({1:('a',{}),2:('b',{})})
            new.assert_not_called()
            router.update({1:('b',{})})
            one.close.assert_called_once()
            two.close.assert_called_once()
            new.assert_called_once_with({},'b','n64',router.outputs[1])

    def test_same_event_replug_neutralizes_then_resyncs_only_current_registration(self):
        router = live.Router('n64', {1: self.device})
        router.paths = set()
        router.selector = Mock()
        row = dict(output(1), id='pad', event_input='input10')
        with patch.object(live.player_slots, 'snapshot', return_value=[row]), \
                patch.object(live.player_slots, 'same_input', return_value=True) as matches, \
                patch.object(os, 'lstat'), patch.object(os, 'open', side_effect=lambda *a: os.dup(self.reader.fd)):
            self.addCleanup(lambda: router.update({}))
            self.keys = 1 << 304
            router.update(router.scan())
            self.assertEqual(self.device.send.call_args.args[0][0], {304})
            router.update(router.scan())
            self.assertEqual(self.device.send.call_count, 1)
            # Still the same physical controller and slot, but its proxy
            # got recreated twice while the scanner was running.
            row['event_input'] = 'input11'
            matches.return_value = False
            router.update(router.scan())
            self.assertFalse(router.readers)
            self.assertEqual(self.device.send.call_args.args[0], live.neutral())
            row['event_input'] = 'input12'
            self.keys = 1 << 305
            matches.return_value = True
            router.update(router.scan())
            self.assertEqual(self.device.send.call_args.args[0][0], {305})
            self.assertEqual(self.device.send.call_count, 3)

    def discovery_ticks(self, count, generation, failed=()):
        router = live.Router('n64', {1: self.device})
        ticks = []
        current = iter(range(count + 1))
        def wait(_):
            self.tick = next(current)
            if self.tick in failed:
                router.retry.set()
            return self.tick == count
        router.scan = Mock(return_value={})
        router.signal = lambda: ticks.append(self.tick)
        with patch.object(router.stop, 'wait', side_effect=wait), \
                patch.object(live.time, 'monotonic', side_effect=lambda: self.tick * .35), \
                patch.object(live.player_slots, 'generation', side_effect=generation):
            router.discover()
        return ticks

    def test_quiet_bus_avoids_repeated_full_scans_and_rechecks_periodically(self):
        self.assertEqual(self.discovery_ticks(30, lambda: 1), [0, 1, 10, 19, 28])

    def test_hotplug_slot_change_and_reader_error_refresh_at_next_tick(self):
        self.assertEqual(self.discovery_ticks(10, [1]*3 + [2]*3 + [3]*4, failed={9}),
                         [0, 1, 3, 4, 6, 7, 9])

    def test_unknown_generation_preserves_regular_discovery(self):
        self.assertEqual(self.discovery_ticks(4, PermissionError()), [0, 1, 2, 3])

    def test_initial_discovery_failure_keeps_live_ports_for_late_registration(self):
        router = live.Router('n64', {1: self.device})
        rows = {1: ('pad', output(1))}
        router.scan = Mock(side_effect=[PermissionError(), rows])
        router.signal = Mock()
        with patch.object(live.threading, 'Thread') as thread:
            router.start()
            self.assertEqual(thread.return_value.start.call_count, 2)
            self.assertFalse(router.readers)
        with patch.object(router.stop, 'wait', side_effect=[False, True]):
            router.discover()
        router.signal.assert_called_once_with()
        self.assertEqual(router.pending, rows)


class ProDriver(unittest.TestCase):
    def setUp(self):
        self.bus=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(pro_recovery, 'BUS', self.bus))
        self.probe=self.bus/'drivers_probe'
        self.probe.touch()
        self.node=self.bus/'devices'/'0005:057E:2009.00AF'
        self.node.mkdir(parents=True)
        (self.node/'uevent').write_text('HID_ID=0005:0000057E:00002009\nHID_UNIQ=02:00:00:00:00:09\n')
        self.seen={}

    def test_only_one_probe_for_stably_unbound_hid(self):
        pro_recovery.tick(self.seen, 1)
        pro_recovery.tick(self.seen, 10)
        self.assertEqual(self.probe.read_text(), '')
        pro_recovery.tick(self.seen, 11)
        self.assertEqual(self.probe.read_text(), self.node.name)
        self.probe.write_text('')
        pro_recovery.tick(self.seen, 100)
        self.assertEqual(self.probe.read_text(), '')

    def test_leave_active_hidraw_other_devices_and_bad_attributes_alone(self):
        for name in ('driver','input/input5','hidraw/hidraw7'):
            p = self.node/name
            p.mkdir(parents=True)
            self.assertFalse(pro_recovery.stalled(self.node))
            p.rmdir()
        self.assertFalse(pro_recovery.stalled(self.node.with_name('0003:057E:2009.00AF')))
        (self.node/'uevent').write_text('HID_ID=0005:057E\nHID_UNIQ=unknown')
        self.assertFalse(pro_recovery.stalled(self.node))


class WirelessDriver(unittest.TestCase):
    def setUp(self):
        self.bus = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(pro_recovery, 'BUS', self.bus))
        self.probe = self.bus / 'drivers_probe'
        self.probe.touch()
        self.devices = self.bus / 'devices'
        self.devices.mkdir()
        self.seen = {}

    def pad(self, product='09CC', peer='02:aB:00:00:00:0f'):
        node = self.devices / f'0005:054C:{product}.00AC'
        node.mkdir()
        (node / 'uevent').write_text(f'HID_ID=0005:0000054C:0000{product}\nHID_UNIQ={peer}\n')
        return node

    def test_only_verified_ds4_ids_once_per_attachment(self):
        for product in ('05C4', '09CC'):
            with self.subTest(product=product):
                node = self.pad(product)
                pro_recovery.tick(self.seen, 1)
                pro_recovery.tick(self.seen, 10)
                self.assertEqual(self.probe.read_text(), '')
                pro_recovery.tick(self.seen, 11)
                self.assertEqual(self.probe.read_text(), node.name)
                self.probe.write_text('')
                pro_recovery.tick(self.seen, 99)
                self.assertEqual(self.probe.read_text(), '')
                (node / 'uevent').unlink()
                node.rmdir()
                pro_recovery.tick(self.seen, 100)
                self.assertFalse(self.seen)

    def test_skip_wrong_id_or_ambiguous_address(self):
        node = self.pad()
        uevent = node / 'uevent'
        valid = uevent.read_text()
        for bad in (valid.replace('09CC', '05C4'), valid.replace('054C', '1234'),
                    valid + 'HID_UNIQ=12:13:14:15:16:17\n', valid + valid,
                    valid + 'DRIVER=playstation\n', valid.replace('02:aB:00:00:00:0f', '00:00:00:00:00:00'),
                    valid.replace('02:aB:00:00:00:0f', 'ff:ff:ff:ff:ff:ff')):
            uevent.write_text(bad)
            self.assertFalse(pro_recovery.stalled(node))
        uevent.write_text(valid)
        self.assertTrue(pro_recovery.stalled(node))
        for name in ('0003:054C:09CC.0001', '0005:054C:0CE6.0001', '0005:1234:09CC.0001'):
            other = self.devices / name
            other.mkdir()
            (other / 'uevent').write_text(valid)
            self.assertFalse(pro_recovery.stalled(other))
            self.assertFalse(pro_recovery.stalled(node))
            (other / 'uevent').write_text('HID_UNIQ=02-AB-00-00-00-0F\n')
            self.assertFalse(pro_recovery.stalled(node))
            (other / 'uevent').write_text('HID_UNIQ=02:AB:00:00:00:04\n')
            self.assertTrue(pro_recovery.stalled(node))

    def test_skip_partial_interfaces_and_recheck_after_grace(self):
        node = self.pad()
        for name in ('driver', 'hidraw', 'input', 'leds', 'power_supply'):
            pro_recovery.tick(self.seen, 1)
            (node / name).mkdir()
            pro_recovery.tick(self.seen, 11)
            self.assertFalse(self.seen)
            (node / name).rmdir()
        pro_recovery.tick(self.seen, 12)
        uevent = node / 'uevent'
        uevent.write_text(uevent.read_text().replace('00:0f', '00:0e'))
        pro_recovery.tick(self.seen, 22)
        self.assertEqual(self.probe.read_text(), '')
        with patch.object(pro_recovery, '_candidate', side_effect=[self.seen[node][0], None]):
            pro_recovery.tick(self.seen, 32)
        self.assertEqual(self.probe.read_text(), '')

if __name__ == '__main__':
    unittest.main()
