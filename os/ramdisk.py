"""Minimal boot initramfs. Never execute foreign-architecture postinsts."""
import subprocess as sp, shutil,sys,os,gzip,lzma
from pathlib import Path
src=Path(__file__).resolve().parent
root,work=map(lambda p:Path(p).resolve(),sys.argv[1:])
arch=root.name
kern,=list((root/'lib/modules').glob('*-*-*'))
host=root.parent/'x86_64'
loader=host/'lib/ld-musl-x86_64.so.1'
if (kern/"vmlinuz").is_symlink(): (kern/"vmlinuz").unlink()
cmd=[str(loader),'--library-path',f'{host}/lib:{host}/usr/lib',str(host/'sbin/depmod')] if loader.is_file() else ['depmod']
sp.run(cmd+['-b',str(root),kern.name],check=True)
modules={};deps={}
norm=lambda name:Path(name).name.split('.ko')[0].replace('-','_')
for line in (kern/'modules.dep').read_text().splitlines():
    name,need=line.split(':')
    modules[norm(name)]=name
    deps[name]=need.split()
assert 'squashfs' in modules and ('ext4' in modules or arch=='aarch64')
def resolve(name):
    if name not in order:
        for dep in deps[name]: resolve(dep)
        order.append(name)
order=[]
boot='squashfs ext4 vfat nls_cp437 nls_ascii nls_iso8859_1 nls_utf8 sd_mod usb_storage uas xhci_pci xhci_hcd ehci_pci ohci_pci uhci_hcd ahci ata_piix nvme virtio_pci virtio_blk virtio_scsi mmc_block sdhci_pci sdhci_brcmstb sdhci_iproc'
if arch=='x86_64':
    # Discover NVMe behind Intel VMD and ACPI-attached eMMC before looking for the system disk.
    boot='vmd '+boot+' sdhci_acpi rtsx_pci_sdmmc rtsx_usb_sdmmc'
for name in boot.split():
    if name in modules:resolve(modules[name])
rd=work/'initrd'
if rd.exists():shutil.rmtree(rd)
for name in 'bin dev proc sys mods root'.split(): (rd/name).mkdir(parents=True,exist_ok=True)
for idx,name in enumerate(order):
    raw=(kern/name).read_bytes()
    if name.endswith('.xz'):raw=lzma.decompress(raw)
    if name.endswith('.gz'):raw=gzip.decompress(raw)
    assert raw[:4]==b'\x7fELF'
    (rd/'mods'/('%03d-%s.ko'%(idx,norm(name)))).write_bytes(raw)
if arch=='x86_64' and 'cec' not in modules:
    for idx,extra in enumerate(['cec','mc','rc-core'],start=len(order)):
        shutil.copyfile(work/'early'/(extra+'.ko'),rd/'mods'/('%03d-%s.ko'%(idx,extra)))
shutil.copy2(root/'bin/busybox.static',rd/'bin/busybox')
(rd/'bin/sh').symlink_to('busybox')
shutil.copyfile(src/'bin/init',rd/'init')
(rd/'init').chmod(0o755)
shutil.copyfile(root/'etc/zocko-id',rd/'tag')
names=['.']+sorted(str(p.relative_to(rd)) for p in rd.rglob('*'))
c=sp.run(['cpio','-o','-H','newc','--owner=0:0','--quiet'],input=('\n'.join(names)+'\n').encode(),cwd=rd,stdout=sp.PIPE,check=True)
(work/'initramfs').write_bytes(gzip.compress(c.stdout,compresslevel=3,mtime=0))
print(arch,kern.name,len(order),'modules',len(c.stdout))
