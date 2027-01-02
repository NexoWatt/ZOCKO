#!/usr/bin/env python3
"""Offline PC and AK1 installer. Requires a local Linux virtual console and a signed PC image.
Only an explicitly selected, idle internal disk is eligible. No unattended mode.
"""
from pathlib import Path
import contextlib, fcntl, hashlib, json, os, re, stat, struct, subprocess as sp
import sys, tempfile, termios, shutil

MEDIA = Path('/run/archiso/bootmnt')
APP = MEDIA / 'ZOCKO'
IMAGE = 'ZOCKO-OS-0.12.53-PC-x86_64.img.zst'
PUBSHA = '96de2e687062d7aacedac1304ebc124e7eeb49e5dc0597fa38814e317789f96d'
MIB = 1024**2
RAW = 17 * 1024 * MIB
CHUNK = 4 * MIB
TAG = hashlib.sha256(b'ZOCKO OS / AB1 / x86_64').hexdigest()[:32].encode()
PARTS = [(1,5120,12),(5121,5120,131),(10241,5120,131),(15361,2047,131)]
FIELDS = 'NAME,TYPE,MAJ:MIN,SIZE,RO,RM,TRAN,MODEL,SERIAL,LOG-SEC,MOUNTPOINTS,FSTYPE,PARTTYPE'
class Stop(Exception):
    pass

def require(test, message):
    if not test:
        raise Stop(message)

def clean(value):
    return re.sub(r'[^A-Za-z0-9._ +:/-]', '?', str(value or '-'))[:52]

def readfile(path, limit):
    require(not path.is_symlink() and path.is_file() and 0 < path.stat().st_size <= limit,
            f'Datei fehlt oder ist ungueltig: {path.name}. Boot-ISO und Stick pruefen.')
    return path.read_bytes()

def local_console():
    require(os.geteuid()==0 and os.uname().machine=='x86_64' and len(sys.argv)==1,
            'Nur lokal im x86-64-SystemRescue ohne weitere Parameter starten.')
    require(os.isatty(0) and os.isatty(1) and os.ttyname(0)==os.ttyname(1)
            and re.fullmatch('/dev/tty[1-9][0-9]?',os.ttyname(0)), 'Lokale Bildschirmkonsole erforderlich.')
    require(os.path.ismount(MEDIA) and APP==Path(__file__).resolve().parent and not APP.is_symlink(),
            'Vom GALAXIO OS-Installationsmedium starten.')
    if Path('/sys/firmware/efi').exists():
        for var in Path('/sys/firmware/efi/efivars').glob('SecureBoot-*'):
            require(var.read_bytes()[4:5]==b'\0','Secure Boot ist aktiv. Der Startlader ist nicht signiert.')

def ask(msg):
    termios.tcflush(0,termios.TCIFLUSH)
    answer=input(msg+' > ')
    require(os.ttyname(0).split('/')[-1]==Path('/sys/class/tty/tty0/active').read_text().strip(),
            'Keine Bestaetigung auf der aktiven Konsole.')
    return answer

def source_id():
    d=MEDIA.stat().st_dev
    return f'{os.major(d)}:{os.minor(d)}'

def disk_family(d):
    return [d]+[child for p in (d.get('children') or []) for child in disk_family(p)]

def eligible(d, source, syspath, kind):
    name=d['name']
    if (d['type']!='disk' or d.get('ro') not in (0,False) or d.get('rm') not in (0,False)
        or int(d.get('log-sec') or 0)!=512 or not RAW+MIB<=int(d['size'])<=2**41
        or '/usb' in syspath or '/virtual/' in syspath or not syspath.startswith('/sys/devices/')):
        return False
    if not ((re.fullmatch(r'sd[a-z]+',name) and d.get('tran') in ('ata','sata') and '/ata' in syspath)
            or (re.fullmatch(r'nvme[0-9]+n[0-9]+',name) and d.get('tran')=='nvme' and '/nvme/' in syspath)
            or (re.fullmatch(r'mmcblk[0-9]+',name) and kind=='MMC' and '/mmc_host/' in syspath)):
        return False
    family=disk_family(d)
    if source in [p['maj:min'] for p in family]:
        return False
    if any(p.get('ro') not in (0,False) or 'mountpoints' not in p or
           any(p['mountpoints'] or []) for p in family):
        return False
    # A fresh install replaces the partition table, even on a blank disk.
    # Reject active mappings (LVM, RAID, dm-crypt) regardless of filesystem.
    return all(p['type']=='part' for p in family[1:])

