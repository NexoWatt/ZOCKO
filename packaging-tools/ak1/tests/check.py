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

def linux_disk():
    # AK1: 119.2 GiB SATA, EFI + Linux, no Microsoft partition.
    d=copy.deepcopy(base)
    d['size']=128_035_676_160
    boot,data=d['children']
    boot.update(size=512*app.MIB,fstype='vfat',parttype='c12a7328-f81f-11d2-ba4b-00a0c93ec93b')
    data.update(size=d['size']-514*app.MIB,fstype='ext4',parttype='0fc63daf-8483-4772-8e79-3d69d8477de4')
    return d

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
    def test_linux_ak1(self):
        d=linux_disk()
        self.assertTrue(candidate(d))
        with patch.object(app,'ask',return_value='2'),contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertIs(app.choose([dict(base,name='sdc'),d]),d)
        self.assertIn('/dev/sda',out.getvalue())
        self.assertIn('ext4',out.getvalue())
        self.assertNotIn('Windows',out.getvalue())
        self.assertFalse(candidate(d,source='8:1'))
        self.assertFalse(candidate(dict(d,tran='usb')))
    def test_blank_or_unrecognized(self):
        blank=base.copy()
        del blank['children']
        for d in [blank,dict(blank,children=[]),dict(blank,children=None),dict(blank,fstype='ext4'),
                  dict(blank,children=[dict(base['children'][0],parttype=None,fstype=None)])]:
            with self.subTest(disk=d),patch.object(app,'ask',return_value='1'):
                self.assertTrue(candidate(d))
                self.assertIs(app.choose([d]),d)
                self.assertFalse(candidate(d,source='8:0'))
                self.assertFalse(candidate(dict(d,rm=True)))
        self.assertTrue(candidate(dict(blank,name='nvme0n1',tran='nvme'),path='/sys/devices/pci/nvme/nvme0/nvme0n1'))
        self.assertTrue(candidate(dict(blank,name='mmcblk1',tran=None),path='/sys/devices/platform/mmc_host/mmc1/mmcblk1',typ='MMC'))
    def test_previous_installations(self):
        self.assertTrue(candidate(dict(base,children=base['children'][1:])))  # NTFS without recovery
        parts=[dict(base['children'][1],name=f'sda{i}',**{'maj:min':f'8:{i}'},fstype=fs,size=size*app.MIB)
               for i,((_,size,_),fs) in enumerate(zip(app.PARTS,['vfat','ext4','ext4','ext4']),1)]
        d=dict(base,children=parts)
        self.assertTrue(candidate(d))
        parts[-1]['mountpoints']=['/mnt/games']
        self.assertFalse(candidate(d))
    def test_no_targets(self):
        with patch.object(app,'ask') as ask,self.assertRaises(app.Stop) as exc:
            app.choose([])
        ask.assert_not_called()
        self.assertNotIn('Windows',str(exc.exception))
    def test_other_disks(self):
        for k,v in [('rm',True),('ro',True),('type','part'),('size',7999999999),('log-sec',4096),('size',2**41+1),('tran','usb'),('mountpoints',['/run/archiso/bootmnt']),('name','../sda')]:
            self.assertFalse(candidate(dict(base,**{k:v})),k)
        self.assertFalse(candidate(base,source='8:0'))
        self.assertFalse(candidate(base,source='8:1'))
        self.assertFalse(candidate(base,path='/sys/devices/pci/usb1/ata1/sda'))
        self.assertFalse(candidate(dict(base,name='mmcblk0'),path='/sys/devices/platform/mmc_host/mmc/blk',typ='SD'))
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
        for k,v in [('type','crypt'),('mountpoints',['/boot']),('ro',True),('mountpoints',['[SWAP]'])]:
            d=linux_disk()
            d['children'][1][k]=v
            self.assertFalse(candidate(d))
        d=linux_disk()
        del d['children'][1]['mountpoints']
        self.assertFalse(candidate(d))
    def test_choose(self):
        for word in ['', '-1','99','0','sda','Ja']:
            with patch.object(app,'ask',return_value=word),self.assertRaises(app.Stop):
                app.choose([base])
        with patch.object(app,'ask',return_value='1'):
            self.assertEqual(app.choose([base]),base)
    def test_two_confirmations(self):
        # Exercise the actual console parser so partial or padded answers cannot pass.
        with (patch.object(app.termios,'tcflush') as flush,patch.object(app.os,'ttyname',return_value='/dev/tty1'),
              patch.object(app.Path,'read_text',return_value='tty1\n')):
            for yes in ['Ja','ja','jA','JA']:
                with (self.subTest(yes=yes),patch('builtins.input',side_effect=[yes,yes]) as reply,
                      contextlib.redirect_stdout(io.StringIO()) as out):
                    flush.reset_mock()
                    app.confirm(base)
                    self.assertEqual(flush.call_count,2)
                    self.assertEqual(reply.call_count,2)
                    self.assertIn('1/2',reply.call_args_list[0].args[0])
                    self.assertIn('2/2',reply.call_args_list[1].args[0])
                    self.assertEqual(out.getvalue().count('/dev/sda'),2)
            for invalid in ['', 'Nein','n','J','1','yes','ja ja','ja!',' Ja','ja ','BACKUP','LOESCHEN 123456']:
                for answers in [[invalid],['Ja',invalid]]:
                    with self.subTest(answers=answers),patch('builtins.input',side_effect=answers) as reply:
                        with self.assertRaises(app.Stop):
                            app.confirm(base)
                        self.assertEqual(reply.call_count,len(answers))
    def test_inactive_console(self):
        with (patch.object(app.termios,'tcflush'),patch.object(app.os,'ttyname',return_value='/dev/tty1'),
              patch.object(app.Path,'read_text',side_effect=['tty1\n','tty2\n']),
              patch('builtins.input',side_effect=['Ja','Ja']),self.assertRaises(app.Stop)):
            app.confirm(base)
    def test_abort_before_open(self):
        d=linux_disk()
        for answers in [[''],['1',''],['1','Nein'],['1','Ja',''],['1','Ja','Nein'],['1','Ja','Ja']]:
            # Even two affirmative answers must fail if the disk changed after selection.
            with (self.subTest(answers=answers),patch.object(app,'local_console'),
                  patch.object(app.shutil,'which',return_value='tool'),patch.object(app,'authenticated'),
                  patch.object(app,'stream'),patch.object(app,'candidates',side_effect=[[d],[dict(d,seq=5)]]) as scan,
                  patch.object(app,'ask',side_effect=answers) as ask,patch.object(app.os,'open') as op):
                with self.assertRaises(app.Stop):
                    app.main()
                self.assertEqual(ask.call_count,len(answers))
                self.assertEqual(scan.call_count,2 if answers.count('Ja')==2 else 1)
                op.assert_not_called()
    def test_open_only_confirmed_target(self):
        d=linux_disk()
        other=dict(base,name='sdc',seq=8)
        # Stop at the first open. No real device is touched, even if the order changes.
        with (patch.object(app,'local_console'),patch.object(app.shutil,'which',return_value='tool'),
              patch.object(app,'authenticated'),patch.object(app,'stream'),
              patch.object(app,'candidates',side_effect=[[other,d],[d,other]]) as scan,
              patch.object(app,'ask',side_effect=['2','Ja','ja']) as ask,
              patch.object(app.os,'open',side_effect=OSError('simulated open')) as op):
            with self.assertRaisesRegex(OSError,'simulated open'):
                app.main()
            self.assertEqual(ask.call_count,3)
            self.assertEqual(scan.call_count,2)
            op.assert_called_once_with('/dev/sda',os.O_EXCL|os.O_RDWR|os.O_NOFOLLOW|os.O_CLOEXEC)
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
        self.assertEqual(app.IMAGE,'ZOCKO-OS-0.12.45-PC-x86_64.img.zst')
        self.assertIn(str(app.APP/'install.py'),(ROOT/'live/sysrescue.d/950-zocko.yaml').read_text())
        with self.assertRaises(app.Stop):app.local_console()

if __name__=='__main__':
    with contextlib.redirect_stdout(io.StringIO()):
        unittest.main(verbosity=2)
