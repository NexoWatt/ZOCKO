"""Offline checks for the artwork, cue and on-disk preference on both targets."""
from pathlib import Path
import subprocess
import tempfile
import unittest
import wave
from xml.etree import ElementTree

import boot


class LogoTest(unittest.TestCase):
    def test_art(self):
        assets = boot.artwork(boot.BASE.parent.parent / 'design')
        lead = [boot.frame(t, assets, 800, 480) for t in (-boot.HDMI_LEAD, -1., -.1)]
        for drawing in lead:
            ElementTree.fromstring(drawing)
        self.assertEqual(len(set(lead)), 3)
        for n in range(181):
            frame = boot.frame(n / 60, assets, 800, 480)
            root = ElementTree.fromstring(frame)
            self.assertEqual(root.attrib['viewBox'], '240 120 800 480')
            self.assertNotIn(b'href=', frame)
        self.assertIn(assets[1].encode(), frame)
        self.assertIn(assets[2].encode(), frame)
        self.assertEqual(frame, boot.frame(2.1, assets, 800, 480))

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