def identity(d):
    return (d['name'],d['maj:min'],d['size'],d.get('model'),d.get('serial'),d['seq'],
            tuple((p['maj:min'],p['size'],p.get('fstype'),p.get('parttype')) for p in disk_family(d)))

def candidates():
    source=source_id()
    sp.run(['udevadm','settle','--timeout=12'],check=True)
    devices=json.loads(sp.check_output(['lsblk','-J','-b','-o',FIELDS],timeout=15))['blockdevices']
    # Rufus DD uses ISO9660, Rufus ISO mode extracts to a FAT32 volume.
    # Require the mounted medium itself, never a disk guessed from its label.
    bases=[d for d in devices if any(p['maj:min']==source and p.get('fstype') in ('vfat','iso9660')
                                  for p in disk_family(d))]
    require(len(bases)==1 and ((bases[0]['type']=='disk' and bases[0].get('tran')=='usb') or
            (bases[0]['type']=='rom' and bases[0].get('ro') in (True,1) and bases[0].get('fstype')=='iso9660')),
            'Kein eindeutiges USB- oder DVD-Startmedium. Abbruch ohne Installation.')
    found=[]
    for d in devices:
        if d['type']!='disk' or d['name']==bases[0]['name']:
            continue
        node=Path('/sys/class/block')/d['name']
        typ=node/'device/type'
        kind=typ.read_text().strip() if typ.is_file() else ''
        if not eligible(d,source,str(node.resolve(strict=True)),kind):
            continue
        if any(list((Path('/sys/class/block')/p['name']/'holders').iterdir()) for p in disk_family(d)):
            continue
        d['seq']=int((node/'diskseq').read_text())
        found.append(d)
    return found

def show_disk(d):
    parts=' | '.join(f"{clean(p.get('fstype'))} {int(p['size'])/1e9:.1f} GB" for p in (d.get('children') or []))
    if len(parts)>150:
        parts=parts[:147]+'...'
    print(f"  /dev/{clean(d['name'])}   {int(d['size'])/1e9:.1f} GB   {clean(d.get('model'))}   Serienende {clean(d.get('serial'))[-6:]}")
    print('  '+(parts or f"Keine Partitionen erkannt. Dateisystem des Laufwerks: {clean(d.get('fstype'))}"))

def choose(devices):
    require(devices,'Kein geeignetes internes Laufwerk erkannt. Es wurde nichts veraendert.\n'
            'SATA, NVMe oder eMMC mit 512-Byte-Sektoren erforderlich. Empfohlen ab 32 GB, max. 2 TiB.\n'
            'USB, schreibgeschuetzte und belegte Laufwerke bleiben gesperrt. Nicht vorformatieren.')
    for number,d in enumerate(devices,1):
        print(f'\n[{number}] Internes Laufwerk')
        show_disk(d)
    print('\nPruefe Modell, Groesse und Serienende. Gib nur die Nummer des Ziellaufwerks ein.')
    print('Die Neuinstallation ersetzt alle Partitionen auf diesem Laufwerk. Enter bricht ab.')
    choice=ask('Ziellaufwerk').strip()
    require(choice in [str(i+1) for i in range(len(devices))],'Auswahl abgebrochen.')
    return devices[int(choice)-1]

def confirm(d):
    print('\n\033[1;31mACHTUNG! ALLE PARTITIONEN UND DATEIEN AUF DIESEM LAUFWERK GEHEN VERLOREN.\033[0m')
    show_disk(d)
    print('Auch vorhandene Spiele, Spielstaende und Einstellungen werden geloescht.')
    print('Pruefe die externe Sicherung und ziehe das Sicherungslaufwerk ab.')
    print('Nur Ja bestaetigt. Nein oder Enter ohne Eingabe bricht ab.')
    require(ask('1/2 Sind alle wichtigen Daten gesichert? (Ja/Nein)').lower()=='ja','Abgebrochen.')
    print('\nLetzte Kontrolle vor dem unwiderruflichen Schreiben')
    show_disk(d)
    require(ask('2/2 Dieses Laufwerk jetzt loeschen und ZOCKO OS installieren? (Ja/Nein)').lower()=='ja',
            'Abgebrochen.')

