"""Use ZOCKO's real OTA parser, a synthetic MBR and mock filesystem tools. Never open devices."""
from pathlib import Path
import tempfile,hashlib,os,struct,sys,unittest,shutil,subprocess
from unittest.mock import patch
from check import image,app,ROOT
sys.path.insert(0,str(ROOT.parents[1]/'os'))
import ota, slots
class Test(unittest.TestCase):
    def test_slots(self):
        self.assertEqual(list(slots.image_parts('x86_64')),app.PARTS)
        self.assertEqual(app.RAW,slots.image_bytes('x86_64'))
        self.assertEqual(app.RAW,17*1024**3)
        self.assertEqual(app.PARTS[0],(1,5120,12))
        self.assertEqual(app.PARTS[1:3],[(5121,5120,131),(10241,5120,131)])
        self.assertEqual(slots.image_bytes('aarch64'),7*1024**3)
        self.assertEqual(slots.marker('x86_64').encode(),app.TAG)
        self.assertEqual(slots.SLOTS,{'A':2,'B':3})
        original=image(app.MIB*2)
        for size in (32_000_000_000,48_000_000_000,64_000_000_000,128_035_676_160,256*1024**3,512*1024**3,1<<41):
            with tempfile.TemporaryFile() as reg:
                reg.write(original)
                reg.flush()
                fd=reg.fileno()
                before=ota.layout(original[:512],size//512,app.TAG,'x86_64')
                result=app.extend_table(fd,size)
                after=os.pread(fd,len(original),0)
                self.assertEqual(after[:506],original[:506])
                self.assertEqual(after[510:],original[510:])
                self.assertEqual(result,before[1])
                self.assertEqual(result,app.data_sectors(size))
                self.assertEqual(result*512,(min(size,2**41-app.MIB)//app.MIB-15361)*app.MIB)
                self.assertEqual(ota.layout(after[:512],size//512,app.TAG,'x86_64'),(result,result))
                self.assertGreaterEqual(result,before[0])
    def test_extension(self):
        with tempfile.TemporaryFile() as reg:
            fd=reg.fileno()
            sb=bytearray(1024)
            sb[56:58]=b'\x53\xef'
            sb[120:129]=b'ZOCKODATA'
            struct.pack_into('<I',sb,4,8192)
            struct.pack_into('<I',sb,24,2)
            os.pwrite(fd,sb,1024)
            self.assertEqual(app.fs_size(fd),32*app.MIB)
            with patch.object(app.sp,'run',return_value=subprocess.CompletedProcess([],1)):
                with self.assertRaises(app.Stop):app.resize_fs(fd,64*app.MIB)
            with patch.object(app.sp,'run',return_value=subprocess.CompletedProcess([],0)):
                with self.assertRaises(app.Stop):app.resize_fs(fd,64*app.MIB)
            def simulate(args,**kw):
                self.assertEqual(kw['pass_fds'],(fd,))
                if args[0]=='resize2fs':os.pwrite(fd,struct.pack('<I',16384),1028)
                return subprocess.CompletedProcess(args,0)
            with patch.object(app.sp,'run',side_effect=simulate) as tool:
                app.resize_fs(fd,64*app.MIB)
                self.assertEqual(tool.call_count,3)
            os.pwrite(fd,b'CORRUPT',1144)
            with self.assertRaises(app.Stop):app.fs_size(fd)
    @unittest.skipUnless(all(shutil.which(x) for x in ('mke2fs','e2fsck','resize2fs')),'ext4 tools not installed')
    def test_actual_ext4_file(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'sample.ext4'
            with p.open('w+b') as f:
                f.truncate(32*app.MIB)
                subprocess.run(['mke2fs','-q','-F','-t','ext4','-O','^orphan_file','-m','0','-L','ZOCKODATA',str(p)],check=True)
                f.truncate(96*app.MIB)
                app.resize_fs(f.fileno(),96*app.MIB)
                self.assertEqual(app.fs_size(f.fileno()),96*app.MIB)
if __name__=='__main__':unittest.main(verbosity=2)
