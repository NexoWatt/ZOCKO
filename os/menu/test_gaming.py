"""No downloads, installations or user files. Exercise OS-local provider routing."""
from pathlib import Path
import os
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.extend([str(ROOT/'linux'), str(ROOT/'os/steam')])
import arm_steam
import gaming
import zocko_deck
import zocko_os


def exe(arch=0x8664, flags=2):
    return b'MZ'+bytes(58)+(64).to_bytes(4, 'little')+b'PE\0\0'+arch.to_bytes(2, 'little')+bytes(16)+flags.to_bytes(2,'little')


class GamingTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.folder = self.home/'ZOCKO'/'Downloads'/'Windows'/'Racing'
        self.folder.mkdir(parents=True)
        self.enterContext(patch.object(gaming,'HOME',self.home))
        self.enterContext(patch.object(os,'getuid',return_value=1000))
        self.enterContext(patch.object(os,'geteuid',return_value=1000))
        self.arch = self.enterContext(patch.object(os,'uname',return_value=SimpleNamespace(machine='x86_64')))
        self.enterContext(patch.object(gaming,'wine',return_value=True))
        self.launch = self.enterContext(patch.object(zocko_os,'launch_native'))

    def test_inventory_and_revalidated_launch(self):
        folder = self.folder
        file = folder/'Spiel & mehr.exe'
        file.write_bytes(exe())
        (folder/'untrusted.exe').symlink_to(file)
        (folder/'unsupported.exe').write_bytes(exe(0xaa64))
        (folder/'text.exe').write_text('#!/bin/sh')
        (folder/'library.exe').write_bytes(exe(flags=8194))
        (folder/'elsewhere').symlink_to(self.home)
        (self.home/'ZOCKO'/'Windows').symlink_to(folder)
        (self.home/'ZOCKO'/'Downloads'/'no.exe').write_bytes(exe())
        os.mkfifo(folder/'pipe.exe')
        result = gaming.request(dict(action='games-status'))
        game, = result["games"]
        self.assertEqual(game['name'],'Spiel & mehr')
        self.assertNotIn(str(self.home),str(game))
        self.assertEqual(gaming.inventory()[0]['id'],'exe:'+game['id'])
        cmd = dict(action='games-exe',id=game['id'])
        for change in ({},{'id':'../foo.exe','confirm':'yes'}, {'confirm':'yes','path':str(file)}):
            self.assertFalse(gaming.request({**cmd,**change})['ok'])
        self.launch.assert_not_called()
        cmd['confirm']='yes'
        self.assertTrue(gaming.request(cmd)['ok'])
        argv=self.launch.call_args.args[0]
        self.assertIn('--user',argv)
        self.assertIn('--nofilesystem=host:reset',argv)
        self.assertEqual(argv[-2:],[gaming.WINE,str(file)])
        file.unlink()
        self.assertFalse(gaming.request(cmd)['ok'])
        self.launch.assert_called_once()

    def test_gates(self):
        self.assertFalse(gaming.request(dict(action='games-arm', confirm='yes'))['ok'])
        with patch.object(os,'geteuid',return_value=0):
            self.assertFalse(gaming.request(dict(action='games-status'))['ok'])
            self.assertFalse(zocko_os.request(dict(action='games-status'))['ok'])
            self.assertEqual(gaming.inventory(),[])
        self.arch.return_value.machine='aarch64'
        self.assertFalse(gaming.request(dict(action='games-wine',confirm='yes'))['ok'])
        with patch.object(arm_steam,'status',return_value={'canInstall':False, 'ready':False}):
            self.assertFalse(gaming.request(dict(action='games-arm',confirm='yes'))['ok'])
            self.assertFalse(gaming.request(dict(action='games-fex',confirm='yes'))['ok'])
        with patch.object(arm_steam,'client',return_value=['arm-client']):
            self.assertEqual(zocko_deck.client(),['arm-client'])

    def test_fixed_wine_reference(self):
        with patch.object(zocko_deck,'install_flatpak') as install:
            gaming.worker('wine')
            install.assert_called_once_with('update','app/org.winehq.Wine/x86_64/stable',4,'Wine',gaming.wine)
        self.assertFalse(gaming.request({'action':'games-wine'})['ok'])

    def test_steam_failure_visible_and_retry_resets_state(self):
        self.arch.return_value.machine='aarch64'
        state={'canInstall':True, 'ready':False}
        cmd={'action':'games-arm', 'confirm':'yes'}
        task={'busy':False,'job':'arm','message':'','failed':False}
        with patch.object(gaming,'_task',task), patch.object(arm_steam,'status',return_value=state), \
             patch.object(arm_steam, 'provision',side_effect=ValueError("Archiv unvollständig")), \
             patch.object(gaming.shutil,'disk_usage',return_value=SimpleNamespace(free=51*1024**3)) as disk, \
             patch.object(gaming.threading,'Thread') as thread:
            gaming.worker('arm')
            for _ in range(2):
                info = gaming.request({'action':'games-status'})
                self.assertTrue(info['failed'])
                self.assertEqual(info['message'], 'Archiv unvollständig')
            self.assertFalse(gaming.request({'action':'games-arm'})['ok'])
            disk.return_value.free = 1024**3
            self.assertFalse(gaming.request(cmd)['ok'])
            thread.assert_not_called()
            disk.return_value.free = 51*1024**3
            retry = gaming.request(cmd)
            self.assertTrue(retry['ok'] and retry['busy'])
            self.assertFalse(retry['failed'])
            self.assertFalse(gaming.request(cmd)['ok'])
            thread.return_value.start.assert_called_once()
            with patch.object(arm_steam, 'provision'):
                gaming.worker('arm')
            self.assertFalse(task['busy'] or task['failed'])

    def test_arm_worker(self):
        with patch.object(arm_steam,'provision') as install:
            gaming.worker('arm')
            install.assert_called_once_with('install',gaming.progress)
            gaming.worker('fex')
            install.assert_called_with('fex',gaming.progress)


if __name__ == '__main__':
    unittest.main()
