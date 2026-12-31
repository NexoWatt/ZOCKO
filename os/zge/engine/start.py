"""Validate the application-local Mesa build before using it."""
from pathlib import Path
import hashlib,json
SYS=Path('/usr/share/zocko/linux/zge-mesa')
DIGEST = 'a844ab6f8f6c6c12539fa85718d6482712676690948b85dc2778f1a7bdc796a3'
def verify_bundle(base):
    manifest=base/'manifest.json'
    raw=manifest.read_bytes()
    if manifest.resolve()!=manifest or hashlib.sha256(raw).hexdigest()!=DIGEST:
        raise ValueError('Treiberpaket konnte nicht bestätigt werden.')
    files=json.loads(raw)
    for name,digest in files.items():
        path=base/name
        if path.resolve()!=path or not path.is_file():
            raise ValueError(f'Treiberdatei fehlt oder wurde geändert · {name}')
        with path.open('rb') as lib:
            if hashlib.file_digest(lib,'sha256').hexdigest()!=digest:
                raise ValueError(f'Treiberdatei fehlt oder wurde geändert · {name}')
    if base!=SYS:
        other={f.relative_to(base).as_posix() for f in base.rglob('*') if f.is_file() or f.is_symlink()}
        if other!=set(files)|{'manifest.json'}:raise ValueError('Unbekannte Datei im lokalen Treiberordner.')
