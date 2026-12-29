"""Filesystem tests on Linux. Only synthetic local files are used."""
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock
import zipfile

sys.path.insert(0, str(Path(__file__).parent))
import downloads as d

SYSTEMS = {'snes': {'ext': ['sfc', 'smc']}, 'nes': {'ext': ['nes', 'bin']}, 'gba': {'ext': ['gba', 'bin']},
           'n64': {'ext': ['n64']}, 'other': {'ext': ['iso', 'elf', 'exe', 'md']}}
NES = b'NES\x1a' + bytes([1]) + bytes(11 + 16384)
GBA = bytearray(192)
GBA[3], GBA[0xb2] = 0xea, 0x96
GBA[0xbd] = (-25 - sum(GBA[0xa0:0xbd])) & 255
N64 = b'\x80\x37\x12\x40' + bytes(4092)


class DownloadsTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.inbox = self.root / 'Downloads'
        self.inbox.mkdir()
        self.library = self.root / 'ROMs'
        self.reset()

    def reset(self):
        self.monitor = d.Downloads(self.inbox, self.library, SYSTEMS)
        self.addCleanup(self.monitor.close)

    def poll(self, count=2):
        for _ in range(count):
            self.monitor.scan()
        return {i['name']: i for i in self.monitor.snapshot()['items']}

    def idle_worker(self):
        # Exercise individual worker ticks without sleeps or a second thread.
        self.enterContext(mock.patch.object(self.monitor, 'thread', threading.current_thread()))
        self.addCleanup(self.monitor.watch.close)
        for i in range(d.MAX_ITEMS):
            path = self.inbox / f'{i}.part'
            path.touch()
            os.utime(path, (1, 1))
        self.poll()

    @unittest.skipUnless(sys.platform == 'linux', 'Linux inotify')
    def test_idle_worker_notices_new_download_and_in_place_write(self):
        self.idle_worker()
        self.assertIsNotNone(self.monitor.watch.fd)
        with mock.patch.object(os, 'scandir', wraps=os.scandir) as walks:
            with mock.patch.object(d, 'space', return_value=(17, 200)):
                self.poll(5)
                self.assertEqual(self.monitor.snapshot()['free'], 17)
                walks.assert_not_called()
            temp = self.inbox / 'New.nes.crdownload'
            temp.write_bytes(NES)
            self.assertEqual(self.poll(1)[temp.name]['state'], 'running')
            self.poll(1)
            self.assertEqual(walks.call_count, 2)
            done = temp.rename(self.inbox / 'New.nes')
            self.assertEqual(self.poll(1)[done.name]['state'], 'complete')
            self.assertEqual(self.poll(1)[done.name]['state'], 'library')
            self.assertEqual((self.library / 'nes' / done.name).read_bytes(), NES)
            self.poll(2)
            walks.reset_mock()
            self.poll(1)
            walks.assert_not_called()
            # Directory mtime does not change on writes to existing files.
            (self.inbox / '0.part').write_bytes(b'changed')
            self.assertEqual(self.poll(1)['0.part']['received'], 7)
            self.assertEqual(walks.call_count, 1)

    @unittest.skipUnless(sys.platform == 'linux', 'Linux inotify')
    def test_idle_worker_rechecks_and_reopens_replaced_inbox(self):
        self.idle_worker()
        with mock.patch.object(os, 'scandir', wraps=os.scandir) as walks:
            self.poll(1)
            walks.assert_not_called()
            self.monitor.watch.deadline = 0
            self.poll(1)
            self.monitor.revision += 1
            self.poll(1)
            self.assertEqual(walks.call_count, 2)
            self.assertEqual(self.monitor.snapshot()['revision'], 1)
            self.poll()
            self.inbox.rename(self.root / 'old')
            self.inbox.mkdir()
            self.assertFalse(self.poll(1))
            self.assertIsNone(self.monitor.watch.fd)

    def test_idle_worker_falls_back_when_watch_is_denied(self):
        with mock.patch('ctypes.CDLL', side_effect=OSError):
            self.idle_worker()
            self.assertIsNone(self.monitor.watch.fd)
            with mock.patch.object(os, 'scandir', wraps=os.scandir) as walks:
                self.poll(3)
                self.assertEqual(walks.call_count, 3)

    def games(self):
        return [p for p in self.library.rglob('*') if p.is_file()]

    def archive(self, name, *entries, compressed=False):
        path = self.inbox / name
        with zipfile.ZipFile(path, 'w', compression=zipfile.ZIP_DEFLATED if compressed else zipfile.ZIP_STORED) as z:
            for file, data in entries:
                z.writestr(file, data)
        return path

    def test_partial_rename_reboot(self):
        target = 'Bären 2.NES'
        tmp = self.inbox / (target + '.crdownload')
        tmp.write_bytes(NES)
        first = self.poll()[tmp.name]
        self.assertEqual((first['state'], first['total'], first['received']), ('running', 0, len(NES)))
        old = int(time.time()) - d.STALE - 5
        os.utime(tmp, (old, old))
        paused = self.poll()[tmp.name]
        self.assertEqual((paused['state'], paused['time']), ('partial', old))
        self.assertFalse(self.games())
        path = tmp.rename(self.inbox / target)
        self.assertEqual(self.poll(1)[target]['state'], 'complete')
        self.assertFalse(self.games())
        path.write_bytes(NES * 2)
        self.assertEqual(self.poll(1)[target]['state'], 'complete')
        item = self.poll(1)[target]
        self.assertEqual((item['state'], item['system'], item['total']), ('library', 'nes', 2 * len(NES)))
        self.assertTrue(path.samefile(self.library / 'nes' / target))
        item['state'] = 'edited'
        status = self.monitor.snapshot()
        self.assertEqual(status['items'][0]['state'], 'library')
        self.assertGreater(status['free'], 0)
        self.assertGreaterEqual(status['total'], status['free'])
        self.poll()
        self.assertEqual(self.monitor.snapshot()['revision'], 1)
        self.reset()
        self.assertEqual(self.poll()[target]['state'], 'library')
        self.assertEqual(len(self.games()), 1)

    def test_duplicate_and_collision(self):
        (self.inbox / 'Play.nes').write_bytes(NES)
        (self.inbox / 'Play (1).nes').write_bytes(NES)
        (self.inbox / 'Different.nes').write_bytes(NES)
        dest = self.library / 'nes' / 'Different.nes'
        dest.parent.mkdir(parents=True)
        dest.write_bytes(b'old')
        items = self.poll()
        self.assertEqual(items['Different.nes']['state'], 'error')
        self.assertEqual(dest.read_bytes(), b'old')
        self.assertEqual(items['Play (1).nes']['state'], 'library')
        self.assertFalse((dest.parent / 'Play (1).nes').exists())
        self.assertTrue((dest.parent / 'Play.nes').exists())

    def test_snes_download_preserves_matching_artwork(self):
        title = 'Teststrecke (E) [!]'
        data = bytes(range(256)) * 128
        self.archive('Browser (1).zip', (title + '.sfc', data), compressed=True)
        folder = self.library / 'snes'
        folder.mkdir(parents=True, exist_ok=True)
        cover = folder / (title + '.png')
        cover.write_bytes(b'local artwork')
        item = self.poll()['Browser (1).zip']
        self.assertEqual((item['state'], item['system']), ('library', 'snes'))
        self.assertEqual(cover.with_suffix('.sfc').read_bytes(), data)
        self.assertEqual(cover.read_bytes(), b'local artwork')

    def test_zip_single(self):
        path = self.archive('One.zip', ('Title 1.gba', GBA), compressed=True)
        original = path.read_bytes()
        (self.inbox / 'Second.n64').write_bytes(N64)
        items = self.poll()
        self.assertEqual(items[path.name]['system'], 'gba')
        self.assertEqual(items['Second.n64']['system'], 'n64')
        self.assertEqual(path.read_bytes(), original)
        self.assertEqual((self.library / 'gba' / 'Title 1.gba').read_bytes(), GBA)
        self.reset()
        with mock.patch.object(d, 'space', return_value=(0, 500)):
            self.assertEqual(self.poll()[path.name]['state'], 'library')
        self.assertEqual(len(self.games()), 2)

    def test_zip_invalid(self):
        link = zipfile.ZipInfo('link.gba')
        link.external_attr = (stat.S_IFLNK | 0o777) << 16
        for i, member in enumerate((link, '../outside.nes', '/absolute.nes', 'sub/inner.nes',
                                    'a\\b.nes', 'CON.nes', 'test.exe', 'other.zip')):
            self.archive(str(i) + '.zip', (member, NES))
        self.archive('two.zip', ('a.nes', NES), ('b.nes', NES))
        self.archive('bomb.zip', ('big.gba', GBA + bytes(2 << 20)), compressed=True)
        self.archive('program.zip', ('game.gba', b'MZprogram'))
        corrupt = self.archive('bad.zip', ('bad.nes', NES + b'payload'))
        corrupt.write_bytes(corrupt.read_bytes().replace(b'payload', b'changed'))
        (self.inbox / 'empty.zip').write_bytes(b'bad')
        for item in self.poll(6).values():
            self.assertIn(item['state'], ('unknown', 'error'))
        self.assertFalse(self.games())
        self.assertFalse((self.root / 'outside.nes').exists())

    def test_zip_storage(self):
        self.archive('One.zip', ('one.nes', NES))
        with mock.patch.object(d, 'space', return_value=(0, 500)):
            self.assertIn('Speicher', self.poll()['One.zip']['detail'])
            self.assertEqual(self.monitor.snapshot()['free'], 0)
        self.assertFalse(self.games())

    def test_unsafe_ambiguous(self):
        for name in ('NUL.nes', 'COM1.nes', '.hidden.nes', 'script.exe.gba',
                     'x.exe', 'x.elf', 'x.md', 'x.bin', 'x.iso', 'bad\nname.nes'):
            (self.inbox / name).write_bytes(NES)
        for i, data in enumerate((b'MZ', b'\x7fELF', b'#!', b'<html>', b'')):
            (self.inbox / f'bad{i}.gba').write_bytes(data)
        (self.inbox / 'invalid.nes').write_bytes(b'not a cartridge')
        (self.inbox / 'short.nes').write_bytes(NES[:20])
        (self.inbox / 'invalid.n64').write_bytes(bytes(4096))
        (self.inbox / 'invalid.gba').write_bytes(bytes(192))
        program = self.inbox / 'executable.nes'
        program.write_bytes(NES)
        program.chmod(0o755)
        os.mkfifo(self.inbox / 'pipe.nes')
        items = self.poll(6)
        self.assertNotIn('pipe.nes', items)
        self.assertNotIn('.hidden.nes', items)
        self.assertEqual(items['x.bin']['state'], 'unknown')
        self.assertFalse(self.games())

    def test_symlinks(self):
        original = self.root / 'original'
        original.write_bytes(NES)
        (self.inbox / 'source.nes').symlink_to(original)
        (self.inbox / 'destination.nes').write_bytes(NES)
        (self.inbox / 'folder.gba').write_bytes(GBA)
        dest = self.library / 'nes' / 'destination.nes'
        dest.parent.mkdir(parents=True)
        dest.symlink_to(original)
        (self.library / 'gba').symlink_to(self.root)
        items = self.poll()
        self.assertNotIn('source.nes', items)
        self.assertEqual(items['destination.nes']['state'], 'error')
        self.assertEqual(items['folder.gba']['state'], 'error')
        self.assertFalse((self.root / 'folder.gba').exists())
        self.assertTrue(dest.is_symlink())
        self.inbox.rename(self.root / 'old')
        self.inbox.symlink_to(self.root / 'old')
        self.assertEqual(self.poll()['Downloads']['state'], 'error')

    def test_background_worker(self):
        (self.inbox / 'Pending.nes.crdownload').write_bytes(NES)
        self.monitor.start()
        self.monitor.start()
        until = time.monotonic() + 2
        while not self.monitor.snapshot()['items'] and time.monotonic() < until:
            time.sleep(.01)
        self.assertEqual(self.monitor.snapshot()['items'][0]['state'], 'running')
        self.assertFalse(self.games())
        # Only the Chromium transfer remains. No UI, status requests, or
        # foreground scans are needed for its completed file to be imported.
        (self.inbox / 'Pending.nes.crdownload').rename(self.inbox / 'Pending.nes')
        until = time.monotonic() + 6
        title = self.library / 'nes/Pending.nes'
        while not title.exists() and time.monotonic() < until:
            time.sleep(.05)
        self.assertEqual(title.read_bytes(), NES)
        self.monitor.close()
        self.assertFalse(self.monitor.thread.is_alive())

    @unittest.skipUnless(sys.platform == 'linux', 'Linux per-thread priorities')
    def test_zip_worker_priority_isolated_from_launcher_and_children(self):
        before = os.getpriority(os.PRIO_PROCESS, 0)
        self.archive('Game.zip', ('Game.nes', NES), compressed=True)
        self.monitor.scan()  # Observe the download before the worker imports it.
        self.assertFalse(self.games())
        self.monitor.start()
        title = self.library / 'nes/Game.nes'
        until = time.monotonic() + 3
        while not title.exists() and time.monotonic() < until:
            time.sleep(.01)
        self.assertEqual(title.read_bytes(), NES)
        tid = self.monitor.thread.native_id
        self.assertNotEqual(tid, os.getpid())
        self.assertEqual(os.getpriority(os.PRIO_PROCESS, tid), max(before, 5))
        self.assertEqual(os.getpriority(os.PRIO_PROCESS, 0), before)
        child = subprocess.check_output([sys.executable, '-I', '-B', '-c',
                                         'import os; print(os.getpriority(os.PRIO_PROCESS, 0))'])
        self.assertEqual(int(child), before)

    @unittest.skipUnless(sys.platform == 'linux', 'Linux per-thread priorities')
    def test_priority_is_optional_and_never_raised(self):
        for inherited, attempts in ((10, 0), (5, 0), (0, 1)):
            self.reset()
            with self.subTest(inherited=inherited), \
                    mock.patch.object(os, 'getpriority', return_value=inherited), \
                    mock.patch.object(os, 'setpriority', side_effect=PermissionError) as adjust, \
                    mock.patch.object(self.monitor, 'scan', side_effect=self.monitor.stop.set) as scan:
                self.monitor.start()
                self.monitor.thread.join(2)
                self.assertFalse(self.monitor.thread.is_alive())
                scan.assert_called_once_with()
                self.assertEqual(adjust.call_count, attempts)
                if attempts:
                    adjust.assert_called_once_with(os.PRIO_PROCESS, self.monitor.thread.native_id, 5)

    def test_running_transfer_visible_among_recent_files(self):
        slow = self.inbox / 'Test.zip.crdownload'
        slow.write_bytes(b'partial')
        os.utime(slow, (time.time() - 15,) * 2)
        for i in range(d.MAX_ITEMS):
            (self.inbox / f'{i}.nes').write_bytes(NES)
        rows = self.poll(1)
        self.assertEqual(len(rows), d.MAX_ITEMS)
        self.assertEqual(next(iter(rows)), slow.name)
        self.assertEqual(rows[slow.name]['state'], 'running')

    def test_bounded_newest_first(self):
        for i in range(d.MAX_ITEMS + 4):
            path = self.inbox / f'{i}.part'
            path.write_bytes(b'x')
            os.utime(path, (i, i))
        self.assertEqual(list(self.poll()), [f'{n}.part' for n in range(d.MAX_ITEMS + 3, 3, -1)])


if __name__ == '__main__':
    unittest.main()
