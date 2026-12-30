#!/usr/bin/env python3
"""Stage a private ARM64 bundle from a Meson DESTDIR. No system writes."""
import hashlib
import json
from pathlib import Path
import shutil
import sys
import subprocess
def bundle(source,dest,strip,keysyms):
    source=Path(source).resolve(strict=True)
    lib=source/'usr/lib'
    dest=Path(dest)
    dest.mkdir(exist_ok=False)
    (dest/'dri').mkdir()
    for name in ('libgallium-25.0.7.so','libvulkan_broadcom.so','libEGL_mesa.so.0',
                 'libGLX_mesa.so.0','dri/v3d_dri.so','dri/vc4_dri.so','dri/zink_dri.so'):
        path=lib/name
        buf=path.read_bytes()
        if buf[:6]!=b'\x7fELF\x02\x01' or buf[18:20]!=b'\xb7\x00':
            raise ValueError(f'Kein ARM64-ELF {name}')
        shutil.copyfile(path,dest/name)
        subprocess.run([strip,'--strip-unneeded',str(dest/name)],check=True)
    for name in ('libgallium-25.0.7.so','libvulkan_broadcom.so'):
        if not all(sig in (dest/name).read_bytes() for sig in (b'ZGE_BO_PROBES',b'ZGE_OPT',b'ZGE 0.3.0 ')):raise ValueError('ZGE-Patch fehlt')
    data=json.loads(next((source/'usr/share/vulkan/icd.d').glob('broadcom_icd*.json')).read_text())
    data['ICD']['library_path']='./libvulkan_broadcom.so'
    (dest/'broadcom_icd.json').write_text(json.dumps(data,indent=2)+'\n')
    keysyms=Path(keysyms)
    if keysyms.read_bytes()[:20][18:20]!=b'\xb7\x00':raise ValueError('ARM64 libxcb-keysyms.so.1 fehlt')
    shutil.copyfile(keysyms,dest/"libxcb-keysyms.so.1")
    files={p.relative_to(dest).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(dest.rglob('*')) if p.is_file()}
    manifest=(json.dumps(files,indent=2,sort_keys=True)+'\n').encode()
    (dest/'manifest.json').write_bytes(manifest)
    print(hashlib.sha256(manifest).hexdigest())
if __name__=='__main__':bundle(*sys.argv[1:])
