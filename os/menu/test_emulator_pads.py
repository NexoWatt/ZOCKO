"""Simulate Linux event nodes, profile selection, OTA homes and unplug races."""
from pathlib import Path
import stat
import struct
import tempfile
import unittest
from unittest.mock import patch, call
import emulator_pads as ep


def device(name='USB Pad', vid=1, pid=2, **custom):
    axes = (0, 1, 2, 3, 4, 5, 16, 17)
    return dict(dict(name=name, path='/dev/input/event3', vendor=vid, product=pid,
                     version=1, bus=3, west=308, index=0, axes=axes,
                     axis_ranges={a: (0, 255) for a in axes},
                     keys=(304,305,307,308,310,311,314,315,316,317,318)), **custom)


def ioctl_for(pad):
    def ioctl(fd, request, buf):
        if request == 0x81004506:
            return pad['name'].encode() + b'\x00'
        if request == 0x80084502:
            return struct.pack('4H', *(pad[k] for k in ('bus','vendor','product','version')))
        if request in (0x80604521, 0x80084523):
            group = 'keys' if request == 0x80604521 else 'axes'
            return sum(1 << i for i in pad[group]).to_bytes(len(buf), 'little')
        if 0x80184540 <= request < 0x80184580:
            return struct.pack('6i', 128, *pad['axis_ranges'][request-0x80184540], 0, 0, 0)
        raise AssertionError(request)
    return ioctl


class Discovery(unittest.TestCase):
    def read(self, pad):
        with patch.object(ep.fcntl,'ioctl',side_effect=ioctl_for(pad)):
            return ep._read(3, Path('/dev/input/event3'))

    def test_positions(self):
        for bus in (3, 5):
            ps = self.read(device('Wireless Controller', 0x54c, 0x9cc, bus=bus))
            self.assertEqual((ps['west'], ps['bus']), (308,bus))
        for name, vendor in [('Microsoft X-Box 360 pad',0x45e), ('Generic Xbox USB',777), ('ZOCKO Joy-Con',0x45e)]:
            self.assertEqual(self.read(device(name, vendor))['west'], 307)
        self.assertIn(102, self.read(device(keys=(102,304,305,307,308)))['keys'])

    def test_ignore_composite_and_physical_halves(self):
        for keys in ((),(304,), (30,304,305), (272,304,305)):
            self.assertIsNone(self.read(device(keys=keys)))
        for pid in (0x2006,0x2007,0x0306,0x0330):
            self.assertIsNone(self.read(device(vid=0x57e,pid=pid)))
        self.assertIsNone(self.read(device('broken\nname')))

    def test_event_order_and_unplug(self):
        with tempfile.TemporaryDirectory() as root:
            directory = Path(root)
            for name in ('event10','event2','event1','event2bak','js0'):
                (directory / name).touch()
            with patch.object(Path,'lstat') as info, patch.object(ep.os,'open',side_effect=[1,2,10]), \
                 patch.object(ep.os,'close') as close, patch.object(ep,'_read',side_effect=[
                     OSError(), device('First'), device('Second')]) as read:
                info.return_value.st_mode = stat.S_IFCHR
                found = ep.inventory(directory)
                self.assertEqual([(p['name'], p['index']) for p in found],[('First',0),('Second',1)])
                self.assertEqual([c.args[1].name for c in read.call_args_list],['event1','event2','event10'])
                self.assertEqual(close.call_args_list,[call(1),call(2),call(10)])


