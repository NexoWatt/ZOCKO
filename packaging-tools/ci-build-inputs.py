"""Restore pinned upstream inputs only. Never run or extract scripts from a release."""
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
import tempfile
from zipfile import ZipFile

import publish

ROOT = Path(__file__).resolve().parents[1]
# This is a fixed dependency snapshot. Do not change it during version bumps.
BASE = "https://github.com/NexoWatt/ZOCKO/releases/download/v0.11.0/"
PINS = {
    publish.CORES: "2a154ca9348e83783a758744856d426492ba997e5a87399c4d272a6f1be66147",
    publish.ANDROID_SRC: "de7b8feb3742d59df5657a3427e485a139a23e9d0dcc1a5cf5a80c8532a42ed2",
    publish.OS_SRC: "a54fa7ab34487c53da857ac72e6d0c9d601c593b8d473e5eafdf0a5934e84dff",
}


def snapshot(directory, name):
    path = directory / name
    if not path.exists():
        subprocess.run(["curl", "--proto", "=https", "--proto-redir", "=https", "-fsSL",
                        "--retry", "4", "--max-time", "180", "--max-filesize", str(32 << 20),
                        "-o", str(path), BASE + name], check=True)
    if path.stat().st_size > 32 << 20 or publish.file_digest(path) != PINS[name]:
        raise ValueError(f"Unexpected input archive: {name}")
    return path


def copy(archive, name, target, expected=None):
    if (PurePosixPath(name).is_absolute() or ".." in PurePosixPath(name).parts or "\\" in name
            or archive.getinfo(name).file_size > 16 << 20):
        raise ValueError(name)
    data = archive.read(name)
    if expected and hashlib.sha256(data).hexdigest() != expected:
        raise ValueError(f"Pin differs for {name}. Update the snapshot and pins together.")
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("xb") as file:
        file.write(data)


def winlator(source, dest):
    # The signing runner trusts the file list and hashes from the checkout only.
    with ZipFile(source) as archive:
        for name, sha in json.loads((ROOT / "windows64/sources.json").read_text()).items():
            copy(archive, "winlator/" + name, dest / "winlator" / name, sha)


def apps(directory):
    with ZipFile(snapshot(directory, publish.CORES)) as archive:
        for key, spec in json.loads((ROOT / "nativecores/cores.json").read_text()).items():
            for name, sha in ((key + ".zip", spec["archive_sha256"]), (spec["source"], spec["source_sha256"])):
                copy(archive, name, directory / "cores" / name, sha)
    winlator(snapshot(directory, publish.ANDROID_SRC), directory / "win64")


def system(directory):
    # Use exact revision-specific recipe archives where available. os/sources.py
    # retrieves new revisions from Alpine and recomputes the kit from actual APKs.
    with ZipFile(snapshot(directory, publish.OS_SRC)) as archive:
        for name in archive.namelist():
            if re.fullmatch(r"aports/[a-zA-Z0-9._+~-]+--[0-9a-f]{40}\.tar\.gz", name):
                copy(archive, name, directory / "sources" / PurePosixPath(name).name)


def refresh():
    ver = publish.version()[0]
    apk = ROOT / "dist" / f"ZOCKO-{ver}.apk"
    source = ROOT / "dist" / publish.ANDROID_SRC
    for path in (apk, source):
        publish.stamp(path)
    with tempfile.TemporaryDirectory() as cache:
        winlator(source, Path(cache))
        subprocess.run([sys.executable, "-B", str(ROOT / "android/runtime_sources.py"),
                        str(apk), str(source), "--cache", cache], check=True)


if __name__ == "__main__":
    if sys.argv[1:] == ["refresh-android"]:
        refresh()
    else:
        {"apps": apps, "os": system}[sys.argv[1]](Path(sys.argv[2]))
