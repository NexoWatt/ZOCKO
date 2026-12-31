"""Exercise the actual staged shell wrapper against a non-executing glibc stub."""
import os,subprocess,sys,tempfile,unittest
from pathlib import Path
class Wrapper(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root=Path(d.name)
        from unittest.mock import patch
        with patch.object(sys,'path',[str(source/'os/zge'),*sys.path]):
            import driver
        driver.stage(self.root)
        self.zge=self.root/'zge-mesa'
        self.assertTrue((self.zge/'manifest.json').is_file())
        self.wrapper=self.root/'wrapper'
        script=(source/'os/retro-runtime/zocko-retro').read_text()
        self.wrapper.write_text(script.replace('/opt/zocko-retro',str(self.root))
                .replace('/usr/share/zocko/linux/zge-mesa',str(self.zge))
                .replace('@LOADER@','ld-linux-aarch64.so.1'))
        stub=self.root/'lib/ld-linux-aarch64.so.1'
        stub.parent.mkdir()
        stub.write_text("""#!/bin/sh
printf '%s\\n' "${VK_DRIVER_FILES-none}" "${LIBGL_DRIVERS_PATH-none}" "${MESA_LOADER_DRIVER_OVERRIDE-none}" "$@"
""")
        stub.chmod(0o700)
    def route(self,core,version):
        command=['sh',str(self.wrapper),'--appendconfig','/user/test.cfg','-L',
             str(self.root/('cores/'+core+'_libretro.so')),'/tmp/games/rom with spaces']
        out=subprocess.check_output(command,text=True,env={'PATH':os.defpath,'ZGE_DRIVER':version}).splitlines()
        self.assertEqual(out[-3:],command[-3:])
        self.assertEqual(out[3:5],['--inhibit-cache','--library-path'])
        return out
    def test_stock(self):
        for version in ('','0.1.1'):
            for core in ('mupen64plus_next','play','xemu','xenia_edge'):
                out=self.route(core,version)
                self.assertNotIn(str(self.zge),str(out))
                self.assertEqual(out[5],str(self.root/'lib'))
    def test_base_selected_by_auto(self):
        stub=self.root/'lib/ld-linux-aarch64.so.1'
        stub.write_text('#!/bin/sh\necho "$ZGE_OPT $ZGE_BO_PROBES"\n')
        for opt,want in [('0','0 1'),('1','1 3')]:
            out=subprocess.check_output(['sh',str(self.wrapper),'-L','/core','/rom'],
                text=True,env={'PATH':os.defpath,'ZGE_DRIVER':'0.4.0','ZGE_OPT':opt})
            self.assertEqual(out.strip(),want)
    def test_n64(self):
        out=self.route('mupen64plus_next','0.4.0')
        self.assertEqual(out[1],str(self.zge/'dri'))
        self.assertEqual(out[5],str(self.zge)+':'+str(self.root/'lib'))
        self.assertEqual(out[6],str(self.root/'retroarch-gles3'))
    def test_play(self):
        out=self.route('play','0.4.0')
        self.assertEqual(out[:3],[str(self.zge/'broadcom_icd.json'),str(self.zge/'dri'),'zink'])
        self.assertEqual(out[5],str(self.zge)+':'+str(self.root/'lib'))
        self.assertEqual(out[8],'/user/test.cfg|'+str(self.root/'play.cfg'))
    def test_xbox(self):
        for core in ('xemu','xenia_edge'):
            out=self.route(core,'0.4.0')
            self.assertEqual(out[0],str(self.zge/'broadcom_icd.json'))
            self.assertEqual(out[8],'/user/test.cfg|'+str(self.root/'xbox-vulkan.cfg'))
if __name__=='__main__':
    source=Path(__file__).resolve().parents[3]
    unittest.main()