@contextlib.contextmanager
def authenticated(app):
    key=readfile(app/'update-public.pem',4096)
    require(hashlib.sha256(key).hexdigest()==PUBSHA,'Falscher OS-Pruefschluessel.')
    sig=readfile(app/(IMAGE+'.sig'),4096)
    path=app/IMAGE
    require(not path.is_symlink() and path.is_file() and 0<path.stat().st_size<3*1024**3,
            'PC-Abbild fehlt oder ist ungueltig. Die vollstaendige Boot-ISO auf den Stick schreiben.')
    ram=int(re.search(r'^MemAvailable:\s*(\d+)',Path('/proc/meminfo').read_text(),re.M)[1])*1024
    require(ram>path.stat().st_size+800*MIB,'Zu wenig freier Arbeitsspeicher.')
    print('Kopiere das komprimierte PC-Abbild in den RAM und pruefe die Abbildsignatur ...',flush=True)
    fd=os.memfd_create('ZOCKO-PC',os.MFD_CLOEXEC|os.MFD_ALLOW_SEALING)
    with os.fdopen(fd,'w+b',buffering=0) as data, tempfile.TemporaryDirectory(dir='/run') as temp:
        with path.open('rb') as src:
            total=os.fstat(src.fileno()).st_size
            copied=0
            while chunk:=src.read(CHUNK):
                require(data.write(chunk)==len(chunk),'Kopie in den RAM unvollstaendig.')
                copied+=len(chunk)
                if copied%(32*MIB)==0 or copied==total:
                    print(f'\rLese Installationsmedium {copied*100//total:3d} %',end='',flush=True)
            print()
            require(total>0 and copied==total,'Lesefehler auf dem Installationsmedium.')
        # Linux x86-64 ABI, including Python builds with no seal constants.
        fcntl.fcntl(fd,getattr(fcntl,'F_ADD_SEALS',1033),0x0f)
        k=Path(temp)/'key'
        s=Path(temp)/'sig'
        k.write_bytes(key)
        s.write_bytes(sig)
        data.seek(0)
        res=sp.run(['openssl','dgst','-sha256','-verify',str(k),'-signature',str(s)],stdin=data,stdout=sp.DEVNULL,stderr=sp.DEVNULL)
        require(res.returncode==0,'Signatur ungueltig. Nichts installieren. Dateien neu laden.')
        print('Abbildsignatur bestaetigt. Pruefe jetzt die 17 GiB des PC-Abbilds.')
        yield data

def layout(first):
    require(len(first)>=MIB and first[510:512]==b'\x55\xaa' and first[2047*512:2047*512+32]==TAG,
            'Kein PC-Abbild im erwarteten Format.')
    for number,(start,size,kind) in enumerate(PARTS):
        flag,typ,lba,count=struct.unpack_from('<B3xB3xII',first,446+16*number)
        require((flag,typ,lba,count)==(128 if number==0 else 0,kind,start*2048,size*2048),'Partitionstabelle stimmt nicht.')

def stream(data, operation, sink=None):
    data.seek(0)
    digest=hashlib.sha256()
    total=0
    with sp.Popen(['zstd','-q','-d','-c'],stdin=data,stdout=sp.PIPE) as z:
        try:
            while chunk:=z.stdout.read(CHUNK):
                require(total+len(chunk)<=RAW,'Abbild ist zu gross.')
                if total==0:
                    layout(chunk)
                digest.update(chunk)
                if sink is not None:
                    sink(chunk)
                total+=len(chunk)
                if total%(256*MIB)==0:
                    print(f'\r{operation}   {100*total//RAW:3d} %',end='',flush=True)
            print()
            require(z.wait()==0 and total==RAW,'Abbild unvollstaendig oder defekt.')
        finally:
            if z.poll() is None:
                z.kill()
    return digest.digest()

def write_all(fd,block):
    view=memoryview(block)
    while view:
        count=os.write(fd,view)
        require(count>0,'Schreibfehler.')
        view=view[count:]

