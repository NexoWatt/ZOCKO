#!/usr/bin/env python3
"""Generate the rollback allow-list from a previous signed ZOCKO OS release.

Place both original .ota.zip files and their .sig files in one directory.
From the matching source tree, run e.g.

    python3 -B os/previous_manifest.py 0.11.7 /path/to/assets > previous.json
    cmp previous.json os/previous-system.json

Only final JSON goes to stdout. No archives are extracted, executed or fetched.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import zipfile

import slots


PUBLIC = Path(__file__).resolve().parents[1] / "linux/update-public.pem"


def hash_member(archive, name):
    """Read through EOF to verify ZIP CRCs, including those of the large rootfs."""
    digest = hashlib.sha256()
    with archive.open(name) as src:
        while block := src.read(slots.MIB):
            digest.update(block)
    return digest.hexdigest()


def entry(folder, version, arch):
    package = folder / slots.name(arch, version)
    signature = package.with_name(package.name + ".sig")
    if not signature.is_file() or not 0 < signature.stat().st_size <= 1024:
        raise ValueError(f"Missing or invalid signature for {package.name}")
    # Verify and parse the same open file, even if its path is replaced meanwhile.
    with package.open("rb") as src:
        before = os.fstat(src.fileno())
        if not stat.S_ISREG(before.st_mode) or not 0 < before.st_size < 2**31:
            raise ValueError(f"Invalid OTA file: {package.name}")
        subprocess.run(["openssl", "dgst", "-sha256", "-verify", PUBLIC,
                        "-signature", signature], stdin=src, stdout=subprocess.DEVNULL,
                       check=True)
        src.seek(0)
        with zipfile.ZipFile(src) as archive:
            items = slots.validate(archive, arch, version)
            result = {
                "version": version,
                "size": archive.getinfo("rootfs").file_size,
                "sha256": hash_member(archive, "rootfs"),
                "boot": {name.removeprefix("boot/"): hash_member(archive, name)
                         for name in items},
            }
        if os.fstat(src.fileno()).st_ctime_ns != before.st_ctime_ns:
            raise ValueError(f"OTA file changed during verification: {package.name}")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("version", help="Exact previous release version, e.g. 0.11.7")
    parser.add_argument("folder", type=Path, help="Local folder with both OTA pairs")
    args = parser.parse_args()
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", args.version):
        parser.error("Expected a numeric major.minor.patch version")
    try:
        manifest = {arch: entry(args.folder, args.version, arch) for arch in slots.MODELS}
    except (OSError, KeyError, ValueError, zipfile.BadZipFile, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"Manifest generation failed: {exc}\n")
    print(json.dumps(manifest, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
