"""Install only into a temporary image root and check both pi-gen profiles."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


class ImageTest(unittest.TestCase):
    def test_graphical_start_is_optional(self):
        src=Path(__file__).resolve().parent
        with tempfile.TemporaryDirectory() as work:
            base=Path(work)
            script=base/'00-run.sh'
            shutil.copyfile(src/'pi-gen/99-zocko/00-run.sh',script)
            for name in ('web','linux'):
                (base/'files'/name).mkdir(parents=True)
            for name in ('launcher.py','winegames.py','heroicgames.py','pcsetup.py','catalog.json'):
                shutil.copyfile(src/name,base/'files/linux'/name)
            for name in ('index.html','starter.zip'):
                (base/'files/web'/name).write_text('fixture')
            for enabled in ('0','1'):
                root=base/('root'+enabled)
                (root/'etc').mkdir(parents=True)
                (root/'etc/os-release').touch()
                subprocess.run(['bash',script],env=dict(os.environ,ROOTFS_DIR=str(root),ZOCKO_HANDHELD=enabled),check=True)
                self.assertTrue((root/'opt/zocko/web/index.html').is_file())
                menu=root/'usr/share/applications/zocko.desktop'
                self.assertIn('Exec=/usr/bin/python3 /opt/zocko/linux/launcher.py',menu.read_text())
                auto=root/'etc/xdg/autostart/zocko.desktop'
                self.assertEqual(auto.exists(),enabled=='1')
                if auto.exists():self.assertEqual(auto.read_bytes(),menu.read_bytes())