def readback(fd,wanted):
    h=hashlib.sha256()
    os.lseek(fd,0,os.SEEK_SET)
    total=0
    while total<RAW:
        chunk=os.read(fd,min(CHUNK,RAW-total))
        require(chunk,'Unvollstaendige Lesekontrolle.')
        h.update(chunk)
        total+=len(chunk)
        if total%(256*MIB)==0:
            print(f'\rLesekontrolle   {100*total//RAW:3d} %',end='',flush=True)
    print()
    require(h.digest()==wanted,'Lesekontrolle fehlgeschlagen.')

def check_fd(fd,d):
    st=os.fstat(fd)
    require(stat.S_ISBLK(st.st_mode) and f'{os.major(st.st_rdev)}:{os.minor(st.st_rdev)}'==d['maj:min'],
            'Laufwerkskennung hat sich geaendert.')
    for request,fmt,wanted in [(0x80081272,'Q',d['size']),(0x1268,'I',512),(0x80081280,'Q',d['seq'])]:
        got=struct.unpack(fmt,fcntl.ioctl(fd,request,bytes(struct.calcsize(fmt))))[0]
        require(got==wanted,'Kapazitaet, Sektorgroesse oder Laufwerk hat sich geaendert.')

def transfer(data,fd,size,wanted):
    # Remove any backup GPT at the disk end. The image replaces the primary
    # partition table. Repartitioning does not securely erase unused sectors.
    require(size>=RAW+MIB,'Ziellaufwerk zu klein.')
    os.lseek(fd,size-MIB,os.SEEK_SET)
    write_all(fd,bytes(MIB))
    os.lseek(fd,0,os.SEEK_SET)
    require(stream(data,'Installation',lambda block:write_all(fd,block))==wanted,'Daten haben sich geaendert.')
    os.fsync(fd)
    fcntl.ioctl(fd,0x1261)  # BLKFLSBUF
    readback(fd,wanted)
    require(os.pread(fd,MIB,size-MIB)==bytes(MIB),'Laufwerksende nicht korrekt geschrieben.')

