"""Simulate Pi launch recipes, then exercise the observer against a real child."""
from pathlib import Path
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2]
sys.path.extend(str(ROOT/p) for p in ('linux','os/steam','os'))
import game_sessions
import native_games
import video_driver as driver
import zge_live as live
import zocko_os


class LiveTest(unittest.TestCase):
    def setUp(self):
        self.home=Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.multiple(driver,STORE=self.home/'driver',USER=os.getuid(),
            supported=lambda:True,available=lambda:True,_eligible_egl=lambda path:True))
        self.enterContext(patch.multiple(native_games,STORE=self.home/'library'))
        self.enterContext(patch.multiple(live,LIVE=self.home/'live.json',_current=None,_last=''))
        self.enterContext(patch.object(game_sessions,'USER',os.getuid()))
        self.kipu=native_games._argv(native_games.KIPU,native_games.STORE/'aarch64/kipu')
        self.env={'ZOCKO_SESSION':'1','SDL_APP_ID':'ZockoKipu'}
        if os.getuid()==0:
            # Simulate the kiosk identity only for the in-memory fixture.
            from types import SimpleNamespace
            fake=SimpleNamespace(**vars(os))
            fake.getuid=fake.geteuid=lambda:1000
            fake.fstat=lambda fd:os.stat_result((*os.fstat(fd)[:4],1000,*os.fstat(fd)[5:]))
            self.enterContext(patch.multiple(driver,USER=1000,os=fake))
        self.select('zge')

    def select(self,mode):
        self.assertTrue(driver.request(dict(action='video-driver-select',mode=mode))['ok'])

    def test_exact_kipu_sdl_only(self):
        for args in (self.kipu+['anything'],['/tmp/Spielen.sh']):
            env=dict(self.env)
            driver.prepare(env,args)
            self.assertEqual(env,self.env)
        for override in ('SDL_EGL_LIBRARY','SDL_VIDEO_EGL_DRIVER','SDL_OPENGL_LIBRARY','LD_PRELOAD'):
            env=dict(self.env,**{override:'other'})
            driver.prepare(env,self.kipu)
            self.assertNotIn('ZGE_DRIVER',env)
        self.assertTrue(driver.prepare(self.env,self.kipu))
        self.assertEqual(self.env['SDL_VIDEO_EGL_DRIVER'],str(driver.SDL_EGL))
        self.assertEqual(self.env['SDL_EGL_LIBRARY'],str(driver.SDL_EGL))
        self.assertEqual(self.env['ZGE_DRIVER'],'0.4.0')
        for k in ('LD_LIBRARY_PATH','LD_PRELOAD','LIBGL_DRIVERS_PATH','VK_DRIVER_FILES'):
            self.assertNotIn(k,self.env)

    def test_actual_launcher_monitor_from_tuple_recipe(self):
        from types import SimpleNamespace
        kiosk=SimpleNamespace(**vars(os))
        kiosk.uname=lambda:SimpleNamespace(machine='aarch64')
        kiosk.getuid=kiosk.geteuid=lambda:1000
        import game_graphics,stream_performance
        with patch.multiple(zocko_os,os=kiosk),patch.multiple(live,os=kiosk),patch.object(game_graphics,'os',kiosk), \
             patch.object(native_games,'os',kiosk),patch.object(stream_performance,'_v3d_available',return_value=True), \
             patch.object(zocko_os,'_zge_cache_options',return_value={}):
            env=dict(self.env, HOME='/home/zocko')
            cmd,child=zocko_os._zge_prepare(tuple(self.kipu),None,self.kipu,env,[])
            self.assertNotIn('ZGE_DRIVER',env)
            self.assertEqual(child['ZGE_OPT'],'1')
            session=live.create(tuple(cmd),child,None)
            self.assertTrue(session.sdl and session.requested)
            self.assertIn('Kipu & Taro',session.title)

    def test_catalogue_ports_not_random_commands(self):
        choices=[]
        for key,game in native_games.GAMES.items():
            argv=native_games._argv(game,native_games.STORE/'aarch64'/key)
            if driver._sdl_game({},argv):
                self.assertEqual(game.executable,'love')
                self.assertIsNone(driver._sdl_game({},argv+['wrong']))
                choices.append(key)
        self.assertIn('mrrescue',choices)
        self.assertIn('maxdownforce',choices)
        self.assertGreater(len(choices),10)

    def test_driver_requires_both_evidence_and_expected_path(self):
        for marker,library,api,mode in [
            (b'ZGE 0.3.0 v3d opt=1','libgallium-25.0.7.so','GLES','zge'),
            (b'ZGE 0.3.0 v3dv opt=0','libvulkan_broadcom.so','Vulkan','base')]:
            s=live.Session('KARDYRON',dict(ZGE_DRIVER='0.4.0',ZGE_OPT=str(int(mode=='zge'))))
            libs={str(driver.BUNDLE/library)}
            s.confirm(libs)
            self.assertEqual(s.driver,'unknown')
            s.feed(b'a'*65535+marker+b'\n')
            s.confirm(libs)
            self.assertEqual(s.driver,'unknown')
            s.feed(marker[:10])
            s.feed(marker[10:]+b'\n')
            s.confirm({'/tmp/'+library})
            self.assertEqual(s.driver,'unknown')
            s.confirm(libs)
            self.assertEqual((s.driver,s.api,s.fault),(mode,api,False))
            s.line(b'Vulkan failed: VK_ERROR_DEVICE_LOST')
            self.assertTrue(s.fault)

    def test_success_and_fatal_error_even_with_zero_exit(self):
        for fault in (False,True):
            self.select('zge')
            env=dict(self.env)
            driver.prepare(env,self.kipu)
            watcher=live.Session('Kipu & Taro',env)
            output='ZGE-EGL active opt=1\nZGE-EGL fps=58.6\n'
            if fault:
                output+='ZGE-EGL fault\n'
            command=[sys.executable,'-c',f'import sys,time;sys.stderr.write({output!r});sys.stderr.flush();time.sleep(1.7)']
            with patch.object(live,'_libraries',return_value={str(driver.SDL_EGL)}), \
                 subprocess.Popen(command,stderr=subprocess.PIPE,start_new_session=True) as child:
                live._current=watcher
                watcher.watch(child)
                self.assertEqual(child.returncode,0)
            end=json.loads(live.LIVE.read_text())
            self.assertEqual((end['state'],end['driver'],end['backend'],watcher.fps,end['fault']),
                             ('ended','zge','EGL',58.6,fault))
            self.assertEqual(driver.request(dict(action='video-driver-status'))['mode'],'stock' if fault else 'zge')
            self.assertIn('Kipu & Taro',live.summary())

    def test_stock_stale_and_replaced(self):
        s=live.Session('RetroArch',{})
        s.confirm({'/usr/lib/libgallium-25.1.0.so'})
        self.assertEqual(s.driver,'stock')
        self.assertEqual(live.summary(),'')
        live._current=s
        s.egl=False
        s.sample=time.monotonic()-10
        s.fps=60
        s.report(10,20,time.monotonic())
        self.assertIsNone(json.loads(live.LIVE.read_text())['fps'])
        live.Session('Old',{}).report(12,30,time.monotonic(),ended=True)
        self.assertIn('RetroArch',live.summary())


if __name__=='__main__':
    unittest.main()
