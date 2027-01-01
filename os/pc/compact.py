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
iwl,=kern.rglob('iwlwifi.ko')
names=set(b.decode() for b in re.findall(rb'firmware=(iwlwifi-[^\x00/]+\.ucode)',iwl.read_bytes()))
assert len(names)>20
firm=src/'lib/firmware'
intel=firm/'intel'
for f in (intel/'iwlwifi').glob('*.ucode.zst'):
    if f.stem not in names:
        f.unlink()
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
