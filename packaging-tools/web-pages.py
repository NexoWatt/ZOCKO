"""Generate the hosted player only. Never enable frames in the native build."""
import base64
import json
from pathlib import Path
import shutil
import sys
import zipfile


ROOT = Path(__file__).resolve().parents[1]


def make_page(target):
    sys.path.insert(0, str(ROOT / 'nativecores'))
    from probe_n64 import cartridge
    source = (ROOT / 'web/index.html').read_text('utf-8')
    systems = json.loads((ROOT / 'webcores/systems.json').read_text('utf-8'))
    systems.pop('nes', None)  # JSNES runs offline in the launcher.
    catalog = json.loads((ROOT / 'linux/catalog.json').read_text('utf-8'))
    extensions = {s['id']: s['ext'] for s in catalog['systems']}
    for system, (core, formats) in systems.items():
        if not core or not set(formats.split()).issubset(extensions[system]):
            raise ValueError(f'Unbekanntes Format für {system}')
    with zipfile.ZipFile(ROOT / 'web/starter.zip') as archive:
        games = {}
        for title in ('sternwache', 'schaltwerk'):
            raw = archive.read('ZOCKO/ROMs/psx/' + title + '.exe')
            if not raw.startswith(b'PS-X EXE'):
                raise ValueError(title)
            games[title] = base64.b64encode(raw).decode('ascii')
    # Keep the original N64 diagnostic cartridge sparse in the page.
    test_rom = cartridge()
    assert len(test_rom) == 1 << 20
    test_bytes = base64.b64encode(test_rom.rstrip(b'\x00')).decode('ascii')
    config = dict(cores=systems, games=games, n64test=test_bytes, ps2=(target / 'ps2/index.html').is_file())
    data = json.dumps(config, separators=(',', ':')).replace('<', r'\u003c')
    for needle, replacement in (
        ("base-uri 'none'; form-action", "frame-src 'self' https:; base-uri 'none'; form-action"),
        ('<meta name="viewport"', '<meta name="zocko-web-player" content="1"><meta name="viewport"'),
        ('<script>window.ZCatalog=', '<script>window.ZWebConfig=' + data + ';window.ZCatalog=')
    ):
        if source.count(needle) != 1:
            raise ValueError(needle)
        source = source.replace(needle, replacement)
    target.mkdir(parents=True, exist_ok=True)
    (target / 'index.html').write_text(source, encoding='utf-8')
    shutil.copyfile(ROOT / 'web/starter.zip', target / 'starter.zip')
    print(f'Web-Emulatoren: {len(systems)} zusätzlich, PS2: {config["ps2"]}')


if __name__ == '__main__':
    make_page(Path(sys.argv[1]))
