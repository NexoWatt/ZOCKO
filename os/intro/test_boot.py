"""Offline checks for the artwork, cue and on-disk preference on both targets."""
from pathlib import Path
import struct
import subprocess
import tempfile
import unittest
import wave
from xml.etree import ElementTree

import boot


class LogoTest(unittest.TestCase):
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
        self.assertEqual(frame, boot.frame(2.1, assets, 1920, 1080))

    def test_native_full_hd_tiles_and_larger_displays(self):
        assets = boot.artwork(boot.BASE.parent.parent / 'design')
        # All moving elements, including the glints, have to fit in the
        # centred tile. Larger displays can scale the same 1080p source.
        for t, bounds in ((-1., (388, 263, 892, 273)), (.4, (342, 130, 938, 542)),
                          (1.66, (490, 242, 816, 454)), (2.1, (490, 247, 816, 454))):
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