def data_sectors(size):
    return min(size//512,2**32-2048)//2048*2048-PARTS[3][0]*2048

def extend_table(fd,size):
    # Same last-sector rule as ZOCKO os/ota.py. Preserve the boot code,
    # both system slots, all starting sectors and the AB1 marker.
    first=os.pread(fd,MIB,0)
    layout(first)
    length=data_sectors(size)
    require(length>=PARTS[3][1]*2048,'Datenbereich ist zu klein.')
    offset=446+16*3+12
    desired=first[:offset]+struct.pack('<I',length)+first[offset+4:]
    require(os.pwrite(fd,desired[:512],0)==512,'Partitionstabelle nicht gespeichert.')
    os.fsync(fd)
    require(os.pread(fd,MIB,0)==desired,'Partitionstabelle nicht korrekt gelesen.')
    return length

def fs_size(fd):
    sb=os.pread(fd,1024,1024)
    require(len(sb)==1024 and sb[56:58]==b'\x53\xef' and sb[120:136].rstrip(b'\0')==b'ZOCKODATA',
            'ZOCKODATA nicht gefunden.')
    count=struct.unpack_from('<I',sb,4)[0]
    shift=struct.unpack_from('<I',sb,24)[0]
    require(shift<=6,'Unbekannte Blockgroesse.')
    return count*(1024<<shift)

def resize_fs(fd,byte_size):
    path=f'/proc/self/fd/{fd}'
    def run(*cmd):
        return sp.run([*cmd,path],stdin=sp.DEVNULL,pass_fds=(fd,)).returncode
    require(0<fs_size(fd)<=byte_size,'Ungueltige Groesse von ZOCKODATA.')
    require(run('e2fsck','-pf') in (0,1),'Datenpruefung fehlgeschlagen.')
    require(run('resize2fs')==0,'Datenbereich konnte nicht vergroessert werden.')
    os.fsync(fd)
    require(fs_size(fd)==byte_size,'Datenbereich nutzt nicht die gesamte Partition.')
    require(run('e2fsck','-fn')==0,'Abschliessende Dateisystempruefung fehlgeschlagen.')

def finish_data(d,length):
    sp.run(['udevadm','settle','--timeout=30'],check=True)
    parent=Path('/sys/class/block')/d['name']
    part=d['name']+('p' if d['name'][-1].isdigit() else '')+'4'
    child=parent/part
    require(int((parent/'diskseq').read_text())==d['seq'] and
            int((child/'start').read_text())==PARTS[3][0]*2048 and
            int((child/'size').read_text())==length and not list((child/'holders').iterdir()),
            'Geaenderte oder belegte Datenpartition.')
    fd=os.open('/dev/'+part,os.O_RDWR|os.O_NOFOLLOW|os.O_CLOEXEC)
    try:
        check_fd(fd,dict(d,size=length*512,**{'maj:min':(child/'dev').read_text().strip()}))
        require(not any(row.split()[2]==(child/'dev').read_text().strip()
                        for row in Path('/proc/self/mountinfo').read_text().splitlines()),
                'Datenpartition ist eingebunden.')
        print(f'ROMs, Spiele und Daten auf dem internen Laufwerk: {length*512/1e9:.1f} GB',flush=True)
        resize_fs(fd,length*512)
    finally:
        os.close(fd)

def main():
    local_console()
    print("\033[2J\033[H",end="",flush=True)
    require(all(shutil.which(x) for x in ('zstd','openssl','lsblk','udevadm','resize2fs','e2fsck')),
            'Werkzeuge fehlen. Mit SystemRescue starten.')
    print('\n\033[1;36m  G A L A X I O    O S\033[0m     PC x86-64  /  AK1  /  Installer R4\n')
    print('Enthaltenes PC-Abbild: ZOCKO OS 0.12.53 Beta')
    print('Offline-Installation  |  Start, A und B je 5 GiB  |  Rest fuer Spiele')
    print('Neuinstallation auf einem leeren oder bereits genutzten internen Laufwerk.')
    print('Der Startstick ist als Ziel gesperrt. Deine Daten muessen extern gesichert sein.')
    print('Bis zur ausdruecklichen Loeschbestaetigung wird nichts installiert.')
    with authenticated(APP) as data:
        wanted=stream(data,'Pruefe PC-Abbild')
        device=choose(candidates())
        print('Reserviert fuer das System: Start 5 GiB, System A 5 GiB und System B 5 GiB.')
        available=data_sectors(int(device['size']))*512
        print(f'Gemeinsam fuer ROMs, Spiele und Daten: {available/1e9:.1f} GB vor Dateisystemverwaltung.')
        confirm(device)
        require(sum(identity(d)==identity(device) for d in candidates())==1,'Laufwerkswechsel erkannt.')
        fd=os.open('/dev/'+device['name'],os.O_EXCL|os.O_RDWR|os.O_NOFOLLOW|os.O_CLOEXEC)
        try:
            check_fd(fd,device)
            print('Installation beginnt. Stromversorgung nicht trennen!',flush=True)
            transfer(data,fd,int(device['size']),wanted)
            length=extend_table(fd,int(device['size']))
            fcntl.ioctl(fd,0x125f)  # BLKRRPART
        finally:
            os.close(fd)
        finish_data(device,length)
    print('\nDas PC-Abbild ist geschrieben und vollstaendig zurueckgelesen.')
    print('Erst nach dem Ausschalten den USB-Stick abziehen. Dann vom internen Laufwerk starten.')
    if ask('Zum Ausschalten Enter druecken') in ('', 'AUS'):
        sp.run(['systemctl','poweroff'],check=True)

if __name__=='__main__':
    os.environ['PATH']='/usr/sbin:/usr/bin:/sbin:/bin'
    try:
        main()
    except (Exception,KeyboardInterrupt) as exc:
        print('\nVorgang beendet.',str(exc) or 'Abgebrochen.')
        print('Bei einem Fehler nach Schreibbeginn nicht von der internen Platte starten.')
        if sys.stdin.isatty() and sys.stdout.isatty():
            try:
                input('Enter beendet den Installer. Zum Ausschalten Alt+F2 und poweroff. ')
            except (EOFError,KeyboardInterrupt):
                pass
        sys.exit(1)
