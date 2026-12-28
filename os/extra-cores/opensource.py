#!/usr/bin/env python3
"""Build the matching GPL source ZIP for the public Linux core bundles."""
import argparse
import hashlib
import json
from pathlib import Path
import tempfile
import time
import urllib.request
import zipfile

HERE = Path(__file__).resolve().parent
PINS = json.loads((HERE / "provenance.json").read_text(encoding="utf-8"))
# Full-commit codeload archives, not moving branches or GitHub-generated tag links.
# The libretro build targets include their dependencies in-tree.
ARCHIVES = {
    "pcsx_rearmed": "cab06e724c17d0b5122dcfa735d548f92fc5debc17a3a726ab792b8572024aff",
    "a5200": "317c849bdf9b6a7423d5529c02b0896afc38e59fc88441e3c4f061e4392f63d5",
    "dosbox_pure": "2ab3a532739450563a93e5cb833cfdff72c2aedb9aa8fe543694d1fd1dfc188c",
    "gearcoleco": "023f14e7bec906460fa756e143da7d1633081de5dab271991eea65279b1a376e",
}
CORES = tuple(ARCHIVES)


def filename(name):
    return f"{name}-{PINS[name]['commit']}.tar.gz"


def obtain(name, cache):
    spec = PINS[name]
    target = cache / filename(name)
    if not spec["source"].startswith("https://github.com/"):
        raise ValueError(f"{name}: ungültige Quelle")
    slug = spec["source"].removeprefix("https://github.com/")
    url = f"https://codeload.github.com/{slug}/tar.gz/{spec['commit']}"
    if target.exists():
        data = target.read_bytes()
    else:
        for attempt in range(3):
            try:
                with urllib.request.urlopen(url, timeout=90) as response:
                    if not response.url.startswith("https://"):
                        raise ValueError(url)
                    data = response.read(16 * 1024 * 1024)
                break
            except OSError:
                if attempt == 2:
                    raise
                time.sleep(2**attempt)
    if hashlib.sha256(data).hexdigest() != ARCHIVES[name]:
        raise ValueError(f"{name}: SHA-256 der Quelle stimmt nicht mit {url} überein")
    if not target.exists():
        with tempfile.TemporaryDirectory(dir=cache) as tmp:
            temp = Path(tmp) / "download"
            temp.write_bytes(data)
            temp.replace(target)
    return data


def build(output, cache, cores=CORES):
    output, cache = Path(output), Path(cache)
    if not cores or len(set(cores)) != len(cores) or set(cores) - set(CORES):
        raise ValueError("Unbekannte oder doppelte Kerne")
    notices = sorted((HERE / "licenses").glob("*.txt"))
    if not {"GPL-2", "GPL-3", "LGPL-2.1", "Linux-cores", "ScummVM-COPYRIGHT", "PCSX-ReARMed"} <= {p.stem for p in notices}:
        raise ValueError("Unvollständige Lizenzhinweise")
    cache.mkdir(parents=True, exist_ok=True)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        path = Path(tmp) / "sources.zip"
        with zipfile.ZipFile(path, "w") as archive:
            def put(name, data):
                # Stable order, permissions and timestamps for repeated builds.
                info = zipfile.ZipInfo(name)
                info.create_system = 3
                info.external_attr = 0o100644 << 16
                archive.writestr(info, data)

            checksums = []
            for name in sorted(cores):
                put(filename(name), obtain(name, cache))
                checksums.append(f"{ARCHIVES[name]}  {filename(name)}\n")
            put("SHA256SUMS", "".join(checksums))
            for doc in ("NOTICE.md", "provenance.json", "opensource.py", "build-linux.sh", "check_pcsx.c"):
                put(doc, (HERE / doc).read_bytes())
            for license_file in notices:
                put(f"licenses/{license_file.name}", license_file.read_bytes())
        path.replace(output)
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--cache", type=Path)
    parser.add_argument("--cores", nargs="+", choices=CORES, default=CORES)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as work:
        print(build(args.output, args.cache or Path(work), args.cores))
