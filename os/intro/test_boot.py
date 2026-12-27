"""Offline checks for the artwork, cue and on-disk preference on both targets."""
from pathlib import Path
import tempfile
import unittest
import wave
from xml.etree import ElementTree

import boot


class LogoTest(unittest.TestCase):
    def test_art(self):
        assets = boot.artwork(boot.BASE.parent.parent / 'design')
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


if __name__ == '__main__':
    unittest.main()
