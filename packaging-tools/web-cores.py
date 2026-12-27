#!/usr/bin/env python3
"""Build a self-hosted EmulatorJS player for ZOCKO Pages. Needs Python 3 and 7z."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from html import escape
from io import BytesIO
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import time
from urllib.request import urlopen


VERSION = "4.2.3"
PLAYER = Path(__file__).resolve().parents[1] / "webcores"
# SHA-256 of @emulatorjs packages and the source revisions at the time of each
# upstream build (reports/*.json). Never install or execute NPM lifecycle scripts.
PACKAGES = {
    "emulatorjs": ("8033a18a3398cae5efd7a4c12a633b10672435977290959633d671365b589639", "e150dc0491ae747028919fb82d6598954976ede6"),
    "core-a5200": ("54585ff9e5f4dec7b47eb5bdd4bb93ced631db320f52c5d7e47993a6666d8707", "ad6fa8cebc2698b23d0c60d4c975b4ea3a37e76a"),
    "core-beetle_vb": ("ba60ad6815e8a340696d1d3549fca687e86dba328889f68d9b9683c9c0c978a7", "f94d3e8f285a5ba1d011b224655f113c96a55235"),
    "core-fceumm": ("72d7ec8a1cace14448b9f2e177e64a37120543e117d274072b02b67576d54025", "d9d7e141274d07186b6a871ca2919b6f13cfb2f9"),
    "core-gearcoleco": ("c1069cf6dc8719c3830de34dee3e21f520639e613833b7b07c1b3efd067b82a6", "cf1a75e45872cd4b66632ade661faae399576124"),
    "core-mednafen_ngp": ("9436a370c4e21b5dbb18047b097b6664c608e0ed34b0ba4fe03fd0ee61c07be2", "10f91c135bb27ce23407fbb1fa2f072794da2fd7"),
    "core-mednafen_pce": ("b2278bd189006a7cb45ad87f8dcf3176040ecef1e079e9c1417e3de8e2683582", "e1ac90d5a97ad328c51b8b01e68da8af5faa1579"),
    "core-mednafen_wswan": ("0fdb858f904681c51bf46a21fa0d7cfd9ecf8c8b68d385cd592dc444bf3ec4aa", "fbc945dc10f2ff730c739509fe414dfb2eb5c6ce"),
    "core-melonds": ("6cbd17e0019bd0896265b2d03490a9f14627335ece3daeb6208ff89ee08d0045", "18a057d372783b42d7e297b8731f3c3d673cdcab"),
    "core-mupen64plus_next": ("2b8952aabbe32dc620cbde31b4456a16d7ff96116f471283699dc9ae09724417", "0346d3ef26016bb4de604cf918d004bd791447ee"),
    "core-pcsx_rearmed": ("d641b90c4d4bea0a29e55803a5bc7bd02eb9980e7b4684be6e64618ff165d923", "f29871dde1742cafb0ab56ba33636a8600bbbd80"),
    "core-picodrive": ("70a700f8752ac98b7819e5392e39f6935fd36d645e1113a5835e9fb0bd9f95b0", "7cbcd419b7acc2286b7a8bcd15776b5444ffff28"),
    "core-prosystem": ("01c1d5d2abd1ebf4dfda44ef6531983e53b30b8c7246133af08469b9323a1eb7", "f73c953c02e104b384ae842344e4a3f25e5e5067"),
    "core-snes9x": ("0b8481c27fb929693e3c8fa3aa8773c173fa9e220c5a5b84bec234cf451a765b", "6ca2343e5f3b0acbea49ca958251e3a0af58a81d"),
    "core-stella2014": ("848bc9d4d94eb15ab7477b5bb7bcab8a5dc9cde692177a3a49b653e618589ffb", "1f578c36382bb5a86a0fe245973fa557f369738b"),
    "core-vice_x64sc": ("977c9e538eb9b0e3e293a2aa5f7c2d398c27d1d3222c775a1c83854fed6ce3f7", "f27798806c60f024ce25dc9b8478f12b4d1aa0b6"),
}
FRONTEND = (
    "emulator.css", "compression/extract7z.js", "localization/de-GER.json",
    "src/emulator.js", "src/nipplejs.js", "src/shaders.js", "src/storage.js",
    "src/gamepad.js", "src/GameManager.js", "src/compression.js",
)


def download(url, digest):
    for delay in (0, 1, 3):
        time.sleep(delay)
        try:
            with urlopen(url, timeout=60) as response:
                data = response.read(10 * 1024 * 1024)
            break
        except OSError:
            if delay == 3:
                raise
    if sha256(data).hexdigest() != digest:
        raise ValueError(f"Unerwartete Prüfsumme für {url}")
    return data


def package(target, sevenzip, name):
    digest, revision = PACKAGES[name]
    url = f"https://registry.npmjs.org/@emulatorjs/{name}/-/{name}-{VERSION}.tgz"
    raw = download(url, digest)
    core = name.removeprefix("core-")
    license_file = f"licenses/{core}.txt"
    with tarfile.open(fileobj=BytesIO(raw), mode="r:gz") as archive:
        def copy(src, dest):
            # Only explicitly selected regular files reach the site.
            entry = archive.getmember("package/" + src)
            if not entry.isfile():
                raise ValueError(src)
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(archive.extractfile(entry).read())

        if name == "emulatorjs":
            for asset in FRONTEND:
                copy("data/" + asset, target / "data" / asset)
            copy("LICENSE", target / license_file)
            repo = "https://github.com/EmulatorJS/EmulatorJS"
        else:
            folder = target / "data/cores"
            for asset in (core + "-wasm.data", core + "-legacy-wasm.data", f"reports/{core}.json"):
                copy(asset, folder / asset)

            def metadata(filename):
                return subprocess.check_output(
                    [sevenzip, "x", "-so", "-t7z", str(folder / (core + "-wasm.data")), filename],
                    timeout=30
                )
            repo = json.loads(metadata("core.json"))["repo"]
            if not repo.startswith("https://github.com/EmulatorJS/"):
                raise ValueError(repo)
            if core == "stella2014":
                # The core metadata has no license.txt. Libretro lists GPL v2.
                shutil.copyfile(PLAYER.parent / "third-party/libretro-GPL2.txt", target / license_file)
            else:
                license_text = metadata("license.txt")
                if not license_text.strip():
                    raise ValueError(f"Lizenz fehlt: {core}")
                (target / license_file).write_bytes(license_text)
    source = f"{escape(repo)}/tree/{revision}"
    return (f'<li><strong>{core}</strong> · <a href="{license_file}">Lizenz</a> · '
            f'<a href="{source}">Quellcode</a> · <a href="{url}">Originalpaket</a></li>')


def main(target):
    sevenzip = shutil.which("7z") or shutil.which("7zz")
    if not sevenzip:
        raise SystemExit("7z oder 7zz für die Lizenztexte installieren.")
    systems = json.loads((PLAYER / "systems.json").read_text(encoding="utf-8"))
    if {"core-" + core for core, extensions in systems.values()} != set(PACKAGES) - {"emulatorjs"}:
        raise SystemExit("Systemliste und geprüfte Emulatorpakete stimmen nicht überein.")
    (target / "licenses").mkdir(parents=True, exist_ok=True)
    for name in ("index.html", "player.js", "systems.json"):
        shutil.copyfile(PLAYER / name, target / name)
    with ThreadPoolExecutor(max_workers=4) as pool:
        items = list(pool.map(lambda name: package(target, sevenzip, name), PACKAGES))
    template = (PLAYER / "licenses.html").read_text(encoding="utf-8")
    (target / "licenses.html").write_text(
        template.replace("{{packages}}", "\n".join(items)).replace("{{version}}", VERSION),
        encoding="utf-8"
    )
    print(f"EmulatorJS {VERSION} · {len(PACKAGES) - 1} geprüfte Kerne in {target}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("python3 packaging-tools/web-cores.py <Zielverzeichnis>")
    main(Path(sys.argv[1]).resolve())
