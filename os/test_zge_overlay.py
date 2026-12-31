"""Offline HUD state tests. Optional full GTK test on isolated Xvfb + Openbox."""
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).parent
sys.path[:0] = [str(ROOT / name) for name in ('bin', 'menu', 'zge/engine')]
import zge_overlay as hud


class Meter(unittest.TestCase):
    def setUp(self):
        self.live = Path(self.enterContext(tempfile.TemporaryDirectory())) / 'record'
        self.record = dict(pid=65, start=80, updated=5., state='active', driver='zge', fps=57.8, api='GLES')
        self.process = {65:(65,80), 66:(65,82), 67:(65,74), 68:(68,90)}.get

    def test_exact_boot_process_and_visible_window(self):
        self.live.write_text(json.dumps(self.record))
        data = hud.live(self.live, self.process, 6)
        self.assertEqual(data, self.record)
        for owner in (65, 66):
            self.assertTrue(hud.foreground(data, owner, self.process))
        for owner in (67, 68, 0, None):
            self.assertFalse(hud.foreground(data, owner, self.process))
        for now in (1, 11):
            self.assertIsNone(hud.live(self.live, self.process, now))
        self.assertIsNone(hud.live(self.live, lambda _: (65,81), 6))

    def test_no_stale_symlink_fifo_or_incomplete_state(self):
        for value in (None, {}, dict(self.record, state='ended'), dict(self.record, start='80'),
                      dict(self.record, updated=float('nan')), dict(self.record, title='X'*5000)):
            self.live.write_text(json.dumps(value))
            self.assertIsNone(hud.live(self.live,self.process,6))
        self.live.write_text(json.dumps(self.record))
        link = self.live.with_suffix('.lnk')
        link.symlink_to(self.live)
        self.assertIsNone(hud.live(link,self.process,6))
        self.live.chmod(0o666)
        self.assertIsNone(hud.live(self.live,self.process,6))
        self.live.unlink()
        os.mkfifo(self.live)
        self.assertIsNone(hud.live(self.live,self.process,6))

    def test_confirmed_egl_mesa_stock_base_and_fault(self):
        for fields,expected in ((dict(backend='EGL'),'ZGE 0.4.0 · EGL'),
                                (dict(backend='Mesa'),'ZGE 0.4.0'),
                                (dict(driver='base'),'ZGE · Basis'),
                                (dict(driver='stock'),'Werkstreiber'),
                                (dict(state='starting'),'Treiber wird geprüft'),
                                (dict(state='error'),'Grafikfehler'),
                                (dict(fault=True),'Grafikfehler'),
                                (dict(driver='unknown'),'Treiber unbestätigt')):
            self.assertEqual(hud.rows(dict(self.record, **fields),{},None,None)[0][0],expected)

    def test_live_values_and_no_invented_zeroes(self):
        def values(data,sample):
            return {k:v for k,v,_ in hud.rows(data,sample,None,None)}
        missing = values(dict(self.record,fps=None),{})
        self.assertEqual(missing['ZGE 0.4.0'],'— FPS')
        self.assertEqual(missing['Drosselung'],'Unbekannt')
        self.assertEqual(missing['RAM'],'—')
        self.assertEqual(missing['V3D'],'— MHz  ·  — %')
        sample = dict(arm_measured_mhz=2798, cpu_mhz=2800, v3d_mhz=1048, throttled=0x40000,
                      total_mib=8192, available_mib=6144)
        measured = values(self.record,sample)
        self.assertEqual(measured['ZGE 0.4.0'],'58 FPS')
        self.assertEqual(measured['CPU'],'2798 MHz  ·  — %')
        self.assertEqual(measured['V3D'],'1048 MHz  ·  — %')
        self.assertEqual(measured['RAM'],'2,0 / 8,0 GiB')
        self.assertEqual(measured['Drosselung'],'Keine')
        self.assertEqual(values(self.record,dict(sample,throttled=4))['Drosselung'],'Aktiv')
        self.assertEqual(values(self.record,dict(sample,throttled=1))['Drosselung'],'Unterspannung')
        self.assertEqual(hud.usage((100,5),(120,10)),75)
        self.assertIsNone(hud.usage(None,(120,10)))
        self.assertIsNone(hud.usage((20,5),(10,0)))

    def test_driver_writer_to_hud_egl_and_mesa(self):
        import zge_live
        for title, backend in [('Kipu & Taro','EGL'), ('KARDYRON','Mesa')]:
            env = dict(ZGE_DRIVER='0.4.0', ZGE_OPT='1')
            sdl = backend == 'EGL'
            if sdl:
                env['SDL_VIDEO_EGL_DRIVER'] = zge_live.LIB+'zge-egl/sdl/libzge-egl.so'
            session = zge_live.Session(title,env)
            with patch.multiple(zge_live, LIVE=self.live, _current=session, _last=''):
                def read(now):
                    session.report(65,80,now)
                    return hud.rows(hud.live(self.live,self.process,now),{},None,None)[0]
                self.assertEqual(read(session.created)[2],'pending')
                session.feed(b'ZGE-EGL active opt=1\nZGE-EGL fps=59.1\n')
                if sdl:
                    session.confirm({env['SDL_VIDEO_EGL_DRIVER']})
                else:
                    session.feed(b'ZGE 0.3.0 v3d opt=1\n')
                    session.confirm({zge_live.LIB+'zge-mesa/libgallium-25.0.7.so'})
                label = 'ZGE 0.4.0 · EGL' if sdl else 'ZGE 0.4.0'
                self.assertEqual(read(session.sample),(label,'59 FPS','active'))
                self.assertEqual(read(session.sample+4)[1],'— FPS')
                session.feed(b'EGL_CONTEXT_LOST\n')
                self.assertEqual(read(session.sample+5)[2],'warning')
                session.report(65,80,session.sample+6,ended=True)
                self.assertIsNone(hud.live(self.live,self.process,session.sample+6))

    @unittest.skipUnless(os.environ.get('ZOCKO_TEST_XVFB')=='1','requires isolated Xvfb and Openbox')
    def test_overlay_no_focus_theft_no_pointer_grab(self):
        import gi
        gi.require_version('Gtk','3.0')
        gi.require_version('GdkX11','3.0')
        from gi.repository import Gtk, GdkX11, GLib
        import pi
        game = Gtk.Window()
        game.fullscreen()
        game.show_all()
        game.present()
        deadline = time.monotonic() + 3
        while not game.is_active() and time.monotonic() < deadline:
            while Gtk.events_pending():
                Gtk.main_iteration()
            time.sleep(.01)
        self.assertTrue(game.is_active())
        xid = GdkX11.X11Window.get_xid(game.get_window())
        observed = []
        def check():
            for top in Gtk.Window.list_toplevels():
                if top.get_name() == 'zge' and top.get_visible():
                    observed.append((top.get_window().get_pass_through(),top.get_accept_focus(),
                                     GdkX11.X11Window.get_xid(game.get_screen().get_active_window())))
            self.live.unlink(missing_ok=True)
            return False
        GLib.timeout_add(450,check)
        pid = os.getpid()
        self.live.write_text(json.dumps(dict(self.record, pid=pid, updated=time.monotonic())))
        with patch.object(hud,'LIVE',self.live):
            hud.run(os.getppid(),pi,lambda p:(pid,80) if p==pid else None)
        self.assertEqual(observed,[(True,False,xid)])
        game.destroy()


if __name__ == '__main__':
    unittest.main()
