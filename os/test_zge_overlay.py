"""Offline HUD state tests. Optional full GTK test on isolated Xvfb + Openbox."""
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import Mock, patch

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
        for fields,expected in ((dict(backend='EGL'),'ZGE 0.4.3 · EGL'),
                                (dict(backend='Mesa'),'ZGE 0.4.3'),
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
        self.assertEqual(missing['ZGE 0.4.3'],'— FPS')
        self.assertEqual(missing['Drosselung'],'Unbekannt')
        self.assertEqual(missing['RAM'],'—')
        self.assertEqual(missing['V3D'],'— MHz  ·  — %')
        sample = dict(arm_measured_mhz=2798, cpu_mhz=2800, v3d_mhz=1048, throttled=0x40000,
                      total_mib=8192, available_mib=6144)
        measured = values(self.record,sample)
        self.assertEqual(measured['ZGE 0.4.3'],'58 FPS')
        self.assertEqual(measured['CPU'],'2798 MHz  ·  — %')
        self.assertEqual(measured['V3D'],'1048 MHz  ·  — %')
        self.assertEqual(measured['RAM'],'2,0 / 8,0 GiB')
        self.assertEqual(measured['Drosselung'],'Keine')
        self.assertEqual(values(self.record,dict(sample,throttled=4))['Drosselung'],'Aktiv')
        self.assertEqual(values(self.record,dict(sample,throttled=1))['Drosselung'],'Unterspannung')
        self.assertEqual(measured['Lüfter'],'— U/min')

    def test_v3d_render_usage_and_stalled_fan(self):
        import pi
        device = Mock()
        device.render_ticks.side_effect = [('renderD128',1000,70,100), ('renderD128',1200,73,250), None, None]
        drm = self.live.parent/'renderD128'
        (drm/'device').mkdir(parents=True)
        before, value, render = hud.gpu_load(pi,device,drm,None)
        self.assertTrue(render)
        self.assertIsNone(value)
        current, value, render = hud.gpu_load(pi,device,drm,before)
        self.assertEqual(value,75)
        labels = {k:(v,t) for k,v,t in hud.rows(self.record,
                  dict(v3d_mhz=1048,temp_c=61,fan_rpm=0),None,value,render)}
        self.assertEqual(labels['V3D Render'][0],'1048 MHz  ·  75 %')
        self.assertEqual(labels['Lüfter'],('0 U/min','warning'))
        self.assertEqual(hud.gpu_load(pi,device,drm,current),(None,None,False))
        (drm/'device/gpu_busy_percent').write_text('40')
        self.assertEqual(hud.gpu_load(pi,device,drm,None),(None,40,False))

    def test_p95_measured_missing_and_faulted(self):
        def interval(**fields):
            return {k:v for k,v,_ in hud.rows(dict(self.record, **fields), {}, None, None)}['Bildabstand P95']
        self.assertEqual(interval(p95_ms=16.7), '16,7 ms')
        self.assertEqual(interval(p95_ms=0.1), '0,1 ms')
        self.assertEqual(interval(p95_ms=60000), '60000,0 ms')
        self.assertEqual(interval(), '— ms')
        for bad in (None, True, '16.7', -1, 0, 0.01, 60000.1, float('inf'), float('nan'), [], {}):
            self.assertEqual(interval(p95_ms=bad), '— ms')
        for flags in (dict(state='error'), dict(fault=True), dict(state='starting')):
            self.assertEqual(interval(p95_ms=16.7, **flags), '— ms')

    def test_peak_follows_p95_without_changing_column_width(self):
        def peak(**fields):
            rows = hud.rows(dict(self.record, **fields), {}, None, None)
            self.assertEqual((rows[1][0], rows[2][0]), ('Bildabstand P95', 'Spitze'))
            return rows[2][1]
        self.assertEqual(peak(p95_ms=16.7), '— ms')
        self.assertEqual(peak(peak_ms=0.1), '0,1 ms')
        self.assertEqual(peak(peak_ms=60000), '60000,0 ms')
        self.assertEqual(peak(peak_ms=97.4, api='OpenGL', driver='base'), '97,4 ms')
        for bad in (True, '17.0', [], -1, 0, 0.01, 60000.1, float('inf'), float('nan')):
            self.assertEqual(peak(peak_ms=bad), '— ms')
        for flags in (dict(state='starting'), dict(state='error'), dict(fault=True),
                      dict(driver='stock'), dict(driver='unknown'), dict(api='Vulkan')):
            self.assertEqual(peak(peak_ms=97.4, **flags), '— ms')

    def test_panel_sizes_from_rows_and_only_updates_changed_cells(self):
        gtk = Mock()
        values = hud.rows(self.record, {}, None, None)
        cells = [Mock() for _ in range(2 * len(values) + 1)]
        gtk.Label.side_effect = cells
        paint = hud.panel(gtk, Mock(x=0, y=0, width=1280, height=720), values)
        grid = gtk.Grid.return_value
        self.assertEqual(grid.attach.call_count, len(cells))
        grid.attach.assert_called_with(cells[-1], 0, len(values), 2, 1)
        for cell in cells:
            cell.reset_mock()
        paint(values)
        self.assertFalse(any(cell.mock_calls for cell in cells))
        measured = hud.rows(dict(self.record, p95_ms=16.7), {}, None, None)
        paint(measured)
        changed = [cell for cell in cells if cell.mock_calls]
        self.assertEqual(len(changed), 1)
        changed[0].set_text.assert_called_once_with('16,7 ms')
        changed[0].get_style_context.assert_not_called()
        paint(hud.rows(dict(self.record, fault=True), {}, None, None))
        changed[0].set_text.assert_called_with('— ms')
        style = cells[0].get_style_context.return_value
        style.remove_class.assert_called_once_with('active')
        style.add_class.assert_called_once_with('warning')

    def test_driver_writer_to_hud_egl_and_mesa(self):
        import zge_live
        for title, backend in [('Kipu & Taro','EGL'), ('KARDYRON','Mesa')]:
            env = dict(ZGE_DRIVER='0.4.3', ZGE_OPT='1')
            sdl = backend == 'EGL'
            if sdl:
                env['SDL_VIDEO_EGL_DRIVER'] = zge_live.LIB+'zge-egl/sdl/libzge-egl.so'
            session = zge_live.Session(title,env)
            with patch.multiple(zge_live, LIVE=self.live, _current=session, _last=''):
                def read(now):
                    session.report(65,80,now)
                    return hud.rows(hud.live(self.live,self.process,now),{},None,None)
                self.assertEqual(read(session.created)[0][2],'pending')
                session.feed(b'ZGE-EGL active opt=1\n')
                if sdl:
                    session.confirm({env['SDL_VIDEO_EGL_DRIVER']})
                else:
                    session.feed(b'ZGE 0.3.0 v3d opt=1\n')
                    session.confirm({zge_live.LIB+'zge-mesa/libgallium-25.0.7.so',
                                     zge_live.LIB+'zge-egl/glibc/libEGL.so.1'})
                label = 'ZGE 0.4.3 · EGL' if sdl else 'ZGE 0.4.3'
                session.feed(b'ZGE-EGL fps=59.1\nZGE-EGL p95=17.2\nZGE-EGL peak=51.4\n')
                now = time.monotonic()
                fresh = read(now)
                self.assertEqual(fresh[0],(label,'59 FPS','active'))
                self.assertEqual(fresh[1],('Bildabstand P95','17,2 ms','plain'))
                self.assertEqual(fresh[2],('Spitze','51,4 ms','plain'))
                stale = read(now + 4)
                self.assertEqual(stale[0][1],'— FPS')
                self.assertEqual(stale[1][1],'— ms')
                self.assertEqual(stale[2][1],'— ms')
                session.feed(b'EGL_CONTEXT_LOST\n')
                self.assertEqual(read(now + 5)[0][2],'warning')
                session.report(65,80,now + 6,ended=True)
                self.assertIsNone(hud.live(self.live,self.process,now + 6))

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
