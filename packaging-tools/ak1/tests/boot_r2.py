"""Ephemeral QEMU smoke test. Never attach physical disks or use host input devices."""
import json, os, re, socket, struct, subprocess as sp, tempfile, time
from pathlib import Path
from PIL import Image, ImageOps

iso = Path("dist/ZOCKO-OS-0.12.43-AK1-Installer-r2.iso").resolve(strict=True)
assert iso.is_file() and iso.stat().st_size == 2047148032
assert not os.geteuid() == 0
size = 128035676160

def run(*cmd, **kw):
    return sp.run(cmd, check=True, **kw)

def validate(disk):
    with open(disk, 'rb') as f:
        mbr=f.read(512)
        assert mbr[510:]==b'\x55\xaa'
        parts=[struct.unpack_from('<B3xII', mbr, 450+i*16) for i in range(4)]
        print('MBR',parts)
        assert [p[0] for p in parts]==[12,131,131,131]
        assert [p[1] for p in parts]==[2048,5121*2048,10241*2048,15361*2048]
        assert sum(parts[-1][1:])*512==size//1048576*1048576
        f.seek(parts[-1][1]*512+1024)
        sb=f.read(1024)
        assert sb[120:129]==b'ZOCKODATA'
        assert (int.from_bytes(sb[4:8],'little')*(1024<<int.from_bytes(sb[24:28],'little')))==parts[-1][2]*512
        f.seek(-1048576,2)
        assert not any(f.read())
        print('New ZOCKODATA covers available space, no old GPT at end')

def boot():
    disk=Path('sata.raw')
    with disk.open('xb') as f:
        f.truncate(size)
    assert disk.is_file()
    run('sfdisk','sata.raw',input='label: gpt\nstart=2048, size=1048576, type=U\nstart=1050624, type=L\n',text=True)
    run('mkfs.fat','-F','32','--offset=2048','sata.raw','524288')
    run('mkfs.ext4','-q','-F','-E','offset=537919488,nodiscard','-b','4096','sata.raw',str((size-537919488-1048576)//4096))
    assert disk.stat().st_size==size
    accel='kvm' if os.access('/dev/kvm',os.R_OK|os.W_OK) else 'tcg'
    print('Q35 / SATA / USB / EFI + ext4 /',accel)
    proc=sp.Popen(['qemu-system-x86_64','-machine','q35,accel='+accel,'-cpu','host' if accel=='kvm' else 'max',
        '-m','4608','-smp','2','-nic','none','-display','none','-no-reboot','-serial','file:serial.log',
        '-qmp','unix:monitor,server=on,wait=off','-device','qemu-xhci',
        '-drive','if=none,id=stick,format=raw,readonly=on,file='+str(iso),
        '-device','usb-storage,drive=stick,bootindex=1,removable=on',
        '-drive','if=none,id=target,format=raw,file=sata.raw,discard=unmap,detect-zeroes=unmap',
        '-device','ide-hd,drive=target,bus=ide.0,serial=ZOCKO-R2-TEST,bootindex=2'])
    try:
        time.sleep(2)
        sock=socket.socket(socket.AF_UNIX)
        sock.settimeout(12)
        sock.connect("monitor")
        stream=sock.makefile('rb')
        assert 'QMP' in json.loads(stream.readline())
        def send(cmd,**args):
            sock.sendall(json.dumps(dict(execute=cmd,arguments=args)).encode()+b'\n')
            while True:
                answer=json.loads(stream.readline())
                if 'event' in answer:continue
                assert 'return' in answer,answer
                return answer['return']
        send('qmp_capabilities')
        def line(s):
            for ch in s+'\n':
                key={' ':'spc','\n':'ret'}.get(ch,'shift-'+ch.lower() if ch.isupper() else ch)
                send('human-monitor-command',**{'command-line':'sendkey '+key+' 65'})
                time.sleep(.15)
        def screen():
            send('screendump',filename='screen.ppm')
            im=Image.open('screen.ppm').convert('L')
            im=ImageOps.invert(im.point(lambda v: 0 if v<80 else 255))
            im.resize((im.width*2,im.height*2),0).save('snap.png')
            return sp.check_output(['tesseract','snap.png','stdout','--psm','6'],stderr=sp.DEVNULL,text=True)
        def wait(pattern,timeout):
            end=time.monotonic()+timeout
            last=''
            while time.monotonic()<end:
                time.sleep(4)
                txt=screen()
                if txt!=last: print(txt[-1300:]);last=txt
                match=re.search(pattern, txt, re.I)
                if match:return match
                if 'Vorgang beendet' in txt:raise RuntimeError('Installer stopped')
            raise TimeoutError(pattern)
        wait('Ziellaufwerk|Ziel.{0,3}aufwerk',430)
        txt=screen().lower()
        assert 'ext4' in txt and '128' in txt and 'sda' in txt and 'sdb' not in txt
        line('1')
        wait('BACKUP',30)
        line('BACKUP')
        code=wait(r'LOESCHEN\s+(\d{6})',30).group(1)
        line('LOESCHEN '+code)
        wait('Zum Ausschalten AUS|AUS eingeben',600)
        line('AUS')
        assert proc.wait(timeout=45)==0
        validate(disk)
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()

with tempfile.TemporaryDirectory() as temp:
    os.chdir(temp)
    boot()
