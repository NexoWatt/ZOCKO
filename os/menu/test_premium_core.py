"""Drive the real launcher-to-worker socket and private staging with a fixture."""
from contextlib import ExitStack, contextmanager
import base64
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import premium_core as core

ID = "rom:"+"b"*32
OPEN = dict(action="open", confirm="yes", id=ID)
WORKER = """
import os,socket,struct,sys
from pathlib import Path
game=Path(sys.argv[2])
assert game.parent==Path.cwd() and game.read_bytes()==b'A'*8192
assert not os.stat(game).st_mode & 0o077
assert 'LD_PRELOAD' not in os.environ
with socket.socket(fileno=int(sys.argv[3])) as s:
    s.sendall(b'ZS01')
    while True:
        pkt=s.recv(8,socket.MSG_WAITALL)
        if not pkt: break
        a,b,c,d=struct.unpack('<4H',pkt)
        if a==1234:
            s.sendall(struct.pack('<6I',1200,2,2,60000,48000,0))
            break
        s.sendall(struct.pack('<6I4H2h',2,2,2,60000,48000,1,a,b,c,d,300,-300))
"""


def setup(stack):
    temp=Path(stack.enter_context(tempfile.TemporaryDirectory()))
    worker=temp/'worker.py'
    worker.write_text(WORKER)
    entry=Path("snes/test.sfc")
    (temp/entry.parent).mkdir()
    (temp/entry).write_bytes(b'A'*8192)
    @contextmanager
    def directory(folder):
        fd=os.open(folder,os.O_DIRECTORY|os.O_NOFOLLOW)
        try:
            yield fd
        finally:
            os.close(fd)
    server=SimpleNamespace(sd=SimpleNamespace(lookup=lambda key:(temp,entry) if key==ID else (None,None)),
                           usb_games=SimpleNamespace(lookup=lambda key:(None,None)))
    api=SimpleNamespace(directory=directory,usb_games=SimpleNamespace(ROOT=temp/"usb"),ROM_HOME=temp,
                        scan_games=lambda:({},False),system_key=lambda k:k,file_stamp=lambda info:info.st_ino)
    stack.enter_context(patch.multiple(core, USER=os.getuid(),WORKER=worker))
    stack.enter_context(patch.object(core,'_core',return_value=temp/'bsnes_libretro.so'))
    session=core.Session()
    stack.callback(session.close)
    return session, lambda data:session.handle(data,server,api),temp/entry


class PrivateGame(unittest.TestCase):
    def setUp(self):
        stack=ExitStack()
        self.addCleanup(stack.close)
        self.session,self.call,self.source=setup(stack)

    def test_scoped_frame_and_cleanup(self):
        start=self.call(OPEN)
        self.assertTrue(start['ok'],start)
        self.assertEqual(start["system"],"snes")
        self.assertFalse(self.call(OPEN)['ok'])
        query=dict(action="frame",session=start['session'],pads=[15,1024,0,0],steps=2)
        for override in [dict(session="other"),dict(core='untrusted'),dict(steps=4),dict(steps=True),
                         dict(pads=[-1,0,0,0]),dict(pads=[65535]*4),dict(pads=[1,0,1,0])]:
            self.assertFalse(self.call(dict(query,**override))["ok"])
        self.assertTrue(self.call(dict(action="hold",session=start["session"]))["ok"])
        frame=self.call(query)
        self.assertEqual(base64.b64decode(frame['pixels']),bytes([15,0,0,4,0,0,0,0]))
        self.assertEqual(len(base64.b64decode(frame['audio'])),8)
        self.assertTrue(self.call(dict(action="stop",session=start['session']))['ok'])
        self.assertIsNone(self.session.running)
        self.assertFalse(self.call(query)['ok'])
        self.assertTrue(self.source.exists())

    def test_game_and_worker_boundaries(self):
        for data in [None,{},dict(OPEN,id="/tmp/game"),dict(OPEN,core="psx"),dict(OPEN,confirm="no")]:
            self.assertFalse(self.call(data)['ok'])
        start=self.call(OPEN)
        self.assertFalse(self.call(dict(action="frame",session=start['session'],pads=[1234,0,0,0],steps=1))["ok"])
        self.assertIsNone(self.session.running)
        self.source.unlink()
        self.source.symlink_to(__file__)
        self.assertFalse(self.call(OPEN)['ok'])
        self.assertIsNone(self.session.running)


if __name__=="__main__":
    unittest.main()
