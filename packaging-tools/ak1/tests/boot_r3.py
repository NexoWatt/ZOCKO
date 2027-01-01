"""Ephemeral QEMU smoke test. Never attach physical disks or use host input devices."""
import json, os, re, socket, struct, subprocess as sp, tempfile, time
from pathlib import Path
from PIL import Image, ImageOps

iso = Path("dist/ZOCKO-OS-0.12.45-PC-AK1-Installer-r3.iso").resolve(strict=True)
assert iso.is_file() and 2_000_000_000 < iso.stat().st_size < 2**31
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
    nvme = os.environ.get('PC_TYPE') == 'nvme-uefi'
    print('Q35 / USB / EFI + ext4 /',accel,os.environ.get('PC_TYPE'))
    hardware = ['-device','ide-hd,drive=target,bus=ide.0,serial=ZOCKO-R3-TEST,bootindex=2']
    if nvme:
        import shutil
        shutil.copyfile('/usr/share/OVMF/OVMF_VARS_4M.fd','vars.fd')
        hardware = ['-drive','if=pflash,format=raw,unit=0,file=/usr/share/OVMF/OVMF_CODE_4M.fd,readonly=on',
            '-drive','if=pflash,format=raw,unit=1,file=vars.fd',
            '-device','nvme,drive=target,serial=ZOCKO-R3-TEST,bootindex=2']
    proc=sp.Popen(['qemu-system-x86_64','-machine','q35,accel='+accel,'-cpu','host' if accel=='kvm' else 'max',
        '-m','4608','-smp','2','-nic','none','-display','none','-no-reboot','-serial','file:serial.log',
        '-qmp','unix:monitor,server=on,wait=off','-device','qemu-xhci',
        '-drive','if=none,id=stick,format=raw,readonly=on,file='+str(iso),
        '-device','usb-storage,drive=stick,bootindex=1,removable=on',
        '-drive','if=none,id=target,format=raw,file=sata.raw,discard=unmap,detect-zeroes=unmap',
        *hardware])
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
        def press(key):
            send('human-monitor-command',**{'command-line':'sendkey '+key+' 65'})
            time.sleep(.15)
        def line(s):
            for ch in s+'\n':
                key={' ':'spc','\n':'ret'}.get(ch,'shift-'+ch.lower() if ch.isupper() else ch)
                press(key)
        def console():
            # Read text via virtual serial port using the secondary guest VT.
            # The installer stays on tty1, where prompts are answered.
            log=Path('serial.log')
            pos=log.stat().st_size
            press('alt-f2')
            time.sleep(2)
            for ch in 'dd if=/dev/vcs1 of=/dev/ttyS0':
                press({' ':'spc','=':'shift-0','/':'shift-7','y':'z','S':'shift-s'}.get(ch,ch))
            press('ret')
            time.sleep(3)
            press('alt-f1')
            time.sleep(1)
            raw=log.read_bytes()[pos:].decode(errors='replace')
            return ' '.join(raw.split())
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
        wait('Ziellaufwerk|Ziel.{0,3}aufwerk|[Ll]aufwerk[s5] ein|[Zz]iel.{1,5}werk|[Nn]ummer des',230)
        txt=console().lower()
        print('Console:',txt[-800:])
        if 'ziellaufwerk' not in txt:txt=screen().lower()
        assert 'ext4' in txt and ('127.5' in txt or '128.0' in txt) and 'sdb' not in txt
        assert ('nvme' in txt if nvme else 'sda' in txt)
        assert disk.stat().st_size == size
        assert '0.12.45' in txt and 'installer r3' in txt
        line('1')
        time.sleep(2)
        text=console()
        print('Prompt 1:',text[-300:])
        assert '1/2 Sind alle wichtigen Daten gesichert?' in text and 'Ja/Nein' in text
        line('Ja')
        time.sleep(2)
        text=console()
        print('Prompt 2:',text[-350:])
        assert '2/2 Dieses Laufwerk jetzt loeschen' in text and 'Ja/Nein' in text
        with disk.open('rb') as current:
            current.seek(512)
            assert current.read(8)==b'EFI PART'
        print('Old GPT intact after first Ja')
        line('ja')
        wait('Zum Ausschalten Enter|vollstaendig zurueckgelesen|Erst nach dem Ausschalten',600)
        line('')
        assert proc.wait(timeout=45)==0
        validate(disk)
        # Reboot the freshly installed disk without the USB drive, testing
        # the kernel and initramfs from slot A, including the storage driver.
        print("Restart from internal storage only")
        logfile=Path('firstboot.log')
        reboot=sp.Popen(['qemu-system-x86_64','-machine','q35,accel=tcg',
            '-cpu','max','-m','4096','-smp','2',
            '-nic','none','-display','none','-no-reboot','-smbios','type=1,manufacturer=QEMU',
            '-serial','file:firstboot.log','-drive','if=none,id=target,format=raw,file=sata.raw',
            *hardware])
        try:
            end=time.monotonic()+250
            while time.monotonic()<end:
                time.sleep(3)
                serial=logfile.read_bytes() if logfile.exists() else b''
                if b'ZOCKO OS - system' in serial or reboot.poll() is not None:break
            print(serial[-1800:])
            assert b'ZOCKO OS - slot A' in serial and b'ZOCKO OS - system' in serial
            print('Kernel in slot A found and mounted the installed ZOCKO system without USB')
        finally:
            if reboot.poll() is None:reboot.kill()
            reboot.wait()
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()

with tempfile.TemporaryDirectory() as temp:
    os.chdir(temp)
    boot()
