"""Repack modules inside SquashFS and keep the Wi-Fi firmware requested by the kernel."""
import gzip, re, sys, shutil
from pathlib import Path
src=Path(sys.argv[1]).resolve()
early=Path(sys.argv[2]).resolve()/'early'
assert src.name=='x86_64' and (src/'etc/zocko-id').is_file()
kern,=(src/'lib/modules').glob('*-lts')
# Individual gzip members prevent the filesystem compressor from sharing
# dictionary entries. The original signed module payloads are unchanged.
for f in kern.rglob('*.ko.gz'):
    f.with_suffix('').write_bytes(gzip.decompress(f.read_bytes()))
    f.unlink()
names=set()
for module in ('iwlwifi', 'iwl3945', 'iwl4965'):
    for iwl in kern.rglob(module+'.ko'):
        names.update(b.decode() for b in re.findall(rb'firmware=(?:intel/iwlwifi/)?(iwlwifi-[^\x00/]+\.ucode)',iwl.read_bytes()))
assert len(names)>20
firm=src/'lib/firmware'
intel=firm/'intel'
# rsi_usb requests the original top-level path. Alpine stores the same
# firmware in the vendor directory. Preserve native links on newer builds.
for blob in (firm/'rsi').glob('*.rps.zst'):
    link=firm/blob.name
    if not link.exists() and not link.is_symlink():
        link.symlink_to(blob.relative_to(firm))
# A module can advertise its maximum API even if Alpine ships an older
# compatible version. Keep the highest available <= that API for each
# hardware family and format, and every exact match. Never rename firmware.
def ucode(name):
    match=re.fullmatch(r'(iwlwifi-.+-c?)([0-9]+)\.ucode',name)
    if match:
        return match[1],int(match[2])
files={f.stem:f for f in (intel/'iwlwifi').glob('*.ucode.zst')}
keep=names.intersection(files)
for requested in names-keep:
    key=ucode(requested)
    if key:
        choices=[(api[1],name) for name in files if (api:=ucode(name)) and api[0]==key[0] and api[1]<=key[1]]
        if choices:
            keep.add(max(choices)[1])
targets={files[name].resolve() for name in keep}
for name,f in files.items():
    if name not in keep and f.resolve() not in targets:
        f.unlink()
# Only ship MT7996 access-point firmware if this kernel can load it.
# MT79xx client Wi-Fi and Bluetooth firmware lives outside this subtree.
ap=firm/'mediatek/mt7996'
if (ap.is_dir() and not any(kern.rglob('mt7996*.ko'))
        and 'CONFIG_MT7996E=y' not in (src/'boot'/('config-'+kern.name)).read_text().splitlines()):
    shutil.rmtree(ap)
# Keep Intel Wi-Fi, Bluetooth (including older .bseq and newer .sfi/.ddc)
# and audio. SOF uses versioned symlink targets and separate IPC4 topologies.
for f in list(intel.iterdir()):
    if not f.name.startswith(('ibt-','sof-')) and f.name not in ['iwlwifi','avs','sof','dsp']:
        if f.is_dir() and not f.is_symlink():shutil.rmtree(f)
        else:f.unlink()
for f in firm.glob('iwlwifi-*'):
    if f.is_symlink() and not f.exists():f.unlink()
for f in (src/'usr/lib').glob('python3.*/**/__pycache__'):
    if f.is_dir():shutil.rmtree(f)
# These independent modules are needed by Intel / AMD KMS and USB
# audio. Load them in the initramfs before the hotplug service starts.
early.mkdir(exist_ok=True)
for mod in ['cec','mc','rc-core']:
    f,=(kern/'kernel/drivers/media').rglob(mod+'.ko')
    shutil.copyfile(f,early/f.name)
# Drop only hardware classes outside this console profile, keeping KMS,
# storage, Ethernet, audio, all gamepad and USB input drivers.
for name in ['drivers/media','drivers/infiniband','drivers/staging/media','drivers/net/hamradio',
             'drivers/target','drivers/firewire','drivers/isdn','drivers/nfc','drivers/atm',
             'drivers/net/can','drivers/net/wan','fs/ceph','fs/ocfs2','fs/gfs2','fs/afs','fs/nfsd']:
    d=kern/'kernel'/name
    if d.is_dir():shutil.rmtree(d)
