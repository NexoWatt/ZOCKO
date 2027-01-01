"""Simulated disks and a temporary ordinary file. No block device access."""
import sys, os, copy, unittest, tempfile, subprocess, hashlib, struct, io, contextlib, fcntl
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'live/ZOCKO'))
import install as app

base={'name':'sda','type':'disk','maj:min':'8:0','ro':False,'rm':False,'size':120000000000,'tran':'sata',
      'log-sec':512,'mountpoints':[None],'model':'AK1','serial':'ABC123','seq':4,'children':[
      {'name':'sda1','maj:min':'8:1','size':16000000,'type':'part','ro':False,'mountpoints':[None],'parttype':'e3c9e316-0b5c-4db8-817d-f92df00215ae'},
      {'name':'sda2','maj:min':'8:2','size':110000000000,'type':'part','ro':False,'mountpoints':[None],'fstype':'ntfs'}]}
candidate=lambda d,source='8:17',path='/sys/devices/pci/ata1/host0/block/sda',typ='':app.eligible(d,source,path,typ)
def image(size):
    b=bytearray(size)
    for i,(start,count,typ) in enumerate(app.PARTS):
        struct.pack_into('<B3xB3xII',b,446+16*i,0 if i else 128,typ,start*2048,count*2048)
    b[510:512]=b'\x55\xaa'
    b[2047*512:2047*512+32]=app.TAG
    b[app.MIB:app.MIB+6]=b'ZOCKO!'
    return b

