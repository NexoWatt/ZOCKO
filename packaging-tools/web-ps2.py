"""Build the standalone /spielen/ps2/ page. No emulator binaries in git."""

import argparse
import hashlib
from pathlib import Path
import subprocess

from sd_pack import ROOT, programs, ps2_notice

SOURCE = ROOT / "webps2"
ORIGIN = "https://playjs.purei.org/"
COMMIT = "fcca0c4ad8dc6cbc4f182194a067247a9c564f7c"
# Official ES module and WebAssembly, Play! 0.77-22-gfcca0c4a.
# The upstream names are mutable. Review both hashes and the license on upgrades.
FILES = {
    "Play.js": "ff2b26ab864d39a6da817b6815614fdd84b98fe3948e8a6272fca4d43b6954b3",
    "Play.wasm": "f08ce1dcec4e466609a2f9f0fbbb65cf893313ed638828127f6a85157fb361fb",
}


def runtime(name, cache):
    if cache:
        data = (cache / name).read_bytes()
    else:
        data = subprocess.check_output([
            "curl", "--disable", "--fail", "--silent", "--show-error", "--location",
            "--proto", "=https", "--proto-redir", "=https", "--retry", "3",
            "--max-time", "90", "--max-filesize", "4194304", ORIGIN + name,
        ])
    if hashlib.sha256(data).hexdigest() != FILES[name]:
        raise ValueError(f"{name}: SHA-256 stimmt nicht mit der freigegebenen Version überein")
    return data


def build(dest, cache):
    files = {name: runtime(name, cache) for name in FILES}
    for name in ("index.html", "player.css", "player.js", "headers.js"):
        files[name] = (SOURCE / name).read_bytes()
    for system, title, name, magic in programs():
        data = title["files"][name]
        if system == "ps2" and name in {"funkfeuer.elf", "blitzlicht.elf"} and data.startswith(magic):
            files[name] = data
    if not {"funkfeuer.elf", "blitzlicht.elf"} <= files.keys():
        raise ValueError("Die PS2-Programme fehlen oder sind ungültig.")
    notices = [
        f"Play! 0.77-22-gfcca0c4a (Play.js, Play.wasm), BSD-2-Clause\n{ORIGIN}\n"
        f"https://github.com/jpd002/Play-/tree/{COMMIT}",
        (SOURCE / "Play-License.txt").read_text(encoding="utf-8"),
        (ROOT / "LICENSE").read_text(encoding="utf-8"),
        ps2_notice(),
    ]
    files["licenses.txt"] = "\n\n".join(notices).encode("utf-8")
    dest.mkdir(parents=True, exist_ok=True)
    for name, data in files.items():
        (dest / name).write_bytes(data)
    print(f"PS2-Webplayer mit zwei ZOCKO-Spielen in {dest}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--cache", type=Path, help="Local Play.js and Play.wasm with the same pinned hashes")
    args = parser.parse_args()
    build(args.destination, args.cache)
