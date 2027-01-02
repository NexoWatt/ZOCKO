"""Generate an install manifest from apk's installed database, including source revisions."""
import sys
from pathlib import Path
src,dest=map(Path,sys.argv[1:])
rows=[]
for item in (src/'lib/apk/db/installed').read_text().split('\n\n'):
    d=dict(l.split(':',1) for l in item.split('\n') if l[:2] in ('P:','V:','o:','L:','c:','A:'))
    if 'P' in d:
        rows.append('\t'.join([d['P'],d['V'],d['A'],d.get('L',''),d.get('o',d['P']),'https://gitlab.alpinelinux.org/alpine/aports/-/tree/'+d.get('c','')]))
assert len(rows)>350
(dest/'Alpine.tsv').write_text('Paket\tVersion\tArchitektur\tLizenz\tQuellpaket\tAlpine-aports\n'+'\n'.join(sorted(rows))+'\n')

# /lib/apk is excluded from the SquashFS and the FAT partition need not
# describe the active OTA slot. Keep only the package names in the slot.
manifest = src / "usr/share/zocko/installed-packages"
manifest.unlink(missing_ok=True)
manifest.write_text("".join("P:" + row.partition("\t")[0] + "\n" for row in sorted(rows)))
manifest.chmod(0o644)
