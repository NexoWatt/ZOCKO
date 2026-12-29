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
        for keys in ((),(304,), (30,304,305), (272,304,305), (330,288,289)):
            self.assertIsNone(self.read(device(keys=keys)))
        self.assertIsNone(self.read(device(axes=(0,1,53,54))))
        for pid in (0x2006,0x2007,0x0306,0x0330):
            self.assertIsNone(self.read(device(vid=0x57e,pid=pid)))
        self.assertIsNone(self.read(device('broken\nname')))

    def test_real_wii_buttons_have_a_dedicated_profile(self):
        p=device('Nintendo Wii Remote',0x057e,0x0306,bus=5,axes=(),axis_ranges={},
                 keys=(103,105,106,108,257,258,304,305,316,407,412))
        self.assertEqual(self.read(p)['name'],'Nintendo Wii Remote')
        self.assertEqual(ep.generic(p),'')

    def test_two_button_usb_and_legacy_discovery(self):
        for pair in ((288, 289), (304, 305)):
            self.assertEqual(self.read(device(keys=pair))['keys'], pair)
        self.assertIsNone(self.read(device(keys=(30, 288, 289))))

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

    def test_summary_does_not_count_fixed_outputs_or_mirrored_sources(self):
        pads = [device(), device('ZOCKO Pro Controller 8', 0x045e, 0x028e, path='/dev/input/event4'),
                device('ZOCKO Player 1', 0x045e, 0x028e, path='/dev/input/event5')]
        with patch.object(ep, 'inventory', return_value=pads), \
                patch.object(ep.player_slots, 'snapshot', return_value=[dict(source=pads[0]['path'])]):
            self.assertEqual(ep.summary()['controllers'], 1)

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

    def test_slot_order_and_udev_indices(self):
        import player_slots
        pads = [device(path='/dev/input/event'+str(i), index=i) for i in range(5)]
        players = [dict(p,slot=slot,kind='gamepad') for p,slot in zip(pads,(4,2,0,1,3))]
        with patch.object(player_slots,'snapshot',return_value=players), \
             patch.object(ep,'_udev_paths',return_value=[p['path'] for p in reversed(pads)]):
            ordered = ep._player_order(pads)
            self.assertEqual([p["index"] for p in ordered],[3,1,4,0,2])
            ports = ep._settings(ep._ports(ordered,{}))
            self.assertEqual([ports[f'input_player{x}_joypad_index'] for x in range(1,5)],
                             ['1','3','0','4'])
            self.assertEqual(ports['input_max_users'],'4')
            self.assertEqual(ep._ports(ordered,{'input_player2_joypad_index':'1'}),'')
            first=ep._retroarch(self.command, ordered)[2]
            ordered[0]['slot'],ordered[1]['slot']=2,1
            second=ep._retroarch(self.command, ordered)[2]
            self.assertNotEqual(first,second)
            self.assertIn('input_player1_joypad_index = "1"',Path(first).read_text())
            self.assertIn('input_player1_joypad_index = "3"',Path(second).read_text())

    def test_pro_bridge_usb_priority_on_plug_and_unplug(self):
        source = device('Pro Controller', 0x057e, 0x2009, bus=5, path='/dev/input/event2')
        proxy = device('ZOCKO Pro Controller 17', 0x045e, 0x028e, path='/dev/input/event4', index=1)
        usb = device('Microsoft X-Box 360 pad', 0x045e, 0x028e, path='/dev/input/event9', index=2)
        # The proxy looks like a wired Xbox pad, but must yield to real USB.
        radio = dict(proxy, id='a'*32, kind='pro', wireless=True, source=source['path'], proxy=proxy['name'])
        wired = dict(usb, id='b'*32, kind='gamepad')
        seats, order = [None]*4, []
        for state in ('radio', 'plug', 'unplug'):
            with self.subTest(state=state):
                plugged = state == 'plug'
                rows = [radio, wired] if plugged else [radio]
                players = ep.player_slots._resolve(rows, seats, order, None)
                pads = [source, proxy, usb] if plugged else [source, proxy]
                with patch.object(ep.player_slots, 'snapshot', return_value=players):
                    ordered = ep._player_order(pads)
                expected = [(1, 1, 'pro')] if not plugged else [(2, 1, 'gamepad'), (1, 2, 'pro')]
                self.assertEqual([(p['index'], p['slot'], p['kind']) for p in ordered], expected)
                # Only the proxy and the real USB pad are visible to RetroArch.
                paths = [p['path'] for p in pads if p is not source]
                with patch.object(ep, '_udev_paths', return_value=paths):
                    ports = ep._settings(ep._ports(ordered, {}, 'n64'))
                self.assertEqual(ports['input_player1_joypad_index'], '1' if plugged else '0')
                if plugged:
                    self.assertEqual(ports['input_player2_joypad_index'], '0')

    def test_pro_source_never_becomes_standby_during_proxy_registration(self):
        source = device('Pro Controller', 0x057e, 0x2009, bus=5)
        player = dict(path='/dev/input/event4', source=source['path'], slot=1, kind='pro')
        with patch.object(ep.player_slots, 'snapshot', return_value=[player]):
            self.assertEqual(ep._player_order([source]), [])

    def test_sparse_slots(self):
        pads=[device(slot=1),device(path='/dev/input/event6',index=1,slot=4)]
        with patch.object(ep,'_udev_paths',return_value=[]):
            ports=ep._settings(ep._ports(pads,{}))
            self.assertEqual([ports[f'input_player{x}_joypad_index'] for x in range(1,5)],
                             ['0','2','3','1'])

    def test_two_matching_pads_share_mapping_but_have_independent_ports(self):
        # Standard position codes, digital lower triggers and a capture button.
        keys = (304, 305, 307, 308, 309, 310, 311, 312, 313, 314, 315, 316, 317, 318)
        for hat in (True, False):
            with self.subTest(hat=hat):
                limits = {axis: (-32767, 32767) for axis in (0, 1, 3, 4)}
                if hat:
                    limits.update({16: (-1, 1), 17: (-1, 1)})
                sample = device('Fixture Pad', bus=5, keys=keys if hat else keys+(544, 545, 546, 547),
                                axes=tuple(limits), axis_ranges=limits)
                pads = [dict(sample, path=f'/dev/input/event{n}', index=i) for i, n in enumerate((3, 8))]
                seats = [dict(p, kind='gamepad', slot=i+1) for i, p in enumerate(pads)]
                with patch.object(ep, 'inventory', return_value=pads), \
                        patch.object(ep.player_slots, 'snapshot', return_value=seats), \
                        patch.object(ep, '_udev_paths', return_value=[pads[1]['path'], pads[0]['path']]):
                    args = ep.configure(self.command, 'n64', 'retroarch')
                config = Path(args[2])
                active = ep._settings(config.read_text())
                self.assertEqual([active[f'input_player{i}_joypad_index'] for i in (1, 2)], ['1', '0'])
                profile, = (config.parent / 'udev').glob('zocko-*.cfg')
                bindings = ep._settings(profile.read_text())
                self.assertEqual([bindings[f'input_{b}_btn'] for b in
                                  ('b', 'a', 'x', 'y', 'l', 'r', 'l2', 'r2', 'select', 'start', 'l3', 'r3')],
                                 ['0', '1', '2', '3', '5', '6', '7', '8', '9', '10', '12', '13'])
                directions = ('up', 'down', 'left', 'right')
                self.assertEqual([bindings[f'input_{d}_btn'] for d in directions],
                                 ['h0'+d for d in directions] if hat else ['14', '15', '16', '17'])
                self.assertEqual(bindings['input_r_y_plus_axis'], '+3')

    def test_single_unmatched_or_reused_node_keeps_other_assignments(self):
        pads = [device(path='/dev/input/event'+str(i), index=i) for i in range(4)]
        players = [dict(pads[0],slot=4,kind='gamepad'), dict(pads[2],slot=1,kind='gamepad'),
                   dict(pads[3],slot=2,kind='gamepad',product=1234)]
        with patch.object(ep.player_slots,'snapshot',return_value=players), \
                patch.object(ep,'_udev_paths',return_value=[p['path'] for p in pads]):
            ordered = ep._player_order(pads)
            self.assertEqual([(p['index'],p['slot']) for p in ordered], [(2,1),(0,4),(1,0),(3,0)])
            ports = ep._settings(ep._ports(ordered,{}))
            self.assertEqual(ports['input_player1_joypad_index'], '2')
            self.assertEqual(ports['input_player4_joypad_index'], '0')

    def test_player_api_only_exposes_local_ids(self):
        import zocko_os,player_slots
        pad=device('Nintendo Wii Remote',0x057e,0x0306,id='a'*32,slot=1,kind='wii')
        with patch.object(player_slots,'assign',return_value=[pad]) as assign:
            req={'action':'assign-player','slot':1,'id':pad['id']}
            for bad in (dict(req,slot=True), dict(req,slot=5), dict(req,id='unknown'),
                        dict(req,path='/dev/input/event3'), dict(req,slot=0)):
                self.assertFalse(zocko_os.request(bad)['ok'])
            assign.assert_not_called()
            self.assertFalse(zocko_os.dispatch(req)['ok'])
            reply=zocko_os.request(req)
            assign.assert_called_once_with(pad['id'],1)
            self.assertEqual(reply['players'][0]['kind'],'wii')
            self.assertNotIn('path',reply['players'][0])
            self.assertNotIn('keys',reply['players'][0])

    def test_automatic_assignment_only_resets_seats_and_keeps_source_private(self):
        import zocko_os, player_slots
        pad = device('Pro Controller', 0x045e, 0x028e, id='a'*32, slot=2, kind='pro',
                     source='/dev/input/event1', address='02:00:00:00:00:02', manual=False,
                     wireless=True, proxy='ZOCKO Pro Controller 11')
        req = {'action': 'players-auto'}
        with patch.object(player_slots, 'automatic', return_value=[pad]) as reset:
            self.assertFalse(zocko_os.request(dict(req, slot=1))['ok'])
            self.assertFalse(zocko_os.dispatch(req)['ok'])
            reset.assert_not_called()
            player, = zocko_os.request(req)['players']
            reset.assert_called_once_with()
        self.assertEqual((player['slot'], player['manual'], player['wireless']), (2, False, True))
        self.assertEqual(player['proxy'], pad['proxy'])
        self.assertFalse({'address', 'source', 'path', 'axes', 'keys'} & player.keys())

    def test_generic_layout_guard(self):
        for pad in (device('"\n#include "other.cfg'), device('X\n'), device('left"right'),
                    device(r'bad\name'), device('bad#name'), device('   '), device('ö' * 128),
                    device(keys=(288,)), device(keys=(30, 288, 289)), device(axis_ranges={})):
            self.assertFalse(ep.generic(pad))
        xbox = ep._settings(ep.generic(device(west=307,axis_ranges={0:(0,255),1:(0,255)})))
        self.assertEqual((xbox['input_y_btn'],xbox['input_up_axis']),('2','-1'))
        self.assertNotIn('input_r2_axis',xbox)
        self.assertNotIn('input_menu_toggle_btn',xbox)

    def test_safe_usb_descriptors_and_collision_with_unrelated_profile(self):
        name = "USB [XInput] Gamepad & Controller™ (v2.1)"
        self.assertEqual(ep._settings(ep.generic(device(name)))['input_device'], name)
        collision = device('Wireless Controller', 0x1234, 0x4321)
        pads = [collision, device('Wireless Controller', 1356, 2508), device('Unknown', keys=(288,))]
        self.assertFalse(ep._stock(collision))
        self.assertTrue(ep._stock(pads[1]))
        self.assertTrue(ep._stock(device('Wireless Controller', 0, 0)))
        with patch.object(ep, 'inventory', return_value=pads):
            self.assertEqual(ep.summary(), dict(controllers=3, profiles=1, generic=1))
            args = ep._retroarch(self.command, pads, 'nes')
            profile = ep._settings((Path(args[2]).parent/'udev/zocko-0.cfg').read_text())
            self.assertEqual(profile['input_vendor_id'], str(0x1234))
            self.assertEqual(profile['input_product_id'], str(0x4321))
            self.config.write_text('input_autodetect_enable = "false"')
            self.assertEqual(ep.summary(), dict(controllers=3, profiles=0, generic=0))

    def test_missing_index_keeps_profiles_and_generic_fallback(self):
        (self.profiles/'zocko-index.json').unlink()
        self.assertTrue(ep._stock(device("DS4", 1356, 1476)))
        self.assertFalse(ep._stock(device("Unlisted")))

    def test_virtual_joycon_does_not_inherit_other_045e_028e_profiles(self):
        xpad = device('Microsoft X-Box 360 pad',0x045e,0x028e,west=307)
        joycon = dict(xpad, name='ZOCKO Joy-Con')
        with patch.object(ep, '_known', return_value=({'HandyGCCS Controller'}, {(0x045e,0x028e)})):
            self.assertTrue(ep._stock(xpad))
            self.assertFalse(ep._stock(joycon))
            args = ep._retroarch(self.command, [xpad, joycon], 'nes')
            profile = ep._settings((Path(args[2]).parent/'udev/zocko-0.cfg').read_text())
            self.assertEqual(profile['input_device'], 'ZOCKO Joy-Con')
            self.assertEqual([profile[f'input_{k}_btn'] for k in ('b','a','y','x','select','start')],
                             ['0','1','2','3','6','7'])

    def test_generic_digital_directions_and_udev_numbering(self):
        for dpad, expected in (((103,108,105,106), ('0','3','1','2','4','5')),
                               ((544,545,546,547), ('2','3','4','5','0','1')),
                               ((704,705,706,707), ('4','5','2','3','0','1'))):
            pad = device(keys=(304,305) + dpad, axes=(), axis_ranges={})
            values = ep._settings(ep.generic(pad))
            self.assertEqual(tuple(values[f'input_{k}_btn'] for k in ('up','down','left','right','b','a')),
                             expected)
            self.assertNotIn('input_start_btn', values)
            self.assertNotIn('input_x_btn', values)

    def test_analog_only_direction_and_legacy_buttons(self):
        pad = device(keys=tuple(range(288,300)), axes=(0,1), axis_ranges={1:(0,255), 0:(0,255)})
        values = ep._settings(ep.generic(pad, 'nes'))
        self.assertEqual([values[f'input_{k}_btn'] for k in ('b','a','y','x','l2','r2','select','start')],
                         ['0','1','2','3','6','7','8','9'])
        self.assertEqual([values[f'input_{k}_axis'] for k in ('up','left','l_x_minus','l_y_minus')],
                         ['-1','-0','-0','-1'])

    def test_four_key_pads_get_nes_start_and_select_without_duplicate_actions(self):
        for keys in ((288,289,290,291), (304,305,306,307), (304,305,307,308)):
            pad = device(keys=keys)
            with patch.object(ep, 'inventory', return_value=[pad]):
                args = ep.configure(self.command, 'nes', 'retroarch')
            nes = ep._settings((Path(args[2]).parent/'udev/zocko-0.cfg').read_text())
            self.assertEqual({nes[f'input_{k}_btn'] for k in ('b','a','start','select')},
                             {'0','1','2','3'})
            self.assertNotIn('input_x_btn', nes)
            self.assertNotIn('input_y_btn', nes)
            other = ep._settings(ep.generic(pad, 'snes'))
            self.assertIn('input_x_btn', other)
            self.assertIn('input_y_btn', other)
            self.assertNotIn('input_start_btn', other)

    def test_analog_dpad_and_physical_port_messages(self):
        pads = [device(slot=1), device(slot=2, path='/dev/input/event4', index=1, axis_ranges={})]
        with patch.object(ep, '_udev_paths', return_value=[p['path'] for p in pads]):
            normal = ep._settings(ep._ports(pads, {}, 'nes'))
            self.assertEqual(normal['input_player1_analog_dpad_mode'], '1')
            self.assertNotIn('input_player2_analog_dpad_mode', normal)
            self.assertNotIn('notification_show_autoconfig', normal)
            self.assertNotIn('analog_dpad_mode', ep._ports(pads, {}, 'n64'))
            pads[0]['slot'], pads[1]['slot'] = 2, 1
            swapped = ep._settings(ep._ports(pads, {}, 'nes'))
            self.assertEqual(swapped['notification_show_autoconfig'], 'false')
            self.assertNotIn('notification_show_autoconfig_fails', swapped)
            explicit = {'input_player2_analog_dpad_mode':'0', 'notification_show_autoconfig':'true'}
            custom = ep._settings(ep._ports(pads, explicit, 'nes'))
            self.assertTrue(explicit.keys().isdisjoint(custom))

    def test_left_stick_for_digital_consoles(self):
        pads = [device(slot=1)]
        key = 'input_player1_analog_dpad_mode'
        with patch.object(ep, '_udev_paths', return_value=[]):
            for system in ('snes','gb','gbc','gba','megadrive','sms','pce','gamegear','psx'):
                self.assertEqual(ep._settings(ep._ports(pads, {}, system))[key], '1')
                self.assertNotIn(key, ep._ports(pads, {key:'0'}, system))
            for device_id in ('0','5','261','517'):
                self.assertNotIn(key, ep._ports(pads, {'input_libretro_device_p1':device_id}, 'psx'))
            for system in ('n64','ps2','dreamcast'):
                self.assertNotIn(key, ep._ports(pads, {}, system))

    def test_n64_horizontal_wii_remote_uses_shipped_mapping_for_selected_slot(self):
        keys = (103,105,106,108,257,258,304,305,316,407,412)
        for pid, suffix, slot in ((0x0306,'',1), (0x0330,'_TR',4)):
            profile = self.profiles/'udev'/f'Nintendo_Wii_Remote{suffix}.cfg'
            profile.write_text(f'input_vendor_id = "1406"\ninput_product_id = "{pid}"\n'
                               'input_up_btn = "2"\ninput_down_btn = "1"\n'
                               'input_left_btn = "0"\ninput_right_btn = "3"\n')
            remote = device('Nintendo Wii Remote',0x057e,pid,bus=5,slot=slot,kind='wii',keys=keys)
            pad = device(slot=2,path='/dev/input/event6',index=1)
            prefix = f'input_player{slot}_'
            with patch.object(ep, '_udev_paths', return_value=[pad['path'],remote['path']]):
                values = ep._settings(ep._ports([pad,remote], {}, 'n64'))
                self.assertEqual(values[prefix+'joypad_index'], '1')
                self.assertEqual(values[prefix+'analog_dpad_mode'], '0')
                controls = ('l_x_minus','l_x_plus','l_y_minus','l_y_plus')
                self.assertEqual([values[prefix+k+'_btn'] for k in controls], ['0','3','2','1'])
                self.assertNotIn('input_player2_l_x_minus_btn', values)
                self.assertNotIn('_l_x_minus_btn', ep._ports([pad,remote], {}, 'nes'))
                for custom in ('l_x_minus_axis','l_y_plus_btn','left_btn'):
                    manual = ep._ports([pad,remote], {prefix+custom:'4'}, 'n64')
                    self.assertNotIn('_l_x_minus_btn', manual)
                profile.unlink()
                self.assertNotIn('_l_x_minus_btn', ep._ports([pad,remote], {}, 'n64'))

    def test_n64_treats_hat_and_button_only_pads_as_stick(self):
        with patch.object(ep, '_udev_paths', return_value=[]):
            for keys, axes, expected in (((304,305), {16:(-1,1),17:(-1,1)}, 'h0left'),
                                         ((288,289,544,545,546,547), {}, '4')):
                pad = device(slot=1,keys=keys,axes=tuple(axes),axis_ranges=axes)
                values = ep._settings(ep._ports([pad], {}, 'n64'))
                self.assertEqual(values['input_player1_l_x_minus_btn'], expected)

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