class Profiles(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        home = self.home = Path(temp.name)
        self.profiles = home / 'profiles'
        udev = self.profiles / 'udev'
        udev.mkdir(parents=True)
        (udev/'Sony.cfg').write_text('input_device = "Wireless Controller"\ninput_vendor_id = "1356"\ninput_product_id = "2508"\n'
                                     'input_device_alt1="USB"\ninput_vendor_id_alt1="1356"\ninput_product_id_alt1="1476"\n')
        ep.build_index(self.profiles)
        self.config = home / '.config/retroarch/retroarch.cfg'
        self.config.parent.mkdir(parents=True)
        for setting in (patch.object(Path,'home',return_value=home), patch.object(ep,'PROFILES',self.profiles),
                        patch.object(ep,'RUNTIME',home)):
            setting.start()
            self.addCleanup(setting.stop)
        self.command = ['retroarch','-L','core.so','Game With Spaces.nes']

    def test_upgraded_config_and_both_runtimes(self):
        for executable in ('retroarch','/usr/local/bin/zocko-retro'):
            self.config.write_text('input_player1_joypad_index = "2"\n')
            cmd = [executable, *self.command[1:]]
            for pad in (device('Wired',1356,1476), device('Bluetooth',1356,2508)):
                args = ep._retroarch(cmd, [pad])
                self.assertEqual([args[0],args[1],*args[3:]],[executable,'--appendconfig',*cmd[1:]])
                self.assertEqual(ep._settings(Path(args[2]).read_text()),dict(joypad_autoconfig_dir=str(self.profiles)))
                self.assertEqual(self.config.read_text(),'input_player1_joypad_index = "2"\n')

    def test_user_choices_and_missing_controller(self):
        for line in ('input_autodetect_enable = "false"', 'input_joypad_driver = "sdl2"',
                     'joypad_autoconfig_dir = "/my pads"', 'input_autodetect_enable = false # manual'):
            self.config.write_text(line)
            self.assertEqual(ep._retroarch(self.command,[device()]),self.command)
        self.config.write_text(f'joypad_autoconfig_dir = "{self.profiles}"')
        self.assertEqual(ep._retroarch(self.command,[]),self.command)
        with patch.object(ep,'inventory',side_effect=OSError()):
            self.assertEqual(ep.configure(self.command,'nes','retroarch'),self.command)

    def test_mix_and_no_repeat_writes(self):
        pads = [device(),device('Wireless Controller',1356,2508),device()]
        with patch.object(ep, 'inventory', return_value=pads):
            self.assertEqual(ep.summary(),dict(controllers=3,profiles=1,generic=2))
            args = ep.configure(self.command,'nes','retroarch')
            dest = Path(args[2]).parent/'udev'
            self.assertTrue((dest/'Sony.cfg').is_symlink())
            self.assertEqual(len(list(dest.glob('*.cfg'))),2)
            profile = ep._settings((dest/'zocko-0.cfg').read_text())
            self.assertEqual([profile['input_'+i] for i in ('b_btn','y_btn','x_btn','left_btn','r2_axis','r_x_plus_axis')],
                             ['0','3','2','h0left','+5','+3'])
            with patch.object(ep.tempfile,'mkdtemp',side_effect=AssertionError):
                self.assertEqual(ep.configure(self.command,'nes','retroarch'),args)

    def test_generic_layout_guard(self):
        for pad in (device('"\n#include "other.cfg'), device('X\n'), device(keys=(288,289,290,291)),
                    device(axis_ranges={})):
            self.assertFalse(ep.generic(pad))
        xbox = ep._settings(ep.generic(device(west=307,axis_ranges={0:(0,255),1:(0,255)})))
        self.assertEqual((xbox['input_y_btn'],xbox['input_up_axis']),('2','-1'))
        self.assertNotIn('input_r2_axis',xbox)
        self.assertNotIn('input_menu_toggle_btn',xbox)

    def test_dolphin_flags_before_batch(self):
        args = ['dolphin-emu','-b','-e','file.iso']
        with patch.object(ep,'inventory',return_value=[device()]):
            self.assertEqual(ep.configure(args,'gc','dolphin'),
                             ['dolphin-emu','-C','Dolphin.Core.SIDevice0=6',*args[1:]])

    def test_other_clients_untouched(self):
        with patch.object(ep,'inventory',side_effect=AssertionError):
            for args in (['flatpak','run','a'],['/usr/bin/flatpak','run','b']):
                self.assertEqual(ep.configure(args,'nes','retroarch'),args)
            self.assertEqual(ep.configure(['other'],'nes','other'),['other'])


if __name__ == '__main__':
    unittest.main()
