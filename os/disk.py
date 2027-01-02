"""Write a new regular, sparse raw image. No loop devices, mounts or elevated privileges."""
from pathlib import Path
import slots
import hashlib, json, os, shutil, struct, subprocess as sp, sys
src=Path(__file__).resolve().parent
repo=src.parent
root,work,image=[Path(p).absolute() for p in sys.argv[1:]]
arch=root.name
assert arch in ('x86_64','aarch64') and image.suffix=='.img'
def run(*a):sp.run(list(map(str,a)),check=True)
flags=slots.FLAGS
boot=work/'boot'
if boot.exists():shutil.rmtree(boot)
if arch=='x86_64':
    run(src/'pc/make-pcboot.sh',boot,flags,work/'bios')
    (boot/'A').mkdir()
    shutil.copyfile(root/'boot/vmlinuz-lts',boot/'A/vmlinuz')
    shutil.copyfile(work/'initramfs',boot/'A/initramfs')
    (boot/'grubenv').write_bytes(slots.env('A'))
else:
    run(sys.executable,src/'pi/piboot.py',root,work/'initramfs',boot/'A',flags+' zocko.slot=A')
    (boot/'config.txt').write_bytes(slots.config('A'))
    # Never point the firmware at an empty system. Reserve both directory
    # entries and the Pi 5 device-tree long filenames at image creation.
    (boot/'tryboot.txt').write_bytes(slots.config('A'))
    (boot/'B').mkdir()
    for dtb in sorted((boot/'A').glob('bcm2712*.dtb')):
        shutil.copyfile(dtb,boot/'B'/dtb.name)
# The portable helper can fill the card before its very first offline boot.
shutil.copytree(src/'extra-cores',boot/'Retro',ignore=shutil.ignore_patterns('__pycache__','*.pyc','test*.py','opensource.py','stage.py','verify_profiles.py','prepare_image.py'))
(boot/'Retro'/'arch.txt').write_text(arch+'\n')
(boot/'Retro'/'Start.cmd').write_text('@echo off\ncd /d "%~dp0"\npy -3 zocko_cores.py\npause\n',newline='\r\n')
(boot/'BIOS'/'xbox').mkdir(parents=True)
if arch=='aarch64':
    (boot/'ROMs').mkdir()
    catalog=json.loads((root/'usr/share/zocko/linux/catalog.json').read_text())
    for s in catalog['systems']:
        assert s['id'].isalnum() or s['id'].replace('-','').replace('_','').isalnum()
        (boot/'ROMs'/s['id']).mkdir()
    notes=(src/'KARTE.txt').read_text()
else:
    notes=f"GALAXIO OS {slots.VERSION} / PC x86-64\n"+(src/'PC.txt').read_text()
(boot/'ZOCKO.txt').write_text(notes,encoding='utf-8-sig',newline='\r\n')
for name in ['Alpine.tsv','GRUB.txt','GPL-3.txt']:
    if (work/name).is_file():shutil.copyfile(work/name,boot/name)
unit=slots.MIB
parts=slots.image_parts(arch)
assert (work/'rootfs').stat().st_size < parts[1][1]*unit
fat=work/'boot.fat'
data=work/'data.ext4'
for p,(_,mb,_) in zip([fat,data],[parts[0],parts[3]]):
    p.unlink(missing_ok=True)
    with p.open('xb') as f:f.truncate(mb*unit)
run('mkfs.vfat','-F','32','-h',parts[0][0]*2048,'-n','ZOCKO',fat)
run('mcopy','-i',fat,'-s',*sorted(boot.iterdir()),'::/')
run('fsck.fat','-n',fat)
run('mke2fs','-q','-F','-t','ext4','-O','^orphan_file','-m','0','-L','ZOCKODATA','-E','lazy_itable_init=1,lazy_journal_init=1',data)
tag=(root/'etc/zocko-id').read_bytes()
assert len(tag)==32
mbr=bytearray(512)
mbr[440:444]=hashlib.sha256(tag).digest()[:4]
for i,(start,mb,typ) in enumerate(parts):
    struct.pack_into('<B3sB3sII',mbr,446+16*i,0 if i else 128,b'\xfe\xff\xff',typ,b'\xfe\xff\xff',start*2048,mb*2048)
mbr[-2:]=b'\x55\xaa'
with image.open('xb') as out:
    out.truncate(slots.image_bytes(arch))
    out.write(mbr)
    out.seek(2047*512)
    out.write(tag)
    for path,(start,_,_) in zip([fat,work/'rootfs',data],[parts[0],parts[1],parts[3]]):
        with path.open('rb') as s:
            # Keep zero and never-written regions sparse.
            pos=0
            while pos<path.stat().st_size:
                try:pos=os.lseek(s.fileno(),pos,os.SEEK_DATA)
                except OSError as e:
                    if e.errno==6:break
                    raise
                end=os.lseek(s.fileno(),pos,os.SEEK_HOLE)
                s.seek(pos)
                out.seek(unit*start+pos)
                while pos<end:
                    buf=s.read(min(4*unit,end-pos))
                    if not buf:raise IOError('Premature EOF')
                    out.write(buf)
                    pos+=len(buf)
if arch=='x86_64':
    run(sys.executable,src/'pc/patch-bios.py',image,work/'bios')
print(arch,image,image.stat().st_size)
