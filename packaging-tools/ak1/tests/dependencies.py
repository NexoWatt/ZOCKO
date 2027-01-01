from pathlib import Path
import tempfile,sys,re,subprocess
from collections import deque
image=Path(sys.argv[1])
with tempfile.TemporaryDirectory(dir='.') as tmp:
    target=Path(tmp)/'live'
    cmds=('agetty bash blkid dbus-daemon e2fsck findmnt loadkeys login lsblk mount openssl python3.14 resize2fs systemctl udevadm umount zstd NetworkManager').split()
    boot=['usr/bin/'+cmd for cmd in cmds]+['usr/lib/systemd/systemd','usr/lib/systemd/systemd-udevd']
    subprocess.run(['unsquashfs','-d',str(target),'-processors','2','-data-queue','20','-frag-queue','20','-no-progress','-no-xattrs','-strict-errors',str(image),*boot,'usr/lib/*.so*','usr/lib/systemd/*.so*','usr/lib/python3.14/lib-dynload/*.so*'],check=True)
    lib=target/'usr/lib'
    todo=deque([target/p for p in boot]+[f for f in lib.glob('python3.14/lib-dynload/*.so*') if not f.name.startswith('_tkinter.')])
    seen=set()
    while todo:
        b=todo.popleft().resolve(strict=True)
        if b in seen:continue
        assert target.resolve() in b.parents
        seen.add(b)
        deps=re.findall(r'\(NEEDED\).*?\[([^]]+)\]',subprocess.check_output(['readelf','-d',b]).decode())
        for dep in deps:
            nextbin=next((base/dep for base in (lib,lib/'systemd') if (base/dep).is_file()),None)
            assert nextbin,(b,dep)
            todo.append(nextbin)
    print('Dependencies valid',len(seen))