class Check(unittest.TestCase):
    def test_allowed(self):
        self.assertTrue(candidate(base))
        self.assertTrue(candidate(dict(base,name='nvme0n1',tran='nvme'),path='/sys/devices/pci/nvme/nvme0/nvme0n1'))
        self.assertTrue(candidate(dict(base,name='mmcblk1',tran=None),path='/sys/devices/platform/mmc_host/mmc1/mmcblk1',typ='MMC'))
        d=copy.deepcopy(base)
        d['children'][1]['fstype']='BitLocker'
        self.assertTrue(candidate(d))
    def test_other_disks(self):
        for k,v in [('rm',True),('ro',True),('type','part'),('size',7999999999),('log-sec',4096),('size',2**41+1),('tran','usb'),('mountpoints',['/run/archiso/bootmnt']),('name','../sda')]:
            self.assertFalse(candidate(dict(base,**{k:v})),k)
        self.assertFalse(candidate(base,source='8:0'))
        self.assertFalse(candidate(base,source='8:1'))
        self.assertFalse(candidate(base,path='/sys/devices/pci/usb1/ata1/sda'))
        self.assertFalse(candidate(dict(base,name='mmcblk0'),path='/sys/devices/platform/mmc_host/mmc/blk',typ='SD'))
        self.assertFalse(candidate(dict(base,children=base['children'][1:])))
    def test_old_disk_too_small(self):
        for size in (8_000_000_000,16_000_000_000,app.RAW-512,app.RAW,app.RAW+app.MIB-512):
            self.assertFalse(candidate(dict(base,size=size)))
        self.assertTrue(candidate(dict(base,size=32_000_000_000)))
    def test_reject_legacy_image(self):
        b=image(2*app.MIB)
        old=[(1,3072,12),(3073,1024,131),(4097,1024,131),(5121,2047,131)]
        for i,(start,count,typ) in enumerate(old):
            struct.pack_into('<B3xB3xII',b,446+16*i,0 if i else 128,typ,start*2048,count*2048)
        with self.assertRaises(app.Stop):app.layout(b)
    def test_reject_5_1_1_draft(self):
        b=image(2*app.MIB)
        old=[(1,5120,12),(5121,1024,131),(6145,1024,131),(7169,2047,131)]
        for i,(start,count,typ) in enumerate(old):
            struct.pack_into('<B3xB3xII',b,446+16*i,0 if i else 128,typ,start*2048,count*2048)
        with self.assertRaises(app.Stop):app.layout(b)
    def test_mount_or_swap(self):
        for k,v in [('type','crypt'),('mountpoints',['/boot']),('ro',True),('mountpoints',['[SWAP]']),('fstype','ext4')]:
            d=copy.deepcopy(base)
            d['children'][1][k]=v
            self.assertFalse(candidate(d))
    def test_confirm(self):
        with patch.object(app.secrets,'randbelow',return_value=234567):
            for vals in [[''],['BACKUP',''],['BACKUP','LOESCHEN 333333'],['JA','LOESCHEN 334567']]:
                with patch.object(app,'ask',side_effect=vals),self.assertRaises(app.Stop):
                    app.confirm(base)
            with patch.object(app,'ask',side_effect=['BACKUP','LOESCHEN 334567']):
                app.confirm(base)
        for word in ['', '-1','99','0','sda']:
            with patch.object(app,'ask',return_value=word),self.assertRaises(app.Stop):
                app.choose([base])
        with patch.object(app,'ask',return_value='1'):
            self.assertEqual(app.choose([base]),base)
    def test_replaced(self):
        self.assertNotEqual(app.identity(base),app.identity(dict(base,seq=5)))
        with tempfile.TemporaryFile() as reg,self.assertRaises(app.Stop):
            app.check_fd(reg.fileno(),base)
    def test_layout(self):
        b=image(2*app.MIB)
        app.layout(b)
        for byte in [510,446,450,455,2047*512]:
            b[byte]^=255
            with self.assertRaises(app.Stop):app.layout(b)
            b[byte]^=255
    def test_signing_transfer(self):
        sz=9*app.MIB
        plain=image(sz)
        with tempfile.TemporaryDirectory() as name,patch.object(app,'RAW',sz):
            t=Path(name)
            image_path=t/app.IMAGE
            sig=t/(app.IMAGE+'.sig')
            key=t/'update-public.pem'
            priv=t/'priv'
            def cmd(*args,**kwargs):return subprocess.check_output(args,stderr=subprocess.DEVNULL,**kwargs)
            image_path.write_bytes(cmd('zstd','-q','-c',input=plain))
            cmd('openssl','genpkey','-algorithm','RSA','-pkeyopt','rsa_keygen_bits:2048','-out',priv)
            cmd('openssl','pkey','-in',priv,'-pubout','-out',key)
            cmd('openssl','dgst','-sha256','-sign',priv,'-out',sig,image_path)
            with self.assertRaises(app.Stop),app.authenticated(t):pass
            with patch.object(app,'PUBSHA',hashlib.sha256(key.read_bytes()).hexdigest()):
                with app.authenticated(t) as data, tempfile.TemporaryFile() as reg:
                    self.assertRaises(OSError,os.write,data.fileno(),b'x')
                    want=app.stream(data,'check')
                    self.assertEqual(want,hashlib.sha256(plain).digest())
                    size=sz+2*app.MIB
                    reg.write(b'Y'*size)
                    reg.flush()
                    with patch.object(fcntl,'ioctl',return_value=0):
                        app.transfer(data,reg.fileno(),size,want)
                    self.assertEqual(os.pread(reg.fileno(),sz,0),plain)
                    self.assertEqual(os.pread(reg.fileno(),app.MIB,size-app.MIB),bytes(app.MIB))
                    self.assertEqual(os.pread(reg.fileno(),app.MIB,sz),b'Y'*app.MIB)
                    os.pwrite(reg.fileno(),b'BAD',sz-3)
                    with self.assertRaises(app.Stop):app.readback(reg.fileno(),want)
                    with patch.object(app,'RAW',sz+1),self.assertRaises(app.Stop):app.stream(data,'check')
                    with patch.object(app,'RAW',sz-1),self.assertRaises(app.Stop):app.stream(data,'check')
                image_path.write_bytes(image_path.read_bytes()+b'x')
                with self.assertRaises(app.Stop),app.authenticated(t):pass
    def test_material(self):
        self.assertEqual(hashlib.sha256((ROOT.parents[1]/'linux/update-public.pem').read_bytes()).hexdigest(),app.PUBSHA)
        self.assertEqual(app.IMAGE,'ZOCKO-OS-0.12.43-PC-x86_64.img.zst')
        self.assertIn(str(app.APP/'install.py'),(ROOT/'live/sysrescue.d/950-zocko.yaml').read_text())
        with self.assertRaises(app.Stop):app.local_console()

if __name__=='__main__':
    with contextlib.redirect_stdout(io.StringIO()):
        unittest.main(verbosity=2)
