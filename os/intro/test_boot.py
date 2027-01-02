"""Offline checks for the artwork, cue and on-disk preference on both targets."""
from pathlib import Path
import re
import struct
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import wave
from xml.etree import ElementTree

import boot


class LogoTest(unittest.TestCase):
    def test_sound_only_in_enabled_animation(self):
        with patch.object(subprocess, "Popen") as start:
            for mode in ("silent", "static"):
                boot.start_sound(mode, 123.5)
            start.assert_not_called()
            boot.start_sound("sound", 123.5)
            start.assert_called_once()
            self.assertEqual(start.call_args.args[0][-2:], ["--intro", "123.5"])
            self.assertEqual(Path(start.call_args.args[0][-3]).name, "audio_output.py")

    def test_art(self):
        assets = boot.artwork(boot.BASE.parent.parent / 'design')
        lead = [boot.frame(t, assets, 1920, 1080) for t in (-boot.HDMI_LEAD, -1., -.1)]
        for drawing in lead:
            ElementTree.fromstring(drawing)
        self.assertEqual(len(set(lead)), 3)
        for n in range(181):
            frame = boot.frame(n / 60, assets, 1920, 1080)
            root = ElementTree.fromstring(frame)
            self.assertEqual(root.attrib['viewBox'], '0 0 1280 720')
            self.assertNotIn(b'href=', frame)
        self.assertIn(assets[1].encode(), frame)
        self.assertIn(assets[2].encode(), frame)
        self.assertIn(assets[0].encode(), frame)
        self.assertEqual(frame, boot.frame(2.1, assets, 1920, 1080))

    def test_vector_geometry(self):
        design = boot.BASE.parent.parent / 'design'
        for name, view in (('mark.svg', '0 0 700 480'), ('type.svg', '0 0 840 108')):
            svg = ElementTree.parse(design / name).getroot()
            self.assertEqual(svg.get('aria-label'), 'GALAXIO')
            self.assertEqual(svg.get('viewBox'), view)
        self.assertEqual(ElementTree.parse(boot.BASE / 'badge.svg').getroot().get('aria-label'), 'OS')

    def test_solid_mark(self):
        mark = boot.artwork(boot.BASE.parent.parent / 'design')[0]
        rings = boot.contours(mark)
        # G (three pieces), orbit and star must all have outward-facing sides.
        self.assertEqual(len(rings), 5)
        for ring in rings:
            area = sum(a*y-b*x for (a, b), (x, y) in zip(ring, ring[1:] + ring[:1]))
            self.assertGreater(area, 0)
            self.assertEqual(len(set(ring)), len(ring))
        poses = []
        for t in (.35, .58, 1.12):
            body, profile = boot.solid_mark(t, mark)
            face = ElementTree.fromstring(profile)
            self.assertEqual(face.get('fill-rule'), 'evenodd')
            self.assertEqual(face.get('d').count('M'), len(rings))
            poses.append(face.get('d'))
            walls = ElementTree.fromstring(f'<svg>{body}</svg>').findall('g/path[@stroke]')
            self.assertGreater(len({wall.get('fill') for wall in walls}), 5)
            # Perspective gives edges receding into the body different lengths.
            lengths = []
            for wall in walls:
                p, q, _, _ = wall.get('d')[1:-1].split()
                x, y = map(float, p.split(','))
                a, b = map(float, q.split(','))
                lengths.append((x-a)**2 + (y-b)**2)
            self.assertGreater(max(lengths), 1.2*min(lengths))
        self.assertEqual(len(set(poses)), 3)

    def test_zoom_fits_render_tile(self):
        assets = boot.artwork(boot.BASE.parent.parent / 'design')
        for n in range(6, 117):
            t = n/60
            view, raster, _ = boot.tile_geometry(t, 1.5)
            x, y, width, height = map(int, view.split())
            svg = ElementTree.fromstring(boot.frame(t, assets, *raster, view))
            # The active crop gets smaller while the G is still moving.
            body = next(g for g in svg.findall('{*}g') if g.find('{*}g[@fill="url(#face)"]') is not None)
            transform = re.match(r'translate\(640 ([\d.]+)\) scale\(([\d.]+)\)', body.get('transform'))
            center, scale = map(float, transform.groups())
            for path in body.findall('{*}g/{*}path'):
                points = re.findall(r'(-?[\d.]+),(-?[\d.]+)', path.get('d'))
                self.assertTrue(points)
                for px, py in points:
                    self.assertTrue(x+3 < 640 + (float(px)-350)*scale < x+width-3, t)
                    self.assertTrue(y+3 < center + (float(py)-250)*scale < y+height-3, t)

    def test_native_full_hd_tiles_and_larger_displays(self):
        assets = boot.artwork(boot.BASE.parent.parent / 'design')
        # All moving elements, including the glints, have to fit in the
        # centred tile. Larger displays can scale the same 1080p source.
        for t, bounds in ((-1., (388, 263, 892, 273)), (.4, (342, 130, 938, 542)),
                          (1.66, (476, 212, 804, 489)), (2.1, (476, 218, 804, 489))):
            view, raster, target = boot.tile_geometry(t, 1.5)
            x, y, w, h = map(int, view.split())
            self.assertEqual((2*x + w, 2*y + h), (1280, 720))
            self.assertTrue(x <= bounds[0] and y <= bounds[1])
            self.assertTrue(x + w >= bounds[2] and y + h >= bounds[3])
            self.assertEqual(raster, (w * 1.5, h * 1.5))
            self.assertEqual(target, raster)
            self.assertEqual(boot.tile_geometry(t, 1), (view, (w, h), (w, h)))
            self.assertEqual(boot.tile_geometry(t, 3), (view, raster, (3*w, 3*h)))
            svg = ElementTree.fromstring(boot.frame(t, assets, *raster, view))
            self.assertEqual(svg.attrib['viewBox'], view)
            self.assertEqual((int(svg.attrib['width']), int(svg.attrib['height'])), target)

    def test_fallback_is_also_full_hd(self):
        header = (boot.BASE.parent / 'pc/splash.png').read_bytes()[:24]
        self.assertEqual(header[:8], b'\x89PNG\r\n\x1a\n')
        self.assertEqual(struct.unpack('>II', header[16:24]), (1920, 1080))

    def test_cue(self):
        with wave.open(str(boot.BASE / 'start.wav')) as cue:
            self.assertEqual(cue.getnchannels(), 2)
            self.assertEqual(cue.getsampwidth(), 2)
            self.assertEqual(cue.getnframes(), boot.DURATION * cue.getframerate())
            self.assertFalse(any(cue.readframes(2400)))
            self.assertTrue(any(cue.readframes(24000)))
            cue.setpos(cue.getnframes() - 2400)
            self.assertFalse(any(cue.readframes(2400)))

    def test_modes(self):
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / 'intro-mode'
            self.assertEqual(boot.read_mode(path), 'sound')
            for name in ('silent', 'sound', 'static'):
                path.write_text(name + '\n')
                self.assertEqual(boot.read_mode(path), name)
            path.write_text('silent\ninvalid')
            self.assertEqual(boot.read_mode(path), 'sound')

    def test_pc_only_shortens_udev_budget_for_ready_drm_and_sound(self):
        setup = (boot.BASE.parent / 'bin/setup').read_text()
        start = setup.index('pc_display_ready()')
        end = setup.index('# Use BlueZ', start)
        script = setup[start:end].replace('/sys/class/drm/', './drm/').replace('/dev/', './dev/')
        script = script.replace('/proc/asound/pcm', './pcm')
        # Regular files stand in for character devices only in this test.
        script = script.replace('[ -c ', '[ -f ')
        prelude = 'set -eu\nuname() { echo "$platform"; }\nudevadm() { echo "$2"; return 1; }\n'
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            def budget(value, platform='x86_64'):
                data = subprocess.check_output(['/bin/sh', '-c', f'platform={platform}\n'+prelude+script],
                                               cwd=work, timeout=3, text=True)
                expected = ([2,8] if platform == "x86_64" and value == 10 else [value])
                self.assertEqual(data.splitlines(), [f'--timeout={v}' for v in expected])
            budget(10)
            for folder in ('drm/card1-HDMI-A-1','drm/card1/device','dev/dri','dev/snd'):
                (root/folder).mkdir(parents=True)
            (root/'dev/dri/card1').touch()
            status = root/'drm/card1-HDMI-A-1/status'
            status.write_text('connected\n')
            link = root/'drm/card1/device/driver'
            link.symlink_to('../../drivers/i915')
            budget(10)
            (root/'dev/snd/controlC0').touch()
            pcm = root/'pcm'
            pcm.write_text('00-00: USB Audio : USB Audio : capture 1\n01-00: Analog : Analog : playback 1\n')
            budget(10)
            pcm.write_text('01-03: HDMI 0 : HDMI 0 : playback 1\n')
            budget(2)
            # The audio codec or graphics driver can appear during the
            # initial wait. Do not spend eight more seconds on other drivers.
            status.write_text('disconnected\n')
            simulate = prelude.replace('echo "$2";', f'echo "$2"; echo connected >"{status}";')
            data = subprocess.check_output(['/bin/sh','-c','platform=x86_64\n'+simulate+script],
                                           cwd=work, timeout=3, text=True)
            self.assertEqual(data.strip(), '--timeout=2')
            budget(10,'aarch64')
            status.write_text('disconnected\n')
            budget(10)
            status.write_text('connected\n')
            link.unlink()
            link.symlink_to('../../drivers/simple-framebuffer')
            budget(10)

    def test_pc_and_pi_still_do_not_wait_for_sound_or_block_slow_displays(self):
        source = (boot.BASE.parent / 'bin/kiosk').read_text()
        start = source.index('if read -r elapsed rest')
        stop = source.index('unclutter-xfixes',start)
        self.assertLess(stop,source.index('pulseaudio --start'))
        # Simulate a slow wallpaper helper. It must not block audio startup.
        shell = """set -eu
        export XDG_RUNTIME_DIR="$PWD"
        timeout() {
            for i in 1 2 3 4 5 6 7 8 9 10; do
               if [ -f audio ]; then echo shown > still; return; fi
               sleep .04
            done
            exit 1
        }
        """
        with tempfile.TemporaryDirectory() as work:
            (Path(work)/'uptime').write_text('0.00 0.00\n')
            program = shell + source[start:stop].replace('/proc/uptime','./uptime') + '\ntouch audio\nwait\n'
            for pi in (False,True):
                if pi:
                    (Path(work)/'pi5').touch()
                subprocess.run(['/bin/sh','-c',program],cwd=work,timeout=3,check=True)
                path = Path(work)/'still'
                self.assertTrue(path.exists())
                path.unlink(missing_ok=True)
                (Path(work)/'audio').unlink()
                stamp = Path(work)/'zocko-logo-requested'
                self.assertEqual(float(stamp.read_text()), 1 if pi else 0)
                stamp.write_text('1\n')

    def test_kiosk_waits_and_falls_back(self):
        # Exercise the actual shell block without requiring X11 in build CI.
        source = (boot.BASE.parent / 'bin/kiosk').read_text()
        start = source.index('\n(\n')
        end = source.index('\n/usr/bin/python3 -B /usr/lib/zocko/pad.py')
        self.assertLess(end, source.index('/console/session.py'))
        stub = """
        set -eu
        export XDG_RUNTIME_DIR="$PWD"
        timeout() {
            case "$*" in
                *boot.py) sleep .1; echo animation >> sequence; return "$RESULT";;
                *splash.png) echo still >> sequence; return 0;;
                *) return 1;;
            esac
        }
        """
        program = stub + source[start:end] + '\necho menu >> sequence\nwait\n'
        for result, expected in ((0, ['animation','menu']), (137, ['animation','still','menu'])):
            with tempfile.TemporaryDirectory() as work:
                # The X11 session may restart within a boot. Do not replay the cue.
                for _ in range(2):
                    subprocess.run(['/bin/sh', '-c', f'RESULT={result}\n'+program],
                                   cwd=work, timeout=4, check=True)
                self.assertEqual((Path(work)/'sequence').read_text().splitlines(),
                                 expected + ['still','menu'])


if __name__ == '__main__':
    unittest.main()
