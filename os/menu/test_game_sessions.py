"""Private Home switcher, simulated procfs, Openbox and real launcher entry."""
from concurrent.futures import ThreadPoolExecutor
import fcntl
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch

import game_sessions as games
import stream_session
import stream_router
import web_navigation
import zocko_os

sys.path.append(str(Path(__file__).resolve().parents[1]/'steam'))
import arm_steam

A = 'rom:' + 'a' * 32
B = 'rom:' + 'b' * 32


class Games(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.proc = root/'proc'
        self.runtime = root/'run'
        self.runtime.mkdir(mode=0o700)
        self.enterContext(patch.multiple(games, USER=os.getuid(), PROC=self.proc, RUNTIME=self.runtime,
                                         _started={}, _tokens={}, _targets={}, _closing=set(), _pending={},
                                         _native={}, _browsers={}, _stop_after={},
                                         _stream_deadlines={}, _closing_windows={}, _arm_steam=None))
        self.enterContext(patch.object(stream_router, "STARTED", {}))
        self.enterContext(patch.dict(os.environ, DISPLAY=':20'))
        self.enterContext(patch.multiple(stream_session, PROC=self.proc, PROFILES=root))
        self.enterContext(patch.object(stream_session, '_run', self.x11))
        self.fullscreen = self.enterContext(patch.object(stream_session, '_fullscreen'))
        self.message = self.enterContext(patch.object(stream_session, '_window_request'))
        self.popup = Mock(return_value=False)
        self.enterContext(patch.object(games, '_popup_helper', return_value=self.popup))
        self.enterContext(patch.object(games.time, 'sleep'))
        self.active = 1
        self.windows = {}
        self.focused = []
        self.protocol = b'WM_PROTOCOLS: protocols WM_TAKE_FOCUS, WM_DELETE_WINDOW'

    def process(self, pid, sid=None, start=None):
        proc = self.proc / str(pid)
        proc.mkdir(parents=True, exist_ok=True)
        fields = ['S', '20', '30', str(sid or pid)] + ['0']*15 + [str(start or pid*41)]
        (proc/'stat').write_text(str(pid)+' (nonstandard ) title) '+' '.join(fields))
        return Mock(pid=pid)

    def start(self, game=A, pid=40, kind='local'):
        proc = self.process(pid)
        games.register(proc, kind, game)
        return proc

    def window(self, xid, pid, app='RetroArch', flags=b''):
        self.windows[xid] = (f'WM_CLASS = "app", "{app}"\n_NET_WM_PID = {pid}\n'
                             f'_NET_WM_WINDOW_TYPE = _NET_WM_WINDOW_TYPE_NORMAL\n').encode()+flags

    def x11(self, *args, search=False):
        if search and args[:3] == ('xdotool','search','--pid'):
            return b'123' if any(('_NET_WM_PID = '+args[3]+'\n').encode() in w for w in self.windows.values()) else b''
        if args[:2] == ('xdotool','getactivewindow'):
            return str(self.active).encode()
        if args[:3] == ('xdotool','windowactivate','--sync'):
            self.active = int(args[3])
            self.focused.append(self.active)
            return b''
        if args[:2] == ('xprop','-root'):
            return b'_NET_CLIENT_LIST_STACKING: window id # '+b', '.join(hex(i).encode() for i in self.windows)
        self.assertEqual(args[:3],('xprop','-notype','-id'))
        self.assertNotIn('_NET_WM_NAME',args)
        if args[-1]=='WM_PROTOCOLS':
            return self.protocol
        return self.windows[int(args[3])]

    def rows(self):
        result = zocko_os.request({'action':'sessions'})
        self.assertTrue(result['ok'])
        return result['sessions']

    def resume(self, key):
        return zocko_os.request({'action':'session-resume','id':key})

    def end(self, key):
        return zocko_os.request({'action':'session-end','id':key,'confirm':'yes'})

    def stop(self, key):
        return zocko_os.request({'action':'session-end','id':key,'confirm':'stop-local'})

    def stop_stream(self, key):
        return zocko_os.request({'action':'session-end','id':key,'confirm':'stop-stream'})

    def test_multiple_instances_and_home_hint(self):
        self.start()
        self.start(B, pid=41)
        self.window(11,40,flags=b'_NET_WM_STATE = _NET_WM_STATE_HIDDEN')
        self.process(45, sid=41)
        self.window(12,45,flags=b'_NET_WM_STATE = _NET_WM_STATE_FULLSCREEN')
        self.window(13,45,flags=b'WM_TRANSIENT_FOR: window id # 0xc')
        self.window(14,45,app='ZockoConsole')
        self.window(15,45,flags=b'WM_WINDOW_ROLE = "pop-up"')
        self.assertEqual([x['game'] for x in self.rows()],[B,A])
        self.active=11
        games.remember()
        first, second = self.rows()
        self.assertEqual(first['game'], A)
        self.assertEqual(set(first), {'id','game','kind'})
        self.assertRegex(first['id'], '^[a-f0-9]{32}$')
        self.assertTrue(self.resume(second['id'])['ok'])
        self.assertEqual(self.focused,[12])
        self.assertEqual(self.rows()[0],second)
        self.fullscreen.assert_not_called()
        self.assertTrue(self.resume(first['id'])['ok'])
        self.fullscreen.assert_called_once_with('11')
        self.assertEqual(self.focused,[12,11])

    def test_home_hint_after_activation_never_uses_launcher_or_a_popup(self):
        self.start()
        self.window(11, 40)
        self.window(12, 40, flags=b'WM_WINDOW_ROLE = "pop-up"')
        self.active = 13
        self.window(13, 40, app='ZockoConsole')
        with patch.object(games, '_active', side_effect=AssertionError('already switched')):
            for invalid in [True, -1, 0, '11', 2**32, 12, 13]:
                games.remember(invalid)
                self.assertFalse(games._hint())
            games.remember(11)
            self.assertEqual(games._hint(), (11, 40, 40 * 41))

    def test_stale_id_wrong_window_and_untrusted_input(self):
        self.start()
        self.window(11,40)
        token = self.rows()[0]['id']
        for invalid in [None, [], '11', 11, 40, 'x'*32, 'f'*32]:
            self.assertFalse(self.resume(invalid)['ok'])
        for bad in [{'action':'sessions','pid':40},{'action':'session-resume','id':token,'xid':11},
                    {'action':'session-end','id':token},{'action':'session-end','id':token,'confirm':True},
                    {'action':'session-end','id':token,'confirm':'yes','cmd':'kill'}]:
            self.assertFalse(games.request(bad)['ok'])
        self.process(40,start=999999)
        self.assertFalse(self.resume(token)['ok'])
        self.assertFalse(self.end(token)['ok'])
        self.assertEqual(self.rows(),[])
        self.message.assert_not_called()
        self.assertEqual(self.focused,[])
        with patch.object(games.os,'geteuid',return_value=games.USER+1):
            self.assertFalse(games.request({'action':'sessions'})['ok'])

    def test_launch_guard_first_frame_resume_close_and_new_launch(self):
        with patch.object(zocko_os,'_launch_native',return_value=self.process(40)) as spawn:
            zocko_os.launch_native(['retroarch'], A)
            self.assertTrue(self.rows()[0]['starting'])
            for game in [A,B]:
                with self.assertRaises(ValueError):
                    zocko_os.launch_native(['retroarch'],game)
            self.window(10,40)
            token = self.rows()[0]['id']
            self.assertIsNone(zocko_os.launch_native(['retroarch'], A))
            self.assertEqual(self.focused, [10])
            with self.assertRaisesRegex(ValueError,'Beende zuerst'):
                zocko_os.launch_native(['wine'], session_id='zlocal:exe:111')
            spawn.assert_called_once()
            def close(xid, *, close):
                self.assertEqual((xid,close),('10',True))
                del self.windows[10]
                (self.proc/'40/stat').unlink()
            self.message.side_effect=close
            self.assertTrue(self.end(token)['ok'])
            self.assertFalse(self.resume(token)['ok'])
            spawn.return_value=self.process(42)
            zocko_os.launch_native(['game-b'], B)
            self.assertEqual(spawn.call_count,2)

    def test_serialized_simultaneous_starts_and_stalled_wm(self):
        def launch(game):
            try:
                zocko_os.launch_native(['retroarch'], game)
                return True
            except ValueError:
                return False
        with patch.object(zocko_os,'_launch_native',return_value=self.process(40)) as spawn:
            with ThreadPoolExecutor(max_workers=2) as pool:
                self.assertEqual(sum(pool.map(launch, [A,B])),1)
            self.window(10,40)
            with patch.object(games,'_window',side_effect=subprocess.TimeoutExpired('xprop',1)):
                self.assertFalse(launch(A))
                self.assertFalse(launch(B))
            spawn.assert_called_once()

    def test_close_confirmation_is_not_forced_or_forgotten(self):
        self.start()
        self.window(10,40)
        token=self.rows()[0]['id']
        self.protocol=b'WM_PROTOCOLS: protocols WM_TAKE_FOCUS'
        self.assertFalse(self.end(token)['ok'])
        self.message.assert_not_called()
        self.protocol=b'WM_PROTOCOLS: protocols WM_DELETE_WINDOW'
        with patch.object(games.time,'monotonic',side_effect=[1,3]):
            result=self.end(token)
        self.assertTrue(result['closing'])
        self.assertFalse(result['ok'])
        self.message.assert_called_once_with('10',close=True)
        self.assertTrue(self.rows()[0]['closing'])
        with patch.object(games.time,'monotonic',side_effect=[1,3]):
            self.assertTrue(self.end(token)['closing'])
        self.message.assert_called_once()
        with self.assertRaisesRegex(ValueError,'Beende zuerst'):
            games.guard(B)
        self.assertTrue(self.resume(token)['ok'])
        self.assertNotIn('closing',self.rows()[0])

    def test_saving_emulator_avoids_repeated_window_scans(self):
        self.start()
        self.window(10,40)
        for xid in range(11,14):
            self.window(xid,509,app='ZockoConsole')
        token = self.rows()[0]['id']
        # A save prompt keeps the session alive for all twelve 90 ms ticks.
        with patch.object(games, '_windows', wraps=games._windows) as scans, \
                patch.object(games.time, 'monotonic', side_effect=[1+i*.09 for i in range(13)]):
            self.assertTrue(self.end(token)['closing'])
        self.assertEqual(scans.call_count, 2)  # initial check and final confirmation
        self.message.assert_called_once_with('10', close=True)
        self.assertTrue(self.rows()[0]['closing'])

    def test_close_rechecks_child_window_after_session_leader_exits(self):
        self.start()
        self.process(45, sid=40)
        self.window(10,45)
        token = self.rows()[0]['id']
        self.message.side_effect = lambda *a, **kw: (self.proc/'40/stat').unlink()
        with patch.object(games.time, 'monotonic', side_effect=[1,1.1,3]):
            self.assertTrue(self.end(token)['closing'])
        self.assertTrue(self.rows()[0]['closing'])
        self.assertTrue(self.resume(token)['ok'])
        self.message.assert_called_once_with('10', close=True)

    def test_native_window_reappears_while_closing_requires_fresh_confirmation(self):
        self.start('zlocal:native:kipu')
        self.window(10,40,'ZockoKipu')
        active, = self.rows()
        self.message.side_effect = lambda *a, **kw: self.windows.pop(10)
        with patch.object(games.time, 'monotonic', side_effect=[1,3]):
            self.assertTrue(self.end(active['id'])['closing'])
        waiting, = self.rows()
        self.assertTrue(waiting['windowMissing'])
        self.assertFalse(self.stop(waiting['id'])['ok'])
        self.window(10,40,'ZockoKipu')  # The same XID can be reused.
        replacement, = self.rows()
        self.assertNotIn('closing', replacement)
        self.assertFalse(self.end(waiting['id'])['ok'])
        self.assertFalse(self.end(active['id'])['ok'])
        self.message.assert_called_once_with('10', close=True)
        self.assertTrue(self.resume(replacement['id'])['ok'])

    def cloud(self, scope='luna', pid=72):
        root = stream_session.PROFILES / ('zocko-' + scope)
        argv = ['chromium', '--user-data-dir='+str(root), '--class=ZockoStream', '--', 'https://test.invalid']
        with patch.object(zocko_os, '_launch_native', return_value=self.process(pid)):
            zocko_os.launch_native(argv)
        (self.proc/str(pid)/'cmdline').write_bytes(('\0'.join(argv)+'\0').encode())
        stream_router.STARTED[argv[1]] = 10
        return argv

    def test_minimized_cloud_windows_return_and_close_for_each_provider(self):
        for i, provider in enumerate(sorted(stream_session.PROVIDERS)):
            with self.subTest(provider=provider):
                pid, xid = 80+i, 480+i
                self.cloud(provider, pid)
                self.window(xid, pid, 'Chromium' if i%2 else 'ZockoStream',
                            b'WM_WINDOW_ROLE = "browser"\n_NET_WM_STATE = _NET_WM_STATE_HIDDEN, _NET_WM_STATE_SKIP_TASKBAR')
                # A deferred Openbox restack may omit the window from the first list.
                def delayed(*args, search=False):
                    if args[:2] == ('xprop', '-root'):
                        self.assertEqual(args[-2:], ('_NET_CLIENT_LIST_STACKING', '_NET_CLIENT_LIST'))
                        listing = b', '.join(hex(k).encode() for k in self.windows)
                        return b'_NET_CLIENT_LIST_STACKING: window id #\n_NET_CLIENT_LIST: window id # ' + listing
                    return self.x11(*args, search=search)
                with patch.object(stream_session, '_run', delayed):
                    row, = self.rows()
                    self.assertEqual((row['kind'], row['game']), ('stream', 'screen:'+provider))
                    self.assertNotIn('starting', row)
                    self.assertTrue(self.resume(row['id'])['ok'])
                    self.assertEqual(self.focused[-1], xid)
                    def close(target, *, close):
                        self.assertTrue(close)
                        self.assertEqual(target, str(xid))
                        del self.windows[xid]
                        (self.proc/str(pid)/'stat').unlink()
                    self.message.side_effect = close
                    self.assertTrue(self.end(row['id'])['ok'])
                    self.assertFalse(self.rows())
                    self.assertFalse(self.end(row['id'])['ok'])
        self.assertEqual(self.message.call_count, len(stream_session.PROVIDERS))

    def test_normal_chromium_and_stream_helpers_never_inherit_stream_actions(self):
        self.cloud()
        self.process(73, sid=72)
        self.window(111,73,'Helper')
        self.window(112,72,'Chromium', b'WM_WINDOW_ROLE = "pop-up"')
        self.window(113,72,'Chromium', b'WM_WINDOW_ROLE = "bubble"')
        self.window(114,72,'ZockoStream', b'_NET_WM_STATE = _NET_WM_STATE_SKIP_TASKBAR')
        self.window(115,72,'Chromium', b'WM_WINDOW_ROLE = "browser"')
        token = self.rows()[0]['id']
        # The exact same XID and PID no longer belong to a verified stream.
        for change in (b'--class=Chromium', b'--class=ZockoStream\0--type=renderer', b'--class=ZockoBrowser'):
            cmd = self.proc/'72'/'cmdline'
            original = cmd.read_bytes()
            cmd.write_bytes(original.replace(b'--class=ZockoStream', change))
            self.assertFalse(self.end(token)['ok'])
            self.assertFalse(self.rows())
            cmd.write_bytes(original)
        self.message.assert_not_called()

    def test_window_list_deduplication_order_and_invalid_results(self):
        with patch.object(stream_session, '_run') as read:
            read.return_value = (b'_NET_CLIENT_LIST_STACKING: window id # 0xa, 0x11\n'
                                 b'_NET_CLIENT_LIST: window id # 0x11, 0xa, 0x22')
            self.assertEqual(games._client_ids(), [17, 10, 34])
            read.return_value = b'_NET_CLIENT_LIST_STACKING: not found.\n_NET_CLIENT_LIST: window id # 0x11'
            self.assertEqual(games._client_ids(), [17])
            for output in (b'unknown', b'_NET_CLIENT_LIST: window id # 0x11, wrong',
                           b'_NET_CLIENT_LIST: window id # ' + b'0x1, '*128 + b'0x2'):
                read.return_value = output
                with self.assertRaises(OSError):
                    games._client_ids()

    def test_only_the_launch_profile_of_the_verified_window_is_exposed(self):
        argv = self.cloud()
        self.window(111,72,'ZockoStream')
        opts='--load-extension=/usr/share/zocko/web-keyboard'
        marker='--load-extension='+stream_router.MODES['direct']
        cmd=self.proc/'72'/'cmdline'
        for flags,mode in (([],None),([opts],'default'),([opts+',/usr/share/zocko/stream-direct-x'],'default'),
                           ([opts,marker],None),([opts+','+','.join(stream_router.MODES.values())],None),
                           ([opts,'--disable-extensions'],None),
                           *[([opts+','+path],key) for key,path in stream_router.MODES.items()]):
            params = [*argv[:-2],*flags,*argv[-2:],marker]
            cmd.write_bytes(('\0'.join(params)+'\0').encode())
            self.assertEqual(self.rows()[0].get('streamMode'),mode)
            self.assertNotIn('invalid',str(self.rows()))
            self.assertIsNone(stream_router.launch_mode(72,'screen:xbox'))
        self.assertIsNone(stream_router.launch_mode(72,'screen:unknown'))

    def test_closing_cloud_releases_game_despite_alive_chromium_and_download(self):
        argv = self.cloud()
        token = self.rows()[0]['id']
        self.window(111,72,'ZockoStream',b'_NET_WM_STATE = _NET_WM_STATE_HIDDEN')
        self.window(112,72,'ZockoStream',b'WM_WINDOW_ROLE = "pop-up"\n_NET_WM_STATE = _NET_WM_STATE_HIDDEN')
        self.assertNotIn('starting',self.rows()[0])
        self.assertTrue(self.resume(token)['ok'])
        self.message.side_effect = lambda *a, **kw: self.windows.pop(111)
        self.assertTrue(self.end(token)['closing'])
        self.message.assert_called_once_with('111',close=True)
        self.assertIn(112,self.windows)
        self.popup.assert_not_called()
        self.assertNotIn(argv[1], stream_router.STARTED)
        waiting, = self.rows()
        self.assertTrue(waiting['background'])
        self.assertNotIn('canStop',waiting)
        self.assertFalse(self.stop_stream(waiting['id'])['ok'])
        self.assertFalse(self.resume(token)['ok'])
        self.assertFalse(games.guard('screen:xbox'))
        self.assertFalse(games.guard(A))
        self.cloud('xbox',73)
        self.window(113,73,'ZockoStream')
        self.assertEqual(self.rows()[0]['game'],'screen:xbox')

    def test_delayed_cloud_close_unlocks_provider_when_last_window_disappears(self):
        argv = self.cloud()
        self.window(111,72,'ZockoStream')
        token = self.rows()[0]['id']
        with patch.object(games.time,'monotonic',side_effect=[1,3]):
            self.assertTrue(self.end(token)['closing'])
        self.assertIn(argv[1], stream_router.STARTED)
        self.windows.pop(111)
        self.assertTrue(self.rows()[0]['background'])
        (self.proc/'72/stat').unlink()
        self.assertEqual(self.rows(),[])
        self.assertNotIn(argv[1], stream_router.STARTED)

    def test_failed_stream_start_can_expire_without_window_or_signal(self):
        with patch.object(games.time, 'monotonic',return_value=1) as now:
            self.cloud()
            row = self.rows()[0]
            self.assertTrue(row['starting'])
            self.assertEqual(row['remaining'],15)
            now.return_value = 15
            self.assertEqual(self.rows()[0]['remaining'],1)
            with self.assertRaisesRegex(ValueError,'Beende zuerst'):
                games.guard(B)
            now.return_value = 16
            self.assertEqual(self.rows(),[])
            self.assertFalse(games.guard(B))
            self.window(113,72,'ZockoStream')
            self.assertNotEqual(row['id'],self.rows()[0]['id'])
            self.assertFalse(self.end(row['id'])['ok'])
            self.message.assert_not_called()

    def test_confirm_can_release_only_unmapped_cloud_start(self):
        argv = self.cloud()
        token = self.rows()[0]['id']
        self.assertFalse(games.request({'action':'session-end','id':token})['ok'])
        self.assertTrue(self.end(token)['released'])
        self.assertNotIn(argv[1], stream_router.STARTED)
        self.assertFalse(games.guard(A))
        self.start()
        self.assertFalse(self.end(self.rows()[0]['id'])['ok'])
        self.assertTrue(self.rows()[0]['starting'])
        self.message.assert_not_called()

    def test_multiple_provider_windows_require_individual_confirmations(self):
        self.cloud()
        for xid in (111,112):
            self.window(xid,72,'ZockoStream')
        token = self.rows()[0]['id']
        self.message.side_effect = lambda xid, **kw: self.windows.pop(int(xid))
        self.assertIn('einzeln',self.end(token)['error'])
        self.assertEqual(self.message.call_count,1)
        other, = self.rows()
        self.assertNotIn('closing',other)
        self.assertNotEqual(token, other['id'])
        self.assertFalse(self.end(token)['ok'])
        self.assertTrue(self.end(other['id'])['closing'])
        (self.proc/'72/stat').unlink()
        self.assertEqual(self.rows(),[])
        self.assertEqual(self.message.call_count,2)

    def test_xbox_replacing_window_cannot_reuse_confirm_or_close_popup(self):
        self.cloud('xbox')
        self.window(111,72,'ZockoStream')
        token, = self.rows()
        self.window(112,72,'ZockoStream')
        self.assertFalse(self.end(token['id'])['ok'])
        other, = self.rows()
        self.assertFalse(self.stop(other['id'])['ok'])
        self.message.assert_not_called()
        self.window(113,72,'ZockoStream',b'WM_WINDOW_ROLE = "pop-up"')
        self.message.side_effect = lambda *a, **kw: self.windows.pop(112)
        self.assertIn('einzeln',self.end(other['id'])['error'])
        self.message.assert_called_once_with('112',close=True)
        self.assertEqual(set(self.windows),{111,113})

    def test_xbox_read_error_cannot_confirm_cleanup(self):
        argv = self.cloud('xbox')
        self.window(111,72,'ZockoStream')
        token, = self.rows()
        self.message.side_effect = lambda *a, **kw: self.windows.update({111:b''})
        self.assertFalse(self.end(token['id'])['ok'])
        self.assertIn(argv[1], stream_router.STARTED)
        self.windows.clear()
        self.assertTrue(self.rows()[0]['background'])
        (self.proc/'72/stat').unlink()
        self.assertEqual(self.rows(),[])
        self.assertNotIn(argv[1], stream_router.STARTED)

    def test_native_helper_must_exit_even_after_the_leader_and_window_are_gone(self):
        proc = self.start('zlocal:native:kipu')
        self.window(111,40,'ZockoKipu')
        token, = self.rows()
        identity = games._started['zlocal:native:kipu']
        games._native[identity] = proc
        self.process(45, sid=40)
        def finish(*args, **kwargs):
            self.windows.clear()
            (self.proc/'40/stat').unlink()
            proc.poll.return_value = 0
        self.message.side_effect = finish
        self.assertTrue(self.end(token['id'])['closing'])
        waiting, = self.rows()
        self.assertTrue(waiting['windowMissing'])
        self.assertFalse(self.stop(waiting['id'])['ok'])
        (self.proc/'45/stat').unlink()
        self.assertEqual(self.rows(),[])
        self.assertFalse(games._native or games._closing or games._stop_after)

    @unittest.skipUnless(hasattr(os, 'pidfd_open') and hasattr(signal, 'pidfd_send_signal'), 'Linux pidfd')
    def test_xbox_real_owned_process_waits_for_explicit_stop_and_protects_downloads(self):
        profile = stream_session.PROFILES / 'zocko-xbox'
        profile.mkdir()
        inbox = stream_session.PROFILES / 'Downloads'
        inbox.mkdir()
        # A harmless process, with the same isolated argv and session as the
        # kiosk. No real browser, network connection or user files involved.
        args = ['/usr/bin/chromium','-c','import time;print("ready",flush=True);time.sleep(30)',
                '--user-data-dir='+str(profile),'--class=ZockoStream',
                '--profile-directory=Default','--disable-background-mode']
        with patch.object(games, 'PROC', Path('/proc')), \
                patch.multiple(stream_session, PROC=Path('/proc'), INBOX=inbox), \
                subprocess.Popen(args, executable=sys.executable, start_new_session=True,
                                 stdout=subprocess.PIPE) as proc:
            try:
                # Only expose an X11 window once the stand-in has started,
                # including on busy hosts that defer its first time slice.
                self.assertEqual(proc.stdout.readline(), b'ready\n')
                self.assertEqual(stream_session._owner(proc.pid), profile)
                lock = profile/'SingletonLock'
                lock.symlink_to('kiosk-'+str(proc.pid))
                games.register(proc, 'stream', 'screen:xbox')
                self.window(111,proc.pid,'ZockoStream')
                token, = self.rows()
                self.assertFalse(self.stop_stream(token['id'])['ok'])
                self.message.side_effect=lambda *a, **kw: self.windows.pop(111)
                result = self.end(token['id'])
                self.assertTrue(result.get('closing'), result)
                waiting, = self.rows()
                self.assertTrue(waiting['background'])
                self.assertNotIn('canStop',waiting)
                self.assertFalse(self.stop_stream(waiting['id'])['ok'])
                games._stop_after[next(iter(games._browsers))] = 0
                self.assertTrue(self.rows()[0]['canStop'])
                self.assertFalse(self.stop(waiting['id'])['ok'])
                self.window(112,proc.pid,'ZockoStream',b'WM_WINDOW_ROLE = "popup"\n_NET_WM_STATE = _NET_WM_STATE_HIDDEN')
                self.assertFalse(self.stop_stream(waiting['id'])['ok'])
                self.windows.clear()
                pending = inbox/'pending.crdownload'
                pending.touch()
                self.assertFalse(self.stop_stream(waiting['id'])['ok'])
                pending.unlink()
                lock.unlink()
                lock.symlink_to('kiosk-1')
                self.assertFalse(self.stop_stream(waiting['id'])['ok'])
                lock.unlink()
                lock.symlink_to('kiosk-'+str(proc.pid))
                self.assertIsNone(proc.poll())
                self.assertTrue(self.stop_stream(waiting['id'])['ok'])
                self.assertEqual(proc.poll(),-signal.SIGTERM)
                self.assertFalse(games._browsers or games._stop_after)
                self.assertEqual(self.rows(),[])
            finally:
                if proc.poll() is None:
                    proc.terminate()

    def test_xbox_orphan_login_needs_its_own_explicit_confirmation(self):
        argv = self.cloud('xbox')
        self.window(111,72,'ZockoStream',b'WM_WINDOW_ROLE = "browser"')
        self.window(112,72,'ZockoStream',b'WM_WINDOW_ROLE = "pop-up"')
        self.window(113,72,'ZockoStream',b'WM_WINDOW_ROLE = "bubble"')
        self.window(114,72,'ZockoStream',b'WM_WINDOW_ROLE = "popup"\n_NET_WM_STATE = _NET_WM_STATE_HIDDEN')
        self.message.side_effect = lambda *a, **kw: self.windows.pop(111)
        def verify(xid, pid, *, close=False):
            self.assertEqual((xid,pid),(112,72))
            if 111 in self.windows:
                return False
            if close:
                self.windows.pop(xid)
            return True
        self.popup.side_effect = verify
        token, = self.rows()
        self.assertIn('einzeln',self.end(token['id'])['error'])
        self.assertIn(argv[1], stream_router.STARTED)
        popup, = self.rows()
        self.assertTrue(popup['popup'])
        self.assertNotEqual(token['id'], popup['id'])
        self.assertFalse(self.end(popup['id'])['ok'])
        self.assertFalse(self.end(token['id'])['ok'])
        self.assertTrue(self.resume(popup['id'])['ok'])
        self.fullscreen.assert_not_called()
        self.assertTrue(games.request({'action':'session-end','id':popup['id'],'confirm':'close-popup'})['closing'])
        self.message.assert_called_once_with('111',close=True)
        self.assertEqual(set(self.windows),{113,114})
        self.assertNotIn(argv[1], stream_router.STARTED)
        self.assertTrue(self.rows()[0]['background'])
        (self.proc/'72/stat').unlink()
        self.assertEqual(self.rows(),[])

    @unittest.skipUnless(hasattr(os, 'pidfd_open') and hasattr(signal, 'pidfd_send_signal'), 'Linux pidfd')
    def test_explicit_stop_only_for_own_verified_native_child_after_grace(self):
        # Two real, isolated sleep processes. Only one belongs to the game.
        with patch.object(games, 'PROC', Path('/proc')), \
                subprocess.Popen(['/bin/sleep','30'], start_new_session=True) as proc, \
                subprocess.Popen(['/bin/sleep','30'], start_new_session=True) as other:
            try:
                games.register(proc, 'local', 'zlocal:native:kipu')
                self.window(10,proc.pid,'ZockoKipu')
                token, = self.rows()
                self.assertFalse(self.stop(token['id'])['ok'])
                self.message.side_effect = lambda *a, **kw: self.windows.pop(10)
                with patch.object(games.time,'monotonic',side_effect=[1,1,3]):
                    self.assertTrue(self.end(token['id'])['closing'])
                with patch.object(games.time,'monotonic',return_value=15):
                    waiting, = self.rows()
                    self.assertTrue(waiting['windowMissing'])
                    self.assertNotIn('canStop',waiting)
                    self.assertFalse(self.stop(waiting['id'])['ok'])
                ready, = self.rows()
                self.assertTrue(ready['canStop'])
                self.assertFalse(self.stop(token['id'])['ok'])
                self.window(11,proc.pid,'ZockoKipu',b'WM_TRANSIENT_FOR: window id # 0xa')
                self.assertFalse(self.stop(ready['id'])['ok'])
                self.windows.clear()
                self.assertIsNone(proc.poll())
                self.assertTrue(self.stop(ready['id'])['ok'])
                self.assertEqual(proc.poll(),-signal.SIGTERM)
                self.assertIsNone(other.poll())
                self.assertFalse(self.stop(ready['id'])['ok'])
                self.assertFalse(games.guard(A))
                self.assertEqual(self.rows(),[])
                self.assertFalse(games._native or games._stop_after)
            finally:
                for child in (proc, other):
                    if child.poll() is None:
                        child.terminate()

    def test_browser_profiles_and_cloud_are_separate(self):
        root = stream_session.PROFILES
        for pid, scope, app in [(51,'luna','ZockoStream'), (52,'web','ZockoBrowser'), (53,'xbox','ZockoStream')]:
            self.process(pid)
            self.window(pid+10,pid,app)
            args = ['chromium','--user-data-dir='+str(root/('zocko-'+scope)),'--class='+app,'--','https://private']
            if scope=='xbox':
                args.insert(1,'--type=renderer')
            (self.proc/str(pid)/'cmdline').write_bytes(('\0'.join(args)+'\0').encode())
        with patch.object(web_navigation,'profile',return_value='web'):
            rows=self.rows()
            self.assertEqual([(x['kind'],x['game']) for x in rows],[('web','browser'),('stream','screen:luna')])
            self.assertFalse(self.end(rows[0]['id'])['ok'])
            self.assertFalse(self.stop(rows[0]['id'])['ok'])
            self.message.assert_not_called()
            self.assertTrue(games.guard('screen:luna'))
            with self.assertRaisesRegex(ValueError,'Beende zuerst'):
                games.guard('screen:xbox')
            del self.windows[61]
            self.assertFalse(games.guard(A))
            self.assertTrue(self.resume(rows[0]['id'])['ok'])
            self.assertTrue(zocko_os.request({'action':'web-resume'})['ok'])
            self.assertEqual(self.focused[-1],62)
            self.window(62,52,'ZockoBrowser',flags=b'WM_WINDOW_ROLE = "pop-up"')
            self.assertFalse(zocko_os.request({'action':'web-resume'})['ok'])
        with patch.object(web_navigation,'profile',return_value='catalog'):
            self.window(62,52,'ZockoCatalog')
            self.assertFalse(zocko_os.request({'action':'web-resume'})['ok'])
            self.assertFalse(games.guard(B))
            self.assertEqual(self.rows()[0]['kind'],'web')

    def test_steam_client_menu_not_game_and_game_boot_grace(self):
        self.start('app_steam', pid=63)
        self.window(12,63,'steam')
        self.assertEqual(self.rows(), [])
        self.assertFalse(games.guard(A))
        games.pending('steam:730')
        with self.assertRaisesRegex(ValueError,'Beende zuerst'):
            games.guard(A)
        self.window(16,63,'steam_app_730')
        self.assertTrue(games.guard('steam:730'))
        self.assertEqual(self.focused,[16])
        self.assertNotIn('starting',self.rows()[0])
        del self.windows[16]
        self.assertFalse(games.guard(A))

    def test_arm_steam_uses_guest_pid_only_in_its_own_sandbox(self):
        client = self.process(310)
        client.poll.return_value = None
        with patch.object(os, 'uname') as platform:
            platform.return_value.machine = 'aarch64'
            games.remember_steam(client)
        self.window(70, 42, 'steam_app_730')
        # A host process with the same PID and an unrelated namespace must
        # never be mistaken for Steam's game, even under the same user.
        self.process(42)
        self.process(313, sid=90)
        (self.proc/'313/status').write_text('NSpid:\t313\t42\n')
        self.assertEqual(self.rows(), [])
        self.process(314, sid=310)
        (self.proc/'314/status').write_text('NSpid:\t314\t42\n')
        games.pending('steam:730')
        row, = self.rows()
        self.assertNotIn('starting', row)
        self.assertEqual(row['game'], 'steam:730')
        self.assertEqual(games._window(70).pid, 314)
        self.assertTrue(self.resume(row['id'])['ok'])
        self.assertEqual(self.focused, [70])
        self.process(315, sid=310)
        (self.proc/'315/status').write_text('NSpid:\t315\t98\t42\n')
        self.assertFalse(self.end(row['id'])['ok'])
        self.message.assert_not_called()
        (self.proc/'315/status').unlink()
        client.poll.return_value = 0
        self.assertEqual(self.rows(), [])


class SteamLifetime(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.marker = root/'os-id'
        self.marker.touch()
        self.enterContext(patch.object(zocko_os, 'OS_ID', self.marker))
        self.enterContext(patch('game_graphics._mode', return_value='off'))
        self.enterContext(patch.object(os, 'uname')).return_value.machine = 'aarch64'
        with patch.object(arm_steam, 'status', return_value={'ready': True, 'fex': False}), \
                patch.object(arm_steam, 'local', side_effect=lambda name, *args: root/name):
            self.client = arm_steam.client()
        self.assertIn('--die-with-parent', self.client)

    def test_request_can_end_while_steam_owner_waits_and_keeps_update_lock(self):
        for suffix in (['-bigpicture'], ['steam://store/42'], ['-applaunch', '42']):
            with self.subTest(suffix=suffix):
                started, waited = [], []
                waiting, finish = threading.Event(), threading.Event()
                proc = Mock()

                def wait():
                    waited.append(threading.current_thread())
                    waiting.set()
                    finish.wait(5)
                    return 0

                def spawn(argv, **kwargs):
                    started.append(threading.current_thread())
                    self.assertTrue(kwargs['start_new_session'])
                    self.assertIn('--die-with-parent', argv)
                    self.assertIn('/home/zocko/.local/share/Steam/steamrtarm64/steam', argv)
                    return proc

                proc.wait.side_effect = wait
                with patch.object(subprocess, 'Popen', side_effect=spawn), self.marker.open('rb') as update:
                    try:
                        with ThreadPoolExecutor(max_workers=1) as requests:
                            handler = requests.submit(threading.current_thread).result()
                            launched = requests.submit(zocko_os.launch_native, self.client + suffix).result(timeout=2)
                        self.assertIs(launched, proc)
                        self.assertTrue(waiting.wait(2))
                        self.assertEqual(started, waited)
                        self.assertIsNot(started[0], handler)
                        self.assertTrue(started[0].is_alive())
                        with self.assertRaises(BlockingIOError):
                            fcntl.flock(update, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    finally:
                        finish.set()
                        for owner in set(started + waited):
                            owner.join(2)
                    fcntl.flock(update, fcntl.LOCK_EX | fcntl.LOCK_NB)

    def test_spawn_error_propagates_and_unlocks_without_changing_other_launches(self):
        caller = threading.current_thread()
        started = []

        def fail(*args, **kwargs):
            started.append(threading.current_thread())
            raise OSError('spawn failed')

        with patch.object(subprocess, 'Popen', side_effect=fail):
            for args in (self.client, ['/usr/bin/bwrap', '--die-with-parent', '--', '/bin/true'], ['chromium']):
                with self.assertRaisesRegex(OSError, 'spawn failed'):
                    zocko_os.launch_native(args)
                self.assertEqual(started[-1] is caller, args is not self.client)
                with self.marker.open('rb') as update:
                    fcntl.flock(update, fcntl.LOCK_EX | fcntl.LOCK_NB)


if __name__ == '__main__':
    unittest.main()
