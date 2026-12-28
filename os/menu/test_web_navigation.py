"""One-way address delivery, including real Chromium native message frames."""
import json
import os
from pathlib import Path
import socket
import stat
import struct
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
from unittest.mock import patch

import stream_bridge
import web_navigation as nav
from test_stream_bridge import LocalPairs, native_stdin, frame

URL = "https://example.org/a?x=a%20b&y=c#item"


class Page(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.multiple(nav,ROOT=root,PROC=root,RUNTIME=root))
        self.proc = root/"111"
        self.proc.mkdir()
        (root/"zocko-web").mkdir()
        self.lock = root/"zocko-web/SingletonLock"
        self.cmd = self.proc/"cmdline"
        self.flags = ["/usr/lib/chromium/chromium","--class=ZockoBrowser",
                      "--user-data-dir="+str(root/"zocko-web"),"--",URL]
        self.write(self.flags)
        if os.getuid()!=1000 or os.geteuid()!=1000:
            self.enterContext(patch.object(nav, "endpoint", side_effect=lambda s: str(root/(s+".sock"))))
            self.enterContext(patch.object(nav, "profile",return_value="web"))

    def write(self, args):
        self.cmd.write_bytes(("\0".join(args)+"\0").encode())

    def test_isolation(self):
        host = json.loads((Path(__file__).resolve().parents[1]/"web-keyboard/org.zocko.web.json").read_text())
        self.assertEqual(host["allowed_origins"],[nav.ORIGIN])
        self.assertFalse(nav.navigate("web",URL))
        self.lock.symlink_to("zocko-111")
        self.assertTrue(nav.running("web"))
        self.assertFalse(nav.running("catalog"))
        self.assertRaises(ValueError,nav.navigate,"web",URL)  # No 2nd launch on bridge failure.
        for url in (None, {}, "http://example.org","https://user@example.org",URL+"\n",URL+"%0a",
                    "https://",URL+"x"*2048,"file:///tmp/x","javascript:alert(1)","https://example.org:0"):
            self.assertRaises(ValueError,nav.navigate,"web",url)
        self.assertRaises(ValueError,nav.navigate,"luna",URL)
        if os.getuid()!=1000:
            return
        self.assertEqual(nav.profile(111),"web")
        for flags in ([*self.flags[:3],"--type=renderer"], [*self.flags[:3],"--class=ZockoStream"],
                      [*self.flags[:2],"--",self.flags[2]], self.flags[0:1]+["--class=ZockoCatalog",self.flags[2]],
                      ["other",*self.flags[1:]]):
            self.write(flags)
            self.assertIsNone(nav.profile(111))
        self.write([self.flags[0],"--class=ZockoCatalog","--user-data-dir="+str(nav.ROOT/"zocko-browser")])
        self.assertEqual(nav.profile(111),"catalog")

    def test_one_page(self):
        self.lock.symlink_to("zocko-111")
        try:
            socket.socket(socket.AF_UNIX).close()
        except PermissionError:
            self.enterContext(patch.object(nav,"socket",LocalPairs()))
        read, write = os.pipe()
        reply, output = os.pipe()
        inp = self.enterContext(os.fdopen(read,"rb",buffering=0))
        out = self.enterContext(os.fdopen(output,"wb",buffering=0))
        answers = self.enterContext(os.fdopen(reply,"rb",buffering=0))
        self.enterContext(native_stdin(inp))
        native = SimpleNamespace(stdin=inp,stdout=SimpleNamespace(buffer=out))
        self.enterContext(patch.object(nav,"sys",native))
        self.enterContext(patch.object(stream_bridge,"sys",native))
        errors=[]
        def serve():
            try:
                nav.serve("web")
            except EOFError:
                pass
            except Exception as exc:
                errors.append(exc)
        def message():
            import select
            self.assertTrue(select.select([answers],[],[],2)[0],errors)
            length, = struct.unpack("=I",answers.read(4))
            return json.loads(answers.read(length))
        thread=threading.Thread(target=serve,daemon=True)
        thread.start()
        try:
            self.assertEqual(message(),{"ready":True})
            self.assertEqual(stat.S_IMODE(os.stat(nav.endpoint("web")).st_mode),0o600)
            with ThreadPoolExecutor(1) as pool:
                for seq,answer in enumerate((True,False,1,True),1):
                    result=pool.submit(nav.navigate,"web",URL)
                    self.assertEqual(message(),{"seq":seq,"url":URL})
                    os.write(write,frame(dict(seq=seq-1,ok=True))+frame(dict(seq=seq,ok=answer)))
                    if answer is True:
                        self.assertTrue(result.result(3))
                    else:
                        self.assertRaises(ValueError,result.result,3)
        finally:
            os.close(write)
            thread.join(2)
        self.assertFalse(thread.is_alive())
        self.assertFalse(errors)
        self.assertFalse(Path(nav.endpoint("web")).exists())


if __name__=="__main__":
    unittest.main()
