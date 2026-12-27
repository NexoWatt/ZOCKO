#!/usr/bin/env python3
"""Build the Pi 5 Mupen64Plus-Next core using the PC image's Alpine source.

Alpine ships this package for x86_64 only. Compile it for AArch64 with
Clang/LLD on the host. The extra headers and link inputs stay out of the OS.
"""

import concurrent.futures
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess as sp
import sys
import tempfile

TRIPLE = "aarch64-alpine-linux-musl"
CORE = "mupen64plus_next_libretro.so"
ARCHIVE = "libretro-mupen64plus-0_git20250820.tar.gz"
REVISION = "ead328d9e9b66dacd5f921d16929580505f529b9"
# Alpine's APKBUILD at REVISION pins commit 222acbd3f98391458a047874d0372fe78e14fe94.
SHA256 = {
    ARCHIVE: "9e55fa83f2313f9b80a369d77457ec216e5774ef2d486083ad8661aa94a4dbd1",
    "gcc14.patch": "b0b6b45fb2a6b5c0d71ffdc4e56a6e0d9154380d0f55162b18140cca5863eecf",
    "gcc15.patch": "43413579d07f68f95cec23069cee31627d6882b8fae61c247407f6529e86c14d",
}
PACKAGES = set("""libgcc libgcc-static libstdc++ libstdc++-dev musl musl-dev linux-headers
mesa-dev mesa-egl mesa-gles libx11-dev xorgproto libxcb-dev""".split())


def fetch(path, url, size=None):
    def valid(file):
        if not file.is_file():
            return False
        if size is not None:
            return file.stat().st_size == size  # APK signature verified separately.
        return hashlib.sha256(file.read_bytes()).hexdigest() == SHA256[path.name]

    if not valid(path):
        partial = path.with_suffix(path.suffix + ".partial")
        sp.run(["curl", "--proto", "=https", "--proto-redir", "=https", "-fsSL",
                "--max-time", "180", "--retry", "3", "-o", partial, url], check=True)
        if not valid(partial):
            raise ValueError(f"Bad download: {path.name}")
        partial.replace(path)
    return path


def prepare_source(work, source):
    for name in SHA256:
        if name == ARCHIVE:
            url = "https://distfiles.alpinelinux.org/distfiles/v3.25/" + name
        else:
            url = ("https://raw.githubusercontent.com/alpinelinux/aports/" + REVISION +
                   "/community/libretro-mupen64plus/" + name)
        file = fetch(work / name, url)
        if name == ARCHIVE:
            sp.run(["tar", "-xzf", file, "--strip-components=1", "-C", source], check=True)
        else:
            sp.run(["patch", "--batch", "-p1", "-i", file], cwd=source, check=True)
    # ZOCKO Pi build modification. Deduce a function pointer instead of a
    # function type in libstdc++ 15's fill overloads under Clang 19.
    gbi = source / "GLideN64/src/GBI.cpp"
    before = b"std::fill(std::begin(cmd), std::end(cmd), GBI_Unknown);"
    original = gbi.read_bytes()
    if original.count(before) != 1:
        raise ValueError("Unexpected Mupen64Plus-Next source")
    gbi.write_bytes(original.replace(before, before.replace(b"GBI_Unknown", b"&GBI_Unknown")))


def prepare_sysroot(cache, sysroot):
    # Reuse packages.py's signed index and keyring, without installing build
    # dependencies into the system image or running any Alpine scripts.
    repo = cache / "repo/main/aarch64"
    index = repo / "APKINDEX.tar.gz"
    verify = [cache / "apk.static", "--keys-dir", cache / "keys", "verify"]
    sp.run([*verify, index], check=True)
    listing = sp.check_output(["tar", "-xzOf", index, "APKINDEX"], text=True, stderr=sp.DEVNULL)
    found = {}
    for block in listing.split("\n\n"):
        fields = {line[0]: line[2:] for line in block.splitlines() if len(line) > 2}
        if fields.get("P") in PACKAGES:
            found[fields["P"]] = fields["V"], int(fields["S"])
    if found.keys() != PACKAGES:
        raise ValueError(f"Missing N64 build dependencies: {PACKAGES - found.keys()}")

    def get(name):
        version, size = found[name]
        if not re.fullmatch(r"[a-zA-Z0-9._+~-]+", version):
            raise ValueError(version)
        file = f"{name}-{version}.apk"
        return fetch(repo / file, "https://dl-cdn.alpinelinux.org/alpine/v3.25/main/aarch64/" + file, size)

    with concurrent.futures.ThreadPoolExecutor(5) as pool:
        packages = list(pool.map(get, sorted(PACKAGES)))
    sp.run([*verify, *packages], check=True)
    for file in packages:
        sp.run(["tar", "-xzf", file, "--warning=no-unknown-keyword", "--exclude=.*",
                "-C", sysroot], check=True)
    # Alpine splits GCC runtime and linker symlinks between packages.
    linker = sysroot / "usr/lib/libgcc_s.so"
    if not linker.is_symlink() and not linker.exists():
        linker.symlink_to("libgcc_s.so.1")


def build(root, work):
    work.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="build-", dir=work) as temp:
        source, sysroot = Path(temp) / "source", Path(temp) / "sysroot"
        source.mkdir()
        sysroot.mkdir()
        prepare_source(work, source)
        prepare_sysroot(root.parent, sysroot)
        gcc, = (sysroot / "usr/lib/gcc" / TRIPLE).iterdir()
        cxx, = (sysroot / "usr/include/c++").iterdir()
        flags = (f"--target={TRIPLE} --sysroot={sysroot} --gcc-install-dir={gcc} -fuse-ld=lld-19 "
                 "-Wno-unused-command-line-argument -Wno-unknown-warning-option "
                 "-Wno-incompatible-pointer-types -Wno-implicit-function-declaration "
                 "-Wno-int-conversion -Wno-register -Wl,-z,defs,--strip-debug")
        sp.run(["make", "-s", "-j", str(min(7, os.cpu_count() or 2)), "platform=rpi5_64_mesa",
                "ARCH=aarch64", "WITH_DYNAREC=aarch64", "FORCE_GLES3=1", "HAVE_PARALLEL_RSP=0",
                "HAVE_THR_AL=0", "LLE=0", "GIT_VERSION=222acbd", f"CC=clang-19 {flags}",
                f"CXX=clang++-19 {flags} -isystem {cxx} -isystem {cxx / TRIPLE}"],
               check=True, cwd=source)
        module = source / CORE
        info = sp.check_output(["readelf", "-Whd", "--dyn-syms", module], text=True,
                               env=dict(os.environ, LC_ALL="C"))
        if "AArch64" not in info or "retro_api_version" not in info or "retro_load_game" not in info:
            raise ValueError("Invalid AArch64 Libretro core")
        for library in re.findall(r"\(NEEDED\).*?\[([^]]+)\]", info):
            if not any((root / directory / library).is_file() for directory in ("lib", "usr/lib")):
                raise ValueError("Missing runtime library: " + library)
        target = root / "usr/lib/libretro" / CORE
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(module, target)
        target.chmod(0o644)
        print(f"Installed {target} ({target.stat().st_size} bytes)")


if __name__ == "__main__":
    build(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve())
