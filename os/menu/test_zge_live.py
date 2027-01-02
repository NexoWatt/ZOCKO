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

    def test_fresh_kipu_default_is_guarded_without_asking_for_a_benchmark(self):
        selection=driver.STORE/'selection'
        selection.unlink()
        unsupported=dict(self.env,SDL_VIDEO_EGL_DRIVER='custom')
        self.assertFalse(driver.prepare(unsupported,self.kipu))
        self.assertNotIn('ZGE_DRIVER',unsupported)
        self.assertFalse(selection.exists())
        env=dict(self.env)
        self.assertTrue(driver.prepare(env,self.kipu))
        self.assertEqual(env['SDL_VIDEO_EGL_DRIVER'],str(driver.SDL_EGL))
        self.assertEqual(env['ZGE_OPT'],'1')
        driver._ended(env['ZGE_SESSION'],0)
        self.assertFalse(selection.exists())
        self.select('stock')
        env=dict(self.env)
        self.assertFalse(driver.prepare(env,self.kipu))
        self.assertEqual(env,self.env)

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
        self.assertEqual(self.env['ZGE_DRIVER'],'0.4.3')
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

    def aschorbit_pi(self):
        """Real launch checks with a temporary Pi runtime layout. Never execute the game."""
        from types import SimpleNamespace
        import aschorbit,game_graphics,stream_performance
        kiosk=SimpleNamespace(**vars(os))
        kiosk.getuid=kiosk.geteuid=lambda:1000
        kiosk.uname=lambda:SimpleNamespace(machine='aarch64')
        kiosk.environ=dict(HOME='/home/zocko',ZOCKO_SESSION='1',XDG_CURRENT_DESKTOP='ZOCKO')
        for module in (native_games,game_graphics,zocko_os,aschorbit):
            self.enterContext(patch.object(module,'os',kiosk))
        self.enterContext(patch.object(native_games,'HOME',self.home))
        self.enterContext(patch.object(stream_performance,'_v3d_available',return_value=True))
        self.enterContext(patch.object(zocko_os,'_zge_cache_options',return_value={}))
        runtime=self.home/'runtime'
        self.enterContext(patch.object(aschorbit,'RUNTIME',runtime))
        self.enterContext(patch.object(driver,'RETRO',runtime/'lib'))
        (runtime/'lib/dri').mkdir(parents=True)
        (runtime/'ld-app').touch(mode=0o700)
        (runtime/'50_mesa.json').touch()
        for name in (*aschorbit.REQUIRED,'dri/v3d_dri.so'):
            (runtime/'lib'/name).touch()
        session=self.enterContext(tempfile.TemporaryFile())
        session.write(aschorbit.MARKERS['aarch64'].encode('ascii'))
        session.flush()
        return session,native_games.STORE/'aarch64/aschorbit'

    def check_aschorbit(self,argv,env,title='ASCHORBIT'):
        self.select('zge')
        self.assertEqual(argv[argv.index('--resolution')+1],'1920x1080')
        self.assertEqual(argv[argv.index('--rendering-driver')+1],'opengl3_es')
        self.assertEqual(argv[-3:],['--','--zocko','--pi'])
        cmd,child=zocko_os._zge_prepare(tuple(argv),None,argv,env,[])
        self.assertEqual(cmd,argv)
        self.assertNotIn('ZGE_DRIVER',env)
        self.assertEqual((child['ZGE_DRIVER'],child['ZGE_OPT']),('0.4.3','1'))
        self.assertEqual(child['LD_LIBRARY_PATH'],f'{driver.GODOT_EGL.parent}:{driver.BUNDLE}:{driver.RETRO}')
        self.assertEqual(child['LIBGL_DRIVERS_PATH'],str(driver.BUNDLE/'dri'))
        self.assertEqual(child['ZOCKO_ORBIT_SESSION'],env['ZOCKO_ORBIT_SESSION'])
        # Only the Pi launch needs UID 1000. The report directory belongs to
        # the real test runner, whose UID may differ on hosted Linux workers.
        with patch.object(live,'os',native_games.os):
            s=live._current=live.create(tuple(cmd),child,None)
        self.assertEqual((s.title,s.sdl,s.requested),(title,False,True))
        s.feed(b'ZGE 0.3.0 v3d opt=1\nZGE-EGL api=GLES\nZGE-EGL active opt=1\n'
               b'ZGE-EGL fps=59.5\nZGE-EGL p95=17.2\n')
        s.confirm({str(driver.GODOT_EGL),str(driver.BUNDLE/'libgallium-25.0.7.so')})
        live.LIVE.unlink(missing_ok=True)
        s.report(10,20,s.p95_sample)
        data=json.loads(live.LIVE.read_text())
        self.assertEqual((data['driver'],data['api'],data['fps'],data['p95_ms']),('zge','GLES',59.5,17.2))
        driver._ended(s.token,0)

    def test_live_report_requires_directory_owner(self):
        from types import SimpleNamespace
        other=SimpleNamespace(geteuid=lambda:self.home.stat().st_uid+1)
        with patch.object(live,'os',other):
            live._publish({'state':'active'})
        self.assertFalse(live.LIVE.exists())

    def test_aschorbit_legacy_installed_and_portable(self):
        from contextlib import ExitStack,nullcontext
        import aschorbit
        session,installed=self.aschorbit_pi()
        for root in (installed,aschorbit.PORTABLE):
            with self.subTest(root=root),ExitStack() as stack:
                stack.enter_context(patch.object(native_games,'_premium_access',return_value=True))
                stack.enter_context(patch.object(aschorbit,'_volatile',return_value=nullcontext(root)))
                valid=stack.enter_context(patch.object(aschorbit,'valid',return_value=True))
                argv=aschorbit.command(root,'aarch64')
                env=aschorbit.launch_environment(argv,session,stack)
                valid.assert_called_once_with(root,'aarch64',183,full=True)
                self.check_aschorbit(argv,env)

    def test_aschorbit_free_requires_the_authenticated_recipe(self):
        import aschorbit,studio_games as games
        session,legacy=self.aschorbit_pi()
        meta=dict(id='aschorbit-free',name='ASCHORBIT – Gratis',version='0.3.8',runtime='godot',
                  arch='aarch64',entry='ASCHORBIT',access='free',channel='release')
        root=legacy.parent/games.slug(meta)
        argv=games.command(root,meta)
        env=dict(aschorbit.godot_environment(session,'aarch64',self.home),
                 ZOCKO_GAME_ID=meta['id'],ZOCKO_GAME_VERSION=meta['version'])
        self.assertFalse(driver.prepare(dict(env),argv))
        with patch.object(live,'os',native_games.os):
            self.assertIsNone(live.create(argv,env,'native:zg-aschorbit-free'))
        with patch.object(games,'installed',return_value=games.Item('',meta,b'')):
            self.assertFalse(driver.prepare(dict(env,ZOCKO_GAME_ID='aschorbit'),argv))
            self.assertFalse(driver.prepare(dict(env,ZOCKO_GAME_VERSION='0.3.4'),argv))
            self.assertFalse(driver.prepare(dict(env),argv+['--extra']))
            self.assertEqual(driver._godot_game(env,argv),'zg-aschorbit-free')
            self.check_aschorbit(argv,env,meta['name'])

    def check_signed_pi_install_and_launch(self,archive,game_id,version,title,*,free):
        from contextlib import nullcontext
        import premium_service,shutil,studio_games as games,zipfile
        # Match the actual launcher's home-relative game store, including
        # executables that are not named ASCHORBIT.
        self.enterContext(patch.object(zocko_os,'_ZGE_HOME',self.home))
        self.enterContext(patch.object(native_games,'STORE',self.home/'.local/share/zocko-native'))
        session,legacy=self.aschorbit_pi()
        native_games.os.environ['HOME']=str(self.home)
        key='zg-'+game_id if free else game_id
        root=legacy.parent/key
        usb=self.home/'ROMs'
        name='KARDYRON-1.0.1-Pi5.zgame' if game_id=='kardyron' else f'{game_id}-aarch64.zgame'
        package=usb/'ZOCKO-Spiele'/name
        package.parent.mkdir(parents=True)
        with zipfile.ZipFile(archive) as z, \
                z.open('ROMs/ZOCKO-Spiele/'+package.name) as src,package.open('xb') as dest:
            shutil.copyfileobj(src,dest)
        access=dict(ok=True,active=not free,developer=not free)
        self.enterContext(patch.object(premium_service,'handle',return_value=access))
        fd=os.open(usb,games.downloads.DIR)
        self.addCleanup(os.close,fd)
        with patch.object(games.usb_games,'_mounted',side_effect=lambda:nullcontext((fd,None))):
            catalogue,errors=games.catalogue(root.parent,'aarch64',native_games.GAMES,native_games.Game)
            self.assertFalse(errors)
            product=catalogue[key].distribution
            self.assertEqual(product.VERSION,version)
            if free:
                self.assertEqual((product.meta['name'],product.meta['access'],product.meta['channel']),
                                 (title,'free','release'))
            root.mkdir(parents=True)
            product.install(self.home,root,'aarch64',lambda:None,lambda *_:None)
        argv=games.command(root,games.installed(root,'aarch64').meta)
        local,env=games.launch(argv,session)
        self.assertEqual((local,env['ZOCKO_GAME_ID'],env['ZOCKO_GAME_VERSION']),(root,game_id,version))
        if game_id=='kardyron':
            self.assertEqual(argv[argv.index('--resolution')+1],'1920x1080')
            self.assertEqual(driver._target(argv,None,driver._godot_game(env,argv)),('native:'+key,('gles',),1080))
            self.assertNotIn('ZOCKO_KARDYRON_QUALITY',env)
            for enabled in (True,False):
                access['active']=enabled
                _,env=games.launch(argv,session)
                cmd,child=zocko_os._zge_prepare(tuple(argv),None,argv,env,[])
                self.assertEqual(child.get('ZOCKO_KARDYRON_QUALITY'),'1' if enabled else None)
                self.assertEqual(child['ZGE_DRIVER'],'0.4.3')
                with patch.object(live,'os',native_games.os):
                    observer=live.create(tuple(cmd),child,None)
                self.assertEqual(observer.title,title)
                driver._ended(observer.token,0)
            return
        self.assertEqual(driver._target(argv,None,driver._godot_game(env,argv)),('native:'+key,('gles',),1080))
        self.check_aschorbit(argv,env,title)

    @unittest.skipUnless(os.getenv('ZOCKO_KARDYRON_FREE_ZIP'),'Separate KARDYRON 1.0.1 package not provided')
    def test_kardyron_free_signed_pi_install_and_launch(self):
        self.check_signed_pi_install_and_launch(os.environ['ZOCKO_KARDYRON_FREE_ZIP'],
                                               'kardyron','1.0.1','KARDYRON',free=True)

    @unittest.skipUnless(os.getenv('ZOCKO_ASCHORBIT_ZIP'),'Private ASCHORBIT 0.3.4 package not provided')
    def test_aschorbit_signed_pi_install_and_launch(self):
        self.check_signed_pi_install_and_launch(os.environ['ZOCKO_ASCHORBIT_ZIP'],
                                               'aschorbit','0.3.4','ASCHORBIT',free=False)

    @unittest.skipUnless(os.getenv('ZOCKO_ASCHORBIT_FREE_ZIP'),'Private ASCHORBIT Gratis package not provided')
    def test_aschorbit_free_signed_pi_install_and_launch(self):
        self.check_signed_pi_install_and_launch(os.environ['ZOCKO_ASCHORBIT_FREE_ZIP'],
                                               'aschorbit-free','0.3.8','ASCHORBIT – Gratis',free=True)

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
            s=live.Session('KARDYRON',dict(ZGE_DRIVER='0.4.3',ZGE_OPT=str(int(mode=='zge'))))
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

    def test_p95_requires_correct_egl_and_mesa(self):
        mesa=str(driver.BUNDLE/'libgallium-25.0.7.so')
        s=live._current=live.Session('KARDYRON',dict(ZGE_DRIVER=driver.VERSION,ZGE_OPT='1'))
        s.feed(b'ZGE 0.3.0 v3d opt=1\n')
        s.confirm({mesa})
        self.assertEqual(s.driver,'zge')
        s.feed(b'ZGE-EGL api=OpenGL\nZGE-EGL active opt=1\nZGE-EGL fps=60.0\nZGE-EGL p9')
        s.feed(b'5=16.7\r\nZGE-EGL pea')
        s.feed(b'k=43.6\r\n')
        for path,expected in [(str(driver.SDL_EGL),None),('/tmp/libEGL.so.1',None),
                              (str(driver.GODOT_EGL),16.7)]:
            s.confirm({mesa,path})
            s.report(10,20,s.peak_sample)
            data=json.loads(live.LIVE.read_text())
            self.assertEqual(data['p95_ms'],expected)
            self.assertEqual(data['peak_ms'],43.6 if expected is not None else None)
        s.feed(b'ZGE 0.3.0 v3dv opt=1\nZGE-EGL p95=42.2\nZGE-EGL peak=98.6\n')
        s.confirm({str(driver.GODOT_EGL),str(driver.BUNDLE/'libvulkan_broadcom.so')})
        self.assertEqual((s.driver,s.api),('zge','Vulkan'))
        self.assertIsNone(s.p95_ms)
        self.assertIsNone(s.peak_ms)

    def test_peak_age_is_independent_of_fps_and_p95(self):
        s=live._current=live.Session('Kipu & Taro',dict(self.env,ZGE_DRIVER=driver.VERSION,
                                                     SDL_VIDEO_EGL_DRIVER=str(driver.SDL_EGL)))
        def display(now,ended=False):
            s.report(10,20,now,ended)
            data=json.loads(live.LIVE.read_text())
            return data['fps'],data['p95_ms'],data['peak_ms']
        s.feed(b'ZGE-EGL active opt=1\n')
        with patch.object(live.time,'monotonic',return_value=s.created+2):
            s.feed(b'ZGE-EGL peak=70.0\n')
        self.assertEqual(display(s.created+2),(None,None,None))
        s.confirm({str(driver.SDL_EGL)})
        with patch.object(live.time,'monotonic',return_value=s.created+3):
            s.feed(b'ZGE-EGL fps=59.4\nZGE-EGL p95=16.7\n')
        self.assertEqual(display(s.created+1),(None,None,None))
        self.assertEqual(display(s.created+4.4),(59.4,16.7,70.0))
        self.assertEqual(display(s.created+4.5),(59.4,16.7,None))
        self.assertEqual(display(s.created+4.4,True),(None,None,None))
        s.feed(b'ZGE-EGL api=OpenGL\nZGE-EGL active opt=0\n')
        self.assertIsNone(s.peak_ms)
        s.confirm({str(driver.SDL_EGL)})
        s.feed(b'ZGE-EGL peak=21.4\n')
        self.assertEqual(display(s.peak_sample),(None,None,21.4))
        s.feed(b'EGL_CONTEXT_LOST\n')
        self.assertEqual(display(s.peak_sample),(None,None,None))

    def test_p95_sample_age_context_and_failures(self):
        s=live._current=live.Session('Kipu & Taro',dict(self.env,ZGE_DRIVER=driver.VERSION,
                                                     SDL_VIDEO_EGL_DRIVER=str(driver.SDL_EGL)))
        def display(now,ended=False):
            s.report(10,20,now,ended)
            data=json.loads(live.LIVE.read_text())
            return data['fps'],data['p95_ms']
        s.feed(b'ZGE-EGL active opt=1\n')
        s.confirm({str(driver.SDL_EGL)})
        with patch.object(live.time,'monotonic',return_value=s.created+2):
            s.feed(b'ZGE-EGL p95=16.7\n')
        with patch.object(live.time,'monotonic',return_value=s.created+3):
            s.feed(b'ZGE-EGL fps=59.1\n')
        self.assertEqual(display(s.created+1),(None,None))
        self.assertEqual(display(s.created+4.4),(59.1,16.7))
        self.assertEqual(display(s.p95_sample+2.5),(59.1,None))
        self.assertEqual(display(s.created+6),(None,None))
        s.feed(b'ZGE-EGL api=GLES\nZGE-EGL active opt=1\n')
        self.assertEqual(s.driver,'zge')
        self.assertFalse(s.egl_verified)
        s.feed(b'ZGE-EGL p95=12.8\n')
        self.assertEqual(display(s.p95_sample),(None,None))
        s.confirm({str(driver.SDL_EGL)})
        self.assertEqual(display(s.p95_sample),(None,12.8))
        s.feed(b'ZGE-EGL api=GLES\n')
        self.assertEqual(display(s.created+4.4),(None,None))
        s.feed(b'ZGE-EGL active opt=0\n')
        s.confirm({str(driver.SDL_EGL)})
        self.assertEqual(display(s.created+4.4),(None,None))
        s.feed(b'ZGE-EGL p95=12.4\n')
        self.assertEqual(display(s.p95_sample),(None,12.4))
        self.assertEqual(display(s.p95_sample,True),(None,None))
        s.feed(b'EGL_CONTEXT_LOST\n')
        self.assertEqual(display(s.p95_sample),(None,None))

    def test_p95_and_peak_strict_bounds(self):
        s=live.Session('Kipu & Taro',self.env)
        s.feed(b'ZGE-EGL p95=16.6\nZGE-EGL peak=43.6\nZGE-EGL active opt=1\n')
        for bad in (b'NaN',b'-1.0',b'0.0',b'60000.1',b'100000.0',b'12',b'12.34',b'1e1',b'.1',b'1.2 '):
            s.feed(b'ZGE-EGL p95='+bad+b'\nZGE-EGL peak='+bad+b'\n')
            self.assertEqual((s.p95_ms,s.peak_ms),(None,None))
        for value in (b'0.1',b'60000.0'):
            s.feed(b'ZGE-EGL p95='+value+b'\nZGE-EGL peak='+value+b'\n')
            self.assertEqual((s.p95_ms,s.peak_ms),(float(value),float(value)))
        s.feed(b'ZGE-EGL active opt=1\n')
        self.assertEqual((s.p95_ms,s.peak_ms),(None,None))

    def test_scan_backoff_and_hud_share_startup_deadline(self):
        # A floating-point subtraction here used to give 7.999999999999972.
        with patch.object(live.time,'monotonic',return_value=250.00001):
            s=live._current=live.Session('RetroArch',{})
        deadline=s.created+8
        s.report(5,20,deadline-.001)
        self.assertEqual(json.loads(live.LIVE.read_text())['state'],'starting')
        s.report(5,20,deadline)
        self.assertEqual(json.loads(live.LIVE.read_text())['state'],'active')
        with patch.object(live,'_libraries',return_value=set()) as maps:
            for i in range(60):
                s.probe(5,s.created+i)
            self.assertEqual(maps.call_count,19)
            self.assertEqual(s.next_scan,s.created+63)

    def test_maps_scan_backoff_and_late_detection(self):
        stock=live.Session('RetroArch',{})
        with patch.object(live,'_libraries',return_value=set()) as maps:
            for i in range(60):
                stock.probe(5,stock.created+i)
            self.assertEqual(maps.call_count,19)  # 0..7, then 8, 13, ... 58
            maps.return_value={'/usr/lib/libgallium-25.1.0.so'}
            stock.probe(5,stock.created+63)
            stock.probe(5,stock.created+90)
            self.assertEqual((stock.driver,maps.call_count),('stock',20))
            s=live.Session('KARDYRON',dict(ZGE_DRIVER=driver.VERSION,ZGE_OPT='1'))
            for i in range(60):
                s.probe(6,s.created+i)
            self.assertEqual(maps.call_count,20)
            s.feed(b'ZGE 0.3.0 v3d opt=1\n')
            maps.return_value={str(driver.BUNDLE/'libgallium-25.0.7.so')}
            s.probe(6,s.created+60)
            self.assertEqual((s.driver,s.egl_verified),('zge',False))
            s.feed(b'ZGE-EGL active opt=1\n')
            maps.return_value.add(str(driver.GODOT_EGL))
            s.probe(6,s.created+61)
            s.probe(6,s.created+90)
            self.assertEqual((s.egl_verified,maps.call_count),(True,22))


if __name__=='__main__':
    unittest.main()
