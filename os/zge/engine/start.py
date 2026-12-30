"""Validate the application-local Mesa build before using it."""
from pathlib import Path
import hashlib,json
SYS=Path('/usr/share/zocko/linux/zge-mesa')
DIGEST = '46c6b4c9fd81da8efb0c3b766a3ec7d168d7c1c44fe05c76b897d69ada67003d'
def verify_bundle(base):
    manifest=base/'manifest.json'
    raw=manifest.read_bytes()
    if manifest.resolve()!=manifest or hashlib.sha256(raw).hexdigest()!=DIGEST:
        raise ValueError('Treiberpaket konnte nicht bestätigt werden.')
    files=json.loads(raw)
    for name,digest in files.items():
        path=base/name
        if path.resolve()!=path or not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest()!=digest:
            raise ValueError(f'Treiberdatei fehlt oder wurde geändert · {name}')
    if base!=SYS:
        other={f.relative_to(base).as_posix() for f in base.rglob('*') if f.is_file() or f.is_symlink()}
        if other!=set(files)|{'manifest.json'}:raise ValueError('Unbekannte Datei im lokalen Treiberordner.')
