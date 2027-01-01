"""Simulated paired bind mounts with real file writes and automatic discovery."""
from contextlib import ExitStack
import json
import os
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch, Mock

import measurement_watch as watch
from test_measurement_copy import sample
import usb_games as games
import zocko_os as kiosk


class Reports(unittest.TestCase):
    def setUp(self):
        old = os.umask(0o077)
        self.addCleanup(os.umask, old)
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.games = self.home / "run/ROMs"
        self.out = self.home / "run/Messungen"
        self.local = self.home / ".local/share/ZOCKO/Aschorbit/Messungen"
        self.games.mkdir(parents=True)
        self.out.mkdir()
        self.node = self.home / "dev"
        dev = self.games.stat().st_dev
        self.number = f"{os.major(dev)}:{os.minor(dev)}"
        self.disk = self.node / self.number
        self.disk.mkdir(parents=True)
        (self.disk / "diskseq").write_text("31")
        (self.disk / "dev").write_text(self.number)
        self.info = self.home / "mountinfo"
        self.enterContext(patch.multiple(games, ROOT=self.games, BLOCK=self.node, MOUNTS=self.info))
        self.enterContext(patch.multiple(watch, HOME=self.home, PERIOD=.03, LAST=None))
        # Use the real local uid for the unprivileged test files (including on CI).
        self.enterContext(patch.object(watch.measurement_copy, "USER", os.getuid()))
        self.enterContext(patch.object(watch, "USER", os.getuid()))
        self.system = self.enterContext(patch.object(kiosk, "_system", side_effect=self.api))
        self.active = False
        self.mount(False)
        self.arch = os.uname().machine
        self.machine, folder = watch.measurement_copy.DEVICES[self.arch]
        self.dest = self.out / folder

    def mount(self, on=True, options="rw,nodev,nosuid,noexec,nosymfollow", part=None,
              path="/ZOCKO-MESSUNGEN/ASCHORBIT", library="ro", sub=False):
        self.active = on
        fd = os.open(self.games, os.O_DIRECTORY)
        try:
            mid = games._mount_id(fd).decode()
        finally:
            os.close(fd)
        text = f"{mid} 1 {self.number} /ROMs {self.games} {library},nosuid,noexec,nodev,nosymfollow - exfat /dev/sdb rw\n"
        if on:
            text += f"{mid} 1 {part or self.number} {path} {self.out} {options} - exfat /dev/sdb rw\n"
        if sub:
            text += f"13 1 {self.number} / {self.out}/other {options} - exfat /dev/sdb rw\n"
        self.info.write_text(text)

    def api(self, data):
        if data in (watch.START, watch.STOP):
            self.mount(data == watch.START)
        else:
            self.assertEqual(data, watch.STATUS)
        return dict(ok=True, active=True, measurements=self.active)

    def write(self, i):
        self.local.mkdir(parents=True, exist_ok=True)
        row = sample(i, self.machine)
        target = self.local / row["datei"]
        stage = self.local / ".tmp"
        stage.write_text(json.dumps(row))
        stage.rename(target)
        return target

    def test_enable_copy_retry_disable(self):
        self.assertFalse(kiosk.request(watch.SYNC)["ok"])
        self.assertFalse(kiosk.request(dict(watch.START,path="/tmp"))["ok"])
        self.assertFalse(kiosk.request({"action":watch.START["action"]})["ok"])
        local = self.write(1)
        self.assertEqual(kiosk.request(watch.START)["report"]["copied"], 1)
        self.assertEqual(kiosk.request(watch.STATUS)["report"]["copied"], 1)
        self.assertEqual((self.dest/local.name).read_bytes(), local.read_bytes())
        self.assertEqual(kiosk.request(watch.SYNC)["report"]["existing"], 1)
        self.assertFalse(kiosk.request(watch.STOP)["measurements"])
        self.assertFalse(kiosk.request(watch.SYNC)["ok"])
        self.assertTrue(local.exists())

    def test_mismatch_refused(self):
        self.write(1)
        for changes in (dict(options="rw,nodev,noexec,nosuid"),dict(options="ro"),
                        dict(library="rw"),dict(part="8:12"),dict(path="/ROMs"),dict(sub=True)):
            self.mount(**changes)
            self.assertIn("error", kiosk.request(watch.SYNC)["report"])
            self.assertFalse(self.dest.exists())

    def test_device_change_cannot_redirect_a_running_export(self):
        self.mount()
        with watch._target() as (_, original):
            pass
        self.write(1)
        (self.disk/"diskseq").write_text("99")
        with self.assertRaises(OSError):
            watch._sync(original)
        self.assertFalse(self.dest.exists())

    def test_game_lifetime_and_last_write(self):
        with patch.object(threading, "Thread") as mock, ExitStack() as session:
            watch.start(session)
            mock.assert_not_called()
        self.assertTrue(kiosk.request(watch.START)["ok"])
        with ExitStack() as session:
            watch.start(session)
            a = self.write(2)
            deadline = time.monotonic() + 5
            while not (self.dest/a.name).exists() and time.monotonic() < deadline:
                time.sleep(.025)
            self.assertEqual(a.read_bytes(), (self.dest/a.name).read_bytes())
            b = self.write(3)
        self.assertEqual(b.read_bytes(), (self.dest/b.name).read_bytes())
        self.assertEqual(len(list(self.dest.iterdir())), 2)
        self.assertFalse(any(t.name == "aschorbit-reports" for t in threading.enumerate()))

    def test_actual_launcher_hooks_only_aschorbit(self):
        import game_graphics, studio_games
        self.enterContext(patch.object(kiosk, "OS_ID", self.info))
        self.enterContext(patch.object(kiosk, "_game_cover", return_value=None))
        self.enterContext(patch.object(kiosk, "_zge_prepare", side_effect=lambda r,g,a,e,o:(a,e)))
        self.enterContext(patch.multiple(game_graphics,prepare=lambda a,*args,**kw:a,
                                         focus_pause=lambda a:a,with_meter=lambda a,g:a))
        self.enterContext(patch.object(kiosk.subprocess, "Popen", return_value=Mock()))
        observe = self.enterContext(patch.object(watch,"start"))
        for game, exe in (("aschorbit-free","ASCHORBIT"),("kardyron","KARDYRON")):
            with patch.object(studio_games, "launch",return_value=(self.home,{"ZOCKO_GAME_ID":game})):
                kiosk._launch_native(["/usr/lib/zocko/zge1/"+exe,"--","--zocko"])
        observe.assert_called_once()


if __name__ == "__main__":
    unittest.main()
